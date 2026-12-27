"""Single-process aggregation for the local V3 dashboard."""
import json
import sys
from engine import DATABASE, Market, db, encode, run
from market import INDEX


def dashboard(m, p):
    day = db.trading_days(m.c, p.get("day"), 1, m.offline)[0]
    _, q = m.snapshot(day)
    days = [r[0] for r in m.c.execute("SELECT day FROM sessions WHERE day<=? ORDER BY day DESC LIMIT 5", (day,))]
    indices = []
    warnings = []
    for code, name in INDEX.items():
        try:
            bars = m.bars(code,days[-1],day)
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
        m = Market(conn,p["offline"])
        action = sys.argv[1]
        if action == "report":
            from leader_report import build_report, report_prompt
            data = build_report(m,p)
            print(json.dumps(dict(data=data,prompt=report_prompt(data)),ensure_ascii=False,allow_nan=False))
            sys.exit(0)
        data = dashboard(m,p) if action == "dashboard" else run(m,action,p)
        print(json.dumps(dict(data=data,sources=m.sources),ensure_ascii=False,default=encode,allow_nan=False))
