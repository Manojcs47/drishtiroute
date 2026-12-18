# TASKS — DrishtiRoute execution checklist

Full task cards are in [docs/07-implementation-roadmap.md §9](docs/07-implementation-roadmap.md). Test IDs are defined in [docs/08-testing-strategy.md](docs/08-testing-strategy.md).

**Status keys:** `[ ]` todo · `[~]` in progress · `[x]` done · `[-]` dropped (with reason).

**Hard rules:**

- P1 starts only after the `p0-freeze` tag.
- No feature work after Sun 11:30 IST.
- Internal stop: Sun 20 Dec, 20:00 IST.

## M0: dependency gates (Fri 11:30–13:45 IST)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [ ] | T-00 | Admin (owner): student verification, deadline instant, AWS plan/credits, root MFA, dev identity, US$5 budget | 0.25–0.5 h | — | Every item answered or escalated; TC-079 |
| [ ] | T-01 | `git init -b main`, skeleton, `.gitignore`, LICENSE, first commit (docs, CLAUDE.md, TASKS.md), private GitHub remote | 0.25 h | — | First commit is after 17 Dec 08:00 IST |
| [ ] | T-02 | AWS CLI v2 (user-local), SAM CLI (pipx), uv venv on 3.14, pinned boto3/botocore | 0.5 h | T-01 | `geo-routes` available → True; TC-076 |
| [ ] | T-03 | **Gate A:** `tools/probe_route.py` (summary only, nothing saved) | 0.5–1 h | T-02, T-00 | Gate A row passes, or fallback triggered |
| [ ] | T-04 | **Gate B:** `tools/probe_weather.py` along the probe route | 0.25 h | T-03 | `data_valid` / `useful_variation_observed` recorded |
| [ ] | T-05 | **Gate C:** hello SAM deploy; signed-out URL; `get-account-settings` | 0.5–0.75 h | T-02 | Gate C row passes, or fallback triggered |

## M1: core mechanism (Fri 14:15–17:45)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [ ] | T-10 | `core/models.py`, `core/route.py`: haversine, `normalize_route` | 0.5 h | T-01 | TC-001–004 |
| [ ] | T-11 | `core/route.py`: `bin_count`, `sample_route` | 1 h | T-10 | TC-005–009 |
| [ ] | T-12 | `core/timeseries.py`: `HourlySeries`, `interpolate` | 0.5 h | T-01 | TC-010–015 |
| [ ] | T-13 | `core/exposure.py`: candidates, burden, diagnostics, coverage | 0.75 h | T-11, T-12 | TC-016–022, TC-031, TC-077 |
| [ ] | T-14 | `core/exposure.py`: `select`, `analyse` | 0.25 h | T-13 | TC-019, TC-023–030 |
| [ ] | T-15 | `fixtures/morning_fog_v1.json`, `replay.py`, oracle tests | 0.5 h | T-11, T-14 | TC-020, 021, 023–026, 054 |

## M2: backend (Fri 18:30–21:30)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [ ] | T-20 | `adapters/location.py` + Stubber contract tests (authored payloads) | 0.75 h | T-03, T-10 | TC-032–035 |
| [ ] | T-21 | `adapters/weather.py` + contract tests | 0.75 h | T-04, T-12 | TC-036–041 |
| [ ] | T-22 | `handler.py`, `validation.py`, `config.py`, `errors.py`, `corridors.json`, `request_summary` logging | 1 h | T-14, T-20, T-21 | TC-042–051, TC-080 |
| [ ] | T-23 | Replay wiring through the handler (network blocked) | 0.25 h | T-15, T-22 | TC-052, TC-053 |
| [ ] | T-24 | `tools/dev_server.py`; local end-to-end for replay and live | 0.25 h | T-22 | Browser check |

