"""Frontend contract tests (offline, agent mocked): adapter output matches src/types/plan.ts shape; /plans job flow works; failures are shown, not hidden."""
import json, os, time
import pytest
from thyme_research import service

REAL = "/mnt/user-data/attachments/bb2a591b-8a00-5f67-bee7-5c964cb7c440/873b468b-agent_10025.json"


def fake_ok():
    return {"ok": True, "stage": "done", "notes": ["n"], "preferences_applied": {"Dinner": "Salmon"},
            "proposal": {"diet": "Omnivore", "avoid": ["Mushrooms"], "organic": True, "pantry": {"Eggs": 300.0}, "seasonings": ["Salt"], "liked": ["Salmon"]},
            "catalog": {"zip": "10025", "created_at": "2026-12-12T00:00:00Z", "stores": [{"name": "ALDI", "address": "517 East 117th Street, New York, NY 10035", "distance_km": 3.0}]},
            "plan": {"cost": 10.0, "budget": 60, "days": 1, "stores": ["ALDI · 517 East 117th Street"], "daily": [{"day": 1, "calories": 1500, "protein": 90}],
                     "meals": [{"slot": "Dinner", "name": "Salmon bowl", "ingredients": {"Salmon": 150.0}, "instructions": "Cook.", "day": 1, "cal": 500.0, "protein": 35.0}],
                     "sources": [{"store": "ALDI · 517 East 117th Street", "food": "Salmon", "packs": 2, "size_text": "per lb (sold by weight)", "cost": 10.0, "product": "Fresh Salmon Delivery or Pickup Near Me",
                                  "label": "cached (1.0h old)", "source_url": "https://x", "location_scope": "storefront-unconfirmed-region", "retrieved_at": "t"}],
                     "accounting": [{"ingredient": "Eggs", "pantry": 300.0}], "alternatives": [{"stores": "ALDI · 517 East 117th Street", "cost": 10.0, "stops": 1}], "warnings": ["w"]}}


def test_adapter_shape():
    from thyme_research.ui_adapter import to_ui
    u = to_ui(fake_ok())
    assert set(u) >= {"summary", "stores", "meals", "pantry", "alternatives", "interpretedPreferences", "priceStatus"}
    assert u["stores"][0]["items"][0]["name"] == "Fresh Salmon" and u["stores"][0]["items"][0]["quantity"] == "2 lb"
    assert u["priceStatus"] == "cached" and u["summary"]["remaining"] == 50.0 and u["stores"][0]["distance"].endswith("mi away")
    with pytest.raises(ValueError): to_ui({"ok": False, "message": "x"})


@pytest.mark.skipif(not os.path.exists(REAL), reason="real run file only in the build sandbox")
def test_adapter_on_real_agent_run():
    from thyme_research.ui_adapter import to_ui
    u = to_ui(json.load(open(REAL)))
    assert u["summary"]["total"] == 36.55 and len(u["stores"]) == 2 and len(u["meals"]) == 21 and all(i["sourceUrl"] for s in u["stores"] for i in s["items"])


def _wait(c, jid):
    for _ in range(100):
        r = c.get(f"/plans/{jid}").json()
        if r["status"] != "running": return r
        time.sleep(0.05)
    raise AssertionError("job stuck")


def test_jobs_flow_success_and_failure(monkeypatch):
    from fastapi.testclient import TestClient
    import api
    c = TestClient(api.app)
    req = {"budget": 60, "days": 3, "people": 1, "location": "10025", "maxStores": 2, "preferences": "x", "pantry": "y", "priority": "balanced"}
    def ok(z, p, pa, progress=None, **k):
        progress("step 1"); return fake_ok()
    monkeypatch.setattr(service, "plan_from_prompt", ok)
    r = _wait(c, c.post("/plans", json=req).json()["jobId"])
    assert r["status"] == "done" and r["progress"] == ["step 1"] and r["plan"]["summary"]["total"] == 10.0
    monkeypatch.setattr(service, "plan_from_prompt", lambda *a, **k: {"ok": False, "stage": "catalog", "message": "Not enough verified grocery data"})
    r = _wait(c, c.post("/plans", json=req).json()["jobId"])
    assert r["status"] == "error" and r["error"]["stage"] == "catalog" and "plan" not in r
    def boom(*a, **k): raise RuntimeError("secret AIzaSyFAKEKEY1234567890123456789012345 leaked")
    monkeypatch.setattr(service, "plan_from_prompt", boom)
    r = _wait(c, c.post("/plans", json=req).json()["jobId"])
    assert r["status"] == "error" and "AIza" not in json.dumps(r)


def test_non_nyc_location_rejected():
    from fastapi.testclient import TestClient
    import api
    c = TestClient(api.app)
    assert c.post("/plans", json={"location": "Logan Square, Chicago"}).status_code == 422
    assert c.post("/plans", json={"location": "60647"}).status_code == 422
