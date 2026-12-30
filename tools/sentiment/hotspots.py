import re
from collections import Counter
from tools.common import records


def keywords(lines):
    counts = Counter()
    for line in lines:
        grams = set()
        for word in re.findall(r"[一-鿿]{2,}|[A-Za-z]{2,}", line):
            for n in range(2, 6):
                grams.update(word[i:i+n] for i in range(len(word)-n+1))
        counts.update(grams)
    return sorted(((s, n) for s,n in counts.items() if n > 1 and
                   not any(s != k and s in k and counts[k] == n for k in counts)),
                  key=lambda x: (-x[1], -len(x[0]), x[0]))[:20]


def track_market_hotspots(ctx):
    m = ctx.market
    limit = ctx.limit
    day = ctx.params.get("day") or ctx.day
    cls = ctx.optional("财联社", lambda: m.feed("stock_news_global_cls", 300, as_of=day))
    social = ctx.optional("微博", lambda: m.feed("alternative_weibo_stock_report_js", 900, as_of=day))
    gov = ctx.optional("中国政府网", lambda: m.feed("gov_cn", 3600, as_of=day))
    titles = [] if cls is None else (cls["标题"].fillna("").where(cls["标题"].fillna("") != "", cls["内容"].str[:80])).tolist()
    policy = [s for s in titles if re.search("印发|政策|国务院|发改委|证监会|财政部|央行|工信部", s)]
    hot = [] if social is None else records(social.head(limit))
    official = [] if gov is None else records(gov.head(limit))
    return dict(day=day, headlines=titles[-limit:], policy_mentions=policy[-limit:], policies=official, weibo=hot,
                keywords=keywords(titles+[r["title"] for r in official]+[str(r.get("name","")) for r in hot]), errors=ctx.errors)
