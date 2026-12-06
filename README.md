# Weather-aware truck routing

A React + Django web app that helps a truck driver pick the safest route. Enter an origin, a destination, a
departure time and a load weight. The app builds **3 route options**, reads the forecast at the truck's
**estimated arrival time** at checkpoints every 10 / 25 / 50 miles, scores the weather risk, **recommends the
best route** and shows everything on a map with a **0-48 hour weather heatmap**.

![Dallas to Atlanta: three routes, risk-coloured checkpoints, heatmap and a checkpoint popup](docs/screenshot.jpg)

- **Backend:** Django 6.1 + Django REST Framework (`backend/`), no database
- **Frontend:** React + Vite + TypeScript, MapLibre GL (`frontend/`)
- **Free APIs, no card needed:** OpenRouteService (routing), Open-Meteo (weather), Photon (place search),
  OpenFreeMap (basemap tiles)

## Run it locally

You need Python 3.12+, Node 20+, and a free OpenRouteService key (https://account.heigit.org/login).

```bash
# 1. Backend  ->  http://127.0.0.1:8000
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then put your key in ORS_API_KEY
python manage.py runserver

# 2. Frontend (new terminal)  ->  http://localhost:5173
cd frontend
npm install
cp .env.example .env.local    # VITE_API_URL=http://127.0.0.1:8000
npm run dev
```

Tests (no internet needed, routing and weather are mocked): `cd backend && python manage.py test`

### Environment variables

| Variable | Where | Required | Purpose |
|---|---|---|---|
| `ORS_API_KEY` | backend | yes | Free OpenRouteService key. Without it the API answers with a clear 503. |
| `ORS_PROFILE` | backend | no | `driving-hgv` (truck, default) or `driving-car` |
| `DJANGO_SECRET_KEY` | backend | production | Falls back to an insecure dev value |
| `DJANGO_DEBUG` | backend | production | `1` by default, set `0` in production |
| `DJANGO_ALLOWED_HOSTS` | backend | production | Comma-separated host names |
| `CORS_ALLOWED_ORIGINS` | backend | production | Comma-separated frontend origins (dev default: `localhost:5173`) |
| `VITE_API_URL` | frontend | yes | Where the API runs |

Keys live in environment variables only. `.env` is git-ignored; `.env.example` shows the names.

## How it works

```
form -> POST /api/plan/ ->  3 routes (OpenRouteService, truck profile)
                            checkpoints every N miles, ETA from the route's own step times
                            ONE batched Open-Meteo call for checkpoints + heatmap grid
                            risk per checkpoint -> miles by risk level -> ranking -> reason
                            heatmap levels for hours 0-48 in the same response
     <- one JSON payload; the slider then works fully in the browser (no network call)
```

```
backend/planner/
  domain/        pure Python, no Django, no network: risk.py (rules), ranking.py, geo.py, alternatives.py, grid.py
  integrations/  the only code that talks to outside APIs: ors.py, openmeteo.py, photon.py
  services/      routes.py (3 routes), weather.py (cached forecasts), plan_service.py (the use case)
  api/           HTTP only: serializers, views, urls
frontend/src/    api.ts, types.ts, risk.ts and components/ (TripForm, PlaceInput, RouteCards, MapView, HeatControls, Legend)
```

### The 3 routes

OpenRouteService can return alternative routes, but it refuses them for trips over 100 km, so a long trip such
as Chicago -> Denver cannot get 3 routes from one call (tested). OSRM's public server returned only 2 routes and has
no truck profile. So: **route 1 is the direct truck route, routes 2 and 3 are the same truck router sent through a
real city on each side of the straight line** (for example via Cedar Rapids and via Topeka for Chicago -> Denver).
Highways between big cities are what a driver would really consider. A detour is dropped if it is more than 60%
longer than the direct route or shares 90% of its road with another route; then the next candidate city is tried.
That is 3 routing calls in parallel (up to 5 in rare cases), cached per origin and destination.

### Checkpoints and ETAs

A checkpoint is placed every N miles along the route, plus the destination. The ETA of each one is the departure
time plus the travel time of the route **up to that point**, taken from the routing API's own step durations and
interpolated between steps. It is not a straight-line guess.

### Risk scoring

Levels are numbers: 0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel. A checkpoint's level is the **worst of
wind, rain and snow**, and then the **load rules** are applied on top:

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25-34 | 35-44 | 45-54 | >= 55 |
| Rain (in/hr) | < 0.10 | 0.10-0.25 | 0.25-0.50 | 0.50-1.00 | >= 1.00 |
| Snow (in/hr) | < 0.5 | 0.5-1.0 | 1.0-2.0 | 2.0-3.0 | >= 3.0 |

Load rules: wind >= 55 -> No Travel for any load. Wind 45-54 with a load **over** 30,000 lb -> No Travel.
Wind 35-44 with a load **over** 40,000 lb -> Severe (the level never goes down, it only goes up).

**Boundary rule.** The table is ambiguous at the edges (0.25 appears in two rain ranges). One rule is used
everywhere, in the code, the tests and the UI: **every range includes its lower bound**, so a reading equal to a
threshold is in the higher level. Wind 25 is Moderate, rain 0.25 is High. The table's ">1.00" and ">3.0" are read
as ">= 1.00" and ">= 3.0" so all three conditions follow the same rule. The load rules say "over", so exactly
30,000 or 40,000 lb does not trigger them.

**Miles by risk.** Each checkpoint's level covers the miles since the previous checkpoint (the first covers the
miles from the start), so the segments add up to the whole route. **Average risk** is the distance-weighted average
level (0-4).

