"""MealieCart FastAPI application entrypoint.

Run with: ``uvicorn backend.main:app --reload --port 8080``

Route registration order matters: all ``/api`` routers and the ``/ws/logs``
WebSocket are registered BEFORE the static frontend is mounted at ``/`` so the
catch-all static mount never shadows the API.
"""

from __future__ import annotations

import base64
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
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


def _authorized(headers) -> bool:
    username = os.environ.get("MEALIECART_AUTH_USER", "").strip()
    password = os.environ.get("MEALIECART_AUTH_PASSWORD", "")
    if not username or not password:
        return False
    value = headers.get("authorization", "")
    if not value.lower().startswith("basic "):
        return False
    try:
        decoded = base64.b64decode(value[6:], validate=True).decode("utf-8")
        supplied_user, _, supplied_password = decoded.partition(":")
    except (ValueError, UnicodeDecodeError):
        return False
    return secrets.compare_digest(supplied_user, username) and secrets.compare_digest(
        supplied_password, password
    )


@app.middleware("http")
async def require_auth(request, call_next):
    if os.environ.get("MEALIECART_AUTH_USER") and os.environ.get(
        "MEALIECART_AUTH_PASSWORD"
    ):
        if not _authorized(request.headers):
            return PlainTextResponse(
                "Authentication required",
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="MealieCart"'},
            )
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
    if os.environ.get("MEALIECART_AUTH_USER") and os.environ.get(
        "MEALIECART_AUTH_PASSWORD"
    ):
        if not _authorized(websocket.headers):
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
