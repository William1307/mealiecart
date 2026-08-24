"""HTTP surface: health, settings redaction, stores, run-history, 404s.

TestClient is created without a ``with`` block so the app lifespan (which would
start the APScheduler) does not run; routes lazy-load config on their own. The
DB schema is created via the ``db_ready`` fixture.
"""

from __future__ import annotations

import httpx
import respx
from fastapi.testclient import TestClient

from backend.config import AppConfig
from backend.main import app


def test_settings_get_redacts_secrets(fresh_config):
    cfg = AppConfig(mealie_token="top-secret")
    cfg.stores["leclerc"].password = "pw"
    fresh_config.save_config(cfg)

    client = TestClient(app)
    body = client.get("/api/settings").json()

    assert body["mealie_token"] == "********"
    assert body["stores"]["leclerc"]["password"] == "********"


def test_integrated_login_protects_api(monkeypatch):
    monkeypatch.setenv("MEALIECART_AUTH_USER", "admin")
    monkeypatch.setenv("MEALIECART_AUTH_PASSWORD", "secret")
    monkeypatch.setenv("MEALIECART_COOKIE_SECURE", "0")
    client = TestClient(app)
    assert client.get("/api/health").status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "secret"}).status_code == 200
    assert client.get("/api/health").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/health").status_code == 401


def test_settings_post_keeps_sentinel_secret(fresh_config):
    cfg = AppConfig(mealie_token="real")
    fresh_config.save_config(cfg)

    client = TestClient(app)
    payload = AppConfig(mealie_token="********").model_dump()
    resp = client.post("/api/settings", json=payload)

    assert resp.status_code == 200
    # Response is redacted, but the stored secret must remain the real one.
    assert fresh_config.get_config().mealie_token == "real"


def test_stores_endpoint_lists_adapters():
    client = TestClient(app)
    body = client.get("/api/stores").json()
    ids = {s["id"] for s in body}
    assert {"leclerc", "carrefour"} <= ids


@respx.mock
def test_health_all_ok(fresh_config):
    cfg = AppConfig(
        mealie_url="http://mealie.test",
        ollama_url="http://ollama.test",
    )
    cfg.stores["leclerc"].email = "me@example.com"
    cfg.stores["leclerc"].password = "pw"
    fresh_config.save_config(cfg)

    respx.get("http://mealie.test/api/app/about").mock(return_value=httpx.Response(200, json={}))
    respx.get("http://ollama.test/api/tags").mock(return_value=httpx.Response(200, json={}))

    client = TestClient(app)
    resp = client.get("/api/health")

    assert resp.status_code == 200
    assert resp.json() == {"mealie": "ok", "ollama": "ok", "store": "ok"}


@respx.mock
def test_health_store_err_without_credentials(fresh_config):
    fresh_config.save_config(AppConfig(mealie_url="http://mealie.test", ollama_url="http://ollama.test"))
    respx.get("http://mealie.test/api/app/about").mock(return_value=httpx.Response(500))
    respx.get("http://ollama.test/api/tags").mock(return_value=httpx.Response(500))

    client = TestClient(app)
    body = client.get("/api/health").json()
    assert body["store"] == "err"  # default config has no store credentials


def test_run_status_snapshot_shape():
    client = TestClient(app)
    body = client.get("/api/run/status").json()
    assert set(body) >= {"status", "run_id", "items", "cart", "flagged"}


def test_continue_with_no_active_run_409():
    client = TestClient(app)
    assert client.post("/api/run/continue").status_code == 409


def test_get_unknown_run_404(db_ready):
    client = TestClient(app)
    assert client.get("/api/runs/987654").status_code == 404


def test_update_unknown_item_404():
    client = TestClient(app)
    resp = client.put("/api/shoppinglist/does-not-exist", json={"skip": True})
    assert resp.status_code == 404
