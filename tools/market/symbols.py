import re
from datetime import datetime, timezone, timedelta

INDEX = {"sh000001": "上证指数", "sz399001": "深证成指", "sz399006": "创业板指", "sh000300": "沪深300"}

def today():
    return datetime.now(timezone(timedelta(hours=8))).date()


def symbol(code):
    if code in INDEX:
        return code
    if not re.fullmatch(r"[034689]\d{5}", code):
        raise ValueError("股票用六位代码，指数用 " + str(INDEX))
    return ("sh" if code[0] == "6" else "bj" if code[0] in "489" else "sz") + code
