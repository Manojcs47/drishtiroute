# 08 — Testing and evaluation strategy

## 1. Principles

- **Oracle first.** The core is tested against hand-computed values ([04 §5.10](04-system-design.md)) that were not produced by the code under test.
- **Synthetic and real data stay separate.** Test inputs in `tests/data/` and `src/fixtures/` are **authored**. Archived model output (P1-1) is labelled as such. Captured Amazon Location responses are **never** stored.
- **No network in default tests.** `tests/conftest.py` installs an autouse fixture that makes `socket.socket.connect` raise, so any accidental network call fails. Live tests are opt-in with `pytest -m live`.
- **Never fabricate results.** Latency, smoke-test outcomes and any comparison are recorded only from real runs, with sample sizes, in `docs/evidence/`.

## 2. Levels and tooling

| Level | Scope | Tooling | Command |
| --- | --- | --- | --- |
| Unit | `core/*`, `validation.py` | pytest | `pytest -q tests/unit` |
| Contract | Adapters against authored provider-shaped payloads; API response field reference | pytest, botocore `Stubber`, injected HTTP opener | `pytest -q tests/contract` |
| Integration | `lambda_handler` with stubbed adapters; replay; failure injection; logging | pytest, `caplog` / `capsys` | `pytest -q tests/integration` |
| End-to-end, local | Browser → `tools/dev_server.py` → handler | Manual checklist (§6) | `python tools/dev_server.py` |
| End-to-end, cloud | Signed-out browser → HTTP API → Lambda | Manual checklist plus `curl` | [06 §4.3](06-aws-architecture.md) |
| Live smoke (opt-in) | Real Amazon Location and Open-Meteo | `pytest -m live` | Run manually, rate-limited |
| Coverage | `src/core` ≥ 90% lines | pytest-cov | `pytest --cov --cov-report=term-missing` |

## 3. Test data policy

| Data | Location | Provenance |
| --- | --- | --- |
| `morning_fog_v1` | `src/fixtures/` | Authored synthetic: 80 km, 4 bins, fixed clock 2026-01-10T00:30Z |
| Two-leg route payload | `tests/data/route_two_legs.json` | Authored, shaped like the documented `calculate_routes` response, with made-up coordinates. **Not** a captured AWS response. |
| Open-Meteo payloads | `tests/data/openmeteo_*.json` | Authored to match the shape observed on 18 Dec 2026 (list, `location_id` on index ≥ 1, units `m`) |
| `archived_fog_2025_12_30` (P1-1) | `src/fixtures/` | Real ECMWF IFS HRES archived model output via the Open-Meteo Historical Forecast API (CC BY 4.0), along an authored corridor. Stitched short-lead forecasts, **not observations**. |

## 4. Core oracles

1. **Sampling.** The `morning_fog_v1` route gives midpoint offsets of 600, 1800, 2850 and 3750 s and bin durations of 1200, 1200, 900 and 900 s.
2. **Leg crossing.** Legs of 30 km in 1800 s and 50 km in 1500 s (total 80 km, 4 bins). Bin 1 covers 20–40 km and its duration is 600 s + 300 s = 900 s. Its midpoint, at 30 km, falls exactly on the leg boundary, so its offset is 1800 s.
3. **Interpolation.** 200 m at 00:00 and 800 m at 01:00 gives 500 m at 00:30. Exact timestamps return the exact value.
4. **Two-bin burdens.**
   - Bins of 40 km at 500 m and 60 km at 1000 m: burden 20 equivalent km.
   - Both bins at exactly 500 m: `km_below_500` = 0 and burden 50.
5. **Full `morning_fog_v1` table and budget outcomes:** see [04 §5.10](04-system-design.md). These were recomputed independently on 18 Dec 2026, and the values agree.

## 5. Test cases

