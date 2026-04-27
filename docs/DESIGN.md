# Design Document — ELD Trip Planner

This document captures phases 0, 2, 3, 4 and 5 of the implementation guide as a
concise, verifiable contract. Every following piece of code refers back to this
document.

## Phase 0 — Business rules (MVP)

The application receives the driver's current location, pickup, dropoff and
hours already used in the current cycle, and returns:

1. A driving route with required operational stops (pickup, dropoff, fuel,
   breaks, overnight rests).
2. One or more *Driver's Daily Logs* (24h sheets) drawn automatically.

### Fixed assumptions

- Single property-carrying driver (no team driving).
- 70 hours / 8 days cycle (carrier operates every day).
- No adverse driving conditions exception.
- No short-haul exception, no personal conveyance, no yard moves.
- No sleeper-berth split (any rest period is treated as a single block).
- Pickup and dropoff each take exactly **1 hour** as `ON_DUTY_NOT_DRIVING`.
- At least one fuel stop every **1,000 miles**, modeled as 30 minutes
  `ON_DUTY_NOT_DRIVING`.
- Average driving speed for time estimates: **55 mph** (used only when the map
  provider does not return duration).
- Time base: home-terminal local time (UTC by default in MVP).

### Out of scope

34-hour restart, sleeper-berth split, multiple carriers in one log,
authentication, persistence of historical trips, reverse-geocoded street-level
remarks (we use the leg endpoint label).

## Phase 2 — Domain model

All times are stored as **integer minutes** since an absolute UTC epoch
(`datetime`) to avoid floating-point drift.

| Object              | Fields                                                                                  |
|---------------------|-----------------------------------------------------------------------------------------|
| `TripRequest`       | current, pickup, dropoff (`Location`), `current_cycle_used_hours`, optional metadata    |
| `Location`          | label, latitude, longitude, city, state                                                 |
| `RouteLeg`          | from, to, distance_miles, duration_minutes, polyline                                    |
| `DutySegment`       | start (datetime), end (datetime), status, event_type, location_label, miles             |
| `StopEvent`         | kind (PICKUP/DROPOFF/FUEL/BREAK/REST), location, planned_minutes                        |
| `DailyLog`          | date, segments, totals_minutes, remarks, miles_today, vehicle/carrier metadata          |
| `RemarkEntry`       | time, location_label, status                                                            |
| `CycleState`        | minutes_since_last_reset, driving_minutes_in_window, window_started_at, cycle_used_min  |
| `TripPlan`          | request, total_distance, total_duration, segments, daily_logs, warnings                 |

### Duty status enum

`OFF_DUTY`, `SLEEPER`, `DRIVING`, `ON_DUTY_NOT_DRIVING`.

### Event type enum

`PICKUP`, `DROPOFF`, `FUEL`, `BREAK_30`, `REST_10H`, `DRIVE`.

## Phase 3 — HOS engine rules (MVP)

Hard constraints applied while planning. All values configurable through a
single `HOSConfig` dataclass.

| Rule                  | Value          | Source                  |
|-----------------------|----------------|-------------------------|
| Daily reset           | 10h off-duty   | FMCSA property-carrying |
| Driving window        | 14h after reset| FMCSA                   |
| Max driving           | 11h per window | FMCSA                   |
| 30-min break          | after 8h cumulative driving without a 30-min consecutive non-driving block | FMCSA |
| Cycle limit           | 70h / 8 rolling days | Assessment supposition |
| Pickup duration       | 60 min ON_DUTY_NOT_DRIVING | Assessment   |
| Dropoff duration      | 60 min ON_DUTY_NOT_DRIVING | Assessment   |
| Fuel cadence          | every 1,000 miles, 30 min ON_DUTY_NOT_DRIVING | Assessment |
| Average speed fallback| 55 mph         | MVP                     |

The engine consumes minutes only and exposes:

```python
class HOSEngine:
    def can_drive(self, minutes: int) -> int  # returns minutes actually
                                               # drivable before next forced
                                               # state change
    def consume_driving(self, minutes: int) -> None
    def consume_on_duty(self, minutes: int) -> None
    def take_break(self, minutes: int) -> None
    def take_off_duty_reset(self) -> None      # 10h reset
    def cycle_remaining(self) -> int
```

The 30-minute break is satisfied by **any** consecutive 30-minute period
without driving (off-duty, sleeper, or on-duty not driving), per FMCSA.

## Phase 4 — Planner algorithm

```
1. Resolve current → pickup leg (geocode + route)
2. Resolve pickup → dropoff leg
3. Concatenate legs into an ordered itinerary with cumulative miles
4. Append events in time order:
   a) start at request.now
   b) drive while engine.can_drive() > 0 and miles_to_next_event > 0
   c) on PICKUP milestone, insert 60-min ON_DUTY_NOT_DRIVING
   d) on DROPOFF milestone, insert 60-min ON_DUTY_NOT_DRIVING
   e) on every 1,000-mile milestone, insert 30-min FUEL stop
   f) when cumulative driving since last 30-min non-driving block >= 8h,
      insert a 30-min break (or reuse the next FUEL stop if it is within
      30 minutes)
   g) when 11h or 14h cap is reached, insert 10h REST_10H off-duty
   h) when cycle remaining < 60 min, insert 10h REST_10H and continue
5. Split timeline at home-terminal midnight into DailyLog objects, each
   carrying its own totals and remarks (every status change in that day).
```

Invariants checked at the end:

- segments sorted by start, no gaps, no overlaps;
- each daily log totals exactly 24 * 60 minutes;
- driving total per window <= 11h;
- on-duty total per window <= 14h elapsed;
- cycle total <= 70h.

## Phase 5 — API contract

`POST /api/trips/plan`

Request:

```json
{
  "current_location": "Chicago, IL",
  "pickup_location": "Indianapolis, IN",
  "dropoff_location": "Atlanta, GA",
  "current_cycle_used_hours": 12.5,
  "driver_name": "John Doe",
  "carrier_name": "Acme Transport",
  "carrier_address": "123 Main St, Chicago, IL",
  "vehicle_numbers": "TR-101 / TL-202",
  "commodity": "General freight",
  "load_number": "LD-9001"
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
  "route": {
    "legs": [ { "from": "...", "to": "...", "polyline": "...", "miles": 184 } ]
  },
  "stops": [
    { "kind": "PICKUP", "location": "Indianapolis, IN", "minutes": 60 },
    { "kind": "FUEL",   "location": "Louisville, KY",   "minutes": 30 }
  ],
  "segments": [
    { "start": "2026-04-27T08:00:00Z", "end": "2026-04-27T11:20:00Z",
      "status": "DRIVING", "event": "DRIVE", "location": "Chicago → Indy",
      "miles": 184 }
  ],
  "daily_logs": [
    {
      "date": "2026-04-27",
      "miles_today": 540.0,
      "totals": { "OFF_DUTY": 480, "SLEEPER": 0,
                  "DRIVING": 600, "ON_DUTY_NOT_DRIVING": 360 },
      "segments": [ ... ],
      "remarks": [
        { "time": "08:00", "location": "Chicago, IL",
          "status": "ON_DUTY_NOT_DRIVING" }
      ]
    }
  ]
}
```

`GET /api/health` returns `{ "status": "ok" }`.

Validation errors return HTTP 400 with `{ "error": "...", "field": "..." }`.
