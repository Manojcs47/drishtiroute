# 03 — Software Requirements Specification (SRS)

**System:** DrishtiRoute · **Version:** 1.0 (planning baseline, 18 Dec 2026)
**Normative companions:**
- [04-system-design.md](04-system-design.md): algorithms and design.
- [05-api-specification.md](05-api-specification.md): wire contract.
- [08-testing-strategy.md](08-testing-strategy.md): test cases TC-001 to TC-080.

The keywords **shall**, **should** and **may** follow RFC 2119.

---

## 4.1 Introduction

### 4.1.1 Purpose

This document specifies what DrishtiRoute must do, and how well, for the AWS Winter Hacks submission. It is the reference for implementation tasks ([07](07-implementation-roadmap.md)) and tests ([08](08-testing-strategy.md)).

### 4.1.2 Scope

DrishtiRoute is a stateless web application deployed on AWS (Lambda behind an API Gateway HTTP API). For a preset intercity corridor, it compares departure times (now up to +6 h) by modelled low-visibility burden along a real road route (Amazon Location Service Routes V2), using an hourly visibility forecast (ECMWF IFS HRES via Open-Meteo). It applies a travel-time stress test and an explicit selection and abstention rule. It also replays bundled scenarios. It is **not** a navigation, safety or fog-detection system.

### 4.1.3 Definitions

| Term | Definition |
| --- | --- |
| Corridor | An allowlisted origin–destination preset, such as `delhi_agra`. |
| Leg | A provider route section with its own geometry, distance (m) and duration (s). |
| Bin / segment | One of N equal provider-distance slices of the route. |
| Midpoint offset `t_i` | Nominal travel time in seconds from departure to the midpoint of bin *i*. |
| Baseline `d0` | The requested departure instant: "now" (frozen per request), a planned start, or a fixture clock. |
| Candidate | A departure `d0 + k` hours, for integer k from 0 to `max_delay_hours`. |
| Scenario multiplier `s` | A travel-time stress factor in {0.8, 1.0, 1.2}. These are engineering assumptions, **not** probabilities. |
| Penalty `p(v)` | `clamp((1000 − v)/1000, 0, 1)`, where `v` is visibility in metres. |
| Burden `E(d,s)` | `Σ_i distance_km_i · p(v_i(d + s·t_i))`. |
| Equivalent low-visibility km | The unit of burden. It is **not** km actually driven in fog and **not** a measure of risk. |
| Worst-case burden `W(d)` | `max_s E(d,s)`. |
| Tolerance ε | `max(1.0, 0.02 · total_km)` equivalent km, a design tolerance. |
| Rankable | All N × 3 evaluations of a candidate have valid visibility. |
| Live mode | Real Amazon Location route plus a live Open-Meteo forecast. |
| Replay mode | A bundled fixture (synthetic, or P1 archived model output) with a fixed clock and no network. |
| IST / UTC | All computation is in UTC. Display is in IST (UTC+05:30). |

### 4.1.4 Intended audience

The developer (solo owner), future Claude Code sessions, and repository readers, including hackathon judges.

### 4.1.5 References

See [10-sources-and-assumptions.md](10-sources-and-assumptions.md) (event rules, AWS Location V2, Lambda/HTTP API/SAM, Open-Meteo forecast/ECMWF/terms/licence, competitors) and `RESEARCH.md` (input research, superseded where [01 §7](01-project-selection.md) says so).

### 4.1.6 Assumptions and constraints

| ID | Statement | Type |
| --- | --- | --- |
| AC-01 | The deadline is Mon 21 Dec 2026, 00:00 IST, and the internal stop is Sun 20 Dec, 20:00 IST. | Constraint (to be confirmed) |
| AC-02 | A solo developer has about 34 focused hours; at least 20% is reserved for integration and submission. | Constraint |
| AC-03 | The AWS account can call `geo-routes:CalculateRoutes` in `ap-south-1`. | **Assumption** (Gate A) |
| AC-04 | Route `Distance` is in metres and `Duration` in seconds. | **Assumption**, consistent with Gate A on 19 Dec 2026 (212.7 km, 2.71 h free-flow; not stated in the docs pages read) |
| AC-05 | Open-Meteo `ecmwf_ifs` returns hourly visibility in metres, interpolated from native hourly data for the first 90 h. | Verified (docs + probe) |
| AC-06 | Free Open-Meteo use is non-commercial. Whether a student hackathon counts is not explicitly covered. | Constraint / **Unknown** |
| AC-07 | AWS Service Terms §82.4 forbid storing or caching Location data, apart from a 30-day exception for HERE/Esri route results. | Constraint |
| AC-08 | The HTTP API integration timeout is 30 s and fixed. | Verified (docs) |
| AC-09 | Model visibility reflects fog, haze and aerosols together, so it is not fog-specific. | Constraint (labelling) |
| AC-10 | The 1000 m cutoff, linear penalty, multipliers, ε and bin rule are transparent design choices, not validated thresholds. | Design assumption |

