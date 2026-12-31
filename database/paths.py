"""Paths shared by the CLI, web server, and Python workers."""
import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]

CONFIG = Path(os.getenv("LEADER_CONFIG_FILE", ROOT/"database/.env")).resolve()
_config = dotenv_values(CONFIG, interpolate=False)


def option(name, default):
    return os.environ.get(name, _config.get(name) or default)


def flag(name, default):
    value = option(name, str(default)).lower()
    if value not in ("true", "false", "1", "0"):
        raise ValueError(f"{name} 需要 true 或 false")
    return value in ("true", "1")


ENV = option("LEADER_ENV", "development")
if ENV not in ("development", "production"):
    raise ValueError("LEADER_ENV 需要 development 或 production")
COLLECT = flag("LEADER_SCHEDULER", ENV == "production")
DAILY = flag("LEADER_DAILY", ENV == "production")
PORT = int(option("LEADER_PORT", "8774"))
if not 1 <= PORT <= 65535:
    raise ValueError("LEADER_PORT 无效")
DATA = (ROOT / option("LEADER_DATA_DIR", "database/data")).resolve()
if ENV == "production" and DATA.is_relative_to(ROOT):
    raise ValueError("正式数据必须存放在代码目录之外")
MARKET_DB = Path(os.getenv("LEADER_MARKET_DB", DATA/"market.sqlite")).resolve()
USERS = DATA/"users"
SKILLS = ROOT/"skills"
PUBLIC = ROOT/"frontend/public"

PI_SOURCE = ROOT/"pi-main/packages/coding-agent/src"
RESOLVER = (PI_SOURCE/"experimental/source-resolver.ts").as_uri()
