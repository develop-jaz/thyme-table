"""Deterministic extractors, in order of reliability: JSON-LD > microdata > meta tags > single-price text."""
from __future__ import annotations
import json, re
from html import unescape
from bs4 import BeautifulSoup
from .models import RawProduct
from .units import per_weight_unit

PRICE_RE = re.compile(r"\$\s*(\d{1,4}(?:,\d{3})*(?:\.\d{2}))")


def _num(x):
    try:
        v = float(str(x).replace("$", "").replace(",", "").strip())
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def _types(n):
    t = n.get("@type", [])
    return [t] if isinstance(t, str) else list(t)


def _offer_price(offers):
    items = offers if isinstance(offers, list) else [offers]
    for o in items:
        if not isinstance(o, dict):
            continue
        if o.get("priceCurrency") not in (None, "USD", "usd"):
            continue
        for k in ("price", "lowPrice"):
            p = _num(o.get(k))
            if p:
                return p
        spec = o.get("priceSpecification")
        for s in (spec if isinstance(spec, list) else [spec]):
            if isinstance(s, dict) and _num(s.get("price")):
                return _num(s["price"])
    return None


def from_jsonld(soup) -> list:
    out = []
    for tag in soup.find_all("script", type=re.compile("ld\\+json", re.I)):
        try:
            data = json.loads(unescape(tag.string or tag.get_text() or ""))
        except Exception:
            continue
        stack = [data]
        while stack:
            n = stack.pop()
            if isinstance(n, list):
                stack.extend(n); continue
            if not isinstance(n, dict):
                continue
            stack.extend(v for v in n.values() if isinstance(v, (dict, list)))
            if "Product" in _types(n) and n.get("name") and n.get("offers"):
                p = _offer_price(n["offers"])
                if not p:
                    continue
                w = n.get("weight")
                wt = f"{w.get('value')} {w.get('unitText') or w.get('unitCode')}" if isinstance(w, dict) and w.get("value") else ""
                sizes = [s for s in (wt, str(n.get("size") or ""), str(n["name"]), str(n.get("description") or "")[:300]) if s]
                out.append(RawProduct(str(n["name"]), p, sizes, "jsonld", str(n.get("sku") or ""), f"${p:.2f}"))
    return out


def from_microdata(soup) -> list:
    out = []
    for el in soup.find_all(attrs={"itemtype": re.compile("schema.org/Product", re.I)}):
        name = el.find(attrs={"itemprop": "name"}); price = el.find(attrs={"itemprop": "price"})
        if not (name and price):
            continue
        p = _num(price.get("content") or price.get_text())
        if p:
            desc = el.find(attrs={"itemprop": "description"})
            nm = name.get_text(" ", strip=True)
            out.append(RawProduct(nm, p, [nm] + ([desc.get_text(" ", strip=True)[:300]] if desc else []), "microdata", "", f"${p:.2f}"))
    return out


def from_meta(soup) -> list:
    def m(*names):
        for n in names:
            t = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
            if t and t.get("content"):
                return t["content"]
    p = _num(m("product:price:amount", "og:price:amount"))
    title = m("og:title") or (soup.title.string if soup.title else "")
    if p and title:
        desc = m("og:description", "description") or ""
        return [RawProduct(title.strip(), p, [title, desc[:300]], "meta", "", f"${p:.2f}")]
    return []


def structured_products(html: str) -> list:
    soup = BeautifulSoup(html, "lxml")
    for fn in (from_jsonld, from_microdata, from_meta):
        found = fn(soup)
        if found:
            return found
    return []


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for t in soup(["script", "style", "noscript", "svg"]):
        t.decompose()
    return re.sub(r"\n{2,}", "\n", soup.get_text("\n", strip=True))


def single_price_product(text: str, title: str = "") -> list:
    """Product-page heuristic: only when the first screenful has exactly ONE distinct price and a title."""
    head = text[:2500]
    prices = sorted({m.group(1).replace(",", "") for m in PRICE_RE.finditer(head)})
    if len(prices) != 1:
        return []
    if not title:
        m = re.search(r"^#\s+(.+)$", text, re.M)
        title = (m.group(1) if m else next((l for l in text.splitlines() if 8 < len(l) < 200 and "$" not in l), "")).strip()
    if not title:
        return []
    pm = PRICE_RE.search(head)
    ctx = head[max(0, pm.start() - 40): pm.end() + 30]
    return [RawProduct(title, float(prices[0]), [title, head[:400]], "text-single-price", "", pm.group(0), per_weight_unit(ctx))]
