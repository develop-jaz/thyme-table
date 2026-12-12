"""Polite HTTP: identifies itself, honors robots.txt, rate-limits per host, caches, and
STOPS at bot protection (reports it; never retries with other headers/proxies)."""
from __future__ import annotations
import re, threading, time
from dataclasses import dataclass
from urllib import robotparser
from urllib.parse import urlparse
import requests
from .cache import Cache
from .config import UA, TTL, Budget

BOT_MARKERS = re.compile(r"captcha|are you a (human|robot)|access denied|pardon our interruption|px-captcha|unusual traffic|request blocked", re.I)


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    text: str
    ok: bool
    reason: str = ""           # robots-disallowed | bot-protection | http-NNN | network:Type | not-html
    from_cache: bool = False
    age_s: float = 0.0


class Fetcher:
    def __init__(self, cache: Cache, budget: Budget, min_interval: float = 2.0, timeout: float = 20):
        self.cache, self.budget, self.min_interval, self.timeout = cache, budget, min_interval, timeout
        self._last, self._lock = {}, threading.Lock()
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})

    def _wait(self, host):
        with self._lock:
            t = max(0, self._last.get(host, 0) + self.min_interval - time.time())
            self._last[host] = time.time() + t
        if t:
            time.sleep(t)

    def robots_allows(self, url: str) -> tuple[bool, str]:
        p = urlparse(url)
        host = f"{p.scheme}://{p.netloc}"
        hit = self.cache.get("robots", host, TTL["robots"])
        if hit:
            body, status = hit[0]["body"], hit[0]["status"]
        else:
            try:
                self._wait(p.netloc)
                r = self.s.get(host + "/robots.txt", timeout=self.timeout)
                body, status = (r.text if r.status_code == 200 else ""), r.status_code
            except Exception as e:
                body, status = "", -1
            self.cache.put("robots", host, {"body": body, "status": status})
        if status == 200:
            rp = robotparser.RobotFileParser(); rp.parse(body.splitlines())
            return (rp.can_fetch(UA, url), "robots.txt")
        if status in (404, 410):
            return True, "no robots.txt"
        return False, f"robots.txt unavailable (status {status}); treated as disallowed"

    def get(self, url: str) -> FetchResult:
        hit = self.cache.get("page", url, TTL["page"])
        if hit:
            d = hit[0]
            return FetchResult(**{**d, "from_cache": True, "age_s": hit[1]})
        neg = self.cache.get("blocked", url, TTL["blocked"])
        if neg:
            return FetchResult(**{**neg[0], "from_cache": True, "age_s": neg[1]})
        ok, why = self.robots_allows(url)
        if not ok:
            res = FetchResult(url, url, 0, "", False, "robots-disallowed: " + why)
            self.cache.put("blocked", url, res.__dict__ | {"from_cache": False, "age_s": 0.0}); return res
        if not self.budget.spend("fetch"):
            return FetchResult(url, url, 0, "", False, "fetch-budget-exhausted")
        try:
            self._wait(urlparse(url).netloc)
            r = self.s.get(url, timeout=self.timeout, allow_redirects=True)
        except Exception as e:
            return FetchResult(url, url, 0, "", False, "network:" + type(e).__name__)
        ctype = r.headers.get("content-type", "")
        text = r.text[:1_500_000] if "html" in ctype or r.text[:1] == "<" else ""
        bot = r.status_code in (401, 403, 429) or "/blocked" in r.url or bool(BOT_MARKERS.search(text[:6000]))
        if bot:
            res = FetchResult(url, r.url, r.status_code, "", False, "bot-protection")
            self.cache.put("blocked", url, res.__dict__ | {"from_cache": False, "age_s": 0.0}); return res
        if r.status_code != 200 or not text:
            return FetchResult(url, r.url, r.status_code, "", False, f"http-{r.status_code}" if r.status_code != 200 else "not-html")
        res = FetchResult(url, r.url, 200, text, True)
        self.cache.put("page", url, {"url": url, "final_url": r.url, "status": 200, "text": text, "ok": True, "reason": ""})
        return res
