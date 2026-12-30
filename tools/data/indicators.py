from datetime import date,timedelta
import pandas as pd
from tools.technical.indicators import indicators
from tools.market.symbols import INDEX
from .catalog import dates, cutoff, coverage


def calculate_indicators(ctx):
    if not ctx.codes:
        raise ValueError("请指定证券")
    c,p = ctx.market.c,ctx.params
    data = p.get("dataset","quotes")
    if data not in ("bars","quotes","indices"):
        raise ValueError("指标只接受 quotes、bars 或 indices")
    if data=="indices" and any(code not in INDEX for code in ctx.codes):
        raise ValueError("indices 仅支持指数代码")
    if all(code in INDEX for code in ctx.codes):
        data = "indices"
    latest = max(coverage(c,data,cutoff()),default=None)
    start,end = dates(ctx,latest)
    if "start" not in p:
        start = (date.fromisoformat(end)-timedelta(days=365)).isoformat()
    rows = []
    for code in dict.fromkeys(ctx.codes):
        if data=="quotes" and code not in INDEX:
            frame = pd.read_sql_query("SELECT day,price AS close FROM quotes WHERE code=? AND day BETWEEN ? AND ? "
                                      "AND price>0 ORDER BY day",c,params=(code,start,end))
            if frame.empty:
                ctx.errors.append(f"{code} 收盘价未更新")
                continue
            missing = sorted({r[0] for r in c.execute(
                "SELECT day FROM sessions WHERE day BETWEEN ? AND ?",(start,end))} - set(frame.day))
            period = p.get("period","day")
            if period!="day":
                group = pd.to_datetime(frame.day).dt.to_period({"week":"W","month":"M"}[period])
                frame = frame.groupby(group).last().reset_index(drop=True)
            frame["volume"] = frame["high"] = float("nan")
            ctx.market.sources.append(dict(source="quotes",symbol=code,cached=True,rows=len(frame),missing=missing))
            frame = indicators(frame).drop(columns=["high","volume","volume_ratio","breakout"])
        else:
            try:
                frame = indicators(ctx.market.bars(code,start,end,p.get("period","day")))
            except ValueError as exc:
                ctx.errors.append(str(exc))
                continue
            prev = frame.close.shift()
            frame["atr14"] = pd.concat([frame.high-frame.low,(frame.high-prev).abs(),
                                         (frame.low-prev).abs()],axis=1).max(axis=1).rolling(14).mean()
        if frame.day.iloc[-1]!=end:
            ctx.errors.append(f"{code} 末条为 {frame.day.iloc[-1]}，未覆盖截止日")
        frame["code"] = code
        for window in p.get("windows",[]):
            if not 1<=window<=730:
                raise ValueError("指标周期应在 1–730")
            frame[f"ma{window}"] = frame.close.rolling(window).mean()
        rows.append(frame)
    result = pd.concat(rows,ignore_index=True) if rows else pd.DataFrame()
    if not result.empty:
        result = result.sort_values(["day","code"],ascending=[False,True])
        if p.get("fields"):
            result = result[list(dict.fromkeys(["day","code",*p["fields"]]))]
    return ctx.page(result,day=end,errors=ctx.errors)
