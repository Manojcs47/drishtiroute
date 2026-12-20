# 04 — System design (high-level and low-level)

This document implements the requirements in [03-SRS.md](03-SRS.md). The wire formats are in [05-api-specification.md](05-api-specification.md), and the AWS configuration is in [06-aws-architecture.md](06-aws-architecture.md).

---

## 1. Design decisions

| ID | Decision | Justification | Trade-off accepted |
| --- | --- | --- | --- |
| D-01 | A modular monolith: **one Lambda** serves the HTML, static assets and the API | Fewest moving parts. Same origin, so no CORS. Fast for one person to deploy and debug. | Static files are served by Lambda rather than a CDN, which is slightly slower and costs a few invocations; acceptable at demo scale. |
| D-02 | **Pure core** (`src/core`): no I/O, no clock, no environment access | Deterministic and testable without AWS; replay and live share the same code | Adapters must fully normalize provider data before the core sees it. |
| D-03 | Python 3.14, stdlib-first; **boto3 is the only runtime dependency** | Matches the local interpreter and Lambda `python3.14`. Smaller supply-chain surface. | We write our own HTTP and JSON validation instead of using libraries. |
| D-04 | Weather model `ecmwf_ifs` | The only probed model that resolves fog over Delhi–Agra ([01 §4](01-project-selection.md)) | Results depend on one provider and one model. |
| D-05 | **No persistence** (no database, cache or application S3) | No stateful entity exists. AWS §82 restricts storing route data. Lower cost and attack surface. | Every live analysis repeats the route and weather calls. |
| D-06 | Exhaustive bounded search with worst-case ranking and a tolerance | At most 336 evaluations. Exact and explainable. Avoids recommending a wait to chase noise. | Conservative: it can prefer a later departure whose nominal burden is higher (both values are shown). |
| D-07 | Vanilla HTML, CSS and JS with hand-built SVG | No build chain. Small, auditable and CSP-friendly. | Charts take more code than with a library. |
| D-08 | Separate `/static/app.js` and `/static/app.css` with a strict CSP | Enables `script-src 'self'` without `unsafe-inline` | Two extra GET routes. |
| D-09 | Lambda log format **Text**, writing our own single-line JSON `request_summary` | Logs Insights auto-parses JSON lines. Avoids JSON-in-JSON encoding with the Lambda JSON log format. | We write the log structure ourselves. |

---

## 2. High-level design

### 2.1 System context

```mermaid
flowchart LR
  user["Traveller or reviewer (browser)"] -->|"HTTPS"| dr["DrishtiRoute (AWS, ap-south-1)"]
  dr -->|"CalculateRoutes (SigV4)"| loc["Amazon Location Service Routes V2"]
  dr -->|"HTTPS GET JSON"| om["Open-Meteo forecast API (ECMWF IFS HRES)"]
  dr -->|"stdout"| cw["Amazon CloudWatch Logs"]
  dev["Developer"] -->|"sam deploy"| cfn["AWS CloudFormation"]
  cfn --> dr
```

### 2.2 Components

```mermaid
flowchart TB
  subgraph Browser
    ui["index.html + app.css"]
    js["app.js: form, state, fetch, SVG frontier, segment strip"]
  end
  subgraph Lambda["Lambda function (python3.14)"]
    h["handler.py: routing, envelopes, deadline, logging"]
    v["validation.py: request schema"]
    cfg["config.py: constants, env"]
    rp["replay.py: fixture loading and validation"]
    subgraph core["core (pure)"]
      rt["route.py: normalize, haversine, sample"]
      ts["timeseries.py: HourlySeries, interpolate"]
      ex["exposure.py: candidates, burden, diagnostics, select"]
      md["models.py: frozen dataclasses"]
    end
    subgraph adapters
      la["location.py: geo-routes client"]
      wa["weather.py: Open-Meteo client"]
    end
    fx["fixtures/*.json, corridors.json, web/*"]
  end
  ui --> js
  js -->|"POST /analyse"| h
  h --> v
  h --> rp
  h --> la
  h --> wa
  h --> ex
  rp --> fx
  ex --> rt
  ex --> ts
```

### 2.3 Deployment

```mermaid
flowchart LR
  b["Browser"] --> api["API Gateway HTTP API, $default stage, route throttles"]
  api -->|"AWS_PROXY, payload 2.0"| fn["Lambda drishtiroute, 512 MB, 25 s, no VPC"]
  fn --> lg["CloudWatch log group, 7-day retention"]
  fn -->|"public HTTPS egress"| ext1["routes.geo.ap-south-1.amazonaws.com"]
  fn -->|"public HTTPS egress"| ext2["api.open-meteo.com"]
  role["IAM role: geo-routes:CalculateRoutes + basic logging"] -.-> fn
```

### 2.4 Data flow (live)

```mermaid
flowchart LR
  req["Request JSON"] --> val["Validate"]
  val --> corr["Corridor endpoints"]
  corr --> rte["Route legs (transient)"]
  rte --> norm["NormalizedRoute"]
  norm --> bins["Bins: weights, midpoints, offsets"]
  bins --> wx["HourlySeries per bin + grid offsets"]
  wx --> eval["CandidateResults (C x 3 scenarios)"]
  eval --> sel["Selection"]
  sel --> resp["Response JSON (no geometry)"]
```

### 2.5 Request lifecycle and failure boundaries

