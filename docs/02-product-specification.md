# 02 — Product specification

## 1. Identity

- **Name:** DrishtiRoute. *Drishti* means sight or vision.
- **Tagline:** Compare winter-fog exposure before you leave.
- **Category:** Pre-trip decision support. It is **not** navigation, fog detection, a safety system or driving advice.

## 2. Problem statement

In December and January, dense fog repeatedly reduces visibility on north-Indian highways. It usually forms overnight and clears from mid-morning, at different times in different places. People with a flexible intercity drive (Delhi → Agra, Delhi → Karnal) face a real trade-off: leave now, or wait a few hours for the fog to clear.

City forecasts and fog bulletins describe a *place* on a *day*. They don't answer the question a traveller has: *if I leave at 06:00 rather than 09:00, how much of my route will I drive while the model expects low visibility, and is waiting actually worth it?*

## 3. Target users

| Persona | Context | Need |
| --- | --- | --- |
| **Primary: flexible family traveller** | Plans a 2–5 h car trip on a winter morning and can leave anywhere from now to about 6 h later. Uses a phone or laptop **before** the trip. | A clear, honest comparison of departure times. It should also say when waiting won't help. |
| Secondary: a technically curious reviewer, such as a hackathon judge | Wants to know why the tool recommends a time. | A reproducible audit: the numbers, units, assumptions and data sources behind the pick. |

There are no accounts, no stored profiles and no location tracking. Users choose from preset corridors only.

## 4. Pain points

1. Forecasts are city-level. Fog along the route is often not where the cities are (verified example: Noida and Greater Noida at 120–220 m while Delhi was at 3.7 km on 17 Dec 2026, 07:30 IST).
2. Nobody connects the time you would reach each segment with the forecast for that segment.
3. Existing "best time to leave" apps don't cover Indian highways and are not fog-specific.
4. Travel time is uncertain, so a departure that looks good under the nominal ETA may not hold if you drive faster or slower.
5. Advice tools rarely admit that the data can't support a recommendation.

## 5. Proposed solution

For a chosen corridor, the system does the following:

1. Gets one real road route from **Amazon Location Service**.
2. Splits the route into 4–16 equal-distance segments and works out when a traveller would reach each segment's midpoint.
3. Fetches one batched **hourly visibility forecast** (ECMWF IFS HRES via Open-Meteo) for all segment midpoints.
4. For every allowed departure (now, +1 h, … up to the delay budget), and for three travel-time assumptions (0.8×, 1.0× and 1.2× the nominal duration), computes a **distance-weighted low-visibility burden** in *equivalent low-visibility km*.
5. Picks the **earliest departure whose worst-case burden is within a small tolerance of the best**. If waiting doesn't help, or the data are incomplete, it says so.
6. Shows the result as the **Fog Exposure Frontier** plus a segment strip that explains where the burden comes from.

## 6. Unique selling proposition and differentiation

**What users get:** an honest, auditable answer to "should I wait for the fog to clear?" on north-Indian corridors.

| Differentiator | Why it matters | Competitor status |
| --- | --- | --- |
| Distance-weighted visibility burden along a real route | Measures *how much* of the trip is exposed, not just whether there is fog somewhere | Competitors show weather along the route, but not a fog-specific burden metric |
| 0.8× / 1.0× / 1.2× travel-time stress band | A pick must hold if you drive faster or slower | Not found in any competitor |
| Explicit `no_material_benefit` and `insufficient_data` results | Never invents a benefit; abstains when data are missing | Not found |
| Decision audit (units, tolerance, rule, inputs) | "Why that departure?" has a reproducible answer | Not found |
| North-Indian corridors | Where winter fog matters most for this audience | US/Canada-only tools, or reactive Indian alerts |

We do **not** claim the first-ever route-weather or best-departure tool (see [01 §3](01-project-selection.md)).

## 7. Signature feature: the Fog Exposure Frontier (P0)

A single chart:

- **x-axis:** departure delay (0 … budget, in hours).
- **y-axis:** low-visibility burden in equivalent km.
- **Plotted:**
  - The nominal (1.0×) line.
  - A shaded band spanning the 0.8×–1.2× results.
  - A dashed line at *best worst-case + tolerance*.
  - The baseline marked "Leave now".
  - The selected departure highlighted with a text label.

Below the chart, a **segment strip** shows, for the chosen departure, each route segment's modelled visibility and nominal arrival time. Comparison cards show the baseline against the selection (worst-case, nominal, the wait, km below 500 m and minutes below 500 m). A one-sentence reason uses the actual numbers.

## 8. Primary user journey

