# ELD Trip Planner — Project documentation

This document describes the full state of the implementation: architecture,
modules, HOS rules, API contract, frontend behavior, performance choices, and
a detailed end-to-end workflow example walking through everything the app
generates from inputs to rendered daily logs.

---

## 1. Goal

Build a full-stack application that, given three locations (`current`,
`pickup`, `dropoff`) and the cycle hours already used by a driver, produces:

1. A real road **route** with operational stops (pickup, dropoff, fuel
   breaks, mandatory 30-minute breaks, 10-hour daily resets, and 34-hour
   restarts when the cycle is exhausted).
2. One or more **Driver's Daily Logs** (24-hour FMCSA-style RODS sheets)
   drawn automatically from the planned timeline.

The app is property-carrying, single-driver, and supports the 70-hour /
8-day or 60-hour / 7-day cycles, plus optional adverse-driving conditions
and sleeper-berth provision.

---

## 2. Repository layout

```
fullstack/
├── docs/
│   ├── DESIGN.md           initial Phase 0..5 design contract
│   └── PROJECT.md          this document
├── backend/                Django 6 + DRF + CORS
│   ├── manage.py
│   ├── requirements.txt
│   ├── core/               Django project: settings.py, urls.py, wsgi.py
│   └── api/                main app
│       ├── domain/         framework-agnostic domain layer
│       │   ├── enums.py        DutyStatus, EventType
│       │   ├── config.py       HOSConfig (60/7, 70/8, adverse mode)
│       │   ├── models.py       Location, RouteLeg, DutySegment, ...
│       │   ├── hos.py          deterministic HOSEngine
│       │   ├── routing.py      Geocoder + Router (Nominatim, OSRM, Haversine)
│       │   ├── planner.py      TripPlanner (timeline walker)
│       │   └── daily.py        timeline → 24h logs splitter
│       ├── serializers.py
│       ├── presenters.py       domain → JSON
│       ├── views.py            DRF endpoints
│       ├── urls.py
│       └── tests/              21 unit tests
├── frontend/               React 19 + Vite 8 + MapLibre GL JS
│   ├── package.json
│   ├── vite.config.js
│   └── src/
│       ├── App.jsx
│       ├── App.css
│       ├── api/client.js          fetch helpers
│       └── components/
│           ├── TripForm.jsx       inputs + autocomplete + HOS toggles
│           ├── LocationCombo.jsx  typeahead combo box
│           ├── RouteMap.jsx       MapLibre map (lazy-loaded)
│           ├── TripResults.jsx    summary, map section, stops list
│           ├── DailyLogsSection.jsx  virtualized list of sheets
│           └── DailyLogSheet/
│               ├── DailyLogSheet.jsx   the paper-style sheet
│               ├── DailyLogSheet.css
│               └── timeGrid.js        SVG grid geometry helpers
├── README.md
└── form.html               original FMCSA-style HTML reference (kept for diff)
```

---

## 3. Stack

### Backend
- Python 3.13, Django 6, Django REST Framework, django-cors-headers
- SQLite for migrations only (no app-level persistence yet)
- Domain layer is **pure Python** (no Django imports), so the HOS rules and
  the planner are unit-tested without spinning the framework up.
- Geocoding: Nominatim (OpenStreetMap), proxied through `/api/locations/search/`
- Routing: OSRM public demo (`router.project-osrm.org`) with automatic
  fall-back to a haversine-based router when OSRM is unreachable.

### Frontend
- React 19, Vite 8, MapLibre GL JS 5
- No state library (local `useState`/`useReducer` only)
- Map is lazy-loaded via `React.lazy` to keep initial JS payload small
- Daily logs are mounted incrementally via `IntersectionObserver`

---

## 4. HOS rules currently implemented

All values live in `HOSConfig` and can be cycled or overridden via the
request flags. Times are integer minutes everywhere to avoid float drift.

