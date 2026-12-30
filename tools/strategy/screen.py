from tools.financial.metrics import financial
from tools.market.symbols import symbol


DEFAULT_WEIGHTS = dict(technical=40, financial=30, flow=30)


def screen(m, q, day, weights, report, limit, min_roe=None):
    if set(weights) - {"technical", "financial", "flow"} or min(weights.values(), default=-1) < 0 or sum(weights.values()) <= 0:
        raise ValueError("权重必须非负且总和大于零")
    total = len(q)
    q = q[~q.name.str.contains("ST|退", case=False)].dropna(subset=["price", "pct"]).copy()
    q["technical"] = q.pct.rank(pct=True)
    if weights.get("financial") or min_roe is not None:
        f = financial(m, report, day)
        q = q.merge(f[f.published.str[:10] <= day], on="code", validate="1:1")
        q["financial"] = (q.roe.rank(pct=True) + q.growth.rank(pct=True)) / 2
        if min_roe is not None:
            q = q[q.roe >= min_roe].copy()
    warning = None
    if weights.get("flow") and "main_pct" not in q:
        f = m.daily_flow(day)
        if not f.empty:
            q = q.merge(f, on="code", validate="1:1")
            if q.main_pct.isna().any():
                warning = "部分标的资金未更新，已排除缺失标的"
        else:
            if not (weights.get("technical") or weights.get("financial")):
                raise ValueError(f"{day} 主力资金未更新")
            warning = f"{day} 主力资金未更新，已按剩余权重重算"
            weights = dict(weights, flow=0)
    if weights.get("flow"):
        q["flow"] = q.main_pct.rank(pct=True)
    q["score"] = sum(q[k] * w for k, w in weights.items() if w) * 100 / sum(weights.values())
    ranked = q.dropna(subset=["score"]).sort_values(["score", "code"], ascending=[False, True])
    return dict(day=day, universe=total, eligible=len(ranked), weights=weights, report=report, warning=warning,
                pending="公告风控及资金榜时点需复核", rows=ranked.head(limit))


def multi_factor_screening(ctx):
    m = ctx.market
    p = ctx.params
    codes = ctx.codes
    day = ctx.day
    report = ctx.report
    q = ctx.quotes()
    weights = p.get("weights", DEFAULT_WEIGHTS)
    if weights.get("flow") and codes and m.daily_flow(day).empty:
        q = q.copy()
        for code in codes:
            try:
                f = m.feed("stock_fund_flow_individual_hist_em", 600, as_of=day, symbol=code, market=symbol(code)[:2])
            except ValueError:
                continue
            v = f.loc[f["日期"].str[:10] == day, "主力净流入-净占比"]
            q.loc[q.code == code, "main_pct"] = v.iloc[-1] if len(v) else None
    ranking = screen(m, q, day, weights, report, len(q), p.get("min_roe"))
    rows = ranking.pop("rows")
    return ctx.page(rows,**ranking)
