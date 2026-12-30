-- Run atomically once per market database. Keep the original feeds for recovery
-- and leave user-scoped search cache entries in that table.
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS daily_feeds(
    day TEXT NOT NULL CHECK (date(day) IS NOT NULL AND date(day)=day),
    source TEXT NOT NULL,
    params TEXT NOT NULL,
    fetched INTEGER NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY(day,source,params)
);
CREATE INDEX IF NOT EXISTS feed_history ON daily_feeds(source,params,day);

-- Only explicitly dated market endpoints support historical backfills.
-- A quarterly report period is not the day that report became available.
WITH legacy AS (
    SELECT source,params,fetched,payload,
        CASE WHEN source IN ('stock_zt_pool_em','stock_zt_pool_zbgc_em')
             THEN json_extract(params,'$.date')
             WHEN source IN ('stock_lhb_detail_em','stock_lhb_jgmmtj_em')
             THEN json_extract(params,'$.end_date') END AS stamp
    FROM feeds WHERE source<>'metaso' AND json_valid(params)
)
INSERT OR IGNORE INTO daily_feeds(day,source,params,fetched,payload)
SELECT CASE WHEN length(stamp)=8
            THEN substr(stamp,1,4)||'-'||substr(stamp,5,2)||'-'||substr(stamp,7,2)
            ELSE date(fetched,'unixepoch','+8 hours') END,
       source,params,fetched,payload FROM legacy;
COMMIT;
