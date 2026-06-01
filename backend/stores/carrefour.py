"""Carrefour Drive store adapter — template / stub.

Carrefour Drive's flow differs from Leclerc but the contract is identical.
This adapter mirrors the Leclerc structure and uses robust text-based lookups;
the selectors are best-effort placeholders pending live verification against
carrefour.fr/drive. It is registered so the UI can select it, but the search /
cart parsing should be tuned against the live site before production use.
"""

from __future__ import annotations

import asyncio
import random
from typing import Optional

import nodriver as uc

from .base import CartItem, StoreAdapter


async def _polite_delay() -> None:
    await asyncio.sleep(random.uniform(1.5, 3.5))


class CarrefourAdapter(StoreAdapter):
    store_id = "carrefour"
    store_name = "Carrefour Drive"
    store_url = "https://www.carrefour.fr/drive"

    def __init__(self, config: dict):
        super().__init__(config)
        self.page = None
        if config.get("store_url"):
            self.store_url = config["store_url"]

    async def _start_browser(self) -> None:
        if self.browser is not None:
            return
        self.browser = await uc.start(
            headless=False,
            user_data_dir=str(self.session_dir),
            browser_args=self.browser_args(),
        )

    async def login(self, email: str, password: str) -> bool:
        await self._start_browser()
        self.page = await self.browser.get(self.store_url)
        await _polite_delay()
        try:
            account = await self.page.find("Mon compte", best_match=True, timeout=5)
            if account:
                return True
        except Exception:
            pass
        try:
            connexion = await self.page.find("Connexion", best_match=True, timeout=10)
            await connexion.click()
            await _polite_delay()
            email_field = await self.page.find("E-mail", best_match=True, timeout=10)
            await email_field.send_keys(email)
            await _polite_delay()
            pwd_field = await self.page.find("Mot de passe", best_match=True, timeout=10)
            await pwd_field.send_keys(password)
            await _polite_delay()
            submit = await self.page.find("Se connecter", best_match=True, timeout=10)
            await submit.click()
            await asyncio.sleep(random.uniform(3.0, 5.0))
            return True
        except Exception:
            return False

    async def search(self, query: str) -> list[dict]:
        if self.page is None:
            return []
        try:
            search_box = await self.page.find("Rechercher", best_match=True, timeout=10)
            await search_box.send_keys(query)
            await asyncio.sleep(random.uniform(1.0, 2.0))
            await search_box.send_keys("\n")
            await asyncio.sleep(random.uniform(2.5, 4.0))
        except Exception:
            return []
        results: list[dict] = []
        try:
            tiles = await self.page.find_all("Ajouter")
            for tile in tiles[:10]:
                try:
                    name = (tile.parent.text if tile.parent else tile.text) or query
                except Exception:
                    name = query
                results.append({"name": name.strip(), "url": self.page.url, "price": None})
        except Exception:
            pass
        return results

    async def add_to_cart(self, product_id: str, quantity: int = 1) -> bool:
        if self.page is None:
            return False
        try:
            add_btn = await self.page.find("Ajouter", best_match=True, timeout=10)
            for _ in range(max(1, quantity)):
                await add_btn.click()
                await _polite_delay()
            return True
        except Exception:
            return False

    async def add_first_result_to_cart(self, query: str) -> Optional[CartItem]:
        if self.page is None:
            return None
        results = await self.search(query)
        if not results:
            return None
        try:
            add_btn = await self.page.find("Ajouter", best_match=True, timeout=10)
            await add_btn.click()
            await _polite_delay()
        except Exception:
            return None
        first = results[0]
        return CartItem(
            query=query,
            product_name=first.get("name", query),
            product_url=first.get("url", self.page.url),
            price=first.get("price"),
            quantity=1,
        )

    async def get_cart_summary(self) -> list[CartItem]:
        if self.page is None:
            return []
        items: list[CartItem] = []
        try:
            rows = await self.page.find_all("€")
            for row in rows[:50]:
                try:
                    text = (row.parent.text if row.parent else row.text) or ""
                except Exception:
                    text = ""
                if text.strip():
                    items.append(
                        CartItem(
                            query="",
                            product_name=text.strip()[:120],
                            product_url=self.page.url,
                            price=None,
                            quantity=1,
                        )
                    )
        except Exception:
            pass
        return items

    async def close(self) -> None:
        if self.browser is not None:
            try:
                self.browser.stop()
            except Exception:
                pass
            self.browser = None
            self.page = None
