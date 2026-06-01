"""Ingredient -> store search query (Ollama) + match confidence (rapidfuzz).

Two distinct concerns live here:

1. ``match_ingredient`` / ``match_all`` ask Ollama for a *clean* French search
   query for an ingredient. No confidence is produced at this stage — a query is
   not a product, so scoring it against the ingredient is meaningless.

2. ``confidence_score`` is the spec's match-confidence proxy:
   ``fuzz.token_sort_ratio(ingredient_name, matched_product_name) / 100``.
   It is computed by the pipeline *after* the store returns a real product name
   for the query (see ``pipeline.py`` step "search & score"). Items below the
   configured threshold are flagged for user review.
"""

from __future__ import annotations

import httpx
from rapidfuzz import fuzz, utils

# Ask for a bare search term: no quantities, units, brands, or filler. The old
# "3-5 words" phrasing made the model pad queries ("carottes rapides ou non",
# "... 20cl litière"), which both polluted the search and wrecked confidence.
PROMPT_TEMPLATE = (
    "You convert a recipe ingredient into a search term for a French online "
    "supermarket (Drive). Reply with ONLY the search term, nothing else.\n"
    "Rules: keep it to the core product (1-3 words); drop quantities, units, "
    "preparation words and adjectives; do NOT invent flavours, origins or brands; "
    "if unsure, return the ingredient unchanged.\n"
    "Examples:\n"
    "  '500 g carottes' -> carottes\n"
    "  '1 oignon jaune émincé' -> oignon jaune\n"
    "  '200 g de poulet' -> poulet\n"
    "  '1 L lait demi-écrémé' -> lait demi-écrémé\n"
    "Ingredient: {name}\n"
    "Search term:"
)


def confidence_score(ingredient_name: str, product_name: str) -> float:
    """Match-confidence proxy in [0.0, 1.0]: ingredient vs. matched product name.

    Uses rapidfuzz's default processor (lowercase + strip punctuation) so case
    and accents/hyphens don't penalise an otherwise-perfect match
    ("Lait demi-écrémé" vs "lait demi-écrémé" -> 1.0).
    """
    if not ingredient_name or not product_name:
        return 0.0
    score = fuzz.token_sort_ratio(
        ingredient_name, product_name, processor=utils.default_process
    )
    return round(score / 100.0, 3)


# Back-compat alias for the old private helper name.
_confidence = confidence_score


async def match_ingredient(
    item: dict, ollama_url: str, model: str, timeout: float = 60.0
) -> dict:
    """Ask Ollama for a search query for one normalized shopping item.

    ``item`` is {name, quantity, unit, note, id}. Returns
    {item_id, original, quantity, unit, search_query}. On any failure the query
    falls back to the raw ingredient name. Confidence is intentionally NOT set
    here — it is computed later against the store's product name.
    """
    name = (item.get("name") or "").strip()
    prompt = PROMPT_TEMPLATE.format(name=name)

    search_query = name  # safe fallback
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(
                f"{ollama_url.rstrip('/')}/api/generate",
                json={"model": model, "prompt": prompt, "stream": False},
            )
            resp.raise_for_status()
            data = resp.json()
            text = (data.get("response") or "").strip()
            # First non-empty line, stripped of surrounding quotes/punctuation.
            text = text.splitlines()[0].strip().strip('"').strip("'").strip() if text else ""
            if text:
                search_query = text
    except Exception:
        # Network / format error -> keep the raw ingredient name as the query.
        pass

    return {
        "item_id": item.get("id"),
        "original": name,
        "quantity": item.get("quantity") or "",
        "unit": item.get("unit") or "",
        "search_query": search_query,
    }


async def match_all(items: list[dict], ollama_url: str, model: str) -> list[dict]:
    """Generate a search query for each item sequentially (keeps Ollama load sane)."""
    results: list[dict] = []
    for item in items:
        results.append(await match_ingredient(item, ollama_url, model))
    return results
