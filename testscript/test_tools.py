"""逐个调用与 Agent 相同的 Python 工具入口。直接运行本文件，参数见底部。"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))

from database.paths import MARKET_DB
from tools.registry import TOOLS


def prepare(path):
    if MARKET_DB.exists():
        with closing(sqlite3.connect(path)) as target, closing(
            sqlite3.connect(MARKET_DB.as_uri()+"?mode=ro", uri=True)
        ) as source:
            source.backup(target)


class ToolCheck:
    def __init__(self, path, timeout):
        self.env = {**os.environ, "LEADER_MARKET_DB": str(path)}
        self.timeout = timeout
        self.results = {}

    def call(self, name, params, validate):
        print(f"[{len(self.results)+1:02}/{len(TOOLS)}] {name}", end="  ", flush=True)
        started = time.perf_counter()
        status = "失败"
        try:
            request = {"offline": True, **params}
            proc = subprocess.run(
                [sys.executable, "-X", "utf8", "-m", "tools", name],
                cwd=ROOT, env=self.env, input=json.dumps(request), capture_output=True,
                encoding="utf8", errors="replace", timeout=self.timeout,
            )
            if proc.returncode:
                error = (proc.stderr.strip() or "工具异常退出").splitlines()[-1][:240]
                raise RuntimeError(error)
            response = json.loads(proc.stdout)
            if response.get("tool") != name or response.get("success") is not True:
                raise ValueError("返回的工具名称或状态异常")
            data = response["data"]
            notes = list(response["errors"]) + list(response["warnings"])
            if data.get("missing") or any(s.get("missing") for s in response["sources"]):
                notes.append("部分标的或交易日缺失")
            if any(s.get("expired") for s in response["sources"]):
                notes.append("存在过期缓存")
            if not validate(data):
                notes.append("未获得预期数据")
            status = "部分" if notes else "通过"
            detail = " | ".join(map(str, notes))[:320] or f"数据源记录 {len(response['sources'])} 条"
        except subprocess.TimeoutExpired:
            detail = f"超过 {self.timeout} 秒"
        except Exception as exc:
            detail = f"{type(exc).__name__} {exc}"
        self.results[name] = status
        print(f"{status}  {time.perf_counter()-started:.2f}s  {detail}", flush=True)

    def summary(self):
        counts = Counter(self.results.values())
        print(f"\n通过 {counts['通过']}，部分 {counts['部分']}，失败 {counts['失败']}，未验证 {counts['未验证']}")
        missing = TOOLS.keys() - self.results.keys()
        if missing:
            print("未覆盖的注册工具：", sorted(missing))
        return int(bool(missing or counts["部分"] or counts["失败"]))


if __name__ == "__main__":
    # 修改下面的参数后直接运行。行情只读本地副本，秘塔启用后先查缓存再联网。
    allow_metaso = False  # True 允许缓存未命中时发起可能计费的秘塔搜索，需在 database/.env 配置密钥
    timeout = 90  # 每个工具的超时秒数
    code = "600519"
    day = "2026-12-28"  # 已收盘交易日
    start = "2026-12-21"
    limit = 5
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "check.sqlite"
        prepare(path)
        check = ToolCheck(path, timeout)
        call = check.call
        call("get_data_catalog", dict(dataset="quotes",day=day), lambda d:d["rows"][0]["on_day"]>0)
        call("get_trading_calendar", dict(start=start,day=day), lambda d:d["latest_snapshot"]==day)
        call("search_securities", dict(codes=[code],day=day), lambda d:d["rows"][0]["code"]==code)
        call("query_data", dict(dataset="quotes",start=start,day=day,codes=[code],fields=["day","price"],limit=limit), lambda d:d["rows"])
        call("calculate_statistics", dict(values=[1,2,3],other=[3,2,1]), lambda d:d["correlation"] < -0.99)
        call("calculate_expression", dict(expression="x/y",variables=dict(x=6,y=3)), lambda d:d["result"]==2)
        call("calculate_indicators", dict(codes=[code],start=start,day=day,windows=[3],limit=limit), lambda d:d["rows"][0]["ma3"] is not None)
        call("run_backtest", dict(codes=["sh000001"],start=start,day=day,signal="close > 0",hold_days=1), lambda d:d["sh000001"]["sample"]>0)
        if allow_metaso:
            call("search_metaso", dict(query="贵州茅台 公司公告",day=day,offline=False,limit=limit), lambda d:bool(d))
        else:
            check.results["search_metaso"] = "未验证"
            print("search_metaso 跳过付费搜索")
        sys.exit(check.summary())
