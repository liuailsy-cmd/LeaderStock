from datetime import date, timedelta


def series(ctx):
    start = ctx.params.get("start") or (date.fromisoformat(ctx.day)-timedelta(days=365)).isoformat()
    for code in ctx.codes:
        yield code, ctx.market.bars(code,start,ctx.day,ctx.params.get("period","day"))


def get_history_kline(ctx):
    return {code:bars.tail(ctx.limit) for code,bars in series(ctx)}
