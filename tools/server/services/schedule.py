"""北京时间内置任务，行情采集与系统日报独立调度。"""
import asyncio
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from database.connection import connect
from database.migrations import initialize
from database.paths import ROOT, USERS, MARKET_DB
from database.repositories.profiles import Profile
from tools.server.services import daily
from tools.market.collection_log import logger
from tools.server.services.progress import public_items

ZONE = timezone(timedelta(hours=8))
START = "16:30"
TIMEOUT = 1800
MAX_RETRIES = 5
RETRY_SECONDS = 30*60


def setup(path):
    with connect(path) as c:
        initialize(c, "collection", "market")
        with c:
            c.execute("""UPDATE daily_collection SET due=updated+?
                         WHERE state='retry' AND due>updated+?""",(RETRY_SECONDS,RETRY_SECONDS))


def claim(path, now):
    local = datetime.fromtimestamp(now, ZONE)
    day = local.date().isoformat()
    with connect(path) as c, c:
        c.execute("BEGIN IMMEDIATE")
        # 子进程超时前不重复启动。服务异常退出时也计入尝试次数。
        for row in c.execute("SELECT day,attempts FROM daily_collection WHERE state='running' AND due<=?",(now,)):
            logger().warning("%s 第%d次采集中断",*row)
        c.execute("""UPDATE daily_collection SET state=CASE WHEN attempts>? THEN 'failed' ELSE 'retry' END,
                     due=CASE WHEN attempts>? THEN NULL ELSE due+? END,message=''
                     WHERE state='running' AND due<=?""", (MAX_RETRIES, MAX_RETRIES, RETRY_SECONDS, now))
        # Leave the 16:30 slot free for today's bulk feeds before starting older repairs.
        start = datetime.fromisoformat(day+"T"+START).replace(tzinfo=ZONE).timestamp()
        today_first = now>=start and not c.execute("SELECT 1 FROM daily_collection WHERE day=?",(day,)).fetchone()
        row = None if today_first or 0<start-now<TIMEOUT+60 else c.execute(
            "SELECT * FROM daily_collection WHERE state='retry' AND due<=? ORDER BY day DESC LIMIT 1",
            (now,)).fetchone()
        if row:
            day = row["day"]
            c.execute("""UPDATE daily_collection SET state='running',attempts=attempts+1,
                         updated=?,due=?,message='' WHERE day=?""", (now, now+TIMEOUT+60, day))
        elif local.strftime("%H:%M") >= START:
            added = c.execute("INSERT OR IGNORE INTO daily_collection VALUES (?,'running',1,?,?,'{}','')",
                              (day, now, now+TIMEOUT+60))
            if not added.rowcount:
                return None
        else:
            return None
        return dict(c.execute("SELECT * FROM daily_collection WHERE day=?", (day,)).fetchone())


def finish(path, job, now, items, error=""):
    if error:
        logger().error("%s 第%d次采集 %s",job["day"],job["attempts"],error)
    due = None
    if items is None and not error:
        state = "closed"
    elif items and all(x["ok"] for x in items.values()) and not error:
        state = "done"
    elif job["attempts"] <= MAX_RETRIES:
        state, due = "retry", now + RETRY_SECONDS
    else:
        state = "failed"
    with connect(path) as c, c:
        c.execute("""UPDATE daily_collection SET state=?,updated=?,due=?,items=?,message=?
                     WHERE day=? AND attempts=? AND state='running'""",
                  (state, now, due, json.dumps(items or {}, ensure_ascii=False), "",
                   job["day"], job["attempts"]))


def status(path):
    with connect(path, offline=True) as c:
        rows = [(row,public_items(c,row)) for row in c.execute("SELECT * FROM daily_collection ORDER BY day DESC LIMIT 7")]
    runs = []
    for row,items in rows:
        runs.append(dict(day=row["day"], state=row["state"], retries=max(0,row["attempts"]-1),
                         updated=row["updated"], retry_at=row["due"] if row["state"] == "retry" else None,
                         items=items, total=len(items),
                         complete=sum(x["ok"] for x in items.values())))
    return dict(start=START, runs=runs)


