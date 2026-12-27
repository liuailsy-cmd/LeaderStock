"""Transcode pi JSON events to a small, public, newline-delimited activity feed."""
from research_memory import clip
import asyncio
import json
import math
import os
import subprocess
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi.responses import StreamingResponse

ROOT = Path(__file__).resolve().parents[1] / "stock-agent-v3"

PURPOSES = {
    "get_realtime_quotes":"用涨跌分布判断上涨是否集中在少数个股",
    "get_history_kline":"核对区间价格和成交量变化",
    "get_sector_stocks":"比较行业强度与板块内跟涨情况",
    "calculate_ta_indicators":"检查均线、动量和放量突破信号",
    "get_financial_metrics":"核对已披露财报中的盈利能力和增长",
    "get_money_flow":"区分个股大单流向、机构席位和市场资金",
    "track_market_hotspots":"从新闻、政策和热度中查找催化线索",
    "search_metaso":"检索公开来源，核对事件时间与出处",
    "analyze_limit_up":"比较连板高度、封板和炸板情况",
    "multi_factor_screening":"按因子排名，核对样本覆盖和缺失因子",
    "run_backtest":"比较历史样本的胜率、收益与回撤",
    "risk_filter":"核查风险公告和业绩预告，区分否决与待核实",
}


def number(x):
    return str(x) if type(x) in (float,int) and math.isfinite(x) else "未知"


def summarize(name, details):
    data = details.get("data") or {}
    sources = details.get("sources") or []
    notes = []
    if name == "analyze_limit_up":
        notes.append(f"涨停 {number(data.get('sealed'))} 家，炸板 {number(data.get('broken'))} 家，最高 {number(data.get('height'))} 板")
    elif name == "multi_factor_screening":
        notes.append(f"有效样本 {number(data.get('eligible'))} / {number(data.get('universe'))}")
    elif name == "risk_filter":
        states = [r["status"] for r in data.get("results",{}).values()]
        notes.append(f"通过 {states.count('pass')}，否决 {states.count('veto')}，待核实 {states.count('unknown')}")
    elif name == "search_metaso":
        notes.append(f"可用网页 {len(data.get('documents',[]))} 条")
    elif name in ("get_history_kline","calculate_ta_indicators"):
        notes.append(f"{len(data)} 个标的，共 {sum(len(x) for x in data.values())} 条记录")
    elif name == "run_backtest":
        notes.append(f"{len(data)} 个标的，交易样本 {sum(x['sample'] for x in data.values())} 笔")
    elif name == "get_money_flow":
        notes.append(f"主力资金有记录的标的 {sum(bool(x) for x in data.get('main',{}).values())} 只")
    elif name == "track_market_hotspots":
        notes.append(f"新闻 {len(data.get('headlines',[]))} 条，政策 {len(data.get('policies',[]))} 条")
    elif "rows" in data:
        notes.append(f"返回 {len(data['rows'])} 条记录")
        if data.get("breadth"):
            b = data["breadth"]
            notes.append(f"上涨 {number(b.get('up'))} 家，下跌 {number(b.get('down'))} 家")
    if data.get("warning"):
        notes.append("部分因子缺失，已调整权重")
    if data.get("missing") or any(s.get("missing") for s in sources):
        notes.append("存在数据缺口")
    if data.get("errors"):
        notes.append(f"{len(data['errors'])} 项数据不可用")
    cached = [s["cached"] for s in sources if "cached" in s]
    if cached:
        notes.append(f"缓存命中 {sum(cached)}/{len(cached)}")
    if any(s.get("expired") for s in sources):
        notes.append("含过期缓存")
    return " · ".join(notes) or "已返回结果"


