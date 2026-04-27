# 08. Frontend

The frontend is a small React 19 app built with Vite 8. There is no
state library; everything is local hooks. Types are inferred from JSDoc
where useful.

## Component tree

```
<App>
  ├─ <header>                       title + lede
  ├─ <TripForm onSubmit loading>
  │    ├─ Sample-scenarios <select>
  │    ├─ <LocationCombo> ×3        autocomplete via /api/locations/search
  │    ├─ Cycle hours used <input>
  │    ├─ Cycle type <select>
  │    ├─ Driver/carrier/vehicle/commodity/load <input>×6
  │    ├─ HOS toggles <fieldset>    adverse + sleeper checkboxes
  │    └─ Submit button
  ├─ {error && <div className="error-banner">}
  └─ {plan && <TripResults plan>}
       ├─ <header className="summary-card">
       │    ├─ <dl> distance / duration / logs / stops
       │    └─ {warnings && <div className="warnings-banner">}
       ├─ <section className="map-section">
       │    └─ <Suspense><RouteMap legs></RouteMap></Suspense>
       └─ <section className="stops-section">
            └─ <ol className="stops-list">

(rendered outside .app-shell, full-bleed gray:)
{plan && <DailyLogsSection logs trip>}
       ├─ <header className="daily-logs-header">
       │    └─ "Showing X of Y logs · date range · total miles"
       ├─ <div className="daily-logs-toolbar">
       │    └─ Print / Save as PDF button
       ├─ <DailyLogSheet> × min(N, 8)         (memoized)
       └─ {hasMore && <sentinel + Load more>}
```

## Key files

### `App.jsx`
- Owns the plan state: `plan | error | loading`.
- Memoizes `dailyLogs = plan?.daily_logs` and `trip = plan?.request` so
  `DailyLogSheet`'s `React.memo` does its job.
- Renders the daily-logs section **outside** `.app-shell` so each sheet
  uses the full 1750 px width on a gray background, matching `form.html`.

### `api/client.js`
Two helpers, no abstractions:
- `searchLocations(query, signal)` — the autocomplete endpoint.
- `planTrip(payload)` — the trip planner endpoint.

`API_URL` reads from `import.meta.env.VITE_API_URL` and **must end in
`/api`**.

### `components/LocationCombo.jsx`
Typeahead combo box with:
- Debounced search (280 ms).
- `AbortController` to cancel stale requests.
- Keyboard navigation (Up/Down/Enter/Escape).
- Click-outside to close.
- Two-line display: `City, ST` bold + full Nominatim label as secondary.

### `components/TripForm.jsx`
Plain controlled form, plus:
- `SAMPLE_TRIPS`: 5 preset scenarios (`short`, `long`, `cycle-exhausted`,
  `adverse`, `sleeper`) loaded via the **Sample scenarios** dropdown.
- HOS toggles with descriptive `<small>` captions.
- The cycle hours `<input>` `max` attribute reacts to `cycle_type` (60 or 70).

### `components/RouteMap.jsx`
- Loaded lazily via `React.lazy`. Suspense fallback shows
  *"Loading map…"*.
- Initializes MapLibre once in a `useEffect` and destroys it on unmount.
- Re-runs a second `useEffect` when `legs` changes: removes prior layers
  and re-adds the route source, casing layer, line layer and three
  markers.
- Style: OpenFreeMap *Liberty* with fallback to MapLibre demotiles.
- Container CSS sets `touch-action: none` and `user-select: none` for
  smooth left-click panning.

### `components/TripResults.jsx`
- Trip summary card with `<dl>` of metrics.
- Prominent warnings banner (amber) listing every entry of
  `summary.warnings`.
- Lazy-loaded map section.
- Operational stops list (ordered, with planned minutes per stop).

### `components/DailyLogsSection.jsx`
Incremental rendering of the sheets:

- `INITIAL_WINDOW = 8`, `PAGE_SIZE = 8`.
- `IntersectionObserver` with `rootMargin: '300 px'` watches a sentinel
  and grows the window by 8 every time it intersects.
- Manual *Load more* button as a fallback / accessibility option.
- Reset window when `logs` changes.
- Memoized derivations: `visibleLogs`, `dateRange`, `totalMiles`.

### `components/DailyLogSheet/`
- `DailyLogSheet.jsx`: the paper sheet. See
  [07-daily-log-rendering.md](07-daily-log-rendering.md) for the full
  breakdown of sections.
- `DailyLogSheet.css`: scoped with the `dls-` prefix; mirrors `form.html`
  measurements exactly.
- `timeGrid.js`: SVG geometry constants and helpers (`buildDutyPath`,
  `timeToXSnapped`, `statusToY`).

## Performance recap

| Optimization | Saving |
|---|---|
| MapLibre lazy-loaded | Initial JS 372 KB → 220 KB (~ −41 %). |
| Daily logs incremental | Only 8 SVG sheets in DOM at first paint. |
| `React.memo(DailyLogSheet)` + `useMemo` for `trip` / `dailyLogs` | Already-mounted sheets do not re-render when the window grows. |
| `IntersectionObserver` (`rootMargin: 300 px`) | Pre-loads the next page before the user reaches the bottom. |
| `roundTotalsTo15` (largest-remainder) | Pure JS, runs once per sheet render. |

## Styling conventions

- All daily-log styles use the `dls-` prefix and live in
  `DailyLogSheet.css` (one file).
- App-wide styles use CSS custom properties in `:root`:
  ```css
  --accent: #1a4b9c;       /* FMCSA-style blue */
  --accent-soft: #eaf2ff;
  --bg: #f4f6fa;
  --surface: #ffffff;
  --border: #d3d6de;
  --danger: #c0392b;
  ```
- The print stylesheet (`@media print` in `App.css`) hides everything
  except the `.daily-logs-section` and forces a page break per sheet.

## Browser tab title and PDF filename

`index.html` sets `<title>Driver Daily Log</title>`. The print handler in
`DailyLogsSection.jsx` temporarily appends the date range, so the
suggested PDF filename is `Driver Daily Log - 2026-04-27.pdf` (single
day) or `Driver Daily Log - 2026-04-27_to_2026-04-29.pdf` (multi-day).
