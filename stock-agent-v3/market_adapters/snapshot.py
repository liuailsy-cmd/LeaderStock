"""指定收盘日全盘扫描。完整日表入库后才做过滤和分页。"""

import hashlib
import json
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


def checksum(day, rows):
    # 与已有 12 个交易日的存档格式一致。
    raw = [dict(q, amount=None, turnover=None, price_only=True) for q in rows]
    return hashlib.sha256(
        json.dumps([day, raw], sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def snapshot(db, day, offline=False):
    sql = "SELECT total,digest,fetched FROM snapshots WHERE day=?"
    header = db.execute(sql, (day,)).fetchone()
    cached = header is not None
    if not cached:
        if offline:
            raise ValueError(f"公共库缺少 {day} 完整行情")
        rows = download(day)
        if (
            {q["exchange"] for q in rows} != {"SH", "SZ", "BJ"}
            or len({q["code"] for q in rows}) != len(rows)
            or any(not re.fullmatch("[0-9]{6}", q["code"]) for q in rows)
            or any(
                v is not None and not isfinite(v)
                for q in rows
                for v in (q["price"], q["pct"])
            )
        ):
            raise ValueError("行情覆盖不全、代码重复或数值异常")
        digest = checksum(day, rows)
        with db:
            inserted = db.execute(
                "INSERT OR IGNORE INTO snapshots VALUES (?,?,?,?)",
                (day, len(rows), digest, datetime.now(UTC).isoformat()),
            )
            if inserted.rowcount:
                db.executemany(
                    "INSERT INTO quotes VALUES (?,?,?,?,?,?,?)",
                    ((day, *(q[k] for k in FIELDS)) for q in rows),
                )
        header = db.execute(sql, (day,)).fetchone()
    rows = [
        dict(r)
        for r in db.execute(
            "SELECT code,name,sector,exchange,price,pct FROM quotes WHERE day=? ORDER BY code",
            (day,),
        )
    ]
    if len(rows) != header["total"] or checksum(day, rows) != header["digest"]:
        raise ValueError(f"{day} 公共库行情校验失败")
    return rows, {"day": day, "cached": cached, **dict(header)}
