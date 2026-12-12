"""ZIP -> coordinates -> nearby stores of the target chains (OpenStreetMap), with a Tavily address fallback.
Delivery-only retailers are listed as such, with coverage explicitly unverified."""
from __future__ import annotations
import math, re
import requests
from .cache import Cache, digest
from .config import UA, TTL, redact
from .models import Store
from .retailers import RETAILERS

HDR = {"User-Agent": UA}
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter")


def haversine_km(a, b, c, d):
    p = math.pi / 180
    x = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))


def geocode_zip(zip_code: str, cache: Cache):
    """-> dict(lat,lon,place,source) or raises RuntimeError. Two independent free sources."""
    hit = cache.get("geocode", zip_code, TTL["geocode"])
    if hit:
        return hit[0]
    errs = []
    try:
        r = requests.get(f"https://api.zippopotam.us/us/{zip_code}", headers=HDR, timeout=20); r.raise_for_status()
        p = r.json()["places"][0]
        out = dict(lat=float(p["latitude"]), lon=float(p["longitude"]), place=f'{p["place name"]}, {p["state abbreviation"]}', source="zippopotam.us")
    except Exception as e:
        errs.append("zippopotam:" + type(e).__name__)
        try:
            r = requests.get("https://nominatim.openstreetmap.org/search", params={"postalcode": zip_code, "country": "US", "format": "json", "limit": 1}, headers=HDR, timeout=20)
            d = r.json()[0]
            out = dict(lat=float(d["lat"]), lon=float(d["lon"]), place=d.get("display_name", "")[:80], source="nominatim")
        except Exception as e2:
            raise RuntimeError("ZIP geocoding failed: " + "; ".join(errs + ["nominatim:" + type(e2).__name__]))
    cache.put("geocode", zip_code, out)
    return out


def _osm_query(lat, lon, radius_m):
    rx = "|".join(r.brand_regex for r in RETAILERS.values() if r.kind == "store")
    return f'[out:json][timeout:30];(nwr["shop"~"supermarket|department_store|convenience|grocery"]["name"~"{rx}",i](around:{radius_m},{lat},{lon});nwr["shop"~"supermarket|department_store|convenience|grocery"]["brand"~"{rx}",i](around:{radius_m},{lat},{lon}););out center 80;'


def osm_stores(geo, cache: Cache, radius_m=5000):
    key = digest("osm", round(geo["lat"], 3), round(geo["lon"], 3), radius_m)
    hit = cache.get("stores", key, TTL["stores"])
    if hit:
        return [Store(**s) for s in hit[0]], None
    if cache.get("stores", "overpass-down", 3600):
        return [], "Overpass skipped (failed within the last hour)"
    errs = []
    for host in OVERPASS:
        try:
            r = requests.post(host, data={"data": _osm_query(geo["lat"], geo["lon"], radius_m)}, headers=HDR, timeout=15)
            if not r.ok:
                errs.append(f"{host.split('/')[2]} HTTP {r.status_code}"); continue
            stores = []
            for el in r.json().get("elements", []):
                t = el.get("tags") or {}
                label = f'{t.get("name","")} {t.get("brand","")}'
                ret = next((x for x in RETAILERS.values() if x.kind == "store" and re.search(x.brand_regex, label, re.I)), None)
                lat = el.get("lat") or (el.get("center") or {}).get("lat"); lon = el.get("lon") or (el.get("center") or {}).get("lon")
                if not ret or lat is None:
                    continue
                addr = " ".join(filter(None, [t.get("addr:housenumber"), t.get("addr:street")])) or "address not in OSM"
                if t.get("addr:postcode"):
                    addr += f', {t.get("addr:city","")} {t["addr:postcode"]}'.replace(" ,", ",")
                stores.append(Store(ret.key, ret.name, addr, lat, lon, round(haversine_km(geo["lat"], geo["lon"], lat, lon), 2), "store", "osm",
                                    f'https://www.openstreetmap.org/{el["type"]}/{el["id"]}', True))
            stores.sort(key=lambda s: s.distance_km)
            cache.put("stores", key, [s.to_dict() for s in stores])
            return stores, None
        except Exception as e:
            errs.append(f'{host.split("/")[2]} {type(e).__name__}')
    cache.put("stores", "overpass-down", True)
    return [], "Overpass unavailable: " + "; ".join(errs)


_STREET_TYPE = r"(?:St|Street|Ave|Avenue|Blvd|Boulevard|Rd|Road|Pl|Place|Broadway|Pkwy|Parkway|Dr|Drive|Ln|Lane|Way|Plaza|Hwy|Highway|Sq|Square|Ct|Court|Ter|Terrace|Expy|Expressway|Concourse|Walk|Mall)"
_TOKEN = r"(?:[A-Za-z][\w'.-]*|\d+(?:st|nd|rd|th))"          # words or ordinals; bare numbers (hours, other house numbers) are NOT allowed inside a street name
ADDR = re.compile(rf"(?<![\w:.])(\d{{1,5}}\s+(?:{_TOKEN}\s+){{0,4}}?{_STREET_TYPE}\b\.?),?\s+(New York|Brooklyn|Bronx|Queens|Staten Island|Forest Hills|Flushing|Jamaica|Astoria|[A-Z][a-z]+),?\s+NY\s+(\d{{5}})")