---

## 4.2 Overall description

### 4.2.1 Product perspective

A new, self-contained system. It depends on two external services (Amazon Location Routes V2 and the Open-Meteo forecast API) and stores nothing.

### 4.2.2 Product functions

1. Serve a single-page user interface.
2. Accept a bounded analysis request.
3. Get one road route.
4. Sample the route into bins.
5. Fetch one batched visibility forecast.
6. Evaluate candidates under three timing scenarios.
7. Select or abstain by a fixed rule.
8. Return an auditable result with provenance.
9. Visualise the frontier and the segment strip.
10. Replay bundled scenarios deterministically.

### 4.2.3 User personas

See [02 §3](02-product-specification.md): the primary flexible traveller and the secondary technical reviewer.

### 4.2.4 Operating environment

| Layer | Environment |
| --- | --- |
| Client | Current Chrome, Firefox, Safari or Edge on desktop and mobile; ≥ 360 px wide; JavaScript enabled. |
| Server | AWS Lambda `python3.14` (x86_64, 512 MB, 25 s timeout) behind an API Gateway HTTP API in `ap-south-1`. |
| Local | Linux, Python 3.14, `tools/dev_server.py`. Optionally SAM CLI with Docker. |

### 4.2.5 External dependencies

| Dependency | Use | Failure handling |
| --- | --- | --- |
| Amazon Location Service Routes V2 (`geo-routes`) | One car route per live analysis | `ROUTE_UNAVAILABLE`, `TIMEOUT`, `UNSUPPORTED_ROUTE` or `UPSTREAM_SCHEMA`. No fallback. |
| Open-Meteo forecast API (`ecmwf_ifs`) | One batched hourly visibility request | `WEATHER_UNAVAILABLE`, `TIMEOUT` or `UPSTREAM_SCHEMA`; missing values lead to `insufficient_data`. |
| Open-Meteo metadata (`/data/ecmwf_ifs/static/meta.json`, P1-2) | Model run time | Best-effort; returns null on any failure. |
| CloudWatch Logs | Structured request summaries | Non-blocking. |

### 4.2.6 System limitations (shown to users)

- One fixed route per corridor. Timing assumes constant speed within each leg, and traffic is ignored.
- Coarse forecast cells (about 9 km). Visibility is sampled only at bin midpoints, with hourly interpolation.
- No road observations and no calibrated uncertainty. The stress band is not a confidence interval.
- Visibility may reflect haze or smog, not only fog.
- No road closures or official warnings are integrated.
- The tool cannot judge whether travel is safe. Official advisories take precedence.

### 4.2.7 User journeys

- **UJ-1 Live comparison.** See [02 §8](02-product-specification.md), steps 1–6.
- **UJ-2 Replay.** Open Illustrative replay, pick a scenario, then Run replay. The result is labelled REPLAY · SYNTHETIC or ARCHIVED MODEL.
- **UJ-3 Failure.** A provider is down. The user sees a coded message with no metrics, and the replay is offered as a *separate* action.

---

## 4.3 Functional requirements

Each requirement lists its priority, feature, description, inputs, outputs, preconditions (Pre), postconditions (Post), error cases, acceptance criteria and dependencies.

### FR-001 Serve the user interface

- **Priority / feature:** P0 / F-11, F-01.
- **Description:** The system shall serve `index.html` at `GET /`, `app.js` at `GET /static/app.js` and `app.css` at `GET /static/app.css`, all from the same origin as the API.
- **Inputs:** HTTP GET.
- **Outputs:** 200 with the correct `Content-Type` and the security headers in [05 §3](05-api-specification.md).
- **Pre:** The function is deployed, or the dev server is running.
- **Post:** None. The system is stateless.
- **Errors:** Any other static path returns 404 (no filesystem access from the request path).
- **Acceptance:** TC-042 and TC-061 pass.
- **Dependencies:** FR-027.

### FR-002 Corridor selection

