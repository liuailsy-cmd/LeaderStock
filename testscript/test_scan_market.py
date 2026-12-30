import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

from database.connection import connect
from testscript.scan_market import scan


class MarketScan(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = self.enterContext(connect(root/"market.sqlite"))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(redirect_stderr(io.StringIO()))
        self.enterContext(patch("testscript.scan_market.time.sleep"))
        self.start, self.end = date(2020,12,18), date(2020,12,22)
        self.days = ["2020-12-18", "2020-12-21", "2020-12-22"]
        self.rows = [
            dict(code=code, name="样本", sector="模拟", exchange=exchange, price=10.0, pct=1.0)
            for code,exchange in [("000001","SZ"),("600001","SH"),("830001","BJ")]
        ]

    def calendar(self, db):
        with db:
            db.executemany("INSERT INTO sessions VALUES (?,?)",
                           zip(self.days, ["2020-12-17", *self.days]))

    def test_resume_after_partial_failure(self):
        with patch("database.repositories.calendar.refresh_calendar",self.calendar), \
             patch("tools.providers.eastmoney.download",
                   side_effect=[self.rows, self.rows[:2], self.rows]) as download:
            self.assertEqual(scan(self.db,self.start,self.end),1)
            self.assertEqual([c.args[0] for c in download.call_args_list],self.days)
        self.assertEqual(self.db.execute("SELECT count(*) FROM quotes").fetchone()[0],6)
        with patch("tools.providers.eastmoney.download",return_value=self.rows) as download:
            self.assertEqual(scan(self.db,self.start,self.end),0)
            self.assertEqual(scan(self.db,self.start,self.end),0)
            download.assert_called_once_with("2020-12-21")
        self.assertEqual(self.db.execute("SELECT count(*) FROM quotes").fetchone()[0],9)

    def test_check_only_reports_missing_without_writes(self):
        self.calendar(self.db)
        before = self.db.total_changes
        with patch("tools.providers.eastmoney.download") as download:
            self.assertEqual(scan(self.db,self.start,self.end,check_only=True),1)
            download.assert_not_called()
        self.assertEqual(self.db.total_changes,before)

    def test_invalid_range_and_incomplete_calendar(self):
        with self.assertRaises(ValueError):
            scan(self.db,self.end,self.start)
        self.calendar(self.db)
        self.db.execute("DELETE FROM sessions WHERE day='2020-12-21'")
        with self.assertRaisesRegex(ValueError,"日历"):
            scan(self.db,self.start,self.end,check_only=True)
