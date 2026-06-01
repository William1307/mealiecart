"""Settings router — read/write config. Secrets are always redacted on read."""

from __future__ import annotations

from fastapi import APIRouter

from ..config import AppConfig, get_config, save_config
from ..scheduler import reschedule

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings")
async def read_settings() -> dict:
    """Return current config with passwords + token redacted."""
    return get_config().redacted()


@router.post("/settings")
async def write_settings(config: AppConfig) -> dict:
    """Persist config. Redaction sentinels ("********") keep existing secrets.

    Re-applies the schedule so cron changes take effect immediately.
    """
    saved = save_config(config)
    reschedule()
    return saved.redacted()
