"""Deterministic, fictional data. Only write into a new, disposable database."""
import json
import sys
from pathlib import Path

from tools.market.store import INDEX, Market, db, scan_market


def seed(path):
    Path(path).touch(exist_ok=False)
    codes = [f"00000{i}" for i in range(1,7)] + ["600519"]
    with db.connect(path) as c, c:
        Market(c, True)

        def feed(source, rows, **params):
            c.execute("INSERT INTO daily_feeds VALUES(?,?,?,0,?)",
                      (day, source, json.dumps(params, sort_keys=True), json.dumps(rows)))

        previous = "2020-12-18"
        for i in range(5):
            day = f"2020-12-{21+i}"
            c.execute("INSERT INTO sessions VALUES(?,?)", (day, previous))
            previous = day
            rows = [dict(code=code,name="ST样本" if j==5 else f"样本{j}",sector="模拟",
                         exchange="SH" if j==6 else "SZ",price=float(10+j+i*(j==0)),
                         pct=float(10-j)) for j,code in enumerate(codes)]
            c.execute("INSERT INTO snapshots VALUES(?,?,?,?)",
                      (day,len(rows),scan_market.checksum(day,rows),day))
            c.executemany("INSERT INTO quotes VALUES(?,?,?,?,?,?,?)",[(day,*r.values()) for r in rows])
            for symbol in [*INDEX,"sh600519"]:
                c.execute("INSERT INTO bars VALUES(?,?,?,?,?,?,?,?,?)",
                          (symbol,day,10+i,12+i,9+i,11+i,100,"fixture",0))
            date = day.replace("-","")
            feed("stock_zt_pool_em", [dict(代码=r["code"],名称=r["name"],连板数=5-j,
                 换手率=j+1,所属行业="模拟",涨跌幅=r["pct"],炸板次数=0)
                 for j,r in enumerate(rows[:4])],date=date)
            feed("stock_zt_pool_zbgc_em",[{"代码":codes[-1]}],date=date)
        feed("stock_yjbb_em",[dict(股票代码=code,净资产收益率=20-j,
             最新公告日期="2020-10-31",**{"净利润-同比增长":15-j,
             "营业总收入-营业总收入":100}) for j,code in enumerate(codes)],date="20200930")
        feed("stock_fund_flow_individual_hist_em",[{"日期":day,"主力净流入-净占比":5}],
             symbol="600519",market="sh")


if __name__ == "__main__":
    seed(sys.argv[1])
