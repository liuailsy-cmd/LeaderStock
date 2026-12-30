"""Bootstrap existing and new SQLite files with idempotent DDL."""
from pathlib import Path

SCHEMAS = Path(__file__).resolve().parents[1]/"schemas"


def initialize(conn, *names):
    for name in names:
        conn.executescript((SCHEMAS/f"{name}.sql").read_text(encoding="utf8"))
        if name == "market" and not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='daily_feeds'"
        ).fetchone():
            with conn:
                conn.executescript((SCHEMAS/"daily_feeds.sql").read_text(encoding="utf8"))
