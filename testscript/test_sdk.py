"""Drive real pi against a disposable OpenAI-compatible loopback endpoint."""
import json
import os
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from testscript.auth_fixture import session_headers
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from tools.server.api import personal
from tools.server.api import research as v3


class ReplayHandler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append(payload)
        prompts = [str(m["content"]) for m in payload["messages"] if m["role"]=="user"]
        text = " ".join(prompts)
        answer = ",".join(k for k in ["ALPHA","BETA","GAMMA"] if k in text) or "empty"
        if "SLOW" in prompts[-1]:
            self.server.started.set()
            self.server.resume.wait(8)
        if "OVERFLOW" in prompts[-1]:
            self.send_response(400)
            self.send_header("Content-Type","application/json")
            self.end_headers()
            self.wfile.write(b'{"error":{"message":"maximum context length exceeded","code":"context_length_exceeded"}}')
            return
        self.send_response(200)
        self.send_header("Content-Type","text/event-stream")
        self.end_headers()
        chunks = [dict(choices=[dict(index=0,delta=dict(role="assistant",content=answer),finish_reason=None)]),
                  dict(choices=[dict(index=0,delta={},finish_reason="stop")],
                       usage=dict(prompt_tokens=62000 if "COMPACT" in prompts[-1] else 32,completion_tokens=2,total_tokens=62002 if "COMPACT" in prompts[-1] else 34))]
        if "THINKING" in prompts[-1]:
            chunks.insert(0,dict(choices=[dict(index=0,delta=dict(role="assistant",reasoning_content="private-marker"),finish_reason=None)]))
        if "TOOL" in prompts[-1] and payload["messages"][-1]["role"]=="user":
            chunks[0]["choices"][0]["delta"] = dict(role="assistant",tool_calls=[
                dict(index=0,id="fixture_call",type="function",function=dict(name="query_data",
                     arguments=json.dumps(dict(dataset="limit_up",day="2020-12-25"))))])
            chunks[1]["choices"][0]["finish_reason"]="tool_calls"
        if "ASKHOOK" in prompts[-1] and payload["messages"][-1]["role"]=="user":
            name,params = ("search_metaso",dict(query="测试公司公告")) if "ASKHOOKSEARCH" in prompts[-1] else (
                "ask_research_user",dict(kind="clarify",prompt="研究哪只股票？"))
            chunks[0]["choices"][0]["delta"] = dict(role="assistant",tool_calls=[
                dict(index=0,id="hook_call",type="function",function=dict(name=name,arguments=json.dumps(params)))])
            chunks[1]["choices"][0]["finish_reason"]="tool_calls"
        try:
            for chunk in chunks:
                data = dict(id="reply",object="chat.completion.chunk",created=1,model="local",**chunk)
                self.wfile.write(("data: "+json.dumps(data)+"\n\n").encode())
            self.wfile.write(b"data: [DONE]\n\n")
        except ConnectionError:
            pass


