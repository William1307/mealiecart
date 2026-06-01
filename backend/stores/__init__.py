"""Store adapter registry.

Maps ``store_id`` -> adapter class. To add a store: implement a new adapter in
this package and add one line to ``REGISTRY`` below.
"""

from __future__ import annotations

from .base import CaptchaRequired, CartItem, LoginRequired, StoreAdapter
from .carrefour import CarrefourAdapter
from .leclerc import LeclercAdapter

REGISTRY: dict[str, type[StoreAdapter]] = {
    LeclercAdapter.store_id: LeclercAdapter,
    CarrefourAdapter.store_id: CarrefourAdapter,
}


def get_adapter_class(store_id: str) -> type[StoreAdapter] | None:
    return REGISTRY.get(store_id)


def list_stores() -> list[dict]:
    """Return [{id, name, url}] for every registered adapter (for /api/stores)."""
    return [
        {"id": cls.store_id, "name": cls.store_name, "url": cls.store_url}
        for cls in REGISTRY.values()
    ]


__all__ = [
    "REGISTRY",
    "StoreAdapter",
    "CartItem",
    "LoginRequired",
    "CaptchaRequired",
    "get_adapter_class",
    "list_stores",
]
