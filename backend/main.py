"""MealieCart FastAPI application entrypoint.

Run with: ``uvicorn backend.main:app --reload --port 8080``

Route registration order matters: all ``/api`` routers and the ``/ws/logs``
WebSocket are registered BEFORE the static frontend is mounted at ``/`` so the
catch-all static mount never shadows the API.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import get_config, load_config
from .database import init_db
from .mealie_client import MealieClient
from .scheduler import start_scheduler, stop_scheduler
from .websocket_manager import manager

# Routers
from .routers import mealplan, runs, settings, shoppinglist, stores

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: load config, init DB, start scheduler. Shutdown: stop scheduler."""
    load_config()
    await init_db()
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


app = FastAPI(title="MealieCart", version="1.0.0", lifespan=lifespan)


AUTH_COOKIE = "mealiecart_session"
SESSION_MAX_AGE = 7 * 24 * 60 * 60


def _credentials() -> tuple[str, str]:
    return (
        os.environ.get("MEALIECART_AUTH_USER", "").strip(),
        os.environ.get("MEALIECART_AUTH_PASSWORD", ""),
    )


def _session_secret() -> bytes:
    configured = os.environ.get("MEALIECART_SESSION_SECRET", "")
    return (configured or _credentials()[1]).encode("utf-8")


def _new_session() -> str:
    issued_at = str(int(time.time()))
    signature = hmac.new(_session_secret(), issued_at.encode(), hashlib.sha256).digest()
    return f"{issued_at}.{base64.urlsafe_b64encode(signature).decode().rstrip('=')}"


def _valid_session(token: str | None) -> bool:
    if not token:
        return False
    try:
        issued_at, supplied_signature = token.split(".", 1)
        age = int(time.time()) - int(issued_at)
    except (ValueError, TypeError):
        return False
    if age < 0 or age > SESSION_MAX_AGE:
        return False
    expected = hmac.new(_session_secret(), issued_at.encode(), hashlib.sha256).digest()
    expected_signature = base64.urlsafe_b64encode(expected).decode().rstrip("=")
    return secrets.compare_digest(supplied_signature, expected_signature)


def _auth_enabled() -> bool:
    return all(_credentials())


def _authorized(cookies) -> bool:
    return _auth_enabled() and _valid_session(cookies.get(AUTH_COOKIE))


def _login_matches(username: str, password: str) -> bool:
    expected_user, expected_password = _credentials()
    return secrets.compare_digest(username, expected_user) and secrets.compare_digest(
        password, expected_password
    )


@app.post("/api/auth/login")
async def login(request: Request, response: Response):
    try:
        payload = await request.json()
    except ValueError:
        payload = {}
    if not _auth_enabled() or not _login_matches(
        str(payload.get("username", "")), str(payload.get("password", ""))
    ):
        return JSONResponse({"detail": "Invalid username or password"}, status_code=401)
    response.set_cookie(
        AUTH_COOKIE,
        _new_session(),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        secure=os.environ.get("MEALIECART_COOKIE_SECURE", "1") != "0",
        samesite="strict",
        path="/",
    )
    return {"authenticated": True}


@app.post("/api/auth/logout")
async def logout(response: Response):
    response.delete_cookie(AUTH_COOKIE, path="/")
    return {"authenticated": False}


@app.get("/api/auth/session")
async def auth_session(request: Request):
    return {"authenticated": not _auth_enabled() or _authorized(request.cookies)}


@app.middleware("http")
async def require_auth(request, call_next):
    if request.url.path.startswith("/api/auth/"):
        return await call_next(request)
    if request.url.path.startswith("/api/") and _auth_enabled():
        if not _authorized(request.cookies):
            return JSONResponse({"detail": "Authentication required"}, status_code=401)
    return await call_next(request)

# --- API routers (registered before static mount) ---
app.include_router(settings.router)
app.include_router(stores.router)
app.include_router(mealplan.router)
app.include_router(shoppinglist.router)
app.include_router(runs.router)


@app.get("/api/health")
async def health():
    """Live connectivity check for Mealie, Ollama, and the active store config."""
    cfg = get_config()
    result = {"mealie": "err", "ollama": "err", "store": "err"}

    # Mealie
    try:
        client = MealieClient(cfg.mealie_url, cfg.mealie_token)
        result["mealie"] = "ok" if await client.health() else "err"
    except Exception:
        result["mealie"] = "err"

    # Ollama
    try:
        import httpx

        async with httpx.AsyncClient(timeout=5.0) as http:
            resp = await http.get(f"{cfg.ollama_url.rstrip('/')}/api/tags")
            result["ollama"] = "ok" if resp.status_code == 200 else "err"
    except Exception:
        result["ollama"] = "err"

    # Store: just verify the active store has credentials configured.
    store_creds = cfg.stores.get(cfg.active_store)
    if store_creds and store_creds.email and store_creds.password:
        result["store"] = "ok"
    else:
        result["store"] = "err"

    return result


@app.websocket("/ws/logs")
async def ws_logs(websocket: WebSocket):
    """Stream live pipeline log lines to the client. Client reconnects on close."""
    if _auth_enabled():
        if not _authorized(websocket.cookies):
            await websocket.close(code=1008, reason="Authentication required")
            return
    await manager.connect(websocket)
    try:
        while True:
            # We don't expect inbound messages; this keeps the socket open and
            # detects disconnects.
            await websocket.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(websocket)
    except Exception:
        await manager.disconnect(websocket)


# --- Static frontend (mounted last) ---
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def spa(full_path: str):
        """Serve the SPA index for any non-API path (client-side routing)."""
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")

else:

    @app.get("/")
    async def no_frontend():
        return JSONResponse(
            {
                "detail": "Frontend not built. Run `npm run build` in frontend/.",
                "docs": "/docs",
            }
        )