class SDK(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        server = self.server = ThreadingHTTPServer(("127.0.0.1",0),ReplayHandler)
        server.calls = []
        server.started = threading.Event()
        server.resume = threading.Event()
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.resume.set)
        provider = dict(baseUrl=f"http://127.0.0.1:{server.server_port}/v1",apiKey="fixture",
                        api="openai-completions",models=[dict(id="local",name="Fixture",contextWindow=65536,maxTokens=4096)])
        (self.root/"models.json").write_text(json.dumps(dict(providers=dict(replay=provider))))
        (self.root/"settings.json").write_text(json.dumps(dict(defaultProvider="replay",defaultModel="local",compaction=dict(enabled=True,reserveTokens=8192,keepRecentTokens=64))))
        self.enterContext(patch.dict(os.environ,PI_CODING_AGENT_DIR=str(self.root),LEADER_AGENT="sdk",
                                     SILICONFLOW_API_KEY="",SILICONFLOW_MODEL="",METASO_API_KEY="",
                                     NO_PROXY="localhost,127.0.0.1",PI_OFFLINE="1"))
        self.enterContext(patch.object(v3,"install",lambda app,users:personal.install(app,users,self.root)))

    def client(self):
        app = FastAPI()
        v3.attach(app)
        self.auth = [session_headers(app,n) for n in ("local","tester")]
        return TestClient(app)

    def ask(self,c,text,sid=None,user=0,stream=False):
        r = c.post("/api/v3/run",headers=self.auth[user],
                   json=dict(action="pi",question=text,session=sid,stream=stream))
        self.assertEqual(r.status_code,200,r.text[:300])
        return json.loads(r.text.splitlines()[-1]) if stream else r.json()

    def test_interaction(self):
        with patch.dict(os.environ,METASO_API_KEY="fixture"),self.client() as c,ThreadPoolExecutor(1) as executor:
            for question,allow in [("ASKHOOK",True),("ASKHOOKSEARCH 联网前先问我",False)]:
                job=executor.submit(self.ask,c,question,None,0,True)
                pending=c.app.state.pool.requests.pending
                for _ in range(150):
                    if pending or job.done():
                        break
                    time.sleep(.05)
                if not pending:
                    self.fail("未收到确认请求")
                _,sid,token=next(iter(pending))
                url=f"/api/v3/interaction/{sid}/{token}"
                data=dict(allow=allow,answer="甲公司")
                self.assertEqual(c.post(url,headers=self.auth[1],json=data).status_code,404)
                if allow:
                    self.assertEqual(c.post(url,headers=self.auth[0],json={"allow":True}).status_code,422)
                c.post(url,headers=self.auth[0],json=data).raise_for_status()
                self.assertEqual(c.post(url,headers=self.auth[0],json=data).status_code,404)
                self.assertEqual(job.result(timeout=5)["type"],"done")
                messages=json.dumps(self.server.calls[-1]["messages"],ensure_ascii=False)
                self.assertIn("甲公司" if allow else "未获本轮联网许可",messages)
                self.assertFalse(pending)

    def test_overflow(self):
        with self.client() as c:
            result = self.ask(c,"OVERFLOW",stream=True)
            self.assertEqual(result["type"],"error")
            turn = c.get("/api/v3/me",headers=self.auth[0]).json()["chats"][0]["turns"][0]
            self.assertEqual(turn["metrics"]["failure"],"context")
            self.assertNotIn("answer",turn)
            self.assertEqual(self.ask(c,"BETA",result["session"])["data"],"BETA")

    def test_concurrency(self):
        with self.client() as c, ThreadPoolExecutor(3) as executor:
            sid = self.ask(c,"ALPHA")["session"]
            slow = executor.submit(self.ask,c,"SLOW",sid,0,True)
            self.assertTrue(self.server.started.wait(5))
            self.assertEqual(self.ask(c,"busy",sid,stream=True)["type"],"error")
            peer = executor.submit(self.ask,c,"BETA",None,1)
            other = executor.submit(self.ask,c,"GAMMA")
            path = "/api/v3/cancel/"+sid
            self.assertFalse(c.post(path,headers=self.auth[1]).json()["cancelled"])
            self.assertTrue(c.post(path,headers=self.auth[0]).json()["cancelled"])
            self.assertEqual(slow.result(timeout=5)["message"],"已取消")
            self.server.resume.set()
            self.assertEqual(peer.result()["data"],"BETA")
            self.assertEqual(other.result()["data"],"GAMMA")
            self.assertEqual(self.ask(c,"recall",sid)["data"],"ALPHA")

    def test_thinking_progress(self):
        with self.client() as c:
            response = c.post("/api/v3/run", headers=self.auth[0],
                              json=dict(action="pi", question="THINKING ALPHA", stream=True))
            events = [json.loads(line) for line in response.text.splitlines()]
            phases = [e for e in events if e.get("phase")]
            self.assertEqual([e["phase"] for e in phases], ["thinking","thought"])
            self.assertGreaterEqual(phases[1]["ms"], 0)
            self.assertNotIn("private-marker",response.text)
            self.assertEqual("".join(e["text"] for e in events if e["type"]=="delta"),"ALPHA")
            self.assertFalse(any(e["type"]=="reset_text" for e in events))
            self.assertEqual(events[-1]["data"],"ALPHA")

    def test_full_tool_output(self):
        import sqlite3
        from contextlib import closing
        from testscript.fixtures_market import seed
        path = self.root/"large.sqlite"
        seed(path)
        payload = "A"*11000 + "CENTER_MARKER" + "B"*11000
        with closing(sqlite3.connect(path)) as c, c:
            c.execute("UPDATE daily_feeds SET payload=json_set(payload,'$[0].extra',?) "
                      "WHERE source='stock_zt_pool_em'",(payload,))
        with patch.dict(os.environ,LEADER_MARKET_DB=str(path)),self.client() as c:
            self.ask(c,"ALPHA TOOL")
            message = self.server.calls[-1]["messages"][-1]
            self.assertEqual(message["role"],"tool")
            self.assertIn(payload,message["content"])

    def test_tools_and_crash(self):
        from testscript.fixtures_market import seed
        path = self.root/"fixture.sqlite"
        seed(path)
        with patch.dict(os.environ,LEADER_MARKET_DB=str(path)),self.client() as c:
            sid = self.ask(c,"ALPHA TOOL")["session"]
            self.assertEqual(self.server.calls[-1]["messages"][-1]["role"],"tool")
            self.assertIn("limit_up",str(self.server.calls[-1]["messages"][-1]))
            self.assertIn("当前对话研究工作区",str(self.server.calls[-1]["messages"]))
            path = "/api/v3/workspace/"+sid
            self.assertEqual(c.get(path,headers=self.auth[1]).status_code,404)
            self.assertEqual(c.get(path,headers=self.auth[0]).status_code,404)
            chat = c.get("/api/v3/me", headers=self.auth[0]).json()["chats"][0]
            self.assertNotIn("facts",chat["turns"][0]["activity"]["calls"][0])
            ref = chat["turns"][0]["activity"]["calls"][0]["references"][0]
            self.assertEqual((ref["id"],ref["dataset"]),(1,"limit_up"))
            self.assertNotIn("_source",chat["turns"][0]["activity"]["calls"][0])
            source_path = f"/api/v3/sources/{ref['turnId']}/1"
            self.assertTrue(c.get(source_path,headers=self.auth[0]).json()["groups"][0]["rows"])
            self.assertEqual(c.get(source_path,headers=self.auth[1]).json()["groups"],[])
            from tools.agent.memory.workspace import workspace
            from database.repositories.profiles import Profile
            state = workspace(Profile("local", self.root),sid)
            self.assertIsNone(workspace(Profile("tester", self.root),sid))
            self.assertEqual(state["calls"],1)
            self.assertEqual(state["items"][0]["name"],"query_data")
            self.assertTrue(state["items"][0]["facts"])
            worker = next(iter(c.app.state.pool.workers.values()))
            async def crash():
                worker.proc.kill()
                await worker.proc.wait()
            c.portal.call(crash)
            replay = self.ask(c,"recall",sid)
            self.assertTrue(replay["metrics"]["restored"])
            self.assertIn("fixture_call",str(self.server.calls[-1]["messages"]))
            self.assertIn("当前对话研究工作区",str(self.server.calls[-1]["messages"]))
            self.assertEqual(replay["data"],"ALPHA")

    def test_compaction(self):
        with self.client() as c:
            sid = self.ask(c,"ALPHA "+"hello "*200)["session"]
            self.ask(c,"more "*200,sid)
            result = self.ask(c,"COMPACT",sid)
            self.assertTrue(result["metrics"]["compactions"],result["metrics"])
            event = result["metrics"]["compactions"][0]
            self.assertIsNone(event["failure"])
            self.assertTrue(event["success"])
            self.assertLess(event["after"],event["before"])
        with self.client() as c:
            self.assertEqual(self.ask(c,"recall",sid)["data"],"ALPHA")

    def test_idle_and_fallback(self):
        with self.client() as c:
            c.app.state.pool.ttl = 0.02
            sid = self.ask(c,"ALPHA")["session"]
            time.sleep(.1)
            follow = self.ask(c,"again",sid)
            self.assertTrue(follow["metrics"]["restored"])
            from tools.agent.sdk_pool import StartupError
            with patch("tools.agent.sdk_pool.Pool.acquire",side_effect=StartupError):
                result = self.ask(c,"again",sid)
                self.assertEqual(result["data"],"ALPHA")
                self.assertEqual(result["metrics"]["fallback"],"sdk_startup")
                self.assertEqual(result["metrics"]["backend"],"cli")
            self.assertEqual(self.ask(c,"again",sid)["data"],"ALPHA")

    def test_compare(self):
        for backend in ["cli","sdk"]:
            with patch.dict(os.environ,LEADER_AGENT=backend),self.client() as c:
                sid = None
                stats = []
                for phrase in ["ALPHA","again","recall"]:
                    result = self.ask(c,phrase,sid)
                    sid = result["session"]
                    self.assertEqual(result["data"],"ALPHA")
                    m = result["metrics"]
                    self.assertEqual(m["backend"],backend)
                    stats.append((m["firstTextMs"],m["usage"]["totalTokens"]))
                print(backend,"(firstTextMs, simulated tokens)",stats)

    def test_memory_updates(self):
        with self.client() as c:
            headers = self.auth[0]
            for value in ["first_rule","second_rule"]:
                self.assertTrue(c.post("/api/v3/rules",headers=headers,
                    json={"body":value}).is_success)
                if value=="first_rule":
                    sid = self.ask(c,"ALPHA")["session"]
                else:
                    self.ask(c,"recall",sid)
            messages = json.dumps(self.server.calls[-1]["messages"])
            self.assertNotIn("first_rule",messages)
            self.assertEqual(messages.count("second_rule"),1)
            self.assertTrue(c.post("/api/v3/rules",headers=headers,json={"body":"only_custom"}).is_success)
            answer = self.ask(c,"after skill change",sid)
            self.assertTrue(answer["metrics"]["restored"])
            self.assertEqual(answer["data"],"ALPHA")
            self.assertEqual(json.dumps(self.server.calls[-1]["messages"]).count("only_custom"),1)

    def test_restart(self):
        with self.client() as c:
            first = self.ask(c,"ALPHA",stream=True)
            self.assertEqual(first.get("data"),"ALPHA",first)
            sid = first["session"]
            self.assertEqual(first["metrics"]["backend"],"sdk")
            for i in range(1,30):
                result = self.ask(c,f"follow {i}",sid)
                self.assertEqual(result["data"],"ALPHA")
                self.assertTrue(result["metrics"]["reused"])
            users = [m for m in self.server.calls[-1]["messages"] if m["role"]=="user"]
            self.assertEqual(len(users),30)
            self.assertEqual(json.dumps(users).count("ALPHA"),1)
            tools = {t["function"]["name"] for t in self.server.calls[-1]["tools"]}
            self.assertEqual(len(tools),8)
            self.assertFalse(tools & {"trade_review","query_user_data","search_metaso","bash","read","write"})
        with self.client() as c:
            resumed = self.ask(c,"recall",sid)
            self.assertEqual(resumed["data"],"ALPHA")
            self.assertTrue(resumed["metrics"]["restored"])
            self.assertEqual(resumed["metrics"]["usage"]["input"],32)
