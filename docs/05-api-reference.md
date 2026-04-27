# 05. API reference

Base URL (local): `http://localhost:8000/api/`
Base URL (prod): `https://<your-render-app>.onrender.com/api/`

All endpoints return JSON. CORS is configured via `CORS_ALLOWED_ORIGINS`
(see [11-deployment.md](11-deployment.md)).

---

## `GET /api/health/`

Liveness probe.

### Response 200
```json
{ "status": "ok" }
```

---

## `GET /api/locations/search/`

Typeahead proxy to Nominatim. Returns up to `limit` matches.

### Query parameters

| Name | Type | Default | Notes |
|---|---|---|---|
| `q` | string | — | minimum 2 characters; otherwise the endpoint returns `[]` without hitting Nominatim. |
| `limit` | integer | 5 | clamped to `[1, 10]`. |

### Response 200
```json
{
  "results": [
    {
      "label": "Chicago, Cook County, Illinois, United States",
      "short_label": "Chicago, IL",
      "city": "Chicago",
      "state": "IL",
      "latitude": 41.8781,
      "longitude": -87.6298
    }
  ]
}
```

### Response 200 with empty list
```json
{ "results": [] }
```

---

## `POST /api/trips/plan/`

Computes the full trip plan including the route, operational stops and
daily logs. This is the heart of the API.

### Request body

| Field | Type | Required | Notes |
|---|---|---|---|
| `current_location` | string | yes | passed to Nominatim |
| `pickup_location` | string | yes | passed to Nominatim |
| `dropoff_location` | string | yes | passed to Nominatim |
| `current_cycle_used_hours` | number | yes | `0 ≤ x ≤ 70` (or 60 with `cycle_type=60_7`) |
| `start_time` | ISO datetime | no | defaults to server `now(UTC)` |
| `driver_name` | string | no | for the log signature line |
| `carrier_name` | string | no | for the log header and Shipper field |
| `carrier_address` | string | no | for the Home Operating Center line |
| `vehicle_numbers` | string | no | `"P-101 / T-202"` split on `/` |
| `commodity` | string | no | for the Commodity field |
| `load_number` | string | no | for the Load No. field |
| `cycle_type` | enum | no | `"70_8"` (default) or `"60_7"` |
| `adverse_driving` | boolean | no | default `false` |
| `use_sleeper_berth` | boolean | no | default `false` |

### Example request
```json
{
  "current_location": "Chicago, IL",
  "pickup_location": "Indianapolis, IN",
  "dropoff_location": "Atlanta, GA",
  "current_cycle_used_hours": 12.5,
  "start_time": "2026-04-27T08:00:00Z",
  "driver_name": "Jane Driver",
  "carrier_name": "Acme Transport",
  "carrier_address": "123 Main St, Chicago, IL",
  "vehicle_numbers": "TR-101 / TL-202",
  "commodity": "General freight",
  "load_number": "LD-9001",
  "cycle_type": "70_8",
  "adverse_driving": false,
  "use_sleeper_berth": false
}
```

### Response 200 (abridged)
```json
{
  "summary": {
    "total_distance_miles": 715.4,
    "total_duration_minutes": 940,
    "warnings": []
  },
  "request": {
    "current_location": { "label": "...", "short_label": "Chicago, IL", "latitude": 41.88, "longitude": -87.63, "city": "Chicago", "state": "IL" },
    "pickup_location":  { "...": "..." },
    "dropoff_location": { "...": "..." },
    "current_cycle_used_hours": 12.5,
    "start_time": "2026-04-27T08:00:00+00:00",
    "driver_name": "Jane Driver",
    "carrier_name": "Acme Transport",
    "carrier_address": "123 Main St, Chicago, IL",
    "vehicle_numbers": "TR-101 / TL-202",
    "commodity": "General freight",
    "load_number": "LD-9001",
    "cycle_type": "70_8",
    "adverse_driving": false,
    "use_sleeper_berth": false
  },
  "route": {
    "legs": [
      {
        "from": { "...": "..." },
        "to":   { "...": "..." },
        "distance_miles": 184.0,
        "duration_minutes": 200,
        "polyline": [[41.88, -87.63], "...hundreds of [lat,lng] points..."]
      }
    ]
  },
  "stops": [
    { "kind": "PICKUP",  "location": "Indianapolis, IN", "minutes": 60 },
    { "kind": "DROPOFF", "location": "Atlanta, GA",      "minutes": 60 }
  ],
  "segments": [
    {
      "start": "2026-04-27T08:00:00+00:00",
      "end":   "2026-04-27T11:20:00+00:00",
      "minutes": 200,
      "miles": 184.0,
      "status": "DRIVING",
      "event": "DRIVE",
      "location": "Departed Chicago, IL"
    }
  ],
  "daily_logs": [
    {
      "date": "2026-04-27",
      "miles_today": 540.0,
      "totals_minutes": {
        "OFF_DUTY": 480,
        "SLEEPER": 0,
        "DRIVING": 600,
        "ON_DUTY_NOT_DRIVING": 360
      },
      "segments": [ "..." ],
      "remarks": [
        { "time": "2026-04-27T08:00:00+00:00", "location": "Chicago, IL", "status": "DRIVING" }
      ]
    }
  ]
}
```

### Possible warnings

The `summary.warnings` array surfaces non-fatal issues:

- `"Cycle exhausted at start; a 34-hour restart was inserted."`
- `"Cycle exhausted mid-trip; a 34-hour restart was inserted."`
- `"OSRM routing was unavailable; route geometry, distance and duration use a haversine approximation. Real-road accuracy may be reduced."`
- `"Planner aborted: max iterations exceeded."` (defensive guard, should not happen in practice)

### Errors

All errors return HTTP 400 with a body of:

```json
{ "error": "human-readable message", "code": "GEOCODING_FAILED | ROUTING_FAILED | PLANNING_FAILED" }
```

Validation errors return DRF's per-field structure (e.g. `{ "current_cycle_used_hours": ["Ensure this value is greater than or equal to 0."] }`).
