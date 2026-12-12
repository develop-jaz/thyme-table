"""Thin FastAPI wrapper for the future React/TypeScript (Bolt) frontend.  Run: uvicorn api:app --reload --port 8000
All logic lives in thyme_research.service; this file only maps HTTP <-> functions."""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import threading, time, uuid
from thyme_research import service
from thyme_research.stores import find_stores
from thyme_research.retailers import PRIORITY

app = FastAPI(title="Thyme Table research API", version="0.4-experimental")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"], allow_methods=["*"], allow_headers=["*"])


class CatalogReq(BaseModel):
    zip: str = Field(pattern=r"^\d{5}$", description="Any NYC ZIP (all five boroughs)")
    retailers: list[str] | None = None
    foods: list[str] | None = None
    use_cache: bool = True


@app.get("/health")
def health(): return {"ok": True}


@app.get("/v1/retailers")
def retailers(): return service.list_retailers()


@app.post("/v1/catalog")
def catalog(req: CatalogReq):
    from thyme_research.nyc import borough_for_zip
    if not borough_for_zip(req.zip):
        raise HTTPException(422, f"{req.zip} is not a NYC ZIP code")
    try:
        return service.research_catalog(req.zip, req.retailers, req.foods, use_cache=req.use_cache).to_dict()
    except Exception as e:
        from thyme_research.config import redact
        raise HTTPException(502, redact(e)[:300])


class PlanReq(BaseModel):
    zip: str = Field(pattern=r"^\d{5}$")
    prefs: str = Field("", description="Free-text preferences / restrictions, exactly as typed by the user")
    pantry: str = Field("", description="Free-text list of what the user already owns")
    budget: float = 60; days: int = Field(7, ge=1, le=7); people: int = Field(1, ge=1, le=6); calories: int = 1400; protein: int = 100
    max_stores: int = Field(2, ge=1, le=3); priority: str = "Balanced"; retailers: list[str] | None = None; use_cache: bool = True


@app.post("/v1/plan")
def plan(req: PlanReq):
    """Prompt-centered plan. Failures are returned as {ok:false, stage, message} (HTTP 200) so the UI can show exactly why nothing was planned."""
    from thyme_research.nyc import borough_for_zip
    from thyme_research.config import redact
    if not borough_for_zip(req.zip):
        raise HTTPException(422, f"{req.zip} is not a NYC ZIP code")
    try:
        return service.plan_from_prompt(req.zip, req.prefs, req.pantry, budget=req.budget, days=req.days, people=req.people, calories=req.calories,
                                        protein=req.protein, max_stores=req.max_stores, priority=req.priority, retailers=req.retailers, use_cache=req.use_cache)
    except Exception as e:
        raise HTTPException(502, redact(e)[:300])



# ---------------------------------------------------------------- frontend (Bolt) contract: POST /plans -> {jobId}; GET /plans/{jobId} -> status/progress/plan
class UiPlanReq(BaseModel):
    budget: float = 60; days: int = Field(7, ge=1, le=7); people: int = Field(1, ge=1, le=6); calories: float | None = None; protein: float | None = None
    location: str = ""; maxStores: int = Field(2, ge=1, le=3); preferences: str = ""; pantry: str = ""; priority: str = "balanced"


JOBS: dict[str, dict] = {}
_LOCK = threading.Lock()


def _run_job(job_id: str, req: UiPlanReq, zip_code: str):
    from thyme_research.config import redact
    from thyme_research.ui_adapter import PRIORITY, to_ui
    job = JOBS[job_id]
    def progress(m):
        with _LOCK: job["progress"].append(redact(m))
    try:
        res = service.plan_from_prompt(zip_code, req.preferences, req.pantry, budget=req.budget, days=req.days, people=req.people, calories=int(req.calories or 0),
                                       protein=int(req.protein or 0), max_stores=req.maxStores, priority=PRIORITY.get(req.priority, "Balanced"), progress=progress)
        with _LOCK:
            if res["ok"]: job.update(status="done", plan=to_ui(res))
            else: job.update(status="error", error={"stage": res["stage"], "message": res["message"]})
    except Exception as e:                                   # never leak keys or stack traces
        with _LOCK: job.update(status="error", error={"stage": "server", "message": redact(e)[:300]})


@app.post("/plans", status_code=202)
def create_plan(req: UiPlanReq):
    from thyme_research.nyc import borough_for_zip
    from thyme_research.ui_adapter import zip_from_location
    z = zip_from_location(req.location)
    if not z or not borough_for_zip(z):
        raise HTTPException(422, "Enter a New York City ZIP code (Manhattan, Brooklyn, Queens, the Bronx or Staten Island). Other areas aren't supported yet.")
    with _LOCK:
        for k in [k for k, v in JOBS.items() if time.time() - v["created"] > 3600]: JOBS.pop(k, None)
        job_id = uuid.uuid4().hex
        JOBS[job_id] = {"status": "running", "progress": [], "created": time.time()}
    threading.Thread(target=_run_job, args=(job_id, req, z), daemon=True).start()
    return {"jobId": job_id}


@app.get("/plans/{job_id}")
def get_plan(job_id: str):
    with _LOCK:
        job = JOBS.get(job_id)
        if not job: raise HTTPException(404, "Unknown or expired plan job.")
        return {k: v for k, v in job.items() if k != "created"}
