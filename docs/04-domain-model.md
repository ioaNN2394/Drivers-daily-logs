# 04. Domain model

All domain objects live in [`backend/api/domain/`](../backend/api/domain/)
and are framework-agnostic Python (no Django imports).

## Enums (`enums.py`)

### `DutyStatus`
The four FMCSA duty rows of a daily log.

| Value | Grid row | Description |
|---|---|---|
| `OFF_DUTY` | 1 | Driver is off duty (not at work). |
| `SLEEPER` | 2 | Sleeper berth. |
| `DRIVING` | 3 | Operating the vehicle. |
| `ON_DUTY_NOT_DRIVING` | 4 | At work but not driving (pickup, dropoff, fuel, paperwork). |

### `EventType`
Why a particular segment exists (orthogonal to status).

| Value | Used for |
|---|---|
| `DRIVE` | the driver is moving |
| `PICKUP` | 60-min pickup at the leg-1 milestone |
| `DROPOFF` | 60-min dropoff at the trip end |
| `FUEL` | 30-min fuel stop every 1,000 mi |
| `BREAK_30` | mandatory 30-min off-duty break |
| `REST_10H` | 10-h daily reset |
| `RESTART_34H` | 34-h optional cycle restart |
| `OFF_DUTY` | passive off-duty padding (start / end of day) |

## Dataclasses (`models.py`)

### `Location`
Geocoded place.

| Field | Type | Notes |
|---|---|---|
| `label` | str | full Nominatim display name |
| `latitude` | float \| None | required for routing |
| `longitude` | float \| None | required for routing |
| `city` | str \| None | extracted from address payload |
| `state` | str \| None | two-letter US abbreviation |
| `short_label` | property | `"City, ST"` if both present, else `label` |

### `RouteLeg`
One leg of the trip (current → pickup or pickup → dropoff).

| Field | Type | Notes |
|---|---|---|
| `origin` | `Location` | |
| `destination` | `Location` | |
| `distance_miles` | float | from OSRM (real road) or Haversine ×1.18 |
| `duration_minutes` | int | from OSRM or computed via 55 mph fallback |
| `polyline` | `list[[lat, lng]]` | hundreds of points with OSRM, 2 with Haversine |

### `TripRequest`
The fully-resolved input that drives the plan.

| Field | Type | Notes |
|---|---|---|
| `current` | `Location` | |
| `pickup` | `Location` | |
| `dropoff` | `Location` | |
| `current_cycle_used_hours` | float | 0 ≤ x ≤ cycle limit |
| `start_time` | `datetime` | tz-aware; defaults to `now(UTC)` |
| `driver_name` | str | |
| `carrier_name` | str | |
| `carrier_address` | str | |
| `vehicle_numbers` | str | "P-… / T-…" split for the form |
| `commodity` | str | |
| `load_number` | str | |
| `cycle_type` | str | `"70_8"` (default) or `"60_7"` |
| `adverse_driving` | bool | toggle |
| `use_sleeper_berth` | bool | toggle |

### `DutySegment`
A single closed interval on the timeline.

| Field | Type | Notes |
|---|---|---|
| `start` | `datetime` | UTC, inclusive |
| `end` | `datetime` | UTC, exclusive (== next.start) |
| `status` | `DutyStatus` | exactly one |
| `event` | `EventType` | exactly one |
| `location_label` | str | `"City, ST"`, `"Departed City, ST"`, `"X → Y"`, `"near City, ST"` |
| `miles` | float | only > 0 for `DRIVING` segments |

`minutes` is a derived property = `(end − start)` in minutes.

### `StopEvent`
Operational-stop summary surfaced to the user (subset of segments).

| Field | Type | Notes |
|---|---|---|
| `kind` | `EventType` | `PICKUP`, `DROPOFF`, `FUEL` |
| `location` | `Location` | label-only Location instance |
| `planned_minutes` | int | duration |

### `RemarkEntry`
Backend-side remark (not directly used by the frontend table; the
frontend derives its own remark list from segments to also expose
state-line crossings).

| Field | Type |
|---|---|
| `time` | `datetime` |
| `location_label` | str |
| `status` | `DutyStatus` |

### `DailyLog`
One 24-hour RODS sheet.

| Field | Type | Notes |
|---|---|---|
| `date` | str | `YYYY-MM-DD` in home-terminal time base |
| `segments` | list[`DutySegment`] | clipped at midnight |
| `remarks` | list[`RemarkEntry`] | one per status change with location |
| `miles_today` | float | sum of DRIVING segment miles |
| `totals_minutes` | dict[str, int] | per-status totals (always sums to 1440) |

### `TripPlan`
Top-level result.

| Field | Type | Notes |
|---|---|---|
| `request` | `TripRequest` | echoed with parsed locations and metadata |
| `legs` | list[`RouteLeg`] | usually 2: current→pickup, pickup→dropoff |
| `segments` | list[`DutySegment`] | full ordered timeline, no gaps |
| `stops` | list[`StopEvent`] | pickup, dropoff, fuel summary |
| `daily_logs` | list[`DailyLog`] | one per home-terminal day |
| `total_distance_miles` | float | sum of leg distances |
| `total_duration_minutes` | int | sum of segment minutes |
| `warnings` | list[str] | OSRM fallback, 34h restarts, etc. |

## Invariants

The planner guarantees these properties on the timeline:

1. `segments` is ordered by `start` ascending.
2. No gaps: for every adjacent pair, `prev.end == next.start`.
3. No overlaps.
4. Each daily log totals exactly 1440 min (after rounding to 15-min
   increments via largest-remainder distribution; see
   [07-daily-log-rendering.md](07-daily-log-rendering.md)).
5. Driving in any single 14-h window ≤ 11 h (or 13 h with adverse).
6. Total cycle minutes never exceed the cycle limit between consecutive
   `RESTART_34H` events.
