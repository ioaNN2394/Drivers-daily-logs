# 01. Overview

## What this project does

**ELD Trip Planner** turns three locations and the driver's already-used
cycle hours into a complete operational plan and the corresponding FMCSA
*Driver's Daily Logs*. The user enters:

- `current_location`, `pickup_location`, `dropoff_location`
- `current_cycle_used_hours`
- optional metadata (driver, carrier, vehicle, commodity, load number)
- HOS toggles: cycle 70/8 or 60/7, adverse driving, sleeper berth

…and the system returns:

1. A real-road **route** drawn on an interactive map.
2. The **operational stops** (pickup, dropoff, fuel stops, mandatory
   30-min breaks, 10-h daily resets, 34-h restarts when the cycle is
   exhausted).
3. One or more **24-hour daily logs** (paper-style RODS sheets), each
   with the duty line drawn on the grid, totals that always sum to 24h,
   bracketed remarks aligned to the timeline, and a textual remarks
   table with hour, location, status, event and notes.

## Why it exists

A property-carrying driver must respect the FMCSA Hours-of-Service rules
(11h driving cap, 14h window, 30-min break, 70/8 or 60/7 cycle) and
produce a paper or ELD log of every duty-status change. The complexity
is **not** in the form or the map — it is in turning a real trip into a
legally consistent timeline and rendering it correctly across day
boundaries. The project focuses on this core problem.

## MVP scope

### Implemented assumptions

- **Single property-carrying driver**, no co-driver, no team driving.
- **Home-terminal time base = UTC** by default. Every log row, grid X
  position and remark hour uses UTC consistently, even when the trip
  crosses other zones (FMCSA §395.8(f)(1)).
- **Pickup and dropoff** are fixed at 60 min `ON_DUTY_NOT_DRIVING`. They
  also satisfy the 30-min break per FMCSA §395.3(a)(3)(ii) when
  consecutive.
- **Fuel stops** every 1,000 cumulative miles, 30 min `ON_DUTY_NOT_DRIVING`.
- **Average road speed of 55 mph** is the fallback when OSRM is
  unavailable; real OSRM distances drive the time math when available.
- **Routing**: OSRM (real road geometry) with transparent Haversine
  fallback and a user-visible warning when fallback activates.
- **Geocoding**: Nominatim (OpenStreetMap), proxied through
  `/api/locations/search/`.
- **Cycle rolling counter** does not roll back within a single trip
  (trips spanning more than 8 days are not simulated).
- **34-hour restart** is auto-inserted when the cycle is exhausted at
  start or mid-trip.
- **Daily logs total exactly 1440 minutes** via largest-remainder
  rounding to 15-minute increments.
- **Remarks** are generated automatically per status change with
  `City, ST` location and a description of the new state.

### Out of scope (intentionally left out)

These rules and exemptions exist in FMCSA but require operational
context that does not fit a one-shot trip-planning UX:

- **Yard moves** and **personal conveyance** (need explicit driver logging).
- **Sleeper-berth split 7/3 or 8/2** (team-driver pattern).
- **Team drivers / co-driver activity**.
- **16-hour short-haul exception** (depends on the prior 5 shifts).
- **150-mile CDL / non-CDL short-haul exemption**.
- **Adverse-condition auto-detection** (we expose a manual toggle).
- **Industry-specific exemptions**: Alaska, Hawaii, agricultural,
  oilfield, drive-away, retail-December, school bus, government,
  utility, emergency relief, propane / pipeline / railroad signal, etc.
- **No persistence**: trip plans are computed on demand, not stored.
- **No authentication**: single-tenant.

See [03-hos-rules.md](03-hos-rules.md) for the implemented HOS rules in
detail and [12-future-enhancements.md](12-future-enhancements.md) for
ideas to bring some of the out-of-scope items in.

## High-level data flow

```
User
 │  fills the form (3 locations + cycle hours + flags)
 ▼
Frontend (React + Vite)
 │  POST /api/trips/plan/
 ▼
Backend (Django + DRF)
 │
 ├─ Geocoding   ─ Nominatim (per location)
 ├─ Routing     ─ OSRM (per leg)  ← Haversine fallback
 ├─ HOS engine  ─ deterministic, integer-minute rules
 ├─ Planner     ─ walks the timeline, inserts stops & rests
 └─ Daily split ─ cuts at home-terminal midnight
        │
        ▼
    JSON: { summary, request, route, stops, segments, daily_logs }
        │
        ▼
Frontend
 ├─ MapLibre route + markers
 ├─ Trip summary card with warnings banner
 ├─ Operational stops list
 └─ Daily log sheets (one per 24h, virtualized)
```
