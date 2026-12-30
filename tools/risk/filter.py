import re
from datetime import date, timedelta
import pandas as pd


def risk_filter(ctx):
    m = ctx.market
    codes = ctx.codes
    day = ctx.day
    compact = ctx.day.replace("-","")
    dt = date.fromisoformat(ctx.day)
    q = ctx.quotes()
    result = {}
    quarter = pd.Timestamp(day)+pd.offsets.QuarterEnd(0)
    forecasts = ctx.optional("业绩预告", lambda: m.feed("stock_yjyg_em", 21600, as_of=day, date=quarter.strftime("%Y%m%d")))
    for code in codes:
        names = q[q.code == code].name.tolist()
        flags = [n for n in names if re.search("ST|退", n, re.I)]
        if forecasts is not None:
            rows = forecasts[(forecasts["股票代码"] == code) & (forecasts["公告日期"].str[:10] <= day)]
            flags += [s for s in rows["预告类型"].dropna() if re.search("亏|预减", s)]
        a = ctx.optional(code, lambda: m.feed("stock_zh_a_disclosure_report_cninfo", 3600, as_of=day, symbol=code,
                     start_date=(dt-timedelta(days=90)).strftime("%Y%m%d"), end_date=compact))
        if a is not None:
            flags += [s for s in a["公告标题"] if re.search("减持|问询|立案|预亏|退市|风险警示|亏损|处罚", s)]
        incomplete = not names or a is None or forecasts is None or any(s.get("expired") for s in m.sources)
        result[code] = dict(flags=flags, status="veto" if flags else "unknown" if incomplete else "pass")
    return dict(day=day, results=result, errors=ctx.errors)