1. Open the page. The persistent disclaimer reads: *"Planning aid using model forecasts. Not a safety assessment. Always follow official advisories."*
2. Choose a corridor (`Delhi → Agra`), a delay budget (0–6 h, default 4) and a start time ("Now" by default, or a later time today, within 12 h, in IST).
3. Press **Analyse live forecast**. Within about 15 s (target; to be measured) a banner shows **LIVE · Model forecast**.
4. Read the status card. It is one of three:
   - "Leaving at 09:07 (+3 h) cuts the worst-case low-visibility burden from 72.0 to 0.0 equivalent km."
   - "No material benefit from waiting within your 4 h budget."
   - "Forecast data incomplete; no recommendation."
5. Inspect the frontier and select any departure to see its segment strip.
6. Expand **How this was calculated** to see the model, retrieval time, run time, segment count, multipliers, cutoff and tolerance, plus the limitations.
7. Separately, open **Illustrative replay** to run a bundled scenario. It is labelled **REPLAY · SYNTHETIC** (or **REPLAY · ARCHIVED MODEL** for P1-1), and the app never switches to it on its own.

## 9. Expected measurable impact

The project measures and reports only what it computes:

- **Per analysis:** the change in modelled worst-case and nominal burden (equivalent km) between the baseline and the selected departure, against the wait in hours.
- **Per demo scenario:** the oracle-checked selection and the improvement (for example 72 equivalent km in `morning_fog_v1`), plus an off-grid 1.1× sensitivity check.
- **System:** measured latency (with sample counts) and calls per analysis (exactly one route call and one weather request).

It does **not** claim reduced accidents, safety improvements, forecast accuracy or real-world fog avoidance. No user study is done.

## 10. Core technical challenge

The hard part is turning a fixed road route and a coarse hourly forecast into a **defensible** departure comparison:

- Time each segment correctly across legs.
- Interpolate the forecast without extrapolating or filling gaps.
- Stress-test the timing assumptions.
- Rank by a continuous metric with a tolerance, so ties and tiny differences don't produce false advice.
- Abstain when coverage is incomplete.

All of this runs within a bounded request budget on serverless compute, with provenance carried end to end.

## 11. Feature catalogue

### P0: minimum complete product

| ID | Feature | User value | Technical implementation | Effort | Dependencies | Risk | Acceptance criteria |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F-01 | Analysis form | Simple, bounded inputs | `index.html` form; corridor allowlist from the API's known IDs; delay select 0–6; start "Now" or a time in IST within 12 h, sent as ISO with offset | 1 h | F-11 skeleton | L | Only allowlisted IDs can be sent; an invalid start is blocked client-side and rejected server-side (FR-002–004, FR-024) |
| F-02 | Live road route | A real road, not a straight line | `adapters/location.py`: boto3 `geo-routes` `calculate_routes`, Car, Simple geometry, Summary, IgnoreTrafficData; one call per analysis | 2 h | AWS account, IAM, Gate A | **H** | Normalized legs; 40–400 km; ≤ 8 h; non-Vehicle legs rejected; nothing persisted (FR-005, FR-006) |
| F-03 | Route sampling | Segment-level timing | `core/route.py`: haversine, leg-fraction mapping, N bins, midpoint ETAs | 2 h | — | M | Weights sum to the distance and durations to the duration within 1e-6 relative error; oracle offsets 600/1800/2850/3750 s (FR-007) |
| F-04 | Weather fetch | The forecast at every segment | `adapters/weather.py`: one Open-Meteo request for all midpoints, `models=ecmwf_ifs`, exact UTC window | 1.5 h | Open-Meteo availability | M | Validated list in request order; units `m`; hourly UTC; strict errors (FR-008, FR-009) |
| F-05 | Exposure optimizer | Defensible ranking | `core/timeseries.py` + `core/exposure.py`: candidates, interpolation, three-scenario burden, diagnostics, selection | 3 h | F-03 | L | All oracles in [08](08-testing-strategy.md) pass (FR-010–FR-015) |
| F-06 | Abstention and errors | No false advice | Coverage gate; error taxonomy; no automatic fallback | 1.5 h | F-04, F-05 | M | Any missing sample gives `insufficient_data` with no pick; provider errors return a coded 5xx (FR-014, FR-023) |
| F-07 | Synthetic replay | Guaranteed reproducible demo | `src/fixtures/morning_fog_v1.json` + `replay.py`; fixed clock; no network | 1 h | F-05 | L | Matches the oracle; labelled SYNTHETIC; deterministic (FR-017) |
| F-08 | Frontier chart | Signature visual | SVG in `app.js`: line, band, tolerance line, markers, labels | 3 h | F-05 response | M | Shows all allowed departures; the selection can be reproduced from the numbers on screen (FR-018) |
| F-09 | Candidate picker, strip and cards | Explains *where* and *why* | Keyboard buttons → SVG strip + table; baseline vs selected cards | 2.5 h | F-08 | M | Every segment shows km range, visibility and ETA; a table alternative exists (FR-019, FR-020) |
| F-10 | Provenance, limitations, attribution | Trust and compliance | Panels driven by the `provenance` and `warnings` fields; attribution footer | 1 h | F-04 | L | Shows the model, retrieval time, run time (or "unavailable"), segment count, multipliers, cutoff and tolerance; attributions are visible (FR-021, FR-022, FR-025) |
| F-11 | Cloud deployment | Genuine AWS, signed-out access | SAM: one Lambda + HTTP API, least-privilege IAM, throttles, 7-day logs, kill switch | 2 h | AWS CLI/SAM, account | M | A signed-out browser can run replay and live (or gets a truthful error) (FR-001, FR-026, FR-027) |

