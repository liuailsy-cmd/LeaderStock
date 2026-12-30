import os
import sqlite3
import unittest
from unittest.mock import patch

from tools.registry import run
from tools.market.store import DATABASE, Market, db
from tools.backtest.signals import backtest
from tools.technical.indicators import indicators
import pandas as pd


@unittest.skipUnless(os.getenv("LEADER_HISTORY")=="1","historical cache required")
class HistoricalTests(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.addCleanup(self.c.close)
        self.c.row_factory = sqlite3.Row
        with db.connect(DATABASE, True) as saved:
            saved.backup(self.c)
        self.m = Market(self.c, True)

    def test_historical_evidence(self):
        results = [run(self.m,"analyze_limit_up",dict(day=f"2026-12-{i}")) for i in range(21,26)]
        self.assertEqual([r["sealed"] for r in results],[86,32,32,62,24])
        self.assertEqual(results[1]["day"],"2026-12-22")
        self.assertIn("广东鸿图",results[-1]["leaders"]["名称"].values)

    def test_week(self):
        self.assertEqual(self.c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(self.c.execute("SELECT count(*) FROM quotes WHERE day BETWEEN '2026-12-21' AND '2026-12-25'").fetchone()[0],27919)
        for i in range(21,26):
            p = {"day":f"2026-12-{i}"}
            self.m.snapshot(p["day"])
            r = run(self.m, "analyze_limit_up", p)
            self.assertAlmostEqual(r["seal_rate"]+r["break_rate"],1)

    @patch("tools.market.store.tencent", side_effect=AssertionError("duplicate"))
    def test_cache(self, fetch):
        self.m.offline = False
        f = self.m.bars("sh000001","2026-12-21","2026-12-25","week")
        self.assertEqual(len(f),1)
        self.assertEqual(f.open.iloc[0],3613.73)
        self.assertEqual(f.close.iloc[0],3557.74)
        fetch.assert_not_called()

    def test_offline_rank(self):
        self.c.execute("DELETE FROM daily_feeds WHERE source='stock_fund_flow_individual_rank_em'")
        self.c.commit()
        result = run(self.m,"multi_factor_screening",{"day":"2026-12-25","weights":{"technical":40,"flow":30}})
        self.assertTrue(result["warning"])
        self.assertEqual(result["weights"]["flow"],0)
        self.assertGreater(result["eligible"],4000)

    def test_unknown_and_veto(self):
        self.c.execute("DELETE FROM daily_feeds")
        self.c.commit()
        _, q = self.m.snapshot("2026-12-25")
        st = q[q.name.str.contains("ST")].code.iloc[0]
        r = run(self.m,"risk_filter",dict(day="2026-12-25",codes=[st,"600519"]))
        self.assertEqual(r["results"][st]["status"],"veto")
        self.assertEqual(r["results"]["600519"]["status"],"unknown")

class Calculations(unittest.TestCase):
    def test_indicators(self):
        f = indicators(pd.DataFrame(dict(close=range(1,66),high=range(1,66),volume=[1]*64+[2])))
        self.assertTrue(f.breakout.iloc[-1])
        self.assertEqual(f.ma5.iloc[-1],63)
        self.assertEqual(f.rsi14.iloc[-1],100)
        self.assertTrue(pd.isna(f.bull.iloc[0]))

    def test_no_lookahead(self):
        f = pd.DataFrame(dict(day=["a","b","c","d"],open=[1,10,8,12],volume=[1]*4,
                              high=[20]*4,low=[1]*4,breakout=[True,True,True,True]))
        r = backtest(f,"breakout",0)
        self.assertEqual(r["sample"],2)
        self.assertAlmostEqual(r["max_drawdown"],.2)
        self.assertAlmostEqual(r["total_return"],.2)
        self.assertEqual(r["win_rate"],.5)
        self.assertAlmostEqual(r["payoff"],2.5)
