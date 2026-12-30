from tools.market.symbols import symbol


def get_money_flow(ctx):
    m = ctx.market
    limit = ctx.limit
    codes = ctx.codes
    day = ctx.day
    compact = ctx.day.replace("-","")
    def individual(code):
        local = m.daily_flow(day, code, limit)
        if not local.empty and local.iloc[-1]["日期"] == day:
            return local
        f = m.feed("stock_fund_flow_individual_hist_em", 600, as_of=day, symbol=code, market=symbol(code)[:2])
        if not (f["日期"].str[:10] == day).any():
            raise ValueError(f"{day} 主力资金未更新")
        return f[f["日期"].str[:10] <= day].tail(limit)
    def board(name):
        f = m.feed(name, 21600, as_of=day, start_date=compact, end_date=compact)
        return f[f["代码"].isin(codes)].filter(regex="^(?!上榜后)")
    def north():
        f = m.feed("stock_hsgt_hist_em", 21600, as_of=day, symbol="北向资金")
        return f[f["日期"].str[:10] <= day].sort_values("日期").tail(limit)
    return dict(day=day, main={c:ctx.optional(c, lambda: individual(c)) for c in codes},
                north_market=ctx.optional("北向市场", north),
                lhb=ctx.optional("龙虎榜", lambda: board("stock_lhb_detail_em")),
                institutions=ctx.optional("机构", lambda: board("stock_lhb_jgmmtj_em")), errors=ctx.errors)
