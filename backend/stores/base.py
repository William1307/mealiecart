"""Abstract base class for grocery store adapters.

Adding a new store: create ``stores/yourstore.py``, subclass ``StoreAdapter``,
implement every abstract method, then register it in ``stores/__init__.py``.
No other file needs to change.

All adapters drive nodriver (undetected Chrome via CDP). Rules:
- Always headed (``headless=False``) — headless is trivially fingerprinted.
- In Docker, pass ``--no-sandbox`` and ``--disable-dev-shm-usage``.
- Sleep ``random.uniform(1.5, 3.5)`` between every cart add.
- Persist the browser profile to ``data/sessions/{store_id}/`` for session reuse.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from ..config import DATA_DIR


class LoginRequired(RuntimeError):
    """Raised by an adapter when the store needs a human to interact with the
    browser — e.g. a CAPTCHA / verification wall or an expired session. On a
    screenless server this is the cue to open the noVNC viewer and log in.
    """


# Backwards-compatible alias: the CAPTCHA wall is the common trigger.
CaptchaRequired = LoginRequired


@dataclass
class CartItem:
    query: str            # search query used
    product_name: str     # product found on site
    product_url: str
    price: Optional[float]
    quantity: int


class StoreAdapter(ABC):
    """Abstract base class for all grocery store adapters."""

    store_id: str = ""        # e.g. "leclerc"
    store_name: str = ""      # e.g. "E.Leclerc Drive"
    store_url: str = ""       # e.g. "https://www.leclercdrive.fr"

    def __init__(self, config: dict):
        # ``config`` is the per-store dict from AppConfig.stores[store_id].
        self.config = config
        self.browser = None  # nodriver.Browser, set in login()

    @property
    def session_dir(self) -> Path:
        """Directory for this store's persisted Chrome profile / cookies."""
        path = DATA_DIR / "sessions" / (self.store_id or "default")
        path.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def browser_args() -> list[str]:
        """Chrome launch args. Adds Docker-safe flags automatically.

        ``--no-sandbox`` / ``--disable-dev-shm-usage`` are required when running
        as root inside a container; detected via the DATA_DIR being the Docker
        mount or the RUNNING_IN_DOCKER env flag.
        """
        args: list[str] = []
        in_docker = os.environ.get("RUNNING_IN_DOCKER") == "1" or Path("/.dockerenv").exists()
        if in_docker:
            args += ["--no-sandbox", "--disable-dev-shm-usage"]
        return args

    @abstractmethod
    async def login(self, email: str, password: str) -> bool:
        """Log into the store. Returns True on success."""
        ...

    @abstractmethod
    async def search(self, query: str) -> list[dict]:
        """Search for a product. Returns a list of result dicts."""
        ...

    @abstractmethod
    async def add_to_cart(self, product_id: str, quantity: int = 1) -> bool:
        """Add a specific product to cart by its store product ID."""
        ...

    @abstractmethod
    async def add_first_result_to_cart(self, query: str) -> Optional[CartItem]:
        """Convenience: search + add the first result. Returns a CartItem or None."""
        ...

    @abstractmethod
    async def get_cart_summary(self) -> list[CartItem]:
        """Return the current cart contents."""
        ...

    @abstractmethod
    async def close(self) -> None:
        """Close the browser session cleanly."""
        ...
