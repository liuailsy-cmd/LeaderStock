import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from tools.agent.hooks import Requests, search_mode


class HookTests(unittest.IsolatedAsyncioTestCase):
    def test_mode(self):
        self.assertEqual(search_mode("龙头报告"),"allow")
        self.assertEqual(search_mode("联网前先问我"),"ask")
        self.assertEqual(search_mode("只使用本地数据"),"deny")
        self.assertEqual(search_mode("不要联网"),"deny")

    async def test_timeout_and_cancel(self):
        requests = Requests()
        record = SimpleNamespace(profile=SimpleNamespace(path="a"),session="b")
        async with asyncio.timeout(5) as deadline:
            with patch("tools.agent.hooks.WAIT_SECONDS",0.01):
                events = [item async for item in requests.open(record,dict(kind="scope",prompt="扩大范围？"),deadline)]
                self.assertFalse(events[-1].allow)
                self.assertFalse(requests.pending)
            events = requests.open(record,dict(kind="clarify",prompt="哪家公司？"),deadline)
            self.assertEqual((await anext(events))["type"],"interaction")
            task = asyncio.create_task(anext(events))
            await asyncio.sleep(0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertFalse(requests.pending)
            self.assertIsNotNone(deadline.when())
