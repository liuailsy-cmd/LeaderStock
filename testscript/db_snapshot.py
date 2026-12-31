"""Create or verify a private, consistent SQLite migration bundle."""
import argparse
import sys
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]


def inspect(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError(f"Corrupt database: {path.name}")
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        counts = {t:db.execute('SELECT count(*) FROM "' + t.replace('"','""') + '"').fetchone()[0] for t in tables}
    with path.open("rb") as f:
        return dict(sha256=hashlib.file_digest(f, "sha256").hexdigest(), counts=counts)


def create(folder, data=None):
    if data is None:
        sys.path.insert(0,str(ROOT))
        from database.paths import DATA
        data = DATA
    folder.mkdir(mode=0o700)
    out = {}
    paths = [data/"market.sqlite", data/"auth.sqlite", *sorted((data/"users").glob("*.sqlite"))]
    with closing(sqlite3.connect(":memory:")) as guard:
        for i,path in enumerate(paths):
            if not path.is_file():
                raise FileNotFoundError(path)
            guard.execute(f"ATTACH DATABASE ? AS db{i}", (str(path),))
        # Block writes across the source databases for the duration of the backups only.
        guard.execute("BEGIN IMMEDIATE")
        for path in paths:
            target = folder/path.relative_to(data)
            target.parent.mkdir(mode=0o700, exist_ok=True)
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as src, closing(sqlite3.connect(target)) as dest:
                src.backup(dest)
                if path.name=="auth.sqlite":
                    dest.execute("DELETE FROM login_sessions")
                    dest.commit()
                dest.execute("PRAGMA journal_mode=DELETE")
        guard.rollback()
    for path in paths:
        rel = path.relative_to(data)
        out[rel.as_posix()] = inspect(folder/rel)
    (folder/"manifest.json").write_text(json.dumps(out),encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["create","verify"])
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.mode == "create":
        create(args.folder)
    manifest = json.loads((args.folder/"manifest.json").read_text(encoding="utf8"))
    for name,expected in manifest.items():
        actual = inspect(args.folder/name)
        if actual != expected:
            raise ValueError(f"Snapshot mismatch: {name}")
        print(name[:6],{k:v for k,v in actual["counts"].items() if k in ("quotes","bars","accounts","turns","login_sessions","snapshots")})
