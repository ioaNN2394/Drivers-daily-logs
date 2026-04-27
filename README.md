# ELD Trip Planner

Property-carrying trip planner that turns three locations plus current
cycle hours into a complete operational plan: real road route, mandated
operational stops, and one or more 24-hour FMCSA-style *Driver's Daily
Logs* drawn automatically.

```
fullstack/
├── docs/             full project documentation (start here)
├── backend/          Django 6 + DRF + CORS — HOS engine + planner
├── frontend/         React 19 + Vite 8 + MapLibre GL JS
└── form.html         original FMCSA-style HTML reference
```

## Documentation

The complete project docs live in [`docs/`](docs/). Start with the
[index](docs/README.md) or jump to a topic:

| | |
|---|---|
| [Overview](docs/01-overview.md) | what this project does + MVP scope |
| [Architecture](docs/02-architecture.md) | monorepo layout + stack |
| [HOS rules](docs/03-hos-rules.md) | every implemented FMCSA rule |
| [Domain model](docs/04-domain-model.md) | entities, enums, dataclasses |
| [API reference](docs/05-api-reference.md) | endpoints, requests, responses |
| [Trip planner](docs/06-trip-planner.md) | the core algorithm |
| [Daily log rendering](docs/07-daily-log-rendering.md) | grid, remarks, totals |
| [Frontend](docs/08-frontend.md) | components, lazy-loading, virtualization |
| [Testing](docs/09-testing.md) | the 26 unit tests in detail |
| [Walkthrough](docs/10-walkthrough.md) | end-to-end worked example |
| [Deployment](docs/11-deployment.md) | Vercel + Render setup |
| [Future enhancements](docs/12-future-enhancements.md) | scoped next steps |

## Stack

- **Backend**: Python 3.13, Django 6, Django REST Framework,
  django-cors-headers, gunicorn, SQLite (Django built-ins only). Pure-
  Python HOS engine and trip planner. Geocoding via Nominatim
  (OpenStreetMap), routing via OSRM with a transparent Haversine
  fallback.
- **Frontend**: React 19 + Vite 8, MapLibre GL JS for the map,
  OpenFreeMap *Liberty* style. Lazy-loaded map and incrementally
  mounted daily-log sheets via `IntersectionObserver`.

## Run locally

### Backend

```bash
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1      # Windows PowerShell
# venv\Scripts\activate.bat      # Windows CMD
# source venv/Scripts/activate   # Git Bash / macOS / Linux
pip install -r requirements.txt
python manage.py migrate
python manage.py test api        # 26 tests should pass
python manage.py runserver       # http://localhost:8000
```

API base: `http://localhost:8000/api/`
- `GET  /api/health/`
- `GET  /api/locations/search/?q=Chi`
- `POST /api/trips/plan/`

See [docs/05-api-reference.md](docs/05-api-reference.md) for the full
contract.

### Frontend

```bash
cd frontend
npm install
cp .env.example .env             # optional: change VITE_API_URL
npm run dev                      # http://localhost:5173
```

The form has 5 preset scenarios under **Sample scenarios** that load
ready-to-submit values for short, long, cycle-exhausted, adverse and
sleeper-berth trips.

## Quick API example

`POST /api/trips/plan/`

```json
{
  "current_location": "Chicago, IL",
  "pickup_location": "Indianapolis, IN",
  "dropoff_location": "Atlanta, GA",
  "current_cycle_used_hours": 12.5,
  "driver_name": "Jane Driver",
  "carrier_name": "Acme Transport",
  "cycle_type": "70_8",
  "adverse_driving": false,
  "use_sleeper_berth": false
}
```

Response (abridged):

```json
{
  "summary": { "total_distance_miles": 715.4, "total_duration_minutes": 940, "warnings": [] },
  "route":   { "legs": [ { "from": {...}, "to": {...}, "polyline": [...] } ] },
  "stops":   [ { "kind": "PICKUP", "location": "Indianapolis, IN", "minutes": 60 } ],
  "segments":[ { "start": "...", "end": "...", "status": "DRIVING", "event": "DRIVE", "location": "Departed Chicago, IL", "miles": 184 } ],
  "daily_logs": [
    {
      "date": "2026-04-27",
      "miles_today": 540.0,
      "totals_minutes": { "OFF_DUTY": 480, "DRIVING": 600, "ON_DUTY_NOT_DRIVING": 360, "SLEEPER": 0 },
      "segments": [...],
      "remarks": [...]
    }
  ]
}
```

For a full step-by-step walkthrough with the resulting timeline, daily
logs, and rendered remarks table, see
[docs/10-walkthrough.md](docs/10-walkthrough.md).

## HOS rules implemented

| Rule | Value |
|---|---|
| Daily reset | 10 h consecutive off-duty |
| Driving window | 14 h after reset |
| Max driving / window | 11 h (or 13 h with adverse driving) |
| 30-min break | required after 8 h cumulative driving |
| Cycle limit | **70 h / 8 days** or **60 h / 7 days** (selectable) |
| 34-hour restart | auto-inserted when cycle is exhausted |
| Adverse driving | toggle: 13 h driving cap, 16 h window |
| Sleeper berth | toggle: 10 h reset and 34 h restart render as SLEEPER |
| Pickup / Dropoff | 60 min each, ON_DUTY_NOT_DRIVING |
| Fuel cadence | every 1,000 mi, 30 min ON_DUTY_NOT_DRIVING |

Out of MVP scope (documented): yard moves, personal conveyance, sleeper
berth split, short-haul exceptions, industry-specific exemptions
(Alaska, Hawaii, agricultural, oilfield, etc.). See
[docs/03-hos-rules.md](docs/03-hos-rules.md) for the complete list.

## Tests

```bash
cd backend && .\venv\Scripts\Activate.ps1
python manage.py test api       # 26 tests covering HOS, planner and API
```

Test breakdown in [docs/09-testing.md](docs/09-testing.md).

## Deployment

- **Backend** → Render (gunicorn + env vars)
- **Frontend** → Vercel (Vite preset + `VITE_API_URL`)

Step-by-step in [docs/11-deployment.md](docs/11-deployment.md).

## VSCode

If Pylance complains about `django` / `rest_framework` imports, select
the backend interpreter:
`Ctrl+Shift+P` → *Python: Select Interpreter* →
[`backend/venv/Scripts/python.exe`](backend/venv/Scripts/python.exe).

---

## License

Copyright © 2026 Johan Sebastian Quimbayo Azcarate. All rights reserved. No permission is
granted to use, copy, modify, or distribute this software without prior
written consent.
