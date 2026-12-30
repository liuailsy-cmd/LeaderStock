"""Single-process aggregation for the local V3 dashboard."""
import json
import sys
from database import connection as db
from database.repositories.calendar import trading_days
from tools.market.store import INDEX, DATABASE, Market
from tools.common import encode, output
from tools.registry import run


def dashboard(m, p):
    day = trading_days(m.c, p.get("day"), 1, m.offline)[0]
    _, q = m.snapshot(day)
    days = [r[0] for r in m.c.execute("SELECT day FROM sessions WHERE day<=? ORDER BY day DESC LIMIT 5", (day,))]
    indices = []
    warnings = []
    for code, name in INDEX.items():
        try:
            bars = m.bars(code,days[-1],day)
            if m.sources[-1].get("missing"):
                warnings.append(f"{name} 部分日线未更新")
            indices.append(dict(code=code,name=name,bars=bars))
        except ValueError as e:
            warnings.append(str(e))
    data = dict(day=day,indices=indices,total=len(q),up=int((q.pct>0).sum()),down=int((q.pct<0).sum()),
                flat=int((q.pct==0).sum()),warnings=warnings)
    for key, action in [("board","analyze_limit_up"),("sectors","get_sector_stocks"),
                        ("ranking","multi_factor_screening")]:
        try:
            data[key] = run(m,action,{**p,"day":day})
        except Exception as e:
            warnings.append(f"{action} · {str(e)[:150]}")
    return data


if __name__ == "__main__":
    p = json.load(sys.stdin)
    with db.connect(DATABASE) as conn:
        m = Market(conn, offline=True)
        action = sys.argv[1]
        data = dashboard(m,p) if action == "dashboard" else run(m,action,p)
        print(json.dumps(output(action,p,data,m.sources),ensure_ascii=False,default=encode,allow_nan=False))
