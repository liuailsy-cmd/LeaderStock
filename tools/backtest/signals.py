import pandas as pd
from tools.market.history import series
from tools.technical.indicators import indicators


def backtest(f, strategy, cost, signal=None, hold=1):
    # Signal after close, next open entry, following open exit (T+1).
    if cost < 0 or cost >= 10000:
        raise ValueError("双边合计成本需在 [0,10000) 基点")
    if not 1 <= hold <= 250:
        raise ValueError("持有周期须为 1–250 个交易日")
    if signal is None and strategy == "breakout":
        signal = f.breakout.eq(True)
    elif signal is None and strategy == "first_limit":
        if "sealed" not in f:
            raise ValueError("需要涨停池")
        signal = f.sealed & f.sealed.shift().eq(False)
    elif signal is None and strategy=="macd":
        signal = f.golden_cross & f.ma20.notna()
    elif signal is None:
        raise ValueError("未知策略")
    trades = []
    skipped = 0
    next_entry = 0
    for i in range(len(f)-1-hold):
        if i+1 < next_entry or not signal.iloc[i]:
            continue
        buy, sell = f.iloc[i+1], f.iloc[i+1+hold]
        if buy.high == buy.low or sell.high == sell.low or min(buy.volume, sell.volume) <= 0:
            skipped += 1
            continue
        next_entry = i+1+hold
        trades.append(dict(signal=f.day.iloc[i], buy=buy.day, sell=sell.day,
                           net=sell.open / buy.open - 1 - cost/10000))
    p = pd.Series([t["net"] for t in trades], dtype=float)
    equity = pd.concat([pd.Series([1.]), (1+p).cumprod()], ignore_index=True)
    return dict(sample=len(p), skipped=skipped, win_rate=(p > 0).mean() if len(p) else None,
                payoff=-p[p > 0].mean()/p[p < 0].mean() if (p < 0).any() and (p > 0).any() else None,
                max_drawdown=(1-equity/equity.cummax()).max() if len(p) else None,
                total_return=equity.iloc[-1]-1 if len(p) else None, trades=trades,
                assumptions=f"信号后次日开盘买，持有{hold}个交易日后开盘卖，不叠加持仓。不复权，按交易结束净值算回撤。一字或零量样本剔除，可能偏乐观。")



def run_backtest(ctx):
    from tools.data.mathops import formula
    if ctx.params.get("period","day") != "day":
        raise ValueError("回测仅支持日线")
    expression = ctx.params.get("signal")
    if expression and ctx.params.get("strategy"):
        raise ValueError("自定义信号与预设策略只能选择一个")
    strategy = ctx.params.get("strategy","breakout")
    out = {}
    for code, bars in series(ctx):
        if ctx.market.sources[-1]["missing"]:
            raise ValueError("回测区间日线不完整，部分数据未更新")
        frame = indicators(bars)
        if strategy=="first_limit":
            if len(frame)>30:
                raise ValueError("首板仅支持最近可用涨停池，单次最多30交易日")
            frame["sealed"] = [code in set(ctx.pool(d)["代码"]) for d in frame.day]
        signal = formula(expression,frame,signal=True) if expression else None
        out[code] = backtest(frame,strategy,ctx.params.get("cost_bps",20),signal,ctx.params.get("hold_days",1))
    return out
