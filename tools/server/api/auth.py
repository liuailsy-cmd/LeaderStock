"""Authenticate all private routes before routing or reading request bodies."""
from fastapi import HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from database.paths import PUBLIC, USERS
from database.repositories.auth import Accounts,LIFETIME

COOKIE = "leaderstock_session"


class LoginRequired:
    def __init__(self,app,accounts,profile_for):
        self.app,self.accounts,self.profile_for = app,accounts,profile_for

    async def __call__(self,scope,receive,send):
        if scope["type"]!="http":
            return await self.app(scope,receive,send)
        req = Request(scope)
        path = scope["path"]
        if req.method not in ("GET","HEAD") and req.headers.get("origin",str(req.base_url).rstrip("/"))!=str(req.base_url).rstrip("/"):
            return await JSONResponse({"detail":"无效来源"},403)(scope,receive,send)
        if path not in ("/login","/api/v3/login","/assets/pages/login.js","/assets/css/login.css"):
            token = req.cookies.get(COOKIE)
            name = await run_in_threadpool(self.accounts.resolve,token)
            if name is None:
                response = (RedirectResponse("/login",303) if path in ("/","/v3","/assets/index.html")
                            else JSONResponse({"detail":"请先登录"},401))
                return await response(scope,receive,send)
            req.state.profile = await run_in_threadpool(self.profile_for,name)

        async def private_send(message):
            if message["type"]=="http.response.start":
                message["headers"].extend([(b"cache-control",b"no-store"),(b"x-frame-options",b"DENY"),
                                           (b"x-content-type-options",b"nosniff")])
            await send(message)
        await self.app(scope,receive,private_send)


def install_auth(app,profiles,directory,profile_for):
    accounts = Accounts(USERS.parent if directory==USERS else directory,profiles)
    app.state.accounts = accounts
    app.add_middleware(LoginRequired,accounts=accounts,profile_for=profile_for)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","testserver"])

    @app.get("/login")
    def page():
        return FileResponse(PUBLIC/"login.html")

    @app.post("/api/v3/login")
    def login(request:Request,response:Response,body:dict):
        name,password,code = [body.get(k,"") for k in ("name","password","code")]
        if not all(isinstance(x,str) and len(x)<=256 for x in (name,password,code)) or not password:
            raise HTTPException(400,"请检查登录信息")
        name = name.strip()
        try:
            token = accounts.authenticate(name,password,code.strip())
        except ValueError as exc:
            raise HTTPException(400,str(exc)) from exc
        if not token:
            raise HTTPException(401,"账号、密码或激活码有误。连续失败 5 次后请等待 5 分钟。")
        old = request.cookies.get(COOKIE)
        if old:
            accounts.logout(old)
        response.set_cookie(COOKIE,token,max_age=LIFETIME,httponly=True,samesite="strict",
                            secure=request.url.scheme=="https")
        return {"user":name}

    @app.post("/api/v3/logout")
    def logout(request:Request,response:Response):
        accounts.logout(request.cookies[COOKIE])
        response.delete_cookie(COOKIE)
        return {"saved":True}
