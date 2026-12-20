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

## TC-067 live re-measure after P1-2 (20 Dec 2026, 06:28:47–06:29:54 IST)

The same tool and method as above, live mode only (`--modes live --cold 3 --warm 10`), against deploy `deploy-20261220-0627`. This deploy adds the best-effort model-run lookup (P1-2) after the weather call. All 13 requests returned 200 and `no_material_benefit`. All 3 cold samples reported `cold_start: true` and all 10 warm ones `false`. Afterwards the description was empty and drift detection reported `IN_SYNC`. Times are in milliseconds.

| Kind | n | Client median / max | Server `t_total_ms` median / max | Lambda Duration median / max | Init Duration median / max | Route median / max | Weather median / max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Cold | 3 | 4810 / 5007 | 4283 / 4312 | 4286 / 4314 | 180 / 205 | 3150 / 3157 | 586 / 591 |
| Warm | 10 | 1554 / 1602 | 1238 / 1254 | 1239 / 1256 | — | 154 / 170 | 530 / 544 |

**What changed.** Route and weather times match 19 Dec. The warm server median rose from 722 to 1238 ms, and the cold one from 3825 to 4283 ms. The `request_summary` line has no field for the lookup, so its share is inferred as total minus route minus weather. That is about 0.55 s warm, against about 0.03 s for the same remainder on 19 Dec. The lookup is skipped if fewer than 3 s remain, and its 2 s timeout ends at least 1 s before the deadline.

## TC-069 baseline comparisons (informational)

`tools/evaluate_fixtures.py` on `morning_fog_v1` (synthetic, 80 km, 4 bins). The table compares the selected departure with the d0 baseline and with a "nominal-only minimum" rule (the earliest candidate with the lowest 1.0× burden). Burdens are in equivalent km.

| B | Status | Selected | Selected worst / nominal | d0 worst / nominal | Nominal-only pick | Its worst / nominal |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `no_material_benefit` | d+0 | 72.0 / 72.0 | 72.0 / 72.0 | d+0 | 72.0 / 72.0 |
| 2 | `comparison_available` | d+2 | 36.0 / 27.0 | 72.0 / 72.0 | d+2 | 36.0 / 27.0 |
| 3–6 | `comparison_available` | d+3 | 0.0 / 0.0 | 72.0 / 72.0 | d+3 | 0.0 / 0.0 |

On this fixture the worst-case rule and the nominal-only rule pick the same departure for every budget, so it does not separate the two rules. Unit test TC-027 (`tests/unit/test_selection.py`) covers an authored case where they differ.

**Archived fixture (run 19 Dec 2026, 10:33 IST, after P1-1 was reinstated).** `tools/evaluate_fixtures.py` on `archived_fog_2025_12_30`: archived ECMWF IFS model output (not observations) along an authored 191.4 km corridor, 164 min, 10 bins, ε = 3.8 equivalent km.

| B | Status | Selected | Selected worst / nominal | d0 worst / nominal | Nominal-only pick | Its worst / nominal |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `no_material_benefit` | d+0 | 178.6 / 178.6 | 178.6 / 178.6 | d+1 | 177.9 / 177.6 |
| 2 | `no_material_benefit` | d+0 | 178.6 / 178.6 | 178.6 / 178.6 | d+2 | 176.3 / 160.4 |
| 3 | `comparison_available` | d+3 | 43.1 / 16.6 | 178.6 / 178.6 | d+3 | 43.1 / 16.6 |
| 4–6 | `comparison_available` | d+4 | 0.0 / 0.0 | 178.6 / 178.6 | d+4 | 0.0 / 0.0 |

Here the two rules differ at B = 1 and B = 2:
- At B = 2, the nominal-only rule would pick d+2 because its nominal burden is 18.3 equivalent km lower.
- Its worst case (176.3) is only 2.3 below the baseline's 178.6, which is inside ε = 3.8, so the worst-case rule abstains with `BASELINE_NEAR_BEST`.

The fog lifts while the d+2 trip would still be on the road. At the 0.8× multiplier the trip finishes earlier and spends more time in the fog (worst 176.3). At 1.2× it runs later and spends less (min 122.8). The 1.0× value alone hides that spread. This is one night on one authored route; it is not a general accuracy claim.

## TC-068 off-grid 1.1× sensitivity (informational)

Each fixture candidate was re-evaluated at a 1.1× travel-time multiplier with the core's `interpolate` and `penalty`. Nothing in `src/core` changed.

| B | Selected @ 1.1× | d0 @ 1.1× | Selected still lower than d0 at 1.1×? |
| --- | --- | --- | --- |
| 1 | 72.0 (d+0) | 72.0 | equal (the baseline is selected) |
| 2 | 23.4 (d+2) | 72.0 | yes |
| 3–6 | 0.0 (d+3) | 72.0 | yes |

The selection holds at 1.1× for every budget where a later departure was chosen.

Archived fixture (`archived_fog_2025_12_30`), same method:

| B | Selected @ 1.1× | d0 @ 1.1× | Selected still lower than d0 at 1.1×? |
| --- | --- | --- | --- |
| 1–2 | 178.6 (d+0) | 178.6 | equal (the baseline is selected) |
| 3 | 16.5 (d+3) | 178.6 | yes |
| 4–6 | 0.0 (d+4) | 178.6 | yes |

## Live runs

See `live-smoke.md`. There were three single-request runs today (local and cloud at 10:02, and a cloud run for tonight's 22:00 IST window at 10:23), plus the 13 live latency samples above. All returned `no_material_benefit` with full coverage: the forecast showed no visibility below 1 km on the route. This is recorded as observed. No threshold was changed.
