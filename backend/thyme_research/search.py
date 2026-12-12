"""Tavily wrapper: cached, budgeted, errors redacted."""
from __future__ import annotations
import os
from .cache import Cache, digest
from .config import Budget, TTL, redact


class TavilyError(RuntimeError):
    pass


class Tavily:
    def __init__(self, cache: Cache, budget: Budget):
        self.cache, self.budget, self._c = cache, budget, None

    def _client(self):
        if self._c is None:
            from tavily import TavilyClient
            self._c = TavilyClient(api_key=os.environ["TAVILY_API_KEY"])
        return self._c

    def search(self, query: str, domains: list, max_results: int = 10):
        """-> (records, cache_age_s or None when fresh). Records: {url,title,content}."""
        key = digest(query, sorted(domains), max_results)
        hit = self.cache.get("search", key, TTL["search"])
        if hit:
            return hit[0], hit[1]
        if not self.budget.spend("tavily_search"):
            raise TavilyError("tavily search budget exhausted")
        try:
            r = self._client().search(query, search_depth="basic", max_results=max_results, include_domains=domains, auto_parameters=False)
        except Exception as e:
            raise TavilyError(type(e).__name__ + ": " + redact(e)[:200])
        recs = [{"url": x["url"], "title": x.get("title", ""), "content": (x.get("content") or "")[:3500]} for x in r.get("results", []) if x.get("url", "").startswith("https://")]
        self.cache.put("search", key, recs)
        return recs, None

    def extract(self, urls: list):
        """-> {url: raw_content}. Per-URL cache; one API call per <=5 uncached URLs."""
        out, todo = {}, []
        for u in urls:
            hit = self.cache.get("extract", u, TTL["extract"])
            if hit:
                out[u] = hit[0]
            else:
                todo.append(u)
        for i in range(0, len(todo), 5):
            chunk = todo[i:i + 5]
            if not self.budget.spend("tavily_extract_urls", len(chunk)):
                break
            try:
                r = self._client().extract(urls=chunk)
            except Exception as e:
                raise TavilyError(type(e).__name__ + ": " + redact(e)[:200])
            for x in r.get("results", []):
                txt = (x.get("raw_content") or "")[:60000]
                out[x["url"]] = txt
                self.cache.put("extract", x["url"], txt)
        return out
