# 07. Daily log rendering

The component [`DailyLogSheet.jsx`](../frontend/src/components/DailyLogSheet/DailyLogSheet.jsx)
ports the original `form.html` paper sheet 1:1 (same dimensions, same
colors, same typography) and parameterizes it with the plan data.

## Sections

### Header
- **Driver number**: 7-character box row (always blank in the MVP).
- **Driver's initials**: derived from `driver_name`, first 2 words.
- **Driver signature line**: rendered text (`driver_name` or `N/A`).
- **Co-driver line**: `N/A` (single-driver MVP).
- **Title**: `DRIVER'S DAILY LOG (ONE CALENDAR DAY — 24 HOURS)`.
- **Cycle line**: `Cycle: 70 hr. / 8 day` or `60 hr. / 7 day`, depending
  on `cycle_type`.
- **Vehicle row** (`P / T`): split of `vehicle_numbers` on `/`. Empty
  halves render as `N/A`.
- **Truck row** (3 trailers): always `N/A`.
- **Date** (right column): `MM/DD/YY` from `log.date`.
- **Total Driving Miles Today**: `miles_today` rounded and zero-padded
  to 3 chars.
- **Multi-day checkbox**: `✓` if the trip spans more than one day.
- **Total Truck Mileage Today**: same value as driving miles, padded to
  4 chars (no co-driver, so truck miles equal driving miles).
- **End date**: same date when single-day, blank otherwise.
- **Home Operating Center and Address**: `carrier_address` or `N/A`.
- **Carrier name** (right-aligned, underlined): `carrier_name` or `N/A`.

### Time grid
Geometry constants in
[`timeGrid.js`](../frontend/src/components/DailyLogSheet/timeGrid.js):

```
HOUR_W   = 52   (px in viewBox, per hour column)
ROW_H    = 38   (px per duty row)
LABEL_H  = 20   (top + bottom hour-label strips)
ROWS     = 4    (Off Duty, Sleeper, Driving, On Duty Not Driving)
GAP      = 8    (space before the 5th totals row)
FIFTH_H  = 38   (5th row of the grid, used for tally marks)
TOTAL_W  = 1248 (HOUR_W × 24)
TOTAL_H  = 226  (full SVG viewBox height)
```

Hour labels at `Midnight, 1..11, Noon, 1..11`, with Midnight and Noon
italic. The grid has the standard quarter-hour ticks (15/30/45 min) inside
each row.

### Duty line
The line is an SVG `<path>` built from `log.segments`:

- Each segment becomes one horizontal run at the row Y of its status.
- Adjacent segments with different statuses are connected by a vertical
  jump.
- **Verticals are snapped to hour boundaries** (`Math.round(min/60) *
  HOUR_W`) so they never land on top of the inner quarter-hour ticks.
- Red dots mark every transition vertex.

### Totals column
Two grids on the right of the SVG, one for HOURS and one for MINUTES,
each 4 rows × 2 columns plus a 5th row for the daily total. Each cell
shows a single digit (e.g. for `8h 30m`: `0|8` and `3|0`).

Per-row totals are rounded to 15-minute increments (00, 15, 30, 45) using
**largest-remainder distribution**, so the four rows always sum to
**exactly 24 h**:

```js
function roundTotalsTo15(totals) {
  // 1. Floor each total to a multiple of 15.
  // 2. Compute the deficit needed to reach 1440.
  // 3. Add 15-min units to rows with the largest fractional remainder.
  // 4. Sum equals 1440 by construction.
}
```

### REMARKS — bracket area
Below the grid, a relative-positioned region renders one bracket per
non-driving segment:

- An inverted-U bracket spans the segment's duration (start → end pcts of
  the day, snapped to hour boundaries).
- A vertical leader drops from the bracket's center.
- A label rotated −55° shows `City, ST` (bold) and the event description
  (`Pickup / 1 hr`, `Fuel stop / 30 min`, `30 min break`, `10 hour break`,
  `34 hour restart`).

### REMARKS — table
A real `<table>` lists every duty-status change in chronological order.

| Column | Content |
|---|---|
| `Time` | `HH:MM` in **home-terminal time (UTC)** with `tabular-nums`. |
| `Location` | The single point where the change happened (origin only). |
| `Duty status` | Full FMCSA name: `Off Duty`, `Sleeper Berth`, `Driving`, `On Duty Not Driving`. |
| `Event` | `Pickup / 1 hr`, `Fuel stop / 30 min`, `30 min break`, `10 hour break`, `34 hour restart`, or `—`. |
| `Notes` | `Destination: …`, `Departed`, `State line crossing: FL → IL` (amber). |

### Bottom section
Three columns: **SHIPPER** (`carrier_name`), **COMMODITY**, **LOAD NO.**.
Empty inputs render as `N/A`.

## Time base

`formatTime(...)` forces `timeZone: 'UTC'` (FMCSA §395.8(f)(1) requires
all log times to use the home-terminal time base, even when the trip
crosses other zones). The header date, the SVG X positions, the bracket
positions, and the table all agree.

## Location decomposition for the table

The planner produces transit-style labels (`Miami, FL → Chicago, IL`)
because they are useful for the bracket text. The table needs the
**point** of the change, so the frontend decomposes labels at its
boundary:

| Planner label | Table location | Notes |
|---|---|---|
| `Miami, FL → Chicago, IL` | `Miami, FL` | `Destination: Chicago, IL` |
| `Departed Chicago, IL` | `Chicago, IL` | `Departed` |
| `Driving near Chicago, IL` | `Chicago, IL` | (empty) |
| `near Chicago, IL` | `Chicago, IL` | (empty) |
| `Chicago, IL` | `Chicago, IL` | (empty) |

## State-line crossings

Detected at the **origin** state of each new segment. When the origin
state differs from the previous remark's origin state, an additional
amber note `State line crossing: FL → IL` is appended in the `Notes`
column.

## Print / Save as PDF

Each [`DailyLogsSection.jsx`](../frontend/src/components/DailyLogsSection.jsx)
shows a *Print / Save as PDF* button. The handler:

1. Sets `document.title` to `Driver Daily Log - YYYY-MM-DD` (or
   `…- YYYY-MM-DD_to_YYYY-MM-DD` for multi-day) so the suggested PDF
   filename is meaningful.
2. Calls `window.print()`.
3. Restores the original title after a tick.

The print stylesheet (`@media print` in `App.css`) hides the app shell,
the toolbar, the header and the load-more sentinel, and forces a page
break after each `.dls-container`.
