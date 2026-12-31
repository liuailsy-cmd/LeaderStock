import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

from database.repositories.profiles import Profile
from database.repositories.research import workspace


class ResearchDatabase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.p = Profile("local", self.root)

    def test_evolution_survives_restart(self):
        version = self.p.save_evolved_skill("leader-analysis","新版",6)
        self.assertEqual(version,7)
        p = Profile("local",self.root)
        self.assertIn("新版",[s["body"] for s in p.skills()])
        with self.assertRaises(ValueError):
            p.save_evolved_skill("leader-analysis","过期的写入",6)
        with closing(p.connect()) as c:
            self.assertEqual(c.execute("SELECT version FROM skill_revisions").fetchone(),(6,))

    def test_daily_index_and_current_skills(self):
        from tools.agent.memory.research import publish
        self.p.migrate([dict(turns=[dict(created=57599,question="1"),dict(created=57600,question="2")])])
        self.assertEqual(self.p.chats("1970-01-02")[0]["turns"][0]["question"],"2")
        publish(self.p,"一")
        publish(self.p,"二")
        with closing(self.p.connect()) as c:
            self.assertEqual({r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")},
                             {"turns","skills","research_workspaces"})
            self.assertEqual(c.execute("SELECT body FROM skills WHERE name='personal-rules'").fetchall(),[("二",)])
            self.assertEqual(c.execute("SELECT count(*) FROM research_workspaces").fetchone()[0],1)
        publish(self.p,"")
        self.assertNotIn("personal-rules",[s["name"] for s in self.p.skills()])

    def test_migration(self):
        import sqlite3
        import hashlib
        path = self.root/(hashlib.sha256(b"old").hexdigest()+".sqlite")
        with closing(sqlite3.connect(path)) as c,c:
            c.executescript("""
                CREATE TABLE turns(id INTEGER PRIMARY KEY, session, created, body);
                CREATE TABLE skills(name,version,body,enabled,created);
                CREATE TABLE preferences(category,value);
                CREATE TABLE reviews(id,created,payload);
                CREATE TABLE sdk_sessions(session,revision,entries);
                INSERT INTO skills VALUES('personal-rules',1,'old',0,0),('personal-rules',2,'new',1,0);
                INSERT INTO turns VALUES(1,'s',57600,'{"question":"Q","answer":"A"}');
                INSERT INTO sdk_sessions VALUES('s',1,'[1]');
            """)
        for _ in range(2):
            p = Profile("old",self.root)
            with closing(p.connect()) as c:
                self.assertEqual(c.execute("SELECT day,question,answer FROM turns").fetchone(),("1970-01-02","Q","A"))
                self.assertEqual(c.execute("SELECT turns,entries FROM research_workspaces").fetchone(),(1,"[1]"))
                self.assertEqual(c.execute("SELECT body FROM skills WHERE name='personal-rules'").fetchall(),[("new",)])
        self.assertEqual(len(list((self.root/"backups").glob("*.bak"))),1)

    def test_backfill_and_isolation(self):
        raw = json.dumps(dict(question="历史问题", day="2026-12-28", error="超时",
                              activity=dict(calls=[dict(type="end", id=1, name="risk_filter",
                                                        note="数据不可用", params={"limit":3})])))
        with closing(self.p.connect()) as c, c:
            c.execute("INSERT INTO turns(session,created,body) VALUES ('s',1,?)",(raw,))
        for _ in range(2):
            self.p = Profile("local",self.root)
        with closing(self.p.connect()) as c:
            self.assertEqual(c.execute("SELECT body FROM turns").fetchone()[0],raw)
            self.assertEqual(c.execute("SELECT state,turns,calls,partial FROM research_workspaces").fetchone(),
                             ("failed",1,1,1))
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])
        self.assertTrue(workspace(self.p,"s")["items"][0]["legacy"])
        self.assertIsNone(workspace(Profile("tester",self.root),"s"))

    async def test_stream_and_resume(self):
        q = SimpleNamespace(session="s",day="2026-12-28",question="风险",offline=True,search=False,report=False)
        record = self.p.begin(q,[])
        async def events():
            yield json.dumps(dict(type="start",elapsed=1,name="risk_filter",id=1,params={"codes":["600519"]}))
            yield json.dumps(dict(type="end",elapsed=2,id=1,ms=1,note="待核实",gaps=True,
                                  facts={"600519":"unknown"}))
            yield json.dumps(dict(type="error",elapsed=3,message="已取消"))
        async for line in record.capture(events()):
            self.assertNotIn("facts",json.loads(line))
        q.question = "继续研究"
        self.p.begin(q,[]).finish(dict(data="结束"))
        result = workspace(self.p,"s")
        self.assertEqual(result["goal"],"继续研究")
        self.assertEqual(result["items"][0]["facts"],{"600519":"unknown"})
        with closing(self.p.connect()) as c:
            self.assertEqual(c.execute("SELECT state FROM research_workspaces").fetchall(),
                             [("completed",)])
            self.assertEqual(c.execute("SELECT turns,calls,partial FROM research_workspaces").fetchone(),(2,1,1))
            self.assertNotIn('"facts"',c.execute("SELECT body FROM turns ORDER BY id").fetchone()[0])