1. **Edge.** API Gateway applies throttling (429 never reaches Lambda) and its 30 s hard timeout.
2. **Parse and validate** (`validation.py`). Failure returns 400 `BAD_INPUT`, with no external calls.
3. **Mode gate.** A live request with `LIVE_ENABLED != "true"` returns 503 `LIVE_DISABLED`.
4. **Deadline.** `Deadline(now_monotonic + min(18 s, remaining_ms/1000 − 2 s))`.
5. **Live route.** Failure boundary A (Amazon Location) can raise `ROUTE_UNAVAILABLE`, `TIMEOUT`, `UNSUPPORTED_ROUTE` or `UPSTREAM_SCHEMA`.
6. **Sampling.** Pure. An invariant violation returns `INTERNAL`.
7. **Weather.** Failure boundary B (Open-Meteo) can raise `WEATHER_UNAVAILABLE`, `TIMEOUT` or `UPSTREAM_SCHEMA`. Missing values are *not* errors; they lead to `insufficient_data`.
8. **Evaluate and select.** Pure.
9. **Respond.** 200 with a status, and exactly one `request_summary` log line in every path, including errors.

The two failure boundaries are independent. No error in either one leads to replay or to guessed metrics.

---

## 3. Module design and interfaces

| Module | Public interface (signatures abbreviated) | Notes |
| --- | --- | --- |
| `config.py` | `ALGORITHM_VERSION = "1.0"`, `MULTIPLIERS = (0.8, 1.0, 1.2)`, `CUTOFF_M = 1000.0`, `MAX_DELAY_H = 6`, `DEFAULT_DELAY_H = 4`, `MAX_BODY_BYTES = 4096`, `MAX_VERTICES = 50_000`, `ROUTE_KM_RANGE = (40, 400)`, `MAX_ROUTE_S = 28_800`, `DEADLINE_S = 18.0`, `WEATHER_MODEL` (env, default `ecmwf_ifs`), `LIVE_ENABLED` (env) | The only place that reads the environment |
| `validation.py` | `parse_request(event, now_utc) -> AnalyseRequest` (raises `AppError(BAD_INPUT, field)`) | Hand-written checks; bool rejected as int |
| `errors.py` | `class AppError(Exception): code, http_status, message, retryable, field`; `CODES` table | One mapping from code to HTTP status |
| `handler.py` | `lambda_handler(event, context) -> dict` | Routing: `GET /`, `GET /static/{file}`, `POST /analyse` |
| `replay.py` | `load_scenario(scenario_id) -> Scenario` | Allowlist; schema validation; cached per process (read-only) |
| `core/models.py` | `Leg`, `NormalizedRoute`, `Bin`, `HourlySeries`, `CandidateResult`, `Selection`, `Analysis` | All `@dataclass(frozen=True, slots=True)` |
| `core/route.py` | `haversine_m(a, b)`, `normalize_route(legs) -> NormalizedRoute`, `bin_count(distance_m) -> int`, `sample_route(route) -> tuple[Bin, ...]` | Raises `RouteInvalid(reason, unsupported: bool)` |
| `core/timeseries.py` | `HourlySeries.from_samples(times_s, values)`, `interpolate(series, t_s) -> float or None` | Times are UTC epoch seconds |
| `core/exposure.py` | `penalty(v)`, `candidate_departures(d0_s, max_delay_h)`, `evaluate(bins, series, d0_s, max_delay_h) -> tuple[CandidateResult, ...]`, `select(candidates, total_m, max_delay_h) -> Selection`, `analyse(...) -> Analysis` | Pure, deterministic |
| `adapters/location.py` | `class LocationClient: calculate_route(origin_lonlat, destination_lonlat, deadline) -> RouteFetch(legs_raw, summary, pricing_bucket, notices)` | boto3 client created lazily and reused while warm |
| `adapters/weather.py` | `fetch_visibility(points, start_utc, end_utc, deadline) -> WeatherSnapshot`; P1-2 `fetch_model_run_time(deadline, *, model) -> int or None` (UTC epoch seconds; the handler converts it to ISO) | stdlib `urllib.request` |

### 3.1 Data models

| Model | Fields (type, unit) |
| --- | --- |
| `Leg` | `coords: tuple[tuple[float, float], ...]` ([lon, lat] in degrees), `distance_m: float`, `duration_s: float` |
| `NormalizedRoute` | `legs: tuple[Leg, ...]`, `distance_m`, `duration_s`, `source: Literal["amazon_location", "synthetic"]` |
| `Bin` | `index: int`, `start_m`, `end_m`, `distance_m`, `mid_lon`, `mid_lat`, `midpoint_offset_s`, `nominal_duration_s` |
| `HourlySeries` | `times_s: tuple[int, ...]` (strictly increasing UTC epoch), `values_m: tuple[float or None, ...]` |
| `CandidateResult` | `id: str` (`"d+k"`), `delay_hours: int`, `departure_s: float`, `rankable: bool`, `coverage: float`, `by_scenario: dict[float, float or None]`, `nominal`, `minimum`, `worst` (float or None), `km_below_500`, `km_below_200`, `minutes_below_500`, `min_visibility_m` (float or None), `bin_visibility_nominal: tuple[float or None, ...]`, `bin_eta_nominal_s: tuple[float, ...]` |
| `Selection` | `status`, `selected_id` (str or None), `reason_code`, `tolerance_km`, `min_worst_km` (float or None), `improvement_km` (float or None), `nominal_improvement_km` (float or None), `improvement_percent` (float or None) |
| `AnalyseRequest` | `mode`, `corridor_id` (str or None), `scenario_id` (str or None), `max_delay_hours: int`, `baseline_s: float or None` |