### Recommendation

Routes are ranked by, in this exact order: **(0) any No Travel miles go last**, then **fewest Severe miles**,
**fewest High miles**, **lowest average risk**, **shortest travel time**. Step 0 is an addition to the company's four
criteria: a route through No Travel weather must never win. Miles are compared to 0.1, average risk to 0.01 and time to
the minute, so float noise cannot decide a tie. The app also returns a one-line reason such as
"Route C: 0 severe miles vs 25 on Route A, only 1 h 8 min slower than the fastest (Route A)."

### Heatmap

A grid of at most 120 points is built around all three routes (cells grow if the corridor needs more). The risk
level for **every point and every hour from 0 to 48 after departure** comes back inside the plan response, so the slider
runs fully in the browser. MapLibre's native `heatmap` layer is used, and moving the slider only calls
`setData` on that layer: the map is never rebuilt. The heatmap uses the load weight you entered, so the load rules
show up on it.

## API

`POST /api/plan/`

```json
{ "origin": {"lat": 41.8781, "lng": -87.6298, "label": "Chicago, IL"},
  "destination": {"lat": 39.7392, "lng": -104.9903, "label": "Denver, CO"},
  "departure": "2026-12-07T14:00:00Z", "load_lb": 42000, "interval_miles": 25 }
```

Returns `routes` (distance, time, miles by level, average risk, shape, checkpoints with ETA, wind, rain, snow
and level), `recommendation` (route id and reason), `heatmap` (points and a level per hour), `warnings` and
`meta` (cache flag, timings). Errors are `{"error": "..."}` with 400 (bad input), 422 (no drivable route),
502/503 (routing or weather service problem, missing key, rate limit).

`GET /api/geocode/?q=denv` - US place suggestions (Photon). `GET /api/health/` - liveness.

## Performance, caching and quotas

- Routes are cached per origin/destination (24 h), forecasts per snapped point (30 min), whole plans per input
  (15 min). A repeat search answers in about 1 ms; a different departure time or load reuses the cached routes and forecasts.
- Weather is requested in **one batched call** (up to 300 coordinates per request). Points are snapped to 0.1 degree
  (about the size of the weather model's own cells), so neighbouring checkpoints and the three routes share points.
- Measured: Chicago -> Denver first search about 5-6 s (routing 3-4.5 s, weather about 1.3 s, our own code under 40 ms).
  Every request logs its timings and returns them in `meta.timings_ms`.
- Free-tier limits: Open-Meteo allows 600 coordinate-calls a minute and a plan uses about 90-230, so two long
  uncached trips within one minute can hit the limit. The app then says so and asks to retry. OpenRouteService allows
  40 requests a minute and 2,000 a day; a plan uses 3.

## Deploy on Railway

Both parts deploy from this one repo as two Railway services. Railway gives trial credit and then charges a small
monthly fee, so check its pricing page first. (Vercel also works for the frontend: `frontend/vercel.json` is included.)

1. **API service:** New Project > Deploy from GitHub repo > pick this repo. In the service's **Settings > Root
   Directory** enter `backend`. Under **Variables** add:
   `ORS_API_KEY` (your free key), `DJANGO_SECRET_KEY` (any long random string), `DJANGO_DEBUG=0`,
   `DJANGO_ALLOWED_HOSTS=.up.railway.app`. Under **Settings > Networking** click **Generate Domain**.
   Start command and Python version come from `backend/railway.json` and `backend/.python-version`.
2. **Frontend service:** in the same project, New > GitHub Repo > the same repo, **Root Directory** `frontend`.
   Variable: `VITE_API_URL=https://<api-domain>.up.railway.app` (set it before the first build, it is baked in at build
   time). Generate a domain.
3. Back on the API service add `CORS_ALLOWED_ORIGINS=https://<frontend-domain>.up.railway.app` (no trailing slash)
   and let it redeploy.
4. Open the frontend URL and run a search. `GET <api-domain>/api/health/` should answer `{"status":"ok"}`.

## Assumptions and known limitations

- **Time zones.** The departure is entered in the browser's local time and sent as UTC. All times shown (ETAs,
  heatmap time) are in the browser's local zone. Weather is looked up in UTC.
- **Forecast range.** Open-Meteo reaches about 16 days. A checkpoint whose ETA is beyond that shows "No forecast" and is
  left out of the average risk instead of being guessed; a warning explains it. Departures more than 15 days
  ahead are rejected.
- **Weather variables.** Wind is the 10 m sustained wind (not gusts). Rain is rain plus showers for that hour (in/hr).
  Snow is the hour's snowfall in inches of snow (not water equivalent). The nearest forecast hour is used for each ETA.
- **Detour routes are built, not native alternatives** (see above), so they can share long stretches of road, and a trip
  with no suitable cities may return fewer than 3 routes (a warning is shown).
- **Truck profile is slower**: the first search of a trip takes a few seconds. `ORS_PROFILE=driving-car` is faster.
- **Lower 48 states only.** Place search and validation are limited to the contiguous US.
- Photon is a public demo server: autocomplete is debounced and cached to keep the load light.
- The route line is simplified (about 0.14 mile tolerance) before it is sent to the map; checkpoints use the full line.
