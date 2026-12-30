"""指定收盘日全盘扫描。完整日表入库后才做过滤和分页。"""

import hashlib
import json
import re
from datetime import UTC, datetime
from math import isfinite



FIELDS = ("code", "name", "sector", "exchange", "price", "pct")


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
            raise ValueError(f"{day} 全市场行情未更新")
        from tools.providers.eastmoney import download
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
