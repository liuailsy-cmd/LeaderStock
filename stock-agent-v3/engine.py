import json
import re
import sys
from collections import Counter
from datetime import date, timedelta

import pandas as pd

from market import DATABASE, Market, db, symbol
from strategy import backtest, financial, indicators, review, screen


def records(df):
    return json.loads(df.to_json(orient="records", force_ascii=False))


def encode(value):
    if isinstance(value, pd.DataFrame):
        return records(value)
    return value.item()


def keywords(lines):
    counts = Counter()
    for line in lines:
        grams = set()
        for word in re.findall(r"[一-鿿]{2,}|[A-Za-z]{2,}", line):
            for n in range(2, 6):
                grams.update(word[i:i+n] for i in range(len(word)-n+1))
        counts.update(grams)
    return sorted(((s, n) for s,n in counts.items() if n > 1 and
                   not any(s != k and s in k and counts[k] == n for k in counts)),
                  key=lambda x: (-x[1], -len(x[0]), x[0]))[:20]


def run(m, tool, p):
    if tool == "search_metaso":
        from leader_providers import metaso_search
        return metaso_search(m, p["query"], p.get("day"))
    codes = p.get("codes", [])
    for code in codes:
        symbol(code)
    limit = p.get("limit", 20)
    errors = []

    def optional(name, action):
        try:
            return action()
        except Exception as exc:
            errors.append(f"{name}: {str(exc)[:180]}")
            return None

    def news(code, a, b):
        def fetch():
            f = m.feed("stock_news_em", 900, symbol=code)
            return records(f[f["发布时间"].str[:10].between(a,b)].head(8))
        return optional(code, fetch)

    if tool == "trade_review":
        return dict(**review(m, p.get("trades", []), news), errors=errors)
    if tool == "track_market_hotspots":
        cls = optional("财联社", lambda: m.feed("stock_news_global_cls", 300))
        social = optional("微博", lambda: m.feed("alternative_weibo_stock_report_js", 900))
        gov = optional("中国政府网", lambda: m.feed("gov_cn", 3600))
        titles = [] if cls is None else (cls["标题"].fillna("").where(cls["标题"].fillna("") != "", cls["内容"].str[:80])).tolist()
        policy = [s for s in titles if re.search("印发|政策|国务院|发改委|证监会|财政部|央行|工信部", s)]
        hot = [] if social is None else records(social.head(limit))
        official = [] if gov is None else records(gov.head(limit))
        return dict(headlines=titles[-limit:], policy_mentions=policy[-limit:], policies=official, weibo=hot,
                    keywords=keywords(titles+[r["title"] for r in official]+[str(r.get("name","")) for r in hot]), errors=errors)
    if tool == "get_realtime_quotes" and not p.get("day") and not m.offline:
        if codes:
            f = m.feed("tencent_quotes", 30, codes=sorted(set(codes)))
            return dict(mode="latest", rows=f, missing=sorted(set(codes)-set(f.code)))
        f = optional("实时全盘", lambda: m.feed("stock_zh_a_spot_em", 30))
        if f is not None:
            f = f.rename(columns={"代码":"code", "名称":"name", "最新价":"price", "涨跌幅":"pct",
                                  "成交量":"volume", "换手率":"turnover"})
            return dict(mode="latest", rows=f.nlargest(limit, "pct")[["code","name","price","pct","volume","turnover"]],
                        breadth=dict(total=len(f), up=int((f.pct>0).sum()), down=int((f.pct<0).sum())))
    if tool == "get_sector_stocks" and p.get("kind") == "concept":
        sector = p.get("sector")
        f = (m.feed("stock_board_concept_cons_em", 900, symbol=sector)
             if sector else m.feed("stock_board_concept_name_em", 900))
        return dict(total=len(f), rows=f.iloc[p.get("offset",0):][:limit])

    day = db.trading_days(m.c, p.get("day"), 1, m.offline)[0]
    dt = date.fromisoformat(day)
    compact = day.replace("-", "")
    report = p.get("report") or (pd.Timestamp(day)-pd.offsets.QuarterEnd()).strftime("%Y%m%d")

    def pool(d):
        return m.feed("stock_zt_pool_em", 86400, date=d.replace("-", ""))

    if tool in ("get_history_kline", "calculate_ta_indicators", "run_backtest"):
        start = p.get("start") or (dt-timedelta(days=365)).isoformat()
        out = {}
        for code in codes:
            f = m.bars(code, start, day, p.get("period", "day"))
            if tool != "get_history_kline":
                f = indicators(f)
            if tool == "run_backtest":
                if m.sources[-1]["missing"]:
                    raise ValueError("回测区间日线不完整")
                strategy = p.get("strategy", "breakout")
                if strategy == "first_limit":
                    if len(f) > 30:
                        raise ValueError("首板仅支持最近可用涨停池，单次最多30交易日")
                    f["sealed"] = [code in set(pool(d)["代码"]) for d in f.day]
                out[code] = backtest(f, strategy, p.get("cost_bps", 20))
            else:
                out[code] = f.tail(limit)
        return out
    if tool == "analyze_limit_up":
        f = pool(day)
        broken = optional("炸板池", lambda: m.feed("stock_zt_pool_zbgc_em", 86400, date=compact))
        n = None if broken is None else len(broken)
        return dict(day=day, sealed=len(f), broken=n, height=int(f["连板数"].max()),
                    seal_rate=None if n is None else len(f)/(len(f)+n),
                    break_rate=None if n is None else n/(len(f)+n),
                    leaders=f.sort_values(["连板数","换手率"], ascending=False).head(limit), errors=errors)
    if tool == "get_financial_metrics":
        f = financial(m, report)
        f = f[f.published.str[:10] <= day]
        return dict(report=report, rows=f[f.code.isin(codes)], missing=sorted(set(codes)-set(f.code)))
    if tool == "get_money_flow":
        def individual(code):
            f = m.feed("stock_fund_flow_individual_hist_em", 600, symbol=code, market=symbol(code)[:2])
            return f[f["日期"].str[:10] <= day].tail(limit)
        def board(name):
            f = m.feed(name, 21600, start_date=compact, end_date=compact)
            return f[f["代码"].isin(codes)].filter(regex="^(?!上榜后)")
        def north():
            f = m.feed("stock_hsgt_hist_em", 21600, symbol="北向资金")
            return f[f["日期"].str[:10] <= day].sort_values("日期").tail(limit)
        return dict(day=day, main={c:optional(c, lambda: individual(c)) for c in codes},
                    north_market=optional("北向市场", north),
                    lhb=optional("龙虎榜", lambda: board("stock_lhb_detail_em")),
                    institutions=optional("机构", lambda: board("stock_lhb_jgmmtj_em")), errors=errors)

    _, q = m.snapshot(day)
    if codes:
        q = q[q.code.isin(codes)]
    if tool == "get_realtime_quotes":
        q = q.copy()
        q["volume"] = q["turnover"] = None
        return dict(day=day, mode="close_only", errors=errors, rows=q.nlargest(len(codes) or limit, "pct"),
                    missing=sorted(set(codes)-set(q.code)),
                    breadth=dict(total=len(q), up=int((q.pct>0).sum()), down=int((q.pct<0).sum())))
    if tool == "get_sector_stocks":
        if p.get("sector"):
            f = q[q.sector == p["sector"]].sort_values("pct", ascending=False)
        else:
            f = q.groupby("sector").agg(count=("code","size"), mean_pct=("pct","mean")).reset_index().sort_values("mean_pct", ascending=False)
        return dict(day=day, total=len(f), rows=f.iloc[p.get("offset",0):][:limit])
    if tool == "multi_factor_screening":
        weights = p.get("weights", dict(technical=40, financial=30, flow=30))
        if weights.get("flow") and codes:
            q = q.copy()
            for code in codes:
                f = m.feed("stock_fund_flow_individual_hist_em", 600, symbol=code, market=symbol(code)[:2])
                v = f.loc[f["日期"].str[:10] == day, "主力净流入-净占比"]
                q.loc[q.code == code, "main_pct"] = v.iloc[-1] if len(v) else None
        return screen(m, q, day, weights, report, limit, p.get("min_roe"))
    if tool == "risk_filter":
        result = {}
        quarter = pd.Timestamp(day)+pd.offsets.QuarterEnd(0)
        forecasts = optional("业绩预告", lambda: m.feed("stock_yjyg_em", 21600, date=quarter.strftime("%Y%m%d")))
        for code in codes:
            names = q[q.code == code].name.tolist()
            flags = [n for n in names if re.search("ST|退", n, re.I)]
            if forecasts is not None:
                rows = forecasts[(forecasts["股票代码"] == code) & (forecasts["公告日期"].str[:10] <= day)]
                flags += [s for s in rows["预告类型"].dropna() if re.search("亏|预减", s)]
            a = optional(code, lambda: m.feed("stock_zh_a_disclosure_report_cninfo", 3600, symbol=code,
                         start_date=(dt-timedelta(days=90)).strftime("%Y%m%d"), end_date=compact))
            if a is not None:
                flags += [s for s in a["公告标题"] if re.search("减持|问询|立案|预亏|退市|风险警示|亏损|处罚", s)]
            incomplete = not names or a is None or forecasts is None or any(s.get("expired") for s in m.sources)
            result[code] = dict(flags=flags, status="veto" if flags else "unknown" if incomplete else "pass")
        return dict(day=day, results=result, errors=errors)
    raise ValueError("未知工具")


if __name__ == "__main__":
    params = json.load(sys.stdin)
    with db.connect(DATABASE) as conn:
        market = Market(conn, params.get("offline", False))
        data = run(market, sys.argv[1], params)
        print(json.dumps(dict(data=data, sources=market.sources), ensure_ascii=False, default=encode, allow_nan=False))
