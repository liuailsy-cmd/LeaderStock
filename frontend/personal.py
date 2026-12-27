"""Local passwordless profiles. Only server-configured names resolve to a file."""
import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1] / "stock-agent-v3"
TEMPLATE = ROOT / ".pi/skills/leader-analysis/SKILL.md"


class Profile:
    def __init__(self, name, directory):
        self.name = name
        directory.mkdir(parents=True,exist_ok=True)
        self.path = directory / (hashlib.sha256(name.encode()).hexdigest()+".sqlite")
        with closing(self.connect()) as c, c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS skills(
                  name TEXT,version INTEGER,body TEXT NOT NULL,enabled INTEGER NOT NULL,
                  created INTEGER,PRIMARY KEY(name,version));
                CREATE UNIQUE INDEX IF NOT EXISTS current_skill ON skills(name) WHERE enabled=1;
                CREATE TABLE IF NOT EXISTS turns(
                  id INTEGER PRIMARY KEY,session TEXT NOT NULL,created INTEGER,body TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS by_session ON turns(session,id);
                CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY,created INTEGER,payload TEXT UNIQUE);
                CREATE TABLE IF NOT EXISTS digests(
                  turn INTEGER PRIMARY KEY REFERENCES turns(id),summary TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS preferences(
                  category TEXT PRIMARY KEY, value TEXT NOT NULL);

                CREATE TABLE IF NOT EXISTS imports(digest TEXT PRIMARY KEY);
            """)
            c.execute("INSERT INTO skills SELECT 'leader-analysis',1,?,1,? WHERE NOT EXISTS (SELECT 1 FROM skills WHERE name='leader-analysis')",
                      (TEMPLATE.read_text(encoding="utf8"),int(time.time())))

    def connect(self):
        return sqlite3.connect(self.path,timeout=5)

    def skills(self):
        with closing(self.connect()) as c:
            c.row_factory = sqlite3.Row
            return [dict(r) for r in c.execute("SELECT * FROM skills WHERE enabled=1 ORDER BY name")]

    def chats(self):
        chats = {}
        with closing(self.connect()) as c:
            for session,raw in c.execute("SELECT session,body FROM turns ORDER BY id DESC"):
                t = json.loads(raw)
                chat = chats.setdefault(session,dict(id=session,turns=[]))
                chat["title"] = t["question"][:32]
                chat["turns"].append(t)
        for chat in chats.values():
            chat["turns"].reverse()
        return list(chats.values())

    def begin(self, q, skills):
        session = str(q.session or uuid.uuid4())
        t = dict(question=q.question,day=str(q.day) if q.day else None,wantsReport=q.report,
                 skills={s["name"]:s["version"] for s in skills},created=int(time.time()),
                 offline=q.offline,search=q.search,error="运行中或连接已中断")
        with closing(self.connect()) as c, c:
            key = c.execute("INSERT INTO turns(session,created,body) VALUES(?,?,?)",
                            (session,t["created"],json.dumps(t))).lastrowid
        return Record(self,key,session,t)

    def migrate(self, chats):
        count = 0
        with closing(self.connect()) as c, c:
            for chat in chats:
                session = str(uuid.uuid4())
                digest = hashlib.sha256(json.dumps(chat,sort_keys=True).encode()).hexdigest()
                if not c.execute("INSERT OR IGNORE INTO imports VALUES(?)",(digest,)).rowcount:
                    continue
                for t in chat.get("turns",[]):
                    if not isinstance(t,dict) or not isinstance(t.get("question"),str) or not isinstance(t.get("answer",""),str):
                        raise ValueError("历史记录格式异常")
                    c.execute("INSERT INTO turns(session,created,body) VALUES(?,?,?)",
                              (session,int(time.time()),json.dumps(t,ensure_ascii=False)))
                    count += 1
        return count


class Record:
    def __init__(self, profile, key, session, turn):
        self.profile,self.key,self.session,self.turn = profile,key,session,turn

    def save(self):
        with closing(self.profile.connect()) as c, c:
            c.execute("UPDATE turns SET body=? WHERE id=?",(json.dumps(self.turn,ensure_ascii=False),self.key))

    def finish(self, result):
        self.turn.pop("error",None)
        self.turn.update(answer=result["data"],report=result.get("report"))
        self.save()

    async def capture(self, events):
        a = self.turn["activity"] = dict(steps=[],calls=[],elapsed=0)
        async for line in events:
            e = json.loads(line)
            a["elapsed"] = e["elapsed"]
            kind = e["type"]
            if kind=="stage":
                a["stage"] = e["title"]
                a["steps"].append(e)
            elif kind=="start":
                a["calls"].append(e)
                a["steps"].append({"id":e["id"]})
            elif kind=="end":
                next(call for call in a["calls"] if call["id"]==e["id"]).update(e)
            elif kind=="error":
                self.turn["error"] = e["message"]
            if kind=="done":
                self.finish(e)
            else:
                self.save()
            if "memory" in self.turn:
                e["memory"] = self.turn["memory"]
            yield json.dumps({**e,"session":self.session},ensure_ascii=False)+"\n"


class Rules(BaseModel):
    body:str = Field(max_length=1500)


class Preference(BaseModel):
    category:str = Field(pattern="^(选股风格|风险限制|关注方向)$")
    value:str = Field(max_length=250)


class ImportRequest(BaseModel):
    chats:list[dict] = Field(max_length=500)


def install(app, users, directory=ROOT/"data/users"):
    profiles = [Profile(name,directory) for name in dict.fromkeys(users)]

    def current(request: Request):
        index = request.headers.get("X-Profile","")
        if index not in {str(i) for i in range(len(profiles))}:
            raise HTTPException(403,"请选择有效用户")
        return profiles[int(index)]

    @app.get("/api/v3/users")
    def names():
        return [p.name for p in profiles]

    @app.get("/api/v3/me")
    def me(request:Request):
        p = current(request)
        return dict(user=p.name,chats=p.chats(),skills=p.skills())

    @app.post("/api/v3/rules")
    def rules(request:Request, body:Rules):
        from research_memory import publish
        publish(current(request),body.body)
        return {"saved":True}

    @app.post("/api/v3/preference")
    def preference(request:Request, body:Preference):
        from research_memory import set_preference
        set_preference(current(request),body.category,body.value)
        return {"saved":True}

    @app.post("/api/v3/import")
    def migrate(request:Request, body:ImportRequest):
        return dict(imported=current(request).migrate(body.chats))

    return current
