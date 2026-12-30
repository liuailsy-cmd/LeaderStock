"""Per-turn research policy and pending UI requests. Nothing here grants account privileges."""
import asyncio
import re
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from tools.agent.runtime import runtime

WAIT_SECONDS = runtime.permission_timeout_seconds


def search_mode(question):
    text = re.sub(r"\s+", "", question)
    if re.search(r"(?:不要|不允许|禁止|无需|不准|不能|别|不)(?:使用|用|进行|上网)?(?:联网|外网|搜索|上网|秘塔)|(?:只|仅)(?:用|查|使用|看|依据|基于|允许|限)?本地",text):
        return "deny"
    if re.search(r"(联网|上网|秘塔|搜索).{0,12}(?:问我|征求|先确认|经我|向我确认|我确认|同意|授权|批准|许可)|(?:问我|确认后|同意|授权|批准|许可).{0,12}(?:联网|上网|秘塔|搜索)",text):
        return "ask"
    return "allow"


class Reply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allow: StrictBool
    answer: str = Field(default="",max_length=500)


class Requests:
    def __init__(self):
        self.pending = {}

    async def open(self,record,event,deadline):
        kind = event["kind"]
        if kind not in ("clarify","scope","search"):
            raise ValueError("unknown interaction")
        prompt = event["prompt"].strip()
        if not prompt or len(prompt)>600:
            raise ValueError("invalid interaction")
        token = str(uuid4())
        key = (record.profile.path,record.session,token)
        future = asyncio.get_running_loop().create_future()
        self.pending[key] = (kind,future)
        started = asyncio.get_running_loop().time()
        expires = deadline.when()
        deadline.reschedule(None)
        try:
            yield dict(type="interaction",kind=kind,prompt=prompt,requestId=token,seconds=WAIT_SECONDS)
            try:
                reply = await asyncio.wait_for(future,WAIT_SECONDS)
                state = "已补充" if reply.allow and kind=="clarify" else "已允许" if reply.allow else "已拒绝"
            except TimeoutError:
                reply = Reply(allow=False)
                state = "超时未确认"
            label = {"clarify":"澄清研究需求","scope":"扩展研究范围","search":"使用秘塔搜索"}[kind]
            yield dict(type="stage",title=label+" · "+state)
            yield reply
        finally:
            self.pending.pop(key,None)
            if not future.done():
                future.cancel()
            deadline.reschedule(expires+asyncio.get_running_loop().time()-started)

    def resolve(self,user,session,token,reply):
        item = self.pending.get((user.path,str(session),str(token)))
        if not item or item[1].done():
            raise HTTPException(404,"请求不存在或已结束")
        kind,future = item
        answer = reply.answer.strip()
        if reply.allow and kind=="clarify" and not answer:
            raise HTTPException(422,"请填写研究需求")
        future.set_result(Reply(allow=reply.allow,answer=answer if kind=="clarify" and reply.allow else ""))
        return {"saved":True}
