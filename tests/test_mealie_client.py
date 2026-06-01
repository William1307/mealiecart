"""MealieClient token handling + shopping-list normalization (no network)."""

from __future__ import annotations

import httpx
import respx

from backend.mealie_client import MealieClient

MEALIE = "http://mealie.test:9000"


def test_token_bearer_prefix_is_stripped():
    client = MealieClient(MEALIE, "Bearer abc123")
    assert client._token == "abc123"
    assert client._headers()["Authorization"] == "Bearer abc123"


def test_token_plain_is_kept():
    client = MealieClient(MEALIE, "abc123")
    assert client._token == "abc123"


def test_no_token_means_no_auth_header():
    client = MealieClient(MEALIE, "")
    assert "Authorization" not in client._headers()


def test_base_url_trailing_slash_trimmed():
    assert MealieClient("http://x/", "t").base_url == "http://x"


def test_normalize_items_nested_food_and_unit():
    raw = {
        "listItems": [
            {"id": "a", "food": {"name": "Carottes"}, "unit": {"name": "g"}, "quantity": 500},
        ]
    }
    items = MealieClient.normalize_items(raw)
    assert items == [
        {"id": "a", "name": "Carottes", "quantity": 500, "unit": "g", "note": ""}
    ]


def test_normalize_items_falls_back_to_display_then_note():
    raw = {
        "listItems": [
            {"id": "b", "display": "2 tomates", "quantity": 2},
            {"id": "c", "note": "sel", "quantity": 1},
        ]
    }
    items = MealieClient.normalize_items(raw)
    assert items[0]["name"] == "2 tomates"
    assert items[1]["name"] == "sel"


def test_normalize_items_empty_list():
    assert MealieClient.normalize_items({}) == []
    assert MealieClient.normalize_items({"listItems": None}) == []


@respx.mock
async def test_health_true_on_200():
    respx.get(f"{MEALIE}/api/app/about").mock(return_value=httpx.Response(200, json={}))
    assert await MealieClient(MEALIE, "t").health() is True


@respx.mock
async def test_health_false_on_error():
    respx.get(f"{MEALIE}/api/app/about").mock(return_value=httpx.Response(500))
    assert await MealieClient(MEALIE, "t").health() is False