| TC | Req | Input | Expected behaviour | Success criteria |
| --- | --- | --- | --- | --- |
| TC-001 | FR-006 | A leg with a repeated vertex | Duplicate removed; length unchanged | Vertex count −1; length within 1e-9 |
| TC-002 | FR-006 | A leg with < 2 distinct vertices, non-finite coordinates, or latitude > 90 | `RouteInvalid(schema)` | Raises with reason |
| TC-003 | FR-006 | Leg 2 starts 60 m from the end of leg 1 | `RouteInvalid(schema)` | Raises |
| TC-004 | FR-006, NFR-001 | Total vertices 50,001 | `RouteInvalid(unsupported)`; no hang | Raises in < 1 s |
| TC-005 | FR-007 | Distances of 30, 80, 100, 230 and 400 km | N = 4, 4, 5, 12, 16 | Exact |
| TC-006 | FR-007 | `morning_fog_v1` route | Offsets and durations as in §4.1; weights of 20 km each | Absolute tolerance 1e-6 |
| TC-007 | FR-007, NFR-003 | 200 seeded random 1–4-leg routes | Σ weights = D, Σ durations = T, all weights > 0, offsets strictly increasing | Relative error ≤ 1e-6 |
| TC-008 | FR-007 | Leg-crossing case (§4.2) | Bin 1 duration 900 s; offset 1800 s | Absolute tolerance 1e-6 |
| TC-009 | FR-007 | L-shaped geometry | Midpoint lies on the polyline, not the chord | Distance to polyline < 1 m |
| TC-010 | FR-011 | t equals a sample time | That exact value | Equal |
| TC-011 | FR-011 | 200 → 800 m, t = 00:30 | 500 m | Equal |
| TC-012 | FR-011 | t before the first sample or after the last | None | None |
| TC-013 | FR-011 | Gap > 3600 s, or a null neighbour | None | None |
| TC-014 | FR-009, FR-011 | Unsorted or duplicate timestamps | Series construction fails, giving `UPSTREAM_SCHEMA` at the adapter | Raises |
| TC-015 | FR-011, FR-012 | Visibility 0 m | Valid; penalty 1 | p = 1 |
| TC-016 | FR-012 | p(0), p(500), p(1000), p(5000) | 1, 0.5, 0, 0; monotone | Exact |
| TC-017 | FR-012 | Two-bin case (§4.4, first bullet) | Burden 20 | Exact |
| TC-018 | FR-012, FR-013 | Two-bin case (§4.4, second bullet) | `km_below_500` = 0; burden 50 | Exact |
| TC-019 | FR-012, FR-015 | Uniform visibility ≥ 1000 m | All burdens 0; baseline selected; `no_material_benefit` | Exact |
| TC-020 | FR-012 | `morning_fog_v1`, B = 6 | E(d,s) matches the oracle table | Absolute tolerance 1e-9 |
| TC-021 | FR-013 | `morning_fog_v1`, k = 0, 2 and 3 | km below 500 and 200, minutes below 500, and minimum visibility as in the oracle | Absolute tolerance 0.01 |
| TC-022 | FR-014 | One null sample affecting one candidate's 1.2× evaluation | That candidate has `rankable=false` and coverage 11/12; status `insufficient_data`; selected `null` | Exact |
| TC-023 | FR-015 | `morning_fog_v1`, B = 4 | `d+3`; improvement 72; `comparison_available` | Exact |
| TC-024 | FR-015 | B = 2 | `d+2`; improvement 36; nominal improvement 45 | Exact |
| TC-025 | FR-015 | B = 1 | Baseline; `BASELINE_NEAR_BEST` | Exact |
| TC-026 | FR-003, FR-015 | B = 0 | Baseline; `ZERO_DELAY_BUDGET` | Exact |
| TC-027 | FR-015 | W = [10, 8, 3], nominal = [10, 1, 3], ε = 1 | `d+2` is selected (worst-case rule), not `d+1` (best nominal) | Exact |
| TC-028 | FR-015 | W = [5.0, 4.5], ε = 1 | Baseline | Exact |
| TC-029 | FR-015 | W = [5, 3, 3], ε = 1 | `d+1` (earliest of the tie) | Exact |
| TC-030 | FR-012–015 | 500 seeded random inputs | 0 ≤ burden ≤ km; km < 200 ≤ km < 500 ≤ km; min ≤ nominal ≤ max; selection within budget; candidates sorted; a later selection has strictly lower W than the baseline | All hold |
| TC-031 | FR-010 | B from 0 to 6 | B + 1 candidates at d0 + k·3600, ascending, including d0 | Exact |
| TC-032 | FR-005 | Stubbed `calculate_routes` | Exact request parameters (Origin/Destination as [lon, lat], Car, Simple, `["Summary"]`, MaxAlternatives 0, IgnoreTrafficData); exactly one call | Stubber asserts the parameters |
| TC-033 | FR-006 | Authored two-leg response | Normalized legs, distances and durations; summary cross-check passes | Equal |
| TC-034 | FR-006 | A Ferry leg; a missing `LineString`; distance 0; 450 km; 9 h | `UNSUPPORTED_ROUTE` or `UPSTREAM_SCHEMA` as specified | Correct code |
| TC-035 | FR-005, NFR-005 | ThrottlingException, then success / AccessDenied / ReadTimeout | Retry once when ≥ 8 s remain; AccessDenied becomes `ROUTE_UNAVAILABLE`; deadline exhaustion becomes `TIMEOUT` | Codes and call counts |
| TC-036 | FR-008 | N = 12 bins, d0, B | URL has `models=ecmwf_ifs`, `hourly=visibility`, `timezone=GMT`, correct `start_hour`/`end_hour`, coordinates in bin order with 4 decimals | String asserts |
| TC-037 | FR-009 | Authored 3-point list response | 3 series; `location_id` checks pass; grid offsets computed | Equal |
| TC-038 | FR-009 | 1 point, single-object response | 1 series | Equal |
| TC-039 | FR-009 | Units `"km"`; list length 2 for 3 points; `location_id` 5 at index 1; non-monotonic times | `UPSTREAM_SCHEMA` | Code |
| TC-040 | FR-008, NFR-001 | HTTP 400 error JSON, 429, 503 then 200, timeout | 400 and 429 become `WEATHER_UNAVAILABLE` with no retry; 503 then 200 succeeds after one retry; timeout becomes a retry or `TIMEOUT` | Codes and call counts |
| TC-041 | FR-009, FR-014 | Values that are null, −5, or the literal `NaN` | Missing samples, leading to `insufficient_data` (NaN rejected while parsing) | Status |
| TC-042 | FR-001, NFR-005 | `GET /`, `/static/app.js`, `/static/app.css`, `/static/../handler.py`, `/static/APP.JS` | 200 with correct types and headers for the first three; 404 for the rest | Headers present |
| TC-043 | FR-002–004, FR-024 | The full V1–V9 table ([05 §4.2](05-api-specification.md)), including `true`, `4.0`, `"4"`, 7, −1, unknown key, 5 KB body, base64 body, wrong content type, naive timestamp, past > 5 min, > 12 h ahead, replay with `planned_start_utc` | 400 `BAD_INPUT` with the right field; no adapter called | Code, field, zero calls |
| TC-044 | FR-016 | Responses for each status | Field reference ([05 §5](05-api-specification.md)) satisfied; mode echoed | A structural validator in the test passes |
| TC-045 | FR-005, FR-008, FR-016 | Live with stubbed adapters (authored route and weather) | 200; exactly 1 route call and 1 weather call | Counts and status |
| TC-046 | FR-014 | Live with a weather series that has one null | 200 `insufficient_data` | Status and null selection |
| TC-047 | FR-023, NFR-003 | Live with the route adapter raising | 503 `ROUTE_UNAVAILABLE`; `mode` still `live`; no replay data in the body | Body inspected |
| TC-048 | FR-026 | `LIVE_ENABLED=false`, then live and replay | Live gives 503 `LIVE_DISABLED` with zero adapter calls; replay gives 200 | Codes |
| TC-049 | NFR-001 | Route stub sleeps past the deadline (small deadline injected) | `TIMEOUT`; returns by deadline + 1 s; no retry when time is short | Wall time |
| TC-050 | NFR-005 | Core raises an unexpected `ValueError` | 500 `INTERNAL`; generic message; no traceback text in the body; `request_id` present | Body inspected |
| TC-051 | FR-027, NFR-006 | Any request (capture stdout) | Exactly one `request_summary` JSON line with the required keys; no coordinates, body, payload, IP or headers | Regex for digits-with-decimals in coordinate pairs; key allowlist |
| TC-052 | FR-017, NFR-010 | Replay `morning_fog_v1` with the network blocked | Oracle values; `data_kind=synthetic`; no socket use | Equal; blocker never triggered |
| TC-053 | NFR-003 | The same replay request twice | Identical candidates and selection (ignoring `request_id` and `generated_utc`) | Deep equality |
| TC-054 | FR-017 | Fixtures with a missing label, unknown source, short hours, or a wrong bin count | Loader raises | Raises |
| TC-055 | FR-018, FR-020, NFR-007 | UI, replay with B = 4 (manual) | 5 points, band, tolerance line at 1.6, "Selected" at +3 h; the cards show 72.0 → 0.0; the reason sentence has the numbers | Checklist |
| TC-056 | FR-019, NFR-008 | UI, keyboard only (manual) | Tab to each candidate, Enter selects it, the strip and table update, `aria-pressed` toggles | Checklist |
| TC-057 | FR-023 | UI with forced 429 (non-JSON), 503 coded error, offline mode, and an abort after 25 s (manual, using devtools) | Readable messages; no permanent spinner; no mode switch | Checklist |
| TC-058 | FR-017, FR-022, NFR-003 | UI, live then replay (manual) | The banners differ (LIVE vs REPLAY · SYNTHETIC); the disclaimer is always visible; no automatic replay | Checklist |
| TC-059 | NFR-008, NFR-009 | UI at 360 px wide, with a contrast tool (manual) | No horizontal scroll; contrast ≥ 4.5:1; labels present | Checklist |
| TC-060 | FR-021, FR-025, NFR-013 | UI, result view (manual) | The provenance panel shows every FR-021 item; the attribution footer has links | Checklist |
| TC-061 | NFR-004 | Signed-out browser against the cloud URL (manual) | Page loads; replay works; live works or shows a coded error | Checklist |
| TC-062 | NFR-011, NFR-012 | 10 rapid POSTs to the cloud | Some return 429; the UI handles them | At least one 429 seen |
| TC-063 | NFR-005 | `aws iam get-role-policy` on the role | Only `geo-routes:CalculateRoutes` on `provider/default`, plus basic logging | Matches |
| TC-064 | FR-027, NFR-012 | `aws logs describe-log-groups` and tail | Retention 7 days; summary lines present; no payloads | Matches |
| TC-065 | FR-026 | Deploy with `LiveEnabled=false`, then restore | 503 `LIVE_DISABLED`, then normal | Both observed |
| TC-066 | FR-005–016 | `pytest -m live` for `delhi_agra` | Route 40–400 km, ≤ 8 h, N bins, full coverage or an explicit `insufficient_data`; aggregates written to `docs/evidence/live-smoke.md` | Status in the allowed set |
| TC-067 | NFR-001, FR-031 | `tools/measure_latency.py` (3 cold, 10 warm per mode) | n, median and max recorded | File written; no extrapolation |
| TC-068 | Evaluation | Fixtures re-evaluated at an off-grid 1.1× multiplier | Report whether the selected departure still beats the baseline at 1.1× | Informational only (not pass/fail) |
| TC-069 | Evaluation | Fixtures: selected vs the d0 baseline and vs the "nominal-only minimum" rule | Report worst-case, nominal and wait for each rule | Informational only |
| TC-070 | FR-028 | Replay `archived_fog_2025_12_30` | `data_kind=archived_model`; `ARCHIVED_DATA` warning; attribution present; deterministic; matches a brute-force reference evaluator written separately in the test | Equal |
| TC-071 | FR-029 | meta.json OK / 404 / timeout / non-integer | ISO time or null; status unchanged; total time < deadline | Codes and fields |
| TC-072 | FR-030 | `pytest -m live` for `delhi_karnal` | Same as TC-066 | Pass before enabling |
| TC-073 | FR-031, NFR-015 | The Logs Insights queries from [07 §8](07-implementation-roadmap.md) | Return counts and percentiles per mode | Query runs |
| TC-074 | NFR-005, NFR-013 | `git grep -nE 'AKIA\|aws_secret\|BEGIN (RSA )?PRIVATE KEY\|LineString\|"Legs"'` plus a manual scan of `tests/data` and fixtures | No credentials; no captured AWS route data | Zero unexpected hits |
| TC-075 | NFR-005 | `grep -n 'innerHTML\|eval(\|new Function' src/web/app.js`; a fixture label containing `<script>` shown in the UI | No matches; the label renders as literal text | Checklist |
| TC-076 | NFR-014 | Inspect the requirements files | Every dependency pinned with `==` | Script check |
| TC-077 | NFR-002 | Microbenchmark: 7 candidates × 16 bins × 3 scenarios, 100 repeats | Median per analysis recorded | < 100 ms per analysis on the dev laptop (measured) |
| TC-078 | NFR-010 | `pytest --cov` | `src/core` ≥ 90% lines | Coverage report |
| TC-079 | NFR-012 | AWS Budgets console or `aws budgets describe-budgets` | A US$5 budget exists with alerts | Observed |
| TC-080 | FR-004 | `planned_start_utc = "2026-12-19T00:15:00+05:30"` (crosses midnight IST) and the equivalent `Z` time | Identical UTC baseline; candidates in UTC; the UI shows correct IST dates and times across the date change | Equal; manual UI check |

