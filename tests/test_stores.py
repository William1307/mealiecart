"""Store adapter registry."""

from __future__ import annotations

from backend.stores import get_adapter_class, list_stores
from backend.stores.base import StoreAdapter


def test_registry_exposes_both_stores():
    ids = {s["id"] for s in list_stores()}
    assert {"leclerc", "carrefour"} <= ids


def test_list_stores_shape():
    for store in list_stores():
        assert set(store) == {"id", "name", "url"}
        assert store["id"] and store["name"]


def test_get_adapter_class_returns_subclass():
    cls = get_adapter_class("leclerc")
    assert cls is not None
    assert issubclass(cls, StoreAdapter)
    assert cls.store_id == "leclerc"


def test_unknown_store_returns_none():
    assert get_adapter_class("amazon") is None
