"""Framework-neutral service layer. The Streamlit dev UI and a future FastAPI app both call ONLY these functions."""
from __future__ import annotations
import os
from typing import Callable, Optional
from .cache import Cache
from .catalog import build_catalog
from .config import Budget
from .fetch import Fetcher
from .llm import GeminiExtractor
from .models import Catalog
from .pipeline import Ctx
from .retailers import RETAILERS
from .search import Tavily


def make_context(progress: Optional[Callable[[str], None]] = None, use_cache: bool = True, budget: Optional[Budget] = None, cache_path: Optional[str] = None) -> Ctx:
    cache, budget = Cache(cache_path, enabled=use_cache), budget or Budget()
    return Ctx(cache, budget, Fetcher(cache, budget),
               Tavily(cache, budget) if os.getenv("TAVILY_API_KEY") else None,
               GeminiExtractor(cache, budget) if os.getenv("GEMINI_API_KEY") else None,
               progress or (lambda m: None))


def research_catalog(zip_code: str, retailers=None, foods=None, progress=None, use_cache=True, budget=None, **kw) -> Catalog:
    return build_catalog(make_context(progress, use_cache, budget), zip_code, retailers, foods, **kw)


def list_retailers():
    return [{"key": r.key, "name": r.name, "kind": r.kind, "domains": list(r.domains), "note": r.note} for r in RETAILERS.values()]


def plan_from_catalog(cat: Catalog, *, budget, days, people, calories, protein, diet, avoid, organic, max_stores, priority, pantry,
                      prefs_text="", seasonings=None, generate_recipes=True, ctx=None, recipes=None, dynamic_foods=None):
    """Refuses to optimize unless the catalog gate passed AND every meal slot has >=2 recipes built from priced/owned foods.
    Uses the unchanged engine in strict_live mode (built-in demo recipes only if fully priceable)."""
    from engine import plan, RECIPES
    from .adapter import to_engine
    from .recipes import banned_for, generate, validate_recipes
    if not cat.gate.get("ok"):
        return {"ok": False, "message": "Catalog is insufficient for planning: " + "; ".join(cat.gate.get("reasons", [])), "catalog_gate": cat.gate}
    live_offers, live_stores, lookup = to_engine(cat)
    available = {o["food"] for o in live_offers} | set(pantry)
    if recipes is not None:                       # caller (agent) supplies already-validated recipes
        recipes = [r for r in recipes if set(r["ingredients"]) <= available]; note = "recipes supplied by planner"
    else:
        banned = banned_for(diet, avoid)
        recipes = validate_recipes(RECIPES, available, banned)
        note = "built-in recipes only"
        if generate_recipes:
            gen, note = generate(ctx or make_context(), available, diet, avoid, prefs_text, seasonings)
            recipes += gen
    short = [s for s in ("Breakfast", "Lunch", "Dinner") if sum(r["slot"] == s for r in recipes) < 2]
    if short:
        return {"ok": False, "message": f"Not enough recipes can be made from the priced catalog for: {', '.join(short)} ({note}).", "catalog_gate": cat.gate}
    r = plan(budget, days, people, calories, protein, diet, avoid, organic, max_stores, priority, pantry, cat.zip,
             live_offers=live_offers, live_stores=live_stores, extra_recipes=recipes, strict_live=True, dynamic_foods=dynamic_foods)
    if r.get("ok"):
        r["recipe_note"] = note
        r["sources"] = []
        for i in r["items"]:
            o = lookup.get((i["store"], i["food"], i["size"], round(i["cost"] / i["packs"], 2)))
            if o:
                d = o.to_dict()
                r["sources"].append({"store": i["store"], "food": i["food"], "packs": i["packs"], "size_g": i["size"], "cost": i["cost"],
                                     **{k: d[k] for k in ("product", "price", "size_text", "label", "retrieved_at", "source_url", "location_scope", "method")}})
    if r.get("ok"):
        from collections import Counter
        sc = Counter(x["location_scope"] for x in r["sources"])
        r["price_confidence"] = dict(sc)
        weak = sum(v for k, v in sc.items() if k not in ("chain-wide", "store-specific"))
        if weak:
            r["warnings"].append(f"{weak} of {len(r['sources'])} basket lines use published prices whose store/region is unconfirmed (shown per line); in-store prices may differ.")
    return r


def plan_from_prompt(zip_code, prefs_text, pantry_text="", *, budget=60.0, days=7, people=1, calories=1400, protein=100, max_stores=2,
                     priority="Balanced", retailers=None, progress=None, use_cache=True):
    """Prompt-centered flow: Gemini proposes meals/foods -> USDA nutrition -> real-price catalog -> gate -> unchanged optimizer.
    Always returns a dict: {"ok": bool, "stage": ..., "message"?: ..., "plan"?: ..., "proposal", "nutrition", "catalog", "notes"}."""
    from . import agent
    from .nutrition import Usda
    ctx = make_context(progress, use_cache, Budget(tavily_search=140, gemini=80, fetch=200))
    return agent.run(ctx, Usda(ctx.cache), zip_code, prefs_text, pantry_text, budget=budget, days=days, people=people, calories=calories,
                     protein=protein, max_stores=max_stores, priority=priority, retailers=retailers)