## 6. Manual UI checklist (run on the cloud URL at T-61 and T-84)

1. The disclaimer is visible before any action.
2. Replay with B = 4 shows TC-055 values.
3. Replay with B = 1 shows the "no material benefit" wording.
4. Live run: the banner says LIVE, the provenance panel shows `ecmwf_ifs` and the retrieval time, and the status matches the numbers.
5. The keyboard-only flow works (TC-056).
6. The 360 px layout works (TC-059).
7. Errors (TC-057) render properly.
8. Attribution links open.

## 7. Evaluation (what we report, and what we don't)

| Comparison | Method | Reported as |
| --- | --- | --- |
| Selected vs the "leave now" baseline | From each response: worst-case and nominal improvement in equivalent km, and the wait | Per scenario, or per live run, with the date and model |
| Selected vs the nominal-only minimum rule | TC-069 on fixtures: where the two rules differ, report both outcomes under all three scenarios | A table in `docs/evidence/` |
| Off-grid sensitivity (1.1×) | TC-068 | "The selection holds or does not hold at 1.1×", per fixture |
| Live behaviour | TC-066 runs: whether there is variation, coverage, status | Aggregates only; **no forecast-accuracy claims** |
| Performance | TC-067 and TC-077 | n, median, max; method described |

**Never reported:** accident reduction, safety improvement, forecast skill, "X% less fog" in the real world, or user-satisfaction figures. No user study is done. Model visibility is never called "observed fog".

## 8. Security tests summary

Input fuzzing (TC-043), path traversal (TC-042), error-body leakage (TC-050), logging hygiene (TC-051), IAM scope (TC-063), repo secrets and data audit (TC-074), XSS sinks (TC-075), CSP in the browser console (T-51).
