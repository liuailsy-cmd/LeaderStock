"""System-only, once per Shanghai calendar day. No access to interactive profiles."""
import asyncio
from contextlib import closing
from datetime import datetime, timezone, timedelta
import logging
import json
import sqlite3
import time

from database.connection import connect
from database.paths import USERS, MARKET_DB
from database.repositories.profiles import Profile
from tools.agent.agent_stream import complete
from tools.agent.runner import prepare_agent
from tools.agent.sdk_pool import Pool
from tools.agent.runtime import runtime
from tools.server.api.research import Query
from tools.server.services.progress import public_items

ZONE = timezone(timedelta(hours=8))
START = "17:00"
END = "22:00"
THRESHOLD = 80


def readiness(c,local):
    day = local.date().isoformat()
    clock = local.strftime("%H:%M")
    row = c.execute("SELECT day,state,items FROM daily_collection WHERE day=?",(day,)).fetchone()
    items = public_items(c,row) if row else {}
    missing = [k for k,v in items.items() if not v.get("ok")]
    total = len(items)
    complete = total-len(missing)
    ready = total>0 and complete*100>=total*THRESHOLD
    if clock<START:
        state = "等待开始"
    elif clock>END:
        state = "已过执行窗口"
    elif clock==END:
        state = "到时执行"
    elif row and row["state"]=="closed":
        state = "休市日执行"
    elif ready:
        state = "已达标"
    else:
        state = "等待数据"
    return dict(day=day,state=state,complete=complete,total=total,missing=missing,
                eligible=state in ("已达标","休市日执行","到时执行"))


def market_breadth(path, snapshot):
    """Supplement a published report with the current local snapshot for that exact date."""
    if not snapshot:
        return None
    with connect(path, offline=True) as c:
        rows = c.execute("""SELECT day,count(*) AS total, sum(pct>0) AS rising,
                        sum(pct=0) AS flat, sum(pct<0) AS falling,
                        sum(pct IS NULL) AS unknown FROM quotes
                        WHERE day IN (SELECT day FROM snapshots WHERE day<=? ORDER BY day DESC LIMIT 5)
                        GROUP BY day ORDER BY day DESC""",(snapshot,)).fetchall()
        if not rows or rows[0]["day"]!=snapshot:
            return None
        return dict(rows[0],history=[dict(row) for row in rows])


REFERENCE_SQL = """(SELECT json_group_array(json_extract(value,'$.references'))
                    FROM json_each(t.body,'$.activity.calls')
                    WHERE json_type(value,'$.references')='array') AS refs"""


def with_sources(row):
    result = dict(row)
    if "refs" in result:
        result["sources"] = [dict(s,turnId=result["id"],daily=True) for refs in json.loads(result.pop("refs")) for s in refs]
    return result


def published(profile, *, archive=False, report_id=None):
    """Only completed system reports are public to signed-in readers."""
    if not profile:
        return []
    fields = "t.id,t.research_day AS day,w.updated,json_extract(t.body,'$.daily.snapshot') AS snapshot"
    if report_id is not None:
        fields += ",t.answer," + REFERENCE_SQL
    sql = f"""SELECT {fields} FROM turns t JOIN research_workspaces w ON w.turn_id=t.id
              WHERE w.state='completed' AND length(trim(t.answer))>0 AND json_type(t.body,'$.daily')='object'"""
    if report_id is not None:
        sql += " AND t.id=?"
    sql += " ORDER BY t.research_day DESC,t.id DESC" + ("" if archive else " LIMIT 1")
    with closing(profile.connect()) as c:
        c.row_factory = sqlite3.Row
        rows = c.execute(sql,() if report_id is None else (report_id,))
        return [dict(with_sources(row),version=f"{row['id']}-{row['updated']}") for row in rows]


def reports(profile):
    with closing(profile.connect()) as c:
        c.row_factory = sqlite3.Row
        rows = c.execute(f"""SELECT t.id,t.research_day AS day,w.state,t.question,t.answer,{REFERENCE_SQL},
                   json_extract(t.body,'$.daily.snapshot') AS snapshot,
                   t.created
                   FROM turns t JOIN research_workspaces w ON w.turn_id=t.id
                   WHERE t.id IN (SELECT max(id) FROM turns GROUP BY research_day)
                   ORDER BY t.research_day DESC LIMIT 7""")
        result = [with_sources(row) for row in rows]
    for r in result:
        if r["state"]=="running" and time.time()-r["created"]>runtime.daily_stale_seconds:
            r["state"]="interrupted"
    return dict(account=profile.name,start=START,end=END,threshold=THRESHOLD,runs=result)


