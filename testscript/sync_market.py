"""Refresh development market data via a verified SQLite online backup."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import time

from database.paths import DATA, ENV, MARKET_DB
from testscript.db_snapshot import inspect
from testscript.restart_server import busy


def copy_db(src, dest):
    deadline = time.monotonic()+90
    def progress(status, remaining, total):
        if time.monotonic()>deadline:
            raise TimeoutError("行情库繁忙，请稍后再试")
    with closing(sqlite3.connect(src.as_uri()+"?mode=ro",uri=True)) as db, closing(sqlite3.connect(dest)) as out:
        db.backup(out, progress=progress)


def sync():
    if ENV!="development" or MARKET_DB != DATA/"market.sqlite" or busy():
        raise SystemExit("只能更新空闲开发环境的默认行情库")
    DATA.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DATA) as tmp:
        path = Path(tmp)/"market.sqlite"
        with subprocess.Popen(["ssh","-T","-o","BatchMode=yes","tx-jianmu-01",
                "cd /home/ubuntu/project/LeaderStock && .venv/bin/python -m testscript.backup --market"],
                stdout=subprocess.PIPE) as child:
            header = child.stdout.readline(65536)
            with path.open("wb") as f:
                shutil.copyfileobj(child.stdout,f)
            if child.wait()!=0:
                raise SystemExit("下载失败，未修改本地库")
        meta = json.loads(header)
        if inspect(path)!=meta or "quotes" not in meta["counts"] or busy():
            raise SystemExit("校验失败或本地任务运行中，未修改本地库")
        if MARKET_DB.exists():
            old = DATA/"backups"/f"market-{time.time_ns()}.sqlite"
            old.parent.mkdir(exist_ok=True)
            copy_db(MARKET_DB,old)
            print("保留原行情库",old)
        copy_db(path,MARKET_DB)
        print("行情同步完成，报价记录",meta["counts"]["quotes"])


if __name__=="__main__":
    sync()