### 3.2 Database schema

**None, by design (D-05).** There are no entities, indexes or access patterns. A database would be needed only for P3 features (accounts, saved trips or history), which are out of scope.

---

## 4. Concurrency, idempotency and caching

- **Concurrency.** Lambda runs one request per execution environment. The module-level state is read-only (config, parsed corridors and fixtures, a lazily created boto3 client) plus a cold-start flag. The core holds no shared state.
- **Idempotency.** `POST /analyse` has no side effects, so repeating it is safe. No idempotency key is needed. Live results can differ between calls only because the forecast or route changed upstream.
- **Caching.** None. Repeated comparisons after a response (picking candidates) happen client-side from the returned data. Every response carries `Cache-Control: no-store`.

---

## 5. Core algorithm (normative; RESEARCH §8 plus clarifications)

### 5.1 Route normalization

```text
function normalize_route(raw_legs):
    legs = []
    for leg in raw_legs:
        require leg.type == "Vehicle" and leg.travel_mode == "Car"    else RouteInvalid(unsupported)
        pts = [p for p in leg.coords if finite(p) and -180<=lon<=180 and -90<=lat<=90]  else RouteInvalid(schema)
        pts = drop_consecutive_duplicates(pts)
        require len(pts) >= 2 and geo_length(pts) > 0                    else RouteInvalid(schema)
        require leg.distance_m > 0 and leg.duration_s > 0                else RouteInvalid(schema)
        if legs: require haversine(legs[-1].coords[-1], pts[0]) <= 50 m  else RouteInvalid(schema)
        legs.append(Leg(pts, leg.distance_m, leg.duration_s))
    D = sum(l.distance_m); T = sum(l.duration_s); V = sum(len(l.coords))
    require 40_000 <= D <= 400_000 and 0 < T <= 28_800 and V <= 50_000  else RouteInvalid(unsupported)
    return NormalizedRoute(legs, D, T, source)
```

The check that leg distances sum to within 1% of the route summary happens in the location adapter, which has the summary.

### 5.2 Sampling

```text
function sample_route(route):
    D, T = route.distance_m, route.duration_s
    N = min(16, max(4, ceil(D / 20_000)))
    X[0]=0; tau[0]=0
    for j, leg: X[j+1] = X[j] + leg.distance_m; tau[j+1] = tau[j] + leg.duration_s
    function leg_index(x): smallest j with x <= X[j+1]          # last leg is inclusive
    function time_at(x):  j = leg_index(x); return tau[j] + (x - X[j]) / legs[j].distance_m * legs[j].duration_s
    function point_at(x): j = leg_index(x); f = (x - X[j]) / legs[j].distance_m
                          g = f * geo_length(legs[j].coords)       # provider fraction -> geometric distance
                          walk legs[j] cumulative haversine to the segment containing g; linear lon/lat interpolation
    bins = []
    for i in 0..N-1:
        s = D * i / N;  e = D if i == N-1 else D * (i+1) / N;  m = (s + e) / 2
        bins.append(Bin(i, s, e, e - s, *point_at(m), time_at(m), time_at(e) - time_at(s)))
    assert |sum(distance) - D| <= 1e-6*D and |sum(duration) - T| <= 1e-6*T
    return bins
```

**Approximation.** Speed is constant *within* each leg, and the provider-distance fraction maps onto geometric length. This preserves the provider totals; it is not a segment-level traffic estimate.

### 5.3 Interpolation

```text
function interpolate(series, t):
    i = bisect_left(series.times_s, t)
    if i < len and times[i] == t: return values[i]               # may be None (missing)
    if i == 0 or i == len: return None                           # no extrapolation
    a, b = i-1, i
    if values[a] is None or values[b] is None: return None
    if times[b] - times[a] > 3600: return None                   # gap
    return values[a] + (values[b] - values[a]) * (t - times[a]) / (times[b] - times[a])
```

### 5.4 Candidates and the weather window

- Candidates are `d_k = d0 + 3600·k` for k = 0 … B, where B = `max_delay_hours`.
- The weather window, in UTC and inclusive, runs from `start = floor_hour(d0)` to `end = ceil_hour(d0 + 3600·B + 1.2·T)`.
- That window is at most about 30 h, because d0 ≤ now + 12 h, B ≤ 6 and T ≤ 8 h. It sits well inside ECMWF's hourly range of 90 h from initialization.
- Open-Meteo receives these as `start_hour` and `end_hour` in the format `YYYY-MM-DDTHH:MM`, with `timezone=GMT`.

### 5.5 Scoring and diagnostics

```text
p(v) = min(1, max(0, (1000 - v) / 1000))
for k, d in candidates:
    for s in (0.8, 1.0, 1.2):
        E[s] = 0; ok_s = True
        for bin b, series w:
            v = interpolate(w, d + s * b.midpoint_offset_s)
            if v is None: ok_s = False; continue
            valid += 1; E[s] += (b.distance_m / 1000) * p(v)
        by_scenario[s] = E[s] if ok_s else None
    coverage = valid / (N * 3); rankable = (coverage == 1)
    if rankable: nominal = E[1.0]; minimum = min(E); worst = max(E)
    nominal bin values v_i = interpolate(w_i, d + 1.0 * t_i)   # also returned when partial
    if all nominal v_i valid:
        km_below_500 = sum(dist_km_i for v_i < 500); km_below_200 = sum(dist_km_i for v_i < 200)
        minutes_below_500 = sum(nominal_duration_s_i for v_i < 500) / 60; min_visibility_m = min(v_i)
```

