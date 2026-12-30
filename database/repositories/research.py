"""Conversation research records. Writers share the transaction that saves the turn."""
from contextlib import closing
import json
import time


def state_of(turn, historical=False):
    error = turn.get("error")
    if error == "运行中或连接已中断":
        return "interrupted" if historical else "running"
    if error == "已取消":
        return "cancelled"
    if error:
        return "failed"
    return "completed" if turn.get("answer") else "interrupted"


def add_run(c, key, session, created, turn, historical=False):
    c.execute("""INSERT INTO research_workspaces(session,turn_id,goal,day,state,updated)
                 VALUES(?,?,?,?,?,?) ON CONFLICT(session) DO UPDATE SET
                 turn_id=excluded.turn_id,goal=excluded.goal,day=excluded.day,state=excluded.state,
                 updated=excluded.updated,turns=turns+1""",
              (session,key,turn["question"],turn.get("day"),state_of(turn,historical),created))
    if historical:
        for call in (turn.get("activity") or {}).get("calls",[]):
            if isinstance(call,dict) and call.get("type")=="end" and isinstance(call.get("id"),int) and call.get("name"):
                add_evidence(c,key,turn.get("day"),call)


def add_evidence(c,key,day,call):
    params = call.get("params") or {}
    note = call.get("note","")
    partial = call.get("gaps") or any(word in note for word in ("不可用","缺口","过期","缺失","未更新"))
    status = "failed" if call.get("failed") else "partial" if partial else "ok"
    session,created = c.execute("SELECT session,created FROM turns WHERE id=?",(key,)).fetchone()
    item = dict(turn_id=key,call_id=call["id"],created=created,tool=call["name"],
                day=call.get("observed") or params.get("day") or day,params=params,status=status,
                note=note,facts=call.get("facts"),legacy="gaps" not in call,duration_ms=call.get("ms"))
    c.execute(f"""UPDATE research_workspaces SET evidence=json_insert(evidence,'$[#]',json(?)),
              calls=calls+1,{status}={status}+1 WHERE session=?
              AND NOT EXISTS(SELECT 1 FROM json_each(evidence)
                WHERE json_extract(value,'$.turn_id')=? AND json_extract(value,'$.call_id')=?)""",
              (json.dumps(item,ensure_ascii=False),session,key,call["id"]))


def update_run(c,key,turn,call=None):
    c.execute("UPDATE research_workspaces SET state=?,updated=? WHERE turn_id=?",
              (state_of(turn),int(time.time()),key))
    if call is not None:
        add_evidence(c,key,turn.get("day"),call)


def backfill(c):
    for key,session,created,raw in c.execute("""SELECT id,session,created,body FROM turns t
            WHERE id>coalesce((SELECT turn_id FROM research_workspaces WHERE session=t.session),0)
            ORDER BY id""").fetchall():
        add_run(c,key,session,created,json.loads(raw),historical=True)


def workspace(profile, session):
    with closing(profile.connect()) as c:
        latest = c.execute("SELECT goal,day,evidence FROM research_workspaces WHERE session=?",
                           (str(session),)).fetchone()
        if not latest:
            return None
        rows = json.loads(latest[2])
    items = {}
    labels = {"ok":"已获取","partial":"缺口","failed":"失败"}
    for row in rows:
        name,day = row["tool"],row["day"]
        scope = {k:v for k,v in row["params"].items() if k not in ("day","limit")}
        if "codes" in scope:
            scope["codes"] = sorted(scope["codes"])
        key = day,name,json.dumps(scope,sort_keys=True,ensure_ascii=False)
        items[key] = dict(day=day,name=name,params=scope,status=labels[row["status"]],note=row["note"],
                          legacy=bool(row["legacy"]),facts=row["facts"],
                          count=items.get(key,{}).get("count",0)+1,created=row["created"])
    return dict(goal=latest[0],day=latest[1],calls=len(rows),items=list(items.values()))
