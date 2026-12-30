"""Bounded, per-profile research context. Counts are UTF-8 bytes, not billed tokens."""
import json
from contextlib import closing
from fastapi import HTTPException


def size(text):
    return len(text.encode())


def clip(text, budget):
    raw = text.encode()
    if len(raw) <= budget:
        return text
    half = (budget - 32)//2
    return raw[:half].decode(errors="ignore")+"…[中间省略]…"+raw[-half:].decode(errors="ignore")


def pack(items, limit):
    selected = []
    for item in items:
        if size(json.dumps(selected+[item],ensure_ascii=False)) <= limit:
            selected.append(item)
    return selected


def context(user,q,skills):
    layers = {}
    stats = {}
    with closing(user.connect()) as c, c:
        rows = c.execute("""SELECT id,CASE WHEN summary IS NULL THEN body END,summary
                         FROM turns WHERE session=? ORDER BY id DESC""",
                         (str(q.session),)) if q.session else []
        recent = []
        older = []
        found = False
        for key,raw,digest in rows:
            found = True
            if digest is not None:
                older.append((key,digest))
                continue
            t = json.loads(raw)
            if not t.get("answer") or t.get("error"):
                continue
            item = dict(day=t.get("day"),question=clip(t["question"],1800),answer=clip(t["answer"],3600))
            if not older and len(recent)<6 and size(json.dumps(recent+[item],ensure_ascii=False))<=10000:
                recent.append(item)
            else:
                text = " · ".join([str(t.get("day") or ""),clip(t["question"],300),clip(t["answer"],360)]).strip(" ·")
                older.append((key,text))
                c.execute("UPDATE turns SET summary=? WHERE id=? AND summary IS NULL",(text,key))
        if q.session and not found:
            raise HTTPException(404,"当前用户没有此会话")
        layers["近期对话"] = recent[::-1]
        stats["recent"] = len(recent)
        layers["会话摘要"] = summarize(older,q.question)
        stats["summarized"] = len(older)
        stats["recalled"] = len(layers["会话摘要"])
    stats["skills"] = [f'{s["name"]} v{s["version"]}' for s in skills]
    stats["bytes"] = size(json.dumps(layers,ensure_ascii=False))
    return dict(layers=layers,stats=stats)


def summarize(entries, question):
    import re
    terms = set(re.findall(r"[0-9]{6}|首板|趋势|突破|连板|风险|减持|成交量|回测",question))
    if not entries:
        return []
    # Preserve original intent, then retrieve relevant and recent extracts.
    ranked = sorted(entries[:-1],key=lambda x:-sum(w in x[1] for w in terms))
    return sorted(pack([entries[-1]]+ranked,5000))


def publish(user,body):
    with closing(user.connect()) as c,c:
        body = body.strip()
        if not body:
            c.execute("DELETE FROM skills WHERE name='personal-rules'")
            return
        c.execute("""INSERT INTO skills(name,version,body,enabled,created)
                     VALUES('personal-rules',1,?,1,unixepoch()) ON CONFLICT(name) DO UPDATE SET
                     version=version+1,body=excluded.body,created=unixepoch() WHERE body!=excluded.body""",(body,))
