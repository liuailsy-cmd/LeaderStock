import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import personal
import v3


class Isolation(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.a = personal.Profile("local",self.path)
        self.b = personal.Profile("tester",self.path)
        app = FastAPI()
        with patch.object(v3,"install",lambda app,users:personal.install(app,users,self.path)):
            v3.attach(app)
        self.client = TestClient(app)

    def send(self,i,**params):
        return self.client.post("/api/v3/run",headers={"X-Profile":str(i)},json=params)

    def test_skills_and_sessions(self):
        with closing(self.a.connect()) as c,c:
            c.execute("UPDATE skills SET enabled=0")
            c.execute("INSERT INTO skills VALUES ('leader-analysis',2,'local-only',1,0)")
        self.assertNotEqual(self.b.skills()[0]["body"],"local-only")
        self.assertEqual(self.client.get("/api/v3/me").status_code,403)
        self.assertEqual(self.client.get("/api/v3/me",headers={"X-Profile":"2"}).status_code,403)
        self.assertEqual(self.client.get("/api/v3/users").json(),["local","tester"])
        with patch.object(v3,"execute",return_value="答"*6500) as mock:
            response = self.send(0,action="pi",question="问")
            self.assertEqual(response.status_code,200,response.text[:80])
            self.assertEqual(mock.call_args.args[-1]["LEADER_SKILLS"],"local-only")
            session = response.json()["session"]
            self.assertEqual(self.send(1,action="pi",session=session,question="续").status_code,404)
            self.assertEqual(self.send(0,action="pi",session=session,question="续").status_code,200)
            self.assertIn("问",mock.call_args.args[1])
        self.assertFalse(self.b.chats())
        turns = self.a.chats()[0]["turns"]
        self.assertEqual(len(turns),2)
        self.assertEqual(len(turns[0]["answer"]),6500)
        self.assertEqual(turns[0]["skills"]["leader-analysis"],2)

    def test_review(self):
        tx = dict(code="600519",buy_day="2026-12-21",sell_day="2026-12-25",buy=1500,sell=1530,qty=100,fees=20)
        for i in [0,1,0]:
            tx["qty"]+=10
            r=self.send(i,action="trade_review",trades=[tx])
            self.assertEqual(r.status_code,200,r.text[:100])
            self.assertEqual(len(r.json()["data"]["prior"]),int(tx["qty"]==130))

    def test_stream(self):
        async def fake(*args):
            for e in [dict(type="stage",title="读取"),dict(type="done",data="回答",report={"day":"2026-12-25"})]:
                yield json.dumps(dict(e,elapsed=20))+"\n"
        with patch("agent_stream.generate",fake):
            r=self.send(1,action="pi",question="提问",stream=True)
        t=self.b.chats()[0]["turns"][0]
        self.assertEqual(t["answer"],"回答")
        self.assertEqual(t["activity"]["steps"][0]["title"],"读取")
        self.assertEqual(t["report"]["day"],"2026-12-25")
        self.assertEqual(self.b.chats()[0]["id"],json.loads(r.text.splitlines()[0])["session"])
        self.assertFalse(self.a.chats())

    def test_import(self):
        data=[dict(turns=[dict(question="q",answer="a")])]
        self.assertEqual(self.a.migrate(data),1)
        self.assertEqual(self.a.migrate(data),0)
        self.assertFalse(self.b.chats())
