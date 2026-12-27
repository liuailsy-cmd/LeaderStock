"""Private provider configuration for V3 CLI, pi and the local web bridge."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
CLI = ROOT / "node_modules/@earendil-works/pi-coding-agent/dist/bundle/cli.js"
BASE = "https://api.siliconflow.cn/v1"
SEARCH = "https://metaso.cn/api/v1/search"


def settings():
    raw = {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}
    def get(key, default=""):
        return (raw.get(key) or default).strip()
    base = get("SILICONFLOW_BASE_URL", BASE).rstrip("/")
    model = get("SILICONFLOW_MODEL")
    if base not in (BASE, "https://api.siliconflow.com/v1"):
        raise ValueError("硅基流动地址无效")
    if get("METASO_SEARCH_URL", SEARCH).rstrip("/") != SEARCH:
        raise ValueError("秘塔地址无效")
    if model and not re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", model):
        raise ValueError("硅基流动模型 ID 格式无效")
    return dict(base=base, model=model, silicon=get("SILICONFLOW_API_KEY"), metaso=get("METASO_API_KEY"))


def pi_options(config):
    if not config["silicon"]:
        return [], {}
    if not config["model"]:
        raise ValueError("请配置 SILICONFLOW_MODEL")
    return ["--provider","siliconflow","--model",config["model"]], {
        "SILICONFLOW_BASE_URL":config["base"], "SILICONFLOW_MODEL":config["model"],
        "SILICONFLOW_API_KEY":config["silicon"]}


def metaso_search(m, query, day=None):
    from hashlib import sha256
    query = " ".join(query.split())
    if not 1 <= len(query) <= 180:
        raise ValueError("搜索词须为 1 至 180 字")
    if day:
        day = date.fromisoformat(day).isoformat()
    key = sha256(json.dumps([os.getenv("LEADER_USER_DB"),query,day]).encode()).hexdigest()
    with m.c:
        m.c.execute("BEGIN IMMEDIATE")
        row = m.c.execute("SELECT fetched,payload FROM feeds WHERE source='metaso' AND params=?", (key,)).fetchone()
        now = int(time.time())
        expired = not row or now-row[0] >= 1800
        if expired and not m.offline:
            config = settings()
            if not config["metaso"]:
                raise ValueError("未配置 METASO_API_KEY")
            from market_adapters.metaso import Metaso
            client = Metaso(SEARCH, config["metaso"])
            try:
                docs = client.search(query + (f" 截至{day}" if day else ""), day)
            finally:
                client.close()
            row = (now, json.dumps(docs,ensure_ascii=False))
            m.c.execute("INSERT OR REPLACE INTO feeds VALUES ('metaso',?,?,?)", (key,*row))
        if not row:
            raise ValueError("本地缺少该搜索缓存，请启用秘塔搜索")
        m.sources.append(dict(source="metaso",fetched=row[0],cached=not expired or m.offline,
                              expired=bool(expired and m.offline)))
        return dict(day=day,documents=json.loads(row[1]))


if __name__ == "__main__":
    options, env = pi_options(settings())
    args = [shutil.which("node") or "node", str(CLI), "-ne", "-e", ".pi/extensions/leaders.ts",
            "--skill", ".pi/skills/leader-analysis", *options, *sys.argv[1:]]
    sys.exit(subprocess.call(args, cwd=ROOT,env={**os.environ,**env,"LEADER_PYTHON":sys.executable}))
