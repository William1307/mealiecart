"""Pipeline orchestrator.

Runs the weekly flow end-to-end, emitting timestamped log events over the
WebSocket and persisting them to SQLite. Only one run may be active at a time
(see ``Pipeline.start`` -> raises ``PipelineBusy``).

State machine:
    RUNNING -> AWAITING_REVIEW (optional) -> RUNNING -> AWAITING_CONFIRMATION -> DONE
                                                                              -> ERROR
                                                                              -> CANCELLED

Pause/resume for the review step uses an ``asyncio.Event`` — never threads or
signals. The pipeline always stops at AWAITING_CONFIRMATION; it never confirms
the order.
"""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Optional

import apprise

from . import database as db
from .config import AppConfig, get_config
from .mealie_client import MealieClient
from .ollama_matcher import confidence_score, match_all
from .stores import LoginRequired, get_adapter_class
from .websocket_manager import manager


class PipelineBusy(RuntimeError):
    """Raised when a run is requested while one is already active."""


class PipelineState:
    """In-memory state for the (single) active or most recent run."""

    def __init__(self) -> None:
        self.status: str = "IDLE"
        self.run_id: Optional[int] = None
        self.store_id: Optional[str] = None
        self.recipes: list[str] = []
        # Match results: list of {item_id, original, search_query, confidence,
        #   quantity, unit, skip, in_cart}.
        self.items: list[dict] = []
        self.cart: list[dict] = []
        self.error: Optional[str] = None
        self._review_event = asyncio.Event()
        self._cancelled = False
        self._task: Optional[asyncio.Task] = None

    @property
    def running(self) -> bool:
        return self.status in {"RUNNING", "AWAITING_REVIEW", "AWAITING_CONFIRMATION"}

    @property
    def flagged_count(self) -> int:
        return sum(1 for i in self.items if i.get("flagged") and not i.get("skip"))

    def snapshot(self) -> dict:
        return {
            "status": self.status,
            "run_id": self.run_id,
            "store_id": self.store_id,
            "recipes": self.recipes,
            "items": self.items,
            "cart": self.cart,
            "error": self.error,
            "flagged": self.flagged_count,
        }