### 5.6 Selection (exact)

```text
function select(cands, D_m, B):
    eps = max(1.0, 0.02 * D_m / 1000)
    if any(not c.rankable for c in cands):
        return Selection("insufficient_data", None, "WEATHER_INCOMPLETE", eps, None, None, None, None)
    W_min = min(c.worst for c in cands)
    sel = first c in cands (ascending departure) with c.worst <= W_min + eps
    base = cands[0]
    if sel is base:
        reason = "ZERO_DELAY_BUDGET" if B == 0 else "BASELINE_NEAR_BEST"
        return Selection("no_material_benefit", base.id, reason, eps, W_min, 0.0, 0.0, None)
    imp = base.worst - sel.worst
    pct = 100 * imp / base.worst if base.worst > 0 else None
    return Selection("comparison_available", sel.id, "LATER_DEPARTURE_REDUCES_WORST_CASE",
                     eps, W_min, imp, base.nominal - sel.nominal, pct)
```

Values are rounded only when serializing: 3 decimal places in the API, 1 in the UI.

### 5.7 Correctness arguments

1. **Conservation.** Bin boundaries partition [0, D], so the weights sum to D exactly. `time_at` is continuous and piecewise linear, and `T(D) = Σ durations`, so the bin durations telescope to T. TC-007 checks this.
2. **No harmful recommendation.** d0 is a candidate, so `W_min ≤ W(d0)`. If `W(d0) ≤ W_min + ε`, d0 is the earliest qualifying candidate and is selected. Otherwise any later selection satisfies `W(sel) ≤ W_min + ε < W(d0)`, which is a strictly lower worst case. TC-030 checks this.
3. **Budget respected.** Candidates are generated only up to B.
4. **Sound abstention.** A recommendation needs every N × 3 × C evaluation to be valid, and missing values never become numbers.
5. **Interpolation bounds.** Interpolated values lie between their two valid neighbours, so no new extremes are created.
6. **Determinism.** Iteration order is fixed, there is no randomness, and rounding happens only after ranking. Replay is therefore reproducible bit for bit. TC-053 checks this.

### 5.8 Complexity

- Normalization: O(V), with V ≤ 50,000.
- Sampling: O(V + N).
- Weather normalization: O(N·H), with H ≤ about 31.
- Evaluation: O(C·N·S·log H), at most 336 `bisect` calls.
- Selection: O(C).

### 5.9 Limitations and trade-offs

- Midpoint sampling can miss fog inside a bin. With N ≤ 16 bins on a 230 km route, each bin is about 19 km.
- Equal-distance bins match the distance-weighted metric. Equal-time bins would weight slow segments differently.
- Worst-case ranking is conservative. A candidate with a better nominal but worse stress burden loses, and both values are shown.
- ε hides gains smaller than 1 equivalent km or 2% of the route.
- Candidates are on a 1 h grid, so the true optimum can lie between them.
- The penalty is linear with a 1000 m cutoff (the WMO fog threshold). It is a product heuristic, not a risk model.

### 5.10 Worked oracle: `morning_fog_v1`

**Fixture inputs:**

- Two legs: 40,000 m in 2,400 s, then 40,000 m in 1,800 s. D = 80 km and T = 4,200 s.
- N = 4 and ε = max(1, 1.6) = 1.6.
- Midpoint offsets: 600, 1,800, 2,850 and 3,750 s.
- Bin durations: 1,200, 1,200, 900 and 900 s.
- Baseline: 2026-01-10T00:30:00Z (06:00 IST).

**Hourly visibility, 00:00–09:00Z:**

- Bins 0 and 1: `[100,100,100,1000,3000,6000,8000,8000,8000,8000]`
- Bins 2 and 3: `[100,100,100,100,1000,3000,6000,8000,8000,8000]`

| k | Depart UTC (IST) | E(0.8) | E(1.0) | E(1.2) | W | km<500 | km<200 | min<500 | min vis (m) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 00:30 (06:00) | 72 | 72 | 72 | 72 | 80 | 80 | 70 | 100 |
| 1 | 01:30 (07:00) | 72 | 72 | 70.2 | 72 | 80 | 80 | 70 | 100 |
| 2 | 02:30 (08:00) | 36 | 27 | 19.8 | 36 | 20 | 0 | 15 | 362.5 |
| 3 | 03:30 (09:00) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1583.33 |
| 4 | 04:30 (10:00) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 3875 |
| 5 | 05:30 (11:00) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 6583.33 |
| 6 | 06:30 (12:00) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 8000 |

**Derivations for k = 2 (d = 02:30Z):**

| Scenario | Eval times | Visibility (m) | Penalties | Sum | E (× 20 km) |
| --- | --- | --- | --- | --- | --- |
| s = 0.8 | 02:38, 02:54, 03:08, 03:20 | 670, 910, 220, 400 | 0.33, 0.09, 0.78, 0.60 | 1.80 | 36 |
| s = 1.0 | 02:40, 03:00, 03:17.5, 03:32.5 | 700, 1000, 362.5, 587.5 | 0.30, 0, 0.6375, 0.4125 | 1.35 | 27 |
| s = 1.2 | 02:42, 03:06, 03:27, 03:45 | 730, ≥ 1000, 505, 775 | 0.27, 0, 0.495, 0.225 | 0.99 | 19.8 |

