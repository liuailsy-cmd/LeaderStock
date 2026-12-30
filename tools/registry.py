from tools.common import Request
from tools.market.quotes import get_realtime_quotes
from tools.market.history import get_history_kline
from tools.market.sectors import get_sector_stocks
from tools.technical.indicators import calculate_ta_indicators
from tools.financial.metrics import get_financial_metrics
from tools.capital.flows import get_money_flow
from tools.sentiment.hotspots import track_market_hotspots
from tools.sentiment.limits import analyze_limit_up
from tools.search.metaso import search_metaso
from tools.strategy.screen import multi_factor_screening
from tools.risk.filter import risk_filter
from tools.backtest.signals import run_backtest

from tools.data.catalog import get_data_catalog, get_trading_calendar, cutoff
from tools.data.query import (query_data, search_securities, calculate_statistics,
                              calculate_expression)
from tools.data.indicators import calculate_indicators

TOOLS = {fn.__name__:fn for fn in (
    get_data_catalog, get_trading_calendar, search_securities, query_data, calculate_statistics,
    calculate_indicators, calculate_expression, run_backtest, search_metaso
)}

# The dashboard and direct toolbox keep their existing response contracts.
LEGACY = {fn.__name__:fn for fn in (
    get_realtime_quotes,
    get_history_kline,
    get_sector_stocks,
    calculate_ta_indicators,
    get_financial_metrics,
    get_money_flow,
    track_market_hotspots,
    analyze_limit_up,
    search_metaso,
    multi_factor_screening,
    risk_filter,
    run_backtest,
)}


def run(market, tool, params):
    if tool not in TOOLS and tool not in LEGACY:
        raise ValueError("未知工具")
    # 注册工具永远只读本地行情，联网权限仅供采集层使用。
    if not market.offline:
        from tools.market.store import Market
        market = Market(market.c, offline=True)
    if tool in TOOLS:
        if any(params.get(k) and params[k] > cutoff() for k in ("day","end")):
            raise ValueError("超出研究截止日")
        if tool=="run_backtest" and not params.get("day"):
            day = market.c.execute("SELECT max(day) FROM snapshots WHERE day<=?",(cutoff(),)).fetchone()[0]
            if not day:
                raise ValueError("截止日前无可用行情")
            params = {**params,"day":day}
        if params.get("codes"):
            params = {**params,"codes":list(dict.fromkeys(params["codes"]))}
    return (TOOLS.get(tool) or LEGACY[tool])(Request(market,params))
