"""Transcode pi JSON events to a small, public, newline-delimited activity feed."""
import asyncio
from tools.agent.memory.workspace import evidence, workspace_prompt
import json
import math
import os
import subprocess
import sys
import time
from contextlib import asynccontextmanager, aclosing
from tools.agent.hooks import Reply, search_mode
from pathlib import Path

from fastapi import HTTPException
from tools.agent.sdk_pool import StartupError
from tools.agent.runtime import backend, runtime
from fastapi.responses import StreamingResponse

from database.paths import ROOT

PURPOSES = {
    "get_data_catalog":"核对字段、数据日期和覆盖范围",
    "get_trading_calendar":"确认交易日和最新可用收盘日期",
    "search_securities":"匹配证券代码、名称和行业",
    "query_data":"按条件提取本地公开数据",
    "calculate_statistics":"核算样本统计和区间表现",
    "calculate_expression":"按指定公式计算数值",
    "calculate_indicators":"计算历史序列指标",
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


def failure_reason(message):
    detail = str(message).lower()
    if "context" in detail or "too many tokens" in detail:
        return "context"
    if "429" in detail or "rate limit" in detail:
        return "rate_limit"
    return "provider"


def add_usage(metrics, reported):
    usage = metrics["usage"]
    for field,value in (reported or {}).items():
        if field in ("input","output","cacheRead","cacheWrite","totalTokens") and isinstance(value,int):
            usage[field] = usage.get(field,0)+value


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
    elif name=="calculate_statistics" and "count" in data:
        notes.append(f"统计样本 {data['count']} 个")
    elif name=="calculate_expression" and "result" in data:
        notes.append("公式计算完成")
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
        self.thinking_since = None
        self.thinking_count = 0

    def accept(self, event):
        kind = event.get("type")
        if kind == "message_update":
            kind = event.get("assistantMessageEvent", {}).get("type")
        if kind == "thinking_start" and self.thinking_since is None:
            self.thinking_since = time.perf_counter()
            self.thinking_count += 1
            return dict(type="stage", phase="thinking", number=self.thinking_count,
                        title=f"第 {self.thinking_count} 轮思考")
        if kind == "thinking_end" and self.thinking_since is not None:
            ms = round((time.perf_counter() - self.thinking_since) * 1000)
            self.thinking_since = None
            return dict(type="stage", phase="thought", number=self.thinking_count,
                        title="思考结束，等待模型输出", ms=ms)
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
                self.thinking_since = None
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
            allowed = ("expression","alias","distinct","dataset","end","fields","group_by","aggregate","filters","having","order_by","joins","rank_by","signal","hold_days","windows","codes","day","start","period","strategy","kind","limit","report","min_roe","weights","offset","sector","cost_bps")
            params = {k:args[k] for k in allowed if k in args}
            seq = len(self.calls)+1
            self.calls[key] = (seq,time.perf_counter())
            return dict(type="start",id=seq,name=name,purpose=PURPOSES[name],params=params)
        if key not in self.calls:
            return
        seq,started = self.calls[key]
        failed = bool(event.get("isError"))
        elapsed = event.get("durationMs")
        if not isinstance(elapsed,(float,int)):
            elapsed = (time.perf_counter()-started)*1000
        note = "执行失败，未取得可用结果"
        observation = {}
        if not failed:
            try:
                details = event.get("result",{}).get("details",{})
                failed = details.get("success") is False
                note = summarize(name, details)
                observation = evidence(name, details)
                if not failed and details.get("references"):
                    observation["references"] = details["references"]
                    data = details.get("data") or {}
                    observation["_source"] = {k:data[k] for k in ("rows","page","documents") if k in data}
            except (TypeError,ValueError,AttributeError,KeyError):
                note = "已返回结果，无法汇总"
        return dict(type="end",id=seq,failed=failed,ms=round(elapsed),note=note,**observation)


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


async def cli_events(cmd,text,env,metrics):
    async with child([*cmd,"--mode","json"],env) as proc:
        proc.stdin.write(text.encode())
        await proc.stdin.drain()
        proc.stdin.close()
        async for raw in proc.stdout:
            try:
                event = json.loads(raw)
            except (ValueError,UnicodeError):
                continue
            if isinstance(event,dict):
                yield event
        if await proc.wait():
            metrics["failure"] = "cli_exit"


async def generate(cmd,prompt,question,env,record):
    started = time.perf_counter()
    def line(event):
        event["elapsed"] = round((time.perf_counter()-started)*1000)
        return json.dumps(event,ensure_ascii=False,allow_nan=False)+"\n"

    state = Activity()
    try:
        async with asyncio.timeout(runtime.analysis_timeout_seconds) as deadline:
            yield line(dict(type="stage",title="请求模型分析"))
            metrics = record.turn["metrics"]
            async def sdk_events():
                async with record.pool.acquire(record,env,metrics) as worker:
                    native = metrics["restored"] or metrics["reused"]
                    prefix = prompt
                    record.turn["memory"]["native"] = native
                    question_text = question
                    if not native and record.revision():
                        question_text = "旧会话资料，仅供参考：" + record.bootstrap + "\n本轮问题：" + question
                    await worker.send(type="run",prefix=prefix,question=question_text,workspace=workspace_prompt(record),
                                      interactive=env.get("LEADER_INTERACTIVE")=="1",goal=question)
                    while True:
                        event = await worker.read()
                        if event["type"]=="interaction" and env.get("LEADER_INTERACTIVE")=="1":
                            requests = record.pool.requests
                            async with aclosing(requests.open(record,event,deadline)) as pending:
                                async for item in pending:
                                    if isinstance(item,Reply):
                                        reply = item
                                    else:
                                        yield {"type":"hook_event","payload":item}
                            await worker.send(type="interaction_reply",restriction=search_mode(reply.answer),**reply.model_dump())
                            continue
                        if event["type"]=="workspace_request":
                            await worker.send(type="workspace", text=workspace_prompt(record))
                            continue
                        if event["type"]=="checkpoint":
                            if state.stopped=="stop" and state.answer.strip():
                                record.entries = event["entries"]
                                worker.revision = record.key
                            return
                        if event["type"]=="failure":
                            raise RuntimeError("prompt")
                        yield event

            async def events():
                if backend()!="cli":
                    try:
                        async for event in sdk_events():
                            yield event
                        return
                    except StartupError:
                        metrics["fallback"] = "sdk_startup"
                        yield {"type":"fallback"}
                metrics.update(backend="cli",reused=False,restored=False)
                cli_env = {**env,"LEADER_SEARCH":"0"} if env.get("LEADER_SEARCH_MODE")=="ask" else env
                async for event in cli_events(cmd,prompt+record.history+workspace_prompt(record)+"\n本轮问题："+question,cli_env,metrics):
                    yield event

            cli_messages = []
            streaming = False
            async for event in events():
                kind = event.get("type")
                if kind=="hook_event":
                    yield line(event["payload"])
                    continue
                if "daily" in record.turn and metrics.get("backend")=="cli" and kind=="message_end":
                    cli_messages.append(event["message"])
                if kind=="fallback":
                    yield line(dict(type="stage",title="SDK 启动失败，切换 CLI"))
                update = event.get("assistantMessageEvent",{}) if kind=="message_update" else {}
                delta = event.get("text") if kind=="public_text" else (
                    update.get("delta") if update.get("type")=="text_delta" else None)
                if delta or kind=="first_text":
                    metrics.setdefault("firstTextMs",round((time.perf_counter()-started)*1000))
                if env.get("LEADER_INTERACTIVE")=="1" and isinstance(delta,str) and delta:
                    streaming = True
                    yield line(dict(type="delta",text=delta))
                if streaming and (kind in ("turn_start","tool_execution_start") or
                                  (kind=="message_end" and event.get("message",{}).get("stopReason")!="stop")):
                    streaming = False
                    yield line(dict(type="reset_text"))
                if kind=="compaction_end":
                    details = event.get("result")
                    compression = details if isinstance(details,dict) else event
                    add_usage(metrics,compression.get("usage"))
                    metrics["compactions"].append(dict(before=event.get("before"),after=event.get("after"),
                        tokensBefore=compression.get("tokensBefore"),estimatedTokensAfter=compression.get("estimatedTokensAfter"),
                        trigger=event.get("trigger",event.get("reason")),success=bool(details),
                        failure=None if details else event.get("reason") or "failed"))
                if kind=="message_end" and event.get("message",{}).get("role")=="assistant":
                    msg = event["message"]
                    add_usage(metrics,msg.get("usage"))
                    if msg.get("stopReason")=="error":
                        metrics["failure"] = failure_reason(msg.get("errorMessage"))
                    elif msg.get("stopReason")=="stop":
                        metrics.pop("failure",None)
                progress = state.accept(event)
                if progress:
                    yield line(progress)
            if state.stopped == "length":
                metrics["failure"] = "length"
                yield line(dict(type="error",message="回答超过模型长度限制，请缩小问题范围。"))
            elif metrics.get("failure") or state.stopped != "stop" or not state.answer.strip():
                metrics.setdefault("failure","incomplete")
                message = {"context":"上下文超限，请缩小范围或新建会话。",
                           "rate_limit":"模型服务限流，请稍后重试。"}.get(metrics["failure"],
                           "未获得完整回答，请检查模型配置、额度和网络。")
                yield line(dict(type="error",message=message))
            else:
                if cli_messages:
                    record.turn["daily"]["cli_messages"] = cli_messages
                yield line(dict(type="done",data=state.answer,metrics=metrics))
    except TimeoutError:
        record.turn["metrics"]["failure"] = "timeout"
        yield line(dict(type="error",message="分析超时，请缩小查询范围。"))
    except Exception as exc:
        record.turn["metrics"]["failure"] = "worker_exit" if isinstance(exc,ConnectionError) else type(exc).__name__
        yield line(dict(type="error",message="分析中断，请检查服务和模型配置后重试。"))


async def feed(cmd,prompt,q,env,record):
    env = {**os.environ,**env,"LEADER_PYTHON":sys.executable,"LEADER_WEB_OFFLINE":str(int(q.offline))}
    pool = record.pool
    key = (record.profile.path,record.session)
    metrics = record.turn["metrics"] = dict(usage={},compactions=[])
    queue = asyncio.Queue()

    async def produce():
        try:
            async for item in record.capture(generate(cmd,prompt,q.question,env,record)):
                queue.put_nowait(item)
        except asyncio.CancelledError:
            metrics["failure"] = "cancelled"
            record.turn["error"] = "已取消"
            record.save()
            queue.put_nowait(json.dumps(dict(type="error",session=record.session,message="已取消",metrics=metrics,
                                             elapsed=record.turn.get("activity",{}).get("elapsed",0)))+"\n")

    if key in pool.active or len(pool.active)>=pool.capacity:
        metrics["failure"] = "busy"
        record.turn["error"] = "会话或服务繁忙，请稍后重试"
        record.save()
        yield json.dumps(dict(type="error",session=record.session,message=record.turn["error"],metrics=metrics,elapsed=0))+"\n"
        return
    task = pool.active[key] = asyncio.create_task(produce())
    task.add_done_callback(lambda _:queue.put_nowait(None))
    try:
        while (item:=await queue.get()) is not None:
            yield item
        await task
    finally:
        if not task.done():
            task.cancel()
        pool.active.pop(key,None)


async def complete(*args):
    error = None
    result = None
    async for line in feed(*args):
        event = json.loads(line)
        if event["type"]=="error":
            error = event["message"]
        if event["type"]=="done":
            result = event
    if error or not result:
        raise HTTPException(503,error or "分析中断")
    return result


def stream(*args):
    return StreamingResponse(feed(*args),media_type="application/x-ndjson",headers={"X-Accel-Buffering":"no"})
