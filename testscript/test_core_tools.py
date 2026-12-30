import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from testscript.fixtures_market import seed
from tools.market.store import db, Market
from tools.registry import run
from tools.common import encode


class CoreTools(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = self.root/"market.sqlite"
        seed(path)
        self.c = self.enterContext(db.connect(path))
        self.enterContext(patch.dict("os.environ",LEADER_DAY="2020-12-25"))

    def call(self, tool="query_data", **params):
        data = run(Market(self.c,True),tool,params)
        return json.loads(json.dumps(data,default=encode,allow_nan=False))

    def test_cutoff(self):
        with patch.dict("os.environ",LEADER_DAY="2020-12-23"):
            self.assertEqual(self.call("get_data_catalog",dataset="quotes")["rows"][0]["days"],3)
            self.assertEqual(self.call(dataset="quotes")["day"],"2020-12-23")
            with self.assertRaises(ValueError):
                self.call(dataset="quotes",end="2020-12-24")
            result = self.call("run_backtest",codes=["600519"],start="2020-12-21",signal="close > 0")
            self.assertEqual(result["600519"]["trades"][-1]["sell"],"2020-12-23")
            self.assertTrue(self.call(dataset="financial")["errors"])

    def test_fields_and_filters(self):
        r = self.call(dataset="financial",report="20200930",codes=["600519","600519"],
                      fields=["code","净利润-同比增长"])
        self.assertEqual(r["rows"],[{"code":"600519","净利润-同比增长":9}])
        r = self.call(dataset="quotes",joins=[dict(dataset="limit_up",how="inner",fields=["连板数"])],
                      filters=[dict(field="limit_up_连板数",op=">=",value=4)],limit=1)
        self.assertEqual(r["page"]["total"],2)
        self.assertEqual(r["page"]["next"],1)
        self.assertEqual(self.call(dataset="quotes",joins=[dict(dataset="limit_broken",how="anti")])["page"]["total"],6)
        one = self.call(dataset="quotes",codes=["600519"],joins=[dict(dataset="limit_up",how="left")])
        self.assertIsNone(one["rows"][0]["limit_up_连板数"])
        with self.assertRaises(ValueError):
            self.call(dataset="quotes",joins=[dict(dataset="limit_down",how="anti")])

    def test_group_and_compute(self):
        r = self.call("calculate_statistics",dataset="quotes",start="2020-12-21",group_by=["code"],
                      aggregate=[dict(field="price",op="period_return",alias="ret"),dict(field="price",op="drawdown")],
                      expression="ret / 2",rank_by="result",having=[dict(field="rank",op="=",value=1)])
        self.assertEqual(r["rows"][0]["code"],"000001")
        self.assertAlmostEqual(r["rows"][0]["result"],20)
        self.assertEqual(self.call(dataset="quotes",aggregate=[dict(field="price",op="count")])["rows"][0]["count_price"],7)
        self.assertAlmostEqual(self.call("calculate_statistics",values=[1,2],other=[3,2])["correlation"],-1)
        for expr in ["x.__class__","abs(x)","x ** 3","x / 0"]:
            with self.assertRaises(ValueError):
                self.call("calculate_expression",variables={"x":1},expression=expr)

    def test_close_only(self):
        for period,expected in [("week",1),("day",5)]:
            r = self.call("calculate_indicators",codes=["000001"],period=period,start="2020-12-21")
            self.assertEqual(len(r["rows"]),expected)
            self.assertNotIn("volume",r["rows"][0])
        self.assertEqual(r["rows"][0]["ma5"],12)
        self.assertTrue(self.call(dataset="bars",codes=["000001"])["errors"])

