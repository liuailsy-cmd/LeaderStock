"""Shared collection coverage for the dashboard and report trigger."""
import json
from tools.market.repair import LABELS, existing, targets


def public_items(c,row):
    raw = json.loads(row["items"])
    items = {}
    for label,item in raw.items():
        ok = bool(item.get("ok"))
        detail = item.get("detail","")
        # Only publish generated counts, including for pre-upgrade records.
        items[label] = dict(ok=ok,detail=detail if ok and detail.endswith(" 条") and detail[:-2].isdigit() else "")
    if not raw or row["state"]=="closed":
        return items
    universe = set(targets(c,row["day"]))
    for label in LABELS:
        if not universe or label not in raw and row["state"]!="running":
            continue
        stored = len(existing(c,row["day"],label) & universe)
        halted = min(int(raw.get(label,{}).get("suspended",0)),len(universe)-stored)
        expected = len(universe)-halted
        ratio = f"{100*stored/expected:.1f}%" if expected else "—"
        detail = f"{stored}/{expected} 只（{ratio}）"
        if halted:
            detail += f" · 停牌 {halted} 只"
        items[label] = dict(ok=stored==expected,stored=stored,expected=expected,suspended=halted,detail=detail)
    return items


