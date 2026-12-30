"""Read the non-secret agent runtime settings once per Python process."""
import os
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

CONFIG = Path(__file__).with_name("runtime.json")
Backend = Literal["sdk", "cli"]
Seconds = Annotated[int, Field(gt=0, le=2147483)]  # Node timers use signed 32-bit milliseconds.


class Runtime(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    backend: Backend
    backfill_backend: Backend
    thinking_level: Literal["off", "minimal", "low", "medium", "high", "xhigh", "max"]
    context_window_tokens: PositiveInt
    max_output_tokens: PositiveInt
    analysis_timeout_seconds: Seconds
    tool_timeout_seconds: Seconds
    permission_timeout_seconds: Seconds
    sdk_startup_seconds: Seconds
    sdk_shutdown_seconds: Seconds
    sdk_idle_seconds: Seconds
    sdk_retry_enabled: bool
    max_concurrent_sessions: PositiveInt
    daily_idle_seconds: Seconds

    @model_validator(mode="after")
    def validate_tokens(self):
        if self.max_output_tokens >= self.context_window_tokens:
            raise ValueError("max_output_tokens 必须小于 context_window_tokens，给输入保留空间")
        return self

    @property
    def daily_stale_seconds(self):
        # Leave a full run of grace before marking an abandoned daily job as interrupted.
        return self.analysis_timeout_seconds * 2


runtime = Runtime.model_validate_json(CONFIG.read_text(encoding="utf-8-sig"))


def backend():
    return os.getenv("LEADER_AGENT") or runtime.backend


if __name__ == "__main__":
    print(CONFIG)
    print(runtime.model_dump_json(indent=2))
