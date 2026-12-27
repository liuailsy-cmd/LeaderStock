"""Standalone loopback service for LeaderStock V3."""
import argparse
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from v3 import attach


def build_app():
    public = Path(__file__).parent / "public"
    app = FastAPI(title="LeaderStock V3")
    attach(app)

    @app.get("/")
    def home():
        return FileResponse(public / "v3.html")

    app.mount("/assets", StaticFiles(directory=public),name="assets")
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8774)
    args = parser.parse_args()
    uvicorn.run(build_app(),host="127.0.0.1",port=args.port,proxy_headers=False)
