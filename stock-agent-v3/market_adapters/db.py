"""公共行情库、交易日和表结构查看。"""

import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[1] / "data/market.sqlite"
SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(day TEXT PRIMARY KEY,previous TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots(day TEXT PRIMARY KEY,total INTEGER,digest TEXT,fetched TEXT);
CREATE TABLE IF NOT EXISTS quotes(day TEXT,code TEXT,name TEXT,sector TEXT,exchange TEXT,
    price REAL,pct REAL,PRIMARY KEY(day,code));
CREATE INDEX IF NOT EXISTS prices ON quotes(code,day);
CREATE TABLE IF NOT EXISTS history_cache(code TEXT,day TEXT,price REAL,pct REAL,fetched TEXT,
    PRIMARY KEY(code,day));
"""


@contextmanager
def connect(path=DEFAULT_DB, offline=False):
    path = Path(path).resolve()
    if not offline:
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(
        path.as_uri() + ("?mode=ro" if offline else "?mode=rwc"), uri=True, timeout=15
    )
    db.row_factory = sqlite3.Row
    try:
        if not offline:
            db.executescript(SCHEMA)
        yield db
    finally:
        db.close()


def trading_days(db, day, count, offline=False, as_of=None):
    """从本地交易日链回溯。显式指定的日期不平移到其他日期。"""
    now = datetime.now(timezone(timedelta(hours=8)))
    cutoff = now.date() - timedelta(days=int(now.hour < 15))
    if as_of:
        cutoff = min(cutoff, date.fromisoformat(as_of))
    if not 1 <= count <= 61:
        raise ValueError("交易日数量超出范围")
    if not day:
        while cutoff.weekday() > 4:
            cutoff -= timedelta(days=1)
        day = cutoff.isoformat()
        if offline:
            day = db.execute(
                "SELECT max(day) FROM snapshots WHERE day<=?", (day,)
            ).fetchone()[0]
        elif not db.execute(
            "SELECT day FROM sessions WHERE day=? UNION SELECT day FROM snapshots WHERE day=?",
            (day, day),
        ).fetchone():
            day = max((d for d in _calendar(db) if d <= day), default=None)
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
            _calendar(db)
            row = db.execute(sql, (days[-1],)).fetchone()
        if not row or row[0] >= days[-1]:
            raise ValueError(f"{days[-1]} 不是已知交易日或交易日历缺失")
        days.append(row[0])
    return days[::-1]


def _calendar(db):
    import akshare as ak

    dates = sorted(
        {d.isoformat() for d in ak.calendar_trade_date_hist_sina()["trade_date"]}
    )
    with db:
        db.executemany(
            "INSERT OR IGNORE INTO sessions VALUES (?,?)", zip(dates[1:], dates)
        )
    return dates
