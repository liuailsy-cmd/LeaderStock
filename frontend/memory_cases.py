"""Offline synthetic dialogues in disposable profiles."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from personal import Profile
from research_memory import context

CASES = [("首板","只看低位首板","600519",1530),("趋势","只研究放量突破","600519",1470)]


def demo():
    with TemporaryDirectory() as d:
        for i,(name,rule,code,sell) in enumerate(CASES):
            user = Profile(name,Path(d))
            turns = [dict(question=rule,answer="已记录，待核对量能。")]
            turns.extend(dict(question=f"第{j}轮核查",answer="行情"*(1500 if i else 40)+"尾部风险") for j in range(1,10))
            user.migrate([dict(turns=turns)])
            q = SimpleNamespace(session=user.chats()[0]["id"],question=f"复盘{code}，继续{name}",day="2026-12-25")
            result = context(user,q,user.skills())
            layers = result["layers"]
            assert "尾部风险" in layers["近期对话"][-1]["answer"]
            assert rule in layers["会话摘要"][0][1]
            assert context(user,q,user.skills()) == result
            print("首轮摘要",layers["会话摘要"][0][1])
            from research_memory import set_preference
            set_preference(user,"选股风格",rule)
            other = SimpleNamespace(session=None,question=q.question,day=q.day)
            fresh = context(Profile(name,Path(d)),other,user.skills())["layers"]
            assert fresh["长期偏好"] == {"选股风格":rule} and not fresh["会话摘要"]
            print("跨会话",fresh["长期偏好"])
            import subprocess,sys,os,json
            from personal import ROOT
            tx = dict(code=code,buy_day="2026-12-21",sell_day=q.day,buy=1500,sell=sell,qty=100,fees=20)
            subprocess.run([sys.executable,"web_worker.py","trade_review"],cwd=ROOT,
                env={**os.environ,"LEADER_USER_DB":str(user.path)},check=True,stdout=subprocess.PIPE,
                input=json.dumps(dict(offline=True,trades=[tx])).encode())
            from research_memory import lessons
            from contextlib import closing
            with closing(user.connect()) as c:
                recalled = lessons(c,q)
                assert len(recalled)==1 and recalled[0]["净盈亏"]==(sell-1500)*100-20
                assert not lessons(c,SimpleNamespace(question=q.question,day="2026-12-24"))
                print("模拟复盘",recalled)
            from research_memory import publish
            publish(user,rule)
            publish(user,rule+"，复核量能")
            publish(user,rule+"，复核量能")
            skills = user.skills()
            assert skills[-1]["version"]==2 and skills[-1]["body"]==rule+"，复核量能"
            result = context(user,q,skills)
            from fastapi import FastAPI
            from fastapi.testclient import TestClient
            import v3,personal
            from unittest.mock import patch
            app = FastAPI()
            with patch.object(v3,"install",lambda app,users:personal.install(app,users,Path(d))):
                v3.attach(app,[case[0] for case in CASES])
            client = TestClient(app)
            headers = {"X-Profile":str(i)}
            args = dict(action="pi",session=q.session,question=q.question,day=q.day)
            preview = client.post("/api/v3/memory",headers=headers,json=args)
            assert preview.json()["stats"]==result["stats"]
            with patch.object(v3,"execute",return_value="模拟回答") as call:
                assert client.post("/api/v3/run",headers=headers,json=args).status_code==200
                prompt,env = call.call_args.args[1],call.call_args.args[-1]
                assert rule in prompt and "尾部风险" in prompt and str((sell-1500)*100-20) in prompt
                assert skills[-1]["body"] in env["LEADER_SKILLS"]
                assert CASES[1-i][1] not in prompt+env["LEADER_SKILLS"]
            print(name,skills[-1]["body"],result["stats"])


if __name__=="__main__":
    demo()
