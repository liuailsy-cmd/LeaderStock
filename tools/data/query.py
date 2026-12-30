"""Read public data using structured predicates and allowlisted joins."""
import json
import operator
from datetime import date
import numpy as np
import pandas as pd
from .catalog import TABLES, FEEDS, coverage, cutoff, dates, feed_frame
from .mathops import aggregate, formula


def load(ctx, dataset, start, end, *, joining=False):
    c,p = ctx.market.c,ctx.params
    codes = ctx.codes
    args = [start,end]
    if dataset in TABLES:
        table,fields,where = TABLES[dataset]
        sql = f"SELECT {fields} FROM {table} WHERE {where} AND day BETWEEN ? AND ?"
        if dataset=="sectors":
            sql += " GROUP BY day,sector"
        if codes and dataset!="sectors":
            sql = f"SELECT * FROM ({sql}) WHERE code IN ({','.join('?' for _ in codes)})"
            args.extend(codes)
        frame = pd.read_sql_query(sql,c,params=args)
    elif dataset in FEEDS:
        parts = []
        for day,params,payload in c.execute("""SELECT day,params,payload FROM daily_feeds
                WHERE source=? AND day BETWEEN ? AND ? ORDER BY day,params""",(FEEDS[dataset],start,end)):
            params = json.loads(params)
            if dataset in ("financial","forecasts") and p.get("report") and params.get("date")!=p["report"]:
                continue
            part = feed_frame(dataset,day,params,payload)
            if codes and "code" in part:
                part = part[part.code.isin(codes)]
            if not part.empty or (joining and "code" in part):
                parts.append(part)
        frame = pd.concat(parts,ignore_index=True) if parts else pd.DataFrame()
    else:
        raise ValueError("数据集未开放，请查 get_data_catalog")
    if codes and not frame.empty and "code" not in frame and dataset!="sectors":
        raise ValueError(f"{dataset} 无 code 列")
    days = coverage(c,dataset,end,start)
    expected = {r[0] for r in c.execute("SELECT day FROM sessions WHERE day BETWEEN ? AND ?",(start,end))}
    missing = sorted(expected-set(days))
    if start==end and not days:
        missing = [end]
    ctx.market.sources.append(dict(source=dataset,start=start,day=end,rows=len(frame),cached=True,
                                    missing=missing))
    if missing:
        ctx.errors.append(f"{dataset} 有 {len(missing)} 天未更新")
    if frame.empty and not joining:
        ctx.errors.append(f"{dataset} 范围内无可用记录")
    return frame


def select(frame, filters):
    ops = {"=":operator.eq,"!=":operator.ne,">":operator.gt,"<":operator.lt,">=":operator.ge,"<=":operator.le}
    for cond in filters:
        key,op,value = cond["field"],cond["op"],cond.get("value")
        if key not in frame:
            raise ValueError(f"未知字段 {key}")
        col = frame[key]
        if op in ops:
            mask = col.notna() & ops[op](col,value)
        elif op in ("in","not_in") and isinstance(value,list):
            mask = col.notna() & (col.isin(value) if op=="in" else ~col.isin(value))
        elif op=="contains":
            mask = col.astype("string").str.contains(str(value),regex=False,na=False)
        elif op in ("is_null","not_null"):
            mask = col.isna() if op=="is_null" else col.notna()
        else:
            raise ValueError("无效筛选运算或值")
        frame = frame.loc[mask]
    return frame


