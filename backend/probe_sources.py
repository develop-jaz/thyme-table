"""Independent live probes. Prints counts and hosts only — never credentials."""
import json, os, re, traceback
from collections import Counter
from dotenv import load_dotenv
import requests

load_dotenv()
OUT = []

def note(name, **kw):
    OUT.append({"probe": name, **kw})
    print(json.dumps(OUT[-1], default=str)[:2000], flush=True)

def redact(text):
    text = str(text)
    for k in ("GEMINI_API_KEY", "TAVILY_API_KEY"):
        v = os.getenv(k) or ""
        if v:
            text = text.replace(v, "[redacted]")
    return text[:500]

UA = {"User-Agent": "ThymeTableResearch/0.3 (grocery price feasibility; contact: local-dev)"}

# 1–2. Gemini already verified this session (text ok, grounding 429). Re-run without PROBE_SKIP_GEMINI to repeat.
if os.getenv("PROBE_SKIP_GEMINI") == "1":
    note("gemini", ok=True, skipped=True, model=os.getenv("GEMINI_MODEL"), detail="pong verified earlier this session")
    note("gemini_grounding", ok=False, skipped=True, error="ClientError", detail="429 RESOURCE_EXHAUSTED on free tier earlier this session")
else:
    try:
        from google import genai
        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        resp = client.models.generate_content(model=model, contents="Reply with the single word pong.")
        text = (resp.text or "").strip()
        note("gemini", ok=True, model=model, text_len=len(text), looks_like_pong="pong" in text.lower())
    except Exception as e:
        note("gemini", ok=False, error=type(e).__name__, detail=redact(e))
    try:
        from google.genai import types
        resp = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            contents="What is one public webpage?",
            config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())]),
        )
        note("gemini_grounding", ok=True, text_len=len(resp.text or ""))
    except Exception as e:
        note("gemini_grounding", ok=False, error=type(e).__name__, detail=redact(e))

# 3. Tavily
try:
    from tavily import TavilyClient
    tv = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
    q = "rolled oats grocery price package size walmart"
    result = tv.search(q, search_depth="basic", max_results=5, auto_parameters=False)
    rows = result.get("results", [])
    price_hits = 0
    hosts = []
    samples = []
    for r in rows:
        content = (r.get("content") or "") + " " + (r.get("title") or "")
        hits = re.findall(r"\$\s*\d+(?:\.\d{2})?", content)
        price_hits += len(hits)
        host = re.sub(r"^www\.", "", re.sub(r"^https?://", "", r.get("url", "")).split("/")[0])
        hosts.append(host)
        samples.append({"host": host, "title": (r.get("title") or "")[:80], "prices": hits[:4], "chars": len(r.get("content") or "")})
    note("tavily", ok=True, results=len(rows), price_mentions=price_hits, hosts=hosts, samples=samples)
    TAVILY_URLS = [r.get("url") for r in rows if str(r.get("url", "")).startswith("https://")]
except Exception as e:
    TAVILY_URLS = []
    note("tavily", ok=False, error=type(e).__name__, detail=redact(e))

# 4. Nominatim ZIP
lat = lon = None
try:
    r = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"postalcode": "10025", "country": "US", "format": "json", "limit": 1},
        headers=UA, timeout=20,
    )
    data = r.json() if r.ok else []
    if data:
        lat, lon = float(data[0]["lat"]), float(data[0]["lon"])
        note("nominatim", ok=True, status=r.status_code, display=(data[0].get("display_name") or "")[:120], lat=round(lat, 4), lon=round(lon, 4))
    else:
        note("nominatim", ok=False, status=r.status_code, body=r.text[:200])
except Exception as e:
    note("nominatim", ok=False, error=type(e).__name__, detail=redact(e))

# 5. Overpass supermarkets
try:
    if lat is None:
        raise RuntimeError("no coordinates")
    query = f'[out:json][timeout:25];(node["shop"="supermarket"](around:2500,{lat},{lon});way["shop"="supermarket"](around:2500,{lat},{lon}););out center 20;'
    r = requests.post("https://overpass-api.de/api/interpreter", data={"data": query}, headers=UA, timeout=40)
    elements = r.json().get("elements", []) if r.ok else []
    names = []
    for el in elements:
        tags = el.get("tags") or {}
        names.append({"name": tags.get("name"), "brand": tags.get("brand"), "addr": " ".join(filter(None, [tags.get("addr:housenumber"), tags.get("addr:street"), tags.get("addr:postcode")]))[:80]})
    note("overpass", ok=r.ok and len(names) > 0, status=r.status_code, count=len(names), sample=names[:8])
