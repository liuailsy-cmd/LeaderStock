import asyncio
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from database.connection import connect
from tools.server.services import schedule
from tools.market.collect import collect, feeds, save_bulk
from tools.market.store import Market
from tools.registry import run


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("tools.market.collect.logger"))
        self.enterContext(patch("tools.market.repair.logger"))
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "market.sqlite"
        schedule.setup(self.path)
        self.now = int(datetime(2026, 12, 28, 16, 30, tzinfo=schedule.ZONE).timestamp())

    def test_retry_cap_survives_restart(self):
        now = self.now
        self.assertIsNone(schedule.claim(self.path, now-1))
        for n in range(6):
            job = schedule.claim(self.path, now)
            self.assertEqual(job["attempts"], n+1)
            self.assertIsNone(schedule.claim(self.path, now))
            schedule.finish(self.path, job, now+25, {"行情":dict(ok=False)})
            schedule.setup(self.path)
            now += 1825
            self.assertIsNone(schedule.claim(self.path, now-1))
        self.assertIsNone(schedule.claim(self.path, now))
        last = schedule.status(self.path)["runs"][0]
        self.assertEqual((last["retries"], last["state"], last["retry_at"]), (5,"failed",None))
        self.assertEqual(schedule.claim(self.path, self.now+86400)["attempts"], 1)

    def test_repair_only_missing(self):
        with connect(self.path) as c:
            day = "2026-12-28"
            c.execute("INSERT INTO sessions VALUES (?,?)", (day,"2026-12-25"))
            with patch("tools.market.collect.today",return_value=datetime.fromisoformat(day).date()), \
                 patch("tools.market.collect.snapshots.snapshot", return_value=([{}], {})), \
                 patch("tools.market.collect.Market.bars", side_effect=ValueError("缺少指数")), \
                 patch("tools.market.collect.fetch", return_value=3) as fetch:
                result = collect(c, day, {})
                self.assertEqual(fetch.call_count, len(feeds(day)))
                result["涨停池"]["ok"] = False
                fetch.reset_mock()
                collect(c, day, result)
                fetch.assert_called_once()
                self.assertEqual(fetch.call_args.args[2], "stock_zt_pool_em")

    def test_bulk_feeds_reach_local_tools(self):
        import pandas as pd
        from datetime import date
        day = "2020-12-25"
        with connect(self.path) as c, patch("tools.market.collect.today",return_value=date.fromisoformat(day)):
            c.execute("INSERT INTO quotes VALUES (?,?,?,?,?,?,?)",(day,"600519","样例","行业","SH",12,1))
            c.execute("INSERT INTO sessions VALUES (?,?)",(day,"2020-12-24"))
            bars = pd.DataFrame([{"代码":"600519","今开":11,"最高":13,"最低":10,"最新价":12,"成交量":100}])
            flow = pd.DataFrame([{"代码":"600519","今日主力净流入-净占比":7,"今日主力净流入-净额":300}])
            self.assertEqual(save_bulk(c,day,"stock_zh_a_spot_em",bars),1)
            self.assertEqual(save_bulk(c,day,"stock_fund_flow_individual_rank_em",flow),1)
            m = Market(c,True)
            self.assertEqual(m.bars("600519",day,day).close.iloc[0],12)
            self.assertEqual(m.daily_flow(day).main_pct.iloc[0],7)
            self.assertTrue(m.daily_flow("2020-12-24").empty)
            self.assertEqual(m.daily_flow(day,"600519")["主力净流入-净额"].iloc[0],300)

    def test_nontrading_subprocess(self):
        with connect(self.path) as c, c:
            c.execute("INSERT INTO sessions VALUES ('2026-12-28','2026-12-25')")
        job = schedule.claim(self.path, self.now-86400)
        asyncio.run(schedule.attempt(self.path, job))
        self.assertEqual(schedule.status(self.path)["runs"][0]["state"], "closed")

    def test_history_resume_and_public_status(self):
        from tools.market import repair
        import pandas as pd
        from time import monotonic
        day = "2026-12-28"
        job = schedule.claim(self.path,self.now)
        with connect(self.path) as c,c:
            for code in ("600519","600520"):
                c.execute("INSERT INTO quotes VALUES(?,?,?,?,?,?,?)",(day,code,"A","B","SH",12,1))
            result = {}
            flow = pd.DataFrame([{"日期":day,"收盘价":12,"主力净流入-净额":101,"主力净流入-净占比":3}])
            with patch.object(repair,"suspended",return_value={"600520"}), \
                 patch.object(repair,"tencent",return_value=[[day,11,12,13,10,100]]) as bars, \
                 patch("akshare.stock_fund_flow_individual_hist_em",return_value=flow) as fetch:
                repair.repair(c,day,result,monotonic()+5)
                repair.repair(c,day,result,monotonic()+5)
                bars.assert_called_once()
                fetch.assert_called_once()
            self.assertEqual(result["主力资金"]["suspended"],1)
            self.assertEqual(c.execute("SELECT amount FROM daily_flow").fetchone()[0],101)
        result["测试项"] = dict(ok=False,detail="private failure")
        with patch("tools.server.services.schedule.logger") as log:
            schedule.finish(self.path,job,self.now,result,"private failure")
            log.return_value.error.assert_called_once()
        status = schedule.status(self.path)
        self.assertNotIn("private failure",str(status))
        self.assertEqual(status["runs"][0]["items"]["个股日线"]["stored"],1)

    def test_mismatched_history(self):
        from tools.market.repair import history, BARS, FLOW
        import pandas as pd
        with patch("tools.market.repair.tencent",return_value=[["2026-12-29",11,12,13,10,100]]), \
             patch("akshare.stock_fund_flow_individual_hist_em",return_value=pd.DataFrame([
                 {"日期":"2026-12-28","收盘价":13,"主力净流入-净额":1,"主力净流入-净占比":2}])):
            for label in (BARS,FLOW):
                with self.assertRaises(ValueError):
                    history("2026-12-28",label,"600519",("sh600519",12))

    def test_limit_stops_only_fund_requests(self):
        from tools.market import repair
        from time import monotonic
        day = "2026-12-28"
        def sample(day,label,code,target):
            if label==repair.FLOW:
                raise RuntimeError("限流")
            return target[0],day,11,13,10,12,100,"fixture",1
        with connect(self.path) as c,c,patch.object(repair,"suspended",return_value=set()), \
             patch.object(repair,"history",side_effect=sample) as fetch:
            for code in ("600519","600520"):
                c.execute("INSERT INTO quotes VALUES(?,?,?,?,?,?,?)",(day,code,"A","B","SH",12,1))
            result = {}
            repair.repair(c,day,result,monotonic()+5)
            self.assertTrue(repair.cooling(c))
            self.assertEqual(fetch.call_count,3)
            self.assertTrue(result[repair.BARS]["ok"])
            self.assertFalse(result[repair.FLOW]["ok"])
            repair.repair(c,day,result,monotonic()+5)
            self.assertEqual(fetch.call_count,3)

    def test_tools_ignore_online_flag(self):
        with connect(self.path) as c, patch("tools.providers.eastmoney.download") as fetch:
            with self.assertRaisesRegex(ValueError, "未更新"):
                run(Market(c, False), "get_realtime_quotes", {"day":"2020-12-25","offline":False})
            fetch.assert_not_called()

    def test_metaso_cache_scope_and_expiry(self):
        with connect(self.path) as c, patch("tools.search.metaso.settings", return_value={"metaso":"test"}), \
             patch("tools.providers.metaso.Metaso") as provider, patch.dict(os.environ, LEADER_USER_DB="a"):
            m = Market(c, True)
            provider.return_value.search.return_value = [{"title":"测试"}]
            args = dict(query="公开 新闻", day="2026-12-25")
            run(m,"search_metaso",args)
            with patch("tools.search.metaso.settings",side_effect=AssertionError):
                run(m,"search_metaso",dict(args, query="公开   新闻"))
            self.assertTrue(m.sources[-1]["cached"])
            self.assertEqual(provider.return_value.search.call_count, 1)
            c.execute("UPDATE feeds SET fetched=fetched-1801")
            run(m,"search_metaso",args)
            run(m,"search_metaso",dict(args,day="2026-12-24"))
            os.environ["LEADER_USER_DB"] = "b"
            run(m,"search_metaso",args)
            self.assertEqual(provider.return_value.search.call_count, 4)