def query(ctx, *, dataset=None, computed=False, statistics=False):
    p,c = ctx.params,ctx.market.c
    dataset = dataset or p["dataset"]
    latest = None
    if not p.get("day") and not p.get("end"):
        latest = max(coverage(c,dataset,cutoff()),default=None)
    start,end = dates(ctx,latest)
    if (date.fromisoformat(end)-date.fromisoformat(start)).days>730:
        raise ValueError("单次查询最多跨 730 天，请分段")
    if dataset=="sectors" and ctx.codes:
        raise ValueError("sectors 按行业汇总，指定证券请使用 quotes")
    f = load(ctx,dataset,start,end)
    if f.empty:
        return ctx.page(f,day=end,dataset=dataset,errors=ctx.errors)
    missing = sorted(set(ctx.codes)-set(f.code)) if ctx.codes and "code" in f else []
    if p.get("keyword"):
        keys = [k for k in ("name","code","sector") if k in f]
        if not keys:
            raise ValueError("该数据集不支持证券检索")
        f = f[f[keys].astype("string").apply(lambda col:col.str.contains(p["keyword"],regex=False,na=False)).any(axis=1)]
    for link in p.get("joins",[]):
        other = link["dataset"]
        right = load(ctx,other,start,end,joining=True)
        keys = ["day","sector" if other=="sectors" else "code"]
        if right.empty and not len(right.columns):
            raise ValueError(f"{other} 没有可关联的数据")
        if any(k not in right or k not in f for k in keys):
            raise ValueError("关联要求同日同证券或同日同行业")
        how = link.get("how","left")
        if how not in ("left","inner","anti"):
            raise ValueError("不支持的关联方式")
        cols = link.get("fields") or list(right)
        if how=="anti":
            if ctx.market.sources[-1]["missing"]:
                raise ValueError("右表存在缺失日期，不能执行排除")
            f = f.merge(right[keys].drop_duplicates(),on=keys,how="left",indicator=True)
            f = f[f["_merge"]=="left_only"].drop(columns="_merge")
        else:
            extra = {k:other+"_"+k for k in cols if k not in keys}
            if set(extra.values()).intersection(f.columns):
                raise ValueError("重复关联字段")
            f = f.merge(right[keys+list(extra)].rename(columns=extra),on=keys,how=how,validate="many_to_one")
    f = select(f,p.get("filters",[])).sort_values("day",kind="stable")
    groups = p.get("group_by",[])
    if p.get("aggregate") or statistics:
        f = aggregate(f,p.get("aggregate",[]),groups)
    elif groups:
        raise ValueError("group_by 需要 aggregate")
    if computed or p.get("expression"):
        alias = p.get("alias","result")
        if alias in f:
            raise ValueError("公式输出名已存在")
        f[alias] = formula(p["expression"],f)
    if p.get("rank_by"):
        f["rank"] = f[p["rank_by"]].rank(method="min",ascending=False)
    f = select(f,p.get("having",[]))
    order = p.get("order_by",[])
    if order:
        f = f.sort_values([o["field"] for o in order],ascending=[o.get("direction")!="desc" for o in order],kind="stable")
    if p.get("fields"):
        f = f[p["fields"]]
    if p.get("distinct"):
        f = f.drop_duplicates()
    return ctx.page(f,day=end,start=start,dataset=dataset,missing=missing,errors=ctx.errors)


def query_data(ctx):
    return query(ctx)


def search_securities(ctx):
    return query(ctx,dataset="quotes")


def calculate_statistics(ctx):
    if "values" not in ctx.params:
        return query(ctx,statistics=True)
    x = pd.Series(ctx.params["values"],dtype=float)
    if x.empty or not np.isfinite(x).all():
        raise ValueError("需要有限数值")
    result = dict(count=len(x),mean=x.mean(),median=x.median(),minimum=x.min(),maximum=x.max(),
                  std=x.std() if len(x)>1 else None,ranks=x.rank(ascending=False).tolist())
    if "other" in ctx.params:
        y = pd.Series(ctx.params["other"],dtype=float)
        if len(y)!=len(x) or not np.isfinite(y).all():
            raise ValueError("配对序列长度或数值无效")
        result["correlation"] = x.corr(y) if x.nunique()>1 and y.nunique()>1 else None
    return result


def calculate_expression(ctx):
    p = ctx.params
    if "variables" not in p:
        return query(ctx,computed=True)
    f = pd.DataFrame([p["variables"]])
    value = formula(p["expression"],f).iloc[0]
    if pd.isna(value):
        raise ValueError("计算结果无效，请检查分母和缺失值")
    return dict(result=value)


