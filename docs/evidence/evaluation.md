# Latency and evaluation evidence (T-80: TC-067, TC-068, TC-069)

Only real, measured results are recorded here, with dates and sample sizes. No extrapolation.

## TC-067 latency (19 Dec 2026, 10:21:39–10:23:05 IST)

`tools/measure_latency.py` against the deployed stack (`p0-freeze` code; `ap-south-1`; 512 MB, x86_64, python3.14). The client is the dev machine on a home connection in India.

- **Cold samples:** each was preceded by a function-description change, which forces a new execution environment. Every cold sample's `request_summary` reported `cold_start: true`, and every warm one `false`. The description was cleared afterwards, and CloudFormation drift detection then reported `IN_SYNC`.
- **Warm samples:** 1.5 s apart, because of the 1 rps throttle.

All 26 requests returned 200; every live one was `no_material_benefit`. Times are in milliseconds.

| Mode | Kind | n | Client median / max | Server `t_total_ms` median / max | Lambda Duration median / max | Init Duration median / max |
| --- | --- | --- | --- | --- | --- | --- |
| Replay | cold | 3 | 824 / 1017 | 2 / 3 | 4 / 5 | 221 / 226 |
| Replay | warm | 10 | 228 / 651 | 1 / 1 | 2 / 3 | — |
| Live | cold | 3 | 4429 / 4691 | 3825 / 3867 | 3827 / 3878 | 190 / 210 |
| Live | warm | 10 | 1026 / 1063 | 722 / 791 | 724 / 793 | — |

Live breakdown from `request_summary`:

| Kind | n | Route `t_route_ms` median / max | Weather `t_weather_ms` median / max |
| --- | --- | --- | --- |
| Cold | 3 | 3200 / 3239 | 603 / 607 |
| Warm | 10 | 163 / 173 | 526 / 588 |

**What dominates.** The cold live route step (about 3.2 s against 0.16 s warm) is the first `geo-routes` call in a new environment: loading boto3, building the client, resolving credentials and opening TLS. The `Init Duration` (about 0.2 s) does not include it, because the client is created lazily on first use. Every sample was far inside the 18 s internal deadline and the 25 s Lambda timeout.

## TC-069 baseline comparisons (informational)

`tools/evaluate_fixtures.py` on `morning_fog_v1` (synthetic, 80 km, 4 bins). The table compares the selected departure with the d0 baseline and with a "nominal-only minimum" rule (the earliest candidate with the lowest 1.0× burden). Burdens are in equivalent km.

| B | Status | Selected | Selected worst / nominal | d0 worst / nominal | Nominal-only pick | Its worst / nominal |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `no_material_benefit` | d+0 | 72.0 / 72.0 | 72.0 / 72.0 | d+0 | 72.0 / 72.0 |
| 2 | `comparison_available` | d+2 | 36.0 / 27.0 | 72.0 / 72.0 | d+2 | 36.0 / 27.0 |
| 3–6 | `comparison_available` | d+3 | 0.0 / 0.0 | 72.0 / 72.0 | d+3 | 0.0 / 0.0 |

On this fixture the worst-case rule and the nominal-only rule pick the same departure for every budget, so it does not separate the two rules. Unit test TC-027 (`tests/unit/test_selection.py`) covers an authored case where they differ. No archived real-model fixture exists (P1-1 was dropped), so this comparison covers synthetic data only.

## TC-068 off-grid 1.1× sensitivity (informational)

Each fixture candidate was re-evaluated at a 1.1× travel-time multiplier with the core's `interpolate` and `penalty`. Nothing in `src/core` changed.

| B | Selected @ 1.1× | d0 @ 1.1× | Selected still lower than d0 at 1.1×? |
| --- | --- | --- | --- |
| 1 | 72.0 (d+0) | 72.0 | equal (the baseline is selected) |
| 2 | 23.4 (d+2) | 72.0 | yes |
| 3–6 | 0.0 (d+3) | 72.0 | yes |

The selection holds at 1.1× for every budget where a later departure was chosen.

## Live runs

See `live-smoke.md`. There were three single-request runs today (local and cloud at 10:02, and a cloud run for tonight's 22:00 IST window at 10:23), plus the 13 live latency samples above. All returned `no_material_benefit` with full coverage: the forecast showed no visibility below 1 km on the route. This is recorded as observed. No threshold was changed.
