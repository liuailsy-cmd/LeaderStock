"""Local passwordless profiles. Only server-configured names resolve to a file."""
import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import closing

from database.paths import SKILLS
from database.repositories import research
from database.migrations.profile import prepare

TEMPLATE = SKILLS/"leader-analysis/SKILL.md"
REPORT = SKILLS/"research-report/SKILL.md"
EXPERIENCE = SKILLS/"practical-experience/SKILL.md"
# 仅升级原厂 v1–v3 文本，保留个人修改。
LEGACY_DIGESTS = {
    "dd531f917ce7ff20ff028f406d39b76a0d4cb4fa270fbb0069744756897be0bc",
    "29ab6c841acf28040e97bcd0d5897e9272953abe962f470a2ca46a1faca4d3f3",
    "5035b49916a5da8f54fcdc4201ca86545552817bc19ba11bd059ba4c256d4798",
}


def public_call(call):
    return {k:v for k,v in call.items() if k not in {"facts","gaps","observed","_source"}}


class Profile:
    def __init__(self, name, directory):
        self.name = name
        directory.mkdir(parents=True,exist_ok=True)
        self.path = directory / (hashlib.sha256(name.encode()).hexdigest()+".sqlite")
        with closing(self.connect()) as c, c:
            prepare(c,self.path)
            research.backfill(c)
            self.sync_skills(c)

    def connect(self):
        conn = sqlite3.connect(self.path,timeout=5)
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def sync_skills(self,c):
        for name,path,version in (("research-report",REPORT,4),("leader-analysis",TEMPLATE,6),
                                  ("practical-experience",EXPERIENCE,1)):
            row = c.execute("SELECT body,source,version FROM skills WHERE name=?",(name,)).fetchone()
            if row and row[1] != "shared":
                if name!="leader-analysis" or row[1]!="user":
                    continue
                digest = hashlib.sha256(row[0].replace("\r\n","\n").encode()).hexdigest()
                if digest not in LEGACY_DIGESTS:
                    continue
            body = path.read_text(encoding="utf8")
            if not row or row!=(body,"shared",version):
                c.execute("""INSERT OR REPLACE INTO skills VALUES(?,?,?,1,unixepoch(),'shared')""",
                          (name,version,body))

    def save_evolved_skill(self,name,body,expected_version):
        """Keep previous revisions only for profiles that opt into evolution."""
        if not body.strip() or name not in {"leader-analysis","research-report","practical-experience"}:
            raise ValueError("技能名称或内容无效")
        with closing(self.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT version,body,source FROM skills WHERE name=?", (name,)).fetchone()
            if not row or row[0]!=expected_version or row[2] not in ("shared","evolved"):
                raise ValueError("技能已变更或由用户维护")
            if body == row[1]:
                return row[0]
            c.execute("""CREATE TABLE IF NOT EXISTS skill_revisions(
                name TEXT, version INTEGER, body TEXT, source TEXT, PRIMARY KEY(name,version))""")
            c.execute("INSERT INTO skill_revisions VALUES(?,?,?,?)",(name,*row))
            c.execute("""UPDATE skills SET body=?,source='evolved',version=version+1,created=unixepoch()
                         WHERE name=?""",(body,name))
            return row[0]+1

    def skills(self):
        with closing(self.connect()) as c,c:
            self.sync_skills(c)
            c.row_factory = sqlite3.Row
            return [dict(row) for row in c.execute("""SELECT name,version,body,enabled,source='shared' AS shared
                FROM skills WHERE enabled=1 ORDER BY name!='research-report',name='personal-rules',name""")]

    def chats(self, day=None):
        chats = {}
        with closing(self.connect()) as c:
            sql = "SELECT id,session,body FROM turns" + (" WHERE day=?" if day else "") + " ORDER BY id DESC"
            for key,session,raw in c.execute(sql,(str(day),) if day else ()):
                t = json.loads(raw)
                activity = t.get("activity")
                if isinstance(activity, dict) and isinstance(activity.get("calls"),list):
                    activity["calls"] = [public_call(call) for call in activity["calls"] if isinstance(call,dict)]
                    for call in activity["calls"]:
                        for ref in call.get("references",[]):
                            ref["turnId"] = key
                chat = chats.setdefault(session,dict(id=session,turns=[]))
                chat["title"] = t["question"][:32]
                chat["turns"].append(t)
        for chat in chats.values():
            chat["turns"].reverse()
        return list(chats.values())

    def begin(self, q, skills, *, daily=None):
        session = str(q.session or uuid.uuid4())
        t = dict(question=q.question,day=str(q.day) if q.day else None,wantsReport=q.report,
                 skills={s["name"]:s["version"] for s in skills},created=int(time.time()),
                 offline=q.offline,search=q.search,error="运行中或连接已中断")
        with closing(self.connect()) as c, c:
            if daily is not None:
                # One writer wins even if a second scheduler starts at the same time.
                c.execute("BEGIN IMMEDIATE")
                if daily.get("backfill") and self.name=="system":
                    # Only an explicit manual rerun may add a new version after success.
                    if c.execute("""SELECT 1 FROM turns t LEFT JOIN research_workspaces w ON w.turn_id=t.id
                            WHERE t.research_day=? AND (w.state IS NULL OR (w.state='completed' AND ?=0)
                            OR (w.state='running' AND w.updated>=unixepoch()-?))""",(t["day"],int(bool(daily.get("rerun"))),daily["stale_seconds"])).fetchone():
                        return None
                elif c.execute("SELECT 1 FROM turns WHERE research_day=?",(t["day"],)).fetchone():
                    return None
                t["daily"] = {**daily,"skills":skills}
            key = c.execute("INSERT INTO turns(session,created,body) VALUES(?,?,?)",
                            (session,t["created"],json.dumps(t))).lastrowid
            research.add_run(c,key,session,t["created"],t)
        return Record(self,key,session,t)

    def migrate(self, chats):
        count = 0
        with closing(self.connect()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            for chat in chats:
                digest = hashlib.sha256(json.dumps(chat,sort_keys=True).encode()).hexdigest()
                session = str(uuid.uuid5(uuid.NAMESPACE_URL,digest))
                if c.execute("SELECT 1 FROM turns WHERE session=?",(session,)).fetchone():
                    continue
                for t in chat.get("turns",[]):
                    if not isinstance(t,dict) or not isinstance(t.get("question"),str) or not isinstance(t.get("answer",""),str):
                        raise ValueError("历史记录格式异常")
                    created = int(t.get("created") or time.time())
                    if created>10**11:
                        created //= 1000
                    key = c.execute("INSERT INTO turns(session,created,body) VALUES(?,?,?)",
                                    (session,created,json.dumps(t,ensure_ascii=False))).lastrowid
                    research.add_run(c,key,session,created,{k:v for k,v in t.items() if k!="activity"},historical=True)
                    count += 1
        return count


class Record:
    def __init__(self, profile, key, session, turn):
        self.profile,self.key,self.session,self.turn = profile,key,session,turn
        self.entries = None

    def revision(self):
        with closing(self.profile.connect()) as c:
            return c.execute("""SELECT max(id) FROM turns WHERE session=?
                AND json_extract(body,'$.answer') IS NOT NULL AND json_extract(body,'$.error') IS NULL""",
                (self.session,)).fetchone()[0]

    def checkpoint(self,revision):
        with closing(self.profile.connect()) as c:
            row = c.execute("SELECT entries FROM research_workspaces WHERE session=? AND revision=?",
                            (self.session,revision)).fetchone()
            return json.loads(row[0]) if row else None

    def save(self, call=None):
        with closing(self.profile.connect()) as c, c:
            if self.entries and "answer" in self.turn:
                c.execute("UPDATE research_workspaces SET revision=?,entries=? WHERE session=? AND (revision IS NULL OR revision<=?)",
                          (self.key,json.dumps(self.entries,ensure_ascii=False),self.session,self.key))
            research.update_run(c,self.key,self.turn,call)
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
            if kind in ("delta","reset_text"):
                # Transient text never writes a partial answer or duplicates the SQLite turn.
                yield json.dumps(e,ensure_ascii=False)+"\n"
                continue
            observation = None
            if kind=="stage":
                a["stage"] = e["title"]
                a["steps"].append(e)
            elif kind=="start":
                a["calls"].append(e)
                a["steps"].append({"id":e["id"]})
            elif kind=="end":
                call = next(call for call in a["calls"] if call["id"]==e["id"])
                observation = {**call, **e}
                call.update(public_call(e))
                if "_source" in e:
                    call["_source"] = e["_source"]
                    for ref in e["references"]:
                        ref["turnId"] = self.key
            elif kind=="error":
                self.turn["error"] = e["message"]
            if kind=="done":
                self.finish(e)
            else:
                self.save(observation)
            if kind in ("done","error") and "metrics" in self.turn:
                e["metrics"] = self.turn["metrics"]
            if "memory" in self.turn:
                e["memory"] = self.turn["memory"]
            if kind=="end":
                e = public_call(e)
            yield json.dumps({**e,"session":self.session},ensure_ascii=False)+"\n"