- **Priority / feature:** P0 / F-01.
- **Description:** The system shall accept only allowlisted `corridor_id` values: `delhi_agra` in P0 and `delhi_karnal` once P1-3 is enabled. Endpoint coordinates come only from `src/corridors.json`.
- **Inputs:** `corridor_id` string.
- **Outputs:** The corridor label and authored origin and destination (server-side only).
- **Pre:** `mode = live`.
- **Post:** —
- **Errors:** An unknown or disabled ID returns 400 `BAD_INPUT` (`field=corridor_id`).
- **Acceptance:** TC-043 and TC-055.
- **Dependencies:** FR-024.

### FR-003 Delay budget

- **Priority / feature:** P0 / F-01.
- **Description:** The system shall accept an integer `max_delay_hours` from 0 to 6, defaulting to 4. Booleans, floats, strings and out-of-range values are rejected.
- **Inputs:** `max_delay_hours`.
- **Outputs:** The candidate count C = `max_delay_hours` + 1.
- **Pre:** —
- **Post:** —
- **Errors:** 400 `BAD_INPUT`.
- **Acceptance:** TC-043, TC-026 and TC-031.
- **Dependencies:** FR-010.

### FR-004 Start time

- **Priority / feature:** P0 / F-01.
- **Description:**
  - In live mode, the baseline is the server clock frozen once per request, unless `planned_start_utc` is given.
  - `planned_start_utc` shall be ISO 8601 **with an explicit offset** and satisfy `now − 300 s ≤ start ≤ now + 12 h`.
  - It is converted to UTC.
  - The UI shall display all times in IST, with the date shown when it differs from today.
- **Inputs:** Optional `planned_start_utc`.
- **Outputs:** `baseline_departure_utc`.
- **Pre:** `mode = live`.
- **Post:** —
- **Errors:** A naive timestamp, a time out of range, or use in replay mode returns 400 `BAD_INPUT`.
- **Acceptance:** TC-043 and TC-080.
- **Dependencies:** FR-024.

### FR-005 Live route retrieval

- **Priority / feature:** P0 / F-02.
- **Description:** The system shall make **exactly one** successful `CalculateRoutes` call per live analysis, plus at most one retry on a transient error if at least 8 s remain. The call uses:
  - `Origin` and `Destination` as [lon, lat].
  - `TravelMode=Car`, `LegGeometryFormat=Simple`, `LegAdditionalFeatures=[Summary]`, `MaxAlternatives=0`.
  - `Traffic.Usage=IgnoreTrafficData`.
  - IAM SigV4 authentication (no API key).
- **Inputs:** Corridor endpoints.
- **Outputs:** Raw route data, held in memory only.
- **Pre:** `LIVE_ENABLED=true`; the IAM permission is granted.
- **Post:** Nothing is persisted or logged except counts, timings and `PricingBucket`.
- **Errors:**
  - Throttling, 5xx or a connection error returns `ROUTE_UNAVAILABLE` (503).
  - Exceeding the deadline returns `TIMEOUT` (503).
  - `AccessDenied` returns `ROUTE_UNAVAILABLE` (503) and is logged as a configuration error.
- **Acceptance:** TC-032, TC-035, TC-045 and TC-066.
- **Dependencies:** AC-03, AC-04.

### FR-006 Route normalization and validation

- **Priority / feature:** P0 / F-02, F-03.
- **Description:** The system shall normalize `Routes[0].Legs` into ordered legs of `[lon, lat]` vertices with provider distance (m) and duration (s). It shall:
  - remove consecutive duplicate vertices;
  - require finite, in-range coordinates and at least 2 distinct vertices per leg;
  - require positive distance and duration;
  - require each leg's start to lie within 50 m of the previous leg's end;
  - require every leg to be `Type=Vehicle` with `TravelMode=Car`;
  - require the leg distances to sum to within 1% of `Routes[0].Summary.Distance`;
  - require a total of 40–400 km, a total duration of at most 8 h, and at most 50,000 vertices in total.

  The system shall never substitute a straight line.
- **Inputs:** The provider response.
- **Outputs:** `NormalizedRoute`.
- **Pre:** FR-005 succeeded.
- **Post:** —
- **Errors:**
  - A Ferry or non-Vehicle leg, a length or duration out of range, or too many vertices returns `UNSUPPORTED_ROUTE` (502).
  - Missing or ill-typed fields, a discontinuity, or a summary mismatch returns `UPSTREAM_SCHEMA` (502).
- **Acceptance:** TC-001 to TC-004, TC-033 and TC-034.
- **Dependencies:** FR-005.

### FR-007 Route sampling

