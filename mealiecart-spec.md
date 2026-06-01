# MealieCart — Project Specification

## Overview

MealieCart is a self-hosted web application that connects a running Mealie instance to one or more French online grocery Drive stores (E.Leclerc Drive, Carrefour Drive, etc.). Every week it automatically generates a meal plan, produces a shopping list, uses a local LLM (Ollama) to match each ingredient to real products on the target store's website, then uses browser automation to fill a cart — stopping just before the final order confirmation, which the user validates manually via the web UI.

The project is designed to run as a single Docker container on TrueNAS SCALE (or any Docker host). It exposes a web UI on port 8080.

---

## Goals

- Connect to any configured Mealie instance via its REST API
- Auto-generate a weekly meal plan using Mealie's native meal planning rules
- Export the resulting shopping list from Mealie
- Use Ollama (local LLM, running separately) to fuzzy-match each ingredient to a real product name on the target store
- Use nodriver (async Python browser automation, undetected Chrome via CDP) to log into the store and fill the cart
- Never auto-confirm the order — a human always reviews and clicks "Commander" manually
- Support multiple store backends via a plugin/adapter architecture
- Expose a full web UI for all operations

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                   MealieCart Container                  │
│                                                         │
│  ┌──────────────────────────────────────────────────┐   │
│  │               FastAPI Backend                    │   │
│  │                                                  │   │
│  │  /api/run          trigger pipeline              │   │
│  │  /api/mealplan     get / regenerate meal plan    │   │
│  │  /api/shoppinglist get / edit shopping list      │   │
│  │  /api/runs         run history                   │   │
│  │  /api/settings     read / write config           │   │
│  │  /api/stores       list available store adapters │   │
│  │  WS /ws/logs       stream live pipeline logs     │   │
│  │                                                  │   │
│  │  mealie_client.py  Mealie REST API wrapper       │   │
│  │  ollama_matcher.py LLM ingredient → product      │   │
│  │  pipeline.py       orchestrates all steps        │   │
│  │  scheduler.py      APScheduler weekly cron       │   │
│  │  stores/           store adapter plugins         │   │
│  │    base.py         abstract base class           │   │
│  │    leclerc.py      E.Leclerc Drive adapter       │   │
│  │    carrefour.py    Carrefour Drive adapter       │   │
│  └──────────────────────────────────────────────────┘   │
│                                                         │
│  ┌──────────────────────────────────────────────────┐   │
│  │         React + Vite Frontend (served            │   │
│  │         as static files by FastAPI)              │   │
│  └──────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────┘
         │                    │                    │
         ▼                    ▼                    ▼
   Mealie API           Ollama API          leclercdrive.fr
   (port 9925)          (port 11434)        (via nodriver)
```

---

## Tech Stack

| Layer | Technology | Reason |
|---|---|---|
| Backend language | Python 3.12 | Async, matches nodriver |
| Backend framework | FastAPI | Async, WebSocket support, auto /docs |
| Real-time logs | FastAPI WebSockets | Stream pipeline steps live to UI |
| Browser automation | nodriver | Undetected Chrome via CDP, async-native |
| Scheduling | APScheduler | In-process cron, no external dependency |
| Config storage | JSON file (`config.json`) | Simple, no database needed |
| Run history storage | SQLite via aiosqlite | Lightweight, persistent, async |
| Frontend framework | React 18 + Vite | Fast, component-based |
| Frontend styling | Tailwind CSS | Utility-first, consistent dark theme |
| Frontend HTTP | TanStack Query (React Query) | Data fetching, cache invalidation |
| Container | Single Dockerfile, multi-stage build | React builds first, output into Python image |
| Exposed port | 8080 | |

---

## Repository Structure

```
mealiecart/
│
├── backend/
│   ├── main.py                  # FastAPI app, mounts frontend dist/
│   ├── config.py                # Pydantic settings model, load/save config.json
│   ├── database.py              # SQLite init, run history CRUD via aiosqlite
│   ├── mealie_client.py         # Mealie REST API wrapper (async httpx)
│   ├── ollama_matcher.py        # Ingredient → product name via Ollama API
│   ├── pipeline.py              # Orchestrates all steps, emits log events
│   ├── scheduler.py             # APScheduler setup, weekly cron trigger
│   ├── websocket_manager.py     # Broadcast log lines to connected WS clients
│   └── stores/
│       ├── __init__.py          # Registry: maps store_id → adapter class
│       ├── base.py              # Abstract base class StoreAdapter
│       ├── leclerc.py           # E.Leclerc Drive adapter
│       └── carrefour.py        # Carrefour Drive adapter (stub / template)
│
├── frontend/
│   ├── index.html
│   ├── vite.config.js
│   ├── tailwind.config.js
│   ├── src/
│   │   ├── main.jsx
│   │   ├── App.jsx              # Router, layout, sidebar
│   │   ├── api.js               # All fetch calls to FastAPI
│   │   ├── ws.js                # WebSocket log stream hook
│   │   └── pages/
│   │       ├── Dashboard.jsx    # Run status, progress, stats
│   │       ├── MealPlan.jsx     # Weekly grid, regenerate button
│   │       ├── ShoppingList.jsx # Item list, confidence badges, manual override
│   │       ├── Logs.jsx         # Full run history + live log stream
│   │       └── Settings.jsx     # All config fields, store selection
│   └── dist/                    # Built by Vite, served by FastAPI
│
├── data/                        # Docker volume mount point
│   ├── config.json              # Persisted settings
│   └── mealiecart.db            # SQLite run history
│
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

