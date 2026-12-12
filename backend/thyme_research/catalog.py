"""Catalog-first research: stores -> candidate discovery -> validated offers -> sufficiency gate."""
from __future__ import annotations
from collections import Counter
from datetime import datetime, timezone
from .matching import FOOD_RULES
from .models import Catalog
from .pipeline import Candidate, Ctx, process_candidates
from .retailers import PRIORITY, RETAILERS, domains_for, retailer_for_url
from .search import TavilyError
from .stores import find_stores

MIN_OFFERS, MIN_FOODS = 15, 10
PROTEINS = {"Eggs", "Chicken", "Tofu", "Black beans", "Lentils", "Chickpeas", "Tuna", "Peanut butter", "Flavored yogurt"}
STAPLES = {"Oats", "Brown rice", "Pasta", "Bread", "Potato", "Corn tortillas"}
PRODUCE = {"Banana", "Broccoli", "Spinach", "Tomatoes", "Onion", "Apple", "Carrots", "Potato"}


def _discover(ctx, queries, domains, active, hint_for=None, per_key=2):
    cands, errors, seen = {}, Counter(), Counter()
    for q, hint in queries:
        try:
            recs, age = ctx.tavily.search(q, domains, 10)
        except TavilyError as e:
            errors[str(e)[:100]] += 1; continue
        for r in recs:
            ret = retailer_for_url(r["url"])
            if not ret or ret.key not in active or r["url"] in cands or seen[(ret.key, hint)] >= per_key:
                continue
            seen[(ret.key, hint)] += 1
            cands[r["url"]] = Candidate(r["url"], ret, r["title"], r["content"], age, hint)
    return list(cands.values()), errors


def _merge(offers, new):
    have = {(y.retailer, y.food, y.product, y.price) for y in offers}
    offers.extend(x for x in new if (x.retailer, x.food, x.product, x.price) not in have)


def resolve_specs(foods) -> dict:
    """foods: None (the 24 built-ins), names of built-ins, or FoodSpec objects (any food). -> {name: FoodSpec}"""
    from .foodspec import FoodSpec, builtin_specs
    b = builtin_specs()
    if foods is None:
        return dict(b)
    out = {}
    for f in foods:
        if isinstance(f, FoodSpec):
            out[f.name] = f
        elif f in b:
            out[f] = b[f]
    return out


def drop_price_outliers(offers, min_n=6, hi=5.0, lo=0.2):
    """Per food with enough offers, drop $/kg values wildly off the median (mis-parsed size or wrong product). -> (kept, n_dropped)"""
    import statistics
    by = {}
    for o in offers:
        by.setdefault(o.food, []).append(o.unit_price_per_kg)
    med = {f: statistics.median(v) for f, v in by.items() if len(v) >= min_n}
    kept = [o for o in offers if o.food not in med or lo * med[o.food] <= o.unit_price_per_kg <= hi * med[o.food]]
    return kept, len(offers) - len(kept)