**k = 1, s = 1.2:** bin 1 at 02:06 has v = 190 and p = 0.81; the other bins have p = 0.9. The sum is 3.51, so E = 70.2.

**Minimum-visibility column, k ≥ 3:** the nominal evaluation times are d + 10 min, d + 30 min, d + 47.5 min and d + 62.5 min. Series A (bins 0–1) is 1000 m at 03:00, 3000 at 04:00, 6000 at 05:00 and 8000 from 06:00. Series B (bins 2–3) is 1000 m at 04:00, 3000 at 05:00, 6000 at 06:00 and 8000 from 07:00.

| k | Bin 0 | Bin 1 | Bin 2 | Bin 3 | Minimum (m) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 3 | A(03:40) = 2333.33 | A(04:00) = 3000 | B(04:17.5) = 1583.33 | B(04:32.5) = 2083.33 | 1583.33 |
| 4 | 5000 | 6000 | 3875 | 4625 | 3875 |
| 5 | 7333.33 | 8000 | 6583.33 | 7083.33 | 6583.33 |
| 6 | 8000 | 8000 | 8000 | 8000 | 8000 |

All of these are at or above 1000 m, so the penalty is 0 for every scenario. Tests compare these values with an absolute tolerance of 0.01.

**Selections:**

| Delay budget | Status | Selected | Improvement (eq-km) | Nominal improvement (eq-km) | Reason |
| --- | --- | --- | --- | --- | --- |
| B = 6 or 4 | `comparison_available` | `d+3` | 72 | 72 | — |
| B = 2 | `comparison_available` | `d+2` | 36 | 45 | Its worst case is the 0.8× scenario |
| B = 1 | `no_material_benefit` | baseline | 0 | 0 | `BASELINE_NEAR_BEST` (W = [72, 72]) |
| B = 0 | `no_material_benefit` | baseline | 0 | 0 | `ZERO_DELAY_BUDGET` |

---

## 6. Adapters

### 6.1 Amazon Location Routes V2 (`adapters/location.py`)

**Client:**

```text
boto3.client("geo-routes", region_name=ROUTES_REGION,
    config=Config(connect_timeout=3, read_timeout=6, retries={"total_max_attempts": 1, "mode": "standard"}))
```

Retries are manual, so they can respect the request deadline. Confirm the `total_max_attempts` semantics in T-20.

**Request:**

```text
calculate_routes(Origin=[lon, lat], Destination=[lon, lat], TravelMode="Car",
    LegGeometryFormat="Simple", LegAdditionalFeatures=["Summary"],
    MaxAlternatives=0, Traffic={"Usage": "IgnoreTrafficData"})
```

Do not request `Tolls`; that moves the call to Premium pricing.

**Response paths:**

| Path | Status |
| --- | --- |
| `Routes[0].Summary.Distance` / `.Duration` | Documented |
| `Routes[0].Legs[j].Type` (must be `Vehicle`) and `.TravelMode` (`Car`) | Documented |
| `Routes[0].Legs[j].Geometry.LineString` (list of [lon, lat]) | Documented; **confirm it is populated for `Simple` at Gate A** |
| `Routes[0].Legs[j].VehicleLegDetails.Summary.Overview.Distance` / `.Duration` | Confirm at Gate A |
| `PricingBucket` and `Notices` | Logged; route notices are passed on as warnings by code only |

**Units.** Assumed to be metres and seconds (AC-04). Gate A checks that the total for Delhi→Agra is plausible (about 200–260 km and 2–5 h; widened from 3–5 h after Gate A, because `IgnoreTrafficData` gives a free-flow time). If not, the adapter is changed before any further work.

**Error mapping:**

| Error | Code |
| --- | --- |
| `ThrottlingException`, `InternalServerException`, HTTP 5xx, `EndpointConnectionError`, `ConnectTimeoutError`, `ReadTimeoutError` | Transient. Retry once if remaining time is at least 8 s; otherwise `ROUTE_UNAVAILABLE` (or `TIMEOUT` when the deadline is exhausted). |
| `ValidationException` | `ROUTE_UNAVAILABLE`, logged as `route_validation` |
| `AccessDeniedException` | `ROUTE_UNAVAILABLE`, logged as `config_error` |
| Missing or ill-typed paths | `UPSTREAM_SCHEMA` |

### 6.2 Open-Meteo forecast (`adapters/weather.py`)

**Request:**

```text
GET https://api.open-meteo.com/v1/forecast
  ?latitude=<lat1,...,latN>&longitude=<lon1,...,lonN>   (4 decimals, bin order)
  &hourly=visibility&models=ecmwf_ifs&timezone=GMT
  &start_hour=YYYY-MM-DDTHH:00&end_hour=YYYY-MM-DDTHH:00
```

This uses `urllib.request` with timeout `min(5, remaining − 1)`, a header `User-Agent: DrishtiRoute/1.0 (hackathon prototype)` (no personal data), and a maximum response size of 1 MB.

**Validation (observed on 18 Dec 2026, probe):**

