"""指定收盘日全盘扫描。完整日表入库后才做过滤和分页。"""

import re
from datetime import UTC, datetime
from math import isfinite



FIELDS = ("code", "name", "sector", "exchange", "price", "pct")


def _number(value):
    return None if value in (None, "", "-") else float(value) or 0.0


def download(day):
    """使用 AKShare stock_value_em 同源日表，按交易日而非逐个证券请求。"""
    from akshare.request import make_request_with_retry_json

    params = {
        "reportName": "RPT_VALUEANALYSIS_DET",
        "columns": "SECURITY_CODE,SECUCODE,SECURITY_NAME_ABBR,TRADE_DATE,CLOSE_PRICE,CHANGE_RATE,BOARD_NAME",
        "filter": f"(TRADE_DATE='{day}')",
        "pageSize": 1000,
        "sortColumns": "SECURITY_CODE",
        "sortTypes": 1,
    }
    rows = []
    for page in range(1, 16):
        response = make_request_with_retry_json(
            "https://datacenter-web.eastmoney.com/api/data/v1/get",
            params={**params, "pageNumber": page},
            max_retries=2,
        )
        result = response.get("result")
        if not result:
            raise ValueError(f"{day} 无可用收盘日表，请核对日期")
        if page == 1:
            total = result["count"]
        if (
            not 4000 <= total <= 15000
            or result["count"] != total
            or result["pages"] != (total + 999) // 1000
        ):
            raise ValueError("全市场分页总数异常")
        for item in result["data"]:
            code = item["SECURITY_CODE"]
            exchange = item["SECUCODE"][-2:]
            if (
                item["TRADE_DATE"][:10] != day
                or item["SECUCODE"] != code + "." + exchange
            ):
                raise ValueError("交易日或证券代码不符")
            rows.append(
                {
                    "code": code,
                    "name": item["SECURITY_NAME_ABBR"] or "",
                    "sector": item["BOARD_NAME"] or "",
                    "exchange": exchange,
                    "price": _number(item["CLOSE_PRICE"]),
                    "pct": _number(item["CHANGE_RATE"]),
                }
            )
        if page == result["pages"]:
            break
    if len(rows) != total:
        raise ValueError("全市场日表不完整")
    return sorted(rows, key=lambda q: q["code"])
