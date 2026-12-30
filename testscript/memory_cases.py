"""Offline synthetic dialogues in disposable profiles."""
import os
from pathlib import Path
from testscript.auth_fixture import session_headers
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from database.repositories.profiles import Profile
from tools.agent.memory.research import context

CASES = [("首板","只看低位首板","600519",1530),("趋势","只研究放量突破","600519",1470)]


async def reply(*args):
    yield dict(type="message_end",message=dict(role="assistant",stopReason="stop",
               content=[dict(type="text",text="模拟回答")]))


def demo():
    with TemporaryDirectory() as d:
        from tools.server.api import research as v3
        from testscript.fixtures_market import seed
        path = Path(d)/"market.sqlite"
        seed(path)
        for i,(name,rule,code,sell) in enumerate(CASES):
            user = Profile(name,Path(d))
            turns = [dict(question=rule,answer="已记录，待核对量能。")]
            turns.extend(dict(question=f"第{j}轮核查",answer="行情"*(1500 if i else 40)+"尾部风险") for j in range(1,10))
            user.migrate([dict(turns=turns)])
            q = SimpleNamespace(session=user.chats()[0]["id"],question=f"研究{code}，继续{name}",day="2020-12-25")
            result = context(user,q,user.skills())
            layers = result["layers"]
            assert "尾部风险" in layers["近期对话"][-1]["answer"]
            assert rule in layers["会话摘要"][0][1]
            assert context(user,q,user.skills()) == result
            print("首轮摘要",layers["会话摘要"][0][1])
            from tools.agent.memory.research import publish
            publish(user,rule)
            publish(user,rule+"，复核量能")
            publish(user,rule+"，复核量能")
            skills = user.skills()
            rules = next(s for s in skills if s["name"]=="personal-rules")
            assert rules["version"]==2 and rules["body"]==rule+"，复核量能"
            result = context(user,q,skills)
            from fastapi import FastAPI
            from fastapi.testclient import TestClient
            from tools.server.api import personal
            from unittest.mock import patch
            app = FastAPI()
            with patch.object(v3,"install",lambda app,users:personal.install(app,users,Path(d))):
                v3.attach(app,[case[0] for case in CASES])
            client = TestClient(app)
            headers = session_headers(app,name)
            args = dict(action="pi",session=q.session,question=q.question,day=q.day)
            preview = client.post("/api/v3/memory",headers=headers,json=args)
            assert preview.json()["stats"]==result["stats"]
            from unittest.mock import Mock
            with patch.dict(os.environ,LEADER_AGENT="cli"), patch("tools.agent.agent_stream.cli_events",Mock(side_effect=reply)) as call:
                assert client.post("/api/v3/run",headers=headers,json=args).status_code==200
                prompt,env = call.call_args.args[1],call.call_args.args[2]
                assert rule in prompt and "尾部风险" in prompt
                assert rules["body"] in env["LEADER_SKILLS"]
                assert CASES[1-i][1] not in prompt+env["LEADER_SKILLS"]
            print(name,rules["body"],result["stats"])


if __name__=="__main__":
    demo()
