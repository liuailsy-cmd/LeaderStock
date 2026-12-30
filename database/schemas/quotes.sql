CREATE TABLE IF NOT EXISTS sessions(day TEXT PRIMARY KEY,previous TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots(day TEXT PRIMARY KEY,total INTEGER,digest TEXT,fetched TEXT);
CREATE TABLE IF NOT EXISTS quotes(day TEXT,code TEXT,name TEXT,sector TEXT,exchange TEXT,
    price REAL,pct REAL,PRIMARY KEY(day,code));
CREATE INDEX IF NOT EXISTS prices ON quotes(code,day);
CREATE TABLE IF NOT EXISTS history_cache(code TEXT,day TEXT,price REAL,pct REAL,fetched TEXT,
    PRIMARY KEY(code,day));
