"""Shared test fixtures.

DATA_DIR is redirected to a throwaway temp directory *before* any backend
module is imported, because ``config.py`` and ``database.py`` compute their
on-disk paths at import time. RUNNING_IN_DOCKER is cleared so store adapters
don't think they're in a container during tests.
"""

from __future__ import annotations

import os
import tempfile

# Must happen before the first `import backend.*` anywhere in the test session.
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="mealiecart-test-")
os.environ.pop("RUNNING_IN_DOCKER", None)

import pytest  # noqa: E402

from backend import config as config_module  # noqa: E402
from backend import database as db_module  # noqa: E402


@pytest.fixture
def fresh_config():
    """Reset the config singleton and on-disk file around a test."""
    config_module._config = None
    if config_module.CONFIG_PATH.exists():
        config_module.CONFIG_PATH.unlink()
    yield config_module
    config_module._config = None
    if config_module.CONFIG_PATH.exists():
        config_module.CONFIG_PATH.unlink()


@pytest.fixture
async def db_ready():
    """Ensure the SQLite schema exists for DB-backed tests."""
    await db_module.init_db()
    return db_module