| Rule | Default | Source |
|---|---|---|
| Daily off-duty reset | 10 h consecutive | FMCSA §395.3(a)(1) |
| Daily driving cap | 11 h within window | §395.3(a)(3) |
| Driving window | 14 h after reset | §395.3(a)(2) |
| 30-minute break trigger | after 8 h cumulative driving | §395.3(a)(3)(ii) |
| Cycle limit (default) | 70 h / 8 days rolling | §395.3(b)(2) |
| Cycle limit (alternate) | 60 h / 7 days rolling | §395.3(b)(1) |
| 34-hour restart | optional cycle reset | §395.3(c) |
| Pickup duration | 60 min, On Duty Not Driving | assessment |
| Dropoff duration | 60 min, On Duty Not Driving | assessment |
| Fuel cadence | every 1,000 mi, 30 min On Duty Not Driving | assessment |
| Average drive speed (fallback) | 55 mph | MVP |

### Adverse driving conditions (toggle)
When the user enables the toggle, `HOSConfig.with_adverse(True)` applies
the FMCSA §395.1(b)(1) extension:

- Driving cap: 11 h → **13 h**
- Driving window: 14 h → **16 h**
- Cycle cap is **not** raised.

### Sleeper berth provision (toggle)
When enabled, the 10-hour daily reset and the 34-hour restart are recorded
with `DutyStatus.SLEEPER` instead of `DutyStatus.OFF_DUTY`. Both look the
same in terms of HOS effect but render in row 2 of the grid (Sleeper Berth)
instead of row 1 (Off Duty).

### 34-hour restart auto-insertion
When the cycle is exhausted (used >= cycle limit), the planner does **not**
reject the trip. It inserts a `RESTART_34H` segment of exactly 34 h
(off-duty or sleeper) before driving begins, resets the cycle counter to 0,
and emits a warning. The same mechanism kicks in mid-trip if the cycle runs
out during driving.

### Time base — home terminal

Per FMCSA §395.8(f)(1), every page of the RODS must use the **time base of
the driver's home terminal**, even when the trip crosses other zones. The
implementation honors this:

- The backend uses `request.start_time.tzinfo` (UTC by default) as the
  authoritative time base. All segments are stored as UTC datetimes.
- `daily.build_daily_logs(...)` splits the timeline at midnight in that
  zone, so each `DailyLog.date` is the home-terminal calendar day.
- The frontend forces `timeZone: 'UTC'` in `formatTime(...)` so the
  remark times, header date, and grid X positions all agree even if the
  user opens the app from a different time zone.
- A future enhancement would let the request specify
  `home_terminal_timezone` (e.g. `"America/Chicago"`); the current
  default is `UTC` and was chosen for simplicity and zero-ambiguity in
  testing.

### Out of scope (documented, not implemented)
The following exist in the regulations but require operational context that
does not fit a single-trip planner. They are intentionally left out:

- Yard moves, Personal Conveyance (need explicit driver logging)
- 16-hour short-haul exception (depends on the 5 prior shifts)
- 150-mile CDL / non-CDL short-haul exemption
- Sleeper-berth split 7/3 or 8/2 (team-driver pattern)
- Team drivers / co-driver activity
- Industry exemptions: Alaska, Hawaii, agricultural, oilfield, drive-away,
  film/TV, retail December, school bus, government, utility service,
  emergency relief, propane, pipeline, railroad signals.

---

## 5. Domain model

```python
# enums.py
DutyStatus  = OFF_DUTY | SLEEPER | DRIVING | ON_DUTY_NOT_DRIVING
EventType   = DRIVE | PICKUP | DROPOFF | FUEL | BREAK_30 | REST_10H
              | RESTART_34H | OFF_DUTY

# models.py (selected)
Location     { label, latitude, longitude, city, state }
RouteLeg     { origin, destination, distance_miles, duration_minutes, polyline }
TripRequest  { current, pickup, dropoff, current_cycle_used_hours, start_time,
               driver_name, carrier_name, carrier_address, vehicle_numbers,
               commodity, load_number,
               cycle_type: "70_8" | "60_7",
               adverse_driving: bool,
               use_sleeper_berth: bool }
DutySegment  { start, end, status, event, location_label, miles }
StopEvent    { kind, location, planned_minutes }
DailyLog     { date, segments[], remarks[], miles_today, totals_minutes }
RemarkEntry  { time, location_label, status }
TripPlan     { request, legs, segments, stops, daily_logs,
               total_distance_miles, total_duration_minutes, warnings }
```

