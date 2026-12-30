"""Date-checked, resumable collection. Only the collector writes historical rows."""
from concurrent.futures import ThreadPoolExecutor
from math import isfinite
from time import monotonic, sleep, time

from tools.market.collection_log import logger
from tools.providers.tencent import tencent

BARS = "个股日线"
FLOW = "主力资金"
LABELS = (BARS,FLOW)


class MissingObservation(ValueError):
    """A response arrived, but this security has no usable record for the day."""


def suspended(day):
    import akshare as ak
    result = set()
    for r in ak.stock_tfp_em(date=day.replace("-","")).to_dict("records"):
        start,end,resume = (str(r[k])[:10] for k in ("停牌时间","停牌截止时间","预计复牌时间"))
        if not start.startswith("20") or start>day or resume<=day:
            continue
        if end.startswith("20") and end<day:
            continue
        if r["停牌期限"] in ("停牌一天","停牌1天","全天停牌") and start==day:
            result.add(r["代码"])
        elif start<day and (end.startswith("20") and end>=day or resume.startswith("20") and resume>day):
            result.add(r["代码"])
    return result


def targets(c,day):
    return {code:(exchange.lower()+code,price) for code,exchange,price in c.execute(
        "SELECT code,exchange,price FROM quotes WHERE day=?",(day,))}


def existing(c,day,label):
    if label==BARS:
        sql = """SELECT q.code FROM quotes q JOIN bars b ON b.day=q.day
                 AND b.symbol=lower(q.exchange)||q.code WHERE q.day=? AND b.volume>0
                 AND b.low>0 AND b.low<=min(b.open,b.close) AND b.high>=max(b.open,b.close)
                 AND abs(b.close-q.price)<0.001"""
    else:
        sql = "SELECT code FROM daily_flow WHERE day=? AND main_pct IS NOT NULL AND amount IS NOT NULL"
    return {r[0] for r in c.execute(sql,(day,))}


def coverage(c,day,label,universe,halted):
    codes = set(universe)
    present = existing(c,day,label) & codes
    excluded = (codes-present) & halted
    missing = codes-present-excluded
    return missing,dict(ok=bool(codes) and not missing,stored=len(present),
                        expected=len(codes)-len(excluded),suspended=len(excluded))


def history(day,label,code,target):
    sym,price = target
    if label==BARS:
        rows = [r for r in tencent(sym,day,day) if r[0]==day]
        if len(rows)!=1:
            raise MissingObservation("无目标交易日日线")
        o,close,h,low,v = map(float,rows[0][1:6])
        if not (all(map(isfinite,(o,close,h,low,v))) and 0<low<=min(o,close)<=max(o,close)<=h
                and v>0 and price and abs(close-price)<0.001):
            raise MissingObservation("日线无有效成交或收盘价不符")
        return sym,day,o,h,low,close,v,"腾讯不复权",int(time())
    import akshare as ak
    frame = ak.stock_fund_flow_individual_hist_em(symbol=code,market=sym[:2])
    rows = frame[frame["日期"].astype(str).str[:10]==day]
    if len(rows)!=1:
        raise MissingObservation("无目标交易日资金记录")
    row = rows.iloc[0]
    pct,amount,close = map(float,(row["主力净流入-净占比"],row["主力净流入-净额"],row["收盘价"]))
    if not (all(map(isfinite,(pct,amount,close))) and price and abs(close-price)<0.001):
        raise MissingObservation("资金数据无效或收盘价不符")
    return day,code,pct,amount


def cooldown(c,source="push2his"):
    with c:
        c.execute("INSERT OR REPLACE INTO cooldown VALUES (?,?)",(source,int(time())+3600))


def cooling(c,source="push2his"):
    return bool(c.execute("SELECT 1 FROM cooldown WHERE source=? AND until>?",(source,time())).fetchone())


def repair(c,day,results,deadline,*,labels=LABELS,progress=None):
    universe = targets(c,day)
    if not universe:
        return
    pending = {}
    halted = set()
    if any(set(universe)-existing(c,day,k) for k in labels):
        try:
            halted = suspended(day)
        except Exception as exc:
            logger().warning("%s 停牌核查 %s: %s",day,type(exc).__name__,exc)
    for label in labels:
        missing,results[label] = coverage(c,day,label,universe,halted)
        if label==FLOW and cooling(c):
            logger().warning("%s 主力资金源冷却中，本轮暂停补采",day)
            continue
        if missing:
            pending[label] = iter(sorted(missing))
    statements = {BARS:"INSERT OR REPLACE INTO bars VALUES(?,?,?,?,?,?,?,?,?)",
                  FLOW:"INSERT OR REPLACE INTO daily_flow VALUES(?,?,?,?)"}
    interval = {BARS:0.25,FLOW:1.0}
    limit = {BARS:4,FLOW:1}
    next_at = dict.fromkeys(LABELS,0)
    errors = dict.fromkeys(LABELS,0)
    jobs = {}
    processed = 0
    if progress:
        progress(0)
    # Dispatch at a fixed pace. All database writes stay on the collector thread.
    with ThreadPoolExecutor(max_workers=5) as workers:
        while pending or jobs:
            for job,(label,code) in list(jobs.items()):
                if not job.done():
                    continue
                del jobs[job]
                processed += 1
                try:
                    row = job.result()
                except Exception as exc:
                    logger().warning("%s %s %s %s: %s",day,label,code,type(exc).__name__,exc)
                    errors[label] = 0 if isinstance(exc,MissingObservation) else errors[label]+1
                    if "RateLimit" in type(exc).__name__ or "429" in str(exc).split() or "限流" in str(exc):
                        if label==FLOW:
                            cooldown(c)
                        pending.pop(label,None)
                    elif errors[label]>=10:
                        logger().warning("%s %s 连续失败，暂停本轮",day,label)
                        pending.pop(label,None)
                else:
                    errors[label] = 0
                    with c:
                        c.execute(statements[label],row)
                if progress and processed%100==0:
                    progress(processed)
            if monotonic()>=deadline:
                pending.clear()
            for label,it in list(pending.items()):
                if monotonic()<next_at[label] or sum(k==label for k,_ in jobs.values())>=limit[label]:
                    continue
                code = next(it,None)
                if not code:
                    del pending[label]
                    continue
                jobs[workers.submit(history,day,label,code,universe[code])] = (label,code)
                next_at[label] = monotonic()+interval[label]
            if jobs or pending:
                sleep(0.05)
    for label in labels:
        _,results[label] = coverage(c,day,label,universe,halted)
        logger().info("%s %s %s",day,label,results[label])
