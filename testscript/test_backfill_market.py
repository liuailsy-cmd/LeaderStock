import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from database.connection import connect
from database.migrations import initialize
from testscript.fixtures_market import seed
from testscript.backfill_market import fill_day
from tools.market.repair import FLOW


class Backfill(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory()))/"market.sqlite"
        seed(self.path)
        self.db = self.enterContext(connect(self.path))
        initialize(self.db,"collection")
        self.enterContext(redirect_stdout(io.StringIO()))

    def test_skip_and_resume(self):
        day = "2020-12-25"
        with self.db:
            self.db.execute("INSERT INTO daily_flow SELECT day,code,0,0 FROM quotes WHERE day=? AND code!='600519'",(day,))
        with patch("tools.market.repair.suspended",return_value=set()) as suspended, \
             patch("tools.market.repair.history",return_value=(day,"600519",1,2)) as fetch, \
             patch("tools.providers.eastmoney.download") as snapshot,patch("tools.market.store.tencent") as index:
            for _ in range(2):
                self.assertTrue(fill_day(self.db,day,indices=True,dated_feeds=False,labels=[FLOW]))
            fetch.assert_called_once_with(day,FLOW,"600519",("sh600519",16.0))
            suspended.assert_called_once()
            snapshot.assert_not_called()
            index.assert_not_called()

    def test_dated_only(self):
        with patch("testscript.backfill_market.fetch",return_value=1) as fetch, \
             patch("testscript.backfill_market.time.sleep"):
            self.assertTrue(fill_day(self.db,"2020-12-25",indices=False,dated_feeds=True,labels=[]))
            self.assertEqual([x.args[2] for x in fetch.call_args_list],["stock_lhb_detail_em","stock_lhb_jgmmtj_em"])