except Exception as e:
    note("overpass", ok=False, error=type(e).__name__, detail=redact(e))

# 6. Direct public pages: JSON-LD Product/Offer
PAGES = [
    "https://www.walmart.com/ip/Great-Value-Old-Fashioned-Oats-42-oz/10535663",
    "https://www.target.com/p/old-fashioned-oats-42oz-good-38-gather-8482/-/A-54608467",
    "https://www.kroger.com/p/simple-truth-organic-old-fashioned-oats/0001111087215",
    "https://www.aldi.us/products/rolled-oats/p/000000000000",
]
# also try tavily urls
PAGES = PAGES + TAVILY_URLS[:4]

def extract_offers(html):
    prices = []
    for m in re.finditer(r"<script[^>]*type=\"application/ld\+json\"[^>]*>(.*?)</script>", html, re.I | re.S):
        blob = m.group(1).strip()
        try:
            data = json.loads(blob)
        except Exception:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
                continue
            if not isinstance(node, dict):
                continue
            if "@graph" in node and isinstance(node["@graph"], list):
                stack.extend(node["@graph"])
            offer = node.get("offers")
            if isinstance(offer, list):
                stack.extend(offer)
            elif isinstance(offer, dict):
                price = offer.get("price") or (offer.get("priceSpecification") or {}).get("price")
                if price:
                    prices.append({"name": str(node.get("name") or "")[:80], "price": price, "currency": offer.get("priceCurrency")})
            if node.get("@type") in ("Offer", "AggregateOffer") and node.get("price"):
                prices.append({"name": "", "price": node.get("price"), "currency": node.get("priceCurrency")})
    dollar = re.findall(r"\$\s*\d+\.\d{2}", html)
    return prices[:5], len(dollar)

for url in PAGES:
    try:
        r = requests.get(url, headers={**UA, "Accept": "text/html"}, timeout=20, allow_redirects=True)
        ctype = r.headers.get("content-type", "")[:40]
        html = r.text if "html" in ctype or r.text[:1] == "<" else ""
        offers, dollars = extract_offers(html) if html else ([], 0)
        blocked = r.status_code in (401, 403, 429) or "robot" in html[:500].lower() or "captcha" in html[:1500].lower()
        note("page", url=r.url[:140], status=r.status_code, bytes=len(r.content), offers=offers, dollar_hits=dollars, blocked_hint=blocked)
    except Exception as e:
        note("page", url=url[:140], ok=False, error=type(e).__name__, detail=redact(e))

# 7. Open Prices (Open Food Facts) — free, no key
try:
    r = requests.get(
        "https://prices.openfoodfacts.org/api/v1/prices",
        params={"product_name": "oats", "location_osm_id": "", "size": 5},
        headers=UA, timeout=25,
    )
    body = r.json() if "json" in r.headers.get("content-type", "") else {}
    items = body.get("items") or body.get("prices") or body.get("results") or []
    if isinstance(body, list):
        items = body
    note("open_prices", status=r.status_code, top_keys=list(body)[:12] if isinstance(body, dict) else "list", count=len(items) if isinstance(items, list) else None, sample=str(items[:1])[:300])
except Exception as e:
    note("open_prices", ok=False, error=type(e).__name__, detail=redact(e))

# 8. Kroger public API without credentials (expect auth wall)
try:
    r = requests.post(
        "https://api.kroger.com/v1/connect/oauth2/token",
        data={"grant_type": "client_credentials", "scope": "product.compact"},
        timeout=20,
    )
    note("kroger_oauth", status=r.status_code, www_auth=(r.headers.get("WWW-Authenticate") or "")[:80], body_keys=list(r.json())[:6] if "json" in r.headers.get("content-type","") else r.text[:80])
except Exception as e:
    note("kroger_oauth", ok=False, error=type(e).__name__, detail=redact(e))

# 9. Open Food Facts product search (prices rarely included)
try:
    r = requests.get(
        "https://world.openfoodfacts.org/cgi/search.pl",
        params={"search_terms": "old fashioned oats", "search_simple": 1, "action": "process", "json": 1, "page_size": 3},
        headers=UA, timeout=25,
    )
    products = (r.json().get("products") or []) if r.ok else []
    priced = sum(1 for p in products if p.get("price") or (p.get("product_name") and p.get("stores")))
    note("openfoodfacts", status=r.status_code, products=len(products), names=[(p.get("product_name") or "")[:60] for p in products], with_any_price_field=priced)
except Exception as e:
    note("openfoodfacts", ok=False, error=type(e).__name__, detail=redact(e))

with open("probe_results.json", "w") as f:
    json.dump(OUT, f, indent=2, default=str)
print("WROTE", len(OUT))