- **Priority / feature:** P0 / F-03.
- **Description:** The system shall split the route into `N = min(16, max(4, ceil(total_km / 20)))` bins of equal provider distance. Each bin has:
  - start and end distance and its own distance (the weight);
  - a midpoint position interpolated **along the geometry** through the leg-fraction mapping;
  - a midpoint offset `t_i` from the per-leg piecewise-linear time function;
  - its nominal duration, `T(end) − T(start)`.

  Weights shall sum to the total distance and durations to the total duration within a relative error of 1e-6. Bins that cross a leg boundary shall be timed correctly.
- **Inputs:** `NormalizedRoute`.
- **Outputs:** Bins.
- **Pre:** FR-006.
- **Post:** —
- **Errors:** None beyond FR-006. Internal invariant violations raise `INTERNAL`.
- **Acceptance:** TC-005 to TC-009.
- **Dependencies:** FR-006.

### FR-008 Weather retrieval

- **Priority / feature:** P0 / F-04.
- **Description:** The system shall issue **one** HTTPS GET to the Open-Meteo `/v1/forecast` endpoint covering all bin midpoints, with coordinates rounded to 4 decimals. If URL limits ever require splitting, it may use at most two batches. The request uses:
  - `hourly=visibility`, `models=ecmwf_ifs`, `timezone=GMT`;
  - `start_hour = floor_hour(d0)` and `end_hour = ceil_hour(d0 + max_delay·3600 + 1.2·T_total)`.

  Each attempt has a 5 s timeout, with one retry on a 5xx or timeout if at least 6 s remain. There is no retry on a 4xx.
- **Inputs:** Bin midpoints and the time window.
- **Outputs:** A weather snapshot, held in memory.
- **Pre:** FR-007.
- **Post:** The retrieval time is recorded.
- **Errors:** A 4xx or 429, a 5xx after the retry, or a network error returns `WEATHER_UNAVAILABLE` (503). Exceeding the deadline returns `TIMEOUT` (503).
- **Acceptance:** TC-036, TC-040 and TC-045.
- **Dependencies:** AC-05, AC-06.

### FR-009 Weather normalization and validation

- **Priority / feature:** P0 / F-04.
- **Description:** The system shall:
  - accept a list response, or a single object when there is exactly 1 point;
  - require the list length to equal the number of requested points;
  - require `location_id`, where present, to equal the list index;
  - require `utc_offset_seconds = 0` and `hourly_units.visibility = "m"`;
  - require `hourly.time` and `hourly.visibility` to have equal lengths;
  - require timestamps to parse as UTC and be strictly increasing.

  Null, negative, non-finite or non-numeric values become **missing samples**. They are not errors. Zero is valid. The returned grid coordinates are kept to compute `grid_offset_km`.
- **Inputs:** The provider JSON.
- **Outputs:** One `HourlySeries` per bin, plus grid offsets.
- **Pre:** FR-008.
- **Post:** —
- **Errors:** Structural violations return `UPSTREAM_SCHEMA` (502).
- **Acceptance:** TC-037, TC-038, TC-039 and TC-041.
- **Dependencies:** FR-008.

### FR-010 Candidate generation

- **Priority / feature:** P0 / F-05.
- **Description:** The candidates shall be `d0 + k·3600 s` for k = 0 … `max_delay_hours`, sorted ascending. They always include the baseline and never exceed the budget.
- **Acceptance:** TC-031.
- **Dependencies:** FR-003, FR-004.

### FR-011 Time interpolation

- **Priority / feature:** P0 / F-05.
- **Description:**
  - At an exact timestamp, return that sample.
  - Otherwise, interpolate linearly between the adjacent **valid** samples, but only if they are at most 3600 s apart.
  - Return missing (None) before the first sample, after the last, across a gap, or next to a missing value.
  - Never extrapolate or forward-fill.
- **Acceptance:** TC-010 to TC-015.
- **Dependencies:** FR-009.

### FR-012 Burden computation and stress band

- **Priority / feature:** P0 / F-05.
- **Description:** For every candidate d and every s in {0.8, 1.0, 1.2}, the system shall compute `E(d,s) = Σ_i (distance_m_i/1000) · p(v_i(d + s·t_i))`. It reports nominal = E(d, 1.0), min = min_s, max = W(d) = max_s, and `by_scenario`. Values are not rounded before ranking.
- **Acceptance:** TC-016 to TC-020 and TC-030.
- **Dependencies:** FR-007, FR-011.

### FR-013 Threshold diagnostics

- **Priority / feature:** P0 / F-05.
- **Description:** From the nominal scenario only, the system shall report:
  - `km_below_500` and `km_below_200` (midpoint visibility **strictly** below the threshold);
  - `minutes_below_500` (the sum of nominal durations of bins under 500 m);
  - `min_visibility_m`.

  These are labelled as sample-based estimates and must never be added together.
