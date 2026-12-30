import json
import os
from hashlib import sha256
import time
from datetime import date
from tools.agent.providers.settings import settings, SEARCH


def metaso_search(m, query, day=None):
    query = " ".join(query.split())
    if not 1 <= len(query) <= 180:
        raise ValueError("搜索词须为 1 至 180 字")
    if day:
        day = date.fromisoformat(day).isoformat()
    key = sha256(json.dumps([os.getenv("LEADER_USER_DB"), query, day]).encode()).hexdigest()
    row = m.c.execute("SELECT fetched,payload FROM feeds WHERE source='metaso' AND params=?", (key,)).fetchone()
    if row and time.time() - row[0] < 1800:
        m.sources.append(dict(source="metaso", fetched=row[0], cached=True, expired=False))
        return dict(day=day, documents=json.loads(row[1]))
    config = settings()
    if not config["metaso"]:
        raise ValueError("未配置 METASO_API_KEY，请检查 database/.env")
    from tools.providers.metaso import Metaso
    client = Metaso(SEARCH, config["metaso"])
    try:
        docs = client.search(query + (f" 截至{day}" if day else ""), day)
    finally:
        client.close()
    now = int(time.time())
    with m.c:
        m.c.execute("INSERT OR REPLACE INTO feeds VALUES ('metaso',?,?,?)",
                    (key, now, json.dumps(docs, ensure_ascii=False)))
    m.sources.append(dict(source="metaso", fetched=now, cached=False, expired=False))
    return dict(day=day, documents=docs)


def search_metaso(ctx):
    return metaso_search(ctx.market,ctx.params["query"],ctx.params.get("day"))
