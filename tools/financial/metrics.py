def financial(m, report, day):
    return m.feed("stock_yjbb_em", 86400, as_of=day, date=report).rename(columns={
        "股票代码": "code", "净资产收益率": "roe", "净利润-同比增长": "growth",
        "营业总收入-营业总收入": "revenue", "最新公告日期": "published"
    })[["code", "roe", "growth", "revenue", "published"]]


def get_financial_metrics(ctx):
    m = ctx.market
    codes = ctx.codes
    day = ctx.day
    report = ctx.report
    f = financial(m, report, day)
    f = f[f.published.str[:10] <= day]
    return dict(report=report, rows=f[f.code.isin(codes)], missing=sorted(set(codes)-set(f.code)))