| Check | Expected | Result if violated |
| --- | --- | --- |
| Response shape | A list for multiple points, a single object for one point | `UPSTREAM_SCHEMA` |
| `location_id` | Absent on element 0; equals the index when present | `UPSTREAM_SCHEMA` |
| `utc_offset_seconds` | 0 | `UPSTREAM_SCHEMA` |
| `hourly_units.visibility` | `"m"` | `UPSTREAM_SCHEMA` |
| `hourly.time` | Strings `YYYY-MM-DDTHH:MM`, parsed as UTC, strictly increasing, same length as `hourly.visibility` | `UPSTREAM_SCHEMA` |
| `hourly.visibility` values | Numbers ≥ 0 | Null, negative or non-finite values become missing samples (`parse_constant` rejects NaN and Infinity) |

**Outputs.** `grid_offset_km[i]` is the haversine distance between the requested point and the returned `latitude`/`longitude`. A warning `LARGE_GRID_OFFSET` is raised if any offset exceeds 10 km.

**Error mapping:**

| Condition | Result |
| --- | --- |
| HTTP 400 with `{"error": true, "reason": ...}` | `WEATHER_UNAVAILABLE`. Only the status is logged (`weather_http_400`); the reason text is not logged, because it can echo request coordinates. |
| HTTP 429 | `WEATHER_UNAVAILABLE`, no retry |
| HTTP 5xx, timeout or `URLError` | Retry once if at least 6 s remain; otherwise `WEATHER_UNAVAILABLE`, or `TIMEOUT` |

**Note on shared egress.** Lambda's outbound IPs are shared AWS addresses, so Open-Meteo's per-IP limits may already be partly used by other tenants (R-03).

### 6.3 Model run time (P1-2)

`GET https://api.open-meteo.com/data/ecmwf_ifs/static/meta.json` with a 2 s timeout and no retry. Read `last_run_initialisation_time` (Unix seconds) and convert it to ISO UTC. Example from the probe: 1797530400 → 2026-12-17T18:00Z.

This endpoint is undocumented. If it is missing, null, not an integer or outside 2000–2100, return null. The handler calls it after the weather request, only if ≥ 3 s remain (§7.3), and any failure leaves the analysis unchanged; `model_run_utc` is null and `RUN_TIME_UNAVAILABLE` is added. The value is the latest run *at fetch time*; a new run could land between the two calls, and the UI notes this ("latest available run when fetched").

---

## 7. Handler

### 7.1 Routing

| Method + path | Action |
| --- | --- |
| `GET /` | `index.html` |
| `GET /static/app.js` | JavaScript |
| `GET /static/app.css` | CSS |
| `POST /analyse` | Analysis |

The handler is driven by `requestContext.http.method` and `rawPath`. The static map is a fixed dict, so no path from the request ever reaches the filesystem. Anything else returns 404 with the standard error envelope (`error.code = "NOT_FOUND"`; see [05 §3](05-api-specification.md)); this is defensive, because the gateway routes only the declared paths.

### 7.2 Validation

The full rules are in [05 §4](05-api-specification.md).

1. Decode base64 if `isBase64Encoded` is true.
2. Require the body to be at most 4096 bytes.
3. Require a `content-type` that starts with `application/json`.
4. Parse the JSON, rejecting NaN and Infinity.
5. Require a top-level object.
6. Reject unknown keys.
7. Validate `mode`, the IDs, `max_delay_hours` (`type(x) is int`) and `planned_start_utc` (`datetime.fromisoformat`, `tzinfo` required).

### 7.3 Timeouts and retries

| Stage | Per-attempt limit | Retry rule |
| --- | --- | --- |
| Overall | `min(18 s, Lambda remaining − 2 s)` | — |
| Route | Connect 3 s, read 6 s | One retry if the error is transient and ≥ 8 s remain |
| Weather | `min(5 s, remaining − 1 s)` | One retry on 5xx or timeout if ≥ 6 s remain |
| Metadata (P1-2) | 2 s | None; skipped if < 3 s remain |

The Lambda timeout is 25 s, under the HTTP API's fixed 30 s.

### 7.4 Exceptions

- `AppError` subclasses map one-to-one to the codes in [05 §6](05-api-specification.md).
- `RouteInvalid` from the core maps to `UNSUPPORTED_ROUTE` or `UPSTREAM_SCHEMA`.
- Any other exception becomes 500 `INTERNAL` with a generic message. The logs get one ERROR line with the exception type and frame locations (`file:line in function`) only: no exception message and no source lines, because either could carry provider text or coordinates. Nothing goes into the response.

### 7.5 Sequence: live success

```mermaid
sequenceDiagram
  participant B as Browser
  participant G as HTTP API
  participant L as Lambda handler
  participant R as Amazon Location
  participant W as Open-Meteo
  participant C as core (pure)
  B->>G: POST /analyse {mode: live, corridor_id, max_delay_hours}
  G->>L: payload 2.0 event
  L->>L: validate, freeze now, start deadline
  L->>R: CalculateRoutes (Car, Simple, Summary)
  R-->>L: Routes[0] legs and summary
  L->>C: normalize_route, sample_route
  C-->>L: bins with midpoints and offsets
  L->>W: GET /v1/forecast (N points, ecmwf_ifs, window)
  W-->>L: list of hourly visibility
  L->>C: evaluate and select
  C-->>L: candidates and selection
  L-->>G: 200 JSON (status, candidates, provenance)
  G-->>B: 200 JSON
  B->>B: render frontier, cards, strip
```

### 7.6 Sequence: replay

```mermaid
sequenceDiagram
  participant B as Browser
  participant L as Lambda handler
  participant F as Bundled fixture
  participant C as core (pure)
  B->>L: POST /analyse {mode: replay, scenario_id}
  L->>F: load_scenario (allowlisted, validated)
  F-->>L: authored route, fixture clock, hourly series
  L->>C: normalize, sample, evaluate, select
  C-->>L: candidates and selection
  L-->>B: 200 JSON (data_kind synthetic or archived_model)
```

