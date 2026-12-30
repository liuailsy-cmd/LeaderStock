import json
import tempfile
import unittest
from pathlib import Path
from tools.registry import run
from tools.common import encode
from testscript.fixtures_market import seed
from tools.market.store import db, Market


class Replay(unittest.TestCase):
    def setUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory()))/"market.sqlite"
        seed(path)
        self.c = self.enterContext(db.connect(path))
        self.m = Market(self.c, True)

    def test_cache_and_risk(self):
        bars = self.m.bars("sh000001","2020-12-21","2020-12-25","week")
        self.assertEqual((bars.open.iloc[0],bars.close.iloc[0]),(10,15))
        self.assertEqual(self.m.sources[-1]["cached_rows"],5)
        risk = run(self.m,"risk_filter",dict(codes=["000006","600519"]))["results"]
        self.assertEqual(risk["000006"]["status"],"veto")
        self.assertEqual(risk["600519"]["status"],"unknown")
    def test_stock_pool_flow(self):
        result = run(self.m,"multi_factor_screening",dict(codes=["600519"]))
        self.assertEqual(result["eligible"],1)
        self.assertEqual(result["rows"].iloc[0]["main_pct"],5)

    def test_repeat(self):
        def replay():
            rank = run(self.m,"multi_factor_screening",{})
            self.assertEqual(rank["weights"]["flow"],0)
            self.assertEqual(rank["rows"].code.tolist(),["000001","000002","000003","000004","000005","600519"])
            self.assertEqual(rank["rows"].score.iloc[0],100)
            return json.dumps(rank,default=encode,allow_nan=False)
        self.assertEqual(replay(),replay())

    def test_pages(self):
        for tool,key in [("multi_factor_screening","rows"),("get_realtime_quotes","rows"),
                         ("analyze_limit_up","leaders"),("get_sector_stocks","rows")]:
            with self.subTest(tool=tool):
                first = run(self.m,tool,dict(limit=2))
                second = run(self.m,tool,dict(limit=2,offset=2))
                self.assertEqual(first["page"]["next"],2 if tool!="get_sector_stocks" else None)
                self.assertEqual(second["page"]["total"],first["page"]["total"])
                if tool!="get_sector_stocks":
                    self.assertEqual(second[key].iloc[0]["code" if key=="rows" else "代码"],"000003")

    def test_calendar_gap(self):
        with self.c:
            self.c.execute("DELETE FROM sessions WHERE day='2020-12-24'")
        with self.assertRaisesRegex(ValueError,"交易日历缺失"):
            self.m.snapshot("2020-12-25",3)

    def test_empty(self):
        with self.c:
            self.c.execute("UPDATE daily_feeds SET payload='[]' WHERE source LIKE 'stock_zt_pool%'")
        board = run(self.m,"analyze_limit_up",{})
        self.assertEqual(board["height"],0)
        self.assertIsNone(board["seal_rate"])

    def test_missing_and_throttled(self):
        with self.c:
            self.c.execute("DELETE FROM bars WHERE day='2020-12-23'")
            self.c.execute("INSERT INTO cooldown VALUES('push2',9999999999)")
        with self.assertRaisesRegex(ValueError,"不完整"):
            run(self.m,"run_backtest",dict(codes=["600519"],start="2020-12-21"))
        with self.assertRaisesRegex(ValueError,"限流"):
            Market(self.c).feed("stock_zh_a_spot_em")
