# TASKS — DrishtiRoute execution checklist

Full task cards are in [docs/07-implementation-roadmap.md §9](docs/07-implementation-roadmap.md). Test IDs are defined in [docs/08-testing-strategy.md](docs/08-testing-strategy.md).

**Status keys:** `[ ]` todo · `[~]` in progress · `[x]` done · `[-]` dropped (with reason).

**Hard rules:**

- P1 starts only after the `p0-freeze` tag.
- No feature work after Sun 11:30 IST.
- Internal stop: Sun 20 Dec, 20:00 IST.

**Revised schedule (19 Dec 2026, start slipped to Sat 06:35 IST).** The milestone headings below keep their original windows; this table supersedes them.

| Window (IST) | Work |
| --- | --- |
| Sat 07:00–09:00 | M0 gates (owner sorts out AWS in parallel) and the start of M1 |
| Sat 09:00–12:30 | M1 core and oracle tests |
| Sat 13:00–16:00 | M2 backend |
| Sat 16:30–19:00 | M3 vertical slice and deploy (early MVP gate) |
| Sat 19:30–23:30 | M4 Fog Exposure Frontier |
| Sun 07:30–12:30 | M5 hardening, M6 validation, tag `p0-freeze` |
| Sun 12:30–14:30 | Evidence (T-80), repo audit (T-82), README (T-81) |
| Sun 14:30–18:00 | Video, write-up, submission (T-83, T-84) |
| Sun 18:00–20:00 | Buffer only |

Under this schedule the "no feature work" cut-off moves to Sun 12:30 IST.

## M0: dependency gates (Fri 11:30–13:45 IST)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [~] | T-00 | Admin (owner): student verification, deadline instant, AWS plan/credits, root MFA, dev identity, US$5 budget | 0.25–0.5 h | — | Every item answered or escalated; TC-079 |
| [x] | T-01 | `git init -b main`, skeleton, `.gitignore`, LICENSE, first commit (docs, CLAUDE.md, TASKS.md), private GitHub remote | 0.25 h | — | First commit is after 17 Dec 08:00 IST |
| [x] | T-02 | AWS CLI v2 (user-local), SAM CLI (pipx), uv venv on 3.14, pinned boto3/botocore | 0.5 h | T-01 | `geo-routes` available → True; TC-076 |
| [x] | T-03 | **Gate A:** `tools/probe_route.py` (summary only, nothing saved) | 0.5–1 h | T-02, T-00 | Gate A row passes, or fallback triggered |
| [x] | T-04 | **Gate B:** `tools/probe_weather.py` along the probe route | 0.25 h | T-03 | `data_valid` / `useful_variation_observed` recorded |
| [x] | T-05 | **Gate C:** hello SAM deploy; signed-out URL; `get-account-settings` | 0.5–0.75 h | T-02 | Gate C row passes, or fallback triggered |

## M1: core mechanism (Fri 14:15–17:45)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [x] | T-10 | `core/models.py`, `core/route.py`: haversine, `normalize_route` | 0.5 h | T-01 | TC-001–004 |
| [x] | T-11 | `core/route.py`: `bin_count`, `sample_route` | 1 h | T-10 | TC-005–009 |
| [x] | T-12 | `core/timeseries.py`: `HourlySeries`, `interpolate` | 0.5 h | T-01 | TC-010–015 |
| [x] | T-13 | `core/exposure.py`: candidates, burden, diagnostics, coverage | 0.75 h | T-11, T-12 | TC-016–022, TC-031, TC-077 |
| [x] | T-14 | `core/exposure.py`: `select`, `analyse` | 0.25 h | T-13 | TC-019, TC-023–030 |
| [x] | T-15 | `fixtures/morning_fog_v1.json`, `replay.py`, oracle tests | 0.5 h | T-11, T-14 | TC-020, 021, 023–026, 054 |

## M2: backend (Fri 18:30–21:30)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [x] | T-20 | `adapters/location.py` + Stubber contract tests (authored payloads) | 0.75 h | T-03, T-10 | TC-032–035 |
| [x] | T-21 | `adapters/weather.py` + contract tests | 0.75 h | T-04, T-12 | TC-036–041 |
| [x] | T-22 | `handler.py`, `validation.py`, `config.py`, `errors.py`, `corridors.json`, `request_summary` logging | 1 h | T-14, T-20, T-21 | TC-042–051, TC-080 |
| [x] | T-23 | Replay wiring through the handler (network blocked) | 0.25 h | T-15, T-22 | TC-052, TC-053 |
| [x] | T-24 | `tools/dev_server.py`; local end-to-end for replay and live | 0.25 h | T-22 | Browser check |