## M3: vertical slice (Fri 22:00–00:30)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [ ] | T-30 | `web/index.html`, `app.css`, `app.js`: form, replay panel, status, cards, table, state machine | 1.25 h | T-24 | TC-057, TC-058 (partial) |
| [ ] | T-31 | `template.yaml`, `samconfig.toml`; deploy; verify; tag | 1.25 h | T-05, T-30 | **Early MVP gate:** TC-061, TC-063 |

## M4: signature feature (Sat 08:30–12:30)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [ ] | T-40 | Fog Exposure Frontier SVG + table (**load the `dataviz` skill first**) | 2 h | T-30 | TC-055 |
| [ ] | T-41 | Candidate picker, segment strip, segment table | 1.5 h | T-40 | TC-056 |
| [ ] | T-42 | Provenance, limitations and attribution panels | 0.5 h | T-30 | TC-060 |

## M5: hardening (Sat 13:30–17:00)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [ ] | T-50 | Timeouts, retries, error mapping, failure-injection tests | 1 h | T-22 | TC-035, 040, 047, 049, 050 |
| [ ] | T-51 | Security headers, CSP check, input fuzzing, XSS sink grep | 0.75 h | T-22, T-30 | TC-042, 043, 075 |
| [ ] | T-52 | Cloud controls: throttles (429), IAM read-back, 7-day logs, kill switch, budget | 0.75 h | T-31 | TC-062–065, 079 |
| [ ] | T-53 | Accessibility and 360 px pass | 1 h | T-41, T-42 | TC-056, 059 |

## M6: validation and freeze (Sat 17:30–20:00)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [ ] | T-60 | API structure tests, live smoke (local + cloud), coverage ≥ 90% for core | 1.75 h | M5 | TC-044–046, 066, 078, 080 |
| [ ] | T-61 | P0 freeze checklist; signed-out check; tag `p0-freeze`; deploy | 0.75 h | T-60 | All P0 TCs green |

## M7: P1, strict order, hard stop Sat 23:30

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [ ] | T-70 | P1-1 archived fog-night replay (capture tool + fixture + labels) | 1.5 h | T-61 | TC-070 (drop if not green by 22:15) |
| [ ] | T-71 | P1-2 model run time from metadata (best-effort) | 0.5 h | T-61 | TC-071 |
| [ ] | T-72 | P1-3 enable `delhi_karnal` after a live smoke pass | 0.25 h | T-61 | TC-072 |
| [ ] | T-73 | P1-4 `tools/measure_latency.py` + saved Logs Insights queries | 0.5 h | T-61 | TC-067, 073 |

## M8 and submission (Sun)

| ✓ | ID | Task | Est. | Depends on | Exit / tests |
| --- | --- | --- | --- | --- | --- |
| [ ] | T-80 | Evidence: live smoke records, 3 cold + 10 warm latency, baseline comparisons, 1.1× sensitivity | 1.25 h | T-61 | TC-066–069 in `docs/evidence/` |
| [ ] | T-82 | Repo audit (secrets, AWS data, pins). Re-run the grep after T-81, then make the repo public. | 0.5 h | T-80 | TC-074, 076 |
| [ ] | T-81 | README (measured results with n, limitations, costs, attributions, AI-tool disclosure), THIRD_PARTY_NOTICES, docs updates | 2.5 h | T-80 | Docs match the behaviour |
| [ ] | T-83 | Video ≤ 3 min showing AWS (owner) and the write-up (owner) | 3 h | T-81 | Unlisted/public, checked signed-out |
| [ ] | T-84 | Submit the form; check every link signed-out; keep the confirmation | 1 h | T-83 | **Submitted before Sun 20:00 IST** |

## Decisions log

| Date / time (IST) | Decision | Reference |
| --- | --- | --- |
| 18 Dec, 09:50 | Weather model `ecmwf_ifs` replaces `gfs_seamless` (GFS flat at 24,140 m; never below 1 km in the 2025–26 archive) | docs/01 §4, C1 |
| 18 Dec, 09:50 | Archived real-model replay added as P1-1; model run time as P1-2 | C9, C10 |
| 18 Dec, 10:30 | Plan approved; planning docs written; no code until instructed | — |
