import json
import sqlite3
import unittest
from datetime import date
from unittest.mock import patch

import pandas as pd

from database.migrations import initialize
from tools.market.collect import fetch
from tools.market.store import Market
from tools.registry import run


class DailyFeeds(unittest.TestCase):
    def setUp(self):
        self.c = sqlite3.connect(":memory:")
        self.addCleanup(self.c.close)
        initialize(self.c, "quotes")

    def test_migrate(self):
        self.c.execute("CREATE TABLE feeds(source TEXT,params TEXT,fetched INTEGER,payload TEXT)")
        self.c.executemany("INSERT INTO feeds VALUES (?,?,?,?)",[
            ("stock_zt_pool_em",json.dumps(dict(date="20261225")),1798450608,"[]"),
            ("stock_yjbb_em",json.dumps(dict(date="20260930")),1798450608,"[]"),
            ("gov_cn","{}",1798450608,"[]"),("metaso","key",1798450608,"[]")])
        initialize(self.c,"market")
        initialize(self.c,"market")
        self.assertEqual(dict(self.c.execute("SELECT source,day FROM daily_feeds")),
                         {"stock_zt_pool_em":"2026-12-25","stock_yjbb_em":"2026-12-28","gov_cn":"2026-12-28"})
        self.assertEqual(self.c.execute("SELECT count(*) FROM feeds").fetchone()[0],4)
        self.assertEqual(dict(self.c.execute("SELECT day,feeds FROM daily_coverage")),
                         {"2026-12-25":1,"2026-12-28":2})

    def test_collect_and_replay(self):
        market = Market(self.c,True)
        for day,title in [("2020-12-24","A"),("2020-12-25","B"),("2020-12-25","C")]:
            with patch("tools.market.collect.today",return_value=date.fromisoformat(day)), \
                 patch("tools.market.store.policies",return_value=pd.DataFrame([{"title":title}])):
                fetch(self.c,day,"gov_cn",{},["title"])
        for day,expected in [("2020-12-24","A"),("2020-12-25","C")]:
            result = run(market,"track_market_hotspots",dict(day=day))
            self.assertEqual(result["policies"][0]["title"],expected)
        self.assertEqual(run(market,"track_market_hotspots",dict(day="2020-12-23"))["policies"],[])
        with self.assertRaisesRegex(ValueError,"不支持"):
            fetch(self.c,"2020-12-23","gov_cn",{},["title"])

    def test_report_period_is_not_snapshot_day(self):
        market = Market(self.c,True)
        for day,roe in [("2020-12-24",10),("2020-12-25",11)]:
            payload = [dict(股票代码="600519",净资产收益率=roe,最新公告日期="2020-10-31",
                            **{"净利润-同比增长":5,"营业总收入-营业总收入":100})]
            self.c.execute("INSERT INTO daily_feeds VALUES (?,?,?,0,?)",
                           (day,"stock_yjbb_em",json.dumps(dict(date="20200930")),json.dumps(payload)))
        args = dict(codes=["600519"],report="20200930")
        for day,expected in [("2020-12-24",10),("2020-12-25",11)]:
            result = run(market,"get_financial_metrics",dict(args,day=day))
            self.assertEqual(result["rows"].roe.iloc[0],expected)
        with self.assertRaisesRegex(ValueError,"未更新"):
            run(market,"get_financial_metrics",dict(args,day="2020-12-23"))
