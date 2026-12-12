"""Catalog -> arguments for the UNCHANGED engine.plan(). Only real catalog rows are passed; nothing is filled in."""
from __future__ import annotations
from collections import defaultdict

KM_TO_MI = 0.621371


def to_engine(cat, per_group: int = 3):
    have = {o.retailer for o in cat.offers}
    live_stores, name_of = {}, {}
    for s in cat.stores:
        if s.retailer not in have:
            continue
        name = s.name if s.kind == "delivery" else f"{s.name} · {s.address.split(',')[0]}" if s.verified else s.name
        name_of[s.retailer] = name
        live_stores[name] = {"address": s.address, "distance": round((s.distance_km or 0) * KM_TO_MI, 2), "distance_known": s.distance_km is not None,
                             "source": s.source_url, "kind": s.kind}
    groups = defaultdict(list)
    for o in cat.offers:
        if o.retailer in name_of:
            groups[(o.retailer, o.food)].append(o)
    live_offers, lookup = [], {}
    for (ret, food), os_ in groups.items():
        for o in sorted(os_, key=lambda x: x.unit_price_per_kg)[:per_group]:
            live_offers.append({"food": food, "store": name_of[ret], "grams": o.grams, "price": o.price, "organic": o.organic})
            lookup[(name_of[ret], food, o.grams, o.price)] = o
    return live_offers, live_stores, lookup
