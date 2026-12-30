"""Same-origin Web API for research and the toolbox."""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import date
from typing import Literal

from fastapi import HTTPException, Request
from uuid import UUID
from tools.server.api.personal import install
from tools.agent.memory.research import context
from tools.agent.runner import run_agent
from tools.agent.hooks import Reply
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from tools.agent.sdk_pool import Pool
from tools.agent.runtime import backend, runtime
from tools.strategy.screen import DEFAULT_WEIGHTS

from database.paths import ROOT, PUBLIC, MARKET_DB as DB
from tools.agent.providers.settings import CLI, settings



SUGGESTIONS = [
    dict(question='龙头报告', icon='report', title='龙头报告', label='找出领涨方向，比较候选股与主要对手'),
    dict(question='当前龙头未来几天上涨评分', icon='chart', title='当前龙头未来几天上涨评分', label='查看未来 1、3、5 个交易日的评分与风险'),
]

class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    action: Literal["dashboard","pi","search_metaso","get_realtime_quotes","get_history_kline","get_sector_stocks",
                    "calculate_ta_indicators","get_financial_metrics","get_money_flow",
                    "track_market_hotspots","analyze_limit_up","multi_factor_screening",
                    "run_backtest","risk_filter"]
    offline: bool = True
    day: date | None = None
    start: date | None = None
    codes: list[str] = Field(default_factory=list, max_length=30)
    period: Literal["day","week","month"] = "day"
    offset: int = Field(default=0,ge=0)
    limit: int = Field(default=20,ge=1,le=100)
    kind: Literal["industry","concept"] = "industry"
    sector: str | None = Field(default=None,max_length=50)
    strategy: Literal["macd","breakout","first_limit"] = "macd"
    cost_bps: float = Field(default=20,ge=0,lt=10000)
    weights: dict[Literal["technical","financial","flow"],float] | None = None
    min_roe: float | None = None
    question: str = Field(default="",max_length=2000)
    search: bool = False
    query: str = Field(default="",max_length=180)
    session: UUID | None = None
    report: bool = False
    stream: bool = False


def execute(cmd, payload, offline=True, env=None):
    try:
        result = subprocess.run(cmd, input=payload, cwd=ROOT, encoding="utf8", errors="replace",
            capture_output=True, timeout=runtime.tool_timeout_seconds,
            env={**os.environ, **(env or {}), "LEADER_PYTHON":sys.executable,"LEADER_WEB_OFFLINE":str(int(offline))},
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except subprocess.TimeoutExpired:
        raise HTTPException(504,"运行超时，请缩小股票池或查询区间")
    if result.returncode:
        lines = result.stderr.strip().splitlines()
        raise HTTPException(422,lines[-1][:300] if lines else "工具执行失败")
    return result.stdout.strip()


def attach(app, users=("local","tester")):
    current = install(app, users)
    pool = app.state.pool = Pool()
    app.router.add_event_handler("shutdown",pool.shutdown)

    @app.post("/api/v3/interaction/{session}/{token}")
    async def respond(session:UUID,token:UUID,reply:Reply,request:Request):
        return pool.requests.resolve(current(request),session,token,reply)

    @app.post("/api/v3/cancel/{session}")
    async def cancel(session:UUID, request:Request):
        key = (current(request).path,str(session))
        task = pool.active.get(key)
        return {"cancelled":bool(task and task.cancel())}

    @app.get("/v3")
    def page():
        return FileResponse(PUBLIC/"index.html")

    @app.get("/api/v3/status")
    def status():
        if not DB.exists():
            raise HTTPException(503,"未找到 V3 数据库，请先运行 python -m tools.market")
        with closing(sqlite3.connect(DB.as_uri()+"?mode=ro",uri=True)) as c:
            days = [r[0] for r in c.execute("SELECT day FROM snapshots ORDER BY day DESC LIMIT 100")]
        cfg = settings()
        return dict(days=days,weights=DEFAULT_WEIGHTS,suggestions=SUGGESTIONS,agent=backend(),pi=bool(CLI.exists() and shutil.which("node")),
                    siliconflow=bool(cfg["silicon"]),model=cfg["model"] if cfg["silicon"] else None,
                    metaso=bool(cfg["metaso"]))

    @app.post("/api/v3/memory")
    def preview(request:Request, q:Query):
        user = current(request)
        skills = user.skills()
        result = context(user,q,skills)
        result["rules"] = next((s["body"] for s in skills if s["name"]=="personal-rules"),"")
        return result

    @app.post("/api/v3/run")
    def run(q: Query, request: Request):
        import re
        user = current(request)
        if q.action == "pi":
            return run_agent(user,q,pool)
        q.offline = True
        private = {"LEADER_USER_DB":str(user.path)}
        params = q.model_dump(mode="json",exclude_none=True,exclude={"action","question","search","session","report","stream"})
        if any(not re.fullmatch("[034689][0-9]{5}|sh000001|sz399001|sz399006|sh000300", c) for c in q.codes):
            raise ValueError("请输入六位股票代码或受支持的指数代码")
        if q.action in {"get_history_kline","calculate_ta_indicators","get_money_flow","get_financial_metrics",
                        "risk_filter","run_backtest"} and not q.codes:
            raise ValueError("请先填写股票代码")
        if q.action == "run_backtest":
            params["period"] = "day"
        return json.loads(execute([sys.executable,"-X","utf8","-m","tools.server.services.worker",q.action],json.dumps(params),env=private))
