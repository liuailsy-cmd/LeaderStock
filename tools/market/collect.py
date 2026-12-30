"""收盘后批量采集。每项独立提交，重试只处理缺项。"""
import json
import sqlite3
import sys
import time
from contextlib import closing
from datetime import date

import pandas as pd

from database.connection import connect
from database.migrations import initialize
from database.repositories import calendar, snapshots
from tools.market.store import Market
from tools.market.collection_log import logger
from tools.market.repair import LABELS, cooldown, cooling, repair
from tools.market.symbols import INDEX, symbol, today

DATED_FEEDS = {"stock_zt_pool_em", "stock_zt_pool_zbgc_em", "stock_lhb_detail_em", "stock_lhb_jgmmtj_em"}


def feeds(day):
    compact = day.replace("-", "")
    period = pd.Timestamp(day)
    report = (period - pd.offsets.QuarterEnd()).strftime("%Y%m%d")
    quarter = (period + pd.offsets.QuarterEnd(0)).strftime("%Y%m%d")
    interval = dict(start_date=compact, end_date=compact)
    return [
        ("涨停池", "stock_zt_pool_em", dict(date=compact), ["代码", "连板数", "换手率"]),
        ("炸板池", "stock_zt_pool_zbgc_em", dict(date=compact), ["代码"]),
        ("财报 " + report, "stock_yjbb_em", dict(date=report),
         ["股票代码", "净资产收益率", "净利润-同比增长", "营业总收入-营业总收入", "最新公告日期"]),
        ("业绩预告 " + quarter, "stock_yjyg_em", dict(date=quarter), ["股票代码", "公告日期", "预告类型"]),
        ("龙虎榜", "stock_lhb_detail_em", interval, ["代码"]),
        ("机构交易", "stock_lhb_jgmmtj_em", interval, ["代码"]),
        ("北向历史", "stock_hsgt_hist_em", dict(symbol="北向资金"), ["日期"]),
        ("财经快讯", "stock_news_global_cls", {}, ["标题", "内容"]),
        ("微博热点", "alternative_weibo_stock_report_js", {}, []),
        ("政策新闻", "gov_cn", {}, ["title"]),
        ("概念板块", "stock_board_concept_name_em", {}, ["板块名称"]),
        ("个股日线", "stock_zh_a_spot_em", {}, ["代码", "今开", "最高", "最低", "最新价", "成交量"]),
        ("主力资金", "stock_fund_flow_individual_rank_em", dict(indicator="今日"),
         ["代码", "今日主力净流入-净占比", "今日主力净流入-净额"]),
    ]


def save_bulk(c, day, name, frame):
    if day != today().isoformat():
        raise ValueError("实时接口无法补录其他日期")
    prices = dict(c.execute("SELECT code,price FROM quotes WHERE day=? AND price>0", (day,)))
    if not prices or frame["代码"].duplicated().any():
        raise ValueError("缺少收盘基准或证券代码重复")
    stock = frame.set_index("代码").reindex(list(prices))
    if name == "stock_zh_a_spot_em":
        stock = stock[["今开", "最高", "最低", "最新价", "成交量"]].dropna()
        stock = stock[(stock["成交量"] > 0) & (stock["最低"] > 0)
                      & (stock["最低"] <= stock[["今开", "最新价"]].min(axis=1))
                      & (stock["最高"] >= stock[["今开", "最新价"]].max(axis=1))]
        rows = [(symbol(k), day, *values, "东方财富不复权", int(time.time()))
                for k, *values in stock.itertuples(name=None) if abs(values[3] - prices[k]) < 0.001]
        sql = "INSERT OR REPLACE INTO bars VALUES (?,?,?,?,?,?,?,?,?)"
    else:
        stock = stock[["今日主力净流入-净占比", "今日主力净流入-净额"]].dropna()
        rows = [(day, *row) for row in stock.itertuples(name=None)]
        sql = "INSERT OR REPLACE INTO daily_flow VALUES (?,?,?,?)"
    if not rows:
        raise ValueError("没有有效记录")
    with c:
        c.executemany(sql, rows)
    if len(rows) < len(prices):
        raise ValueError(f"已入库 {len(rows)}/{len(prices)}，缺项含停牌或无有效值标的")
    return len(rows)


