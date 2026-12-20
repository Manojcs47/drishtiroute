# 05 — API specification

- **Base URL:** the HTTP API default endpoint `https://{api-id}.execute-api.ap-south-1.amazonaws.com`, using the `$default` stage, so there is no stage prefix. Locally, it is `http://127.0.0.1:8000`.
- **Origin:** UI and API share one origin. There is no CORS.
- **Authentication:** none. The API is public, throttled, and exposes only preset inputs.
- **Versioning:** `algorithm_version` appears in every analysis response. Any breaking change to the contract bumps it.

## 1. Endpoints

| Method | Route | Purpose | Auth | Throttle (rate/s, burst) |
| --- | --- | --- | --- | --- |
| GET | `/` | Single-page UI (`index.html`) | None | 5 / 10 (default route settings) |
| GET | `/static/{file}` | Only `app.js` and `app.css` | None | 5 / 10 |
| POST | `/analyse` | Live or replay analysis | None | **1 / 3** |

Undeclared routes are answered by API Gateway with 404 `{"message":"Not Found"}`. Throttled requests get 429 `{"message":"Too Many Requests"}`. Neither body is JSON from our application, so clients must handle both (FR-023).

## 2. Common response headers

| Header | Value | Applies to |
| --- | --- | --- |
| `Content-Type` | `text/html; charset=utf-8`, `application/javascript; charset=utf-8`, `text/css; charset=utf-8` or `application/json; charset=utf-8` | All |
| `Cache-Control` | `no-store` | All |
| `X-Content-Type-Options` | `nosniff` | All |
| `Referrer-Policy` | `no-referrer` | All |
| `Content-Security-Policy` | `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'` | HTML |

## 3. `GET /` and `GET /static/{file}`

The handler serves files from a fixed map. The request path is never used to build a filesystem path.

| Path | File | Status |
| --- | --- | --- |
| `/` | `src/web/index.html` | 200 |
| `/static/app.js` | `src/web/app.js` | 200 |
| `/static/app.css` | `src/web/app.css` | 200 |
| Any other `/static/*` (including `..`, encoded traversal, or a different case) | — | 404 JSON `{"status":"error","error":{"code":"NOT_FOUND","message":"Not found"}}` |

## 4. `POST /analyse`: request

The client sends `Content-Type: application/json`. The body must be no larger than **4096 bytes** after base64 decoding, which happens when `isBase64Encoded` is set.

