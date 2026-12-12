# Thyme Table v0.2.3
Gemini text generation and Tavily basic search. No Google grounding.
Copy .env.example to .env and set both keys. Install requirements and run `python -m streamlit run app.py`.
Official retailer search snippets are extracted by Gemini; URLs are checked against retrieved evidence, but prices, locations and package sizes are not independently verified. Missing distances are displayed as unavailable and excluded from distance penalties. Up to 11 searches per uncached plan; search cache lasts 24 hours. Session cache reuses interpreted preferences and extracted offers for budget changes. No synthetic fallback. Live API integration not tested by developer.

v0.2.4: individual product searches (up to 40 plus one store search), storefront sources, price-string checks, catalog-first final recipe generation, coverage errors and progress. Search cache persists 24 hours in SQLite. Distances still rely on supported search evidence; no routing. Live APIs not tested in development. Prices are estimates and stock unconfirmed.
