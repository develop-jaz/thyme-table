"""Nutrition per 100 g for ANY food from USDA FoodData Central (free API key: https://fdc.nal.usda.gov/api-key-signup).
Built-in demo foods keep the engine's own table. Never estimated by an LLM: no USDA match -> the food is dropped with a note."""
from __future__ import annotations
import os, re
from dataclasses import dataclass, asdict
import requests
from .cache import Cache
from .config import TTL, UA, redact

URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
KCAL_IDS = (1008, 2047, 2048)      # Energy; Atwater general / specific factors (Foundation foods)
PROTEIN_ID = 1003


class UsdaError(RuntimeError):
    pass


@dataclass
class Nutrition:
    food: str
    kcal: float
    protein: float
    fdc_id: int
    description: str
    data_type: str
    source: str = "usda-fdc"

    def to_dict(self): return asdict(self)


def _tokens(s): return set(re.findall(r"[a-z]+", s.lower())) - {"and", "or", "with", "without", "the", "of"}


def parse_candidates(payload: dict):
    """FDC search JSON -> [(fdcId, description, dataType, kcal, protein)] with usable energy+protein."""
    out = []
    for f in payload.get("foods", []) or []:
        kcal = prot = None
        for n in f.get("foodNutrients", []) or []:
            nid, val = n.get("nutrientId"), n.get("value")
            if val is None:
                continue
            if nid in KCAL_IDS and str(n.get("unitName", "")).upper() == "KCAL" and kcal is None:
                kcal = float(val)
            elif nid == PROTEIN_ID:
                prot = float(val)
        if kcal is not None and prot is not None:
            out.append((f.get("fdcId"), f.get("description", ""), f.get("dataType", ""), kcal, prot))
    return out


def plausible(kcal: float, protein: float) -> bool:
    """Atwater sanity: protein alone cannot exceed total energy; both within physical bounds per 100 g."""
    return 0 <= kcal <= 900 and 0 <= protein <= 100 and protein * 4 <= kcal * 1.15 + 5


def pick(query: str, cands):
    """Deterministic choice: highest token overlap with the query, Foundation/SR Legacy preferred, raw preferred unless the query says otherwise."""
    q = _tokens(query); best = None
    for fid, desc, dt, kcal, prot in cands:
        if not plausible(kcal, prot):
            continue
        d = _tokens(desc)
        score = len(q & d) / max(1, len(q | d)) + (0.05 if dt in ("Foundation", "SR Legacy") else 0)
        if "raw" in q and "raw" in d: score += 0.15
        if "raw" not in q and "raw" in d: score += 0.03
        if best is None or score > best[0]:
            best = (score, fid, desc, dt, kcal, prot)
    return best


class Usda:
    def __init__(self, cache: Cache, key: str | None = None):
        self.cache, self.key = cache, key or os.getenv("FDC_API_KEY") or "DEMO_KEY"
        self.using_demo_key = self.key == "DEMO_KEY"

    def lookup(self, food: str, query: str):
        """-> Nutrition or None (no plausible match). Raises UsdaError on transport/auth problems (never caches failures)."""
        key = f"{query.lower().strip()}"
        hit = self.cache.get("usda", key, TTL["usda"])
        if hit:
            d = hit[0]
            return Nutrition(food, **{k: v for k, v in d.items() if k != "food"}) if d else None
        try:
            r = requests.get(URL, params={"query": query, "dataType": "Foundation,SR Legacy", "pageSize": 10}, headers={"X-Api-Key": self.key, "User-Agent": UA}, timeout=25)
        except Exception as e:
            raise UsdaError(type(e).__name__ + ": " + redact(e)[:150])
        if r.status_code in (401, 403):
            raise UsdaError(f"USDA rejected the API key (HTTP {r.status_code}). Set FDC_API_KEY in .env.")
        if r.status_code == 429:
            raise UsdaError("USDA rate limit reached (DEMO_KEY allows ~30 requests/hour; a free personal key allows 1000/hour).")
        if not r.ok:
            raise UsdaError(f"USDA HTTP {r.status_code}")
        b = pick(query, parse_candidates(r.json()))
        if not b:
            self.cache.put("usda", key, None)
            return None
        n = Nutrition(food, b[4], b[5], b[1], b[2], b[3])
        self.cache.put("usda", key, {k: v for k, v in n.to_dict().items() if k != "food"})
        return n
