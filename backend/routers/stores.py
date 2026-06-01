"""Stores router — list registered store adapters."""

from __future__ import annotations

from fastapi import APIRouter

from ..stores import list_stores

router = APIRouter(prefix="/api", tags=["stores"])


@router.get("/stores")
async def get_stores() -> list[dict]:
    """Return [{id, name, url}] for every registered adapter."""
    return list_stores()
