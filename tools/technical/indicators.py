from tools.market.history import series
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


def calculate_ta_indicators(ctx):
    return {code:indicators(bars).tail(ctx.limit) for code,bars in series(ctx)}