- **Acceptance:** TC-018, TC-021 and TC-030.
- **Dependencies:** FR-012.

### FR-014 Coverage and abstention

- **Priority / feature:** P0 / F-06.
- **Description:**
  - `coverage` is the fraction of the N × 3 evaluations that are valid.
  - A candidate is rankable only if `coverage = 1`.
  - If **any** candidate is not rankable, the status shall be `insufficient_data` with reason `WEATHER_INCOMPLETE`, `selected_candidate_id = null` and a null improvement.
  - Partial values may be shown, labelled incomplete.
- **Acceptance:** TC-022, TC-041 and TC-046.
- **Dependencies:** FR-012.

### FR-015 Selection rule and status

- **Priority / feature:** P0 / F-05.
- **Description:** With every candidate rankable:
  - Compute `W_min` = min W(d) and ε = max(1.0, 0.02·total_km).
  - Select the **earliest** d with `W(d) ≤ W_min + ε`.
  - If the selection is the baseline, return `no_material_benefit`: reason `ZERO_DELAY_BUDGET` when the budget is 0, otherwise `BASELINE_NEAR_BEST`.
  - Otherwise return `comparison_available` with reason `LATER_DEPARTURE_REDUCES_WORST_CASE`.
  - Report `improvement_equivalent_km = W(d0) − W(sel)` and `nominal_improvement_equivalent_km = E(d0,1.0) − E(sel,1.0)` (which may be negative).
  - Report `improvement_percent` only when W(d0) > 0 and a later departure is selected.
- **Acceptance:** TC-019, TC-023 to TC-030.
- **Dependencies:** FR-012, FR-014.

### FR-016 Response envelope

- **Priority / feature:** P0 / F-05, F-06.
- **Description:** Every `POST /analyse` response shall be JSON matching [05 §5–6](05-api-specification.md): `request_id`, `mode` (never changed silently), `status`, `algorithm_version` and the other envelope fields. No full route geometry and no raw provider payload are included. The header is `Cache-Control: no-store`.
- **Acceptance:** TC-044 and TC-045.
- **Dependencies:** FR-010 to FR-015.

### FR-017 Synthetic replay

- **Priority / feature:** P0 / F-07.
- **Description:** In `mode=replay`, the system shall load an allowlisted fixture (`morning_fog_v1` in P0), validate it, and run the same sampling and optimizer with the fixture's clock. It makes **no network calls**. Results are labelled `data_kind=synthetic` and are deterministic. Replay is never triggered automatically by a live failure.
- **Errors:** Unknown `scenario_id` returns 400. A fixture that fails validation is a build or test failure, or `INTERNAL` at runtime.
- **Acceptance:** TC-052 to TC-054 and TC-058.
- **Dependencies:** FR-007 to FR-016.

### FR-018 Fog Exposure Frontier chart

- **Priority / feature:** P0 / F-08.
- **Description:** The UI shall plot, for every candidate:
  - the nominal burden (a line with markers);
  - the min–max band;
  - a dashed horizontal line at `W_min + ε`;
  - a labelled baseline and selected marker (text, not colour alone).

  Axes are labelled with units. Unrankable candidates are shown as gaps with an "incomplete" label.
- **Acceptance:** TC-055.
- **Dependencies:** FR-016.

### FR-019 Candidate picker and segment strip

- **Priority / feature:** P0 / F-09.
- **Description:** The user shall be able to pick any candidate (keyboard-operable buttons) and see a strip along route km. Each bin shows its km range, nominal midpoint visibility (as text) and nominal ETA in IST. A table alternative is provided. All of this is client-side, with no extra request.
- **Acceptance:** TC-056.
- **Dependencies:** FR-016.

### FR-020 Comparison cards and reason

- **Priority / feature:** P0 / F-09.
- **Description:** The UI shall show baseline and selected cards. Each card gives the departure time in IST, the wait, worst-case and nominal burden, `km_below_500`, `minutes_below_500` and the minimum visibility. A one-sentence reason uses the actual numbers and the status wording in [04 §9](04-system-design.md).
- **Acceptance:** TC-055.
- **Dependencies:** FR-015, FR-016.

### FR-021 Provenance panel

- **Priority / feature:** P0 / F-10.
- **Description:** The UI shall show:
  - the data kind label (LIVE, SYNTHETIC or ARCHIVED MODEL) and the route source;
  - the weather provider and model;
  - the weather retrieval time;
  - the model run time, or "run time unavailable";
  - the bin count and the maximum grid offset;
  - the multipliers, penalty cutoff and tolerance.
