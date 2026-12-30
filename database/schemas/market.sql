CREATE TABLE IF NOT EXISTS bars(
 symbol TEXT, day TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL,
 source TEXT, fetched INTEGER, PRIMARY KEY(symbol,day));
CREATE TABLE IF NOT EXISTS feeds(
 source TEXT, params TEXT, fetched INTEGER, payload TEXT, PRIMARY KEY(source,params));
CREATE TABLE IF NOT EXISTS cooldown(source TEXT PRIMARY KEY, until INTEGER);
CREATE TABLE IF NOT EXISTS gaps(symbol TEXT, day TEXT, retry_at INTEGER, PRIMARY KEY(symbol,day));
CREATE VIEW IF NOT EXISTS daily_market AS
 WITH securities AS (
 SELECT day,lower(exchange)||code AS symbol,name,sector,price,pct FROM quotes
 )
 SELECT day,symbol,name,sector,price AS close,pct,open,high,low,volume FROM securities
 LEFT JOIN bars USING(day,symbol)
 UNION ALL
 SELECT day,symbol,NULL,NULL,close,NULL,open,high,low,volume FROM bars
 WHERE NOT EXISTS (SELECT 1 FROM securities s WHERE s.day=bars.day AND s.symbol=bars.symbol);

CREATE TABLE IF NOT EXISTS daily_flow (
 day TEXT, code TEXT, main_pct REAL, amount REAL,
 PRIMARY KEY(day,code)
);

CREATE VIEW IF NOT EXISTS daily_coverage AS
SELECT day, sum(quotes) AS quotes, sum(bars) AS bars, sum(flows) AS flows, sum(feeds) AS feeds
FROM (
    SELECT day,total AS quotes,0 AS bars,0 AS flows,0 AS feeds FROM snapshots
    UNION ALL SELECT day,0,count(*),0,0 FROM bars GROUP BY day
    UNION ALL SELECT day,0,0,count(*),0 FROM daily_flow GROUP BY day
    UNION ALL SELECT day,0,0,0,count(*) FROM daily_feeds GROUP BY day
) GROUP BY day;
