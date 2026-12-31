import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing

from testscript.db_snapshot import create, inspect
from testscript.sync_market import copy_db


class Deployment(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_environment(self):
        env = {k:v for k,v in os.environ.items() if not k.startswith("LEADER_")}
        config = self.root/"settings"
        env["LEADER_CONFIG_FILE"] = str(config)
        def read():
            return subprocess.check_output([sys.executable,"-c",
                "from database.paths import ENV,COLLECT,DAILY,PORT; print(ENV,COLLECT,DAILY,PORT)"],
                env=env,text=True).strip()
        self.assertEqual(read(),"development False False 8774")
        config.write_text(f"LEADER_ENV=production\nLEADER_DATA_DIR={self.root}\nLEADER_PORT=8775\n")
        self.assertEqual(read(),"production True True 8775")
        env["LEADER_DAILY"]="false"
        self.assertEqual(read(),"production True False 8775")

    def test_private_snapshot(self):
        (self.root/"users").mkdir()
        for name in ("market.sqlite","auth.sqlite","users/local.sqlite"):
            with closing(sqlite3.connect(self.root/name)) as db,db:
                db.execute("CREATE TABLE login_sessions(id)")
                db.execute("INSERT INTO login_sessions VALUES(1)")
        dest = self.root/"backup"
        create(dest,self.root)
        self.assertEqual(inspect(dest/"auth.sqlite")["counts"]["login_sessions"],0)
        self.assertEqual(inspect(self.root/"auth.sqlite")["counts"]["login_sessions"],1)
        self.assertEqual(len(json.loads((dest/"manifest.json").read_text())),3)
        copy_db(dest/"market.sqlite",self.root/"refresh.sqlite")
        self.assertEqual(inspect(self.root/"refresh.sqlite")["counts"],{"login_sessions":1})
