


def analyze_limit_up(ctx):
    m = ctx.market
    day = ctx.day
    compact = ctx.day.replace("-","")
    f = ctx.pool(day)
    broken = ctx.optional("炸板池", lambda: m.feed("stock_zt_pool_zbgc_em", 86400, as_of=day, date=compact))
    n = None if broken is None else len(broken)
    leaders = f if f.empty else f.sort_values(["连板数","换手率"],ascending=False)
    return ctx.page(leaders,"leaders",day=day, sealed=len(f), broken=n, height=0 if f.empty else int(f["连板数"].max()),
                seal_rate=None if n is None or len(f)+n==0 else len(f)/(len(f)+n),
                break_rate=None if n is None or len(f)+n==0 else n/(len(f)+n),
                errors=ctx.errors)