- **Acceptance:** TC-060.
- **Dependencies:** FR-016.

### FR-022 Limitations and disclaimer

- **Priority / feature:** P0 / F-10.
- **Description:** A persistent advisory disclaimer shall always be visible, and the limitations in §4.2.6 shall be reachable from every result. No departure is ever labelled safe or unsafe.
- **Acceptance:** TC-058 and TC-060.
- **Dependencies:** —

### FR-023 UI loading and error states

- **Priority / feature:** P0 / F-06.
- **Description:** The UI shall show a loading state with a 25 s client timeout. It shall render coded errors with their safe message, and handle a 429 or non-JSON gateway response and network failures without crashing. It never shows a spinner indefinitely and never switches mode on its own.
- **Acceptance:** TC-047 and TC-057.
- **Dependencies:** FR-016.

### FR-024 Input validation

- **Priority / feature:** P0 / F-01.
- **Description:** The server shall reject any of the following with 400 `BAD_INPUT` and the offending `field`, before making any external call:
  - a body over 4096 bytes after base64 decoding, or a non-JSON body;
  - a `content-type` other than `application/json`;
  - unknown fields, a missing or invalid `mode`, or an invalid combination;
  - wrong types (including bool as int), or unknown IDs.
- **Acceptance:** TC-043.
- **Dependencies:** —

### FR-025 Attribution

- **Priority / feature:** P0 / F-10.
- **Description:** The UI and README shall show:
  - "Weather data by Open-Meteo.com" (link, CC BY 4.0) with the ECMWF source;
  - a link to the Amazon Location data attribution page;
  - fixture-specific attribution.
- **Acceptance:** TC-060 and TC-074.
- **Dependencies:** —

### FR-026 Live kill switch

- **Priority / feature:** P0 / F-11.
- **Description:** When the environment variable `LIVE_ENABLED` is not `"true"`, a live request shall return 503 `LIVE_DISABLED` without calling any provider. Replay is unaffected. The variable is set through the SAM parameter `LiveEnabled`.
- **Acceptance:** TC-048 and TC-065.
- **Dependencies:** —

### FR-027 Structured logging

- **Priority / feature:** P0 / F-11.
- **Description:** The function shall emit one single-line JSON `request_summary` per request. Its fields are `request_id`, `mode`, `id`, `max_delay_hours`, `status`, `error_code`, `http_status`, call and retry counts, per-stage timings, `cold_start`, `bin_count` and `pricing_bucket`. It shall **never** log request bodies, coordinates, provider payloads, IP addresses or credentials.
- **Acceptance:** TC-051 and TC-064.
- **Dependencies:** —

### FR-028 Archived model replay (P1-1)

- **Priority / feature:** P1 / P1-1.
- **Description:** The system shall provide the scenario `archived_fog_2025_12_30`. It is a static fixture made by a one-off capture tool: ECMWF IFS HRES output from the Open-Meteo Historical Forecast API for 2025-12-30 00:00–12:00Z at the bin midpoints of an **authored** approximate corridor (about 191 km, 10 bins). Its baseline is 2025-12-30T00:30Z. It carries the labels "Archived model output — not observations" and "stitched short-lead forecasts", plus CC BY 4.0 attribution and the capture time.
- **Acceptance:** TC-070.
- **Dependencies:** FR-017.

### FR-029 Model run time (P1-2)

- **Priority / feature:** P1 / P1-2.
- **Description:** In live mode, the system should GET `https://api.open-meteo.com/data/ecmwf_ifs/static/meta.json` with a 2 s timeout and no retry, and report `last_run_initialisation_time` as `model_run_utc`. On any failure it reports null and the UI shows "run time unavailable". This never changes the status.
- **Acceptance:** TC-071.
- **Dependencies:** FR-008.

### FR-030 Second corridor (P1-3)

- **Priority / feature:** P1 / P1-3.
- **Description:** `delhi_karnal` may be enabled only after its live smoke test passes.
- **Acceptance:** TC-072.
- **Dependencies:** FR-002, FR-005.

### FR-031 Measured latency evidence (P1-4)

- **Priority / feature:** P1 / P1-4.
- **Description:** `tools/measure_latency.py` and a saved Logs Insights query shall produce n, median and max for cold and warm requests per mode. Results are reported only as measured.
- **Acceptance:** TC-067 and TC-073.
- **Dependencies:** FR-027.

---

## 4.4 Non-functional requirements

