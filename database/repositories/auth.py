"""Local authentication, independent of market data and conversation storage."""
import hashlib
import re
import secrets
import sqlite3
import time
from contextlib import closing

from database.migrations import initialize

LIFETIME = 12*3600


def digest(value):
    return hashlib.sha256(value.encode()).digest()


def derive(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=2**17,r=8,p=1,maxmem=256*1024**2,dklen=32)


class Accounts:
    def __init__(self,root,names):
        self.path = root/"auth.sqlite"
        self.folder = root/"activation"
        self.folder.mkdir(parents=True,exist_ok=True)
        with closing(self.connect()) as c,c:
            initialize(c,"auth")
            c.execute("BEGIN IMMEDIATE")
            if "daily_seen" not in {r["name"] for r in c.execute("PRAGMA table_info(accounts)")}:
                c.execute("ALTER TABLE accounts ADD COLUMN daily_seen TEXT")
            for name in names:
                file = self.code_file(name)
                row = c.execute("SELECT password_hash FROM accounts WHERE name=?",(name,)).fetchone()
                if row and (row[0] or file.exists()):
                    continue
                code = secrets.token_urlsafe(18)
                file.write_text(code,encoding="utf8")
                c.execute("INSERT OR REPLACE INTO accounts(name,activation_hash) VALUES(?,?)",(name,digest(code)))

    def daily_seen(self,name):
        with closing(self.connect()) as c:
            return c.execute("SELECT daily_seen FROM accounts WHERE name=?",(name,)).fetchone()[0]

    def acknowledge_daily(self,name,version):
        with closing(self.connect()) as c,c:
            c.execute("UPDATE accounts SET daily_seen=? WHERE name=?",(version,name))

    def code_file(self,name):
        key = name if re.fullmatch("[a-z0-9_-]+",name) else digest(name).hex()
        return self.folder/(key+".txt")

    def connect(self):
        c = sqlite3.connect(self.path,timeout=10)
        c.execute("PRAGMA foreign_keys=ON")
        c.row_factory = sqlite3.Row
        return c

    def authenticate(self,name,password,code=""):
        now = int(time.time())
        with closing(self.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM accounts WHERE name=?",(name,)).fetchone()
            if not row or row["retry_at"]>now:
                return None
            first = row["password_hash"] is None
            if first:
                valid = bool(code) and secrets.compare_digest(digest(code),row["activation_hash"])
            else:
                valid = not code and secrets.compare_digest(derive(password,row["salt"]),row["password_hash"])
            if not valid:
                failures = row["failures"]+1
                c.execute("UPDATE accounts SET failures=?,retry_at=? WHERE name=?",
                          (failures%5,now+300 if failures>=5 else 0,name))
                return None
            if first:
                if len(password)<10:
                    raise ValueError("新密码至少需要 10 个字符")
                salt = secrets.token_bytes(16)
                c.execute("UPDATE accounts SET password_hash=?,salt=?,activation_hash=NULL WHERE name=?",
                          (derive(password,salt),salt,name))
            c.execute("UPDATE accounts SET failures=0,retry_at=0 WHERE name=?",(name,))
            c.execute("DELETE FROM login_sessions WHERE expires<=?",(now,))
            token = secrets.token_urlsafe(32)
            c.execute("INSERT INTO login_sessions VALUES(?,?,?)",(digest(token),name,now+LIFETIME))
        if first:
            self.code_file(name).unlink(missing_ok=True)
        return token

    def resolve(self,token):
        if not token:
            return None
        with closing(self.connect()) as c:
            row = c.execute("SELECT name FROM login_sessions WHERE token_hash=? AND expires>?",
                            (digest(token),int(time.time()))).fetchone()
            return row[0] if row else None

    def logout(self,token):
        with closing(self.connect()) as c,c:
            c.execute("DELETE FROM login_sessions WHERE token_hash=?",(digest(token),))
