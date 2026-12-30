def get_realtime_quotes(ctx):
    m = ctx.market
    p = ctx.params
    codes = ctx.codes
    if not p.get("day") and not m.offline:
        if codes:
            f = m.feed("tencent_quotes", 30, codes=sorted(set(codes)))
            return ctx.page(f,mode="latest", missing=sorted(set(codes)-set(f.code)))
        f = ctx.optional("实时全盘", lambda: m.feed("stock_zh_a_spot_em", 30))
        if f is not None:
            f = f.rename(columns={"代码":"code", "名称":"name", "最新价":"price", "涨跌幅":"pct",
                                  "成交量":"volume", "换手率":"turnover"})
            return ctx.page(f.sort_values("pct",ascending=False,kind="stable")[["code","name","price","pct","volume","turnover"]],mode="latest",
                        breadth=dict(total=len(f), up=int((f.pct>0).sum()), down=int((f.pct<0).sum())))
    day = ctx.day
    q = ctx.quotes()
    q = q.copy()
    q["volume"] = q["turnover"] = None
    return ctx.page(q.sort_values("pct",ascending=False,kind="stable"),day=day,mode="close_only",errors=ctx.errors,
                missing=sorted(set(codes)-set(q.code)),
                breadth=dict(total=len(q), up=int((q.pct>0).sum()), down=int((q.pct<0).sum())))
