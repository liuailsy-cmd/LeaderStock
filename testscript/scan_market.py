"""按上海时间逐日采集全市场收盘快照。起止日期均包含在内。"""
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database.connection import connect
from database.paths import MARKET_DB
from database.repositories import calendar, snapshots
from database.migrations import initialize


def sessions(db, start, end, check_only):
    """Verify the previous-day links, including the edges of the requested range."""
    def covered():
        first, last = db.execute("SELECT min(day),max(day) FROM sessions").fetchone()
        if not first or start < first or end > last:
            return None
        rows = db.execute("""
            SELECT day,previous FROM sessions
            WHERE day>=? AND day<=(SELECT min(day) FROM sessions WHERE day>=?)
            ORDER BY day
        """, (start, end)).fetchall()
        days = []
        previous = db.execute("SELECT max(day) FROM sessions WHERE day<?", (start,)).fetchone()[0]
        for day, link in rows:
            if link >= day or (previous and link != previous):
                return None
            if day <= end:
                days.append(day)
            previous = day
        return days

    days = covered()
    if days is None and not check_only:
        print("本地交易日历缺失或不连续，正在更新日历…")
        calendar.refresh_calendar(db)
        days = covered()
    if days is None:
        raise ValueError("交易日历未完整覆盖指定区间，无法确认所有交易日")
    return days


def scan(db, start, end, check_only=False):
    if start > end:
        raise ValueError("开始日期不能晚于结束日期")
    now = datetime.now(timezone(timedelta(hours=8)))
    cutoff = now.date() - timedelta(days=int(now.hour < 15))
    if end > cutoff:
        print(f"已跳过未收盘及未来日期，截止 {cutoff}")
        end = cutoff
    if start > end:
        print("范围内没有已收盘的交易日。")
        return 0
    days = sessions(db, start.isoformat(), end.isoformat(), check_only)
    print(f"{start} 至 {end}，共 {len(days)} 个交易日")
    added = cached = count = 0
    failures = []
    for i, day in enumerate(days, 1):
        print(f"[{i}/{len(days)}] {day}", end=" ", flush=True)
        try:
            rows, meta = snapshots.snapshot(db, day, offline=check_only)
        except Exception as exc:
            failures.append(day)
            print(f"失败 · {type(exc).__name__} {str(exc)[:200]}")
        else:
            if meta["cached"]:
                cached += 1
                label = "已校验"
            else:
                added += 1
                label = "已入库"
            count += len(rows)
            print(f"{label} · {len(rows)} 条")
            if meta["cached"]:
                continue
        if not check_only and i < len(days):
            time.sleep(1)
    print(f"新增 {added} 天，已有 {cached} 天，失败 {len(failures)} 天，校验通过 {count} 条")
    if failures:
        print("未完成日期：" + "、".join(failures), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    # 修改这里的起止日期后直接运行，包含首尾两个交易日。
    start_date = "2026-12-01"
    end_date = "2026-12-25"
    check_only = False  # 改为 True 时只校验已有数据，不联网、不写库。

    print(f"数据库 {MARKET_DB}")
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        if start > end:
            raise ValueError("开始日期不能晚于结束日期")
        with connect(MARKET_DB, offline=check_only) as db:
            if not check_only:
                initialize(db, "market")
            status = scan(db, start, end, check_only)
        sys.exit(status)
    except KeyboardInterrupt:
        print("\n已停止。已提交的日期保留，重新运行可继续补采。", file=sys.stderr)
        sys.exit(130)
    except Exception as exc:
        print(f"扫描失败 · {exc}", file=sys.stderr)
        sys.exit(1)
