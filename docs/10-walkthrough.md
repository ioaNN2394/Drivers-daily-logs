# 10. End-to-end walkthrough

This walkthrough follows a single trip through every layer of the system,
showing exactly what gets generated.

## Inputs

The user fills the form (everything else stays at default):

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

## 1. Frontend → backend

Each location field uses `<LocationCombo>`. As the user types `"Chi"`,
the component:

1. Waits 280 ms (debounce).
2. Cancels any in-flight request via `AbortController`.
3. Calls `GET /api/locations/search/?q=Chi&limit=6`.
4. Renders matches in a dropdown; the user picks `Chicago, IL`.

When the form is submitted, the frontend posts to
`POST /api/trips/plan/` with the JSON body shown in
[05-api-reference.md](05-api-reference.md).

## 2. Backend pipeline

1. **Serializer validates inputs.** `current_cycle_used_hours = 12.5` is
   in `[0, 70]`; all three locations are non-empty.
2. **Geocoding via Nominatim.** Each label becomes a `Location`:
   ```
   Chicago, IL        → (41.8781, -87.6298)
   Indianapolis, IN   → (39.7684, -86.1581)
   Atlanta, GA        → (33.7490, -84.3880)
   ```
3. **Effective `HOSConfig`.** `cycle_type = "70_8"` and `adverse_driving
   = False`, so the engine uses 11h driving / 14h window / 70h cycle.
   `cycle_used_min = 750`. Not exhausted, no preliminary restart.
4. **Routing via `OSRMRouter` (with `HaversineRouter` fallback).**
   - Leg 1 `Chicago → Indianapolis`: ~ 184 mi, ~ 3h20 driving, polyline
     of ~600 points along I-65.
   - Leg 2 `Indianapolis → Atlanta`: ~ 533 mi, ~ 9h40 driving, polyline
     of ~1500 points along I-65 then I-75.
   - Trip total: ~ 717 mi.
5. **Timeline walker** starts at `clock = 2026-04-27 08:00 UTC` with the
   driver at Chicago, IL, on duty (about to drive).

## 3. Generated segment timeline

(Numbers are illustrative; OSRM's exact distance and the snap to hour
boundaries can shift by ±15 min in practice.)

| # | Window | Duration | Status | Event | Location label | Miles |
|---|---|---|---|---|---|---|
| 1 | 08:00–11:20 | 200 m | DRIVING | DRIVE | Departed Chicago, IL | 184 |
| 2 | 11:20–12:20 | 60 m | ON_DUTY_NOT_DRIVING | PICKUP | Indianapolis, IN | 0 |
| 3 | 12:20–18:30 | 370 m | DRIVING | DRIVE | Indianapolis, IN → Louisville, KY | 339 |
| 4 | 18:30–22:00 | 210 m | DRIVING | DRIVE | Louisville, KY → Chattanooga, TN | 192 |
| 5 | 22:00–08:00+1 | 600 m | OFF_DUTY | REST_10H | near Chattanooga, TN | 0 |
| 6 | 08:00+1–10:24 | 144 m | DRIVING | DRIVE | Chattanooga, TN → Atlanta, GA | 132 |
| 7 | 10:24–11:24 | 60 m | ON_DUTY_NOT_DRIVING | DROPOFF | Atlanta, GA | 0 |

### Why each insertion happens