---

## Config Schema (`config.json`)

```json
{
  "mealie_url": "http://192.168.1.3:9925",
  "mealie_token": "Bearer <token>",
  "ollama_url": "http://192.168.1.3:11434",
  "ollama_model": "llama3.1:8b",
  "active_store": "leclerc",
  "stores": {
    "leclerc": {
      "email": "user@example.com",
      "password": "...",
      "store_url": "https://www.leclercdrive.fr",
      "relay_id": "optional local store identifier"
    },
    "carrefour": {
      "email": "",
      "password": "",
      "store_url": "https://www.carrefour.fr/drive"
    }
  },
  "schedule": {
    "enabled": true,
    "cron": "0 9 * * MON"
  },
  "matching": {
    "confidence_threshold": 0.80,
    "review_below_threshold": true
  }
}
```

---

## Pipeline Steps (pipeline.py)

The pipeline runs sequentially. Each step emits timestamped log events that are broadcast via WebSocket to the UI in real time.

```
Step 1 — Generate meal plan
  → POST /api/groups/mealplans/random to Mealie
  → Returns list of recipes for the week

Step 2 — Generate shopping list
  → POST /api/groups/shopping/lists to Mealie (from meal plan)
  → Returns list of ShoppingItem { name, quantity, unit, note }

Step 3 — Match ingredients via Ollama
  → For each ShoppingItem, send prompt to Ollama:
    "You are a French grocery shopping assistant. Given this ingredient:
    '{quantity} {unit} {name}', return the best search query (3-5 words
    in French) to find this product on a French supermarket website.
    Reply with only the search query, nothing else."
  → Store { original, search_query, confidence } for each item
  → Items below confidence_threshold are flagged for review

Step 4 — Wait for user review (if any items flagged)
  → Pipeline pauses, UI shows flagged items
  → User can override the search query or mark item as skip
  → User clicks "Continue" to resume

Step 5 — Browser automation (nodriver)
  → Instantiate the active store adapter
  → Call adapter.login(email, password)
  → For each matched item (not skipped):
      adapter.search(search_query)
      adapter.add_first_result_to_cart()
      await asyncio.sleep(random.uniform(1.5, 3.5))  # polite delay
  → adapter.get_cart_summary() → return cart contents

Step 6 — Notify user
  → Send notification (ntfy or Apprise) with cart summary
  → Set pipeline status to AWAITING_CONFIRMATION
  → User goes to store website to confirm and pay
```

---

## Store Adapter Interface (stores/base.py)

Every store adapter must implement this abstract class:

