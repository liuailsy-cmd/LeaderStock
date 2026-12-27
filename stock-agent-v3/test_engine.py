import sqlite3
import unittest
from unittest.mock import patch

from engine import run
from market import DATABASE, Market, db
from strategy import backtest, indicators
import pandas as pd


class Tests(unittest.TestCase):
    def test_report(self):
        from leader_report import build_report, report_prompt
        r = build_report(self.m,dict(day="2026-12-25"))
        self.assertEqual(r["overlap"]["002101"]["ranks"], {"空间龙头":1,"短线趋势":1})
        self.assertEqual(len(r["groups"]),4)
        self.assertEqual([p["sealed"] for p in r["series"]],[86,32,32,62,24])
        self.assertIn("广东鸿图",report_prompt(r))
        earlier = build_report(self.m,dict(day="2026-12-22"))
        self.assertTrue(all(p["day"] <= "2026-12-22" for p in earlier["series"]))
        self.assertFalse(earlier["overlap"].get("002101",{}).get("ranks",{}).get("短线趋势"))

    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.addCleanup(self.c.close)
        self.c.row_factory = sqlite3.Row
        with db.connect(DATABASE, True) as saved:
            saved.backup(self.c)
        self.m = Market(self.c, True)

    def test_week(self):
        self.assertEqual(self.c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(self.c.execute("SELECT count(*) FROM quotes WHERE day BETWEEN '2026-12-21' AND '2026-12-25'").fetchone()[0],27919)
        for i in range(21,26):
            p = {"day":f"2026-12-{i}"}
            self.m.snapshot(p["day"])
            r = run(self.m, "analyze_limit_up", p)
            self.assertAlmostEqual(r["seal_rate"]+r["break_rate"],1)

    @patch("market.tencent", side_effect=AssertionError("duplicate"))
    def test_cache(self, fetch):
        self.m.offline = False
        f = self.m.bars("sh000001","2026-12-21","2026-12-25","week")
        self.assertEqual(len(f),1)
        self.assertEqual(f.open.iloc[0],3613.73)
        self.assertEqual(f.close.iloc[0],3557.74)
        fetch.assert_not_called()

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

    def test_offline_rank(self):
        self.c.execute("DELETE FROM feeds WHERE source='stock_fund_flow_individual_rank_em'")
        self.c.commit()
        result = run(self.m,"multi_factor_screening",{"day":"2026-12-25"})
        self.assertTrue(result["warning"])
        self.assertEqual(result["weights"]["flow"],0)
        self.assertGreater(result["eligible"],4000)

    def test_unknown_and_veto(self):
        self.c.execute("DELETE FROM feeds")
        self.c.commit()
        _, q = self.m.snapshot("2026-12-25")
        st = q[q.name.str.contains("ST")].code.iloc[0]
        r = run(self.m,"risk_filter",dict(day="2026-12-25",codes=[st,"600519"]))
        self.assertEqual(r["results"][st]["status"],"veto")
        self.assertEqual(r["results"]["600519"]["status"],"unknown")

    def test_review(self):
        # The in-memory market backup can contain pre-profile CLI reviews.
        with self.c:
            self.c.execute("DELETE FROM main.reviews")
        t = dict(code="600519",buy_day="2026-12-21",sell_day="2026-12-25",buy=1500,sell=1530,qty=100,fees=20)
        for _ in range(2):
            r = run(self.m,"trade_review",{"trades":[t]})["results"][0]
            self.assertEqual(r["pnl"],2980)
            self.assertAlmostEqual(r["market"]+r["relative"]+r["execution_and_fees"],r["net"])
        self.assertEqual(self.c.execute("SELECT count(*) FROM reviews").fetchone()[0],1)
