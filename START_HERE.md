# Thyme Table: full project snapshot (2026-12-11)

backend/   Python: original demo + engine (unchanged) + thyme_research/ + api.py (FastAPI) + tests
frontend/  Bolt React/TypeScript UI, connected to the backend (POST /plans, GET /plans/{jobId})

NOT included: backend/.env (your API keys), .venv, caches. Recreate backend/.env with:
  GEMINI_API_KEY=...
  TAVILY_API_KEY=...
  FDC_API_KEY=...        (free: https://fdc.nal.usda.gov/api-key-signup)
(.env.example shows the names.)

Backend:
  cd backend && python -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt -r requirements-research.txt
  python -m pytest tests -q          # 57 passed
  python -m uvicorn api:app --port 8000
Frontend:
  cd frontend && cp .env.example .env && npm install && npm run dev   # http://localhost:5173
Dev UI (optional): python -m streamlit run thyme_live_experimental.py
More: backend/README_RESEARCH.md