### 7.7 Sequence: weather failure

```mermaid
sequenceDiagram
  participant B as Browser
  participant L as Lambda handler
  participant R as Amazon Location
  participant W as Open-Meteo
  B->>L: POST /analyse (live)
  L->>R: CalculateRoutes
  R-->>L: route
  L->>W: GET forecast
  W--xL: timeout after 5 s
  alt at least 6 s remain
    L->>W: retry once
    W--xL: HTTP 503
  end
  L-->>B: 503 {status: error, error.code: WEATHER_UNAVAILABLE, retryable: true}
  B->>B: show coded message and offer the replay as a separate action
```

### 7.8 Backend state machine

```mermaid
stateDiagram-v2
  [*] --> Received
  Received --> Rejected: invalid input
  Received --> Validated
  Validated --> LiveDisabled: live and LIVE_ENABLED is false
  Validated --> FixtureLoaded: replay
  Validated --> RouteFetched: live
  RouteFetched --> RouteNormalized
  RouteNormalized --> Sampled
  FixtureLoaded --> Sampled
  Sampled --> WeatherFetched: live
  Sampled --> Evaluated: replay
  WeatherFetched --> Evaluated
  Evaluated --> Selected
  Selected --> Responded
  RouteFetched --> Failed: provider or schema error
  WeatherFetched --> Failed: provider or schema error
  Rejected --> [*]
  LiveDisabled --> [*]
  Failed --> [*]
  Responded --> [*]
```

---

## 8. Fixtures

### 8.1 Schema (`schema_version: 1`)

| Field | Type | Rule |
| --- | --- | --- |
| `schema_version` | int | Must be 1 |
| `scenario_id` | string | Must match the filename and the allowlist |
| `source` | enum | `synthetic` or `archived_model` |
| `label` | string | Shown verbatim in the mode banner, e.g. "Illustrative synthetic corridor — not real weather or a real road" |
| `description` | string | Shown in the provenance panel |
| `baseline_departure_utc` | ISO 8601 `Z` | The fixed clock |
| `route.label` | string | e.g. "Illustrative synthetic corridor (80 km)" |
| `route.legs[]` | list | Each leg has `coordinates` ([lon, lat] list), `distance_m` and `duration_s`. Authored, never derived from AWS. |
| `weather.times_utc[]` | list of ISO `Z` | Hourly and strictly increasing; must cover the window for B = 6 |
| `weather.visibility_m[][]` | list of lists | One series per bin, in bin order. The count must equal the sampler's N for this route. Values may be null. |
| `weather.model` | string or null | null for synthetic; `ecmwf_ifs` for archived |
| `weather.retrieved_utc` | ISO or null | Capture time (archived) |
| `weather.archive_api` | string or null | `historical-forecast-api.open-meteo.com` (archived) |
| `notes[]` | list of strings | e.g. "Stitched short-lead model output; not observations" |
| `attribution[]` | list of `{text, url}` | Required when `source` is `archived_model` |

Expected oracle values are **not** stored in fixtures. They live in the tests ([08 §4](08-testing-strategy.md)).

### 8.2 `morning_fog_v1` (P0, synthetic)

Legs are authored along latitude 28.0 from longitude 77.0 to 77.8. The geometric length (about 78.5 km) deliberately differs from the authored distance (80 km) to exercise the fraction mapping, and one vertex is duplicated to exercise deduplication. The weather values and baseline are given in §5.10.

### 8.3 `archived_fog_2025_12_30` (P1-1)

The route is one authored leg through approximate town centres:

| Town | Coordinates [lon, lat] |
| --- | --- |
| Delhi | 77.2090, 28.6139 |
| Noida | 77.3910, 28.5355 |
| Greater Noida | 77.5040, 28.4744 |
| Jewar | 77.5560, 28.1300 |
| Mathura | 77.6737, 27.4924 |
| Agra | 78.0081, 27.1767 |

- **Distance:** the polyline's haversine length, about 191.4 km, so N = 10.
- **Duration:** authored at 70 km/h, an assumption the fixture labels.
- **Weather:** `tools/capture_archived_fixture.py` runs the real sampler, then makes one Historical Forecast API request (`models=ecmwf_ifs`, `start_hour=2025-12-30T00:00`, `end_hour=2025-12-30T12:00`, `timezone=GMT`) and writes the fixture with attribution.
- **Baseline:** 2025-12-30T00:30Z (06:00 IST).
- **Oracle:** none by hand. Tests check determinism, invariants and agreement with a brute-force reference evaluator written separately in the test.

---

## 9. Frontend specification

### 9.1 Screen and component hierarchy