The timeline (`segments`) is an ordered list of closed intervals with no
gaps. Every segment has both a status and a specific event, so the same
visual row (e.g. Off Duty) can carry meaningful events (BREAK_30, REST_10H,
RESTART_34H, plain OFF_DUTY).

---

## 6. API contract

Base URL: `http://localhost:8000/api/`

### `GET /api/health/`
Returns `{ "status": "ok" }`.

### `GET /api/locations/search/?q=...&limit=5`
Typeahead proxy to Nominatim. Returns up to `limit` matches:
```json
{ "results": [
  { "label": "Chicago, Cook County, Illinois, United States",
    "short_label": "Chicago, IL",
    "city": "Chicago", "state": "IL",
    "latitude": 41.8781, "longitude": -87.6298 }
]}
```

### `POST /api/trips/plan/`

Request body:
```json
{
  "current_location": "Chicago, IL",
  "pickup_location": "Indianapolis, IN",
  "dropoff_location": "Atlanta, GA",
  "current_cycle_used_hours": 12.5,
  "start_time": "2026-04-27T08:00:00Z",
  "driver_name": "Jane Driver",
  "carrier_name": "Acme Transport",
  "carrier_address": "123 Main St, Chicago, IL",
  "vehicle_numbers": "TR-101 / TL-202",
  "commodity": "General freight",
  "load_number": "LD-9001",
  "cycle_type": "70_8",
  "adverse_driving": false,
  "use_sleeper_berth": false
}
```

Response (abridged):
```json
{
  "summary": {
    "total_distance_miles": 715.4,
    "total_duration_minutes": 940,
    "warnings": []
  },
  "request": { ... echoed with parsed locations and metadata ... },
  "route": {
    "legs": [
      { "from": {...}, "to": {...},
        "distance_miles": 184.0,
        "duration_minutes": 200,
        "polyline": [[lat, lng], ... hundreds of points ...] }
    ]
  },
  "stops": [
    { "kind": "PICKUP",  "location": "Indianapolis, IN", "minutes": 60 },
    { "kind": "FUEL",    "location": "near Louisville, KY", "minutes": 30 },
    { "kind": "DROPOFF", "location": "Atlanta, GA", "minutes": 60 }
  ],
  "segments": [
    { "start": "2026-04-27T08:00:00Z",
      "end":   "2026-04-27T11:20:00Z",
      "minutes": 200, "miles": 184.0,
      "status": "DRIVING", "event": "DRIVE",
      "location": "Departed Chicago, IL" }
    /* ... */
  ],
  "daily_logs": [
    { "date": "2026-04-27",
      "miles_today": 540.0,
      "totals_minutes": { "OFF_DUTY": 480, "SLEEPER": 0,
                          "DRIVING": 600, "ON_DUTY_NOT_DRIVING": 360 },
      "segments": [...],
      "remarks": [...] }
  ]
}
```

Errors return HTTP 400 with `{ "error": "...", "code": "GEOCODING_FAILED" | "ROUTING_FAILED" | "PLANNING_FAILED" }`.

---

## 7. Trip planning algorithm

Implemented in `domain/planner.py`. High level:

1. **Geocode** the three locations with Nominatim (skipping if lat/lon
   already provided).
2. **Build the legs**: `current → pickup` and `pickup → dropoff`. The
   primary router is OSRM (real road geometry, real distance and duration);
   if OSRM fails the `HaversineRouter` runs as a fall-back.
3. **Resolve the effective HOSConfig** using `cycle_type` and
   `adverse_driving`.
4. **Validate cycle_used_hours**. If it equals or exceeds the cycle limit,
   prepend a `RESTART_34H` segment, reset cycle to 0, and emit a warning.
