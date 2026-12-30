from datetime import date, datetime, timedelta, timezone


def trading_days(db, day, count, offline=False, as_of=None):
    """从本地交易日链回溯。显式指定的日期不平移到其他日期。"""
    now = datetime.now(timezone(timedelta(hours=8)))
    cutoff = now.date() - timedelta(days=int(now.hour < 15))
    if as_of:
        cutoff = min(cutoff, date.fromisoformat(as_of))
    if not 1 <= count <= 61:
        raise ValueError("交易日数量超出范围")
    if offline and day == now.date().isoformat() and now.hour < 15:
        raise ValueError(f"{day} 尚未收盘，当日行情未更新")
    if not day:
        while cutoff.weekday() > 4:
            cutoff -= timedelta(days=1)
        day = cutoff.isoformat()
        if offline:
            day = db.execute(
                "SELECT max(day) FROM snapshots WHERE day<=?", (day,)
            ).fetchone()[0]
            if not day:
                raise ValueError("本地收盘行情未更新")
        elif not db.execute(
            "SELECT day FROM sessions WHERE day=? UNION SELECT day FROM snapshots WHERE day=?",
            (day, day),
        ).fetchone():
            day = max((d for d in refresh_calendar(db) if d <= day), default=None)
    if (
        not day
        or date.fromisoformat(day).isoformat() != day
        or day > cutoff.isoformat()
    ):
        raise ValueError("请指定不晚于截止日且已收盘的交易日 YYYY-MM-DD")
    days = [day]
    while len(days) < count:
        sql = "SELECT previous FROM sessions WHERE day=?"
        row = db.execute(sql, (days[-1],)).fetchone()
        if not row and not offline:
            refresh_calendar(db)
            row = db.execute(sql, (days[-1],)).fetchone()
        if not row or row[0] >= days[-1]:
            raise ValueError(f"{days[-1]} 不是已知交易日或交易日历缺失，数据未更新")
        days.append(row[0])
    return days[::-1]


def refresh_calendar(db):
    import akshare as ak

    dates = sorted(
        {d.isoformat() for d in ak.calendar_trade_date_hist_sina()["trade_date"]}
    )
    with db:
        db.executemany(
            "INSERT OR IGNORE INTO sessions VALUES (?,?)", zip(dates[1:], dates)
        )
    return dates
