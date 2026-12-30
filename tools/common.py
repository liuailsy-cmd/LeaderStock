"""Request-local validation, paging and data coverage."""
import json
from functools import cached_property

import pandas as pd
from database.repositories.calendar import trading_days
from tools.market.symbols import symbol


def records(df):
    return json.loads(df.to_json(orient="records", force_ascii=False))


def encode(value):
    if isinstance(value, pd.DataFrame):
        return records(value)
    return value.item()


class Request:
    def __init__(self, market, params):
        self.market = market
        self.params = params
        self.errors = []
        self.codes = params.get("codes", [])
        for code in self.codes:
            symbol(code)
        self.limit = params.get("limit",20)

    @cached_property
    def day(self):
        return trading_days(self.market.c,self.params.get("day"),1,self.market.offline)[0]

    @property
    def report(self):
        return self.params.get("report") or (pd.Timestamp(self.day)-pd.offsets.QuarterEnd()).strftime("%Y%m%d")

    def quotes(self):
        _, frame = self.market.snapshot(self.day)
        return frame[frame.code.isin(self.codes)] if self.codes else frame

    def pool(self, day):
        return self.market.feed("stock_zt_pool_em",86400,as_of=day,date=day.replace("-",""))

    def page(self, frame, key="rows", **summary):
        limit = self.limit
        offset = self.params.get("offset",0)
        if not isinstance(offset,int) or offset<0 or not 1<=limit<=600:
            raise ValueError("分页范围无效")
        end = offset + limit
        return {**summary,key:frame.iloc[offset:end],
                "page":dict(total=len(frame),offset=offset,limit=limit,
                            next=end if end<len(frame) else None)}

    def optional(self, name, action):
        try:
            return action()
        except Exception as exc:
            self.errors.append(f"{name}: {str(exc)[:180]}")
            return None


def output(tool, params, data, sources):
    warnings = list(data.get("warnings", []))
    if data.get("warning"):
        warnings.append(data["warning"])
    if data.get("missing"):
        warnings.append("标的数据未更新 · " + "、".join(data["missing"]))
    for source in sources:
        if source.get("missing") and source.get("symbol"):
            warnings.append(f"{source.get('symbol', '')} 日线未更新 {len(source['missing'])} 天")
    return dict(success=True,tool=tool,day=data.get("day",params.get("day")),
                data=data,sources=sources,page=data.get("page"),
                warnings=warnings,
                errors=data.get("errors",[]))
