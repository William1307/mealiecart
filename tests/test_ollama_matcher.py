"""Search-query generation (Ollama) + match confidence (rapidfuzz)."""

from __future__ import annotations

import httpx
import respx

from backend.ollama_matcher import confidence_score, match_all, match_ingredient

OLLAMA = "http://ollama.test:11434"


# --- confidence_score: ingredient vs. matched PRODUCT name ------------------

def test_confidence_identical_is_one():
    assert confidence_score("carottes", "carottes") == 1.0


def test_confidence_empty_inputs_are_zero():
    assert confidence_score("", "carottes") == 0.0
    assert confidence_score("carottes", "") == 0.0


def test_confidence_close_product_scores_high():
    # A realistic store product name for the ingredient should score well.
    assert confidence_score("lait demi-écrémé", "Lait demi-écrémé") >= 0.80


def test_confidence_unrelated_product_scores_low():
    assert confidence_score("carottes", "litière pour chat") < 0.50


# --- match_ingredient: returns a query, never a confidence ------------------

@respx.mock
async def test_match_returns_clean_query_no_confidence():
    respx.post(f"{OLLAMA}/api/generate").mock(
        return_value=httpx.Response(200, json={"response": "carottes"})
    )
    result = await match_ingredient(
        {"id": 1, "name": "carottes", "quantity": "500", "unit": "g"}, OLLAMA, "m"
    )
    assert result["search_query"] == "carottes"
    assert result["item_id"] == 1
    assert result["original"] == "carottes"
    assert "confidence" not in result  # scoring is deferred to the store step


@respx.mock
async def test_match_takes_first_line_and_strips_quotes():
    respx.post(f"{OLLAMA}/api/generate").mock(
        return_value=httpx.Response(200, json={"response": '"lait demi-écrémé"\nblah'})
    )
    result = await match_ingredient({"id": 2, "name": "lait"}, OLLAMA, "m")
    assert result["search_query"] == "lait demi-écrémé"


@respx.mock
async def test_match_network_error_falls_back_to_ingredient_name():
    respx.post(f"{OLLAMA}/api/generate").mock(return_value=httpx.Response(500))
    result = await match_ingredient({"id": 3, "name": "beurre doux"}, OLLAMA, "m")
    assert result["search_query"] == "beurre doux"


@respx.mock
async def test_match_all_processes_every_item():
    respx.post(f"{OLLAMA}/api/generate").mock(
        return_value=httpx.Response(200, json={"response": "oeufs"})
    )
    results = await match_all([{"id": 1, "name": "oeufs"}, {"id": 2, "name": "oeufs"}], OLLAMA, "m")
    assert [r["item_id"] for r in results] == [1, 2]
