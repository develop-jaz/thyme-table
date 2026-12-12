"""Environment, credential redaction, shared budgets."""
from __future__ import annotations
import os, re, threading
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()
UA = "ThymeTableResearch/0.3 (+personal prototype; honors robots.txt; no bot-protection bypass)"
CACHE_PATH = os.getenv("THYME_RESEARCH_CACHE", ".thyme-research-cache.sqlite")
SECRET_ENV = ("GEMINI_API_KEY", "TAVILY_API_KEY", "FDC_API_KEY")

# Cache lifetimes (seconds)
TTL = {"search": 86400, "extract": 86400, "page": 86400, "blocked": 21600, "robots": 86400,
       "geocode": 30 * 86400, "usda": 90 * 86400, "plan": 7 * 86400, "stores": 7 * 86400, "gemini": 7 * 86400}


def redact(x) -> str:
    s = str(x)
    for k in SECRET_ENV:
        v = os.getenv(k)
        if v:
            s = s.replace(v, "[redacted]")
    return re.sub(r"AIza[0-9A-Za-z_\-]{20,}|tvly-[0-9A-Za-z_\-]{10,}", "[redacted]", s)


def gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


@dataclass
class Budget:
    """Hard per-run API ceilings so free tiers are not exhausted."""
    tavily_search: int = 110
    tavily_extract_urls: int = 40
    gemini: int = 60
    fetch: int = 150
    used: dict = field(default_factory=lambda: {"tavily_search": 0, "tavily_extract_urls": 0, "gemini": 0, "fetch": 0})
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def spend(self, kind: str, n: int = 1) -> bool:
        with self._lock:
            if self.used[kind] + n > getattr(self, kind):
                return False
            self.used[kind] += n
            return True
