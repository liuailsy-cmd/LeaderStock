import json
import sys
from tools.market.store import DATABASE, Market, db, initialize

if __name__ == "__main__":
    with db.connect(DATABASE) as conn:
        print(json.dumps(initialize(Market(conn, "--offline" in sys.argv)), ensure_ascii=False))
