import asyncio
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
from testscript.fixtures_market import seed
from tools.server.services import daily
from tools.agent.sdk_pool import Pool
from database.repositories.profiles import Profile
from database.migrations import initialize


async def reply(*args):
    yield dict(type="message_end",message=dict(role="assistant",stopReason="stop",
               content=[dict(type="text",text="日报")]))


class DailyReport(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root/"market.sqlite"
        seed(self.path)
        self.p = Profile("system",self.root)
        self.pool = Pool()
        self.enterContext(patch.dict(os.environ,LEADER_AGENT="cli"))
        self.now = int(datetime(2020,12,25,17,tzinfo=daily.ZONE).timestamp())
        self.set_progress(4)

    def set_progress(self,n):
        with closing(sqlite3.connect(self.path)) as c,c:
            initialize(c,"collection")
            items = {str(i):dict(ok=i<n) for i in range(5)}
            c.execute("INSERT OR REPLACE INTO daily_collection VALUES(?,?,?,?,?,?,?)",
                      ("2020-12-25","retry",1,self.now,None,json.dumps(items),""))
            c.execute("INSERT OR IGNORE INTO daily_collection VALUES('2020-12-26','closed',1,0,NULL,'{}','')")

    def run_at(self,delta=0):
        return daily.once(self.p,self.path,self.now+delta,self.pool)

    def test_market_breadth_uses_snapshot_only(self):
        result = daily.market_breadth(self.path,"2020-12-23")
        self.assertEqual([r["day"] for r in result["history"]],["2020-12-23","2020-12-22","2020-12-21"])
        self.assertEqual(result["rising"],7)
        self.assertIsNone(daily.market_breadth(self.path,"2020-12-26"))

    async def test_wait_for_threshold(self):
        self.set_progress(3)
        self.assertFalse(await self.run_at(1))
        self.assertFalse(self.p.chats())
        self.set_progress(4)
        with patch("tools.agent.agent_stream.cli_events",side_effect=reply):
            self.assertTrue(await self.run_at(1800))
            self.assertFalse(await self.run_at(18000))
        meta = self.p.chats()[0]["turns"][0]["daily"]
        self.assertEqual(meta["scheduled"],"17:30")
        self.assertEqual(meta["progress"]["missing"],["4"])

    async def test_deadline_without_collection(self):
        with closing(sqlite3.connect(self.path)) as c,c:
            c.execute("DELETE FROM daily_collection WHERE day='2020-12-25'")
        with patch("tools.agent.agent_stream.cli_events",side_effect=reply):
            self.assertFalse(await self.run_at(17999))
            self.assertFalse(await self.run_at(18060))
            self.assertTrue(await self.run_at(18000))
        self.assertEqual(self.p.chats()[0]["turns"][0]["daily"]["progress"]["state"],"到时执行")

    async def test_once_and_restart(self):
        async def fake(cmd,prompt,env,metrics):
            self.assertIn("真龙",prompt)
            self.assertIn("leader-analysis",env["LEADER_SKILLS"])
            yield dict(type="message_end",message=dict(role="assistant",stopReason="stop",
                       content=[dict(type="text",text="报告"*4000)]))
        with patch("tools.agent.agent_stream.cli_events",side_effect=fake) as provider:
            self.assertFalse(await self.run_at(-1))
            self.assertEqual(sum(await asyncio.gather(self.run_at(),self.run_at())),1)
            self.p = Profile("system",self.root)
            self.assertFalse(await self.run_at(600))
            self.assertTrue(await self.run_at(86400))
            self.assertEqual(provider.call_count,2)
        latest = daily.published(self.p)[0]
        self.assertNotIn("answer",latest)
        self.assertEqual(len(daily.published(self.p,archive=True)),2)
        self.assertEqual(len(daily.published(self.p,report_id=latest["id"])[0]["answer"]),8000)
        items = daily.reports(self.p)["runs"]
        self.assertEqual(items[0]["snapshot"],"2020-12-25")
        self.assertEqual(items[0]["day"],"2020-12-26")
        self.assertEqual(items[0]["state"],"completed")
        self.assertEqual(len(items[0]["answer"]),8000)
        self.assertEqual(len(self.p.chats()),2)
        with closing(self.p.connect()) as c:
            data = json.loads(c.execute("SELECT body FROM turns LIMIT 1").fetchone()[0])["daily"]
            self.assertTrue(data["skills"][0]["body"])
            guide = next(s for s in data["skills"] if s["name"]=="leader-analysis")
            self.assertEqual(guide["version"],6)
            self.assertIn("search_metaso",guide["body"])
            report = next(s for s in data["skills"] if s["name"]=="research-report")
            self.assertIn("原文未核实",report["body"])
            self.assertIn("反面证据",report["body"])
            self.assertIn("未触发",guide["body"])
            self.assertIn("六、监管",guide["body"])
            experience = next(s for s in data["skills"] if s["name"]=="practical-experience")
            self.assertEqual(experience["version"],1)
            self.assertIn("分歧转一致",experience["body"])
            self.assertIn("连续缩量加速后突然放量",experience["body"])
            self.assertTrue(data["cli_messages"])
        self.assertFalse(Profile("local",self.root).chats())

    async def test_explicit_rerun(self):
        async def fake(*args):
            yield dict(type="message_end",message=dict(role="assistant",stopReason="stop",
                       content=[dict(type="text",text="报告")]))
        with patch("tools.agent.agent_stream.cli_events",side_effect=fake):
            self.assertTrue(await self.run_at())
            args = self.p,self.path,self.now,self.pool
            self.assertFalse(await daily.once(*args,backfill=True))
            self.assertTrue(await daily.once(*args,backfill=True,rerun=True))
            self.assertFalse(await self.run_at())
            versions = daily.published(self.p,archive=True)
            self.assertEqual(len(versions),2)
            self.assertGreater(versions[0]["id"],versions[1]["id"])
            self.assertTrue(daily.prepare(*args,backfill=True,rerun=True))
            self.assertFalse(daily.prepare(*args,backfill=True,rerun=True))

    async def test_failed_is_not_report(self):
        async def fake(*args):
            yield dict(type="message_end",message=dict(role="assistant",stopReason="length",content=[]))
        with patch("tools.agent.agent_stream.cli_events",side_effect=fake):
            with self.assertRaises(HTTPException):
                await self.run_at()
            self.assertFalse(await self.run_at(10))
        self.assertFalse(daily.published(self.p))
        row = daily.reports(self.p)["runs"][0]
        self.assertEqual(row["state"],"failed")
        self.assertIsNone(row["answer"])
        with patch("tools.agent.agent_stream.cli_events",side_effect=reply):
            self.set_progress(1)
            self.assertTrue(await daily.once(self.p,self.path,self.now-3600,self.pool,backfill=True))
            self.assertFalse(await daily.once(self.p,self.path,self.now,self.pool,backfill=True))
        self.assertEqual(len(self.p.chats()),2)
        self.assertEqual(len(daily.reports(self.p)["runs"]),1)
        self.assertEqual(daily.published(self.p)[0]["day"],"2020-12-25")
        turn = self.p.chats()[0]["turns"][0]
        self.assertTrue(turn["daily"]["backfill"])
        self.assertEqual(turn["skills"]["research-report"],4)
        self.assertEqual(turn["daily"]["snapshot"],"2020-12-25")