| ID | Category | Requirement | Measure / acceptance |
| --- | --- | --- | --- |
| NFR-001 | Performance | Target live end-to-end latency ≤ 15 s under normal provider conditions. The internal deadline is `min(18 s, remaining − 2 s)`, the Lambda timeout is 25 s, and route processing is capped at 50,000 vertices. | Measured cold and warm latency with n (TC-067); timeout test (TC-049); vertex cap (TC-004). This is not promised as an SLA. |
| NFR-002 | Performance | The optimizer evaluates at most 7 × 16 × 3 = 336 interpolations per request. | A local microbenchmark at maximum size finishes in under 100 ms, measured (TC-077). |
| NFR-003 | Reliability | No silent fallback: live never turns into replay, and mode is never rewritten. Replay is bit-for-bit deterministic, excluding request metadata. | TC-047, TC-052, TC-053, TC-058. |
| NFR-004 | Availability | Best effort for a demo; no SLA. Replay works even while providers are down. | Signed-out check (TC-061). |
| NFR-005 | Security | Least-privilege IAM (only `geo-routes:CalculateRoutes` on `provider/default`, plus logs). No credentials in the browser, code or repo. Strict CSP and `nosniff`. Bounded inputs. No stack traces in responses. UI renders text with `textContent` only. | TC-042, TC-043, TC-050, TC-063, TC-074, TC-075. |
| NFR-006 | Privacy | Preset corridors only. No user location, no personal data, no analytics, no payload logging. | TC-051. |
| NFR-007 | Usability | One screen. Every result has a one-sentence numeric reason. Units are on every number. | TC-055, TC-060. |
| NFR-008 | Accessibility | Aligned with WCAG 2.2 AA: keyboard operable, visible focus, labelled controls, `aria-live` status, text alternatives (a table) for the charts, contrast ≥ 4.5:1, no colour-only encoding. | TC-056, TC-059. |
| NFR-009 | Responsiveness | Usable without horizontal scrolling at 360 px wide. | TC-059. |
| NFR-010 | Maintainability | The core (`src/core`) is pure: no network, clock or environment access. Type hints throughout. Frozen dataclasses. At least 90% line coverage of `src/core`. | TC-078, TC-052 (network blocked). |
| NFR-011 | Scalability | Stateless. Throttled at 1 rps with burst 3 on `POST /analyse`, and 5 rps with burst 10 by default. Not designed for scale. | TC-062. |
| NFR-012 | Cost | Target ≤ US$5 for the whole event, excluding tax. 7-day log retention. A budget alert at $5. A kill switch. Throttles are not a hard cap. | TC-062, TC-064, TC-079. |
| NFR-013 | Licensing and data governance | No Amazon Location output is stored or committed. Open-Meteo CC BY 4.0 attribution. Third-party notices. | TC-074, TC-060. |
| NFR-014 | Reproducibility | Exact pinned dependency versions. `algorithm_version` is in every response. Fixtures are versioned. | TC-076. |
| NFR-015 | Observability | One structured `request_summary` line per request, queryable in Logs Insights. | TC-051, TC-064, TC-073. |

---

## 4.5 External interfaces

| Interface | Protocol / format | Specification |
| --- | --- | --- |
| User interface | HTTPS, HTML5/CSS/ES2020, inline SVG | [04 §9](04-system-design.md) |
| REST API | HTTPS JSON, same origin, no auth, throttled | [05](05-api-specification.md) |
| Amazon Location Routes V2 | AWS SDK (boto3 `geo-routes.calculate_routes`), SigV4, regional endpoint `routes.geo.ap-south-1.amazonaws.com` | [04 §6.1](04-system-design.md), [06 §2](06-aws-architecture.md) |
| Open-Meteo forecast | HTTPS GET `api.open-meteo.com/v1/forecast`, JSON | [04 §6.2](04-system-design.md) |
| Open-Meteo metadata (P1-2) | HTTPS GET `api.open-meteo.com/data/ecmwf_ifs/static/meta.json` | [04 §6.3](04-system-design.md) |
| CloudWatch Logs | Lambda stdout, single-line JSON | [06 §2](06-aws-architecture.md) |
| Fixtures | JSON files bundled in the deployment package | [04 §8](04-system-design.md) |

---

## 4.6 Traceability matrix