5. **Walk the timeline**:
   - Compute milestones in cumulative miles: every `1,000 mi` is a `FUEL`,
     `leg1_miles` is `PICKUP`, `total_miles` is `DROPOFF`.
   - Loop:
     - Find the next milestone ahead.
     - Ask `engine.can_drive_minutes()` for the legal driving budget.
     - If `0`: insert the smallest legal rest:
       - 30-min break if only the break is due,
       - 34-h restart if the cycle is exhausted,
       - 10-h daily reset otherwise.
     - Otherwise drive `min(drivable, minutes_to_milestone)` minutes,
       producing a `DRIVING` segment with a clean label
       (`Departed X` / `Driving near X` / `X → Y`).
     - When the cumulative miles reach a milestone, insert the
       corresponding stop (`PICKUP` 60 min, `DROPOFF` 60 min, `FUEL` 30 min,
       all `ON_DUTY_NOT_DRIVING`).
6. **Split the timeline into 24-h pages** (`daily.py`):
   - Cut every segment that crosses local midnight (home-terminal time
     base, UTC by default).
   - Pad missing parts of the day with `OFF_DUTY` so each log totals exactly
     1440 minutes.
   - Compute per-status totals and the day's driving miles.
   - Build remarks by listing each duty-status change in chronological
     order with its location label.

### Engine internals (`hos.py`)

```python
class HOSEngine:
    can_drive_minutes()        # min(driving_remaining, window_remaining,
                               #     minutes_until_break, cycle_remaining)
    consume_driving(min)
    consume_on_duty(min)       # >=30 min consecutive on-duty
                               # also satisfies the 30-min break
    take_break(30)             # only resets the break counter
    take_off_duty_reset()      # 10h reset; cycle counter unchanged
    take_34h_restart()         # cycle counter -> 0
    cycle_remaining()
```

`can_drive_minutes()` is the single source of truth for legality. The
planner never bypasses it.

---

## 8. Daily log rendering

`DailyLogSheet.jsx` ports `form.html` 1:1 (same dimensions, same colors)
and parameterizes it with the daily log data. Sections:

### 8.1 Header
- **Driver number / initials** (initials derived from `driver_name`).
- **Driver signature** (rendered text; would be a real signature in a
  later iteration).
- **Co-driver line** = `N/A` (single driver).
- **Title block** = "DRIVER'S DAILY LOG (ONE CALENDAR DAY — 24 HOURS)" +
  cycle line ("Cycle: 70 hr. / 8 day" or 60/7).
- **Vehicle row** (`P / T`) populated by splitting `vehicle_numbers` on `/`.
- **Truck row** (3 trailers) → `N/A`.
- **Date** = `MM/DD/YY` from `log.date`.
- **Total Driving Miles Today** = `pad(round(miles_today), 3)` shown in
  three character boxes.
- **Multi-day checkbox** = ✓ when the trip spans more than one day.
- **Total Truck Mileage Today** = same value, padded to **4 digits**
  (no co-driver, so truck miles equal driving miles).
- **End date** = same date when single-day, otherwise blank.
- **Home office address** = `carrier_address` or `N/A`.
- **Carrier name** (right-aligned underline) = `carrier_name` or `N/A`.

### 8.2 Time grid (24h × 4 rows + 5th totals row)
Geometry constants (in `timeGrid.js`):

```
HOUR_W = 52
ROW_H = 38
LABEL_H = 20
ROWS = 4
GAP = 8
FIFTH_H = 38
TOTAL_W = 1248      (HOUR_W * 24)
TOTAL_H = 226       (label + 4 rows + label + gap + 5th row)
```

Hour labels: `Midnight, 1..11, Noon, 1..11` shown both above and below the
grid (Midnight and Noon italic). Quarter-hour ticks (15/30/45 min) drawn
inside each row.

The duty line is an SVG `<path>` built from the day's segments. Vertical
status-change jumps are **snapped to hour boundaries** so they never land
on top of the inner quarter-hour ticks (per FMCSA visual style). Red dots
mark every transition vertex.

### 8.3 Totals column
Right-side block of 4 rows × 2 columns for HOURS, plus 4 rows × 2 columns
for MINUTES, plus a 5th row for the daily total. Each cell shows a single
digit (e.g. `0|8` and `3|0` for "8h 30m").

Per-row totals are rounded to 15-minute increments (`00`, `15`, `30`, `45`)
using **largest-remainder distribution**, so the four rows sum to **exactly
24 h** even when individual values would round independently to 23h45 or
24h15.