def build_catalog(ctx: Ctx, zip_code: str, retailers=None, foods=None, stores=None, require_store=True, include_circulars=True, nutrition=None) -> Catalog:
    from .nyc import require_nyc_zip
    borough = require_nyc_zip(zip_code)
    retailers = [k for k in (retailers or PRIORITY) if k in RETAILERS]
    specs = resolve_specs(foods); foods = list(specs)
    notes = []
    if stores is None:
        ctx.progress(f"Locating stores near {zip_code}...")
        stores, notes, _ = find_stores(zip_code, retailers, ctx.cache, ctx.tavily)
    active = [k for k in retailers if (not require_store) or any(s.retailer == k for s in stores)]
    diag = {"borough": borough, "notes": notes, "active_retailers": active, "retailers_without_store": [k for k in retailers if k not in active], "foods_requested": len(foods)}
    offers, rdiag, errs = [], {}, Counter()

    def run(queries, label, domains=None, act=None):
        ctx.progress(label)
        cands, e = _discover(ctx, queries, domains or domains_for(active), act or active)
        errs.update(e)
        o, d = process_candidates(ctx, cands, set(foods), specs)
        _merge(offers, o)
        for k, v in d.items():
            rdiag.setdefault(k, Counter()).update(v)

    if active and ctx.tavily:
        run([(specs[f].query + " price", f) for f in foods], f"Searching {len(foods)} foods across {len(active)} retailers...")
        for k in active:
            missing = [f for f in foods if not any(o.retailer == k and o.food == f for o in offers)]
            if missing:
                run([(f"{RETAILERS[k].name} {specs[f].query} price", f) for f in missing[:8]], f"{RETAILERS[k].name}: {len(missing)} foods still unpriced...", list(RETAILERS[k].domains), [k])
        if include_circulars:
            qs = [(RETAILERS[k].circular_query, None) for k in active if RETAILERS[k].circular_query]
            if qs:
                run(qs, "Checking weekly circulars...")
    offers, n_out = drop_price_outliers(offers)
    diag.update(retailer_events={k: dict(v) for k, v in rdiag.items()}, discovery_errors=dict(errs), budget_used=dict(ctx.budget.used), price_outliers_dropped=n_out)
    cat = Catalog(zip_code, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), stores, offers, diag)
    cat.gate = assess(cat, foods, nutrition)
    return cat


def feasible_recipes(offers, recipes):
    have = {o.food for o in offers}
    return [r for r in recipes if set(r["ingredients"]) <= have]


def assess(cat: Catalog, foods=None, nutrition=None) -> dict:
    """Deterministic go/no-go on the CATALOG before any recipe selection or optimization.
    nutrition: {food: (kcal_per_100g, protein_per_100g)}. With it, food groups are judged by nutrient density (works for any food);
    without it, the built-in 24-food groups are used."""
    from engine import RECIPES
    foods = list(foods) if foods else list(FOOD_RULES)
    covered = {o.food for o in cat.offers}
    reasons = []
    if len(cat.offers) < MIN_OFFERS: reasons.append(f"only {len(cat.offers)} validated offers (need {MIN_OFFERS})")
    if len(covered) < MIN_FOODS: reasons.append(f"only {len(covered)} foods covered (need {MIN_FOODS})")
    if nutrition:
        prot = {f for f in covered if f in nutrition and nutrition[f][1] >= 8}
        dense = {f for f in covered if f in nutrition and nutrition[f][0] >= 250}
        light = {f for f in covered if f in nutrition and nutrition[f][0] <= 80}
        groups = (("protein sources", prot), ("energy-dense staples", dense), ("produce/light foods", light))
    else:
        groups = (("protein sources", covered & PROTEINS), ("staples", covered & STAPLES), ("produce", covered & PRODUCE))
    for label, grp in groups:
        if len(grp) < 2: reasons.append(f"only {len(grp)} {label} priced (need 2)")
    if not cat.stores: reasons.append("no stores located near ZIP")
    feas = feasible_recipes(cat.offers, RECIPES)
    return {"ok": not reasons, "reasons": reasons, "offers": len(cat.offers), "foods_covered": sorted(covered), "foods_missing": [f for f in foods if f not in covered],
            "builtin_recipes_fully_priceable_by_slot": dict(Counter(r["slot"] for r in feas)), "offers_by_retailer": dict(Counter(o.retailer for o in cat.offers))}


def revalidate_catalog(cat: Catalog, specs=None):
    """Re-apply current matching/location rules to an existing (e.g. cached or saved) catalog. -> dict of drop counts."""
    from collections import Counter as _C
    from .foodspec import match_in
    from .nyc import url_postal_ok
    specs = specs or resolve_specs(None)
    from .validate import scope_for
    drops, kept = _C(), []
    for o in cat.offers:
        if o.food in specs and match_in(specs, o.product, o.food) != o.food: drops["no-longer-matches-food"] += 1; continue
        if not url_postal_ok(o.source_url): drops["url-points-to-non-nyc-zip"] += 1; continue
        o.location_scope = scope_for(RETAILERS[o.retailer], o.source_url); kept.append(o)
    cat.offers = kept; cat.gate = assess(cat)
    return dict(drops)