def prepare(profile,path,now,pool,*,backfill=False,rerun=False):
    if rerun and not backfill:
        raise ValueError("重跑仅供手动补录")
    local = datetime.fromtimestamp(now,ZONE)
    if backfill and (profile.name!="system" or local.date()>datetime.now(ZONE).date()):
        raise ValueError("只能补录系统账号截至今天的日报")
    if not backfill and not START <= local.strftime("%H:%M") <= END:
        return None
    day = local.date().isoformat()
    with closing(profile.connect()) as c:
        if not backfill and c.execute("SELECT 1 FROM turns WHERE research_day=?",(day,)).fetchone():
            return None
    with connect(path,offline=True) as c:
        progress = readiness(c,local)
        if not backfill and not progress["eligible"]:
            return None
        snapshot = c.execute("SELECT max(day) FROM snapshots WHERE day<=?",(day,)).fetchone()[0]
    question = (f"请按当前研究技能寻找截至北京时间 {day} 的 A 股真龙，写出完整的每日研究报告。"
                f"当前本地最新收盘快照为 {snapshot or '未更新'}。请用工具核实交易日和行情覆盖，注明实际数据日期。"
                "依据当时可得证据自主判断，说明关键判断、反证和后续可验证的条件，涉及个股请附代码。"
                "证据不足可以明确暂无真龙。休市或数据缺失时说明限制，不把历史行情当成今日行情。")
    if progress["missing"]:
        question += "本次采集未完整覆盖的项目有" + "、".join(progress["missing"]) + "。请说明对判断的影响。"
    elif not progress["total"]:
        question += "今日没有已完成的采集明细，请明确数据限制。"
    if backfill:
        question += ("这是历史补录，只使用研究截止日及以前已公开的证据。优先核实收盘快照、涨停梯队与同板块对照，"
                     "先聚合再精选少量字段，证据足够即撰写；缺项说明影响，不反复查询。"
                     "请用中文依次写结论、分析、数据完整性、风险，约 800 字。")
    q = Query(action="pi",day=day,question=question,report=True)
    args = prepare_agent(profile,q,pool,daily=dict(snapshot=snapshot,backfill=backfill,rerun=rerun,scheduled=None if backfill else local.strftime("%H:%M"),
                                                 progress=progress,timezone="Asia/Shanghai",
                                                 stale_seconds=runtime.daily_stale_seconds))
    if args:
        args[3]["LEADER_MARKET_DB"] = str(path)
    return args


async def once(profile,path,now,pool,*,backfill=False,rerun=False):
    args = await asyncio.to_thread(prepare,profile,path,now,pool,backfill=backfill,rerun=rerun)
    if not args:
        return False
    try:
        await complete(*args)
    except (Exception,asyncio.CancelledError):
        record = args[-1]
        if record.turn.get("error")=="运行中或连接已中断":
            record.turn["error"]="日报生成中断"
            record.save()
        raise
    return True


async def scheduler(profile,path,changed):
    pool = Pool(capacity=1,ttl=runtime.daily_idle_seconds)
    try:
        while True:
            changed.clear()
            try:
                await once(profile,path,int(time.time()),pool)
            except Exception:
                logging.exception("系统真龙日报执行异常")
            try:
                await asyncio.wait_for(changed.wait(),15)
            except asyncio.TimeoutError:
                pass
    finally:
        await pool.shutdown()


async def main():
    pool = Pool(capacity=1,ttl=runtime.daily_idle_seconds)
    profile = Profile("system",USERS)
    try:
        while START <= datetime.now(ZONE).strftime("%H:%M") <= END:
            now = int(time.time())
            if await once(profile,MARKET_DB,now,pool):
                return
            with closing(profile.connect()) as c:
                if c.execute("SELECT 1 FROM turns WHERE research_day=?",
                             (datetime.fromtimestamp(now,ZONE).date().isoformat(),)).fetchone():
                    return
            await asyncio.sleep(15)
    finally:
        await pool.shutdown()


if __name__=="__main__":
    asyncio.run(main())
