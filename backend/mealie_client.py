"""Async wrapper around the Mealie REST API.

All calls use httpx.AsyncClient. The base URL and bearer token come from
``config.AppConfig``. Endpoints are documented inline with their full path so
they can be verified against a running Mealie instance.

Mealie API reference: https://docs.mealie.io/api/redoc/
"""

from __future__ import annotations

from typing import Any, Optional

import httpx


class MealieError(RuntimeError):
    """Raised when Mealie returns a non-success response."""


class MealieClient:
    def __init__(self, base_url: str, token: str, timeout: float = 30.0):
        # Mealie tokens may be stored with or without the "Bearer " prefix.
        token = token.strip()
        if token.lower().startswith("bearer "):
            token = token[7:]
        self.base_url = base_url.rstrip("/")
        self._token = token
        self._timeout = timeout

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self.base_url}{path}"
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.request(method, url, headers=self._headers(), **kwargs)
        if resp.status_code >= 400:
            raise MealieError(f"{method} {path} -> {resp.status_code}: {resp.text[:300]}")
        if resp.content:
            return resp.json()
        return None

    async def health(self) -> bool:
        """Lightweight connectivity check. GET /api/app/about (public)."""
        try:
            await self._request("GET", "/api/app/about")
            return True
        except Exception:
            return False

    async def get_recipes(self, limit: int = 100) -> list[dict]:
        """List recipes. GET /api/recipes?perPage={limit}."""
        data = await self._request("GET", "/api/recipes", params={"perPage": limit, "page": 1})
        # Mealie paginates: { "items": [...], ... }
        if isinstance(data, dict):
            return data.get("items", [])
        return data or []

    async def generate_mealplan(
        self, start_date: str, end_date: str, entry_type: str = "dinner"
    ) -> list[dict]:
        """Create random meal plan entries for a date range.

        POST /api/households/mealplans/random — Mealie picks a random recipe per call
        honoring the group's meal-plan rules. We call it once per day in the range.
        Dates are ISO ``YYYY-MM-DD`` strings.

        Returns the list of created meal-plan entries.
        """
        from datetime import date, timedelta

        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        entries: list[dict] = []
        day = start
        while day <= end:
            payload = {"date": day.isoformat(), "entryType": entry_type}
            entry = await self._request(
                "POST", "/api/households/mealplans/random", json=payload
            )
            if entry:
                entries.append(entry)
            day += timedelta(days=1)
        return entries

    async def get_mealplan(self, start_date: str, end_date: str) -> list[dict]:
        """Fetch meal-plan entries for a date range.

        GET /api/households/mealplans?start_date=&end_date=
        """
        data = await self._request(
            "GET",
            "/api/households/mealplans",
            params={"start_date": start_date, "end_date": end_date, "perPage": 100},
        )
        if isinstance(data, dict):
            return data.get("items", [])
        return data or []

    async def create_shopping_list(self, name: str = "MealieCart") -> dict:
        """Create a new shopping list. POST /api/households/shopping/lists."""
        return await self._request(
            "POST", "/api/households/shopping/lists", json={"name": name}
        )

    async def add_recipe_to_shopping_list(self, list_id: str, recipe_id: str) -> Any:
        """Add a recipe's ingredients to a shopping list.

        POST /api/households/shopping/lists/{list_id}/recipe/{recipe_id}
        """
        return await self._request(
            "POST",
            f"/api/households/shopping/lists/{list_id}/recipe/{recipe_id}",
        )

    async def get_shopping_list(self, list_id: str) -> dict:
        """Fetch a shopping list with its items.

        GET /api/households/shopping/lists/{list_id}
        """
        return await self._request("GET", f"/api/households/shopping/lists/{list_id}")

    async def build_shopping_list_from_recipes(
        self, recipe_ids: list[str], name: str = "MealieCart"
    ) -> dict:
        """Create a shopping list and populate it from the given recipes.

        Returns the fully-populated shopping list (with ``listItems``).
        """
        shopping_list = await self.create_shopping_list(name)
        list_id = shopping_list["id"]
        for recipe_id in recipe_ids:
            try:
                await self.add_recipe_to_shopping_list(list_id, recipe_id)
            except MealieError:
                # A recipe with no ingredients can 4xx — skip it, keep going.
                continue
        return await self.get_shopping_list(list_id)

    @staticmethod
    def normalize_items(shopping_list: dict) -> list[dict]:
        """Flatten Mealie shopping-list items to {id, name, quantity, unit, note}.

        Mealie item shape varies; food/unit may be nested objects or plain text.
        """
        items: list[dict] = []
        for raw in shopping_list.get("listItems", []) or []:
            food = raw.get("food") or {}
            unit = raw.get("unit") or {}
            name = (
                (food.get("name") if isinstance(food, dict) else None)
                or raw.get("display")
                or raw.get("note")
                or ""
            ).strip()
            unit_name = unit.get("name") if isinstance(unit, dict) else (unit or "")
            items.append(
                {
                    "id": raw.get("id"),
                    "name": name,
                    "quantity": raw.get("quantity", 1),
                    "unit": unit_name or "",
                    "note": raw.get("note", "") or "",
                }
            )
        return items