def _letters(x): return re.sub(r"[^a-z]", "", x.lower())


def _brand_near(retailer, window: str) -> bool:
    key = _letters("".join(retailer.name.split()[:2]))
    return key in _letters(window)


def _addr_key(a): return re.sub(r"[^a-z0-9]", "", a.lower())


NEAR_ENOUGH_KM = 1.5
NYC_COUNTIES = {"New York County", "Kings County", "Queens County", "Bronx County", "Richmond County"}
_NOM_LAST = [0.0]
_NOT_STORE = re.compile(r"optical|pharmacy|cafe|caf\u00e9|starbucks|vision|clinic|bank|gas|fuel|parking|pickup|delivery", re.I)


def nominatim_stores(geo, retailer, max_km, cache, allow_outside_nyc=True):
    """Structured brand search inside a bounding box (Nominatim usage policy: <=1 req/s, identified UA, cached)."""
    import time as _t
    key = digest("nom-v3", allow_outside_nyc, retailer.key, round(geo["lat"], 3), round(geo["lon"], 3), max_km)
    hit = cache.get("stores", key, TTL["stores"])
    if hit:
        return [Store(**x) for x in hit[0]], None
    dlat, dlon = max_km / 111.0, max_km / (111.0 * math.cos(math.radians(geo["lat"])))
    wait = _NOM_LAST[0] + 1.1 - _t.time()
    if wait > 0:
        _t.sleep(wait)
    try:
        r = requests.get("https://nominatim.openstreetmap.org/search", params={"q": retailer.name, "format": "jsonv2", "addressdetails": 1, "limit": 20, "bounded": 1, "countrycodes": "us",
                         "viewbox": f'{geo["lon"]-dlon},{geo["lat"]+dlat},{geo["lon"]+dlon},{geo["lat"]-dlat}'}, headers=HDR, timeout=20)
        _NOM_LAST[0] = _t.time()
        results = r.json()
    except Exception as e:
        return [], f"nominatim {type(e).__name__}"
    from .nyc import borough_for_zip
    key_l = _letters("".join(retailer.name.split()[:2])); out, outside = [], 0
    for d in results if isinstance(results, list) else []:
        nm = d.get("name") or d.get("display_name", "").split(",")[0]
        rest = _letters(nm)[len(key_l):]
        if d.get("category") != "shop" or not _letters(nm).startswith(key_l) or _NOT_STORE.search(nm):
            continue
        if rest not in ("", "supermarket", "market", "store", "superstore", "foodmarket", "inc") and not rest.startswith("of"):
            continue                              # e.g. "Key Food Liquors" is a different business
        a = d.get("address", {}); pc = (a.get("postcode") or "").split("-")[0][:5]
        bor = borough_for_zip(pc)
        in_nyc = bool(bor) if pc else a.get("county") in NYC_COUNTIES
        if not in_nyc and not allow_outside_nyc:
            outside += 1; continue
        num = (a.get("house_number") or "").replace(";", " / ")
        road = " ".join(filter(None, [num, a.get("road")])) or "address not in OSM"
        note = ""
        if in_nyc:
            bor = bor or {"New York County": "Manhattan", "Kings County": "Brooklyn", "Queens County": "Queens", "Bronx County": "Bronx", "Richmond County": "Staten Island"}[a["county"]]
            city, st = ("New York" if bor == "Manhattan" else bor), "NY"
        else:                                     # outside the five boroughs but inside the search radius: shown honestly, never relabelled as NYC
            city = a.get("city") or a.get("town") or a.get("village") or a.get("municipality") or ""
            st = (a.get("ISO3166-2-lvl4") or "").split("-")[-1] or a.get("state", "")
            note = f"Outside NYC ({city}, {st}); prices and availability may differ"
        addr = f"{road}, {city}, {st}" + (f" {pc}" if pc else "")
        lat, lon = float(d["lat"]), float(d["lon"])
        km = round(haversine_km(geo["lat"], geo["lon"], lat, lon), 2)
        out.append(Store(retailer.key, retailer.name, addr, lat, lon, km, "store", "osm-nominatim", f'https://www.openstreetmap.org/{d.get("osm_type")}/{d.get("osm_id")}', True, note))
    out.sort(key=lambda x: x.distance_km)
    cache.put("stores", key, [x.to_dict() for x in out])
    return out, (f"{outside} result(s) outside the five boroughs ignored" if outside else None)


def geocode_address(addr: str, cache: Cache):
    """US Census geocoder (free, documented), then Nominatim. -> (lat, lon) or None."""
    hit = cache.get("geocode", "addr:" + addr, TTL["geocode"])
    if hit:
        return tuple(hit[0]) if hit[0] else None
    pt = None
    try:
        r = requests.get("https://geocoding.geo.census.gov/geocoder/locations/onelineaddress", params={"address": addr, "benchmark": "Public_AR_Current", "format": "json"}, headers=HDR, timeout=20)
        m = (r.json().get("result", {}).get("addressMatches") or [None])[0]
        if m:
            pt = (float(m["coordinates"]["y"]), float(m["coordinates"]["x"]))
    except Exception:
        pass
    if pt is None:
        try:
            r = requests.get("https://nominatim.openstreetmap.org/search", params={"q": addr, "format": "json", "limit": 1, "countrycodes": "us"}, headers=HDR, timeout=20)
            d = r.json()
            if d:
                pt = (float(d[0]["lat"]), float(d[0]["lon"]))
        except Exception:
            pass
    cache.put("geocode", "addr:" + addr, list(pt) if pt else None)
    return pt