| Req | Feature | Component(s) | Task(s) | Test(s) |
| --- | --- | --- | --- | --- |
| FR-001 | F-11, F-01 | `handler.py` (static), `web/*` | T-22, T-30, T-31 | TC-042, TC-061 |
| FR-002 | F-01 | `validation.py`, `corridors.json`, `web/app.js` | T-22, T-30 | TC-043, TC-055 |
| FR-003 | F-01 | `validation.py`, `core/exposure.py` | T-22, T-13 | TC-043, TC-026, TC-031 |
| FR-004 | F-01 | `validation.py`, `web/app.js` | T-22, T-30 | TC-043, TC-080 |
| FR-005 | F-02 | `adapters/location.py` | T-03, T-20 | TC-032, TC-035, TC-045, TC-066 |
| FR-006 | F-02, F-03 | `adapters/location.py`, `core/route.py` | T-10, T-20 | TC-001–TC-004, TC-033, TC-034 |
| FR-007 | F-03 | `core/route.py` | T-11 | TC-005–TC-009 |
| FR-008 | F-04 | `adapters/weather.py` | T-04, T-21 | TC-036, TC-040, TC-045 |
| FR-009 | F-04 | `adapters/weather.py` | T-21 | TC-037, TC-038, TC-039, TC-041 |
| FR-010 | F-05 | `core/exposure.py` | T-13 | TC-031 |
| FR-011 | F-05 | `core/timeseries.py` | T-12 | TC-010–TC-015 |
| FR-012 | F-05 | `core/exposure.py` | T-13 | TC-016–TC-020, TC-030 |
| FR-013 | F-05 | `core/exposure.py` | T-13 | TC-018, TC-021, TC-030 |
| FR-014 | F-06 | `core/exposure.py`, `handler.py` | T-13, T-22 | TC-022, TC-041, TC-046 |
| FR-015 | F-05 | `core/exposure.py` | T-14 | TC-019, TC-023–TC-030 |
| FR-016 | F-05, F-06 | `handler.py` | T-22 | TC-044, TC-045 |
| FR-017 | F-07 | `replay.py`, `fixtures/` | T-15, T-23 | TC-052, TC-053, TC-054, TC-058 |
| FR-018 | F-08 | `web/app.js` | T-40 | TC-055 |
| FR-019 | F-09 | `web/app.js` | T-41 | TC-056 |
| FR-020 | F-09 | `web/app.js` | T-30, T-41 | TC-055 |
| FR-021 | F-10 | `handler.py`, `web/app.js` | T-42 | TC-060 |
| FR-022 | F-10 | `web/index.html`, `web/app.js` | T-42 | TC-058, TC-060 |
| FR-023 | F-06 | `web/app.js` | T-30, T-50 | TC-047, TC-057 |
| FR-024 | F-01 | `validation.py` | T-22, T-51 | TC-043 |
| FR-025 | F-10 | `web/index.html`, `handler.py` | T-42, T-81 | TC-060, TC-074 |
| FR-026 | F-11 | `config.py`, `handler.py`, `template.yaml` | T-22, T-52 | TC-048, TC-065 |
| FR-027 | F-11 | `handler.py` | T-22, T-52 | TC-051, TC-064 |
| FR-028 | P1-1 | `tools/capture_archived_fixture.py`, `fixtures/`, `replay.py` | T-70 | TC-070 |
| FR-029 | P1-2 | `adapters/weather.py` | T-71 | TC-071 |
| FR-030 | P1-3 | `corridors.json` | T-72 | TC-072 |
| FR-031 | P1-4 | `tools/measure_latency.py` | T-73, T-80 | TC-067, TC-073 |
| NFR-001 | — | `handler.py`, adapters | T-22, T-50, T-80 | TC-004, TC-049, TC-067 |
| NFR-002 | — | `core/` | T-13 | TC-077 |
| NFR-003 | — | `handler.py`, `replay.py` | T-23, T-50 | TC-047, TC-052, TC-053, TC-058 |
| NFR-004 | — | deployment | T-31 | TC-061 |
| NFR-005 | — | `handler.py`, `template.yaml`, `web/` | T-51, T-52 | TC-042, TC-043, TC-050, TC-063, TC-074, TC-075 |
| NFR-006 | — | `handler.py` (logging) | T-22 | TC-051 |
| NFR-007 | — | `web/` | T-41, T-42 | TC-055, TC-060 |
| NFR-008 | — | `web/` | T-53 | TC-056, TC-059 |
| NFR-009 | — | `web/` | T-53 | TC-059 |
| NFR-010 | — | `core/` | T-10–T-15 | TC-052, TC-078 |
| NFR-011 | — | `template.yaml` | T-52 | TC-062 |
| NFR-012 | — | `template.yaml`, Budgets | T-52 | TC-062, TC-064, TC-079 |
| NFR-013 | — | repo, `web/` | T-81, T-82 | TC-060, TC-074 |
| NFR-014 | — | `requirements*.txt` | T-02 | TC-076 |
| NFR-015 | — | `handler.py` | T-22, T-73 | TC-051, TC-064, TC-073 |
