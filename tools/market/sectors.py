def get_sector_stocks(ctx):
    m = ctx.market
    p = ctx.params
    if p.get("kind") == "concept":
        day = p.get("day") or ctx.day
        sector = p.get("sector")
        f = (m.feed("stock_board_concept_cons_em", 900, as_of=day, symbol=sector)
             if sector else m.feed("stock_board_concept_name_em", 900, as_of=day))
        return ctx.page(f,day=day,total=len(f))

    day = ctx.day
    q = ctx.quotes()
    if p.get("sector"):
        f = q[q.sector == p["sector"]].sort_values("pct", ascending=False)
    else:
        f = q.groupby("sector").agg(count=("code","size"), mean_pct=("pct","mean")).reset_index().sort_values("mean_pct", ascending=False)
    return ctx.page(f,day=day,total=len(f))
