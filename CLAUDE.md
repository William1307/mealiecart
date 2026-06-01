# MealieCart — Claude Code Context

## Project summary
MealieCart is a self-hosted web app that connects a Mealie recipe manager to French online grocery Drive stores (E.Leclerc, Carrefour). It generates weekly meal plans, matches ingredients to store products via Ollama (local LLM), and fills a cart using nodriver (undetected Chrome automation). A human always confirms the final order.

Full spec: see `mealiecart-spec.md` in the repo root.

## Stack
- **Backend**: Python 3.12, FastAPI, nodriver, APScheduler, aiosqlite
- **Frontend**: React 18, Vite, Tailwind CSS, TanStack Query
- **Container**: Single Docker image, multi-stage build (Node → Python+Chrome)
- **Port**: 8080

## Repository layout
```
backend/
  main.py                 FastAPI app, mounts frontend/dist at /
  config.py               Pydantic settings, load/save data/config.json
  database.py             SQLite via aiosqlite, run history
  mealie_client.py        Async httpx wrapper for Mealie REST API
  ollama_matcher.py       Ingredient → search query via Ollama
  pipeline.py             Orchestrates all steps, emits WS log events
  scheduler.py            APScheduler, weekly cron
  websocket_manager.py    Fan-out log broadcast to WS clients
  stores/
    __init__.py           Registry: store_id → adapter class
    base.py               Abstract StoreAdapter base class
    leclerc.py            E.Leclerc Drive adapter
    carrefour.py          Carrefour Drive adapter (stub)
frontend/
  src/
    pages/                Dashboard, MealPlan, ShoppingList, Logs, Settings
    api.js                All fetch calls
    ws.js                 WebSocket log stream hook
data/                     Docker volume — config.json, mealiecart.db
```

## Critical conventions

### Python
- All backend code is async/await throughout — no sync blocking calls
- nodriver is async-native; never mix with sync Playwright or Selenium
- nodriver must always run headed (`headless=False`) — anti-bot detection
- Always add `await asyncio.sleep(random.uniform(1.5, 3.5))` between cart adds
- nodriver in Docker requires `--no-sandbox` and `--disable-dev-shm-usage` flags
- Config is loaded once at startup via `config.py`; never re-read JSON mid-request
- Only one pipeline run at a time — return HTTP 409 if already running
- Pipeline pause/resume uses `asyncio.Event` — do not use threading or signals

### Store adapters
- Every store adapter inherits from `stores/base.py:StoreAdapter`
- New adapters only need a new file in `stores/` + one line in `stores/__init__.py`
- Adapters must implement: `login`, `search`, `add_to_cart`, `add_first_result_to_cart`, `get_cart_summary`, `close`
- Sessions/cookies saved to `data/sessions/{store_id}/` for reuse across runs

### FastAPI
- All API routes prefixed with `/api`
- Static frontend served at `/` — register API routes BEFORE the static mount
- WebSocket endpoint at `/ws/logs`
- Passwords never returned in GET /api/settings — redact before returning

### Frontend
- React Query for all data fetching — no raw useEffect for API calls
- Tailwind only — no inline styles, no CSS modules
- Dark theme by default (matches OpenWebUI aesthetic)
- WebSocket in `ws.js` auto-reconnects on disconnect
- "Send to cart" button disabled until all flagged items are resolved

### Data
- `config.json` and `mealiecart.db` live in `/app/data` inside container
- Always mount `./data:/app/data` in docker-compose so data survives container rebuilds
- SQLite tables: `runs` and `run_logs` — schema in spec

## External services
| Service | Default URL | Notes |
|---|---|---|
| Mealie | http://192.168.1.3:30111 | TrueNAS, configurable |
| Ollama | http://192.168.1.3:30068 | TrueNAS, RTX 3070 Ti |
| Leclerc Drive | https://www.leclercdrive.fr | nodriver target |

## What NOT to do
- Do not auto-confirm the grocery order — pipeline always stops at AWAITING_CONFIRMATION
- Do not use Playwright, Selenium, or requests for store automation — nodriver only
- Do not run nodriver headless in production
- Do not store passwords in environment variables — they go in data/config.json only
- Do not add authentication/login to the web UI — single-user homelab tool
- Do not add support for non-French grocery stores

## Confidence scoring
Ollama doesn't return native confidence floats. Use rapidfuzz (`pip install rapidfuzz`) to compute `fuzz.token_sort_ratio(ingredient_name, matched_product_name) / 100` as the confidence proxy. Items below 0.80 are flagged for user review.

## Pipeline states
RUNNING → AWAITING_REVIEW (optional) → RUNNING → AWAITING_CONFIRMATION → DONE
                                                                        → ERROR
                                                                        → CANCELLED

## Dev setup
```bash
# Backend
cd backend && pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8080

# Frontend (separate terminal)
cd frontend && npm install && npm run dev
# Vite proxies /api and /ws to localhost:8080
```

## Build and deploy
```bash
docker compose up --build
# Access at http://<truenas-ip>:8080
```
