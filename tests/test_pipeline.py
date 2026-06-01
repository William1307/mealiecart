"""Pipeline state machine + an end-to-end run with all I/O faked.

The browser, Mealie, and Ollama are replaced with fakes so we can exercise the
real state transitions (RUNNING -> AWAITING_REVIEW -> RUNNING ->
AWAITING_CONFIRMATION) without any network or Chrome. The pipeline must always
stop at AWAITING_CONFIRMATION and never auto-confirm.
"""

from __future__ import annotations

import asyncio

import pytest

from backend import pipeline as pipeline_module
from backend.config import AppConfig
from backend.pipeline import Pipeline, PipelineBusy, PipelineState
from backend.stores.base import CartItem, LoginRequired


# --- pure state helpers -----------------------------------------------------

def test_flagged_count_ignores_skipped():
    st = PipelineState()
    st.items = [
        {"flagged": True, "skip": False},
        {"flagged": True, "skip": True},   # skipped -> not counted
        {"flagged": False, "skip": False},
    ]
    assert st.flagged_count == 1


def test_running_property_true_only_for_active_states():
    st = PipelineState()
    for status in ("RUNNING", "AWAITING_REVIEW", "AWAITING_CONFIRMATION"):
        st.status = status
        assert st.running is True
    for status in ("IDLE", "DONE", "ERROR", "CANCELLED"):
        st.status = status
        assert st.running is False


def test_update_item_query_clears_flag():
    p = Pipeline()
    p.state.items = [{"item_id": "x", "search_query": "old", "flagged": True, "skip": False}]
    updated = p.update_item("x", search_query="new")
    assert updated["search_query"] == "new"
    assert updated["flagged"] is False


def test_update_item_skip_clears_flag():
    p = Pipeline()
    p.state.items = [{"item_id": "y", "flagged": True, "skip": False}]
    updated = p.update_item("y", skip=True)
    assert updated["skip"] is True
    assert updated["flagged"] is False


def test_update_item_unknown_returns_none():
    assert Pipeline().update_item("nope") is None


def test_start_raises_when_already_running():
    p = Pipeline()
    p.state.status = "RUNNING"  # pretend a run is active
    with pytest.raises(PipelineBusy):
        p.start(AppConfig())


def test_continue_review_false_when_not_awaiting():
    p = Pipeline()
    p.state.status = "RUNNING"
    assert p.continue_review() is False


def test_cancel_false_when_idle():
    p = Pipeline()
    p.state.status = "IDLE"
    assert p.cancel() is False


# --- fakes for the end-to-end run -------------------------------------------

class FakeMealie:
    def __init__(self, *_args, **_kwargs):
        pass

    async def generate_mealplan(self, start, end, entry_type="dinner"):
        return [{"recipe": {"id": "r1", "name": "Soupe"}}]

    async def build_shopping_list_from_recipes(self, recipe_ids, name="MealieCart"):
        return {"listItems": [{"id": "i1", "name": "carottes"}]}

    @staticmethod
    def normalize_items(shopping_list):
        return [{"id": "i1", "name": "carottes", "quantity": 1, "unit": ""}]


class FakeAdapter:
    """Adapter whose search returns a product name we control, so the pipeline's
    confidence (ingredient vs. product name) is deterministic."""

    store_id = "fake"
    product_name = "carottes"  # matches the ingredient -> high confidence

    def __init__(self, config):
        self.config = config

    async def login(self, email, password):
        return True

    async def search(self, query):
        return [{"name": self.product_name, "url": "u", "price": 1.0}]

    async def add_first_result_to_cart(self, query):
        return CartItem(query=query, product_name=self.product_name, product_url="u", price=1.0, quantity=1)

    async def get_cart_summary(self):
        return [CartItem(query="q", product_name=self.product_name, product_url="u", price=1.0, quantity=1)]

    async def close(self):
        return None


def _install_fakes(monkeypatch, adapter_cls=FakeAdapter):
    """Patch the pipeline's collaborators. Ollama returns the ingredient name as
    the query; the (fake) store decides the product name that drives confidence."""
    monkeypatch.setattr(pipeline_module, "MealieClient", FakeMealie)
    monkeypatch.setattr(pipeline_module, "get_adapter_class", lambda store_id: adapter_cls)

    async def fake_match_all(items, ollama_url, model):
        return [
            {"item_id": "i1", "original": "carottes", "search_query": "carottes", "quantity": 1, "unit": ""}
        ]

    monkeypatch.setattr(pipeline_module, "match_all", fake_match_all)


class LowConfidenceAdapter(FakeAdapter):
    product_name = "litière pour chat"  # unrelated -> low confidence -> flagged


async def _wait_for_status(p, status, timeout=5.0):
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        if p.state.status == status:
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"status never reached {status} (stuck at {p.state.status})")


async def test_full_run_high_confidence_reaches_awaiting_confirmation(monkeypatch, db_ready):
    _install_fakes(monkeypatch)  # product name == ingredient -> confidence 1.0, no flag
    p = Pipeline()
    cfg = AppConfig()  # threshold 0.80, leclerc active

    p.start(cfg)
    await asyncio.wait_for(p.state._task, timeout=5)

    # Always stops awaiting human confirmation — never DONE/auto-confirmed.
    assert p.state.status == "AWAITING_CONFIRMATION"
    assert p.state.cart  # cart was populated
    item = p.state.items[0]
    assert item["in_cart"] is True
    assert item["confidence"] == 1.0
    assert item["flagged"] is False
    assert item["product_name"] == "carottes"


async def test_low_confidence_match_pauses_for_review_then_resumes(monkeypatch, db_ready):
    _install_fakes(monkeypatch, adapter_cls=LowConfidenceAdapter)  # unrelated product -> flagged
    p = Pipeline()

    p.start(AppConfig())
    await _wait_for_status(p, "AWAITING_REVIEW")
    assert p.state.flagged_count == 1
    assert p.state.items[0]["confidence"] < 0.80  # scored against the product name

    # Human resumes the run.
    assert p.continue_review() is True
    await asyncio.wait_for(p.state._task, timeout=5)
    assert p.state.status == "AWAITING_CONFIRMATION"


async def test_login_required_ends_error_with_hint(monkeypatch, db_ready):
    class CaptchaAdapter(FakeAdapter):
        async def login(self, email, password):
            raise LoginRequired("Leclerc presented a verification challenge")

    _install_fakes(monkeypatch, adapter_cls=CaptchaAdapter)
    p = Pipeline()

    p.start(AppConfig())
    await asyncio.wait_for(p.state._task, timeout=5)

    assert p.state.status == "ERROR"
    assert "verification challenge" in p.state.error


async def test_cancel_during_review_ends_cancelled(monkeypatch, db_ready):
    _install_fakes(monkeypatch, adapter_cls=LowConfidenceAdapter)
    p = Pipeline()

    p.start(AppConfig())
    await _wait_for_status(p, "AWAITING_REVIEW")

    assert p.cancel() is True
    await asyncio.wait_for(p.state._task, timeout=5)
    assert p.state.status == "CANCELLED"
