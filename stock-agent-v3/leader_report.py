"""Derive chart data and descriptive leaders from dated observations."""
import json

import pandas as pd

from engine import records
from market import db
from strategy import financial


def build_report(m, p):
    day = db.trading_days(m.c, p.get("day"), 1, m.offline)[0]
    _, q = m.snapshot(day)
    days = [r[0] for r in m.c.execute(
        "SELECT day FROM sessions WHERE day<=? ORDER BY day DESC LIMIT 5",(day,))][::-1]
    warnings, series, groups = [], [], []
    pool = q[~q.name.str.contains("ST|退",case=False)].dropna(subset=["price","pct"])
    market = dict(day=day,total=len(q),up=int((q.pct>0).sum()),down=int((q.pct<0).sum()),
                  flat=int((q.pct==0).sum()))
    for d in days:
        point = dict(day=d,sealed=None,broken=None,height=None)
        for key, source in [("sealed","stock_zt_pool_em"),("broken","stock_zt_pool_zbgc_em")]:
            try:
                f = m.feed(source,86400,date=d.replace("-",""))
                point[key] = len(f)
                if key == "sealed":
                    point["height"] = int(f["连板数"].max())
                    if d == day:
                        f = f[f["代码"].isin(pool.code)].rename(columns={
                            "代码":"code","名称":"name","连板数":"height","换手率":"turnover",
                            "所属行业":"sector","涨跌幅":"pct","炸板次数":"breaks"})
                        cols = ["code","name","sector","pct","height","turnover","breaks"]
                        for title,by,desc in [("空间龙头",["height","turnover"],"涨停池按连板高度排序"),
                                               ("换手人气",["turnover","height"],"涨停池按换手率排序")]:
                            top = f.dropna(subset=by).sort_values(by,ascending=False).head(3)
                            groups.append(dict(title=title,rule=desc,rows=records(top[cols])))
            except Exception:
                warnings.append(f"{d} {'涨停' if key=='sealed' else '炸板'}池缺失")
        series.append(point)
    if len(days)==5:
        prices = pd.read_sql_query("SELECT day,code,price FROM quotes WHERE day BETWEEN ? AND ?",
                                   m.c,params=(days[0],day))
        wide = prices.pivot(index="code",columns="day",values="price").reindex(columns=days).dropna()
        wide = wide[(wide>0).all(axis=1)]
        trend = pool.merge(((wide.iloc[:,-1]/wide.iloc[:,0]-1)*100).rename("change"),on="code")
        trend = trend[trend.change>0].nlargest(3,"change")
        rows = records(trend[["code","name","sector","pct","change"]])
        for row in rows:
            row["closes"] = wide.loc[row["code"]].tolist()
        groups.append(dict(title="短线趋势",rule="五个交易日首尾收盘涨幅，不复权",rows=rows))
        if not rows:
            warnings.append("缺少五日首尾上涨样本或行情不足")
    report = (pd.Timestamp(day)-pd.offsets.QuarterEnd()).strftime("%Y%m%d")
    try:
        f = financial(m,report)
        f = f[(f.published.str[:10]<=day)&(f.roe>=15)&(f.growth>0)]
        quality = pool[pool.pct>0].merge(f,on="code").nlargest(3,"pct")
        groups.append(dict(title="业绩支撑",rule=f"{report} ROE ≥ 15%、净利同比增长，按当日涨幅排序",
                           rows=records(quality[["code","name","sector","pct","roe","growth"]])))
    except Exception:
        warnings.append(f"{report} 财报不可用")
    sectors = q.groupby("sector").agg(count=("code","size"),mean=("pct","mean"),up=("pct",lambda x:(x>0).sum()))
    sectors = sectors[sectors["count"]>=5].nlargest(5,"mean").reset_index()
    if any(s.get("expired") for s in m.sources):
        warnings.append("部分资料使用过期缓存")
    ranks = {}
    for group in groups:
        for rank, row in enumerate(group["rows"],1):
            item = ranks.setdefault(row["code"],dict(name=row["name"],ranks={}))
            item["ranks"][group["title"]] = rank
    overlap = {code:item for code,item in ranks.items() if len(item["ranks"])>1}
    return dict(**market,series=series,groups=groups,sectors=records(sectors),overlap=overlap,
                warnings=warnings,scope="全市场观察样本，剔除名称含 ST 或退的股票，未逐一核实公告、资金及新股情形。")


def report_prompt(data):
    return """你正在对话页撰写龙头研究报告。先回答本轮问题，严守用户指定的股票范围、时间和数量。
第一段直接回答用户问题（不超过100字，不加标题），再按 ## 分类研判、## 证据与分歧、## 风险与失效条件 分节。全文精简到约800字。
以 overlap 的跨榜名次为准，区分榜首和备选，不得改写排名。不能将涨停家数当作成交量或将换手率当做资金流入。
结合空间高度、换手人气、短线趋势、板块联动、业绩和资金，解释不同口径为何一致或冲突。
写清证券名、代码、数字、对照及反证。下方数据来自本次工具，网页会自动绘制相应图表，无需重复大表。
全市场样本只作背景，不等同于最终榜。未通过风控的仅列观察，缺证据不作推荐。按需补查，禁止用未来资料。
收盘数据如下：\n""" + json.dumps(data, ensure_ascii=False)
