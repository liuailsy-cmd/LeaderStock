import pandas as pd
import requests
from tools.market.symbols import symbol


def tencent(sym, start, end):
    r = requests.get("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get",
                     params={"param": f"{sym},day,{start},{end},640,"}, timeout=12)
    r.raise_for_status()
    return r.json()["data"][sym]["day"]


def realtime(codes):
    keys = ",".join(symbol(c) for c in codes)
    r = requests.get("https://qt.gtimg.cn/q=" + keys, timeout=10)
    r.raise_for_status()
    rows = []
    for line in r.content.decode("gb18030").split(";"):
        a = line.split("~")
        if len(a) > 38 and a[2] in codes:
            rows.append(dict(code=a[2], name=a[1], price=float(a[3] or 0) or None,
                             pct=float(a[32]) if a[32] else None, volume=float(a[6] or 0),
                             turnover=float(a[38]) if a[38] else None, timestamp=a[30]))
    return pd.DataFrame(rows)
