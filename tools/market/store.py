"""Cache-first market access for all research tools."""
import json
import os
import time
from datetime import date

import pandas as pd

from database.paths import DATA, MARKET_DB as DATABASE
from database import connection as db
from database.migrations import initialize as ensure_schema
from database.repositories import calendar, snapshots as scan_market
from tools.market.symbols import INDEX, symbol, today
from tools.providers.tencent import tencent, realtime
from tools.providers.government import policies

SEED_DB = DATA/"seed.sqlite"


def has_seed():
    return not os.getenv("LEADER_MARKET_DB") and SEED_DB.exists()


class Market:
    def __init__(self, conn, offline=False):
        self.c = conn
        self.offline = offline
        self.sources = []
        ensure_schema(conn,"market")

    def snapshot(self, day=None, count=1):
        days = calendar.trading_days(self.c, day, count, self.offline)
        for d in days:
            if not self.c.execute("SELECT 1 FROM snapshots WHERE day=?", (d,)).fetchone() and has_seed():
                with db.connect(SEED_DB, offline=True) as old:
                    if old.execute("SELECT 1 FROM snapshots WHERE day=?", (d,)).fetchone():
                        rows, meta = scan_market.snapshot(old, d, True)
                        with self.c:
                            self.c.execute("INSERT OR IGNORE INTO snapshots VALUES (?,?,?,?)",
                                           (d, len(rows), meta["digest"], meta["fetched"]))
                            self.c.executemany("INSERT OR IGNORE INTO quotes VALUES (?,?,?,?,?,?,?)",
                                               [(d, *q.values()) for q in rows])
            rows, meta = scan_market.snapshot(self.c, d, self.offline)
            self.sources.append({"source": "东方财富日表", **meta})
        return days, pd.DataFrame(rows)

    def feed(self, name, ttl=3600, *, as_of=None, **kw):
        day = date.fromisoformat(as_of).isoformat() if as_of else today().isoformat()
        key = json.dumps(kw, sort_keys=True)
        # Lock before checking so concurrent pi calls share one upstream request.
        with self.c:
            if not self.offline:
                self.c.execute("BEGIN IMMEDIATE")
            row = self.c.execute("SELECT fetched,payload FROM daily_feeds WHERE day=? AND source=? AND params=?", (day, name, key)).fetchone()
            now = int(time.time())
            stale = not row or now - row[0] >= ttl
            if stale and not self.offline:
                if name == "tencent_quotes":
                    data = realtime(kw["codes"])
                elif name == "gov_cn":
                    data = policies()
                else:
                    import akshare as ak
                    bulk = name in ("stock_zh_a_spot_em","stock_fund_flow_individual_rank_em")
                    if bulk and self.c.execute("SELECT 1 FROM cooldown WHERE source='push2' AND until>?", (now,)).fetchone():
                        raise ValueError("push2 限流冷却中")
                    try:
                        data = getattr(ak, name)(**kw)
                    except Exception:
                        if bulk:
                            self.c.execute("INSERT OR REPLACE INTO cooldown VALUES ('push2',?)", (now+600,))
                            self.c.commit()
                        raise
                if data.empty:
                    raise ValueError(name + " 无数据")
                payload = data.to_json(orient="records", date_format="iso", force_ascii=False)
                self.c.execute("INSERT OR REPLACE INTO daily_feeds VALUES (?,?,?,?,?)", (day, name, key, now, payload))
                row = (now, payload)
            if not row:
                raise ValueError(f"{day} 数据未更新 · {name}")
            self.sources.append(dict(source=name, day=day, fetched=row[0], cached=not stale or self.offline,
                                     expired=bool(stale and self.offline and day == today().isoformat()), params=kw))
            return pd.DataFrame(json.loads(row[1]))

    def daily_flow(self, day, code=None, limit=1):
        if code:
            rows = self.c.execute("SELECT day,main_pct,amount FROM daily_flow WHERE code=? AND day<=? "
                                  "ORDER BY day DESC LIMIT ?", (code, day, limit)).fetchall()
            frame = pd.DataFrame(rows[::-1], columns=["日期", "主力净流入-净占比", "主力净流入-净额"])
        else:
            rows = self.c.execute("SELECT code,main_pct FROM daily_flow WHERE day=?", (day,)).fetchall()
            frame = pd.DataFrame(rows, columns=["code", "main_pct"])
        if rows:
            self.sources.append(dict(source="本地主力资金", day=day, cached=True))
        return frame

    def bars(self, code, start, end, period="day"):
        sym = symbol(code)
        if not 0 <= (date.fromisoformat(end) - date.fromisoformat(start)).days <= 730:
            raise ValueError("日线范围须在 0–730 天内")
        lo, hi = self.c.execute("SELECT min(day),max(day) FROM sessions").fetchone()
        if not lo or lo > start or hi < end:
            if self.offline:
                raise ValueError("交易日历未更新，请检查定时任务")
            calendar.refresh_calendar(self.c)
            lo, hi = self.c.execute("SELECT min(day),max(day) FROM sessions").fetchone()
            if not lo or lo > start or hi < end:
                raise ValueError("交易日历不覆盖请求范围")
        days = [r[0] for r in self.c.execute("SELECT day FROM sessions WHERE day BETWEEN ? AND ? ORDER BY day", (start, end))]
        if not days or end > today().isoformat():
            raise ValueError("超出交易日历范围或无交易日")
        sql = "SELECT day,open,high,low,close,volume FROM bars WHERE symbol=? AND day BETWEEN ? AND ? ORDER BY day"
        with self.c:
            if not self.offline:
                self.c.execute("BEGIN IMMEDIATE")
            rows = self.c.execute(sql, (sym, start, end)).fetchall()
            missing = set(days) - {r[0] for r in rows}
            if missing and not self.offline:
                # Only request contiguous gaps.
                gap = []
                pending = missing - {r[0] for r in self.c.execute(
                    "SELECT day FROM gaps WHERE symbol=? AND retry_at>?", (sym, int(time.time())))}
                for d in days + [None]:
                    if d in pending:
                        gap.append(d)
                    elif gap:
                        for raw in tencent(sym, gap[0], gap[-1]):
                            dt = raw[0]
                            if dt not in missing:
                                continue
                            o, c, h, l, v = map(float, raw[1:6])
                            if not (0 < l <= min(o, c) <= max(o, c) <= h and v >= 0):
                                raise ValueError("OHLCV 异常")
                            self.c.execute("INSERT INTO bars VALUES (?,?,?,?,?,?,?,?,?)",
                                           (sym, dt, o, h, l, c, v, "腾讯不复权", int(time.time())))
                            missing.remove(dt)
                        self.c.executemany("INSERT OR REPLACE INTO gaps VALUES (?,?,?)",
                                           [(sym, x, int(time.time())+3600) for x in gap if x in missing])
                        gap = []
        frame = pd.read_sql_query(sql, self.c, params=(sym, start, end))
        self.sources.append(dict(source="腾讯不复权", symbol=sym, cached_rows=len(rows), missing=sorted(missing)))
        if frame.empty:
            raise ValueError(f"{sym} 日线未更新")
        if period != "day":
            group = pd.to_datetime(frame.day).dt.to_period({"week": "W", "month": "M"}[period])
            frame = frame.groupby(group).agg(dict(day="last", open="first", high="max", low="min",
                                                  close="last", volume="sum")).reset_index(drop=True)
        return frame


def initialize(m):
    if has_seed():
        with db.connect(SEED_DB, True) as old, m.c:
            m.c.executemany("INSERT OR IGNORE INTO sessions VALUES (?,?)", old.execute("SELECT * FROM sessions"))
    latest = None
    if m.offline and has_seed():
        with db.connect(SEED_DB, True) as old:
            latest = calendar.trading_days(old, None, 1, True)[0]
    days, _ = m.snapshot(latest, count=5)
    for code in INDEX:
        if list(m.bars(code, days[0], days[-1]).day) != days:
            raise ValueError("指数缺失 " + code)
    return dict(days=days, indices=INDEX, sources=m.sources)
