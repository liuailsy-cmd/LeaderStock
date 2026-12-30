"""按北京时间从早到晚逐日补行情。直接修改文件末尾参数并运行。"""
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from database.connection import connect
from database.migrations import initialize
from database.paths import MARKET_DB
from database.repositories import snapshots
from testscript.scan_market import sessions
from tools.market.collect import DATED_FEEDS, feeds, fetch
from tools.market.collection_log import logger
from tools.market.repair import BARS, FLOW, repair
from tools.market.store import Market
from tools.market.symbols import INDEX


def fill_day(db, day, *, indices, dated_feeds, labels):
    problems = []
    market = Market(db,offline=False)
    active = db.execute("SELECT 1 FROM daily_collection WHERE day=? AND state='running' AND due>?",
                        (day,int(time.time()))).fetchone()
    if active:
        print("  定时任务正在采集该日，跳过，请稍后重跑。")
        return False

    # 校验整日快照。没有可信收盘基准时，不写入逐股数据。
    try:
        rows,meta = snapshots.snapshot(db,day)
        print("  全市场收盘", "已有，跳过" if meta["cached"] else "已入库",len(rows),"只",flush=True)
        if not meta["cached"]:
            time.sleep(1)
    except Exception:
        logger().exception("%s 全市场收盘校验或采集失败",day)
        problems.append("全市场收盘")
        rows = []

    if indices:
        for code,name in INDEX.items():
            try:
                if db.execute("SELECT 1 FROM bars WHERE symbol=? AND day=?",(code,day)).fetchone():
                    continue
                market.bars(code,day,day)
                print("  已补",name,flush=True)
            except Exception:
                logger().exception("%s 指数 %s",day,code)
                problems.append(name)
            time.sleep(0.3)

    if dated_feeds:
        for label,source,params,columns in feeds(day):
            if source not in DATED_FEEDS:
                continue
            key = json.dumps(params,sort_keys=True)
            if db.execute("SELECT 1 FROM daily_feeds WHERE day=? AND source=? AND params=?",
                          (day,source,key)).fetchone():
                continue
            try:
                n = fetch(db,day,source,params,columns)
                print(f"  已补 {label} {n} 条",flush=True)
            except Exception:
                logger().exception("%s %s",day,label)
                problems.append(label)
            time.sleep(1)

    if labels and rows:
        result = {}
        def progress(processed):
            if processed:
                print(f"  本轮已处理 {processed} 个缺项",flush=True)
            else:
                for label in labels:
                    item = result[label]
                    print(f"  {label} 已有 {item['stored']}/{item['expected']} 只，停牌 {item['suspended']} 只",flush=True)

        repair(db,day,result,float("inf"),labels=labels,progress=progress)
        for label in labels:
            item = result[label]
            print(f"  {label} 入库 {item['stored']}/{item['expected']} 只",flush=True)
            if not item["ok"]:
                problems.append(label)
    print("  仍缺 " + "、".join(problems) if problems else "  所选项目已齐全",flush=True)
    return not problems


if __name__ == "__main__":
    # 修改这里。起止日期都包含在内，仅选已收盘交易日。
    start_date = "2026-10-15"
    end_date = "2026-12-29"
    include_indices = True       # 四个指数的日线
    include_dated_feeds = True   # 涨停、炸板、龙虎榜、机构交易
    include_bars = True          # 个股日线
    include_flow = True          # 主力资金，逐股查询可能耗时较长

    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        if start > end:
            raise ValueError("开始日期不能晚于结束日期")
        now = datetime.now(timezone(timedelta(hours=8)))
        end = min(end,now.date()-timedelta(days=int(now.hour<15)))
        if start > end:
            print("区间内没有已收盘的日期。")
            sys.exit(0)
        labels = [name for name,on in ((BARS,include_bars),(FLOW,include_flow)) if on]
        incomplete = []
        print(f"数据库 {MARKET_DB}")
        with connect(MARKET_DB) as db:
            initialize(db,"market","collection")
            days = sessions(db,start.isoformat(),end.isoformat(),check_only=False)
            print(f"{start} 至 {end}，共 {len(days)} 个交易日")
            for index,day in enumerate(days,1):
                print(f"[{index}/{len(days)}] {day}",flush=True)
                try:
                    ok = fill_day(db,day,indices=include_indices,dated_feeds=include_dated_feeds,labels=labels)
                except Exception:
                    db.rollback()
                    logger().exception("%s 手动补采异常",day)
                    ok = False
                if not ok:
                    incomplete.append(day)
        print(f"完成 {len(days)-len(incomplete)} 天，未完成 {len(incomplete)} 天")
        if incomplete:
            print("可重跑日期 " + "、".join(incomplete))
            sys.exit(1)
    except KeyboardInterrupt:
        print("\n已停止，已提交数据保留，重新运行即可续采。")
        sys.exit(130)
    except Exception as exc:
        logger().exception("手动补采启动失败")
        print(f"无法执行 · {exc}",file=sys.stderr)
        sys.exit(1)
