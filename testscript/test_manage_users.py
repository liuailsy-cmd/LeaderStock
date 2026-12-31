import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from database.repositories.auth import Accounts
from tools.server.api.personal import install
from testscript import manage_users


class UserManagement(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        app = FastAPI()
        install(app,["local","tester"],self.root)
        self.client = self.enterContext(TestClient(app))
        self.store = Accounts(self.root,())
        self.payload = {"name":"研究员","password":"temporary-pass-1"}

    def command(self,action,password=None):
        with patch.object(manage_users,"DATA",self.root), patch("builtins.print"), \
             patch("sys.argv",["users",action,self.payload["name"]]), \
             patch.object(manage_users,"password_prompt",return_value=password):
            manage_users.main()

    def test_lifecycle_while_running(self):
        def login():
            return self.client.post("/api/v3/login",json=self.payload).status_code
        def me():
            return self.client.get("/api/v3/me")
        self.assertEqual(login(),401)
        self.command("create",self.payload["password"])
        self.assertEqual(login(),200)
        self.assertEqual(me().json()["user"],"研究员")
        self.client.post("/api/v3/rules",json={"body":"保留个人技能"}).raise_for_status()
        self.command("passwd","temporary-pass-2")
        self.assertEqual(me().status_code,401)
        self.assertEqual(login(),401)
        self.payload["password"]="temporary-pass-2"
        self.assertEqual(login(),200)
        self.command("disable")
        self.assertEqual(me().status_code,401)
        self.assertEqual(login(),401)
        self.command("passwd","temporary-pass-3")
        self.payload["password"]="temporary-pass-3"
        self.assertEqual(login(),401)
        self.command("enable")
        self.assertEqual(me().status_code,401)
        self.assertEqual(login(),200)
        self.assertIn("保留个人技能",me().text)
        self.assertEqual(self.client.post("/api/v3/users",json={}).status_code,404)
        self.assertEqual(set(self.store.list_users()[0]),{"name","disabled","activated"})

    def test_guards_and_pending_activation(self):
        for name in ("SYSTEM","../path","LOCAL",""):
            with self.assertRaises(ValueError):
                self.store.set_password(name,"temporary-pass",create=True)
        with self.assertRaises(ValueError):
            self.store.set_password("any","short",create=True)
        self.store.set_disabled("local",True)
        code=self.store.code_file("local")
        self.assertIsNone(self.store.authenticate("local","temporary-pass",code.read_text()))
        self.store.set_password("local","temporary-pass")
        self.assertFalse(code.exists())
        self.assertIsNone(Accounts(self.root,["local"]).authenticate("local","temporary-pass"))

    def test_existing_database(self):
        root = self.root/"old"
        root.mkdir()
        with closing(sqlite3.connect(root/"auth.sqlite")) as db,db:
            db.execute("""CREATE TABLE accounts(name TEXT PRIMARY KEY,activation_hash BLOB,salt BLOB,
                       password_hash BLOB,failures INTEGER DEFAULT 0,retry_at INTEGER DEFAULT 0,daily_seen TEXT)""")
            db.execute("INSERT INTO accounts(name,daily_seen) VALUES('existing','version')")
        store=Accounts(root,())
        self.assertEqual(store.daily_seen("existing"),"version")
        self.assertFalse(store.list_users()[0]["disabled"])
