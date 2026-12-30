"""Local collection diagnostics. Never return exception text to the task API."""
import logging
from logging.handlers import RotatingFileHandler
from database.paths import DATA


def logger():
    log = logging.getLogger("leaderstock.collection")
    if not log.handlers:
        folder = DATA/"logs"
        folder.mkdir(parents=True,exist_ok=True)
        handler = RotatingFileHandler(folder/"collection.log",maxBytes=8_000_000,backupCount=6,encoding="utf8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
        log.propagate = False
    return log
