"""Shopping list router — read match results, override a query, toggle skip.

The shopping list with match results lives in the active pipeline's in-memory
state (``pipeline.state.items``). Edits here feed the review step (Step 4).
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..pipeline import pipeline

router = APIRouter(prefix="/api", tags=["shoppinglist"])


class ItemUpdate(BaseModel):
    search_query: Optional[str] = None
    skip: Optional[bool] = None


@router.get("/shoppinglist")
async def get_shoppinglist() -> dict:
    """Return the current match results plus summary counts."""
    items = pipeline.state.items
    return {
        "items": items,
        "total": len(items),
        "matched": sum(1 for i in items if i.get("in_cart")),
        "flagged": pipeline.state.flagged_count,
        "skipped": sum(1 for i in items if i.get("skip")),
        "status": pipeline.state.status,
    }


@router.put("/shoppinglist/{item_id}")
async def update_item(item_id: str, update: ItemUpdate) -> dict:
    """Override an item's search query and/or skip flag."""
    item = pipeline.update_item(item_id, search_query=update.search_query, skip=update.skip)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Item '{item_id}' not found")
    return item
