"""Standalone loopback service for LeaderStock V3."""
import argparse
from database.paths import PUBLIC, MARKET_DB, COLLECT, DAILY, PORT
from tools.server.services import schedule

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from tools.server.api.research import attach


def build_app(*, scheduled=None, market_path=MARKET_DB):
    public = PUBLIC
    app = FastAPI(title="LeaderStock V3")
    attach(app)
    schedule.attach(app, market_path, COLLECT if scheduled is None else scheduled,
                    DAILY if scheduled is None else scheduled)

    @app.get("/")
    def home():
        return FileResponse(public / "index.html")

    app.mount("/assets", StaticFiles(directory=public),name="assets")
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    uvicorn.run(build_app(),host="127.0.0.1",port=args.port,proxy_headers=False)
