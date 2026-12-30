"""公共行情库、交易日和表结构查看。"""

import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from database.paths import MARKET_DB
from database.migrations import initialize


@contextmanager
def connect(path=MARKET_DB, offline=False):
    path = Path(path).resolve()
    if not offline:
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(
        path.as_uri() + ("?mode=ro" if offline else "?mode=rwc"), uri=True, timeout=15
    )
    db.row_factory = sqlite3.Row
    try:
        if not offline:
            initialize(db,"quotes")
        yield db
    finally:
        db.close()
