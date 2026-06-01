"""Config redaction + sentinel-preservation logic."""

from __future__ import annotations

from backend.config import AppConfig, StoreCredentials


def test_load_creates_defaults_when_absent(fresh_config):
    assert not fresh_config.CONFIG_PATH.exists()
    cfg = fresh_config.load_config()
    assert fresh_config.CONFIG_PATH.exists()
    assert cfg.active_store == "leclerc"
    assert "leclerc" in cfg.stores and "carrefour" in cfg.stores


def test_redacted_blanks_token_and_passwords(fresh_config):
    cfg = AppConfig(mealie_token="secret-token")
    cfg.stores["leclerc"].password = "hunter2"
    cfg.stores["leclerc"].email = "me@example.com"

    out = cfg.redacted()

    assert out["mealie_token"] == "********"
    assert out["stores"]["leclerc"]["password"] == "********"
    # Non-secret fields survive untouched.
    assert out["stores"]["leclerc"]["email"] == "me@example.com"


def test_redacted_leaves_empty_secrets_empty(fresh_config):
    cfg = AppConfig()  # no token, no passwords
    out = cfg.redacted()
    assert out["mealie_token"] == ""
    assert out["stores"]["leclerc"]["password"] == ""


def test_save_preserves_sentinel_secrets(fresh_config):
    # Establish a stored secret.
    original = AppConfig(mealie_token="real-token")
    original.stores["leclerc"].password = "real-pass"
    fresh_config.save_config(original)

    # UI posts back the redaction sentinel — must NOT wipe stored secrets.
    incoming = AppConfig(mealie_token="********")
    incoming.stores["leclerc"].password = "********"
    saved = fresh_config.save_config(incoming)

    assert saved.mealie_token == "real-token"
    assert saved.stores["leclerc"].password == "real-pass"


def test_save_writes_genuinely_new_secret(fresh_config):
    fresh_config.save_config(AppConfig(mealie_token="old"))
    saved = fresh_config.save_config(AppConfig(mealie_token="brand-new"))
    assert saved.mealie_token == "brand-new"


def test_save_roundtrips_to_disk(fresh_config):
    cfg = AppConfig(ollama_model="custom-model")
    fresh_config.save_config(cfg)
    fresh_config._config = None  # force a re-read from disk
    reloaded = fresh_config.load_config()
    assert reloaded.ollama_model == "custom-model"
