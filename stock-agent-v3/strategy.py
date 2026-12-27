import json
import os
import time

import pandas as pd


def indicators(f):
    c = f.close
    for n in (5, 10, 20, 60):
        f[f"ma{n}"] = c.rolling(n).mean()
    f["dif"] = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    f["dea"] = f.dif.ewm(span=9, adjust=False).mean()
    f["macd"] = 2 * (f.dif - f.dea)
    f["golden_cross"] = (f.dif > f.dea) & (f.dif.shift() <= f.dea.shift())
    delta = c.diff()
    up = delta.clip(lower=0).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    absolute = delta.abs().ewm(alpha=1/14, min_periods=14, adjust=False).mean()
    f["rsi14"] = 100 * up / absolute
    width = 2 * c.rolling(20).std(ddof=0)
    f["boll_upper"], f["boll_lower"] = f.ma20 + width, f.ma20 - width
    f["bull"] = ((f.ma5 > f.ma10) & (f.ma10 > f.ma20)).where(f.ma20.notna())
    f["volume_ratio"] = f.volume / f.volume.shift().rolling(5).mean()
    f["breakout"] = ((c > f.high.shift().rolling(20).max()) & (f.volume_ratio > 1.5)).where(f.ma20.shift().notna())
    return f


def financial(m, report):
    return m.feed("stock_yjbb_em", 86400, date=report).rename(columns={
        "股票代码": "code", "净资产收益率": "roe", "净利润-同比增长": "growth",
        "营业总收入-营业总收入": "revenue", "最新公告日期": "published"
    })[["code", "roe", "growth", "revenue", "published"]]


def screen(m, q, day, weights, report, limit, min_roe=None):
    if set(weights) - {"technical", "financial", "flow"} or min(weights.values(), default=-1) < 0 or sum(weights.values()) <= 0:
        raise ValueError("权重必须非负且总和大于零")
    total = len(q)
    q = q[~q.name.str.contains("ST|退", case=False)].dropna(subset=["price", "pct"]).copy()
    q["technical"] = q.pct.rank(pct=True)
    if weights.get("financial") or min_roe is not None:
        f = financial(m, report)
        q = q.merge(f[f.published.str[:10] <= day], on="code", validate="1:1")
        q["financial"] = (q.roe.rank(pct=True) + q.growth.rank(pct=True)) / 2
        if min_roe is not None:
            q = q[q.roe >= min_roe].copy()
    warning = None
    if weights.get("flow") and "main_pct" not in q:
        if day != m.snapshot()[0][-1]:
            raise ValueError("历史筛选不能使用最新资金榜")
        try:
            f = m.feed("stock_fund_flow_individual_rank_em", 300, indicator="今日")
            f = f.rename(columns={"代码": "code", "今日主力净流入-净占比": "main_pct"})
            q = q.merge(f[["code", "main_pct"]], on="code", validate="1:1")
        except Exception as exc:
            if not (weights.get("technical") or weights.get("financial")):
                raise
            warning = "资金缺失，已按剩余权重重算：" + str(exc)[:140]
            weights = dict(weights, flow=0)
    if weights.get("flow"):
        q["flow"] = q.main_pct.rank(pct=True)
    q["score"] = sum(q[k] * w for k, w in weights.items() if w) * 100 / sum(weights.values())
    ranked = q.dropna(subset=["score"]).sort_values(["score", "code"], ascending=[False, True])
    return dict(day=day, universe=total, eligible=len(ranked), weights=weights, report=report, warning=warning,
                pending="公告风控及资金榜时点需复核", rows=ranked.head(limit))


def backtest(f, strategy, cost):
    # Signal after close, next open entry, following open exit (T+1).
    if cost < 0 or cost >= 10000:
        raise ValueError("双边合计成本需在 [0,10000) 基点")
    if strategy == "breakout":
        signal = f.breakout.eq(True)
    elif strategy == "first_limit":
        if "sealed" not in f:
            raise ValueError("需要涨停池")
        signal = f.sealed & f.sealed.shift().eq(False)
    else:
        signal = f.golden_cross & f.ma20.notna()
    trades = []
    skipped = 0
    for i in range(len(f)-2):
        if not signal.iloc[i]:
            continue
        buy, sell = f.iloc[i+1], f.iloc[i+2]
        if buy.high == buy.low or sell.high == sell.low or min(buy.volume, sell.volume) <= 0:
            skipped += 1
            continue
        trades.append(dict(signal=f.day.iloc[i], buy=buy.day, sell=sell.day,
                           net=sell.open / buy.open - 1 - cost/10000))
    p = pd.Series([t["net"] for t in trades], dtype=float)
    equity = pd.concat([pd.Series([1.]), (1+p).cumprod()], ignore_index=True)
    return dict(sample=len(p), skipped=skipped, win_rate=(p > 0).mean() if len(p) else None,
                payoff=-p[p > 0].mean()/p[p < 0].mean() if (p < 0).any() and (p > 0).any() else None,
                max_drawdown=(1-equity/equity.cummax()).max() if len(p) else None,
                total_return=equity.iloc[-1]-1 if len(p) else None, trades=trades,
                assumptions="信号后次日开盘买，再次日开盘卖。不复权，按交易结束净值算回撤。一字或零量样本剔除，可能偏乐观。")


def review(m, trades, news):
    results = []
    for t in trades:
        code, a, b = t["code"], t["buy_day"], t["sell_day"]
        if a >= b or min(t["buy"], t["sell"], t["qty"]) <= 0 or t.get("fees", 0) < 0:
            raise ValueError("交易日期、价格、费用或数量错误")
        def change(sym):
            bars = m.bars(sym, a, b)
            if bars.day.iloc[0] != a or bars.day.iloc[-1] != b:
                raise ValueError("成交日缺少行情")
            return bars.close.iloc[-1]/bars.close.iloc[0]-1
        stock, index = change(code), change("sh000300")
        pnl = (t["sell"]-t["buy"])*t["qty"]-t.get("fees", 0)
        net = pnl/(t["buy"]*t["qty"])
        results.append(dict(**t, pnl=pnl, net=net, market=index, relative=stock-index,
                            execution_and_fees=net-stock, events=news(code, a, b)))
    payload = json.dumps(results, ensure_ascii=False, sort_keys=True)
    table = "main.reviews"
    if os.environ.get("LEADER_USER_DB"):
        if "personal" not in [row[1] for row in m.c.execute("PRAGMA database_list")]:
            m.c.execute("ATTACH DATABASE ? AS personal",(os.environ["LEADER_USER_DB"],))
        table = "personal.reviews"
    with m.c:
        m.c.execute(f"INSERT OR IGNORE INTO {table}(created,payload) VALUES (?,?)", (int(time.time()), payload))
    prior = m.c.execute(f"SELECT id,payload FROM {table} WHERE payload<>? ORDER BY id DESC LIMIT 3", (payload,))
    return dict(results=results, prior=[dict(id=i, results=json.loads(s)) for i,s in prior])
