"""Private server snapshots. Run as python -m testscript.backup."""
from contextlib import closing
from datetime import datetime, timezone
import argparse
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile

from database.paths import DATA, ENV, MARKET_DB
from testscript.db_snapshot import create, inspect

BACKUPS = DATA.parent/"LeaderStock-backups"


def backup():
    BACKUPS.mkdir(mode=0o700, exist_ok=True)
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    with tempfile.TemporaryDirectory(dir=BACKUPS) as tmp:
        stage = Path(tmp)/"snapshot"
        create(stage, DATA)
        if (DATA/"activation").is_dir():
            shutil.copytree(DATA/"activation",stage/"activation")
        stage.rename(BACKUPS/name)
    print(BACKUPS/name)


def export_market():
    # Only transfer market.sqlite. No account, activation or conversation files.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"market.sqlite"
        with closing(sqlite3.connect(MARKET_DB.as_uri()+"?mode=ro",uri=True)) as src, closing(sqlite3.connect(path)) as dst:
            src.backup(dst, pages=512)
            dst.execute("PRAGMA journal_mode=DELETE")
        meta = inspect(path)
        import sys
        print(json.dumps(meta),flush=True)
        with path.open("rb") as f:
            shutil.copyfileobj(f,sys.stdout.buffer)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--market", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    if ENV!="production" or MARKET_DB!=DATA/"market.sqlite":
        raise SystemExit("需要正式环境及标准行情库路径")
    export_market() if args.market else backup()
