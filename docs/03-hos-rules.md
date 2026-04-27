# 03. HOS rules

All values live in [`backend/api/domain/config.py`](../backend/api/domain/config.py)
as `HOSConfig`. Times are integer minutes everywhere to avoid float drift.

## Core rules — always applied

| Rule | Value | FMCSA reference |
|---|---|---|
| Daily off-duty reset | 10 h consecutive | §395.3(a)(1) |
| Driving cap per window | 11 h | §395.3(a)(3) |
| Driving window | 14 h after reset | §395.3(a)(2) |
| 30-min break trigger | after 8 h cumulative driving | §395.3(a)(3)(ii) |
| 34-hour restart | optional cycle reset | §395.3(c) |
| Pickup duration | 60 min, On Duty Not Driving | assessment requirement |
| Dropoff duration | 60 min, On Duty Not Driving | assessment requirement |
| Fuel cadence | every 1,000 mi, 30 min On Duty Not Driving | assessment requirement |
| Average drive speed (fallback) | 55 mph | MVP fallback |

## Cycle — selectable per request

| Cycle type | `cycle_type` | Limit | Window |
|---|---|---|---|
| Daily-operating carrier | `"70_8"` | 70 h | 8 days rolling |
| Non-daily carrier | `"60_7"` | 60 h | 7 days rolling |

The cycle counter is rolling but does **not** roll back within a single
trip. Once the limit is reached, the planner inserts a 34-hour restart
and resets the counter to zero.

## Adverse driving conditions — toggle

When `adverse_driving = True`:

| Cap | Normal | Adverse |
|---|---|---|
| Driving per window | 11 h | **13 h** (+ 2 h) |
| Driving window | 14 h | **16 h** (+ 2 h) |
| Cycle | unchanged | unchanged |

The toggle applies to the entire trip. FMCSA's actual rule requires the
condition to be unforeseen (sudden weather, accident); the UI exposes it
as a manual flag because the planner has no way to detect it.

## Sleeper berth — toggle

When `use_sleeper_berth = True`:

- The 10-hour daily reset (`REST_10H` event) is recorded with
  `DutyStatus.SLEEPER` instead of `OFF_DUTY`.
- The 34-hour restart (`RESTART_34H` event) is also recorded as `SLEEPER`.
- The visual grid draws those segments in **row 2** (Sleeper Berth)
  instead of **row 1** (Off Duty). HOS effect is identical.

The split sleeper (7/3 or 8/2) is **not** implemented.

## 34-hour restart — automatic

The planner does **not** reject trips when the cycle is exhausted.
Instead:

- If `current_cycle_used_hours >= cycle_limit` at submission, a
  `RESTART_34H` segment of exactly 34 h is **prepended** before any
  driving. The driver clock advances 34 h. A warning is added:
  *"Cycle exhausted at start; a 34-hour restart was inserted."*
- If the cycle exhausts **mid-trip**, the timeline walker inserts a
  `RESTART_34H` segment in place of the next 10-h reset and continues.
  Warning: *"Cycle exhausted mid-trip; a 34-hour restart was inserted."*

## How the engine enforces these rules

`HOSEngine` (in `hos.py`) is the single source of truth. The planner
**always** asks the engine before driving; it never bypasses any check.

```python
class HOSEngine:
    def can_drive_minutes(self) -> int:
        """min(driving_remaining, window_remaining,
                minutes_until_break, cycle_remaining)."""

    def consume_driving(self, minutes): ...
    def consume_on_duty(self, minutes):
        # >= 30 min consecutive on-duty also satisfies the 30-min break.
    def take_break(self, minutes):       # only resets the break counter
    def take_off_duty_reset(self):       # 10h reset; cycle unchanged
    def take_34h_restart(self):          # cycle counter -> 0
    def cycle_remaining(self): ...
    def driving_remaining(self): ...
    def window_remaining(self): ...
    def minutes_until_break(self): ...
```

The 30-minute break is satisfied by **any** 30-minute consecutive
non-driving block — off-duty, sleeper, or on-duty-not-driving — per
FMCSA. The engine clears the break counter when `consume_on_duty(>= 30)`
is called, so a pickup, dropoff or fuel stop absorbs it without a
separate break segment.

## Per-segment status mapping

| Event | Duty status |
|---|---|
| `DRIVE` | DRIVING |
| `PICKUP` | ON_DUTY_NOT_DRIVING |
| `DROPOFF` | ON_DUTY_NOT_DRIVING |
| `FUEL` | ON_DUTY_NOT_DRIVING |
| `BREAK_30` | OFF_DUTY |
| `REST_10H` | OFF_DUTY (or SLEEPER if toggle on) |
| `RESTART_34H` | OFF_DUTY (or SLEEPER if toggle on) |
| `OFF_DUTY` (padding) | OFF_DUTY |

## Validation behavior

| Input | Result |
|---|---|
| `current_cycle_used_hours < 0` | HTTP 400 with `code=PLANNING_FAILED` |
| `current_cycle_used_hours > cycle_limit` | HTTP 400 with explicit message |
| `current_cycle_used_hours == cycle_limit` | accepts; auto-inserts 34h restart |
| `0 ≤ used < limit` | normal planning |
