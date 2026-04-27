# 06. Trip planner

The planner lives in [`backend/api/domain/planner.py`](../backend/api/domain/planner.py).
It turns a fully-resolved `TripRequest` into a `TripPlan`, asking the
`HOSEngine` for legality at every step. It never bypasses the engine.

## Pipeline

```
TripRequest (after geocoding)
    │
    ├─ effective_config = HOSConfig.for_cycle(cycle_type).with_adverse(flag)
    │
    ├─ legs = router.route(current → pickup), router.route(pickup → dropoff)
    │     └─ OSRM (real road) with Haversine fallback
    │
    ├─ if cycle_used >= cycle_limit:
    │     prepend a 34-hour RESTART_34H segment, advance the clock
    │
    ├─ engine = HOSEngine(effective_config, cycle_used_minutes)
    │
    ├─ segments, stops, warnings = walk_timeline(...)
    │
    ├─ daily_logs = build_daily_logs(segments, request)
    │
    └─ return TripPlan(legs, segments, stops, daily_logs, totals, warnings)
```

## The walker

```text
position_miles = 0
clock = start_time
current_label = current.short_label
milestones = [(1000, FUEL), (2000, FUEL), …, (leg1_miles, PICKUP), (total_miles, DROPOFF)]

while position_miles < total_miles:
    next = first milestone after position_miles
    miles_to_next = next.miles − position_miles
    minutes_to_next = miles_to_next / avg_speed * 60

    drivable = engine.can_drive_minutes()
    if drivable == 0:
        # smallest legal rest:
        # - cycle exhausted -> RESTART_34H (34 h)
        # - only break due  -> BREAK_30 (30 min)
        # - otherwise       -> REST_10H  (10 h)
        insert rest, advance clock, continue

    drive_for = min(drivable, minutes_to_next)
    miles_driven = drive_for / 60 * avg_speed
    insert DRIVING segment with non-artificial label
    position_miles += miles_driven
    clock += drive_for

    if reached the next milestone:
        insert PICKUP / DROPOFF (60 min) or FUEL (30 min)
        clock advances; engine.consume_on_duty(...)
```

## Choosing the smallest legal rest

The planner picks the **smallest** rest that unblocks driving. It never
inserts a 10-hour reset when only the 30-minute break is required, and it
never inserts a separate 30-min break when the cycle is exhausted (it
goes straight to the 34h restart).

| Condition | Inserted segment | Engine call |
|---|---|---|
| `cycle_remaining() == 0` | `RESTART_34H` (34 h) | `take_34h_restart()` |
| Only `minutes_until_break() == 0`, all else > 0 | `BREAK_30` (30 min) | `take_break(30)` |
| Otherwise (driving cap or window cap reached) | `REST_10H` (10 h) | `take_off_duty_reset()` |

When the sleeper-berth toggle is on, `REST_10H` and `RESTART_34H` are
recorded with `DutyStatus.SLEEPER` instead of `OFF_DUTY`.

## Driving-segment label rules (`_driving_label`)

The planner produces non-artificial labels for `DRIVE` segments:

| Situation | Label |
|---|---|
| Very first DRIVE in the trip | `Departed Chicago, IL` |
| `current == target` (closest endpoint did not change) | `Driving near Chicago, IL` |
| Real city change | `Chicago, IL → Indianapolis, IN` |

Prefixes (`Departed`, `Driving near`, `near`) are stripped from the
*from* side so a chain doesn't produce labels like
`near Chicago, IL → Indianapolis, IN`.

## Routing layer

Two routers implement the same `Router` protocol; they are interchangeable
behind a single attribute on the planner.

### `OSRMRouter` (default)
- Calls `https://router.project-osrm.org/route/v1/driving/{coords}?overview=full&geometries=geojson&steps=false`.
- Returns hundreds of `[lat, lng]` points along real roads, the route
  distance in miles, and the duration in minutes.
- Sets `fallback_used = True` and silently falls back if OSRM is
  unreachable or returns an error code.

### `HaversineRouter` (fallback)
- Computes the great-circle distance × 1.18 (rough US highway detour
  factor).
- Sets `polyline = [origin, destination]` (a 2-point straight line).
- Returns duration via `distance_miles / 55 mph * 60`.

When the fallback is used on **any** leg, the planner adds a warning:
*"OSRM routing was unavailable; route geometry, distance and duration use
a haversine approximation. Real-road accuracy may be reduced."*

## Daily-log split (`daily.py`)

The complete timeline is split at midnight in the home-terminal time
base (UTC by default). The split:

1. Iterates segments and clips any segment that crosses midnight into
   two pieces, prorating `miles` proportionally.
2. Pads the head and tail of each day with `OFF_DUTY` segments so every
   `DailyLog` totals exactly 1440 minutes.
3. Computes per-status totals.
4. Computes `miles_today` = sum of DRIVING segment miles within the day.
5. Builds per-day remarks (one per status change with a non-empty
   location label).

The frontend re-derives a richer remark list from segments to also surface
state-line crossings and non-driving-event details.

## Failure modes

| Cause | Outcome |
|---|---|
| Geocoding fails | HTTP 400 `code=GEOCODING_FAILED` with the bad query. |
| OSRM and Haversine both fail | HTTP 400 `code=ROUTING_FAILED`. (Practically only Haversine fails when both lat/lng are missing.) |
| `cycle_used > cycle_limit` | HTTP 400 `code=PLANNING_FAILED`. |
| `current_cycle_used_hours < 0` | HTTP 400 `code=PLANNING_FAILED`. |
| 5,000+ planning iterations | warning *"Planner aborted: max iterations exceeded."* (defensive). |
