import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from testscript.auth_fixture import session_headers
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from tools.server.api import personal
from tools.server.api import research as v3


class Isolation(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.enterContext(patch.dict("os.environ",LEADER_AGENT="cli"))
        self.a = personal.Profile("local",self.path)
        self.b = personal.Profile("tester",self.path)
        app = FastAPI()
        with patch.object(v3,"install",lambda app,users:personal.install(app,users,self.path)):
            v3.attach(app)
        self.client = TestClient(app)
        self.auth = [session_headers(app,n) for n in ("local","tester")]

    def send(self,i,**params):
        return self.client.post("/api/v3/run",headers=self.auth[i],json=params)

    def test_skills_and_sessions(self):
        with closing(self.a.connect()) as c,c:
            c.execute("INSERT OR REPLACE INTO skills VALUES ('leader-analysis',2,'local-only',1,0,'user')")
        self.assertNotIn("local-only", [s["body"] for s in self.b.skills()])
        self.assertEqual(self.a.skills()[0], self.b.skills()[0])
        self.assertEqual(self.a.skills()[0]["name"], "research-report")
        leader = next(s for s in self.b.skills() if s["name"]=="leader-analysis")
        self.assertIn("当前龙头未来几天上涨评分",leader["body"])
        self.assertIn("第 1、3、5 个交易日",leader["body"])
        self.assertEqual(self.client.get("/api/v3/me").status_code,401)
        self.assertEqual(self.client.get("/api/v3/me",headers={"X-Profile":"2"}).status_code,401)
        self.assertEqual(self.client.get("/api/v3/users",headers=self.auth[0]).status_code,404)
        async def reply(*args):
            yield dict(type="message_end",message=dict(role="assistant",stopReason="stop",
                       content=[dict(type="text",text="答"*6500)]))
        with patch("tools.agent.agent_stream.cli_events",side_effect=reply) as mock:
            response = self.send(0,action="pi",question="问",report=True)
            self.assertEqual(response.status_code,200,response.text[:80])
            guide = mock.call_args.args[2]["LEADER_SKILLS"]
            self.assertIn("local-only",guide)
            self.assertIn("name: research-report",guide)
            self.assertIn("name: practical-experience",guide)
            self.assertNotIn("全文精简到",mock.call_args.args[1])
            self.assertNotIn("report",response.json())
            session = response.json()["session"]
            self.assertEqual(self.send(1,action="pi",session=session,question="续").status_code,404)
            self.assertEqual(self.send(0,action="pi",session=session,question="续").status_code,200)
            self.assertIn("问",mock.call_args.args[1])
        self.assertFalse(self.b.chats())
        turns = self.a.chats()[0]["turns"]
        self.assertEqual(len(turns),2)
        self.assertEqual(len(turns[0]["answer"]),6500)
        self.assertEqual(turns[0]["skills"]["leader-analysis"],2)

    def test_removed_endpoints(self):
        self.assertEqual(self.send(0,action="trade_review",trades=[]).status_code,422)
        self.assertEqual(self.client.post("/api/v3/preference",headers=self.auth[0],json={}).status_code,404)

    def test_stream(self):
        async def fake(*args):
            for e in [dict(type="stage",title="读取"),dict(type="done",data="回答",report={"day":"2020-12-25"})]:
                yield json.dumps(dict(e,elapsed=20))+"\n"
        with patch("tools.agent.agent_stream.generate",fake):
            r=self.send(1,action="pi",question="提问",stream=True)
        t=self.b.chats()[0]["turns"][0]
        self.assertEqual(t["answer"],"回答")
        self.assertEqual(t["activity"]["steps"][0]["title"],"读取")
        self.assertEqual(t["report"]["day"],"2020-12-25")
        self.assertEqual(self.b.chats()[0]["id"],json.loads(r.text.splitlines()[0])["session"])
        self.assertFalse(self.a.chats())

    def test_import(self):
        data=[dict(turns=[dict(question="q",answer="a")])]
        self.assertEqual(self.a.migrate(data),1)
        self.assertEqual(self.a.migrate(data),0)
        self.assertFalse(self.b.chats())
