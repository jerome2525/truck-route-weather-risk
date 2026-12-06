# CLAUDE.md - Weather-aware truck routing (Spotter Full Stack take-home)

Read this first. Human docs are in `README.md`; this is the agent hand-off.

## What this is
Take-home for a Full Stack Developer role. React + Django app: user enters origin, destination, departure time and
load weight; the app builds 3 routes, samples weather every 10/25/50 miles at the truck's ETA, scores risk, recommends
a route, and shows routes, checkpoints, ETAs and a 0-48 h weather heatmap on a map. Grading: 40% routes/weather/risk/
recommendation logic, 40% UI/map/heatmap smoothness, 15% code quality, 5% docs + walkthrough. Prioritise correctness
and clarity over extra features. Limit was 4 days / 16 work hours. Deliverables: GitHub repo, hosted app, 5-10 min Loom.

## Status
- DONE: backend (51 tests, `cd backend && python manage.py test`), frontend, README, railway.json (backend + frontend), vercel.json (optional).
- VERIFIED LIVE (2026-12-06): Chicago->Denver, Dallas->Atlanta (real severe/no-travel weather), Chicago->Cleveland.
  Browser flow checked in headless Chrome: autocomplete, submit, 3 cards, heatmap slider, popup, toggle, offline error.
- NOT DONE: GitHub remote/push (user creates the repo), hosted deployment (needs the user's Render/Vercel accounts),
  Loom recording. No frontend unit tests (backend has the required risk/ranking/API tests).
- `backend/.env` holds the user's ORS key (gitignored). Never print or commit it.

## Run
```
cd backend && source .venv/bin/activate && python manage.py runserver 8000     # or 8001 if 8000 is taken
cd frontend && npm run dev                                                      # needs frontend/.env.local VITE_API_URL
```

## Architecture (dependencies point inward: api -> services -> domain)
- `backend/planner/domain/` pure Python, no Django/network: `risk.py` (levels, thresholds, load rules, miles by level),
  `ranking.py` (order + reason text), `geo.py` (RouteGeometry: miles + ETA interpolation, checkpoints, RDP),
  `alternatives.py` (via-city candidates), `grid.py` (heatmap grid).
- `backend/planner/integrations/` only code that calls outside APIs: `ors.py`, `openmeteo.py`, `photon.py`.
- `backend/planner/services/` `routes.py` (3 routes), `weather.py` (cached forecasts, `snap`), `plan_service.py` (use case).
- `backend/planner/api/` HTTP only. Endpoints: `POST /api/plan/`, `GET /api/geocode/`, `GET /api/health/`. No auth, no DB.
- `frontend/src/` React + Vite + TS + MapLibre 6. `MapView.tsx` creates the map once; later changes only call
  `setData` / `setPaintProperty` (never rebuild). The slider swaps the heat source data client-side.

## Decisions you must not silently undo
- **Boundary rule: lower bound inclusive everywhere** (wind 25 = Moderate, rain 0.25 = High, rain 1.00 and snow 3.0 =
  No Travel). Load rules use strict ">" (30,000 / 40,000 lb do not trigger). Tests pin every boundary.
- **Ranking order**: any No Travel miles last (our addition, not in the company's 4 criteria), then Severe miles, High
  miles, average risk, time. Values are rounded before comparing (0.1 mi, 0.01 risk, 1 min).
- **3 routes = direct ORS driving-hgv + a detour through a real city on each side** (`via_cities.csv`, 354 US cities
  100k+). ORS alternative_routes is capped at 100 km and OSRM gave only 2 routes (tested in Step 0).
- **ETA** comes from ORS step durations interpolated by distance (`knots` in `ors.py`), never straight-line.
- **Weather**: ONE batched Open-Meteo call for checkpoints + heatmap grid. Points snapped to 0.1 deg (`weather.snap`);
  grid capped at 120 points; forecast window fixed (yesterday .. today+3/7/15) for cache hits. Reason: Open-Meteo free
  tier = 600 coordinate-calls/minute (we hit 429 at ~500 points per plan before this). Don't raise the cap casually.
- Rain = rain + showers; snow = snowfall (inches/hr); wind = sustained 10 m. Units requested as mph and inch.
- No forecast for an ETA (beyond ~16 days) -> level `null`, "No forecast", excluded from the average, warning added.
- Heatmap levels use -1 for "no forecast"; the heatmap includes the load rules (it depends on load weight).
- Departure is local browser time -> UTC ISO; all displayed times use the browser's zone.
- MapLibre 6 needs `setWorkerUrl(workerUrl)` with `import ... from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'`
  (it finds its worker through a path bundlers cannot see). Without it the map is blank in dev and build.
- Photon needs a User-Agent header (403 without). ORS base URL is `https://api.heigit.org/openrouteservice/v2/directions`
  (the old api.openrouteservice.org host is gone, 410). ORS geocoding is gone too.
- Swagger was deliberately NOT added here (the React app is the demo).

## Gotchas
- Tests mock `planner.services.routes.fetch_route` and `planner.services.weather.fetch_hourly` (patch where used).
- `DATABASES = {}`: tests use `SimpleTestCase`; don't add models.
- In dev `window.__map` is exposed (DEV only) so browser checks can project coordinates to pixels.
- Project #1 (fuel route API) is a separate repo in `../backend-django-test`; it may still hold port 8000.

## Next steps
1. User creates the GitHub repo (suggested name `truck-route-weather-risk`); add remote, push `main`.
2. Deploy on Railway (user's choice): two services from one repo, root dirs `backend` and `frontend`; steps are in README "Deploy on Railway".
   Env: backend `ORS_API_KEY`, `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS=.up.railway.app`, `CORS_ALLOWED_ORIGINS`; frontend `VITE_API_URL` (build time).
   Railway has no permanent free plan (trial credit): the user decided to use it.
3. Re-check a bad-weather demo trip right before recording (forecasts change hourly), then record the Loom.