```text
App (single page, index.html)
├─ Header: title, tagline, DisclaimerBanner (persistent)
├─ AnalysisForm
│   ├─ CorridorSelect (allowlisted options)
│   ├─ DelaySelect (0–6 h, default 4)
│   ├─ StartChoice: (•) Now  ( ) Later today [time, IST]  → ISO with +05:30
│   └─ AnalyseButton "Analyse live forecast"
├─ ReplayPanel (bordered and visually distinct, heading "Illustrative replay")
│   ├─ ScenarioSelect (morning_fog_v1; archived_fog_2025_12_30 when P1-1 ships)
│   └─ RunReplayButton "Run replay"
├─ StatusRegion (role=status, aria-live=polite)
│   ├─ ModeBanner: "LIVE · Model forecast" | "REPLAY · SYNTHETIC" | "REPLAY · ARCHIVED MODEL"
│   └─ StatusCard: status title + one-sentence reason
├─ ResultView (hidden until a 200 response)
│   ├─ ComparisonCards: BaselineCard, SelectedCard
│   ├─ FrontierChart (SVG) + FrontierTable (details: "Show as table")
│   ├─ CandidatePicker (button group, one per candidate, aria-pressed)
│   ├─ SegmentStrip (SVG) + SegmentTable
│   ├─ ProvenancePanel (details: "How this was calculated")
│   └─ LimitationsPanel (details: "Limitations")
└─ Footer: attribution links, algorithm_version
```

### 9.2 Status wording

These are templates; the numbers come from the response, with 1 decimal in the UI.

| Status / reason | Wording |
| --- | --- |
| `comparison_available` | "Leaving at {HH:MM IST} (+{k} h) lowers the worst-case low-visibility burden from {W0} to {Ws} equivalent km (nominal {N0} → {Ns})." |
| `no_material_benefit` / `BASELINE_NEAR_BEST` | "No material benefit from waiting: no departure within your {B} h budget lowers the worst-case burden by more than {ε} equivalent km." If every W is 0, append: "The model shows no visibility below 1 km along this route for any departure in your window." |
| `no_material_benefit` / `ZERO_DELAY_BUDGET` | "No later departure permitted by your delay budget." |
| `insufficient_data` | "Forecast data are incomplete for {n} of {C} departures, so no recommendation is made." |
| `error` | The API `error.message`, plus "Try again" for retryable codes. Replay is offered as a separate button, never run automatically. |

**Never use:** "safe", "unsafe", "risk of accident", "fog-free". Use "low visibility (model)".

### 9.3 Frontier chart

- **Axes.** x is the departure delay in hours (0 … B), with ticks labelled "+k h" and the IST time beneath. y is "Low-visibility burden (equivalent km)", from 0 to max(1, 1.1 × max band value).
- **Band.** A filled area between `burden.min` and `burden.max`, labelled "0.8×–1.2× travel-time range".
- **Nominal line.** A line with circle markers.
- **Tolerance line.** A dashed horizontal line at `min_worst + ε`, labelled "best worst-case + tolerance".
- **Markers.** "Leave now" at k = 0 and a ring labelled "Selected" (text, not just colour). Unrankable candidates appear as a gap with an "incomplete" tick label.
- **Interaction.** Clicking a marker selects that candidate, the same as the picker.
- **Accessibility.** `role="img"` with an `aria-label` summary, plus the FrontierTable.

### 9.4 Segment strip

- One SVG rectangle per bin, proportional to `distance_m`, with a km scale from 0 to D.
- The fill is a sequential single-hue scale by visibility class (≥1000, 500–999, 200–499, <200 m), with the value as text above or inside each bin.
- Each bin shows its nominal ETA in IST beneath.
- SegmentTable columns: segment, km range, ETA (IST), visibility (m), penalty.

### 9.5 States and interactions

```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Loading: Analyse or Run replay
  Loading --> Result: 200
  Loading --> Error: coded 4xx or 5xx, 429, non-JSON, network, 25 s timeout
  Result --> Result: pick candidate (client-side)
  Result --> Loading: new submit (previous request aborted)
  Error --> Loading: retry or new submit
```

- **Loading.** Buttons are disabled, and the label reads "Analysing… (up to 25 s)". `aria-busy` is set on ResultView, and the previous result is dimmed but kept until replaced.
- **Empty (Idle).** A short explanation of what the tool does, plus the disclaimer.
- **Error.** A code-specific title and the message. A 429 shows "Too many requests — wait a few seconds". A non-JSON body shows "Service error (HTTP {status})".
- **Client validation.** A "Later today" time more than 12 h ahead shows an inline error and is not sent.

### 9.6 Responsive design and accessibility

- **Layout.** A single column under 720 px, and a two-column form/result layout above that. Charts use `viewBox` and fill 100% width. No horizontal scrolling at 360 px.
- **Keyboard.** Every control is a native `button`, `select` or `input`. Focus is visible, and the tab order is logical.
- **Visuals.** Contrast is at least 4.5:1, and labels never rely on colour alone.
- **Motion.** `prefers-reduced-motion` is respected; there are no animations by default.
- **Safe rendering.** All dynamic text is set with `textContent`. SVG elements are built with `createElementNS`, with no `innerHTML` and no inline `style=` attributes (CSP).
- **Time format.** `Intl.DateTimeFormat("en-IN", {timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false})`, plus the date when it differs from today in IST.

---

## 10. Logging

There is one line per request at INFO. The `error_code` field and the stack trace (ERROR, logs only) appear only on errors.

```json
{"type":"request_summary","request_id":"…","mode":"live","id":"delhi_agra","max_delay_hours":4,
 "status":"comparison_available","error_code":null,"http_status":200,"route_calls":1,"weather_calls":1,
 "retries":0,"t_route_ms":812,"t_weather_ms":604,"t_compute_ms":3,"t_total_ms":1490,
 "cold_start":false,"bin_count":12,"pricing_bucket":"…"}
```

The numbers in the example are placeholders. Never log coordinates, bodies, provider payloads, `sourceIp`, user agents or headers.