- The pickup (#2) is mandatory at the leg-1 milestone (184 mi).
- The total trip distance is **717 mi (< 1,000 mi)**, so **no fuel stop
  is inserted**. The engine fires `FUEL` only when cumulative miles
  cross 1,000.
- After 8h cumulative driving the engine triggers the 30-min break
  requirement. The 60-min pickup is a consecutive on-duty block of ≥ 30
  minutes and **already satisfies** the break per FMCSA §395.3(a)(3)(ii),
  so the planner does **not** insert an additional 30-min off-duty break.
- Segment #5 is a 10-hour reset because the 11-hour driving cap or the
  14-hour window is reached; the engine inserts `REST_10H` and the
  driver returns with a fresh 11/14 budget.
- Cycle hours used ends at `12.5 + (driving + on-duty) ≈ 27 h`, well
  below 70 h, so no 34-hour restart is needed.

## 4. Daily-log split

Two daily logs are produced, each totaling exactly 1440 min.

### Log #1 — `2026-04-27`

Padded with `OFF_DUTY` from 00:00 to 08:00 (the trip starts at 08:00).
Then segments 1–5 fill the rest of the day; segment 5 (the 10-hour
reset) is split at midnight.

| Status | Minutes | HH:MM |
|---|---|---|
| OFF_DUTY (padding + part of REST_10H) | 600 | 10:00 |
| SLEEPER | 0 | 00:00 |
| DRIVING | 690 | 11:30 |
| ON_DUTY_NOT_DRIVING | 60 | 01:00 |
| **Day total** | **1350** | **22:30** |

`roundTotalsTo15` redistributes the rounding so the four cells sum to
exactly 1440. The right-side TOTAL HOURS row always reads `24:00`.

#### Remarks table

| Time | Location | Duty status | Event | Notes |
|---|---|---|---|---|
| 08:00 | Chicago, IL | Driving | — | Departed |
| 11:20 | Indianapolis, IN | On Duty Not Driving | Pickup / 1 hr | — |
| 12:20 | Indianapolis, IN | Driving | — | Destination: Louisville, KY |
| 18:30 | Louisville, KY | Driving | — | Destination: Chattanooga, TN; State line crossing: KY → TN |
| 22:00 | Chattanooga, TN | Off Duty | 10 hour break | — |

#### Bracket visualization

Above the table, the bracket area shows:
- A 1-hour bracket at 11:20 → `Indianapolis, IN / Pickup / 1 hr`.
- A wide bracket from 22:00 to midnight → `Chattanooga, TN / 10 hour break`.

(Driving segments do not generate brackets — driving is the implicit
between-bracket activity.)

#### Duty line on the SVG grid

The `<path>` traces:
- row 1 (Off Duty) — 00:00–08:00 and 22:00–24:00.
- row 3 (Driving) — 08:00–11:00, 12:00–18:00, 19:00–22:00.
- row 4 (On Duty Not Driving) — 11:00–12:00.

Red dots mark every transition vertex; verticals only land on hour
borders.

### Log #2 — `2026-04-28`

Continuation of `REST_10H` from 00:00 to 08:00, then segments 6 and 7,
then the day is padded with `OFF_DUTY` until midnight.

| Status | Minutes | HH:MM |
|---|---|---|
| OFF_DUTY | 1280 | 21:20 |
| DRIVING | 100 | 01:40 |
| ON_DUTY_NOT_DRIVING | 60 | 01:00 |
| **Day total** | **1440** | **24:00** |

Remarks: `08:00 Chattanooga, TN — Driving (Departed)` and `10:24 Atlanta, GA — On Duty Not Driving — Dropoff / 1 hr`.

## 5. What the user sees on screen

1. **Trip summary card**: `Total distance 717 mi`, `Total duration 21h
   30m`, `Daily logs generated 2`, `Stops 2`. No warnings.
2. **Map** (lazy-loaded): vector basemap, blue route line that **follows
   real highways** (I-65 and I-75), three colored markers with popups,
   fit to the route bounds with padding.
3. **Operational stops list**: ordered list of pickup, dropoff with
   their planned minutes.
4. **Daily logs section** (full-width on a `#f0f0f0` background, max
   1750 px sheet width):
   - Header: `Showing 2 of 2 logs · 2026-04-27 → 2026-04-28 · 717 mi
     total`.
   - **Print / Save as PDF** button (sets the document title to
     `Driver Daily Log - 2026-04-27_to_2026-04-28` before printing).
   - Two `DailyLogSheet` cards rendered immediately (under the 8-sheet
     window so no `Load more` button appears).
   - Each sheet includes the populated header (driver, vehicle, date,
     miles, carrier), the SVG grid with the drawn duty line and red
     transition dots, the totals column showing `10:00 / 00:00 / 11:30 /
     01:00 / TOTAL 24:00`, the bracket visualization, and the textual
     remarks table.

## 6. Edge cases the system handles correctly

| Scenario | Behavior |
|---|---|
| `cycle_used_hours = 70` | A 34-h restart segment is prepended; warning *"Cycle exhausted at start; a 34-hour restart was inserted."* |
| Mid-trip cycle exhaustion | The walker inserts a `RESTART_34H` and continues; warning *"Cycle exhausted mid-trip; a 34-hour restart was inserted."* |
| OSRM unreachable | The route falls back to Haversine; the polyline is straight but the planner still produces a complete plan. The summary banner shows the OSRM warning. |
| State-line crossing | Detected by comparing the origin state of each consecutive segment; surfaced as an amber-highlighted note in the remarks table. |
| Multi-day trip | Each daily log is split at home-terminal midnight (UTC); leading/trailing portions padded with `OFF_DUTY` so totals are always 1440 min. |
| Adverse driving conditions | With the toggle on, the engine permits 13 h driving and 16 h window, applied uniformly across the trip. |
| Sleeper berth | With the toggle on, the same 10 h reset and 34 h restart segments render in row 2 (Sleeper Berth) of the grid instead of row 1 (Off Duty). |
| 30-min break absorbed | A 60-min pickup or 30-min fuel stop satisfies the break; no extra `BREAK_30` segment is emitted. |
| Trip with 25+ daily logs | Initial render shows 8 sheets; *Load more* + IntersectionObserver mount the rest progressively. |