async def attempt(path, job):
    previous = json.loads(job["items"])
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-X", "utf8", "-m", "tools.market.collect", job["day"],
            cwd=ROOT, env={**os.environ, "LEADER_MARKET_DB":str(path)},
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        out, err = await asyncio.wait_for(proc.communicate(job["items"].encode()), TIMEOUT)
        if proc.returncode:
            raise ValueError(err.decode(errors="replace").strip() or f"采集进程退出 {proc.returncode}")
        result = json.loads(out.decode().strip().splitlines()[-1])
    except (Exception, asyncio.CancelledError) as exc:
        if proc and proc.returncode is None:
            proc.kill()
            await proc.wait()
        reason = "采集超时" if isinstance(exc, TimeoutError) else str(exc) or "服务中断"
        with connect(path,offline=True) as c:
            row = c.execute("SELECT items FROM daily_collection WHERE day=?",(job["day"],)).fetchone()
            if row:
                previous = json.loads(row["items"])
        finish(path, job, int(time.time()), previous, reason)
        if isinstance(exc, asyncio.CancelledError):
            raise
    else:
        finish(path, job, int(time.time()), result)


async def scheduler(path,changed):
    while True:
        try:
            job = await asyncio.to_thread(claim, path, int(time.time()))
            if job:
                await attempt(path, job)
                changed.set()
                continue
        except Exception:
            logger().exception("定时采集调度异常")
        await asyncio.sleep(30)


def attach(app, path, enabled=True, daily_enabled=None):
    if daily_enabled is None:
        daily_enabled = enabled
    setup(path)
    system = Profile("system",USERS if path==MARKET_DB else path.parent/"users")

    @app.get("/api/v3/daily")
    def publication(request:Request, archive:bool=False):
        rows = daily.published(system,archive=archive)
        seen = app.state.accounts.daily_seen(request.state.profile.name)
        return dict(reports=rows,notice=rows[0] if rows and rows[0]["version"]!=seen else None)

    @app.get("/api/v3/daily/{report_id}")
    def article(report_id:int):
        rows = daily.published(system,report_id=report_id)
        if not rows:
            raise HTTPException(404,"暂无该日报")
        report = rows[0]
        report["breadth"] = daily.market_breadth(path,report["snapshot"])
        return report

    @app.get("/api/v3/daily/{report_id}/sources/{number}")
    def daily_source(report_id:int,number:int):
        from database.repositories.sources import source_detail
        if not daily.published(system,report_id=report_id):
            raise HTTPException(404,"暂无该日报")
        return source_detail(system,report_id,number)

    @app.post("/api/v3/daily/seen")
    def seen(request:Request,body:dict):
        rows = daily.published(system)
        if not rows or body.get("version")!=rows[0]["version"]:
            raise HTTPException(409,"日报已更新")
        app.state.accounts.acknowledge_daily(request.state.profile.name,rows[0]["version"])
        return dict(saved=True)

    @app.get("/api/v3/tasks")
    def tasks():
        result = status(path)
        if system:
            result["daily"] = daily.reports(system)
            with connect(path,offline=True) as c:
                result["daily"]["progress"] = daily.readiness(c,datetime.now(ZONE))
        return result

    if enabled or daily_enabled:
        async def start():
            changed = asyncio.Event()
            app.state.jobs = []
            if enabled:
                app.state.jobs.append(asyncio.create_task(scheduler(path,changed)))
            if daily_enabled:
                app.state.jobs.append(asyncio.create_task(daily.scheduler(system,path,changed)))

        async def stop():
            for job in app.state.jobs:
                job.cancel()
            await asyncio.gather(*app.state.jobs, return_exceptions=True)

        app.router.add_event_handler("startup", start)
        app.router.add_event_handler("shutdown", stop)