### P1: differentiation, only after the P0 freeze, in this order

**Status (19 Dec 2026):**
- **P1-1:** shipped after the freeze, at the owner's request ([evidence](evidence/archived-replay.md)).
- **P1-2 and P1-3:** dropped under cut rule 1 on 19 Dec, then reinstated by the owner on 20 Dec and shipped in deploy `deploy-20261220-0627` ([evidence](evidence/live-smoke.md#p1-2-and-p1-3-20-dec-2026)). The run-time lookup adds about 0.5 s to a warm live request ([latency](evidence/evaluation.md#tc-067-live-re-measure-after-p1-2-20-dec-2026-062847062954-ist)).
- **P1-4:** dropped. A minimal `tools/measure_latency.py` was still written, because T-80's latency evidence needs it. It parses `request_summary` and `REPORT` log lines directly; no saved Logs Insights queries.

| ID | Feature | User value | Implementation | Effort | Dependencies | Risk | Acceptance |
| --- | --- | --- | --- | --- | --- | --- | --- |
| P1-1 | Archived fog-night replay | Shows real model fog behaviour when the live forecast is clear | `tools/capture_archived_fixture.py` runs once against the Open-Meteo Historical Forecast API for 30 Dec 2025, 00:00–12:00 UTC, along an **authored** approximate corridor (about 191 km, 10 segments); output is a static fixture `archived_fog_2025_12_30` | 1.5 h | F-07 | L | Labelled ARCHIVED MODEL · not observations; CC BY 4.0 attribution; deterministic (FR-028) |
| P1-2 | Model run time | Freshness you can verify | Best-effort `GET /data/ecmwf_ifs/static/meta.json`, 2 s timeout, null on failure | 0.5 h | F-04 | L | Shows "Model run: 17 Dec 18:00 UTC", or "run time unavailable"; never blocks the analysis (FR-029) |
| P1-3 | Second corridor | Shows generality | Enable `delhi_karnal` in `corridors.json` after a live smoke test | 0.5 h | F-02 | L | Live smoke test passes (FR-030) |
| P1-4 | Measured latency evidence | Honest performance claims | `tools/measure_latency.py` + a CloudWatch Logs Insights query over `request_summary` lines | 1 h | F-11 | L | Report gives n, median and max for cold and warm; no extrapolated claims (FR-031) |

### P2: optional, not for this submission unless re-approved after the freeze

Free-text geocoding, a basemap, caching across invocations, comparing several weather models, exporting results.

### P3: out of scope, future only

Traffic-dependent timing, alternative-route optimization, fleet dispatch, road-weather observations, mobile apps, notifications, production operations and SLAs.

## 12. Minimum complete product

All of P0, F-01 to F-11, deployed and reachable from a signed-out browser:

- **Live mode** on `delhi_agra`, or a truthful, coded provider error.
- **Replay mode** on `morning_fog_v1`.
- The signature frontier and segment strip, with provenance.
- A passing test suite.
- A README with the limitations, attributions and AI-tool disclosure.

## 13. Scope boundaries

**Forbidden in this build:**

- Runtime AI of any kind: Bedrock, LLMs, agents, RAG, chat, model training.
- Auth and user accounts, location tracking, SMS or notifications.
- Turn-by-turn navigation, or anything for use *while* driving.
- IMD scraping, paid datasets.
- Databases, application S3 storage, CloudFront, Maps API keys.
- Microservices, container orchestration, CI/CD beyond running tests locally.
- Storing or committing any Amazon Location output.

**Wording rules:**

- Never label a departure "safe" or "unsafe".
- Never state crash risk or accident probabilities.
- Call it "low visibility" (model visibility includes haze and smog), not "fog detected".

## 14. Cut order if behind schedule

1. Drop P1-3 (second corridor).
2. Drop P1-4 (latency evidence beyond a basic measurement).
3. Drop P1-2 (run time).
4. Drop P1-1 (archived replay).
5. Reduce chart polish (keep the line, band, markers and labels; drop animation and styling extras).

**Never cut:** input and data validation, source labels, the stress test, abstention, signed-out verification, tests for the selection rule, or the submission buffer.
