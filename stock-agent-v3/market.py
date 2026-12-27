"""V3 market storage and data adapters. All timestamps use Shanghai time unless marked UTC."""
import json
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent
from market_adapters import db, snapshot as scan_market

DATABASE = ROOT / "data/market.sqlite"
SEED_DB = ROOT / "data/seed.sqlite"
INDEX = {"sh000001": "上证指数", "sz399001": "深证成指", "sz399006": "创业板指", "sh000300": "沪深300"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS bars(
 symbol TEXT, day TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL,
 source TEXT, fetched INTEGER, PRIMARY KEY(symbol,day));
CREATE TABLE IF NOT EXISTS feeds(
 source TEXT, params TEXT, fetched INTEGER, payload TEXT, PRIMARY KEY(source,params));
CREATE TABLE IF NOT EXISTS reviews(
 id INTEGER PRIMARY KEY, created INTEGER, payload TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS cooldown(source TEXT PRIMARY KEY, until INTEGER);
CREATE TABLE IF NOT EXISTS gaps(symbol TEXT, day TEXT, retry_at INTEGER, PRIMARY KEY(symbol,day));
CREATE VIEW IF NOT EXISTS daily_market AS
 WITH securities AS (
 SELECT day,lower(exchange)||code AS symbol,name,sector,price,pct FROM quotes
 )
 SELECT day,symbol,name,sector,price AS close,pct,open,high,low,volume FROM securities
 LEFT JOIN bars USING(day,symbol)
 UNION ALL
 SELECT day,symbol,NULL,NULL,close,NULL,open,high,low,volume FROM bars
 WHERE NOT EXISTS (SELECT 1 FROM securities s WHERE s.day=bars.day AND s.symbol=bars.symbol);
"""


def today():
    return datetime.now(timezone(timedelta(hours=8))).date()


def symbol(code):
    if code in INDEX:
        return code
    if not re.fullmatch(r"[034689]\d{5}", code):
        raise ValueError("股票用六位代码，指数用 " + str(INDEX))
    return ("sh" if code[0] == "6" else "bj" if code[0] in "489" else "sz") + code


def tencent(sym, start, end):
    r = requests.get("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get",
                     params={"param": f"{sym},day,{start},{end},640,"}, timeout=12)
    r.raise_for_status()
    return r.json()["data"][sym]["day"]


def realtime(codes):
    keys = ",".join(symbol(c) for c in codes)
    r = requests.get("https://qt.gtimg.cn/q=" + keys, timeout=10)
    r.raise_for_status()
    rows = []
    for line in r.content.decode("gb18030").split(";"):
        a = line.split("~")
        if len(a) > 38 and a[2] in codes:
            rows.append(dict(code=a[2], name=a[1], price=float(a[3] or 0) or None,
                             pct=float(a[32]) if a[32] else None, volume=float(a[6] or 0),
                             turnover=float(a[38]) if a[38] else None, timestamp=a[30]))
    return pd.DataFrame(rows)


def policies():
    url = "https://www.gov.cn/zhengce/"
    response = requests.get(url, timeout=10)
    response.raise_for_status()
    soup = BeautifulSoup(response.content.decode("utf8"), "html.parser")
    links = {}
    for a in soup.select('a[href*="content_"]'):
        link = urljoin(url, a["href"])
        if link.startswith(url) and a.get_text(strip=True):
            links[link] = a.get_text(strip=True)
    return pd.DataFrame([dict(title=t, url=u) for u,t in links.items()])


class Market:
    def __init__(self, conn, offline=False):
        self.c = conn
        self.offline = offline
        self.sources = []
        conn.executescript(SCHEMA)

    def snapshot(self, day=None, count=1):
        days = db.trading_days(self.c, day, count, self.offline)
        for d in days:
            if not self.c.execute("SELECT 1 FROM snapshots WHERE day=?", (d,)).fetchone() and SEED_DB.exists():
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

    def feed(self, name, ttl=3600, **kw):
        key = json.dumps(kw, sort_keys=True)
        # Lock before checking so concurrent pi calls share one upstream request.
        with self.c:
            self.c.execute("BEGIN IMMEDIATE")
            row = self.c.execute("SELECT fetched,payload FROM feeds WHERE source=? AND params=?", (name, key)).fetchone()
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
                self.c.execute("INSERT OR REPLACE INTO feeds VALUES (?,?,?,?)", (name, key, now, payload))
                row = (now, payload)
            if not row:
                raise ValueError("离线缺失 " + name)
            self.sources.append(dict(source=name, fetched=row[0], cached=not stale or self.offline,
                                     expired=bool(stale and self.offline), params=kw))
            return pd.DataFrame(json.loads(row[1]))

    def bars(self, code, start, end, period="day"):
        sym = symbol(code)
        if not 0 <= (date.fromisoformat(end) - date.fromisoformat(start)).days <= 730:
            raise ValueError("日线范围须在 0–730 天内")
        lo, hi = self.c.execute("SELECT min(day),max(day) FROM sessions").fetchone()
        if not lo or lo > start or hi < end:
            if self.offline:
                raise ValueError("本地交易日历不足，请缩短区间或联网补齐")
            db._calendar(self.c)
            lo, hi = self.c.execute("SELECT min(day),max(day) FROM sessions").fetchone()
            if not lo or lo > start or hi < end:
                raise ValueError("交易日历不覆盖请求范围")
        days = [r[0] for r in self.c.execute("SELECT day FROM sessions WHERE day BETWEEN ? AND ? ORDER BY day", (start, end))]
        if not days or end > today().isoformat():
            raise ValueError("超出交易日历范围或无交易日")
        sql = "SELECT day,open,high,low,close,volume FROM bars WHERE symbol=? AND day BETWEEN ? AND ? ORDER BY day"
        with self.c:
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
            raise ValueError(f"{sym} 缺少日线")
        if period != "day":
            group = pd.to_datetime(frame.day).dt.to_period({"week": "W", "month": "M"}[period])
            frame = frame.groupby(group).agg(dict(day="last", open="first", high="max", low="min",
                                                  close="last", volume="sum")).reset_index(drop=True)
        return frame


def initialize(m):
    if SEED_DB.exists():
        with db.connect(SEED_DB, True) as old, m.c:
            m.c.executemany("INSERT OR IGNORE INTO sessions VALUES (?,?)", old.execute("SELECT * FROM sessions"))
    latest = None
    if m.offline and SEED_DB.exists():
        with db.connect(SEED_DB, True) as old:
            latest = db.trading_days(old, None, 1, True)[0]
    days, _ = m.snapshot(latest, count=5)
    for code in INDEX:
        if list(m.bars(code, days[0], days[-1]).day) != days:
            raise ValueError("指数缺失 " + code)
    return dict(days=days, indices=INDEX, sources=m.sources)


if __name__ == "__main__":
    with db.connect(DATABASE) as conn:
        print(json.dumps(initialize(Market(conn, "--offline" in sys.argv)), ensure_ascii=False))