## M3: vertical slice (Fri 22:00–00:30)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [x] | T-30 | `web/index.html`, `app.css`, `app.js`: form, replay panel, status, cards, table, state machine | 1.25 h | T-24 | TC-057, TC-058 (partial) |
| [x] | T-31 | `template.yaml`, `samconfig.toml`; deploy; verify; tag (owner's signed-out browser check passed 19 Dec) | 1.25 h | T-05, T-30 | **Early MVP gate:** TC-061, TC-063 |

## M4: signature feature (Sat 08:30–12:30)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [x] | T-40 | Fog Exposure Frontier SVG + table (**load the `dataviz` skill first**) | 2 h | T-30 | TC-055 |
| [x] | T-41 | Candidate picker, segment strip, segment table | 1.5 h | T-40 | TC-056 |
| [x] | T-42 | Provenance, limitations and attribution panels | 0.5 h | T-30 | TC-060 |

## M5: hardening (Sat 13:30–17:00)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [x] | T-50 | Timeouts, retries, error mapping, failure-injection tests | 1 h | T-22 | TC-035, 040, 047, 049, 050 |
| [x] | T-51 | Security headers, CSP check, input fuzzing, XSS sink grep | 0.75 h | T-22, T-30 | TC-042, 043, 075 |
| [x] | T-52 | Cloud controls: throttles (429), IAM read-back, 7-day logs, kill switch, budget | 0.75 h | T-31 | TC-062–065, 079 |
| [x] | T-53 | Accessibility and 360 px pass | 1 h | T-41, T-42 | TC-056, 059 |

## M6: validation and freeze (Sat 17:30–20:00)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [x] | T-60 | API structure tests, live smoke (local + cloud), coverage ≥ 90% for core | 1.75 h | M5 | TC-044–046, 066, 078, 080 |
| [x] | T-61 | P0 freeze checklist; signed-out check; tag `p0-freeze`; deploy | 0.75 h | T-60 | All P0 TCs green |

## M7: P1, strict order, hard stop Sat 23:30

**Dropped on 19 Dec 2026** under cut rule 1 (docs/07 §11): the Friday-night MVP gate was missed because work started Saturday 06:35 IST. **P1-1 (T-70) reinstated by the owner on 19 Dec, after `p0-freeze` and T-80.** **P1-2 (T-71) and P1-3 (T-72) reinstated by the owner on Sun 20 Dec, about 06:22 IST**, in P1 order, before the 12:30 feature cut-off; T-73 stays dropped.

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [x] | T-70 | P1-1 archived fog-night replay (capture tool + fixture + labels) | 1.5 h | T-61 | TC-070 (drop if not green by 22:15) |
| [x] | T-71 | P1-2 model run time from metadata (best-effort) | 0.5 h | T-61 | TC-071 |
| [x] | T-72 | P1-3 enable `delhi_karnal` after a live smoke pass | 0.25 h | T-61 | TC-072 |
| [-] | T-73 | P1-4 `tools/measure_latency.py` + saved Logs Insights queries | 0.5 h | T-61 | TC-067, 073 |

## M8 and submission (Sun)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [x] | T-80 | Evidence: live smoke records, 3 cold + 10 warm latency, baseline comparisons, 1.1× sensitivity | 1.25 h | T-61 | TC-066–069 in `docs/evidence/` |
| [x] | T-82 | Repo audit (secrets, AWS data, pins). Re-run the grep after T-81, then make the repo public. | 0.5 h | T-80 | TC-074, 076 |
| [x] | T-81 | README (measured results with n, limitations, costs, attributions, AI-tool disclosure), THIRD_PARTY_NOTICES, docs updates | 2.5 h | T-80 | Docs match the behaviour |
| [~] | T-83 | Video ≤ 3 min showing AWS (owner) and the write-up (owner) | 3 h | T-81 | Unlisted/public, checked signed-out |
| [ ] | T-84 | Submit the form; check every link signed-out; keep the confirmation | 1 h | T-83 | **Submitted before Sun 20:00 IST** |

## Decisions log

| Date / time (IST) | Decision | Reference |
| --- | --- | --- |
| 18 Dec, 09:50 | Weather model `ecmwf_ifs` replaces `gfs_seamless` (GFS flat at 24,140 m; never below 1 km in the 2025–26 archive) | docs/01 §4, C1 |
| 18 Dec, 09:50 | Archived real-model replay added as P1-1; model run time as P1-2 | C9, C10 |
| 18 Dec, 10:30 | Plan approved; planning docs written; no code until instructed | — |
| 19 Dec, 06:43 | Start slipped to Sat 06:35 IST: schedule rebased (table above); all P1 (T-70…T-73) dropped under cut rule 1; "no feature work" moves to Sun 12:30 | docs/07 §1, §11 |
| 19 Dec, 06:43 | LICENSE is MIT; `RESEARCH.md` stays local and is git-ignored (owner decision) | T-01 |
| 19 Dec, 06:43 | Algorithm constants (`CUTOFF_M`, `MULTIPLIERS`, `MAX_DELAY_H`, `ALGORITHM_VERSION`) and route limits live in `src/core/` so the core never imports `config.py` (which reads the environment); `config.py` will re-export them. `HourlySeries` is defined in `core/timeseries.py` and re-exported from `core/models.py`. | docs/04 §3, CLAUDE.md "core is pure" |
| 19 Dec, 06:43 | Core validation is strict: `HourlySeries.from_samples` rejects negative, NaN and non-numeric values; the weather adapter must map negatives to missing (null) before building a series (TC-041) | docs/04 §5.3, docs/08 TC-041 |
| 19 Dec, 06:59 | Build on the AWS **Free account plan** (owner). AWS docs list Amazon Location, Lambda, API Gateway, CloudFormation, CloudWatch Logs, Budgets and IAM as Free Tier supported; Gate A is still the real test. No plan upgrade without the owner's say-so. | docs/06 §4.1 |
| 19 Dec, 07:10 | T-22 module layout: `runtime.py` (deadline, per-request counters), `response.py` (envelopes, warnings, 3-decimal rounding), `corridors.py` (loader for `corridors.json`, which holds only `delhi_agra` because P1-3 is dropped) and `adapters/types.py` (`RouteFetch`). The handler takes injected providers; the live route provider lazy-imports `adapters/location.py`, which arrives with T-20 after Gate A. `src/web/*` are placeholders until T-30. | docs/04 §3, §7 |
| 19 Dec, 07:10 | Logging is tighter than docs/04 said: the Open-Meteo 4xx reason text is not logged, and unexpected exceptions log only the type and frame locations (no message, no source lines). Either could echo coordinates. docs/04 §6.2 and §7.4 updated. | CLAUDE.md security rules, FR-027 |
| 19 Dec, 07:10 | The baseline is whole seconds: a live run uses floor(now), and `planned_start_utc` is truncated. A `WEATHER_MODEL` other than `ecmwf_ifs` raises a config error (500 `INTERNAL`) instead of falling back silently. GET requests log `status: "static"`. | FR-004, FR-027 |
| 19 Dec, 07:10 | Open-Meteo `NaN`/`Infinity` literals and negative values become missing samples, so the result is `insufficient_data`, not a schema error (TC-041). | docs/04 §6.2 |
| 19 Dec, 07:29 | UI "Later" start time rolls over to the next IST day when the chosen HH:MM has already passed, then must be within 12 h; this is what lets a user plan tonight for tomorrow's 06:00 (TC-080). The replay uses the same delay-budget select as the live form. | docs/04 §9.1, §9.5 |
| 19 Dec, 07:41 | Frontier chart details: the y maximum also covers the tolerance line so it stays visible when every burden is 0; the tolerance-line label sits at the end away from the selected point and shortens to "Tolerance: X" when space is tight (the legend keeps the full name); its legend entry is hidden when nothing is rankable. Segment-strip values are drawn only where they fit; the segment table, open by default, always has every value. On narrow charts the baseline tick reads "Now". | docs/04 §9.3, §9.4; dataviz skill |
| 19 Dec, 08:20 | Gate A passed after a change: the Delhi→Agra duration check was widened from 3–5 h to 2–5 h **after** the first run returned 2.71 h (212.7 km, `PricingBucket` Core). The route is requested with `IgnoreTrafficData`, so this is a free-flow time; 2.71 h only fits seconds, so AC-04 holds. Owner approved. The first run is kept on record as FAIL. No algorithm constant changed. README limitation: the free-flow time is optimistic. | docs/04 §6.1, docs/06 §6, docs/evidence/gates.md |
| 19 Dec, 08:48 | T-20 location adapter: botocore's `total_max_attempts` counts the first attempt (checked in a contract test with a `before-send` hook: 1 → one send, 2 → two), so the client makes no automatic retries and the adapter's one manual retry is the only one. A non-`Vehicle` leg raises `UNSUPPORTED_ROUTE` in the adapter itself, because ferry and pedestrian legs carry other detail blocks; the core check stays as a second line. Leg distances must sum to within 1% of `Routes[0].Summary.Distance`, else `UPSTREAM_SCHEMA`. Notice codes are collected from the route and its legs. One client per region is cached per execution environment. | docs/04 §5.1, §6.1 |
| 19 Dec, 08:57 | T-31: the template sets no `ROUTES_REGION` variable. `config.py` already reads the routes region from `AWS_REGION`, which Lambda sets to the deploy region, so the extra variable would never be read. SAM accepted `ThrottlingRateLimit` in `RouteSettings`, so the `update-stage` fallback is not needed. | docs/06 §2.1, §2.2 |
| 19 Dec, 09:05 | T-50 timing bound: a route retry starts only with ≥ 8 s left, and one attempt lasts at most connect 3 s + read 6 s, so the worst route path can overrun the 18 s deadline by at most 1 s, which meets the "deadline + 1 s" acceptance with no slack. Weather attempts use min(5 s, remaining − 1 s) and never overrun. Both bounds are now pinned by tests (`tests/integration/test_failures.py`), and the scenarios run the real adapters on a simulated clock. No timeout values changed. | docs/04 §6.1, §6.2; docs/07 T-50 |
| 19 Dec, 10:07 | **P0 freeze.** Every P0 test case is mapped to a passing test or dated evidence in `docs/evidence/p0-freeze.md`. The manual UI checklists (TC-055, 057, 058, 060 and the TC-080 UI part) were run in headless Chrome with `tools/check_ui.mjs`, using authored stub responses and forced errors, so no provider was called. TC-061 was the owner's signed-out browser check. Tag `p0-freeze`. From here on only blockers are fixed; P1 stays dropped, and the next work is T-80, T-82 and T-81. | docs/07 §12, T-61 |
| 19 Dec, 10:24 | T-80: TC-067 names `tools/measure_latency.py`, which was part of the dropped P1-4. A minimal version was written because T-80 itself needs the measurement; the saved Logs Insights queries from P1-4 stay dropped. Cold starts are forced by changing the function description, which is cleared afterwards; drift detection then reported `IN_SYNC`. Latency, the fixture comparisons and three live runs are in `docs/evidence/evaluation.md` and `live-smoke.md`. Every live run today was `no_material_benefit` (forecast clear on the route). | docs/07 T-80, T-73 |
| 19 Dec, 10:33 | P1-1 (T-70) reinstated by the owner after the freeze, in P1 order. One Historical Forecast API capture (10:26 IST) wrote `archived_fog_2025_12_30`; it is allowlisted, emits `ARCHIVED_DATA`, and the provenance panel names the archived model and capture date instead of "fixture values". TC-070 green. No threshold, ε or multiplier changed. T-71…T-73 stay dropped. | docs/04 §8.3, docs/evidence/archived-replay.md |
| 19 Dec, 11:24 | T-82 pass 1: the rounded Amazon Location summary figures in the evidence docs (212.7 km, 2.71 h, 2260 vertices; no geometry or coordinates) stay (owner). The institute email on existing commits and the 11 early trailers stay because history is not rewritten. | docs/evidence/repo-audit.md, docs/06 §2 |
| 19 Dec, 11:27 | T-81: README rewritten for judges and the public (all figures from `docs/evidence/`, sample sizes stated; coverage re-measured at 11:25: core 99%, src 97%, 1021 tests); `THIRD_PARTY_NOTICES.md` generated from the 19 Dec bundle's package metadata, with Apache NOTICE files reproduced; docs/02 P1 status added and the P1-1 capture window corrected to 30 Dec 00:00–12:00 UTC. | README.md, docs/02 §11 |
| 20 Dec, ~06:22 | P1-2 (T-71) and P1-3 (T-72) reinstated by the owner, in P1 order, with a deploy. Each is dropped again if it is not green and deployed by 09:30 IST; feature work still stops at 12:30. T-73 stays dropped. | docs/07 T-71, T-72 |
| 20 Dec, 06:27 | T-71: the run-time lookup runs after the weather call and only if ≥ 3 s remain (docs/04 §7.3), so its 2 s timeout ends ≥ 1 s before the deadline. It returns epoch seconds (docs/04 §3 signature corrected), treats values outside 2000–2100 as missing, and never raises; the handler also guards injected providers. It is not counted in `weather_calls`, and no log field was added, so the 19 Dec log schema is unchanged. The UI shows the run in IST with "latest available run when fetched", and "Not applicable (replay)" for replays. | docs/04 §6.3, FR-029, TC-071 |
| 20 Dec, 06:27 | T-72: `delhi_karnal` passed its local live smoke at 06:23 before it was committed (140.4 km, 1.98 h, 8 bins, full coverage). A test now keeps the UI route list equal to `corridors.json`. Deployed and verified as `deploy-20261220-0627`; cloud live passed for both corridors. | FR-030, TC-072, docs/evidence/live-smoke.md |
| 20 Dec, 06:30 | Live latency re-measured after P1-2 (n = 3 cold, 10 warm): warm server median 1238 ms against 722 ms on 19 Dec. The lookup costs about 0.5 s per live request. Accepted: still far inside the 18 s deadline. The README now shows the 20 Dec live figures. | docs/evidence/evaluation.md |
| 20 Dec, 06:45 | UI redesign at the owner's request, before the 12:30 cut-off: a single dark "instrument panel" theme (CSS and static HTML only; no `app.js`, API or algorithm change; all IDs kept). Chart tokens keep the validated dark ramp, on surfaces of the same luminance. The hero copy states only checked facts. "Nothing is stored" was dropped, because `request_summary` logs are kept for 7 days. Accessibility, UI and CSP checks were re-run and passed. | docs/evidence/accessibility.md |
| 20 Dec, 06:56–07:00 | Redesign deployed and verified (`deploy-20261220-0656`): the served page, CSS and JS are byte-identical to the audited files, and cloud replay and live pass. A small CSS follow-up (wrapped replay banner, picker font) was re-checked for accessibility and with the UI checklist, then deployed as `deploy-20261220-0700`. | docs/evidence/accessibility.md |
| 20 Dec, 07:00 | Non-feature submission support: README screenshots from replay runs only (no Amazon Location output; captions state the data source); `docs/submission/video-script.md` (T-83 shot list, 2:45) and `docs/submission/write-up.md` (T-84 draft). Every figure in them comes from `docs/evidence/`. The budget still showed US$0.00, last refreshed 19 Dec 08:15, so the README spend line is unchanged. | T-83, T-84 |
| 20 Dec, 07:24 | T-82 pass 3, after the owner made the repo public: clean except for one finding. The first 18 commits were rewritten with `git filter-branch` on 19 Dec at 07:49 IST and force-pushed at 07:51. The rewrite was message-only: the trailers were removed from 11 commits, and code, authors and dates are unchanged. This corrects the 19 Dec 11:24 entry, which said the trailers stay because history is not rewritten. The originals remain viewable by commit ID. Owner decision: the README disclosure states it plainly; history is not touched again. | docs/evidence/repo-audit.md |
| 20 Dec, 07:49 | T-83: a 2:26 captioned demo video was rendered outside the repo (`~/drishtiroute-video/`, 1080p30, silent track with burned-in captions and an `.srt`). The app scenes are a screen recording of the deployed URL: archived replay at 4 h and 2 h, the segment strip, and a live Delhi → Karnal run (one real request, "No material benefit from waiting"). AWS is shown with real CLI output captured at 07:39 with the account ID masked, not the console. No TTS was available, so a voice-over is optional (owner). Upload and the write-up remain. | docs/submission/video-script.md |
| 20 Dec, 08:11 | T-83: the demo video was re-rendered with a synthetic voice-over (Piper TTS, en_GB "cori" voice, public-domain LibriVox training data), generated locally; no script text left the machine. It is now 2:57 (177.1 s), with captions matching the narration. Where a line outlasts its on-screen action, the frame is held still (8.5 s in total); recorded motion is never sped up. The README AI disclosure now states that the narration is synthetic, and `docs/submission/video-script.md` documents the video as rendered. Upload remains (owner). | README, docs/submission/video-script.md |
| 20 Dec, 09:25 | T-83: the owner uploaded the narrated video to YouTube: <https://youtu.be/YtnniIvUpmo>. YouTube's public oEmbed endpoint returned 200 with no sign-in, so the link is reachable signed-out. The link was added to the README and the write-up draft. The owner's review of the write-up remains before T-84. | README, docs/submission/write-up.md |
