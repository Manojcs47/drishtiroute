# Live smoke and coverage evidence (T-60)

Only real, measured results are recorded here, with dates and sample sizes. Only aggregates are recorded; no provider response was stored.

## TC-066 live smoke (19 Dec 2026, 10:02 IST)

Command: `DRISHTIROUTE_URL=<deployed URL> AWS_PROFILE=drishtiroute-dev pytest -m live -s tests/live`. 3 passed. Each live response also passed the full docs/05 schema validator (`tests/api_schema.py`).

| Run | n | Status | Selected / reason | Route | Bins | Worst case per candidate (eq-km) | Min visibility per candidate (m) | Elapsed (client) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Local handler, real providers | 1 | `no_material_benefit` | `d+0` / `BASELINE_NEAR_BEST` | 212.7 km, 2.71 h | 11 | 0, 0, 0, 0, 0 | 6654, 7215, 7255, 7260, 7180 | 2.20 s (route 1025 ms, weather 1174 ms) |
| Deployed URL, live | 1 | `no_material_benefit` | `d+0` / `BASELINE_NEAR_BEST` | 212.7 km, 2.71 h | 11 | 0, 0, 0, 0, 0 | 6655, 7216, 7256, 7260, 7180 | 4.07 s |
| Deployed URL, replay | 1 | `comparison_available` | `d+3` | synthetic | 4 | — | — | 0.32 s |

Both live runs had full coverage (every candidate rankable), a maximum grid offset of 5.0 km, and the warnings `ADVISORY_ONLY`, `APPROXIMATE_TIMING`, `COARSE_GRID`, `HAZE_NOT_FOG` and `RUN_TIME_UNAVAILABLE`.

**Observed outcome.** The forecast along Delhi → Agra was clear: the lowest modelled visibility on any candidate was about 6.7 km, far above the 1000 m cutoff. So every burden is 0 and the tool correctly abstains (`no_material_benefit`). This matches Gate B. The forecast was flat in that sense, which is a valid outcome and is recorded as observed (docs/07 T-60 fallback). Nothing was tuned.

The local and cloud minimum visibilities differ slightly (6654 vs 6655 m) because the two requests started at slightly different times, which shifts the interpolated ETAs.

### Run 2: tonight's window (19 Dec 2026, 10:23:44 IST, n = 1, deployed URL)

Request: live, `delhi_agra`, `max_delay_hours` 6, `planned_start_utc` `2026-12-19T22:00:00+05:30`. This covers departures from 22:00 to 04:00 IST, when winter fog usually forms.

- Weather `ecmwf_ifs`, retrieved 2026-12-19T04:53:49Z. The model run time was unavailable (P1-2 dropped).
- Route 212.7 km, 2.71 h, 11 bins, maximum grid offset 5.0 km.
- All 7 candidates had full coverage (1.0), worst case 0.0 and nominal 0.0.
- Minimum visibility per candidate: 5150, 4520, 4457, 4440, 4173, 3600 and 3600 m. The values vary (10–11 distinct bin values per candidate), but none is below 1000 m.
- Result: `no_material_benefit`, `d+0`, `BASELINE_NEAR_BEST`, tolerance 4.255 eq-km.

Together with Gate B (08:22) and run 1 (10:02), the ECMWF IFS forecast available on the morning of 19 Dec shows no sub-1 km visibility on this route through about 07:00 IST on 20 Dec. Live demos made today should therefore be expected to show the abstention path, not a later-departure suggestion.

## TC-044 schema (default suite)

`tests/contract/test_api_schema.py`: 40 tests. The validator in `tests/api_schema.py` checks types, enums, nullability, ISO Z times, at most 3 decimals, burden `min ≤ nominal ≤ max` consistency, contiguous bins, and the live and replay provenance and warning rules. It runs on:

- replay with every delay budget 0–6;
- live with clear, fog-clearing, one-gap and large-grid-offset weather (delays 0, 4 and 6);
- live with route notices;
- every documented error code (envelope, HTTP status, retryable, field).

Eight deliberately broken responses are rejected, which confirms the validator is not vacuous.

## TC-078 coverage (19 Dec 2026)

`pytest --cov` on the default suite: 1011 passed, 3 live tests deselected.

| Scope | Line coverage |
| --- | --- |
| `src/core` (requirement ≥ 90%) | **99%** (266 statements, 3 missed: `route.py` 56, 171, 173) |
| All of `src` (for information) | 97% (1067 statements, 34 missed) |

## TC-080

Covered by `tests/unit/test_validation.py::test_tc080_ist_offset_across_midnight_equals_z` and `tests/integration/test_handler.py::test_live_planned_start_sets_baseline`: `2026-12-19T00:15:00+05:30` and its `Z` equivalent give the same baseline `2026-12-18T18:45:00Z`. The UI check across the IST date change is manual and still open.
