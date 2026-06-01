"""Meal plan router — read the current week's plan, trigger regeneration."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, HTTPException

from ..config import get_config
from ..mealie_client import MealieClient, MealieError

router = APIRouter(prefix="/api", tags=["mealplan"])


def _week_range() -> tuple[str, str]:
    today = date.today()
    return today.isoformat(), (today + timedelta(days=6)).isoformat()


@router.get("/mealplan")
async def get_mealplan() -> list[dict]:
    """Return this week's meal-plan entries from Mealie."""
    cfg = get_config()
    client = MealieClient(cfg.mealie_url, cfg.mealie_token)
    start, end = _week_range()
    try:
        return await client.get_mealplan(start, end)
    except MealieError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/mealplan/generate")
async def generate_mealplan() -> list[dict]:
    """Generate a new random 7-day meal plan in Mealie and return the entries."""
    cfg = get_config()
    client = MealieClient(cfg.mealie_url, cfg.mealie_token)
    start, end = _week_range()
    try:
        return await client.generate_mealplan(start, end)
    except MealieError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
