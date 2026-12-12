"""NYC scope: ZIP -> borough (prefix rules), validation, and borough-appropriate search radii.
Outer-borough stores are farther apart, so the 'nearby' radius is wider there. Rules are prefix-based and approximate."""
from __future__ import annotations
import re

RADIUS_KM = {"Manhattan": 6.0, "Brooklyn": 7.0, "Bronx": 8.0, "Queens": 10.0, "Staten Island": 12.0}


def borough_for_zip(z: str):
    z = (z or "").strip()
    if not re.fullmatch(r"\d{5}", z):
        return None
    p3 = z[:3]
    if p3 in ("100", "101", "102"): return "Manhattan"
    if p3 == "103": return "Staten Island"
    if p3 == "104": return "Bronx"
    if p3 == "112": return "Brooklyn"
    if p3 in ("111", "113", "114", "116") or z in ("11004", "11005"): return "Queens"
    return None


def require_nyc_zip(z: str) -> str:
    b = borough_for_zip(z)
    if not b:
        raise ValueError(f"{z!r} is not a New York City ZIP code (Thyme Table currently covers the five boroughs only).")
    return b


def max_km_for(z: str) -> float:
    return RADIUS_KM.get(borough_for_zip(z) or "", 6.0)


_POSTAL_KEYS = ("postal_code", "postalcode", "zip", "zipcode", "zip_code")


def url_postal_ok(url: str) -> bool:
    """A source URL that embeds a ZIP for a non-NYC place (e.g. postal_code=74361) is evidence for the wrong location."""
    from urllib.parse import urlparse, parse_qs
    q = {k.lower(): v for k, v in parse_qs(urlparse(url).query).items()}
    for k in _POSTAL_KEYS:
        for v in q.get(k, []):
            if re.fullmatch(r"\d{5}", v) and not borough_for_zip(v):
                return False
    return True