class Activity:
    def __init__(self):
        self.calls = {}
        self.answer = ""
        self.stopped = None
        self.round = 0

    def accept(self, event):
        kind = event.get("type")
        if kind == "compaction_start":
            return dict(type="stage",title="pi 正在压缩上下文")
        if kind == "compaction_end":
            return dict(type="stage",title="pi 上下文压缩完成" if event.get("result") else "pi 未完成压缩")
        if kind == "turn_start":
            self.round += 1
            return dict(type="stage",title="核对工具结果" if self.round>1 else "分析研究问题",round=self.round)
        if kind == "message_end":
            msg = event.get("message",{})
            if msg.get("role") == "assistant":
                self.stopped = msg.get("stopReason")
                if self.stopped == "stop":
                    self.answer = "\n".join(b["text"] for b in msg["content"] if b.get("type")=="text")
                    return dict(type="stage",title="整理回答")
            return
        if kind not in ("tool_execution_start","tool_execution_end"):
            return
        name = event.get("toolName")
        if name not in PURPOSES:
            return
        key = event["toolCallId"]
        if kind == "tool_execution_start":
            args = event.get("args") or {}
            allowed = ("codes","day","start","period","strategy","kind","limit","report","min_roe","weights")
            params = {k:args[k] for k in allowed if k in args}
            seq = len(self.calls)+1
            self.calls[key] = (seq,time.monotonic())
            return dict(type="start",id=seq,name=name,purpose=PURPOSES[name],params=params)
        if key not in self.calls:
            return
        seq,started = self.calls[key]
        failed = bool(event.get("isError"))
        elapsed = event.get("durationMs")
        if not isinstance(elapsed,(float,int)):
            elapsed = (time.monotonic()-started)*1000
        note = "执行失败，未取得可用结果"
        if not failed:
            try:
                note = summarize(name,event.get("result",{}).get("details",{}))
            except (TypeError,ValueError,AttributeError,KeyError):
                note = "已返回结果，无法汇总"
        return dict(type="end",id=seq,failed=failed,ms=round(elapsed),note=note)


@asynccontextmanager
async def child(cmd, env):
    proc = await asyncio.create_subprocess_exec(*cmd,cwd=ROOT,env=env,stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,limit=32*1024*1024,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    try:
        yield proc
    finally:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
            await proc.wait()


async def generate(cmd,prompt,question,params,env,report):
    started = time.monotonic()
    def line(event):
        event["elapsed"] = round((time.monotonic()-started)*1000)
        return json.dumps(event,ensure_ascii=False,allow_nan=False)+"\n"

    state = Activity()
    evidence = None
    try:
        async with asyncio.timeout(300):
            if report:
                yield line(dict(type="stage",title="核对五日行情与四类龙头样本"))
                async with child([sys.executable,"-X","utf8","web_worker.py","report"],os.environ.copy()) as worker:
                    raw,_ = await worker.communicate(json.dumps(params).encode())
                    if worker.returncode:
                        yield line(dict(type="stage",title="行情图表不可用，改用工具核查"))
                        prompt += "行情图表暂不可得，先给结论再分类型论证，注明数据缺口。"
                    else:
                        result = json.loads(raw)
                        evidence = result["data"]
                        prompt += clip(result["prompt"],12000)
                        yield line(dict(type="stage",title=f"已核对 {evidence['total']} 家行情，汇总 {len(evidence['groups'])} 类观察样本"))
            yield line(dict(type="stage",title="请求模型分析"))
            async with child([*cmd,"--mode","json"],env) as proc:
                proc.stdin.write((prompt+"\n本轮问题："+question).encode())
                await proc.stdin.drain()
                proc.stdin.close()
                async for raw in proc.stdout:
                    try:
                        event = json.loads(raw)
                    except (ValueError,UnicodeError):
                        continue
                    if isinstance(event,dict):
                        progress = state.accept(event)
                        if progress:
                            yield line(progress)
                status = await proc.wait()
            if state.stopped == "length":
                yield line(dict(type="error",message="回答超过模型长度限制，请缩小问题范围。"))
            elif status or state.stopped != "stop" or not state.answer.strip():
                yield line(dict(type="error",message="未获得完整回答，请检查模型配置、额度和网络。"))
            else:
                yield line(dict(type="done",data=state.answer,report=evidence))
    except TimeoutError:
        yield line(dict(type="error",message="分析超时，请缩小查询范围。"))
    except Exception:
        yield line(dict(type="error",message="分析中断，请检查服务和模型配置后重试。"))


def stream(cmd,prompt,q,params,env,record):
    env = {**os.environ,**env,"LEADER_PYTHON":sys.executable,"LEADER_WEB_OFFLINE":str(int(q.offline))}
    return StreamingResponse(record.capture(generate(cmd,prompt,q.question,params,env,q.report)),
        media_type="application/x-ndjson",headers={"X-Accel-Buffering":"no"})