```python
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

@dataclass
class CartItem:
    query: str           # search query used
    product_name: str    # product found on site
    product_url: str
    price: Optional[float]
    quantity: int

class StoreAdapter(ABC):
    """Abstract base class for all grocery store adapters."""

    store_id: str        # e.g. "leclerc"
    store_name: str      # e.g. "E.Leclerc Drive"
    store_url: str       # e.g. "https://www.leclercdrive.fr"

    def __init__(self, config: dict):
        self.config = config

    @abstractmethod
    async def login(self, email: str, password: str) -> bool:
        """Log into the store. Returns True on success."""
        ...

    @abstractmethod
    async def search(self, query: str) -> list[dict]:
        """Search for a product. Returns list of results."""
        ...

    @abstractmethod
    async def add_to_cart(self, product_id: str, quantity: int = 1) -> bool:
        """Add a specific product to cart by its store product ID."""
        ...

    @abstractmethod
    async def add_first_result_to_cart(self, query: str) -> CartItem | None:
        """Convenience: search + add first result. Returns CartItem or None."""
        ...

    @abstractmethod
    async def get_cart_summary(self) -> list[CartItem]:
        """Return the current cart contents."""
        ...

    @abstractmethod
    async def close(self) -> None:
        """Close the browser session cleanly."""
        ...
```

---

## nodriver Usage Pattern

nodriver is async and uses Chrome DevTools Protocol directly — no WebDriver binary, significantly harder to fingerprint than Playwright or Selenium. All adapters use nodriver internally.

```python
import asyncio
import nodriver as uc
import random

async def example():
    browser = await uc.start(headless=False)  # headed is safer for anti-bot
    page = await browser.get("https://www.leclercdrive.fr")

    # Smart text-based element lookup with auto-retry
    search_input = await page.find("input", best_match=True)
    await search_input.send_keys("lardons fumés")
    await asyncio.sleep(random.uniform(1.5, 3.0))

    add_btn = await page.find("Ajouter au panier", best_match=True)
    await add_btn.click()
    await browser.close()
```

Key rules for all adapters:
- Always use `headless=False` (headed browser is harder to detect)
- Add `random.uniform(1.5, 3.5)` sleep between every cart add
- Run from home IP — never through VPN
- Save a browser session/cookies after first login to avoid re-authenticating every run
- Handle CAPTCHAs gracefully: pause pipeline and notify user

---

## FastAPI Endpoints

```
GET  /api/health                    → { mealie: ok/err, ollama: ok/err, store: ok/err }
GET  /api/settings                  → current config (passwords redacted)
POST /api/settings                  → save config
GET  /api/stores                    → list of available store adapter IDs + names

GET  /api/mealplan                  → current week's meal plan from Mealie
POST /api/mealplan/generate         → trigger new random meal plan in Mealie
GET  /api/shoppinglist              → shopping list with match results
PUT  /api/shoppinglist/{item_id}    → update a single item (override search query, mark skip)

POST /api/run                       → start pipeline manually
POST /api/run/continue              → resume pipeline after review step
POST /api/run/cancel                → cancel running pipeline
GET  /api/runs                      → run history (from SQLite)
GET  /api/runs/{run_id}             → single run detail + full logs

WS   /ws/logs                       → WebSocket, streams { timestamp, level, message }
                                      during an active pipeline run
```

---

## Run History Schema (SQLite)

```sql
CREATE TABLE runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    status      TEXT NOT NULL,  -- RUNNING, AWAITING_REVIEW, AWAITING_CONFIRMATION, DONE, ERROR, CANCELLED
    store_id    TEXT NOT NULL,
    recipes     TEXT,           -- JSON array of recipe names
    item_count  INTEGER,
    matched     INTEGER,
    skipped     INTEGER,
    cart_url    TEXT
);

CREATE TABLE run_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id     INTEGER NOT NULL REFERENCES runs(id),
    timestamp  TEXT NOT NULL,
    level      TEXT NOT NULL,   -- INFO, OK, WARN, ERROR
    message    TEXT NOT NULL
);
```

---

## Web UI Pages

### Dashboard
- Connection status indicators: Mealie / Ollama / Store (live health check on load)
- Current run status card with progress bar and live log tail (via WebSocket)
- "Run now" button
- Weekly meal plan summary (compact 7-day grid)
- Shopping list summary: total items / matched / flagged / in cart
- Last 5 log lines

### Meal Plan
- Full 7-day grid, one column per day
- Each cell shows recipe name, clickable to open in Mealie
- "Regenerate week" button (calls Mealie API)
- Option to pin individual recipes (exclude from regeneration)

