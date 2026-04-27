# ELD Trip Planner — Full-stack monorepo

Property-carrying trip planner that turns three locations plus current cycle
hours into a complete operational plan: route, mandated stops (pickup,
dropoff, fuel, breaks, overnight rests) and one or more 24-hour
*Driver&rsquo;s Daily Logs* drawn automatically.

```
fullstack/
├── docs/DESIGN.md         Phase-0..5 design contract (rules, model, API)
├── backend/               Django 6 + DRF + CORS — HOS engine + planner
└── frontend/              React + Vite + Leaflet — inputs, map, daily logs
```

## Stack

- **Backend**: Python 3.13, Django 6, Django REST Framework, django-cors-headers, SQLite. Pure-Python HOS engine and trip planner. Geocoding via Nominatim (OpenStreetMap), routing via haversine + average speed (provider-agnostic interface).
- **Frontend**: React 19 + Vite 8, react-leaflet for the map, no state library (local hooks).
- **Domain**: see [docs/DESIGN.md](docs/DESIGN.md).

## Running locally

### Backend

```bash
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1      # Windows (PowerShell)
# venv\Scripts\activate.bat      # Windows (CMD)
# source venv/Scripts/activate   # Windows (Git Bash) / macOS / Linux
pip install -r requirements.txt
python manage.py migrate
python manage.py test api        # 16 tests should pass
python manage.py runserver
```

API base: `http://localhost:8000/api/`
- `GET  /api/health/`
- `POST /api/trips/plan/`

### Frontend

```bash
cd frontend
npm install
cp .env.example .env             # optional: change VITE_API_URL
npm run dev
```

App: `http://localhost:5173/`

## API example

`POST /api/trips/plan/`

```json
{
  "current_location": "Chicago, IL",
  "pickup_location": "Indianapolis, IN",
  "dropoff_location": "Atlanta, GA",
  "current_cycle_used_hours": 12.5,
  "driver_name": "Jane Driver",
  "carrier_name": "Acme Transport"
}
```

Response (abridged):

```json
{
  "summary": { "total_distance_miles": 715.4, "total_duration_minutes": 940, "warnings": [] },
  "route":   { "legs": [ { "from": {...}, "to": {...}, "polyline": [...] } ] },
  "stops":   [ { "kind": "PICKUP", "location": "Indianapolis, IN", "minutes": 60 } ],
  "segments":[ { "start": "...", "end": "...", "status": "DRIVING", ... } ],
  "daily_logs": [
    { "date": "2026-04-27", "miles_today": 540.0,
      "totals_minutes": { "OFF_DUTY": 480, "DRIVING": 600, "ON_DUTY_NOT_DRIVING": 360, "SLEEPER": 0 },
      "segments": [...], "remarks": [...] }
  ]
}
```

## HOS rules implemented (MVP)

| Rule                 | Value                                  |
|----------------------|----------------------------------------|
| Daily reset          | 10h consecutive off-duty               |
| Driving window       | 14h after reset                        |
| Max driving / window | 11h                                    |
| 30-min break         | required after 8h cumulative driving   |
| Cycle limit          | 70h / 8 days (rolling) **or** 60h / 7 days (selectable) |
| 34-hour restart      | auto-inserted when cycle is exhausted  |
| Adverse driving      | toggle: 13h driving cap, 16h window    |
| Sleeper berth        | toggle: 10h reset & 34h restart render as SLEEPER |
| Pickup / Dropoff     | 1h each, ON_DUTY_NOT_DRIVING           |
| Fuel cadence         | every 1,000 mi, 30 min ON_DUTY_NOT_DRIVING |

## Implemented assumptions

- **Single property-carrying driver**, no co-driver, no team driving.
- **Home-terminal time base = UTC** by default. Every log row, grid X
  position and remark hour uses UTC consistently, even when the trip
  crosses other zones (FMCSA §395.8(f)(1)).
- **Pickup and dropoff durations are fixed at 60 minutes each** as
  `ON_DUTY_NOT_DRIVING`, satisfying the 30-min break automatically when
  consecutive (FMCSA §395.3(a)(3)(ii)).
- **Fuel stops are inserted every 1,000 cumulative miles** at 30 minutes
  `ON_DUTY_NOT_DRIVING`. They also satisfy the 30-min break when the
  break counter is at 8h.
- **Average road speed of 55 mph** is used only as a fallback when OSRM
  cannot return a real duration; real-road distance from OSRM still
  drives the time math when available.
- **Routing uses OSRM** (real road geometry) by default with a
  transparent **haversine fallback**. A warning is surfaced when the
  fallback is used.
- **Geocoding uses Nominatim**. The `/api/locations/search/` endpoint
  proxies it for the autocomplete combo box.
- **Cycle counter is rolling** but does not roll back within a single
  trip. Trips spanning more than 8 days are not modeled (out of scope).
- **The 34-hour restart is automatic** when the cycle is exhausted at
  start or mid-trip; it never blocks the planner.
- **Daily logs total exactly 1440 minutes** via largest-remainder
  rounding of per-status totals to 15-minute increments.
- **Remarks** are generated automatically from each duty-status change
  in the timeline, with `City, ST` as the location and a description of
  the new state.

## Known limitations

- **No turn-by-turn instructions**. We use OSRM's `overview=full` line
  geometry but not `steps=true`, so `near {City, ST}` is the most
  precise label for in-leg events. Adding step parsing would let labels
  become `I-65 N near Louisville, KY`.
- **No yard moves, no personal conveyance** (need explicit driver
  logging that does not fit the trip-planner model).
- **No 16-hour short-haul exception, no 150-mile CDL/non-CDL short-haul
  exception, no sleeper-berth split 7/3 or 8/2** (out of MVP scope).
- **No industry-specific exemptions** (Alaska, Hawaii, agricultural,
  oilfield, drive-away, retail December, school bus, government,
  utility, emergency relief, etc.).
- **No persistence**. Trip plans are computed on demand and not stored;
  the SQLite database is only used for Django's built-in tables.
- **No authentication**. The app is single-tenant.
- **Free public OSRM and Nominatim instances are rate-limited**. For
  production, host your own or switch providers behind the same
  `Geocoder` / `Router` interfaces.

## Architecture notes

- `backend/api/domain/` is framework-agnostic Python: `hos.py` is the rule engine, `planner.py` walks the timeline, `daily.py` splits at home-terminal midnight, `routing.py` is the pluggable map provider.
- `backend/api/views.py` is a thin DRF layer on top of the domain.
- `frontend/src/components/DailyLogSheet/` ports the original `form.html` paper sheet to a parametrizable React component that renders the duty line as an SVG path computed from the API response.
- The frontend never recomputes HOS rules — the backend is the single source of truth.

## VSCode

If Pylance complains about `django` / `rest_framework` imports, select the
backend interpreter: `Ctrl+Shift+P` → *Python: Select Interpreter* → pick
[backend/venv/Scripts/python.exe](backend/venv/Scripts/python.exe).

## Tests

```bash
cd backend && source venv/Scripts/activate
python manage.py test api    # 16 tests covering HOS, planner and API
```
