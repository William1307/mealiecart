Scaffold a complete store adapter for: $ARGUMENTS

Steps — do all of them:
1. Read backend/stores/base.py to understand the full interface
2. Create backend/stores/$ARGUMENTS.py implementing every abstract method from StoreAdapter
3. Use nodriver for all browser automation — no Playwright, no Selenium, no requests
4. Add realistic async sleeps between actions: await asyncio.sleep(random.uniform(1.5, 3.5))
5. Run headed (headless=False) always
6. Register the adapter in backend/stores/__init__.py
7. Add a credentials block for it in config.py
8. Add it to the store dropdown in frontend/src/pages/Settings.jsx

Do not modify any other files. When done, show the diff summary.

