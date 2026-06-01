"""E.Leclerc Drive store adapter (nodriver / undetected Chrome).

Selectors on leclercdrive.fr change frequently and the site is anti-bot
sensitive, so this adapter favors robust text-based lookups
(``page.find("text", best_match=True)``) over brittle CSS selectors, and runs
headed with polite randomized delays.

If a CAPTCHA / human-verification wall is detected, the adapter raises
``CaptchaRequired`` so the pipeline can pause and notify the user instead of
hammering the site.
"""

from __future__ import annotations

import asyncio
import random
from typing import Optional

import nodriver as uc

from .base import CaptchaRequired, CartItem, StoreAdapter

__all__ = ["LeclercAdapter", "CaptchaRequired"]


async def _polite_delay() -> None:
    await asyncio.sleep(random.uniform(1.5, 3.5))


class LeclercAdapter(StoreAdapter):
    store_id = "leclerc"
    store_name = "E.Leclerc Drive"
    store_url = "https://www.leclercdrive.fr"

    def __init__(self, config: dict):
        super().__init__(config)
        self.page = None
        # Allow store_url override from config (e.g. a specific relay/drive).
        if config.get("store_url"):
            self.store_url = config["store_url"]

    async def _start_browser(self) -> None:
        if self.browser is not None:
            return
        # headless MUST be False — anti-bot detection. user_data_dir persists the
        # session/cookies between runs.
        self.browser = await uc.start(
            headless=False,
            user_data_dir=str(self.session_dir),
            browser_args=self.browser_args(),
        )

    async def _detect_captcha(self) -> None:
        if self.page is None:
            return
        try:
            content = (await self.page.get_content()).lower()
        except Exception:
            return
        markers = ["captcha", "datadome", "vérifier que vous êtes", "verify you are human"]
        if any(marker in content for marker in markers):
            raise CaptchaRequired("Leclerc presented a verification challenge")

    async def login(self, email: str, password: str) -> bool:
        """Open the site and authenticate. Returns True on success.

        Session cookies persist via ``user_data_dir`` so subsequent runs often
        skip the form entirely.
        """
        await self._start_browser()
        self.page = await self.browser.get(self.store_url)
        await _polite_delay()
        await self._detect_captcha()

        # If already logged in (persisted session), the account menu is present.
        try:
            account = await self.page.find("Mon compte", best_match=True, timeout=5)
            if account:
                return True
        except Exception:
            pass

        # Open the login flow. Text-based, language-tolerant.
        try:
            connexion = await self.page.find("Connexion", best_match=True, timeout=10)
            await connexion.click()
            await _polite_delay()
        except Exception:
            # Some layouts land directly on a login form.
            pass

        await self._detect_captcha()

        try:
            email_field = await self.page.find("Adresse e-mail", best_match=True, timeout=10)
            await email_field.send_keys(email)
            await _polite_delay()

            pwd_field = await self.page.find("Mot de passe", best_match=True, timeout=10)
            await pwd_field.send_keys(password)
            await _polite_delay()

            submit = await self.page.find("Se connecter", best_match=True, timeout=10)
            await submit.click()
            await asyncio.sleep(random.uniform(3.0, 5.0))
        except Exception:
            return False

        await self._detect_captcha()
        return True

    async def search(self, query: str) -> list[dict]:
        """Search for a product. Returns a list of {name, url, price} dicts.

        Text-based search-box lookup; results are parsed leniently because the
        product-tile markup changes often.
        """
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

        await self._detect_captcha()

        results: list[dict] = []
        try:
            # Product tiles commonly carry an "Ajouter" button; collect their
            # surrounding name/price text. This is best-effort.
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
        """Add a specific product by id. Not used by the default pipeline path.

        Leclerc product ids appear in the product URL; we navigate there and
        click the add button. Returns True on success.
        """
        if self.page is None:
            return False
        try:
            await self.browser.get(f"{self.store_url}/produit/{product_id}")
            await _polite_delay()
            await self._detect_captcha()
            add_btn = await self.page.find("Ajouter au panier", best_match=True, timeout=10)
            for _ in range(max(1, quantity)):
                await add_btn.click()
                await _polite_delay()
            return True
        except Exception:
            return False

    async def add_first_result_to_cart(self, query: str) -> Optional[CartItem]:
        """Search and add the first matching product. Returns a CartItem or None."""
        if self.page is None:
            return None
        results = await self.search(query)
        if not results:
            return None
        try:
            add_btn = await self.page.find("Ajouter au panier", best_match=True, timeout=10)
            await add_btn.click()
            await _polite_delay()  # required polite delay between cart adds
        except Exception:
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
        """Navigate to the cart and return its contents (best-effort parse)."""
        if self.page is None:
            return []
        items: list[CartItem] = []
        try:
            await self.browser.get(f"{self.store_url}/mon-panier")
            await _polite_delay()
            await self._detect_captcha()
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
        """Close the browser. Session persists via user_data_dir."""
        if self.browser is not None:
            try:
                self.browser.stop()
            except Exception:
                pass
            self.browser = None
            self.page = None
