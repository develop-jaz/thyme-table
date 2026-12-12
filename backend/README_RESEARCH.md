# Thyme Table - live grocery research (experimental, v0.3)

Existing demo (`thyme_demo_open.py`), `engine.py` and `live.py` are **unchanged**. Everything new is additive.

## Local commands (repo root, existing .env and venv)
```bash
pip install -r requirements-research.txt
python -m pytest tests -q                         # offline logic tests (NOT integration proof)

# Independent probes - run in this order; each writes probe_out/*.json (no credentials)
python -m thyme_research.probe env
python -m thyme_research.probe gemini
python -m thyme_research.probe tavily
python -m thyme_research.probe stores --zip 10025
python -m thyme_research.probe retailer trader_joes --zip 10025
python -m thyme_research.probe retailer whole_foods --zip 10025
python -m thyme_research.probe retailer target       # also: freshdirect aldi shoprite key_food lidl
python -m thyme_research.probe catalog --zip 10025   # full build + sufficiency gate; add --retailers trader_joes,aldi

# Dev UI and API
python -m streamlit run thyme_live_experimental.py
uvicorn api:app --reload --port 8000                 # docs at http://localhost:8000/docs
```
`--no-cache` forces live retrieval (spends credits). Default per-run budget: 60 Tavily searches, 40 extract URLs, 25 Gemini calls, 150 page fetches.

## Design
config/cache/models -> retailers (registry) -> stores (ZIP -> OSM) -> fetch (robots.txt, rate limit, stops at bot walls)
-> extractors (JSON-LD > microdata > meta > single-price text) -> llm (Gemini only for unstructured text; every item must appear verbatim in the source or is dropped)
-> validate (name match, size->grams, $/kg band, https URL, timestamp) -> catalog (gate) -> adapter -> unchanged engine.plan.
`service.py` is the only surface the Streamlit UI and `api.py` call; no core module imports Streamlit.

Access policy: robots.txt honored; 401/403/429/captcha pages are recorded, not retried, proxied, or re-fetched via Tavily Extract. Tavily Extract is used only for pages that load (HTTP 200) but have no prices in their HTML. Search-index snippets are lower-confidence evidence (`method` starts `search-snippet-`). No private endpoints.

Labels: `published` (public page, this run), `cached` (with age), `live` (reserved for store-specific pages; not currently assigned), `estimate` (never produced).
Gate before optimization: >=15 validated offers, >=10 foods, >=2 fully-priceable recipes per meal slot, >=1 store; otherwise planning is refused.

## NYC-wide scope
Any ZIP in the five boroughs is accepted (prefix rules in `thyme_research/nyc.py`); non-NYC ZIPs are rejected before any API call. The "nearby store" radius is borough-aware: Manhattan 6 km, Brooklyn 7, Bronx 8, Queens 10, Staten Island 12.
Try other boroughs: `python -m thyme_research.probe stores --zip 11201` (Brooklyn), `--zip 11375` (Queens), `--zip 10451` (Bronx), `--zip 10309` (Staten Island).

## Replay a saved catalog (no network)
`python -m thyme_research.replay probe_out/catalog_10025.json --budget 60 --days 7 --diet Vegan --avoid "Peanut butter"`

## Known limitations (as of the first real catalog, ZIP 10025)
- Most prices are `published` search-snippet evidence, not parsed product pages. Parsed pages (JSON-LD) came from Whole Foods and Lidl only.
- Aldi prices come largely from Instacart-style storefronts (`shop.aldi.us`, `/store/aldi/...`) whose region is unconfirmed; they are labeled `storefront-unconfirmed-region`.
- Some source URLs are search-result pages; treat as weaker provenance.
- Key Food prices: not retrievable (bot protection / no prices in HTML). FreshDirect delivery coverage is unconfirmed.
- The engine's nutrition table assumes one form per food (e.g. dry lentils); a cooked/steamed product of the same name would mis-state nutrition.

# v0.4 — Prompt-centered planning (NEW, offline-tested only)

The user types free text (preferences + pantry). **Gemini plans; code verifies.**

```
free text -> Gemini proposes diet/avoid/foods/recipes (JSON, validated; never prices or nutrition)
          -> USDA FoodData Central nutrition per food (foods with no match are DROPPED, not guessed)
          -> real-price catalog for exactly those foods (Tavily/JSON-LD/Gemini-verified; provenance on every offer)
          -> sufficiency gate  -> recipes restricted to priced/owned foods -> unchanged SciPy optimizer
```
Any stage failing returns `{ok:false, stage, message}`; nothing is substituted.

## Setup
1. Free USDA key: https://fdc.nal.usda.gov/api-key-signup then add `FDC_API_KEY=...` to `.env` (without it the shared `DEMO_KEY` is used, ~30 lookups/hour, which is too low for a full plan).
2. `pip install -r requirements-research.txt`

## Commands (run in order; send me the `probe_out/*.json` files)
```
python -m pytest tests -q
python -m thyme_research.probe usda
python -m thyme_research.probe planner
python -m thyme_research.probe planner --prefs "pescatarian, love salmon, mango and avocado"
python -m thyme_research.probe agent --zip 10025 --prefs "Organic where possible. I like salmon and mango. No mushrooms." --pantry "Half a dozen eggs, rice, salt"
python -m streamlit run thyme_live_experimental.py
uvicorn api:app --port 8000        # POST /v1/plan {zip, prefs, pantry, budget, days, ...}
```
`/v1/plan` now takes free text (`prefs`, `pantry`) and returns the agent result.
The older structured flow (`/v1/catalog`, `service.plan_from_catalog`) is unchanged.

# v0.5 — Bolt React frontend connection
Backend contract (used by the Bolt UI): `POST /plans` (body = the UI's PlanningRequest) -> `{jobId}`; `GET /plans/{jobId}` -> `{status: running|done|error, progress: [...], plan?: PlanResponse, error?: {stage, message}}`.
A fresh research run takes minutes, so the UI polls; repeat runs use the cache and are much faster. Non-NYC locations get HTTP 422 with a plain-language message.
Demo prep: run the exact demo inputs once beforehand (warms `.thyme-research-cache.sqlite`), then demo with the same inputs.