### Shopping List
- Full item list with columns: ingredient name / Ollama search query / matched product name / confidence score / action
- Confidence badge: green ≥ 80%, amber 60–79%, red < 60% or no match
- Click any row to manually override the search query
- "Skip" toggle per item
- "Send to cart" button — only enabled when 0 items are in flagged/review state
- Confirmation modal before sending

### Logs
- Run history table: date / store / status / items / duration
- Click a run to expand full log lines
- Live log panel at bottom: streams from WS /ws/logs during active run

### Settings
- Mealie URL + API token (with "Test connection" button)
- Ollama URL + model selector (fetches model list from Ollama /api/tags)
- Active store selector (dropdown of registered adapters)
- Per-store credentials (email/password, store URL)
- Schedule toggle + cron expression input
- Confidence threshold slider (default 80%)
- Notification URL (ntfy/Apprise format)

---

## Docker Setup

### Dockerfile (multi-stage)

```dockerfile
# Stage 1: build React frontend
FROM node:20-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python backend + Chrome
FROM python:3.12-slim
WORKDIR /app

# Install Chrome for nodriver
RUN apt-get update && apt-get install -y \
    chromium \
    chromium-driver \
    fonts-liberation \
    --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/
COPY --from=frontend-build /app/frontend/dist ./frontend/dist

EXPOSE 8080
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8080"]
```

### docker-compose.yml

```yaml
version: "3.9"
services:
  mealiecart:
    build: .
    container_name: mealiecart
    restart: unless-stopped
    ports:
      - "8080:8080"
    volumes:
      - ./data:/app/data          # persists config.json and mealiecart.db
    environment:
      - DATA_DIR=/app/data
      - DISPLAY=:99               # for headed Chrome in container
    shm_size: 256mb               # required for Chrome stability
```

---

## requirements.txt

```
fastapi>=0.111.0
uvicorn[standard]>=0.29.0
httpx>=0.27.0
nodriver>=0.35
apscheduler>=3.10.4
aiosqlite>=0.20.0
pydantic>=2.7.0
pydantic-settings>=2.3.0
python-multipart>=0.0.9
apprise>=1.8.0
```

---

## Key Implementation Notes

1. **nodriver in Docker**: Chrome must run with `--no-sandbox` flag inside Docker. Pass via `nodriver.start(browser_args=["--no-sandbox", "--disable-dev-shm-usage"])`.

2. **Session persistence**: After first login, save nodriver's browser profile/cookies to `data/sessions/{store_id}/`. Reuse on next run to avoid re-login and reduce bot suspicion.

3. **Pipeline concurrency**: Only one pipeline run at a time. Attempting to start a second run while one is active should return HTTP 409.

4. **WebSocket log fan-out**: `websocket_manager.py` maintains a set of connected clients. `pipeline.py` calls `await manager.broadcast(log_line)` after every step. Clients reconnect automatically if disconnected.

5. **Review pause**: When the pipeline reaches Step 4 and items need review, it sets `run.status = AWAITING_REVIEW` and awaits an asyncio Event. `POST /api/run/continue` sets the event and resumes.

6. **Confidence score**: Ollama does not natively return a confidence float. Approximate it by asking Ollama to rate its own match from 0–100 in the same prompt, or use fuzzy string matching (rapidfuzz library) between the ingredient name and the matched product name as a proxy.

7. **Adding a new store**: Create `backend/stores/yourstore.py`, implement `StoreAdapter`, register it in `backend/stores/__init__.py`. No other files need to change.

8. **Frontend dev proxy**: In `vite.config.js`, proxy `/api` and `/ws` to `http://localhost:8080` so the React dev server works without CORS issues during development.

9. **Static file serving**: In `main.py`, mount `frontend/dist` at `/` using `StaticFiles`. API routes are registered before the static mount so they take precedence.

10. **Environment for TrueNAS**: The container needs `shm_size: 256mb` for Chrome shared memory. TrueNAS SCALE app deployments set this under "Extra Args" or via the compose file.

---

## What Is Explicitly Out of Scope

- Auto-confirming and paying for the order (human always clicks "Commander")
- Mobile app
- Multi-user authentication (single-user, homelab context)
- Support for non-French grocery chains
- Recipe import or editing (handled entirely by Mealie itself)
