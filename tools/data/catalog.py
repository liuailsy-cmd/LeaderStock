"""Allowlisted public datasets. Snapshot day and report period are distinct."""
import json
import os
from datetime import date
import pandas as pd
from tools.market.symbols import today, INDEX

FEEDS = {
    "limit_up":"stock_zt_pool_em", "limit_broken":"stock_zt_pool_zbgc_em",
    "limit_down":"stock_zt_pool_dtgc_em", "financial":"stock_yjbb_em",
    "forecasts":"stock_yjyg_em", "concepts":"stock_board_concept_name_em",
    "concept_members":"stock_board_concept_cons_em", "north_flow":"stock_hsgt_hist_em",
    "dragon_tiger":"stock_lhb_detail_em", "institutions":"stock_lhb_jgmmtj_em",
    "news":"stock_news_global_cls", "policies":"gov_cn", "social":"alternative_weibo_stock_report_js",
    "announcements":"stock_zh_a_disclosure_report_cninfo", "stock_news":"stock_news_em"
}
TABLES = {
    "quotes":("quotes","day,code,name,sector,exchange,price,pct","1"),
    "sectors":("quotes","day,sector,count(*) AS members,avg(pct) AS mean_pct,sum(pct>0) AS up,sum(pct<0) AS down","1"),
    "bars":("bars","day,CASE WHEN symbol IN ('sh000001','sh000300','sz399001','sz399006') THEN symbol ELSE substr(symbol,3) END AS code,open,high,low,close,volume,source","1"),
    "indices":("bars","day,symbol AS code,open,high,low,close,volume,source","symbol IN ('sh000001','sh000300','sz399001','sz399006')"),
    "money_flow":("daily_flow","day,code,main_pct,amount","1"),
}
DATASETS = [*TABLES,*FEEDS]
UNITS = {"day":"采集或交易日 YYYY-MM-DD","code":"证券代码","price":"收盘价（元）","pct":"涨跌幅（%）",
         "open":"开盘价","high":"最高价","low":"最低价","close":"收盘价","volume":"成交量（原始单位）",
         "main_pct":"主力净流入占比（%）","amount":"主力净流入额（元）","mean_pct":"平均涨跌幅（%）",
         "members":"成分数量","sector":"所属行业","name":"名称","report":"报告期 YYYYMMDD",
         "净资产收益率":"%","销售毛利率":"%","换手率":"%","涨跌幅":"%","成交额":"元",
         "流通市值":"元","总市值":"元","营业总收入-营业总收入":"元","净利润-净利润":"元"}


def cutoff():
    return min(os.getenv("LEADER_DAY") or today().isoformat(),today().isoformat())


def dates(ctx, latest=None):
    p = ctx.params
    if p.get("end") and p.get("day") and p["end"] != p["day"]:
        raise ValueError("day 和 end 必须一致")
    end = date.fromisoformat(p.get("end") or p.get("day") or latest or cutoff())
    start = date.fromisoformat(p.get("start") or end.isoformat())
    if end.isoformat() > cutoff() or start > end:
        raise ValueError("日期超出研究截止日或起止顺序错误")
    return start.isoformat(),end.isoformat()


def coverage(c, dataset, end, start="0001-01-01"):
    if dataset in TABLES:
        table,_,where = TABLES[dataset]
        count = "count(distinct sector)" if dataset=="sectors" else "count(*)"
        sql = f"SELECT day,{count} FROM {table} WHERE {where} AND day BETWEEN ? AND ? GROUP BY day ORDER BY day"
        args = (start,end)
    elif dataset in FEEDS:
        sql = """SELECT day,sum(json_array_length(payload)) FROM daily_feeds
                 WHERE source=? AND day BETWEEN ? AND ? GROUP BY day ORDER BY day"""
        args = (FEEDS[dataset],start,end)
    else:
        raise ValueError("未知数据集，请查询 get_data_catalog")
    return dict(c.execute(sql,args))


def feed_frame(dataset, day, params, payload):
    f = pd.DataFrame(json.loads(payload))
    if f.empty:
        return f
    # Never expose performance after the listing day in historical queries.
    f = f.drop(columns=[k for k in f if k.startswith("上榜后")])
    for key in ("最新公告日期","公告日期","公告时间","发布日期","日期","上榜日","上榜日期"):
        if key in f:
            f = f[f[key].astype("string").str[:10].le(day).fillna(False)]
    if dataset=="stock_news" and "发布时间" in f:
        f = f[f["发布时间"].astype("string").str[:10]<=day]
    f["day"] = day
    if dataset in ("financial","forecasts"):
        f["report"] = params.get("date")
    if dataset=="concept_members":
        f["concept"] = params.get("symbol")
    if dataset in ("announcements","stock_news"):
        f["code"] = params.get("symbol")
    for src,dst in (("股票代码","code"),("代码","code"),("股票简称","name"),("名称","name"),
                    ("所属行业","sector"),("所处行业","sector")):
        if src in f and dst not in f:
            f[dst] = f[src]
    return f


def get_data_catalog(ctx):
    p,c = ctx.params,ctx.market.c
    _,end = dates(ctx)
    names = [p["dataset"]] if p.get("dataset") else DATASETS
    rows = []
    for name in names:
        days = coverage(c,name,end,p.get("start") or "0001-01-01")
        latest = max(days,default=None)
        item = dict(dataset=name,first=min(days,default=None),latest=latest,days=len(days),
                    latest_rows=days.get(latest,0),on_day=days.get(end,0))
        if name in TABLES:
            table,fields,_ = TABLES[name]
            item["fields"] = [x[0] for x in c.execute(f"SELECT {fields} FROM {table} LIMIT 0").description]
        elif latest:
            params,payload = c.execute("SELECT params,payload FROM daily_feeds WHERE source=? AND day=? LIMIT 1",
                                       (FEEDS[name],latest)).fetchone()
            item["fields"] = list(feed_frame(name,latest,json.loads(params),payload))
        else:
            item["fields"] = []
        if p.get("dataset"):
            item["coverage"] = days
            item["units"] = {k:UNITS.get(k,k) for k in item["fields"]}
        rows.append(item)
    return dict(day=end,rows=rows,indices=INDEX,notes="按快照日统计原始条数，实际查询按披露日期过滤。bars 含指数，quotes 可独立计算收盘表现。")


def get_trading_calendar(ctx):
    start,end = dates(ctx)
    c = ctx.market.c
    last = c.execute("SELECT max(day) FROM snapshots WHERE day<=?",(end,)).fetchone()[0]
    if not ctx.params.get("start"):
        start = "0001-01-01"
    rows = pd.read_sql_query("""SELECT s.day,s.previous,coalesce(q.total,0) AS securities
        FROM sessions s LEFT JOIN snapshots q ON q.day=s.day WHERE s.day BETWEEN ? AND ?
        ORDER BY s.day DESC""",c,params=(start,end))
    return ctx.page(rows,day=end,latest_snapshot=last,latest_session=rows.day.iloc[0] if len(rows) else None)
