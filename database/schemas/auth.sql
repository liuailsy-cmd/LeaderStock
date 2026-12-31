CREATE TABLE IF NOT EXISTS accounts(
    name TEXT PRIMARY KEY CHECK(name <> 'system'),
    activation_hash BLOB,
    salt BLOB,
    password_hash BLOB,
    failures INTEGER NOT NULL DEFAULT 0,
    retry_at INTEGER NOT NULL DEFAULT 0,
    disabled INTEGER NOT NULL DEFAULT 0 CHECK(disabled IN (0,1)),
    daily_seen TEXT
);
CREATE TABLE IF NOT EXISTS login_sessions(
    token_hash BLOB PRIMARY KEY,
    name TEXT NOT NULL REFERENCES accounts(name) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS login_expiry ON login_sessions(expires);
