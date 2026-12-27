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
        rows = c.execute("""SELECT id,CASE WHEN d.turn IS NULL THEN body END,d.summary
                         FROM turns LEFT JOIN digests d ON d.turn=id WHERE session=? ORDER BY id DESC""",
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
                c.execute("INSERT OR IGNORE INTO digests VALUES (?,?)",(key,text))
        if q.session and not found:
            raise HTTPException(404,"当前用户没有此会话")
        layers["近期对话"] = recent[::-1]
        stats["recent"] = len(recent)
        layers["会话摘要"] = summarize(older,q.question)
        stats["summarized"] = len(older)
        stats["recalled"] = len(layers["会话摘要"])
        layers["长期偏好"] = dict(c.execute("SELECT category,value FROM preferences ORDER BY category"))
        stats["preferences"] = len(layers["长期偏好"])
        layers["历史复盘样本，不能推断因果"] = lessons(c,q)
        stats["reviews"] = len(layers["历史复盘样本，不能推断因果"])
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


def set_preference(user,category,value):
    with closing(user.connect()) as c, c:
        if value.strip():
            c.execute("INSERT OR REPLACE INTO preferences VALUES (?,?)",(category,value.strip()))
        else:
            c.execute("DELETE FROM preferences WHERE category=?",(category,))


def lessons(c,q):
    import re
    codes = set(re.findall(r"(?<![0-9])[034689][0-9]{5}(?![0-9])",q.question))
    if not codes and not re.search("复盘|选股|龙头|经验|教训|交易|首板|趋势|回测|风险",q.question):
        return []
    seen = set()
    results = []
    for ref,payload in c.execute("SELECT id,payload FROM reviews ORDER BY id DESC"):
        for t in json.loads(payload):
            if codes and t["code"] not in codes or q.day and t["sell_day"]>str(q.day):
                continue
            key = tuple(t[k] for k in ("code","buy_day","sell_day","buy","sell","qty","fees"))
            if key in seen:
                continue
            seen.add(key)
            check = "核查成交时点与费用" if t["execution_and_fees"]<0 else "核查个股相对表现"
            results.append(dict(复盘编号=ref,代码=t["code"],平仓=t["sell_day"],净盈亏=round(t["pnl"],2),
                净收益=f'{t["net"]:.2%}',标的相对沪深300=f'{t["relative"]:.2%}',
                执行与费用差异=f'{t["execution_and_fees"]:.2%}',待验证=check))
            if len(results)==8:
                return results
    return results


def publish(user,body):
    # The built-in analysis guide stays intact. Each restore is a new revision.
    with closing(user.connect()) as c, c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT version,body,enabled FROM skills WHERE name='personal-rules' ORDER BY version DESC LIMIT 1").fetchone()
        body = body.strip()
        if (not row and not body) or (row and row[1]==body):
            return
        c.execute("UPDATE skills SET enabled=0 WHERE name='personal-rules'")
        c.execute("INSERT INTO skills VALUES ('personal-rules',?,?,?,unixepoch())",
                  (row[0]+1 if row else 1,body,int(bool(body))))
