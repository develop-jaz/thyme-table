"""Deterministic validation: RawProduct -> Offer, or a counted rejection reason."""
from __future__ import annotations
from collections import Counter
from .matching import ORGANIC
from .foodspec import builtin_specs, match_in
from .models import Offer, RawProduct
from .retailers import Retailer
from .units import parse_size, grams_for_unit
from .nyc import url_postal_ok
import re as _re

STOREFRONT = _re.compile(r"(^https?://shop\.)|/store/[a-z0-9-]+/(s\?|collections|storefront|products)|instacart\.com", _re.I)


def scope_for(retailer, url: str) -> str:
    """Instacart-style storefronts show delivery prices for whatever region was crawled: never claim NYC store pricing for them."""
    return "storefront-unconfirmed-region" if STOREFRONT.search(url) else retailer.pricing


def to_offers(raws, retailer: Retailer, url: str, retrieved_at: str, provenance: str, cache_age_s=None,
              food_hint=None, method_prefix: str = "", allowed_foods=None, specs=None):
    specs = specs or builtin_specs()
    offers, drops = [], Counter()
    for r in raws:
        if not url.startswith("https://") or not r.name or not (0 < r.price <= 200):
            drops["bad-name-price-or-url"] += 1; continue
        if not url_postal_ok(url):
            drops["url-points-to-non-nyc-zip"] += 1; continue
        food = match_in(specs, r.name, food_hint)
        if not food or (allowed_foods is not None and food not in allowed_foods):
            drops["no-food-match"] += 1; continue
        size = None
        for t in r.size_texts:
            size = parse_size(t, food, specs[food].each_g)
            if size:
                break
        if size:
            grams, approx, size_text = size
        elif r.per_weight_unit:
            grams, approx, size_text = grams_for_unit(r.per_weight_unit), False, f"per {r.per_weight_unit} (sold by weight)"
        else:
            drops["no-unambiguous-size"] += 1; continue
        upk = r.price / grams * 1000
        lo, hi = specs[food].kg_band
        if not (lo <= upk <= hi):
            drops["unit-price-out-of-band"] += 1; continue
        offers.append(Offer(food=food, product=r.name[:140], retailer=retailer.key, price=round(r.price, 2), grams=round(grams, 1),
                            size_text=size_text, unit_price_per_kg=round(upk, 2), organic=bool(ORGANIC.search(r.name)), source_url=url,
                            retrieved_at=retrieved_at, provenance=provenance, location_scope=scope_for(retailer, url),
                            method=(method_prefix + r.method), approx_size=approx, cache_age_s=cache_age_s))
    return offers, drops