class Pipeline:
    def __init__(self) -> None:
        self.state = PipelineState()

    # --- logging helpers ---
    async def _log(self, level: str, message: str) -> None:
        line = await manager.broadcast_log(level, message)
        if self.state.run_id is not None:
            await db.add_log(self.state.run_id, level, message, line["timestamp"])

    async def _set_status(self, status: str, **run_fields) -> None:
        self.state.status = status
        if self.state.run_id is not None:
            await db.update_run(self.state.run_id, status=status, **run_fields)

    # --- control ---
    def start(self, config: Optional[AppConfig] = None) -> int:
        """Kick off a run in the background. Returns the run id.

        Raises PipelineBusy (mapped to HTTP 409 by the router) if already active.
        """
        if self.state.running:
            raise PipelineBusy("A pipeline run is already in progress")
        config = config or get_config()
        # Fresh state for this run.
        self.state = PipelineState()
        self.state.store_id = config.active_store
        self.state.status = "RUNNING"
        self.state._task = asyncio.create_task(self._run(config))
        return id(self.state._task)

    def continue_review(self) -> bool:
        """Resume a run paused at AWAITING_REVIEW. Returns True if it was waiting."""
        if self.state.status == "AWAITING_REVIEW":
            self.state._review_event.set()
            return True
        return False

    def cancel(self) -> bool:
        """Request cancellation of the active run."""
        if not self.state.running:
            return False
        self.state._cancelled = True
        # Unblock the review wait so the run can observe the cancel.
        self.state._review_event.set()
        return True

    def update_item(self, item_id, search_query: Optional[str] = None, skip: Optional[bool] = None) -> Optional[dict]:
        """Override an item's search query and/or skip flag (from the review UI)."""
        for item in self.state.items:
            if str(item.get("item_id")) == str(item_id):
                if search_query is not None:
                    item["search_query"] = search_query
                    # A manual override is treated as resolved (no longer flagged).
                    item["flagged"] = False
                if skip is not None:
                    item["skip"] = skip
                    if skip:
                        item["flagged"] = False
                return item
        return None

    # --- main flow ---
    async def _run(self, config: AppConfig) -> None:
        run_id = await db.create_run(config.active_store, status="RUNNING")
        self.state.run_id = run_id
        adapter = None
        try:
            await self._log("INFO", "Pipeline started")

            # Step 1 — Generate meal plan
            mealie = MealieClient(config.mealie_url, config.mealie_token)
            today = date.today()
            end = today + timedelta(days=6)
            await self._log("INFO", f"Step 1: generating meal plan {today} → {end}")
            entries = await mealie.generate_mealplan(today.isoformat(), end.isoformat())
            recipe_ids: list[str] = []
            recipe_names: list[str] = []
            for entry in entries:
                recipe = entry.get("recipe") or {}
                if recipe.get("id"):
                    recipe_ids.append(recipe["id"])
                    recipe_names.append(recipe.get("name", "?"))
            self.state.recipes = recipe_names
            await db.update_run(run_id, recipes=recipe_names)
            await self._log("OK", f"Meal plan: {len(recipe_names)} recipes")
            self._check_cancel()

            # Step 2 — Generate shopping list
            await self._log("INFO", "Step 2: building shopping list from recipes")
            shopping_list = await mealie.build_shopping_list_from_recipes(recipe_ids)
            items = MealieClient.normalize_items(shopping_list)
            await db.update_run(run_id, item_count=len(items))
            await self._log("OK", f"Shopping list: {len(items)} items")
            self._check_cancel()

            # Step 3 — Ask Ollama for a clean search query per ingredient.
            # No confidence here: a query is not a product. Scoring happens in
            # Step 5 against the real product name the store returns.
            await self._log("INFO", f"Step 3: building search queries via Ollama ({config.ollama_model})")
            matches = await match_all(items, config.ollama_url, config.ollama_model)
            for match in matches:
                match["skip"] = False
                match["in_cart"] = False
                match["flagged"] = False
                match["confidence"] = None
                match["product_name"] = None
                match["product_url"] = None
                match["price"] = None
            self.state.items = matches
            await self._log("OK", f"Generated {len(matches)} search queries")
            self._check_cancel()

            # Step 4 — Browser login. Done before search/score because matching
            # an ingredient to a real product requires the live store.
            await self._log("INFO", f"Step 4: logging into {config.active_store}")
            adapter_cls = get_adapter_class(config.active_store)
            if adapter_cls is None:
                raise RuntimeError(f"No adapter registered for store '{config.active_store}'")
            store_cfg = config.stores.get(config.active_store)
            store_dict = store_cfg.model_dump() if store_cfg else {}
            adapter = adapter_cls(store_dict)

            logged_in = await adapter.login(store_dict.get("email", ""), store_dict.get("password", ""))
            if not logged_in:
                raise RuntimeError("Store login failed")
            await self._log("OK", "Logged in")

            # Step 5 — Search & score: confidence = ingredient vs. product name.
            await self._log("INFO", "Step 5: searching the store and scoring matches")
            threshold = config.matching.confidence_threshold
            for item in self.state.items:
                self._check_cancel()
                query = item["search_query"]
                await self._log("INFO", f"Searching: {query}")
                results = await adapter.search(query)
                if results:
                    product = results[0]
                    item["product_name"] = product.get("name")
                    item["product_url"] = product.get("url")
                    item["price"] = product.get("price")
                    item["confidence"] = confidence_score(item["original"], item["product_name"] or "")
                else:
                    item["confidence"] = 0.0
                    await self._log("WARN", f"No product found for: {query}")
                item["flagged"] = (
                    config.matching.review_below_threshold
                    and (item["confidence"] or 0.0) < threshold
                )
                if item["flagged"]:
                    await self._log(
                        "WARN",
                        f"Low confidence ({item['confidence']:.2f}) for "
                        f"'{item['original']}' → '{item['product_name']}'",
                    )
            flagged = self.state.flagged_count
            await self._log("OK", f"Scored {len(self.state.items)} items, {flagged} flagged for review")
            self._check_cancel()

            # Step 6 — Wait for user review (if any matches are low-confidence).
            if flagged > 0:
                await self._log("INFO", "Step 6: awaiting review of flagged items")
                self.state._review_event.clear()
                await self._set_status("AWAITING_REVIEW")
                await self.state._review_event.wait()
                self._check_cancel()
                self.state.status = "RUNNING"
                await self._set_status("RUNNING")
                await self._log("OK", "Review complete, resuming")
            else:
                await self._log("INFO", "Step 6: no items flagged, skipping review")

            # Step 7 — Add approved (non-skipped) items to the cart.
            await self._log("INFO", "Step 7: adding approved items to cart")
            to_add = [i for i in self.state.items if not i.get("skip")]
            added = 0
            for item in to_add:
                self._check_cancel()
                query = item["search_query"]
                cart_item = await adapter.add_first_result_to_cart(query)
                if cart_item:
                    item["in_cart"] = True
                    item["product_name"] = cart_item.product_name or item.get("product_name")
                    item["product_url"] = cart_item.product_url or item.get("product_url")
                    if cart_item.price is not None:
                        item["price"] = cart_item.price
                    added += 1
                    await self._log("OK", f"Added: {cart_item.product_name}")
                else:
                    await self._log("WARN", f"No result added for: {query}")
                # add_first_result_to_cart already includes a polite delay.

            await self._log("INFO", "Reading cart summary…")
            cart = await adapter.get_cart_summary()
            self.state.cart = [
                {
                    "product_name": c.product_name,
                    "product_url": c.product_url,
                    "price": c.price,
                    "quantity": c.quantity,
                }
                for c in cart
            ]
            skipped = sum(1 for i in self.state.items if i.get("skip"))
            await db.update_run(run_id, matched=added, skipped=skipped)
            await self._log("OK", f"Cart filled: {added} added, {skipped} skipped")

            # Step 8 — Notify user; stop at AWAITING_CONFIRMATION (never auto-confirm)
            await self._set_status("AWAITING_CONFIRMATION")
            await self._log(
                "OK",
                f"Step 8: cart ready with {added} items. Awaiting your confirmation "
                "on the store website.",
            )
            self._notify(config, f"MealieCart: cart ready with {added} items. Review and confirm.")

        except asyncio.CancelledError:
            await self._set_status("CANCELLED")
            await self._log("WARN", "Pipeline cancelled")
            raise
        except _Cancelled:
            await self._set_status("CANCELLED")
            await self._log("WARN", "Pipeline cancelled by user")
        except LoginRequired as exc:
            # Store needs a human at the browser (CAPTCHA / expired session).
            self.state.error = str(exc)
            await self._set_status("ERROR")
            await self._log(
                "ERROR",
                f"{exc} — open the browser viewer (noVNC, default "
                "http://<host>:6080/vnc.html) to log in / solve it, then run again.",
            )
            self._notify(
                config,
                "MealieCart: store login needs your attention (CAPTCHA / login). "
                "Open the noVNC viewer to continue.",
            )
        except Exception as exc:  # noqa: BLE001
            self.state.error = str(exc)
            await self._set_status("ERROR")
            await self._log("ERROR", f"Pipeline failed: {exc}")
        finally:
            if adapter is not None:
                try:
                    await adapter.close()
                except Exception:
                    pass

    def _check_cancel(self) -> None:
        if self.state._cancelled:
            raise _Cancelled()

    def _notify(self, config: AppConfig, message: str) -> None:
        if not config.notification_url:
            return
        try:
            ap = apprise.Apprise()
            ap.add(config.notification_url)
            ap.notify(title="MealieCart", body=message)
        except Exception:
            pass


class _Cancelled(Exception):
    """Internal signal for cooperative cancellation between steps."""


# Shared singleton.
pipeline = Pipeline()