def fetch(c, day, name, params, columns):
    if day != today().isoformat() and name not in DATED_FEEDS:
        raise ValueError("该接口不支持按历史交易日补采，未写入其他日期的数据")
    # 上游请求在内存库执行，不在等待网络时锁住正式库。
    with closing(sqlite3.connect(":memory:")) as temp:
        frame = Market(temp, offline=False).feed(name, 0, as_of=day, **params)
        if frame.empty or not set(columns).issubset(frame.columns):
            raise ValueError("结果为空或字段不完整")
        if name in ("stock_zh_a_spot_em", "stock_fund_flow_individual_rank_em"):
            return save_bulk(c, day, name, frame)
        row = temp.execute("SELECT * FROM daily_feeds WHERE source=?", (name,)).fetchone()
        with c:
            c.execute("INSERT OR REPLACE INTO daily_feeds VALUES (?,?,?,?,?)", row)
        return len(frame)


def collect(c, day, previous):
    deadline = time.monotonic()+1650
    initialize(c, "market", "collection")
    if date.fromisoformat(day).weekday() >= 5:
        return None
    if not c.execute("SELECT 1 FROM sessions WHERE day=?", (day,)).fetchone():
        if (c.execute("SELECT max(day) FROM sessions").fetchone()[0] or "") < day:
            if max(calendar.refresh_calendar(c), default="") < day:
                raise ValueError("交易日历未更新")
        if not c.execute("SELECT 1 FROM sessions WHERE day=?", (day,)).fetchone():
            return None
    sources = feeds(day)
    labels = ["全市场收盘", *INDEX.values(), *(item[0] for item in sources)]
    results = {label:previous.get(label,dict(ok=False)) for label in labels}
    def checkpoint():
        # Keep the denominator fixed while slow per-stock requests are in flight.
        with c:
            c.execute("""UPDATE daily_collection SET items=?,updated=?
                         WHERE day=? AND state='running'""",
                      (json.dumps(results,ensure_ascii=False),int(time.time()),day))

    checkpoint()
    def check(label, action):
        if previous.get(label, {}).get("ok"):
            results[label] = previous[label]
            return
        try:
            count = action()
            results[label] = dict(ok=True, detail=f"{count} 条")
        except Exception as exc:
            logger().warning("%s %s %s: %s",day,label,type(exc).__name__,exc)
            if label in LABELS and ("RateLimit" in type(exc).__name__ or "限流" in str(exc)):
                cooldown(c,"push2")
                cooldown(c)
            results[label] = dict(ok=False)
        checkpoint()

    check("全市场收盘", lambda: len(snapshots.snapshot(c, day)[0]))
    market = Market(c, offline=False)
    def index(code):
        start = calendar.trading_days(c, day, 5, True)[0]
        bars = market.bars(code, start, day)
        if len(bars) != 5 or bars.day.iloc[-1] != day:
            raise ValueError("最近五个交易日指数未更新完整")
        return len(bars)
    for code, label in INDEX.items():
        check(label, lambda: index(code))
    for label, name, params, columns in sources:
        if label in LABELS and (day != today().isoformat() or cooling(c,"push2")):
            results[label] = previous.get(label,dict(ok=False))
            continue
        check(label, lambda: fetch(c, day, name, params, columns))
    repair(c,day,results,deadline,progress=lambda processed:checkpoint() if not processed else None)
    return results


if __name__ == "__main__":
    with connect() as conn:
        day = date.fromisoformat(sys.argv[1]).isoformat()
        previous = json.loads(sys.stdin.read())
        result = collect(conn, day, previous)
        print(json.dumps(result, ensure_ascii=False))
