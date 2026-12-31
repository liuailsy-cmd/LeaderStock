"""单日重跑，保留已发布的历史版本。"""
import argparse
import asyncio
from datetime import date, datetime
import os

from database.paths import MARKET_DB, USERS
from database.repositories.profiles import Profile
from tools.agent.runtime import runtime
from tools.agent.sdk_pool import Pool
from tools.server.services import daily


async def run(day):
    os.environ["LEADER_AGENT"] = runtime.backfill_backend
    profile = Profile("system", USERS)
    pool = Pool(capacity=1, ttl=runtime.daily_idle_seconds)
    cutoff = datetime.combine(day, datetime.now(daily.ZONE).time(), daily.ZONE)
    print(f"{day} 开始重跑真龙日报，旧版本保留。")
    try:
        if not await daily.once(profile, MARKET_DB, int(cutoff.timestamp()), pool,
                                backfill=True, rerun=True):
            raise SystemExit("该日期已有进行中的任务或记录状态异常，本次未执行。")
        row = next(r for r in daily.published(profile, archive=True) if r["day"] == day.isoformat())
        print(f"{day} 已写入系统账号，报告 #{row['id']}。")
    finally:
        await pool.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("day", type=date.fromisoformat, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    if args.day > datetime.now(daily.ZONE).date():
        parser.error("不能选择北京时间未来日期")
    asyncio.run(run(args.day))
