# 02. Architecture

## Monorepo layout

```
fullstack/
├── docs/                        canonical documentation (this folder)
├── README.md                    quick start + entry point
├── form.html                    original FMCSA-style HTML reference
├── backend/                     Django 6 + DRF + CORS
│   ├── manage.py
│   ├── runtime.txt              pins Python 3.13.2 for Render
│   ├── requirements.txt         Django, DRF, gunicorn, etc.
│   ├── .env.example             documented backend env vars
│   ├── core/                    Django project (settings, urls, wsgi)
│   └── api/                     main app
│       ├── domain/              framework-agnostic domain layer
│       │   ├── enums.py         DutyStatus, EventType
│       │   ├── config.py        HOSConfig (60/7, 70/8, adverse mode)
│       │   ├── models.py        Location, RouteLeg, DutySegment, …
│       │   ├── hos.py           deterministic HOSEngine
│       │   ├── routing.py       Geocoder + Router (Nominatim, OSRM, Haversine)
│       │   ├── planner.py       TripPlanner (timeline walker)
│       │   └── daily.py         timeline → 24h logs splitter
│       ├── serializers.py       DRF input validation
│       ├── presenters.py        domain → JSON
│       ├── views.py             DRF endpoints
│       ├── urls.py
│       └── tests/               26 unit tests
└── frontend/                    React 19 + Vite 8
    ├── package.json
    ├── vite.config.js
    ├── index.html               <title>Driver Daily Log</title>
    ├── .env.example             VITE_API_URL
    └── src/
        ├── App.jsx
        ├── App.css
        ├── api/client.js        fetch helpers
        └── components/
            ├── TripForm.jsx           inputs + samples + HOS toggles
            ├── LocationCombo.jsx      typeahead combo box
            ├── RouteMap.jsx           MapLibre map (lazy-loaded)
            ├── TripResults.jsx        summary, map, stops list
            ├── DailyLogsSection.jsx   virtualized list + print/PDF
            └── DailyLogSheet/
                ├── DailyLogSheet.jsx  paper-style sheet (memoized)
                ├── DailyLogSheet.css
                └── timeGrid.js        SVG geometry helpers
```

## Layered design

```
┌──────────────────────────────────────────────────────────────────┐
│                         Frontend (React)                         │
│   TripForm   →   client.js   →   TripResults / DailyLogsSection │
│       LocationCombo (autocomplete)        DailyLogSheet (memo)   │
│       RouteMap (lazy MapLibre)            timeGrid.js            │
└────────────────────────────┬─────────────────────────────────────┘
                             │ HTTPS JSON
┌────────────────────────────▼─────────────────────────────────────┐
│                      Backend — DRF layer                         │
│   serializers.py  →  views.py  →  presenters.py                  │
└────────────────────────────┬─────────────────────────────────────┘
                             │ pure-Python objects
┌────────────────────────────▼─────────────────────────────────────┐
│                   Backend — Domain layer                         │
│  config  ─  hos  ─  planner  ─  daily   ←  routing → Nominatim   │
│   ↑                                          (and OSRM)          │
│   └──────────── HOSConfig (cycle, adverse, …) ───────────────────┘
└──────────────────────────────────────────────────────────────────┘
```

The domain layer is **framework-agnostic Python**. It does not import
Django. The DRF layer is a thin adapter on top, so:

- The HOS engine is unit-tested without spinning Django up.
- The router and geocoder are interfaces (`Protocol` types); production
  uses real Nominatim/OSRM, tests use fakes.
- Adding a new external provider only touches `routing.py`.

## Stack

### Backend

| Component | Choice | Reason |
|---|---|---|
| Language | Python 3.13 | latest stable, dataclasses + type hints |
| Web framework | Django 6 + DRF 3.17 | familiar, good HTTP + serializer ergonomics |
| CORS | django-cors-headers | env-driven allowlist |
| WSGI server | gunicorn | required by Render |
| Persistence | SQLite (Django built-ins only) | no app data is persisted |
| Geocoding | Nominatim (OSM) | free, no API key |
| Routing | OSRM public demo | real road geometry |
| Routing fallback | Haversine + average speed | offline-safe |

### Frontend

| Component | Choice | Reason |
|---|---|---|
| UI library | React 19 | latest stable |
| Build tool | Vite 8 | fast, ES module dev server |
| Map | MapLibre GL JS 5 | open-source, vector tiles |
| Map style | OpenFreeMap *Liberty* | no API key, modern look |
| State | local hooks only | scope is small |
| Date / time | native `Intl.DateTimeFormat` | no extra dependencies |

### Why no state library
The form state, the trip plan and the visible daily-log window are all
local hooks. There is no shared global state to justify Redux/Zustand.
`useMemo` keeps `trip` and `dailyLogs` referentially stable so
`React.memo(DailyLogSheet)` does its job.

## Performance choices

- **MapLibre is lazy-loaded** with `React.lazy` + `Suspense`. The
  initial JS payload is ~220 KB (gzip 68 KB); MapLibre's ~1 MB chunk
  only ships when the user actually plans a trip.
- **Daily logs render incrementally**. The first 8 sheets mount; an
  `IntersectionObserver` sentinel + a manual *Load more* button expand
  the visible window by 8 at a time.
- **Sheets are memoized** (`React.memo` with shallow comparator) and
  `App.jsx` memoizes `dailyLogs` and `trip` with `useMemo`, so already-
  mounted sheets do not re-render when the window grows.
- **Polylines come from OSRM** with `overview=full` (hundreds of
  vertices per leg) but only the geometry, not turn-by-turn steps, so
  payload stays manageable.