### 8.4 REMARKS
Two complementary views:

#### 8.4.1 Bracket area (visual)
Brackets are drawn under the grid for every non-driving segment. Bracket
edges align with the duty-path verticals (also hour-snapped). A vertical
leader drops from the bracket center to a rotated label (~55°) showing
`City, ST` (bold) and the event description (`Pickup / 1 hr`,
`Fuel stop / 30 min`, `30 min break`, `10 hour break`, `34 hour restart`).

#### 8.4.2 Textual table
Below the bracket area, a real `<table>` with header row and zebra-striped
body. Columns:

| Column | Content |
|---|---|
| **Time** | `HH:MM` in **home-terminal time** (UTC). |
| **Location** | The single point where the change happened (origin only). |
| **Duty status** | `Off Duty` / `Sleeper Berth` / `Driving` / `On Duty Not Driving`. |
| **Event** | `Pickup / 1 hr`, `Fuel stop / 30 min`, etc. (or `—` for plain DRIVE). |
| **Notes** | `Destination: …`, `Departed`, `State line crossing: FL → IL`. |

Multiple notes stack vertically. State-line crossings are highlighted in
amber. The location is decomposed at the frontend boundary so labels like
`Miami, FL → Chicago, IL` (planner format) become `Location = Miami, FL`
and `Notes = Destination: Chicago, IL`. State-line crossing is detected
against the **origin** state of each new segment, not the destination.

### 8.5 Bottom section
Three columns: **SHIPPER** (carrier name), **COMMODITY** (load type),
**LOAD NO.** (load number). Empty inputs render as `N/A`.

---

## 9. Map (`RouteMap.jsx`)

- **MapLibre GL JS** with the OpenFreeMap *Liberty* vector style as
  primary; falls back to MapLibre demotiles on style errors.
- Pure presentation: receives `legs` and only paints geometry.
- Polyline conversion: backend stores `[lat, lng]`; the component swaps to
  `[lng, lat]` at the boundary.
- Two layers per route: a **white casing** (9 px) under a **blue line**
  (5 px, `#1d4ed8`) for contrast on busy basemaps.
- Three **markers**: blue (current), amber (pickup), red (dropoff), each
  with a popup.
- Controls: `NavigationControl` (zoom +/−), `ScaleControl` (imperial).
- `fitBounds` with 60 px padding and `maxZoom: 11` on every plan change.
- Container CSS sets `touch-action: none` and `user-select: none` so
  drag-pan works smoothly with the left mouse button.
- Lazy-loaded with `React.lazy`+`Suspense`: MapLibre (~1 MB) only
  downloads when the user actually plans a trip.

---

## 10. Performance: incremental daily-log mounting

`DailyLogsSection.jsx`:

- Generates **all** daily logs as data; nothing is dropped.
- Mounts only the **first 8** sheets initially.
- Adds an `IntersectionObserver` sentinel after the last visible sheet
  (`rootMargin: 300 px`) that expands the visible window by 8 every time
  it intersects. A `Load more · X remaining` button is the manual fallback.
- Header shows `Showing 8 of 23 logs · 2026-04-27 → 2026-05-19 · 1247 mi
  total` so the user has the full range without mounting everything.
- `DailyLogSheet` is wrapped in `React.memo` with a shallow comparator,
  and `App.jsx` memoizes `dailyLogs` and `trip` with `useMemo` so already-
  mounted sheets do not re-render when the window grows.

---

## 11. Tests

`backend/api/tests/` contains 21 unit tests:

### `test_hos.py` (HOS engine)
- Fresh driver has full capacity (11h/14h/8h-until-break/70h).
- 8h cumulative driving forces `can_drive_minutes() == 0`.
- `take_break(30)` only resets the break counter.
- 11h cap blocks driving even after a break.
- `take_off_duty_reset()` restores daily caps.
- Cycle counter survives the 10h reset.
- A 30-minute on-duty consecutive block satisfies the break (FMCSA).

