"""Configuration loading and persistence for MealieCart.

Config lives in a single JSON file at ``{DATA_DIR}/config.json``. It is loaded
once at startup (see ``main.py`` lifespan) into a module-level singleton and
mutated through ``save_config``. Never re-read the JSON mid-request — read from
the in-memory ``get_config()`` instead.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

DATA_DIR = Path(os.environ.get("DATA_DIR", "data"))
CONFIG_PATH = DATA_DIR / "config.json"


class StoreCredentials(BaseModel):
    """Per-store login + targeting info."""

    email: str = ""
    password: str = ""
    store_url: str = ""
    relay_id: Optional[str] = None


class ScheduleConfig(BaseModel):
    enabled: bool = True
    # APScheduler-compatible 5-field cron (m h dom mon dow)
    cron: str = "0 9 * * MON"


class MatchingConfig(BaseModel):
    confidence_threshold: float = 0.80
    review_below_threshold: bool = True


class AppConfig(BaseModel):
    """Top-level config model. Mirrors ``config.json`` schema in the spec."""

    mealie_url: str = "http://192.168.1.3:30111"
    mealie_token: str = ""
    ollama_url: str = "http://192.168.1.3:30068"
    ollama_model: str = "llama3.1:8b"
    active_store: str = "leclerc"
    stores: dict[str, StoreCredentials] = Field(
        default_factory=lambda: {
            "leclerc": StoreCredentials(store_url="https://www.leclercdrive.fr"),
            "carrefour": StoreCredentials(store_url="https://www.carrefour.fr/drive"),
        }
    )
    schedule: ScheduleConfig = Field(default_factory=ScheduleConfig)
    matching: MatchingConfig = Field(default_factory=MatchingConfig)
    notification_url: str = ""

    def redacted(self) -> dict:
        """Return a dict with all passwords + the mealie token blanked out.

        Used by GET /api/settings — secrets must never leave the backend.
        """
        data = self.model_dump()
        if data.get("mealie_token"):
            data["mealie_token"] = "********"
        for store in data.get("stores", {}).values():
            if store.get("password"):
                store["password"] = "********"
        return data


# Module-level singleton, populated by load_config() at startup.
_config: Optional[AppConfig] = None


def load_config() -> AppConfig:
    """Load config from disk into the singleton, creating defaults if absent."""
    global _config
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if CONFIG_PATH.exists():
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        _config = AppConfig.model_validate(raw)
    else:
        _config = AppConfig()
        save_config(_config)
    return _config


def get_config() -> AppConfig:
    """Return the in-memory config, loading it on first access."""
    if _config is None:
        return load_config()
    return _config


def save_config(config: AppConfig) -> AppConfig:
    """Persist config to disk and update the in-memory singleton.

    Secrets sent from the UI as the redaction sentinel ("********") are treated
    as "unchanged" and replaced with the previously stored value so that a
    settings save round-trip does not wipe stored passwords.
    """
    global _config
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if _config is not None:
        if config.mealie_token == "********":
            config.mealie_token = _config.mealie_token
        for store_id, creds in config.stores.items():
            if creds.password == "********" and store_id in _config.stores:
                creds.password = _config.stores[store_id].password

    CONFIG_PATH.write_text(
        json.dumps(config.model_dump(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    _config = config
    return _config
