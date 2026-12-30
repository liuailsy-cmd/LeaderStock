"""按北京时间逐日补录真龙日报。使用已配置的模型和搜索服务，可能计费。"""
import asyncio
import logging
import os
import sys
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from database.paths import MARKET_DB, USERS
from database.repositories.profiles import Profile
from tools.agent.sdk_pool import Pool
from tools.agent.runtime import runtime
from tools.server.services import daily


def completed(profile, start, end):
    return {r["day"] for r in daily.published(profile, archive=True)
            if start.isoformat() <= r["day"] <= end.isoformat()}


async def backfill(start, end, attempts):
    if not start <= end <= datetime.now(daily.ZONE).date() or attempts < 1:
        raise ValueError("请检查起止日期及尝试次数，截止日不能晚于北京时间今天")
    profile = Profile("system", USERS)
    pool = Pool(capacity=1, ttl=runtime.daily_idle_seconds)
    days = [start + timedelta(days=i) for i in range((end-start).days+1)]
    try:
        for attempt in range(1, attempts+1):
            done = completed(profile, start, end)
            if len(done) == len(days):
                break
            failures = 0
            for day in days:
                key = day.isoformat()
                if key in done:
                    continue
                logging.info("%s 开始补录，第 %d 次", key, attempt)
                cutoff = datetime.combine(day, datetime.now(daily.ZONE).time(), daily.ZONE)
                try:
                    ran = await daily.once(profile, MARKET_DB, int(cutoff.timestamp()), pool, backfill=True)
                    if not ran:
                        logging.info("%s 已完成或正在运行，跳过", key)
                        continue
                    if key not in completed(profile, start, end):
                        raise RuntimeError("日报未保存")
                    failures = 0
                    logging.info("%s 已写入系统账号", key)
                except Exception as exc:
                    with closing(profile.connect()) as c:
                        row = c.execute("""SELECT json_extract(body,'$.metrics.failure') FROM turns
                            WHERE research_day=? ORDER BY id DESC LIMIT 1""", (key,)).fetchone()
                    reason = (row and row[0]) or type(exc).__name__
                    logging.error("%s 补录失败 %s", key, reason)
                    failures += 1
                    if failures >= 3:
                        raise RuntimeError("连续失败三次，停止本轮。检查服务后可从已完成日期继续") from exc
                    if reason == "rate_limit":
                        await asyncio.sleep(60)
    finally:
        await pool.shutdown()
        done = completed(profile, start, end)
        missing = [d.isoformat() for d in days if d.isoformat() not in done]
        logging.info("已完成 %d/%d，未完成 %s", len(done), len(days), missing)
    return not missing


if __name__ == "__main__":
    start = date(2026, 12, 1)
    end = date(2026, 12, 29)
    attempts = 2  # 第一遍结束后只重试失败日期
    os.environ["LEADER_AGENT"] = runtime.backfill_backend
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                        handlers=[logging.FileHandler(USERS.parent/"backfill_daily.log", encoding="utf8"),
                                  logging.StreamHandler()])
    raise SystemExit(0 if asyncio.run(backfill(start, end, attempts)) else 1)
