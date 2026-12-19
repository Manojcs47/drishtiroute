# Archived fog-night replay evidence (P1-1 / T-70: TC-070)

P1-1 was dropped on 19 Dec 2026 under cut rule 1. On the same day, after the `p0-freeze` tag and T-80, the owner reinstated it. These results are measured; they are not estimates.

## Capture (19 Dec 2026)

- **Tool:** `tools/capture_archived_fixture.py`. It is dev-only and is not deployed.
- **Route:** one authored leg through approximate town centres (docs/04 §8.3), with Delhi and Agra as the endpoints.
  - Distance: 191,431 m, the polyline's haversine length.
  - Duration: 9,845 s at an assumed 70 km/h.
  - The route sampler gave 10 bins.
  - No Amazon Location call was made, and no Amazon Location output is in the fixture.
- **Requests:** two `GET` requests in total to `historical-forecast-api.open-meteo.com/v1/forecast`, each with `models=ecmwf_ifs`, `start_hour=2025-12-30T00:00`, `end_hour=2025-12-30T12:00` and `timezone=GMT`:
  - one `--dry-run` at 10:25:54 IST, which wrote nothing;
  - one capture, recorded in the fixture as `retrieved_utc` `2026-12-19T04:56:01Z` (10:26:01 IST).
- **Result:**
  - 13 hourly values for each of the 10 bins, with none missing.
  - Model grid points are 0.8–4.7 km from the segment midpoints. This is recorded in the fixture notes; replay responses carry no per-bin grid offset.
- **Labels:**
  - The fixture's label, description and notes say "archived model output — not observations".
  - The description calls the data stitched short-lead forecasts and says the route is authored.
  - The attribution is Open-Meteo (CC BY 4.0), with a link to the licence.

Model visibility in metres (rounded), bins 0 (Delhi end) to 9 (Agra end):

| UTC | b0 | b1 | b2 | b3 | b4 | b5 | b6 | b7 | b8 | b9 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 00:00 | 80 | 80 | 80 | 80 | 80 | 60 | 40 | 60 | 60 | 60 |
| 03:00 | 100 | 80 | 120 | 60 | 80 | 60 | 60 | 60 | 60 | 60 |
| 04:00 | 7060 | 140 | 80 | 80 | 80 | 80 | 60 | 60 | 60 | 60 |
| 05:00 | 13660 | 10960 | 9460 | 9160 | 4040 | 8660 | 100 | 60 | 80 | 100 |
| 06:00 | 14540 | 13580 | 11840 | 10420 | 10200 | 9880 | 9660 | 8240 | 7700 | 7820 |

In the model, visibility is below 150 m on the whole route until 03:00 UTC (08:30 IST). It clears from the Delhi end between 04:00 and 06:00 UTC. All hours are in the fixture.

## TC-070 (19 Dec 2026, run at 10:33 IST)

`tests/integration/test_archived_replay.py` has 10 tests and all pass:
- **Reference agreement (B = 0…6).**
  - The test has its own brute-force evaluator, written from the docs/04 §5 pseudocode. It reads the fixture JSON directly and imports nothing from `src/core` or `src/replay.py`.
  - The API matches it to the 3-decimal rounding for:
    - status, selection, ε, W_min and improvement;
    - every candidate's nominal, min, max and per-multiplier burden;
    - the below-500 m and below-200 m distances, minutes below 500 m and minimum visibility;
    - every bin's nominal visibility.
  - Each response also passes `validate_success` from `tests/api_schema.py`.
- **Labels and provenance:**
  - `data_kind=archived_model`;
  - `weather_model=ecmwf_ifs`;
  - `route.source=synthetic` (authored);
  - the attribution includes Open-Meteo and CC BY 4.0;
  - warnings include `ARCHIVED_DATA`, `COARSE_GRID` and `HAZE_NOT_FOG`, but not `SYNTHETIC_DATA`.
- **Determinism:** two runs with different clocks give identical bodies, apart from `request_id` and `generated_utc`.
- **Wording:** the fixture contains no "safe", "risk" or "fog detected".

Full suite: `pytest -m "not live"` gave 1021 passed, exit 0; `ruff check src tests tools` passed.

Outcomes through the API:

| B | Status | Selected | Reason |
| --- | --- | --- | --- |
| 0 | `no_material_benefit` | d+0 | `ZERO_DELAY_BUDGET` |
| 1–2 | `no_material_benefit` | d+0 | `BASELINE_NEAR_BEST` |
| 3 | `comparison_available` | d+3 | worst 178.6 → 43.1 equivalent km |
| 4–6 | `comparison_available` | d+4 | worst 178.6 → 0.0 equivalent km |

`evaluation.md` has the TC-068 and TC-069 tables for this fixture. They show the case where the worst-case rule and the nominal-only rule disagree.

## UI (headless Chrome, local dev server, 19 Dec 2026)

`tools/check_ui.mjs` now also runs the archived scenario.
- **Banner:** "REPLAY · ARCHIVED MODEL — Archived model output — not observations (fog night, 30 Dec 2025)".
- **Frontier:** 5 markers, the band and the selected ring.
- **Cards:** baseline 178.6 eq-km and +4 h at 0.0.
- **Attribution:** both links render.
- **Warnings:** all five render, including the archived-data text.

The first run found three misleading provenance lines for archived data:
- "Weather: Fixture values (no weather model)";
- a capture time labelled "Weather fetched" with no date;
- "no model grid".

`app.js` now shows instead:
- "Archived model output (ecmwf_ifs) from the Open-Meteo Historical Forecast API; not observations";
- "Weather captured: 10:26 IST, 19 Dec 2026";
- a pointer to the grid distances in the scenario notes.

The synthetic replay text is unchanged. The live failure states (429, 503, offline, after-replay, hang) give the same titles as at T-61.

After the `app.js` change:
- `tools/check_csp.mjs` at 1280 and 360 px reported no CSP violations in normal use.
- `tools/check_a11y.mjs` in light and dark at 1280 and 360 px reported 0 contrast failures and 0 unnamed controls.

## Cloud (19 Dec 2026, deployed 10:34:31 IST, checked 10:34:38 IST)

- **Deploy:** `sam build && sam deploy` updated only `ApiFunction`. The tag is `deploy-20261219-1034` (on `0b1940a`).
- **Archived replay on the cloud URL, one request each:**
  - B = 4 gave `comparison_available` with d+4 selected.
  - B = 2 gave `no_material_benefit` with d+0.
  - Both pass `validate_success`, carry `data_kind=archived_model`, `weather_retrieved_utc` `2026-12-19T04:56:01Z` and the `ARCHIVED_DATA` warning, and their worst-case burdens equal the TC-070 reference evaluator's (B = 4: 178.622, 177.905, 176.284, 43.131, 0.0).
- **Other checks:**
  - `morning_fog_v1` replay: 200.
  - The look-alike `archived_fog_2025_12_31`: 400 `BAD_INPUT` on `field=scenario_id`.
  - `GET /` serves the new scenario option.
  - `GET /static/app.js` serves the archived provenance text.
