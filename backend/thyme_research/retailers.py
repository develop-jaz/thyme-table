"""Retailer registry. Add a retailer = add an entry; all extraction is generic and deterministic first.
Notes record what is KNOWN vs UNVERIFIED about each retailer; probes update our knowledge, not this file's claims."""
from __future__ import annotations
import re
from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class Retailer:
    key: str
    name: str
    domains: tuple
    brand_regex: str          # matches OSM name/brand tags
    kind: str                 # store | delivery
    pricing: str              # location_scope assumed for page prices: chain-wide | store-specific | unknown
    circular_query: str = ""  # optional weekly-ad discovery query
    note: str = ""


RETAILERS = {r.key: r for r in [
    Retailer("trader_joes", "Trader Joe's", ("traderjoes.com",), r"trader joe", "store", "chain-wide", "Trader Joe's Fearless Flyer", "Chain-wide pricing is typical; site coverage unverified."),
    Retailer("whole_foods", "Whole Foods", ("wholefoodsmarket.com",), r"whole foods", "store", "unknown", "Whole Foods weekly sales flyer New York", "Prices are store-selected on site; product pages may not expose price to plain HTTP. Unverified."),
    Retailer("target", "Target", ("target.com",), r"^target$|target (store|superstore)", "store", "unknown", "Target weekly ad", "Heavy JS; store-specific. Unverified."),
    Retailer("freshdirect", "FreshDirect", ("freshdirect.com",), r"freshdirect", "delivery", "unknown", "", "Delivery-only; ZIP coverage must be confirmed on site. Unverified."),
    Retailer("aldi", "ALDI", ("aldi.us",), r"\baldi\b", "store", "unknown", "ALDI weekly ad", "Region-level pricing; unverified."),
    Retailer("shoprite", "ShopRite", ("shoprite.com",), r"shop ?rite", "store", "store-specific", "ShopRite weekly circular", "Store-specific; unverified."),
    Retailer("key_food", "Key Food", ("keyfood.com",), r"key food", "store", "store-specific", "Key Food weekly circular", "Independent franchise; pricing varies by store; unverified."),
    Retailer("lidl", "Lidl", ("lidl.com", "lidl.us"), r"\blidl\b", "store", "unknown", "Lidl weekly ad", "Few NYC stores; unverified."),
]}
PRIORITY = list(RETAILERS)


def retailer_for_url(url: str):
    host = (urlparse(url).hostname or "").lower()
    for r in RETAILERS.values():
        if any(host == d or host.endswith("." + d) for d in r.domains):
            return r
    return None


def domains_for(keys) -> list:
    return [d for k in keys for d in RETAILERS[k].domains]
