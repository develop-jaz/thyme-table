"""FoodSpec: everything needed to research ONE food (any food, not just the demo's 24): how to search for it,
how to recognise it in a product name, and a sanity band for its price per kg."""
from __future__ import annotations
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional, Pattern

GENERIC_EXCLUDE_WORDS = ("sauce", "chips", "chip", "soup", "snack", "bar", "cookie", "cookies", "cake", "dressing", "dip", "juice", "candy", "syrup", "pizza", "burrito",
                         "bowl", "kit", "gift", "pet", "seasoning", "flavored", "sandwich", "pie", "cereal", "granola", "smoothie", "puree", "pouch", "puff", "puffs", "frozen meal", "ready to eat")
DEFAULT_BAND = (0.4, 150.0)


@dataclass(frozen=True)
class FoodSpec:
    name: str                       # canonical name used by the engine, recipes and offers
    query: str                      # retail search phrase
    include: Pattern
    exclude: Pattern
    kg_band: tuple = DEFAULT_BAND   # plausible $/kg; rejects mis-parsed sizes/prices, never supplies prices
    each_g: Optional[float] = None  # typical edible grams of one piece, for "N ct / each" sizes
    form: str = "raw"               # raw | dry | canned | cooked  (which USDA entry / product form the recipes assume)
    usda_query: str = ""
    builtin: bool = False


@lru_cache(maxsize=1)
def builtin_specs() -> dict:
    from .matching import FOOD_RULES
    return {n: FoodSpec(n, r["query"], r["include"], r["exclude"], r["kg"], None, "raw", "", True) for n, r in FOOD_RULES.items()}


def _terms_pattern(terms) -> Pattern:
    alts = "|".join(re.escape(t.strip()) for t in terms if t and t.strip())
    return re.compile(rf"\b(?:{alts})(?:s|es)?\b", re.I)


def make_spec(name: str, query: str = "", match_terms=None, exclude_terms=None, form: str = "raw", usda_query: str = "", each_g=None, kg_band=None) -> FoodSpec:
    """Dynamic spec from planner output. Generic prepared-food exclusions apply unless the food itself is such a word."""
    words = set(re.findall(r"[a-z]+", name.lower())) | {w for t in (match_terms or []) for w in re.findall(r"[a-z]+", t.lower())}
    generic = [w for w in GENERIC_EXCLUDE_WORDS if not (set(w.split()) & words)]
    extra = list(exclude_terms or [])
    if form in ("raw", "dry"):
        extra += ["canned", "cooked", "steamed", "ready", "precooked"] if form == "dry" else ["breaded", "cooked", "ready"]
    pats = [rf"\b{re.escape(w.strip())}(?:s|es)?\b" for w in generic + extra if w and w.strip()]      # whole words only: "bar" must not hide "barley"
    include = _terms_pattern(match_terms or [name])
    exclude = re.compile("|".join(pats), re.I) if pats else re.compile(r"(?!x)x")
    return FoodSpec(name, query or name, include, exclude, tuple(kg_band) if kg_band else DEFAULT_BAND, each_g, form, usda_query or name, False)


def match_in(specs: dict, product_name: str, hint: Optional[str] = None) -> Optional[str]:
    """Product name -> spec name. A hint (the food whose search found the page) is preferred; it must still pass its own rules.
    A product matching several unrelated foods with no winning hint is rejected as ambiguous."""
    def head_ok(sp):
        m = sp.include.search(product_name)
        return bool(m) and not re.search(r"\b(with|w/|and|in|&)\s+(\w+\s+){0,2}$", product_name[:m.start()].lower() + " ")
    hits = [n for n, sp in specs.items() if head_ok(sp) and not sp.exclude.search(product_name)]
    if not hits:
        return None
    if hint in hits:
        return hint
    return hits[0] if len(hits) == 1 else None
