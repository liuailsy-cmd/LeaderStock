from datetime import date
from threading import Lock
from fastapi import Request
from tools.server.api.auth import install_auth
from pydantic import BaseModel, Field
from database.repositories.profiles import Profile
from database.paths import USERS


class Rules(BaseModel):
    body:str = Field(max_length=1500)


class ImportRequest(BaseModel):
    chats:list[dict] = Field(max_length=500)


def install(app, users, directory=USERS):
    profiles = {name:Profile(name,directory) for name in dict.fromkeys(users) if name!="system"}
    lock = Lock()

    def profile_for(name):
        # Only called for a valid session. Never create a profile from an unverified login name.
        with lock:
            if name not in profiles:
                profiles[name] = Profile(name,directory)
            return profiles[name]

    install_auth(app,profiles,directory,profile_for)

    def current(request: Request):
        return request.state.profile

    @app.get("/api/v3/sources/{turn_id}/{number}")
    def source(request:Request,turn_id:int,number:int):
        from database.repositories.sources import source_detail
        return source_detail(current(request),turn_id,number)

    @app.get("/api/v3/me")
    def me(request:Request, day:date | None=None):
        p = current(request)
        return dict(user=p.name,chats=p.chats(day),skills=p.skills())

    @app.post("/api/v3/rules")
    def rules(request:Request, body:Rules):
        from tools.agent.memory.research import publish
        publish(current(request),body.body)
        return {"saved":True}

    @app.post("/api/v3/import")
    def migrate(request:Request, body:ImportRequest):
        return dict(imported=current(request).migrate(body.chats))

    return current
