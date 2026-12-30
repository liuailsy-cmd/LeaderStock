"""Private provider configuration for V3 CLI, pi and the local web bridge."""
import os
import re

from dotenv import dotenv_values

from database.paths import ROOT, PI_SOURCE
from tools.agent.runtime import runtime
CLI = PI_SOURCE / "cli.ts"
BASE = "https://api.siliconflow.cn/v1"
SEARCH = "https://metaso.cn/api/v1/search"


def settings():
    raw = {**dotenv_values(ROOT / "database/.env", interpolate=False), **os.environ}
    def get(key, default=""):
        return (raw.get(key) or default).strip()
    base = get("SILICONFLOW_BASE_URL", BASE).rstrip("/")
    model = get("SILICONFLOW_MODEL")
    if base not in (BASE, "https://api.siliconflow.com/v1"):
        raise ValueError("硅基流动地址无效")
    if get("METASO_SEARCH_URL", SEARCH).rstrip("/") != SEARCH:
        raise ValueError("秘塔地址无效")
    if model and not re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", model):
        raise ValueError("硅基流动模型 ID 格式无效")
    return dict(base=base, model=model, silicon=get("SILICONFLOW_API_KEY"), metaso=get("METASO_API_KEY"))


def pi_options(config):
    env = {"LEADER_RUNTIME_JSON":runtime.model_dump_json()}
    if not config["silicon"]:
        return [], env
    if not config["model"]:
        raise ValueError("请配置 SILICONFLOW_MODEL")
    return ["--provider","siliconflow","--model",config["model"],"--thinking",runtime.thinking_level], {
        **env,
        "SILICONFLOW_BASE_URL":config["base"], "SILICONFLOW_MODEL":config["model"],
        "SILICONFLOW_API_KEY":config["silicon"]}
