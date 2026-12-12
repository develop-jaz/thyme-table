"""Deterministic package-size parsing. Returns grams or None; never guesses."""
from __future__ import annotations
import re

G_PER = {"oz": 28.3495, "lb": 453.592, "lbs": 453.592, "pound": 453.592, "pounds": 453.592, "ounce": 28.3495, "ounces": 28.3495,
         "g": 1.0, "gram": 1.0, "grams": 1.0, "kg": 1000.0, "kilogram": 1000.0}
ML_PER = {"fl oz": 29.5735, "floz": 29.5735, "fl. oz": 29.5735, "ml": 1.0, "l": 1000.0, "liter": 1000.0, "litre": 1000.0,
          "gal": 3785.41, "gallon": 3785.41, "qt": 946.353, "pt": 473.176}
DENSITY = {"Olive oil": 0.91}      # g/ml; default 1.0 -> marked approximate
EGG_G = 50.0                        # edible grams per large egg (matches engine's FOODS convention)

_NUM = r"(\d+(?:\.\d+)?)"
_UNIT = r"(fl\.?\s?oz|floz|oz|ounces?|lbs?|pounds?|kg|kilograms?|grams?|g|ml|liters?|litres?|l|gal(?:lons?)?|qt|pt)\b"
_MULTI = re.compile(rf"\b(\d{{1,2}})\s*(?:x|pk|pack of|ct of)\s*{_NUM}\s*{_UNIT}", re.I)
_SINGLE = re.compile(rf"(?<![\w.]){_NUM}\s*[- ]?\s*{_UNIT}", re.I)
_COUNT = re.compile(r"\b(\d{1,3})\s*(?:ct|count|eggs?)\b|\b(dozen)\b|\b(half[- ]dozen)\b", re.I)


def _to_grams(val: float, unit: str, food: str | None):
    u = re.sub(r"\s+", " ", unit.lower().replace(".", "")).strip()
    u = u.replace("fl oz", "fl oz")
    if u in ("floz", "fl oz"):
        u = "fl oz"
    if u in ML_PER:
        return val * ML_PER[u] * DENSITY.get(food or "", 1.0), True
    if u in G_PER:
        return val * G_PER[u], False
    return None


def parse_size(text: str, food: str | None = None, each_g: float | None = None):
    """-> (grams, approx, matched_text) or None when absent/ambiguous."""
    if not text:
        return None
    t = text.replace(" ", " ")
    m = _MULTI.search(t)
    if m:
        n, val, unit = int(m.group(1)), float(m.group(2)), m.group(3)
        r = _to_grams(val, unit, food)
        if r:
            return n * r[0], r[1], m.group(0)
    cands = []
    for m in _SINGLE.finditer(t):
        r = _to_grams(float(m.group(1)), m.group(2), food)
        if r and 5 <= r[0] <= 25000:
            cands.append((r[0], r[1], m.group(0)))
    if cands:
        g = [c[0] for c in cands]
        if max(g) / min(g) <= 1.03:           # "16 oz (1 lb)" style duplicates agree
            return cands[0]
        return None                            # conflicting sizes -> ambiguous, refuse
    if each_g:
        mc = re.search(r"\b(\d{1,3})\s*(?:ct|count|each|ea|pcs?|pieces?)\b", t, re.I)
        if mc and 1 <= int(mc.group(1)) <= 60:
            return int(mc.group(1)) * each_g, True, mc.group(0)       # approximate: piece weight is typical, not measured
    if food == "Eggs":
        m = _COUNT.search(t)
        if m:
            n = int(m.group(1)) if m.group(1) else 12 if m.group(2) else 6
            if 2 <= n <= 60:
                return n * EGG_G, False, m.group(0)
    return None


_PER = re.compile(r"(?:/|per\s+)\s*(lb|lbs|pound|oz|ounce|kg|kilogram)\b", re.I)


def per_weight_unit(text: str) -> str:
    m = _PER.search(text or "")
    if not m:
        return ""
    u = m.group(1).lower()
    return {"lbs": "lb", "pound": "lb", "ounce": "oz", "kilogram": "kg"}.get(u, u)


def grams_for_unit(u: str) -> float:
    return {"lb": 453.592, "oz": 28.3495, "kg": 1000.0}[u]
