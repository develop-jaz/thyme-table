"""Wiring tests (offline): API and Streamlit call service.plan_from_prompt and surface failures honestly. Agent is mocked."""
import os
from thyme_research import service

FAIL = {"ok": False, "stage": "catalog", "message": "Not enough verified grocery data to plan: x. Optimization was NOT attempted and no substitute prices were used.", "notes": []}


def test_api_plan_routes_to_agent_and_returns_failure(monkeypatch):
    from fastapi.testclient import TestClient
    import api
    seen = {}
    monkeypatch.setattr(service, "plan_from_prompt", lambda z, p, pa, **k: seen.update(z=z, p=p, pa=pa, k=k) or FAIL)
    c = TestClient(api.app)
    r = c.post("/v1/plan", json={"zip": "10025", "prefs": "I love salmon", "pantry": "eggs"})
    assert r.status_code == 200 and r.json()["ok"] is False and seen["p"] == "I love salmon" and seen["pa"] == "eggs"
    assert c.post("/v1/plan", json={"zip": "90210"}).status_code == 422


def test_streamlit_shows_failure_without_prices(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("GEMINI_API_KEY", "x"); monkeypatch.setenv("TAVILY_API_KEY", "x")
    monkeypatch.setattr(service, "plan_from_prompt", lambda *a, **k: FAIL)
    at = AppTest.from_file(os.path.join(os.path.dirname(__file__), "..", "thyme_live_experimental.py"), default_timeout=30).run()
    assert not at.exception
    at.button[0].click().run()
    assert not at.exception, at.exception
    assert any("no substitute" in e.value.lower() for e in at.error)
