You are building MealieCart autonomously. Work through the build plan below without asking for confirmation at each step. Make decisions yourself using CLAUDE.md and mealiecart-spec.md as your source of truth. Only stop and ask if you hit a genuine blocker that cannot be resolved by reading those two documents.

## How to work

Before writing any code:
- Read CLAUDE.md completely
- Read mealiecart-spec.md completely
- Run: find . -type f -name "*.py" -o -name "*.jsx" -o -name "*.js" | head -60
  to understand what already exists

For each module you implement:
1. Read the relevant spec section
2. Write the full implementation — no stubs, no TODOs unless a hard dependency is missing
3. Read the file back after writing it
4. Fix any issues you spot before moving on
5. Move to the next module

## Build order — follow this exactly

### Phase 1: Backend foundation
1. backend/config.py — Pydantic settings model, load/save data/config.json
2. backend/database.py — aiosqlite, create runs and run_logs tables on startup
3. backend/mealie_client.py — async httpx wrapper: get_recipes, generate_mealplan, get_shopping_list
4. backend/websocket_manager.py — ConnectionManager class, broadcast method
5. backend/main.py — FastAPI app skeleton: health endpoint, static mount, include routers, lifespan startup

### Phase 2: Core pipeline
6. backend/stores/base.py — StoreAdapter abstract class with full docstrings
7. backend/stores/__init__.py — registry dict mapping store_id to class
8. backend/stores/leclerc.py — full E.Leclerc Drive adapter using nodriver
9. backend/ollama_matcher.py — async function that calls Ollama, returns {original, search_query, confidence}
10. backend/pipeline.py — full pipeline: steps 1-6, asyncio.Event pause, WS log broadcast, status updates
11. backend/scheduler.py — APScheduler setup, weekly cron from config

### Phase 3: API routes
12. backend/routers/settings.py — GET/POST /api/settings
13. backend/routers/mealplan.py — GET /api/mealplan, POST /api/mealplan/generate
14. backend/routers/shoppinglist.py — GET /api/shoppinglist, PUT /api/shoppinglist/{item_id}
15. backend/routers/runs.py — GET /api/runs, GET /api/runs/{id}, POST /api/run, POST /api/run/continue, POST /api/run/cancel
16. backend/routers/stores.py — GET /api/stores
17. Update backend/main.py to include all routers

### Phase 4: Frontend
18. frontend/ — run: npm create vite@latest . -- --template react, then npm install tailwindcss @tailwindcss/vite, npm install @tanstack/react-query, npm install react-router-dom
19. frontend/vite.config.js — add proxy: /api and /ws → http://localhost:8080
20. frontend/src/api.js — typed fetch functions for every endpoint
21. frontend/src/ws.js — useLogStream hook, auto-reconnect on close
22. frontend/src/App.jsx — router, sidebar layout, connection status dots
23. frontend/src/pages/Dashboard.jsx
24. frontend/src/pages/MealPlan.jsx
25. frontend/src/pages/ShoppingList.jsx — confidence badges, override input, skip toggle, send to cart button
26. frontend/src/pages/Logs.jsx — run history table + live log panel
27. frontend/src/pages/Settings.jsx — all config fields, test connection buttons

### Phase 5: Container
28. Dockerfile — multi-stage: Node build → Python+Chrome runtime
29. docker-compose.yml — port 8080, data volume, shm_size: 256mb
30. requirements.txt — all backend dependencies pinned

## Decision rules — use these instead of asking me

| Situation | Decision |
|---|---|
| Unsure about a Mealie API endpoint | Use httpx, check the endpoint in mealiecart-spec.md, add a comment with the full URL |
| Unsure about nodriver element selector | Use page.find("text", best_match=True) — text-based is more robust than CSS selectors |
| A module depends on one not yet built | Write the import with a comment # TODO: implement X, continue — do not stop |
| Ollama returns unexpected format | Wrap in try/except, return confidence=0.0 and log a WARN |
| Unsure about config field name | Check config.py — it is the single source of truth |
| Frontend component needs data not yet in api.js | Add the fetch function to api.js first, then use it |
| Port conflict or env variable | Always read from config.py or os.environ with a sensible default |

## When you finish

Run this checklist:
- [ ] All 30 modules exist and are non-empty
- [ ] `grep -r "TODO\|stub\|pass$" backend/` — list any remaining stubs
- [ ] `grep -r "headless=True" backend/` — must be zero results
- [ ] `grep -r "password" backend/routers/` — passwords must never appear in router responses
- [ ] Dockerfile builds without error (run: docker build -t mealiecart-test . )

Then report:
1. What was built
2. What remains stubbed and why
3. Any decisions you made that I should know about
4. How to run it locally for first test
