"""URL candidates -> validated Offers. Order: polite fetch -> structured data -> single-price text -> (JS pages) Tavily
extract -> Gemini with verbatim verification. Blocked/robots-disallowed pages are NOT routed around."""
from __future__ import annotations
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional
from .cache import Cache
from .config import Budget
from .extractors import PRICE_RE, html_to_text, single_price_product, structured_products
from .fetch import Fetcher
from .llm import GeminiExtractor
from .retailers import Retailer
from .search import Tavily, TavilyError
from .validate import to_offers


@dataclass
class Ctx:
    cache: Cache
    budget: Budget
    fetcher: Fetcher
    tavily: Optional[Tavily]
    gemini: Optional[GeminiExtractor]
    progress: Callable[[str], None] = lambda m: None


@dataclass
class Candidate:
    url: str
    retailer: Retailer
    title: str = ""
    snippet: str = ""
    snippet_age_s: Optional[float] = None
    food_hint: Optional[str] = None


def _iso(age_s):
    return (datetime.now(timezone.utc) - timedelta(seconds=age_s or 0)).strftime("%Y-%m-%dT%H:%M:%SZ")


def process_candidates(ctx: Ctx, cands: list, allowed_foods=None, specs=None):
    offers, diag = [], defaultdict(Counter)

    def note(c, ev, n=1): diag[c.retailer.key][ev] += n

    def add(c, raws, age, prefix=""):
        prov = "cached" if age else "published"
        offs, drops = to_offers(raws, c.retailer, c.url, _iso(age), prov, age, c.food_hint, prefix, allowed_foods, specs)
        for k, v in drops.items(): note(c, "drop:" + k, v)
        offers.extend(offs); note(c, "offers:" + (prefix + raws[0].method if raws else "none"), len(offs))
        return len(offs)

    ctx.progress(f"Fetching {len(cands)} candidate pages politely (robots.txt honored)…")
    with ThreadPoolExecutor(4) as ex:
        results = list(ex.map(lambda c: ctx.fetcher.get(c.url), cands))
    extract_q, gem_q = [], []
    for c, fr in zip(cands, results):
        age = fr.age_s if fr.from_cache else None
        if fr.ok:
            note(c, "fetched-ok")
            raws = structured_products(fr.text)
            if raws and add(c, raws, age):
                continue
            text = html_to_text(fr.text)
            raws = single_price_product(text, c.title)
            if raws and add(c, raws, age):
                continue
            (gem_q if PRICE_RE.search(text[:20000]) else extract_q).append((c, text, age))
        else:
            note(c, "not-fetched:" + ("robots-unavailable" if "unavailable" in fr.reason else fr.reason.split(":")[0].split(" ")[0]))
            if fr.reason.startswith("network"):
                extract_q.append((c, "", None))
            # Search-index snippet is already-public text; used as lower-confidence evidence.
            text = (c.title + "\n" + c.snippet).strip()
            raws = single_price_product(text, c.title)
            if raws and add(c, raws, c.snippet_age_s, "search-snippet-"):
                continue
            if PRICE_RE.search(c.snippet):
                gem_q.append((c, text, c.snippet_age_s, "search-snippet-"))

    # JS-rendered pages (HTTP 200, no prices in HTML): Tavily Extract. Never used for blocked/robots-disallowed URLs.
    js = [x for x in extract_q if x[0].url]
    if js and ctx.tavily:
        ctx.progress(f"Tavily extract on {len(js)} pages…")
        try:
            got = ctx.tavily.extract([c.url for c, _, _ in js])
        except TavilyError as e:
            got = {}; diag["_errors"]["tavily-extract: " + str(e)[:80]] += 1
        for c, _, _ in js:
            txt = got.get(c.url, "")
            if not txt:
                note(c, "extract-empty"); continue
            raws = single_price_product(txt, c.title)
            if raws and add(c, raws, None, "tavily-extract-"):
                continue
            if PRICE_RE.search(txt):
                gem_q.append((c, txt, None, "tavily-extract-"))
            else:
                note(c, "extract-no-prices")

    if gem_q and ctx.gemini:
        ctx.progress(f"Gemini (verified, batched) on {len(gem_q)} unstructured pages…")
        per, st = ctx.gemini.extract_many([item[1] for item in gem_q])
        if st["error"]: diag["_errors"]["gemini: " + st["error"]] += 1
        if st["budget_exhausted"]: diag["_errors"]["gemini budget exhausted"] += 1
        diag["_gemini"].update({"calls": st["calls"], "verified": st["verified"], "dropped": st["dropped"]})
        for item, raws in zip(gem_q, per):
            c, age, prefix = item[0], item[2], (item[3] if len(item) > 3 else "")
            note(c, "gemini-pages")
            if raws: add(c, raws, age, prefix)
    # dedupe
    seen, uniq = set(), []
    for o in offers:
        k = (o.retailer, o.food, o.product.lower(), o.price, o.grams)
        if k not in seen:
            seen.add(k); uniq.append(o)
    return uniq, {k: dict(v) for k, v in diag.items()}
