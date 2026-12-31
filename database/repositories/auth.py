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
            columns = {r["name"] for r in c.execute("PRAGMA table_info(accounts)")}
            if "disabled" not in columns:
                c.execute("ALTER TABLE accounts ADD COLUMN disabled INTEGER NOT NULL DEFAULT 0 CHECK(disabled IN (0,1))")
            if "daily_seen" not in columns:
                c.execute("ALTER TABLE accounts ADD COLUMN daily_seen TEXT")
            for name in names:
                file = self.code_file(name)
                row = c.execute("SELECT password_hash,disabled FROM accounts WHERE name=?",(name,)).fetchone()
                if row and (row["disabled"] or row["password_hash"] or file.exists()):
                    continue
                code = secrets.token_urlsafe(18)
                file.write_text(code,encoding="utf8")
                c.execute("""INSERT INTO accounts(name,activation_hash) VALUES(?,?)
                             ON CONFLICT(name) DO UPDATE SET activation_hash=excluded.activation_hash""",
                          (name,digest(code)))

    def list_users(self):
        with closing(self.connect()) as c:
            return [dict(r) for r in c.execute("""SELECT name,disabled,password_hash IS NOT NULL AS activated
                                                  FROM accounts ORDER BY name""")]

    @staticmethod
    def validate_name(name):
        if not re.fullmatch(r"[\w.-]{1,64}",name) or name.casefold()=="system" or name in (".",".."):
            raise ValueError("账号限 1–64 个文字、数字、下划线、短横线或点，system 为保留账号。")

    def set_password(self,name,password,*,create=False):
        self.validate_name(name)
        if not 10 <= len(password) <= 256 or not password.strip():
            raise ValueError("密码长度应为 10–256 个字符，不能全为空格。")
        salt = secrets.token_bytes(16)
        hashed = derive(password,salt)
        with closing(self.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            if create:
                if any(r[0].casefold()==name.casefold() for r in c.execute("SELECT name FROM accounts")):
                    raise ValueError("账号已存在，未修改密码。")
                c.execute("INSERT INTO accounts(name,password_hash,salt) VALUES(?,?,?)",(name,hashed,salt))
            else:
                changed = c.execute("""UPDATE accounts SET password_hash=?,salt=?,activation_hash=NULL,
                                       failures=0,retry_at=0 WHERE name=?""",(hashed,salt,name))
                if not changed.rowcount:
                    raise ValueError("账号不存在。")
                c.execute("DELETE FROM login_sessions WHERE name=?",(name,))
        if not create:
            self.code_file(name).unlink(missing_ok=True)

    def set_disabled(self,name,disabled):
        self.validate_name(name)
        with closing(self.connect()) as c,c:
            if not c.execute("UPDATE accounts SET disabled=? WHERE name=?",(int(disabled),name)).rowcount:
                raise ValueError("账号不存在。")
            if disabled:
                c.execute("DELETE FROM login_sessions WHERE name=?",(name,))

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
            if not row or row["disabled"] or row["retry_at"]>now or name.casefold()=="system":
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
            row = c.execute("""SELECT name FROM login_sessions JOIN accounts USING(name)
                               WHERE token_hash=? AND expires>? AND disabled=0 AND lower(name)!='system'""",
                            (digest(token),int(time.time()))).fetchone()
            return row[0] if row else None

    def logout(self,token):
        with closing(self.connect()) as c,c:
            c.execute("DELETE FROM login_sessions WHERE token_hash=?",(digest(token),))
