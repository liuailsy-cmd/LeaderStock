"""Paths shared by the CLI, web server, and Python workers."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "database/data"
MARKET_DB = Path(os.getenv("LEADER_MARKET_DB", DATA/"market.sqlite")).resolve()
USERS = DATA/"users"
SKILLS = ROOT/"skills"
PUBLIC = ROOT/"frontend/public"

PI_SOURCE = ROOT/"pi-main/packages/coding-agent/src"
RESOLVER = (PI_SOURCE/"experimental/source-resolver.ts").as_uri()
