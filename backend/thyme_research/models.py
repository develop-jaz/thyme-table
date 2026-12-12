from __future__ import annotations
from dataclasses import dataclass, asdict, field
from typing import Optional

PROVENANCE = ("live", "published", "cached", "estimate")
# live      = retrieved this run from a page tied to a specific store/location context
# published = retrieved this run from a public retailer page/circular (chain- or region-level price)
# cached    = served from our cache (age shown); originally live/published
# estimate  = derived, not read from a source (the pipeline never produces these silently)


@dataclass
class RawProduct:
    name: str
    price: float
    size_texts: list
    method: str
    sku: str = ""
    price_text: str = ""
    per_weight_unit: str = ""   # "lb"/"kg"/"oz" when the price is per unit of weight


@dataclass
class Offer:
    food: str
    product: str
    retailer: str
    price: float
    grams: float
    size_text: str
    unit_price_per_kg: float
    organic: bool
    source_url: str
    retrieved_at: str            # ISO-8601 UTC of the original retrieval
    provenance: str
    location_scope: str          # chain-wide | store-specific | unknown
    method: str                  # jsonld | microdata | meta | text-single-price | gemini-verified | search-snippet-*
    approx_size: bool = False
    cache_age_s: Optional[float] = None

    def label(self) -> str:
        if self.provenance == "cached" and self.cache_age_s is not None:
            return f"cached ({self.cache_age_s/3600:.1f}h old)"
        return self.provenance

    def to_dict(self):
        d = asdict(self); d["label"] = self.label(); return d


@dataclass
class Store:
    retailer: str
    name: str
    address: str
    lat: Optional[float]
    lon: Optional[float]
    distance_km: Optional[float]
    kind: str                    # store | delivery
    source: str                  # osm | tavily-snippet | registry
    source_url: str
    verified: bool               # True when the location came from a located record
    note: str = ""

    def to_dict(self): return asdict(self)


@dataclass
class Catalog:
    zip: str
    created_at: str
    stores: list
    offers: list
    diagnostics: dict = field(default_factory=dict)
    gate: dict = field(default_factory=dict)

    def to_dict(self):
        return {"zip": self.zip, "created_at": self.created_at, "stores": [s.to_dict() for s in self.stores],
                "offers": [o.to_dict() for o in self.offers], "diagnostics": self.diagnostics, "gate": self.gate}