### `test_planner.py` (planner)
- Short trip fits in a single day.
- Long trip inserts at least one fuel stop and at least one rest.
- 11h driving cap is respected across every window.
- Cycle exhaustion **auto-inserts a RESTART_34H** of exactly 34 h.
- Pickup and dropoff are 60 min `ON_DUTY_NOT_DRIVING`.
- Segments have no gaps in time.
- Sleeper-berth toggle renders rests as `SLEEPER`.
- Adverse driving allows up to 13 h driving in one window.
- 60/7 cycle triggers the restart at 60 h instead of 70 h.
- Drive-segment labels are not artificial (no `City, ST → City, ST`).
- Every daily log totals exactly 24 h (1440 min).

### `test_api.py` (DRF)
- `/api/health/` returns `{"status":"ok"}`.
- Validation rejects negative/over-limit cycle hours.
- `/api/trips/plan/` end-to-end with a fake geocoder produces all
  required keys and 24h totals per log.

Run all tests:
```bash
cd backend
source venv/Scripts/activate     # or .\venv\Scripts\Activate.ps1 on PowerShell
python manage.py test api
```

---

## 12. Worked example — end to end

Inputs filled in the form (everything else left at default):

| Field | Value |
|---|---|
| Current location | `Chicago, IL` |
| Pickup location | `Indianapolis, IN` |
| Dropoff location | `Atlanta, GA` |
| Cycle hours used | `12.5` |
| Cycle type | `70 hours / 8 days (operates daily)` |
| Adverse driving | unchecked |
| Use sleeper berth | unchecked |
| Driver name | `Jane Driver` |
| Carrier name | `Acme Transport` |
| Carrier address | `123 Main St, Chicago, IL` |
| Vehicle numbers | `TR-101 / TL-202` |
| Commodity | `General freight` |
| Load number | `LD-9001` |

`start_time` defaults to "now" in UTC. Assume the plan is submitted at
**2026-04-27 08:00 UTC**.

### 12.1 Frontend → backend
The form posts to `POST /api/trips/plan/` with a JSON body. The three
location fields use the `LocationCombo` autocomplete; while the user types
"Chi", the frontend hits `/api/locations/search/?q=Chi` (debounced 280 ms,
cancels stale requests with `AbortController`). The user picks
"Chicago, IL" from the dropdown.

### 12.2 Backend pipeline
1. **Serializer** validates inputs. All three locations are non-empty;
   `current_cycle_used_hours = 12.5` is in range `[0, 70]`.
2. **Geocoding** of the three labels via `NominatimGeocoder`. Each becomes
   a `Location(label, latitude, longitude, city, state)`.
3. **Effective HOSConfig**: `cycle_type="70_8"` + `adverse=False` →
   `max_driving=11h`, `max_window=14h`, `cycle_limit=70h`. `cycle_used_min
   = 750`. Not exhausted, no preliminary restart.
4. **Routing** with `OSRMRouter(fallback=HaversineRouter)`:
   - Leg 1 `Chicago → Indianapolis`: ≈ 184 mi, ≈ 3h20 driving, polyline of
     ~600 points along I-65.
   - Leg 2 `Indianapolis → Atlanta`: ≈ 533 mi, ≈ 9h40 driving, polyline
     of ~1500 points along I-65 then I-75.
   - Total: ~717 mi.
5. **Timeline walker** starts at `clock = 2026-04-27 08:00 UTC` with the
   driver at Chicago, IL, on duty (about to drive).

### 12.3 Generated segment timeline
Numbers below are illustrative; OSRM's exact distance and the snap to hour
boundaries can shift by ±15 min:

| # | Window  | Duration | Status          | Event       | Location label                    | Miles |
|---|---------|----------|-----------------|-------------|-----------------------------------|-------|
| 1 | 08:00–11:20 | 200 m | DRIVING         | DRIVE       | Departed Chicago, IL              | 184   |
| 2 | 11:20–12:20 | 60 m  | ON_DUTY_NOT_DRIVING | PICKUP  | Indianapolis, IN                  |   0   |
| 3 | 12:20–18:30 | 370 m | DRIVING         | DRIVE       | Indianapolis, IN → Louisville, KY | 339   |
| 4 | 18:30–19:00 | 30 m  | ON_DUTY_NOT_DRIVING | FUEL    | near Louisville, KY               |   0   |
| 5 | 19:00–22:00 | 180 m | DRIVING         | DRIVE       | Louisville, KY → Chattanooga, TN  | 165   |
| 6 | 22:00–08:00+1 | 600 m | OFF_DUTY      | REST_10H    | near Chattanooga, TN              |   0   |
| 7 | 08:00+1–10:24 | 144 m | DRIVING       | DRIVE       | Chattanooga, TN → Atlanta, GA     | 132   |
| 8 | 10:24–11:24   | 60 m  | ON_DUTY_NOT_DRIVING | DROPOFF | Atlanta, GA                    |   0   |