def tavily_store_fallback(retailer, zip_code, tavily, cache, geo, max_km):
    from .nyc import borough_for_zip
    """Addresses found on the retailer's own domain via search snippets, each GEOCODED and distance-checked.
    An address that cannot be located, or is farther than max_km, is rejected (never assumed nearby)."""
    if not geo:
        return []
    try:
        recs, _ = tavily.search(f"{retailer.name} store location address near {zip_code} {borough_for_zip(zip_code) or 'New York'} NY", list(retailer.domains), 8)
    except Exception:
        return []
    seen, found = set(), []
    for r in recs:
        blob = r["content"] + " " + r["title"]
        for m in ADDR.finditer(blob):
            if not _brand_near(retailer, blob[max(0, m.start() - 150): m.end() + 150]):
                continue                          # address not tied to this chain in the text -> ignore
            addr = f"{m.group(1)}, {m.group(2)}, NY {m.group(3)}"
            if addr in seen or len(seen) >= 5:
                continue
            seen.add(addr)
            pt = geocode_address(addr, cache)
            if not pt:
                continue
            d = round(haversine_km(geo["lat"], geo["lon"], pt[0], pt[1]), 2)
            found.append(Store(retailer.key, retailer.name, addr, pt[0], pt[1], d, "store", "tavily-snippet+geocoder", r["url"], True, "Address from retailer-domain search snippet; geocoded"))
    near = [s for s in found if s.distance_km <= max_km]
    return sorted(near, key=lambda s: s.distance_km)[:1]


def delivery_entries(keys):
    return [Store(k, RETAILERS[k].name, "Delivery service (ZIP coverage not verified)", None, None, None, "delivery", "registry", "https://" + RETAILERS[k].domains[0], False,
                  "Confirm delivery to this ZIP on the retailer site") for k in keys if RETAILERS[k].kind == "delivery"]


def find_stores(zip_code, retailer_keys, cache, tavily=None, radius_m=None, max_km=None, allow_outside_nyc=True):
    """-> (stores, notes, geo). Nearest located store per chain within max_km; delivery retailers appended.
    Chains with no located nearby store are listed in notes and excluded."""
    from .nyc import max_km_for, borough_for_zip
    max_km = max_km or max_km_for(zip_code); radius_m = radius_m or int(max_km * 1000)
    notes, stores, geo = [f"borough: {borough_for_zip(zip_code)}; search radius {max_km:g} km"], [], None
    try:
        geo = geocode_zip(zip_code, cache)
        stores, err = osm_stores(geo, cache, radius_m)
        if err:
            notes.append(err)
    except RuntimeError as e:
        notes.append(redact(e)[:200])
    nearest = {}
    for s in stores:
        if s.retailer in retailer_keys and s.retailer not in nearest and (s.distance_km or 0) <= max_km:
            nearest[s.retailer] = s
    if geo:
        for k in retailer_keys:
            if RETAILERS[k].kind == "store" and k not in nearest:
                found, err = nominatim_stores(geo, RETAILERS[k], max_km, cache, allow_outside_nyc)
                if err:
                    notes.append(f"{RETAILERS[k].name}: {err}")
                near = [x for x in found if x.distance_km <= max_km]
                if near:
                    nearest[k] = near[0]
    if tavily and geo:
        for k in retailer_keys:
            if RETAILERS[k].kind != "store":
                continue
            cur = nearest.get(k)
            if cur is not None and (cur.distance_km or 0) <= NEAR_ENOUGH_KM:
                continue                              # structured result is already close; spend no search credit
            fb = tavily_store_fallback(RETAILERS[k], zip_code, tavily, cache, geo, max_km)
            if fb and (cur is None or fb[0].distance_km < cur.distance_km - 0.3):
                nearest[k] = fb[0]                    # OSM can miss stores; take the geocoded snippet store only when clearly nearer
            elif cur is None:
                notes.append(f"{RETAILERS[k].name}: no store located within {max_km:g} km of {zip_code}")
    # An address claimed by two different chains is ambiguous: drop the snippet-derived claims rather than guess.
    by_addr = {}
    for k, st in nearest.items():
        if st.source.startswith("tavily"):
            by_addr.setdefault(_addr_key(st.address), []).append(k)
    for addr, ks in by_addr.items():
        if len(ks) > 1:
            for k in ks:
                nearest.pop(k, None)
            notes.append(f"Ambiguous address attributed to multiple chains ({', '.join(RETAILERS[k].name for k in ks)}); none used")
    return list(nearest.values()) + delivery_entries(retailer_keys), notes, geo
