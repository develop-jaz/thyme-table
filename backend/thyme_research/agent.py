"""Request-driven pipeline (framework-neutral):
  free-text request -> Gemini proposal (foods + recipes) -> deterministic validation -> USDA nutrition -> real-price catalog
  -> catalog gate -> recipes restricted to PRICED foods -> unchanged optimizer. Every stage reports; any failed stage stops
  with a reason. Nothing is ever substituted when data is missing."""
from __future__ import annotations
from collections import Counter
from . import planner
from .catalog import build_catalog
from .nutrition import Usda, UsdaError
from .service import plan_from_catalog

MIN_RECIPES_PER_SLOT = 3


def _fail(stage, message, **kw): return {"ok": False, "stage": stage, "message": message, **kw}


def resolve_nutrition(proposal, usda: Usda):
    """-> (nutrition {food: (kcal, protein)}, sources {food: dict}, missing [food]). Built-ins use the engine table; others USDA."""
    from engine import FOODS
    nut, src, missing = {}, {}, []
    for name, spec in proposal.specs.items():
        if spec.builtin and name in FOODS:
            nut[name] = (FOODS[name][0], FOODS[name][1]); src[name] = {"source": "engine-table", "description": "built-in demo table"}; continue
        n = usda.lookup(name, spec.usda_query or name)
        if n is None:
            missing.append(name); continue
        nut[name] = (n.kcal, n.protein); src[name] = {"source": "usda-fdc", "fdc_id": n.fdc_id, "description": n.description, "data_type": n.data_type, "kcal_per_100g": n.kcal, "protein_per_100g": n.protein}
    return nut, src, missing


def run(ctx, usda: Usda, zip_code: str, prefs: str, pantry_text: str, *, budget=60.0, days=7, people=1, calories=1400, protein=100, max_stores=2, priority="Balanced", retailers=None) -> dict:
    notes = []
    # 1. Gemini proposes
    ctx.progress("Gemini is planning meals and the ingredients to research...")
    try:
        prop = planner.propose(ctx, prefs, pantry_text, days, people, budget)
    except RuntimeError as e:
        return _fail("planner", str(e))
    if not prop.recipes or not prop.specs:
        return _fail("planner", "Gemini returned no usable recipes after validation.", drops=prop.dropped)
    # 2. nutrition (USDA)
    ctx.progress(f"Looking up nutrition for {len(prop.specs)} foods (USDA FoodData Central)...")
    try:
        nut, nsrc, missing = resolve_nutrition(prop, usda)
    except UsdaError as e:
        return _fail("nutrition", str(e))
    if missing:
        notes.append("No USDA nutrition match, so these foods were dropped (not guessed): " + ", ".join(missing))
    miss = set(missing)
    recipes = [r for r in prop.recipes if not (set(r["ingredients"]) & miss)]
    used = {f for r in recipes for f in r["ingredients"]}
    specs = {n: s for n, s in prop.specs.items() if n in nut and n in used}
    if len({r["slot"] for r in recipes}) < 3:
        return _fail("nutrition", "After dropping foods without nutrition data, a meal slot has no recipes.", notes=notes, missing=missing)
    # 3. real-price catalog for exactly the foods the recipes need
    cat = build_catalog(ctx, zip_code, retailers, foods=list(specs.values()), nutrition=nut)
    base = {"proposal": {"diet": prop.diet, "avoid": prop.avoid, "organic": prop.organic, "pantry": prop.pantry, "seasonings": prop.seasonings, "unresolved": prop.unresolved,
                         "liked": prop.liked, "foods": sorted(specs), "recipes_proposed": len(prop.recipes), "dropped": prop.dropped},
            "nutrition": {f: nsrc[f] for f in specs}, "catalog": cat.to_dict(), "notes": notes}
    # 4. gate
    if not cat.gate["ok"]:
        return _fail("catalog", "Not enough verified grocery data to plan: " + "; ".join(cat.gate["reasons"]) + ". Optimization was NOT attempted and no substitute prices were used.", **base)
    # 5. recipes limited to priced/owned foods; regenerate catalog-first if too few
    available = {o.food for o in cat.offers} | set(prop.pantry)
    feasible = [r for r in recipes if set(r["ingredients"]) <= available]
    per_slot = Counter(r["slot"] for r in feasible)
    if min(per_slot.get(s, 0) for s in planner.SLOTS) < MIN_RECIPES_PER_SLOT:
        ctx.progress("Too few recipes use only priced foods; asking Gemini for recipes from the priced catalog...")
        more, note = planner.regenerate_recipes(ctx, sorted(f for f in available if f in nut), prop.diet, prop.avoid, prefs, prop.seasonings, nut)
        notes.append(note)
        more = [r for r in more if set(r["ingredients"]) <= available and not (set(r["ingredients"]) & miss)]
        feasible += more
        per_slot = Counter(r["slot"] for r in feasible)
    base["recipes_priceable_by_slot"] = dict(per_slot)
    # 6. unchanged optimizer
    dyn = {f: (nut[f][0], nut[f][1], 0, 0, any(o.organic for o in cat.offers if o.food == f)) for f in available if f in nut and not (specs.get(f) and specs[f].builtin)}
    eng_avoid = [f for f in set(nut) if planner.matches_avoid(f, prop.avoid) or planner.violates_diet(f, prop.diet)]
    ctx.progress("Optimizing basket...")
    def solve(rs):
        return plan_from_catalog(cat, budget=budget, days=days, people=people, calories=calories, protein=protein, diet=("Omnivore" if prop.diet == "Pescatarian" else prop.diet),
                                 avoid=eng_avoid, organic=prop.organic, max_stores=max_stores, priority=priority, pantry={k: v for k, v in prop.pantry.items() if k in nut},
                                 generate_recipes=False, recipes=rs, dynamic_foods=dyn)
    liked_pool, assigned, lnotes = planner.apply_likes(feasible, prop.liked, available)
    notes.extend(lnotes); base["notes"] = notes
    r = solve(liked_pool) if assigned else solve(feasible)
    if assigned and r.get("ok"):
        base["preferences_applied"] = assigned
    elif assigned:
        notes.append("Your liked foods (" + ", ".join(assigned.values()) + ") could not be fitted within the budget/nutrition limits, so the plan was built without them.")
        r = solve(feasible)
    if not r.get("ok"):
        return _fail("optimizer", r.get("message", "no feasible plan"), **base)
    return {"ok": True, "stage": "done", **base, "plan": r}