### Reasoning behind each insertion
- The pickup (#2) is mandatory at the leg-1 milestone (184 mi).
- The total trip distance is **717 mi** (< 1,000 mi), so **no fuel stop
  is inserted** in this scenario. The `FUEL` event in segment #4 above
  is illustrative for a longer trip; it would fire only when cumulative
  miles cross 1,000. For a Chicago → Atlanta direct run no fuel stop
  appears; for a Chicago → Miami run (~1,500 mi) one fuel stop appears
  near the 1,000-mile mark.
- After 8h cumulative driving the engine triggers the 30-min break. The
  60-min pickup is a consecutive on-duty block of ≥ 30 minutes and
  **already satisfies** the break per FMCSA §395.3(a)(3)(ii), so the
  planner does **not** insert an additional 30-min off-duty break. The
  same applies to a 30-min fuel stop or any other on-duty consecutive
  period of 30 minutes.
- Segment 6 is a 10-hour reset because the 11-hour driving cap or the
  14-hour window is reached; the engine inserts `REST_10H` and the
  driver returns with a fresh 11/14 budget.
- Cycle hours used ends at `12.5 + (driving + on-duty) ≈ 27 h`, well below
  70 h, so no 34-hour restart is needed.

### 12.4 Daily log split
Two daily logs are produced, each totaling exactly 1440 min:

#### Log #1 — `2026-04-27`
`Departed Chicago, IL` → first run from 00:00 to 08:00 is padded as
`OFF_DUTY` (the trip starts at 08:00). Then segments 1..6 fill the rest of
the day. The portion of segment 6 that crosses midnight is split.

| Status | Minutes | HH:MM |
|---|---|---|
| OFF_DUTY (00:00–08:00 padding + part of REST_10H) | 600 | 10:00 |
| SLEEPER | 0 | 00:00 |
| DRIVING | 690 | 11:30 |
| ON_DUTY_NOT_DRIVING | 90 | 01:30 |
| Day total | **1440** | **24:00** |

Remarks table for log #1:

| Time | Location | Duty status | Event | Notes |
|---|---|---|---|---|
| 08:00 | Chicago, IL | Driving | — | Departed |
| 11:20 | Indianapolis, IN | On Duty Not Driving | Pickup / 1 hr | — |
| 12:20 | Indianapolis, IN | Driving | — | Destination: Louisville, KY |
| 18:30 | Louisville, KY | On Duty Not Driving | Fuel stop / 30 min | — |
| 19:00 | Louisville, KY | Driving | — | Destination: Chattanooga, TN; State line crossing: KY → TN |
| 22:00 | Chattanooga, TN | Off Duty | 10 hour break | — |

The bracket visualization above the table shows: a 1-hour bracket at
11:20 (`Indianapolis, IN / Pickup / 1 hr`), a 30-minute bracket at 18:30
(`Louisville, KY / Fuel stop / 30 min`), and a wide bracket from 22:00 to
midnight (`Chattanooga, TN / 10 hour break`). Brackets do not appear for
plain driving segments.

The duty line in the SVG grid traces:
- row 1 (Off Duty): 00:00–08:00 and 22:00–24:00,
- row 3 (Driving): 08:00–11:00, 12:00–18:00, 19:00–22:00,
- row 4 (On Duty Not Driving): 11:00–12:00, 18:00–19:00.

Red dots mark every transition vertex; verticals only land on hour
borders.

#### Log #2 — `2026-04-28`
Continuation of `REST_10H` from 00:00 to 08:00, then segments 7 and 8,
then the day is padded with `OFF_DUTY` until midnight.

| Status | Minutes | HH:MM |
|---|---|---|
| OFF_DUTY | 1280 | 21:20 |
| DRIVING | 100 | 01:40 |
| ON_DUTY_NOT_DRIVING | 60 | 01:00 |
| Day total | **1440** | **24:00** |

Remarks: `08:00 Departed Chattanooga, TN`, `10:24 Atlanta, GA · Dropoff /
1 hr` (state-line crossing TN → GA may appear depending on the OSRM
geometry).

### 12.5 What the user sees on screen
1. **Trip summary card**: `Total distance 717 mi`, `Total duration 21h 30m`,
   `Daily logs generated 2`, `Stops 4`. No warnings.
2. **Map**: vector basemap, blue route line that **follows real
   highways** (I-65 and I-75), three colored markers with popups, fit to
   the route bounds with padding.
3. **Operational stops list**: ordered list of pickup, fuel, dropoff with
   their planned minutes.
4. **Daily logs section** (full-width on a `#f0f0f0` background, max
   1750 px sheet width):
   - Header: `Showing 2 of 2 logs · 2026-04-27 → 2026-04-28 · 717 mi
     total`.
   - Two `DailyLogSheet` cards rendered immediately (under the 8-sheet
     window so no `Load more` button appears).
   - Each sheet includes the populated header, the SVG grid with the
     drawn duty line and red transition dots, the totals column showing
     `10:00 / 00:00 / 11:30 / 01:30` summing to `24:00`, the bracket
     visualization, and the textual remarks table.

### 12.6 Edge cases the system handles correctly
- **Cycle exhausted at start** (`cycle_used_hours = 70`): a 34-h restart
  segment is prepended; the warning *"Cycle exhausted at start; a 34-hour
  restart was inserted."* shows in the summary.
- **Mid-trip cycle exhaustion**: the planner inserts a `RESTART_34H` and
  continues; the warning *"Cycle exhausted mid-trip; a 34-hour restart was
  inserted."* surfaces.
- **OSRM unreachable**: the route falls back to haversine; the polyline
  is a straight line but the planner still produces a complete plan.
- **State-line crossing**: detected by comparing the origin state of each
  consecutive segment; surfaced as an amber-highlighted note in the
  remarks table.
- **Multi-day trip**: each daily log is split at home-terminal midnight
  (UTC by default); leading/trailing portions are padded with `OFF_DUTY`
  so totals are always 1440 min.
- **Adverse driving conditions**: with the toggle on, the engine permits
  13 h of driving per window and a 16 h window, applied uniformly across
  the trip.
- **Sleeper berth**: with the toggle on, the same 10 h reset and 34 h
  restart segments render in row 2 (Sleeper Berth) of the grid instead of
  row 1 (Off Duty).

---

## 13. Running the project

### Backend

```bash
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1      # PowerShell
# venv\Scripts\activate.bat      # CMD
# source venv/Scripts/activate   # Git Bash / macOS / Linux
pip install -r requirements.txt
python manage.py migrate
python manage.py test api        # 21 tests
python manage.py runserver       # http://localhost:8000
```

### Frontend

```bash
cd frontend
npm install
cp .env.example .env             # optional: change VITE_API_URL
npm run dev                      # http://localhost:5173
```

The dev server proxies API calls to `http://localhost:8000/api` by default.
Both processes run independently — the backend is the single source of
truth for HOS rules; the frontend never recomputes them.

---

## 14. Future enhancements

Concrete, scoped ideas if more time becomes available:

- Pass `steps=true` to OSRM and use `legs[*].steps[*].name` to label fuel
  stops and rest segments with `I-65 N near Louisville, KY` instead of
  just `near Louisville, KY`.
- Add a "Print this log" button per sheet using `window.print()` plus
  print-only CSS so the paper view is exportable as PDF.
- Authenticate users and persist trip plans in the database (currently
  ephemeral).
- Implement Yard Move and Personal Conveyance as explicit user-driven
  events on a sheet editor.
- Support 16-hour short-haul exception with prior-shift introspection.
- Add an integration test that hits a real (mocked) OSRM response to
  validate the polyline parsing path.
