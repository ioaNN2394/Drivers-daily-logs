# 09. Testing

The backend has **26 unit tests**. There are no frontend tests; the
frontend is a presentation layer that consumes the planner output.

## Running the tests

```bash
cd backend
.\venv\Scripts\Activate.ps1     # Windows PowerShell
# venv\Scripts\activate.bat     # Windows CMD
# source venv/Scripts/activate  # Git Bash / macOS / Linux
python manage.py test api
```

Expected output:

```
..........................
----------------------------------------------------------------------
Ran 26 tests in 2.16s

OK
```

## What each test covers

### `test_hos.py` — engine rules (7 tests)

| Test | Verifies |
|---|---|
| `test_fresh_driver_has_full_capacity` | New engine returns 11h/14h/8h-until-break/70h. |
| `test_eight_hour_drive_triggers_break_requirement` | After 8h cumulative driving, `can_drive_minutes() == 0`. |
| `test_break_resets_only_the_break_counter` | `take_break(30)` clears the break counter; daily caps stay. |
| `test_eleven_hour_cap_blocks_driving` | 11h cap stops driving even after a break. |
| `test_ten_hour_reset_restores_daily_capacity` | `take_off_duty_reset()` rebuilds 11h/14h/8h budgets. |
| `test_cycle_limit_is_rolling_and_persists_through_reset` | Cycle counter is **not** refilled by the 10h reset. |
| `test_on_duty_consecutive_thirty_min_satisfies_break` | `consume_on_duty(30+)` clears the break counter (FMCSA). |

### `test_planner.py` — planning + walker (16 tests)

| Test | Verifies |
|---|---|
| `test_short_trip_fits_in_single_day` | Short trip totals 24h in a single log; no fuel stop. |
| `test_long_trip_inserts_fuel_and_rests` | Trips >1000 mi get fuel stops; trips >11h driving get rests. |
| `test_eleven_hour_driving_cap_is_respected` | No window has >11h driving between resets. |
| `test_cycle_exhaustion_triggers_34h_restart` | `cycle_used = 69.5` plus more driving auto-inserts a 34h restart. |
| `test_pickup_and_dropoff_are_on_duty_not_driving` | PICKUP and DROPOFF segments are 60 min `ON_DUTY_NOT_DRIVING`. |
| `test_segments_have_no_gaps` | Adjacent segments share boundaries (no gaps, no overlaps). |
| `test_sleeper_berth_uses_sleeper_status_for_rest` | `use_sleeper_berth = True` makes REST_10H render as SLEEPER. |
| `test_adverse_driving_extends_driving_cap` | `adverse_driving = True` allows up to 13h driving per window. |
| `test_60_7_cycle_lower_capacity` | `cycle_type = "60_7"` triggers restart at 60h, not 70h. |
| `test_drive_segment_labels_are_not_artificial` | DRIVING labels are never of the form `City, ST → City, ST`. |
| `test_every_daily_log_totals_24_hours` | Every `DailyLog.totals_minutes` sums to 1440 min. |
| `test_every_segment_has_a_location_label` | Every segment has a non-empty `location_label` (FMCSA Remarks rule). |
| `test_short_trip_under_1000_miles_has_no_fuel_stop` | Trip < 1,000 mi inserts zero FUEL stops. |
| `test_cycle_used_at_limit_inserts_initial_34h_restart` | `cycle_used == 70` prepends a 34h restart, segment[0] is RESTART_34H. |
| `test_30min_break_satisfied_by_pickup_is_not_double_inserted` | The 60-min pickup absorbs the break; no extra BREAK_30 segment. |
| `test_adverse_and_sleeper_combine_correctly` | Both flags can be combined; rests are SLEEPER, max driving ≤ 13h. |

### `test_api.py` — DRF layer (3 tests)

| Test | Verifies |
|---|---|
| `test_health_returns_ok` | `GET /api/health/` returns `{ "status": "ok" }`. |
| `test_validation_rejects_invalid_cycle_hours` | Out-of-range `current_cycle_used_hours` returns HTTP 400. |
| `test_plan_trip_returns_full_payload` | End-to-end (with fake geocoder) returns all required keys; every daily log totals 1440 min. |

## Test architecture

`backend/api/tests/` contains the suite. Tests use:

- `django.test.SimpleTestCase` (no DB rollback needed — the planner is
  pure).
- `rest_framework.test.APIClient` for the DRF tests.
- A `FakeGeocoder` and a `FakeRouter` injected into `TripPlanner`, so
  no network calls happen during tests.
- `unittest.mock.patch` to replace `NominatimGeocoder` in the API view
  without touching the backend interface.

The fake router accepts a `{(label_a, label_b): miles}` dictionary so
each test scenario can choose precise distances and reproduce edge
cases deterministically.

## What is NOT tested

- The MapLibre map is a presentation layer with no business logic.
- The autocomplete combo box debounces external requests; testing it
  would require a mocked `fetch`. Trade-off accepted for MVP.
- OSRM live behavior. The router has a transparent Haversine fallback
  that is exercised in production; tests use the fake router instead.