### 4.1 JSON Schema (normative documentation; implemented by hand in `validation.py`)

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "AnalyseRequest",
  "type": "object",
  "additionalProperties": false,
  "required": ["mode"],
  "properties": {
    "mode": { "enum": ["live", "replay"] },
    "corridor_id": { "enum": ["delhi_agra"] },
    "scenario_id": { "enum": ["morning_fog_v1"] },
    "max_delay_hours": { "type": "integer", "minimum": 0, "maximum": 6, "default": 4 },
    "planned_start_utc": { "type": "string", "format": "date-time" }
  },
  "allOf": [
    { "if": { "properties": { "mode": { "const": "live" } } },
      "then": { "required": ["corridor_id"],
                "not": { "required": ["scenario_id"] } } },
    { "if": { "properties": { "mode": { "const": "replay" } } },
      "then": { "required": ["scenario_id"],
                "not": { "anyOf": [ { "required": ["corridor_id"] },
                                    { "required": ["planned_start_utc"] } ] } } }
  ]
}
```

The allowlists grow only through code changes:

- `delhi_karnal` is accepted as a `corridor_id` (P1-3, enabled 20 Dec 2026 after its live smoke pass, TC-072).
- `archived_fog_2025_12_30` is accepted as a `scenario_id` (P1-1, enabled 19 Dec 2026).

### 4.2 Validation rules (all return 400 `BAD_INPUT` with `error.field`)

| # | Rule | `field` |
| --- | --- | --- |
| V1 | `content-type` must start with `application/json` | `content-type` |
| V2 | The body must be at most 4096 bytes after decoding | `body` |
| V3 | The body must be UTF-8 JSON. `NaN`, `Infinity` and duplicate keys are rejected. The top level must be an object. | `body` |
| V4 | Unknown keys are rejected | the key name |
| V5 | `mode` must be present and in the enum | `mode` |
| V6 | Live requires `corridor_id` and forbids `scenario_id`. Replay requires `scenario_id` and forbids `corridor_id` and `planned_start_utc`. | the offending key |
| V7 | `corridor_id` and `scenario_id` must be allowlisted strings | the key |
| V8 | `max_delay_hours` must satisfy `type(x) is int` and 0 ≤ x ≤ 6. `true`, `4.0` and `"4"` are rejected. | `max_delay_hours` |
| V9 | `planned_start_utc` must parse with an explicit offset (`Z` or `±HH:MM`) and satisfy `now − 300 s ≤ t ≤ now + 43200 s` | `planned_start_utc` |

### 4.3 Example requests

```json
{"mode":"live","corridor_id":"delhi_agra","max_delay_hours":4}
```

```json
{"mode":"live","corridor_id":"delhi_agra","max_delay_hours":6,"planned_start_utc":"2026-12-19T06:00:00+05:30"}
```

```json
{"mode":"replay","scenario_id":"morning_fog_v1","max_delay_hours":4}
```

## 5. `POST /analyse`: 200 response

A 200 response is returned for `comparison_available`, `no_material_benefit` and `insufficient_data`.

### 5.1 Field reference

Numbers are rounded to 3 decimals when serialized. Ranking always uses unrounded values.

| Field | Type | Meaning |
| --- | --- | --- |
| `request_id` | string | The Lambda `aws_request_id`, for log correlation |
| `mode` | `"live"` or `"replay"` | Echoes the request. Never changed. |
| `status` | enum | `comparison_available`, `no_material_benefit` or `insufficient_data` |
| `algorithm_version` | string | `"1.0"` |
| `generated_utc` | ISO 8601 Z | Server time when the response was built |
| `route.corridor_id` | string or null | Live: the corridor. Replay: null. |
| `route.label` | string | e.g. `"Delhi → Agra"` |
| `route.source` | `"amazon_location"` or `"synthetic"` | Where the route came from. Replay routes (including P1-1) are authored, so they are `"synthetic"`. |
| `route.distance_m` | number | Total provider distance in metres |
| `route.nominal_duration_s` | number | Total provider duration in seconds |
| `route.bin_count` | int | N |
| `route.bins[]` | array | Per bin: `index`, `start_m`, `end_m`, `distance_m`, `midpoint_offset_s`, `nominal_duration_s`, `grid_offset_km` (number, or null in replay) |
| `provenance.data_kind` | enum | `live_forecast`, `synthetic` or `archived_model` |
| `provenance.data_label` | string | Shown verbatim in the mode banner |
| `provenance.weather_provider` | string | `"open-meteo"` or `"fixture"` |
| `provenance.weather_model` | string or null | `"ecmwf_ifs"`, or null for synthetic |
| `provenance.weather_retrieved_utc` | ISO or null | When the forecast was fetched (or captured, for archived) |
| `provenance.model_run_utc` | ISO or null | P1-2. Null means "run time unavailable". |
| `provenance.route_provider` | string | `"amazon_location"` or `"fixture"` |
| `provenance.route_retrieved_utc` | ISO or null | When the live route was fetched |
| `provenance.scenario` | object or null | `{id, label, description, notes[]}` in replay |
| `provenance.attribution[]` | array | `{text, url}` entries |
| `baseline_departure_utc` | ISO Z | d0 |
| `candidates[]` | array | Sorted by `delay_hours` ascending. See §5.2. |
| `selected_candidate_id` | string or null | Null only when `insufficient_data` |
| `selection` | object | See §5.3 |
| `warnings[]` | array | `{code, message}`; see §5.4 |

### 5.2 Candidate object

| Field | Type | Meaning |
| --- | --- | --- |
| `id` | string | `"d+0"` … `"d+6"` |
| `delay_hours` | int | k |
| `departure_utc` | ISO Z | d0 + k h |
| `rankable` | bool | Coverage is complete |
| `coverage` | number 0–1 | Valid evaluations ÷ (N × 3) |
| `burden` | object or null | `{nominal, min, max, by_scenario: {"0.8", "1.0", "1.2"}}` in equivalent km. Null if not rankable. |
| `km_below_500`, `km_below_200` | number or null | Nominal, sample-based. These overlap and must not be added together. |
| `minutes_below_500` | number or null | Nominal |
| `min_visibility_m` | number or null | Nominal |
| `bins[]` | array | `{index, visibility_m (number or null), eta_utc}` at nominal timing |

### 5.3 Selection object

| Field | Type | Meaning |
| --- | --- | --- |
| `rule` | string | `"earliest_within_tolerance_of_min_worst_case"` |
| `reason_code` | enum | `LATER_DEPARTURE_REDUCES_WORST_CASE`, `BASELINE_NEAR_BEST`, `ZERO_DELAY_BUDGET` or `WEATHER_INCOMPLETE` |
| `tolerance_equivalent_km` | number | ε |
| `min_worst_case_equivalent_km` | number or null | W_min |
| `improvement_equivalent_km` | number or null | W(d0) − W(sel). 0 when the baseline is selected; null when the data are insufficient. |
| `nominal_improvement_equivalent_km` | number or null | E(d0, 1.0) − E(sel, 1.0). May be negative. |
| `improvement_percent` | number or null | Only when W(d0) > 0 and a later departure is selected |
| `timing_multipliers` | array | `[0.8, 1.0, 1.2]` |
| `penalty_cutoff_m` | number | 1000 |

### 5.4 Warning codes

| Code | When |
| --- | --- |
| `ADVISORY_ONLY` | Always: "Planning aid using model forecasts. Not a safety assessment. Follow official advisories." |
| `APPROXIMATE_TIMING` | Always: constant speed within legs, traffic ignored, fixed route |
| `COARSE_GRID` | Live and archived: about 9 km model cells, midpoint sampling |
| `HAZE_NOT_FOG` | Always when the weather is a model forecast: visibility may reflect haze or smog |
| `RUN_TIME_UNAVAILABLE` | Live when `model_run_utc` is null |
| `LARGE_GRID_OFFSET` | Any `grid_offset_km` > 10 |
| `SYNTHETIC_DATA` | Replay with a synthetic fixture |
| `ARCHIVED_DATA` | Replay with an archived fixture: "stitched short-lead model output; not observations" |
| `PARTIAL_COVERAGE` | `insufficient_data` |
| `ROUTE_NOTICE` | Amazon Location returned notices (only the codes are passed on) |

### 5.5 Example: replay `morning_fog_v1`, `max_delay_hours` 4

These values are computed from the synthetic fixture. Two of the five candidates are abbreviated; their values are in [04 §5.10](04-system-design.md).

```json
{
  "request_id": "6f1c…",
  "mode": "replay",
  "status": "comparison_available",
  "algorithm_version": "1.0",
  "generated_utc": "2026-12-18T10:15:02Z",
  "route": {"corridor_id": null, "label": "Illustrative synthetic corridor (80 km)", "source": "synthetic",
            "distance_m": 80000, "nominal_duration_s": 4200, "bin_count": 4,
            "bins": [{"index": 0, "start_m": 0, "end_m": 20000, "distance_m": 20000,
                      "midpoint_offset_s": 600, "nominal_duration_s": 1200, "grid_offset_km": null}]},
  "provenance": {"data_kind": "synthetic",
                 "data_label": "Illustrative synthetic corridor — not real weather or a real road",
                 "weather_provider": "fixture", "weather_model": null, "weather_retrieved_utc": null,
                 "model_run_utc": null, "route_provider": "fixture", "route_retrieved_utc": null,
                 "scenario": {"id": "morning_fog_v1", "label": "Morning fog clearing (synthetic)",
                              "description": "…", "notes": []},
                 "attribution": []},
  "baseline_departure_utc": "2026-01-10T00:30:00Z",
  "candidates": [
    {"id": "d+0", "delay_hours": 0, "departure_utc": "2026-01-10T00:30:00Z", "rankable": true, "coverage": 1.0,
     "burden": {"nominal": 72.0, "min": 72.0, "max": 72.0, "by_scenario": {"0.8": 72.0, "1.0": 72.0, "1.2": 72.0}},
     "km_below_500": 80.0, "km_below_200": 80.0, "minutes_below_500": 70.0, "min_visibility_m": 100.0,
     "bins": [{"index": 0, "visibility_m": 100.0, "eta_utc": "2026-01-10T00:40:00Z"}]},
    {"id": "d+2", "delay_hours": 2, "departure_utc": "2026-01-10T02:30:00Z", "rankable": true, "coverage": 1.0,
     "burden": {"nominal": 27.0, "min": 19.8, "max": 36.0, "by_scenario": {"0.8": 36.0, "1.0": 27.0, "1.2": 19.8}},
     "km_below_500": 20.0, "km_below_200": 0.0, "minutes_below_500": 15.0, "min_visibility_m": 362.5,
     "bins": [{"index": 2, "visibility_m": 362.5, "eta_utc": "2026-01-10T03:17:30Z"}]},
    {"id": "d+3", "delay_hours": 3, "departure_utc": "2026-01-10T03:30:00Z", "rankable": true, "coverage": 1.0,
     "burden": {"nominal": 0.0, "min": 0.0, "max": 0.0, "by_scenario": {"0.8": 0.0, "1.0": 0.0, "1.2": 0.0}},
     "km_below_500": 0.0, "km_below_200": 0.0, "minutes_below_500": 0.0, "min_visibility_m": 1583.333,
     "bins": []}
  ],
  "selected_candidate_id": "d+3",
  "selection": {"rule": "earliest_within_tolerance_of_min_worst_case",
                "reason_code": "LATER_DEPARTURE_REDUCES_WORST_CASE",
                "tolerance_equivalent_km": 1.6, "min_worst_case_equivalent_km": 0.0,
                "improvement_equivalent_km": 72.0, "nominal_improvement_equivalent_km": 72.0,
                "improvement_percent": 100.0, "timing_multipliers": [0.8, 1.0, 1.2], "penalty_cutoff_m": 1000},
  "warnings": [{"code": "ADVISORY_ONLY", "message": "…"}, {"code": "APPROXIMATE_TIMING", "message": "…"},
               {"code": "SYNTHETIC_DATA", "message": "…"}]
}
```

In a real response, `bins[]` arrays are complete (N entries) and all 5 candidates are present.

### 5.6 Example: live, no material benefit

This is an **illustrative shape**, not a measured result.

```json
{
  "request_id": "…", "mode": "live", "status": "no_material_benefit", "algorithm_version": "1.0",
  "route": {"corridor_id": "delhi_agra", "label": "Delhi → Agra", "source": "amazon_location",
            "distance_m": "<from provider>", "nominal_duration_s": "<from provider>", "bin_count": 12, "bins": ["…"]},
  "provenance": {"data_kind": "live_forecast", "data_label": "Live model forecast",
                 "weather_provider": "open-meteo", "weather_model": "ecmwf_ifs",
                 "weather_retrieved_utc": "…", "model_run_utc": null,
                 "route_provider": "amazon_location", "route_retrieved_utc": "…", "scenario": null,
                 "attribution": [{"text": "Weather data by Open-Meteo.com (CC BY 4.0); model: ECMWF IFS", "url": "https://open-meteo.com/"},
                                 {"text": "Routing: Amazon Location Service — data attribution", "url": "https://docs.aws.amazon.com/location/latest/developerguide/data-attribution.html"}]},
  "baseline_departure_utc": "…",
  "candidates": ["… all burdens 0.0 …"],
  "selected_candidate_id": "d+0",
  "selection": {"reason_code": "BASELINE_NEAR_BEST", "improvement_equivalent_km": 0.0, "…": "…"},
  "warnings": [{"code": "RUN_TIME_UNAVAILABLE", "message": "…"}, {"code": "HAZE_NOT_FOG", "message": "…"}]
}
```

### 5.7 Example: insufficient data

The status is `insufficient_data`, `selected_candidate_id` is `null`, and `selection.reason_code` is `WEATHER_INCOMPLETE` with `improvement_equivalent_km: null`. Affected candidates have `rankable: false`, `coverage` < 1 and `burden: null`. The warnings include `PARTIAL_COVERAGE`.

## 6. Error responses

### 6.1 Envelope

```json
{
  "request_id": "…",
  "mode": "live",
  "status": "error",
  "algorithm_version": "1.0",
  "error": {"code": "WEATHER_UNAVAILABLE",
            "message": "The weather service did not respond. No recommendation was made.",
            "retryable": true,
            "field": null},
  "warnings": []
}
```

`mode` is null when the request could not be parsed far enough to know it.

### 6.2 Error taxonomy

| HTTP | `error.code` | Retryable | Cause | Safe message (shown to users) |
| --- | --- | --- | --- | --- |
| 400 | `BAD_INPUT` | no | Any V1–V9 violation | "Invalid request: {field} {problem}." |
| 404 | `NOT_FOUND` | no | Unknown static file (defensive) | "Not found." |
| 500 | `INTERNAL` | no | Unexpected exception or invariant violation | "Unexpected server error. No recommendation was made." |
| 502 | `UPSTREAM_SCHEMA` | no | A provider response failed structural validation | "A data provider returned an unexpected response. No recommendation was made." |
| 502 | `UNSUPPORTED_ROUTE` | no | Non-vehicle or ferry leg, outside 40–400 km, over 8 h, or more than 50,000 vertices | "The route for this corridor is outside supported limits. No recommendation was made." |
| 503 | `ROUTE_UNAVAILABLE` | yes | Amazon Location error, throttling or access problem | "The route service is unavailable right now. No recommendation was made." |
| 503 | `WEATHER_UNAVAILABLE` | yes | Open-Meteo 4xx, 429 or 5xx, or a network error | "The weather service did not respond. No recommendation was made." |
| 503 | `TIMEOUT` | yes | Internal deadline exceeded | "The analysis took too long and was stopped. No recommendation was made." |
| 503 | `LIVE_DISABLED` | no | Kill switch is on | "Live analysis is switched off on this deployment. The illustrative replay is still available." |
| 429 | (gateway) | yes | HTTP API throttle; the body is not ours | The UI shows "Too many requests — wait a few seconds." |

`WEATHER_INCOMPLETE` is **not** an error. It is the `reason_code` of a 200 `insufficient_data` response.

Error bodies never contain stack traces, provider messages, ARNs, credentials or coordinates.

### 6.3 Example error requests

| Request | Response |
| --- | --- |
| `{"mode":"live","corridor_id":"delhi_agra","max_delay_hours":true}` | 400, `field: "max_delay_hours"` |
| `{"mode":"replay","scenario_id":"morning_fog_v1","planned_start_utc":"2026-12-19T06:00:00Z"}` | 400, `field: "planned_start_utc"` |
| `{"mode":"live","corridor_id":"mumbai_pune"}` | 400, `field: "corridor_id"` |
| `{"mode":"live","corridor_id":"delhi_agra","planned_start_utc":"2026-12-19T06:00:00"}` (no offset) | 400, `field: "planned_start_utc"` |
| Live request while `LIVE_ENABLED=false` | 503, `LIVE_DISABLED` |
