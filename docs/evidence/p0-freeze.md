# P0 freeze checklist (T-61, 19 Dec 2026)

Definition of done for P0 is in docs/07 §12. Every row below points to a test that runs in `pytest -q` or to a recorded, dated result. Default suite at freeze: **1011 passed, 3 live tests deselected, exit 0**; `ruff check src tests tools` clean.

## P0 test cases

| TC | What | Evidence | Result |
| --- | --- | --- | --- |
| 001–009 | Route normalization and sampling | `tests/unit/test_route.py` | Pass |
| 010–015 | Hourly series and interpolation | `tests/unit/test_timeseries.py` | Pass |
| 016–018, 022, 031, 077 | Penalty, burden, coverage, candidates, benchmark | `tests/unit/test_exposure.py` | Pass. TC-077 median **0.217 ms** per 7 × 16 × 3 analysis (n = 100; i5-1235U laptop) |
| 019, 027–029 | Selection rule | `tests/unit/test_selection.py` | Pass |
| 020, 021, 023–026 | `morning_fog_v1` oracle | `tests/unit/test_oracle_morning_fog.py` | Pass |
| 030 | Invariants on random inputs | `tests/unit/test_invariants.py` | Pass |
| 032–035 | Amazon Location adapter | `tests/contract/test_location_adapter.py` | Pass |
| 036–041 | Open-Meteo adapter | `tests/contract/test_weather_adapter.py` | Pass |
| 042, 043 | Static routes; V1–V9 validation | `tests/integration/test_handler.py`, `tests/unit/test_validation.py`, `tests/integration/test_fuzz.py` (600 cases) | Pass |
| 044–046 | Response structure; live with stubs; insufficient data | `tests/contract/test_api_schema.py` (full docs/05 validator), `tests/integration/test_handler.py` | Pass |
| 047, 049 | Provider failures; deadline | `tests/integration/test_handler.py`, `tests/integration/test_failures.py` (real adapters, simulated clock) | Pass; worst-case overrun ≤ 1 s |
| 048, 065 | Kill switch | `tests/integration/test_handler.py`; cloud: `gates.md` T-52 | Pass; cloud 503 `LIVE_DISABLED`, then restored |
| 050 | Unexpected error is generic | `tests/integration/test_handler.py` | Pass |
| 051 | One clean summary line | `tests/integration/test_logging.py` | Pass |
| 052, 053 | Replay without network; deterministic | `tests/integration/test_replay.py` | Pass |
| 054 | Invalid fixtures raise | `tests/unit/test_fixture_loader.py` | Pass |
| 055 | Frontier (UI) | Headless Chrome, `tools/check_ui.mjs` (below) | Pass |
| 056, 059 | Keyboard; 360 px; contrast; labels | `accessibility.md` | Pass after one contrast fix |
| 057 | UI error states | `tools/check_ui.mjs` (below) | Pass |
| 058 | Banners; disclaimer; no automatic replay | `tools/check_ui.mjs` (below) | Pass |
| 060 | Provenance, limitations, attribution | `tools/check_ui.mjs` (below) | Pass |
| 061 | Signed-out browser on the cloud URL | Owner, reported 19 Dec 2026 between 10:03 and 10:05 IST: "replay and live work" | Pass |
| 062–064, 079 | Throttle 429; IAM; 7-day logs; budget | `gates.md` T-31 and T-52 | Pass |
| 066 | Live smoke, local and cloud | `live-smoke.md` | Pass (`no_material_benefit`, forecast clear) |
| 075 | No HTML-injection sinks; payload renders as text | `tests/unit/test_web_sinks.py`, `security.md` | Pass |
| 076 | Dependencies pinned | `src/requirements.txt` (boto3, botocore `==1.45.5`); `requirements-dev.txt` (pytest, pytest-cov, ruff `==`; plus `-r src/requirements.txt`) | Pass |
| 078 | Core coverage ≥ 90% | `live-smoke.md` | Pass: 99% |
| 080 | IST offset across midnight | `tests/unit/test_validation.py`, `tests/integration/test_handler.py`; UI below | Pass |

Not P0 at this freeze: TC-067–069 (T-80 evidence), TC-070–073 (P1, dropped 19 Dec; P1-1 / TC-070 reinstated after the freeze, see `archived-replay.md`), TC-074 (repo audit, T-82).

## UI checklist run (19 Dec 2026, finished 10:05:57 IST)

`tools/check_ui.mjs` in headless Chrome against `tools/dev_server.py` (`LIVE_ENABLED=false`). For the live scenarios `/analyse` was answered by a response the handler built from **authored stub providers**, or by forced errors, so no provider was called. One run each.

**TC-055: replay, B = 4.**

- 5 nominal markers, the 0.8×–1.2× band, and the tolerance line labelled "Best worst case + tolerance: 1.6".
- The selected ring and a "Selected" label sit at +3 h.
- Cards: baseline 72.0 eq-km worst case; "Selected: wait 3 h", 0.0.
- Reason sentence: "Leaving at 09:00 IST, 10 Jan (+3 h) lowers the worst-case low-visibility burden from 72.0 to 0.0 equivalent km (nominal 72.0 → 0.0)."
- The chart's text alternative states the same numbers.

**TC-058: banners.**

- Replay: "REPLAY · SYNTHETIC — Illustrative synthetic corridor — not real weather or a real road".
- Live: "LIVE · Model forecast".
- The disclaimer is visible in every state.
- After a replay, a failed live request shows "LIVE · request failed" with the result hidden. Nothing switches to replay.

**TC-060: provenance.** The panel lists:

- data kind and label, route and source (replay: "authored synthetic route (not Amazon Location output)");
- route and weather fetch times;
- weather provider and model;
- "Run time unavailable";
- 4 segments with grid-offset text;
- baseline;
- multipliers 0.8×, 1.0×, 1.2×;
- penalty below 1,000 m;
- tolerance 1.6;
- selection rule, algorithm version and request ID;
- scenario description and notes.

The Limitations panel has 6 items. The footer links Open-Meteo, CC BY 4.0 and the Amazon Location data-attribution page.

**TC-057: error states.** After each failure the buttons were re-enabled, `aria-busy` was `false`, a retry button was shown, and the banner stayed LIVE.

| Forced condition | Title shown | Message |
| --- | --- | --- |
| 429 with a `text/plain` body | "Too many requests" | "Too many requests — wait a few seconds and try again." |
| 503 coded error (`WEATHER_UNAVAILABLE`) | "Weather service unavailable" | The server's safe message |
| Browser offline | "Network error" | "The service could not be reached. Check your connection and try again." |
| No response at all | "Request timed out" after 25 s | At 3 s the button read "Analysing… (up to 25 s)" with `aria-busy=true` |

**TC-080 UI.** The page clock was set to 18 Dec 2026, 23:30 IST, with "Later" at 00:15.

- The UI sent `planned_start_utc: "2026-12-19T00:15:00+05:30"`.
- Cards, picker and provenance showed 00:15 IST, 19 Dec, then 01:15 … 04:15.
- Segment ETAs showed 19 Dec.

Still manual: a real screen reader and a real phone.

## Definition of done (docs/07 §12, P0)

| Item | Status |
| --- | --- |
| Every P0 test case passes | Yes (table above) |
| Signed-out cloud URL runs replay, and live or a truthful coded error | Yes (TC-061 owner check; curl checks in `gates.md`; live smoke in `live-smoke.md`) |
| Replay is deterministic | Yes (TC-053) |
| Provenance, limitations and attribution visible | Yes (TC-060) |
| IAM, throttles, log retention, kill switch and budget verified | Yes (`gates.md` T-52) |
