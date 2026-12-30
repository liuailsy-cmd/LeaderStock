import sys
import json
from database.connection import connect
from database.paths import MARKET_DB
from tools.common import encode, output
from tools.market.store import Market
from tools.registry import run


def main():
    params = json.load(sys.stdin)
    tool = sys.argv[1]
    with connect(MARKET_DB) as conn:
        market = Market(conn, offline=True)
        data = run(market,tool,params)
        print(json.dumps(output(tool,params,data,market.sources),ensure_ascii=False,default=encode,allow_nan=False))


if __name__=="__main__":
    main()
