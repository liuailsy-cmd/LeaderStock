"""One-time upgrade from per-turn research and separate memory tables."""
from contextlib import closing
import json
import sqlite3
import time

from database.migrations import SCHEMAS
from database.repositories import research


def prepare(c,path):
    old = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "research_workspaces" in old:
        return
    if old:
        folder = path.parent/"backups"
        folder.mkdir(exist_ok=True)
        backup = folder/f"{path.stem}-{time.time_ns()}.sqlite.bak"
        with closing(sqlite3.connect(backup)) as dest:
            c.backup(dest)
            if dest.execute("PRAGMA integrity_check").fetchone()!=("ok",):
                raise ValueError("用户库备份校验失败")
    # Run DDL within the caller's transaction. executescript would commit it early.
    c.execute("BEGIN IMMEDIATE")
    if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='research_workspaces'").fetchone():
        return
    c.execute("DROP VIEW IF EXISTS research_workspaces")
    for table in ("skills","turns"):
        if table in old:
            c.execute(f"ALTER TABLE {table} RENAME TO old_{table}")
    for statement in (SCHEMAS/"profile.sql").read_text(encoding="utf8").split(";"):
        if statement.strip():
            c.execute(statement)
    if "turns" in old:
        c.execute("""INSERT INTO turns(id,session,created,body)
                     SELECT id,session,created,body FROM old_turns""")
    if "digests" in old:
        c.execute("UPDATE turns SET summary=(SELECT summary FROM digests WHERE turn=turns.id)")
    if "skills" in old:
        c.execute("""INSERT INTO skills(name,version,body,enabled,created)
                     SELECT name,version,body,enabled,created FROM old_skills WHERE enabled=1""")
    if "research_runs" in old:
        for key,session,goal,day,state,created,updated in c.execute(
                "SELECT turn_id,session,goal,day,state,created,updated FROM research_runs ORDER BY turn_id"):
            research.add_run(c,key,session,created,dict(question=goal,day=day))
            c.execute("UPDATE research_workspaces SET state=?,updated=? WHERE session=?",
                      ("interrupted" if state=="running" else state,updated,session))
    research.backfill(c)
    if "research_evidence" in old:
        for key,seq,name,day,params,status,note,facts,legacy,ms in c.execute(
                "SELECT * FROM research_evidence ORDER BY turn_id,call_id"):
            call = dict(id=seq,name=name,observed=day,params=json.loads(params),note=note,
                        facts=json.loads(facts) if facts else None,failed=status=="failed",ms=ms)
            if not legacy:
                call["gaps"] = status=="partial"
            research.add_evidence(c,key,day,call)
        if c.execute("SELECT coalesce(sum(calls),0) FROM research_workspaces").fetchone()[0] < c.execute(
                "SELECT count(*) FROM research_evidence").fetchone()[0]:
            raise ValueError("研究证据迁移不完整")
    if "sdk_sessions" in old:
        for session,revision,entries in c.execute("SELECT session,revision,entries FROM sdk_sessions"):
            if not c.execute("UPDATE research_workspaces SET revision=?,entries=? WHERE session=?",
                             (revision,entries,session)).rowcount:
                raise ValueError("会话恢复记录缺少对应对话")
    for table in ("research_evidence","research_runs","digests","sdk_sessions","preferences",
                  "reviews","imports","old_skills","old_turns"):
        c.execute(f"DROP TABLE IF EXISTS {table}")
    if c.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("用户库关联校验失败")
