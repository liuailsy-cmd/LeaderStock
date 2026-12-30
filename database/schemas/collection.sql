CREATE TABLE IF NOT EXISTS daily_collection (
 day TEXT PRIMARY KEY,
 state TEXT NOT NULL,
 attempts INTEGER NOT NULL,
 updated INTEGER NOT NULL,
 due INTEGER,
 items TEXT NOT NULL,
 message TEXT NOT NULL
);
