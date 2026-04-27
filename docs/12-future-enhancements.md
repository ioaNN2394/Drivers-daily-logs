# 12. Future enhancements

Concrete, scoped ideas if more time becomes available. Each item lists
the change, the expected payoff and the rough size of the work.

## Routing & locations

- **OSRM with `steps=true`** — pass `steps=true` to OSRM and use
  `legs[*].steps[*].name` to label fuel stops and rest segments with
  `I-65 N near Louisville, KY` instead of just `near Louisville, KY`.
  Closer match to FMCSA Remarks expectations. *(small-to-medium)*
- **Self-hosted OSRM / Nominatim** — the public demo endpoints are rate
  limited. Containerize each behind the same `Geocoder` / `Router`
  interface. *(medium)*
- **Configurable map providers** — read `OSRM_BASE_URL` and
  `NOMINATIM_USER_AGENT` from environment variables instead of
  hardcoding. *(small)*
- **MapTiler / Mapbox styles** — replace OpenFreeMap *Liberty* with a
  paid provider for finer styling and weather overlays. *(small)*

## HOS engine

- **34-hour restart, manual** — currently auto-inserted only when the
  cycle is exhausted. Allow the user to insert a manual restart at a
  chosen time. *(small)*
- **Sleeper-berth split 7/3 or 8/2** — supports the team-driver pattern
  and modern split rest. Big change to the engine state machine.
  *(large)*
- **Yard moves and Personal conveyance** — both are duty-status
  refinements that need explicit driver logging UX (not a planner
  output). *(medium)*
- **Adverse-condition auto-detection** — replace the manual toggle by a
  weather/traffic API call along the route. *(large)*
- **Industry exemptions** — Alaska, Hawaii, agricultural, oilfield,
  drive-away, retail December, school bus, government, utility,
  emergency relief. Each is a different parameterization of `HOSConfig`
  + the planner; add gradually as needed. *(per exemption: small)*

## API

- **Persistence** — store plans in Postgres so users can revisit them
  by ID. Add `GET /api/trips/{id}/`. *(medium)*
- **Authentication** — DRF token auth + per-driver history. *(medium)*
- **Plan diffing** — compare two plans (e.g. before/after adverse
  toggle). *(medium)*
- **Webhook / export** — export the daily logs as PDF on the server
  (currently the print button uses the browser). *(medium)*

## Frontend UX

- **Trip-plan history** — sidebar with previous plans the user has run.
  Requires persistence. *(medium)*
- **Timezone picker for home terminal** — currently UTC; let the user
  pick `America/Chicago`, `America/Los_Angeles`, etc. *(small)*
- **Driver and carrier presets** — store metadata in `localStorage` so
  the form remembers the driver/carrier between sessions. *(small)*
- **Editable daily log** — let the user adjust events on the timeline
  and re-render the sheet. Big change, requires invariant validation.
  *(large)*
- **Localization** — Spanish UI strings (the codebase already mixes
  Spanish/English in user-facing copy). *(medium)*

## Testing

- **End-to-end Playwright tests** — open the form, fill it, assert the
  rendered grid and remarks. Catches regressions in lazy loading,
  IntersectionObserver, and print CSS. *(medium)*
- **Component tests for `DailyLogSheet`** — react-testing-library
  snapshot of the SVG path string for known inputs. *(small)*
- **OSRM contract test** — golden response file + parser test, so a
  schema change in OSRM is caught early. *(small)*

## DevOps

- **CI** — GitHub Actions that run `python manage.py test api` and
  `npm run build` on every push. *(small)*
- **Auto-deploy on merge** — Render and Vercel both support auto-deploy
  on push; enable for `main`. *(trivial)*
- **`python-dotenv`** — load `backend/.env` automatically in local dev
  so devs don't have to export vars manually. *(trivial)*

## Documentation

- **Loom screencast** — 3-5 min walkthrough showing inputs, map, daily
  logs, and a 34-hour restart edge case. *(small)*
- **Architecture diagrams as SVG** — replace the ASCII diagrams in
  [02-architecture.md](02-architecture.md) with proper SVGs. *(small)*
