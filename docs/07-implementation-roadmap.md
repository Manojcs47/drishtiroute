# 07 — Implementation roadmap and development specification

**Planning time:** Fri 18 Dec 2026, about 10:30 IST.
**Official close:** Mon 21 Dec, 00:00 IST (to be confirmed).
**Internal hard stop:** Sun 20 Dec, 20:00 IST.
**Budget:** about 34 focused hours; about 12 h (≈ 35%) reserved for integration, debugging, deployment validation and submission.

Requirement IDs refer to [03-SRS.md](03-SRS.md). TC IDs refer to [08-testing-strategy.md](08-testing-strategy.md). The live checklist is [TASKS.md](../TASKS.md).

---

## 1. Schedule

| Window (IST) | Focus h | Milestone | Tasks | Exit gate |
| --- | ---: | --- | --- | --- |
| Fri 11:30–13:45 | 2.25 | **M0 Dependency gates** | T-00 … T-05 | Gates A, B and C each pass or have a documented blocker plus fallback |
| Fri 14:15–17:45 | 3.5 | **M1 Core mechanism** | T-10 … T-15 | Oracle and invariant tests green |
| Fri 18:30–21:30 | 3 | **M2 Backend** | T-20 … T-24 | Contract and handler tests green; live JSON works locally |
| Fri 22:00–00:30 | 2.5 | **M3 Vertical slice** | T-30, T-31 | **Early MVP:** signed-out cloud replay plus live (or a truthful error) |
| Sat 08:30–12:30 | 4 | **M4 Signature feature** | T-40 … T-42 | Frontier, strip and provenance show the oracle numbers |
| Sat 13:30–17:00 | 3.5 | **M5 Hardening** | T-50 … T-53 | Failure-injection, security and accessibility checks pass |
| Sat 17:30–20:00 | 2.5 | **M6 Validation** | T-60, T-61 | **P0 FREEZE at 20:00**, tag `p0-freeze` |
| Sat 20:45–23:30 | 2.75 | **M7 P1 (strict order, hard stop)** | T-70 … T-73 | Each P1 item is either green or dropped |
| Sun 08:30–11:30 | 3 | **M8 Release candidate** | fixes, T-80, T-82 | Tag `rc1`; repo audit clean |
| Sun 11:30–14:00 | 2.5 | Documentation | T-81 | README and docs reflect *measured* results |
| Sun 14:00–18:00 | 4 | Video, write-up, submission | T-83, T-84 | Submitted; links checked signed-out |
| Sun 18:00–20:00 | 2 | Contingency only | — | — |
| Sun 20:00–Mon 00:00 | — | Emergency buffer, no planned work | — | — |

Sleep runs roughly 00:30–08:00 on both nights, with meals in the gaps. If the start slips, shift the whole table and **cut from M7 first** (see §11).

---

## 2. Repository structure

```text
winter-hacks/                      # repo root (GitHub name suggestion: drishtiroute)
├── CLAUDE.md                      # persistent engineering instructions
├── README.md                      # T-81: setup, architecture, results, limitations, attributions, AI disclosure
├── TASKS.md                       # execution checklist
├── LICENSE                        # T-01 (owner decides; MIT recommended)
├── THIRD_PARTY_NOTICES.md         # T-81: boto3/botocore (Apache-2.0), data attributions
├── RESEARCH.md                    # input research (owner decides whether to publish)
├── .gitignore  .env.example  pyproject.toml  requirements-dev.txt
├── template.yaml  samconfig.toml  # T-31 (T-05 uses a temporary hello version)
├── src/                           # = Lambda CodeUri
│   ├── requirements.txt           # pinned boto3, botocore (runtime)
│   ├── handler.py  validation.py  config.py  errors.py  replay.py
│   ├── corridors.json
│   ├── core/       __init__.py  models.py  route.py  timeseries.py  exposure.py
│   ├── adapters/   __init__.py  location.py  weather.py
│   ├── fixtures/   morning_fog_v1.json  [archived_fog_2025_12_30.json — P1-1]
│   └── web/        index.html  app.js  app.css
├── tests/
│   ├── conftest.py                # network blocker, fixture helpers, fake clock
│   ├── data/                      # AUTHORED provider-shaped payloads (never captured AWS output)
│   ├── unit/        test_route.py  test_timeseries.py  test_exposure.py  test_selection.py
│   │                test_invariants.py  test_validation.py  test_oracle_morning_fog.py
│   ├── contract/    test_location_adapter.py  test_weather_adapter.py  test_api_schema.py
│   ├── integration/ test_handler.py  test_replay.py  test_failures.py  test_logging.py
│   └── live/        test_live_smoke.py        # @pytest.mark.live, opt-in
├── tools/
│   ├── dev_server.py              # stdlib server → payload-2.0 events → lambda_handler
│   ├── probe_route.py  probe_weather.py         # M0 gates; print summaries only
│   ├── capture_archived_fixture.py              # P1-1 (dev-only; not deployed)
│   └── measure_latency.py                       # P1-4 / T-80
└── docs/
    ├── 01 … 10 (this set)
    └── evidence/   gates.md  live-smoke.md  latency.md   # filled only with real results
```

---

## 3. Technology stack

| Layer | Choice | Why | Rejected alternative |
| --- | --- | --- | --- |
| Language | **Python 3.14** | Your preferred language; matches the local 3.14.4 interpreter and Lambda `python3.14`; rich stdlib | C++: no hot path needs it (≤ 336 evaluations) and it would complicate Lambda packaging |
| Runtime dependencies | **boto3 / botocore only** (pinned, bundled) | Required for `geo-routes`; AWS recommends bundling the SDK | `requests`, `pydantic`: unnecessary given stdlib `urllib` and hand validation |
| Frontend | **HTML + CSS + vanilla ES2020 + SVG** | No build chain, CSP-friendly, easy to audit | React/Vite: a toolchain and build step for one screen |
| Infrastructure as code | **AWS SAM** (`template.yaml`) | Shortest path to Lambda plus HTTP API with IAM. SAM CLI is also an AWS open-source tool that the event rules recognise. | CDK: adds Node and synthesis; Terraform: more setup |
| Tests | **pytest, pytest-cov**, botocore `Stubber` | Standard and fast; Stubber needs no AWS access | moto: heavier and not needed |
| Lint | **ruff** (dev only) | One fast tool | — |
| Environment | **uv** (installed) for the venv and installs; pip as fallback | Fast and reproducible | — |
| CLIs | **AWS CLI v2** (user-local installer), **SAM CLI** (pipx) | Neither is installed yet; neither install needs sudo | — |

---

## 4. Dependency and version strategy

- **Exact pins (`==`)** in `src/requirements.txt` (runtime) and `requirements-dev.txt` (which includes `-r src/requirements.txt` plus pytest, pytest-cov and ruff).
- At T-02, install the latest boto3, confirm `geo-routes` is present (it shipped Nov 2024), then pin the exact boto3 and botocore versions from `uv pip freeze`. Record them in `docs/evidence/gates.md`.
- The Lambda runtime is pinned in `template.yaml` (`python3.14`). Local development runs on 3.14.
- Upgrade dependencies only deliberately, with the full test suite and a redeploy.
- `algorithm_version` (`"1.0"`) is bumped on any change to the scoring or selection rule. Fixtures carry `schema_version`.

---

## 5. Environment setup (run at T-01 and T-02; not run during planning)

```bash
cd ~/winter-hacks
git init -b main

# AWS CLI v2, user-local, no sudo (x86_64; use the aarch64 zip if `uname -m` prints aarch64)
TMP=$(mktemp -d)
curl -sSLo "$TMP/awscliv2.zip" "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip"
unzip -q "$TMP/awscliv2.zip" -d "$TMP"
"$TMP/aws/install" -i ~/.local/aws-cli -b ~/.local/bin
aws --version

# SAM CLI in an isolated environment
pipx install aws-sam-cli && sam --version

# Project virtualenv
uv venv --python 3.14 .venv
source .venv/bin/activate
uv pip install -r requirements-dev.txt
python -c "import boto3; print(boto3.__version__, 'geo-routes' in boto3.session.Session().get_available_services())"

# AWS profile (see 06 §4.1)
aws configure sso --profile drishtiroute-dev      # or: aws configure --profile drishtiroute-dev
aws sts get-caller-identity --profile drishtiroute-dev
```

### 5.1 `.env.example` (committed; copy to the git-ignored `.env`)

```bash
# Load with: set -a; source .env; set +a
AWS_PROFILE=drishtiroute-dev
AWS_REGION=ap-south-1
LIVE_ENABLED=true
WEATHER_MODEL=ecmwf_ifs
DEV_SERVER_PORT=8000
# No secrets here. Credentials live only in ~/.aws (managed by the AWS CLI).
```

### 5.2 `.gitignore` essentials

`.venv/`, `.aws-sam/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.coverage`, `htmlcov/`, `.ruff_cache/`, `.env`, `*.local.*`, `tools/out/`, `.DS_Store`.

### 5.3 `pyproject.toml` essentials

```toml
[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
markers = ["live: calls real AWS and Open-Meteo (opt-in: pytest -m live)"]
addopts = "-q -m 'not live'"

[tool.coverage.run]
source = ["src/core"]

[tool.ruff]
line-length = 100
```

---

## 6. Local development workflow

1. `source .venv/bin/activate`, then `set -a; source .env; set +a`.
2. **Core changes are test-first:** write or extend the oracle or invariant test, implement, then run `pytest -q`.
3. Run the app with `python tools/dev_server.py`, then open `http://127.0.0.1:8000`.
   - Replay works offline.
   - Live mode uses your `AWS_PROFILE` and makes real calls.
4. Before each commit, run `ruff check src tests tools && pytest -q`. Both must be green.
5. Make small commits in the format `area: change` (for example, `core: add sampler with conservation tests`). Never rewrite history or backdate commits.
6. Deploy (`sam build && sam deploy`) when a milestone gate passes, then tag the verified deploy `deploy-YYYYMMDD-HHMM`.
7. Optional: run `sam local start-api` (needs Docker) to test the exact Lambda packaging.

---

## 7. AWS setup and deployment

Account setup, deployment, verification, rollback, the kill switch and teardown are in [06 §4](06-aws-architecture.md). The template design is in [06 §3](06-aws-architecture.md).

---

## 8. Logging and monitoring

- Each request writes one `request_summary` JSON line ([04 §10](04-system-design.md)).
- Save these CloudWatch Logs Insights queries in `docs/evidence/latency.md`:

```text
fields @timestamp, mode, status, error_code, t_total_ms, cold_start
| filter type = "request_summary"
| stats count() as n, pct(t_total_ms, 50) as p50_ms, max(t_total_ms) as max_ms by mode, cold_start
```

```text
filter type = "request_summary" | stats count() as n by status, error_code
```

- No dashboards or alarms beyond the US$5 budget alert. That would be monitoring scope creep.

---

## 9. Task cards

Each card lists: **Objective · Duration · Dependencies · Files · Instructions · Outputs · Requirements · Acceptance · Tests · Failure modes · Fallback**.

### M0: dependency gates

#### T-00 Admin and eligibility (owner)

- **Objective:** Remove the administrative risks to the actual goal.
- **Duration:** 15–30 min (run in parallel with T-02).
- **Dependencies:** none.
- **Files:** none in the repo. Record personal confirmations **privately**, not in git.
- **Instructions:**
  1. Check Builder Center student verification. If it is incomplete or uncertain, email <contact@wemakedevs.org> and keep the reply.
  2. Confirm the exact submission close time (form, FAQ or Discord).
  3. Confirm AWS billing or credits and whether the account is on the Free or Paid plan. Enable root MFA and create the developer identity.
  4. Create the US$5 budget.
  5. Optional: request organiser credits, and email <info@open-meteo.com> about non-commercial use.
- **Outputs:** Confirmations, saved privately.
- **Requirements:** NFR-012.
- **Acceptance:** Every item is answered or escalated.
- **Tests:** TC-079 (budget exists).
- **Failure modes:** Verification is impossible; the account cannot be used.
- **Fallback:** Continue T-10 … T-15 (no AWS needed) while waiting. If AWS stays blocked, follow the ladder in §11.

#### T-01 Repository initialisation

- **Objective:** A clean repo whose history starts inside the event.
- **Duration:** 15 min.
- **Dependencies:** none.
- **Files:** `.gitignore`, `LICENSE`, `README.md` (stub), `pyproject.toml`, `requirements-dev.txt`, `src/requirements.txt`, `.env.example`, empty package directories.
- **Instructions:**
  1. `git init -b main`.
  2. Make the first commit: the docs, `CLAUDE.md`, `TASKS.md` and the skeleton. The owner decides whether to include `RESEARCH.md`.
  3. Create a **private** GitHub repo and push. Make it public at T-82 after the audit.
- **Outputs:** The first commit.
- **Requirements:** NFR-013, NFR-014.
- **Acceptance:** `git log` shows a first commit after 17 Dec 08:00 IST. `.gitignore` covers the secrets and build output listed above.
- **Tests:** TC-074 later.
- **Failure modes:** —
- **Fallback:** —

#### T-02 Toolchain

- **Objective:** Working CLIs and a pinned virtualenv.
- **Duration:** 30 min.
- **Dependencies:** T-01.
- **Files:** `src/requirements.txt`, `requirements-dev.txt`, `docs/evidence/gates.md` (versions).
- **Instructions:** Follow §5 and pin the versions.
- **Outputs:** `aws --version`, `sam --version`, `python -V`, boto3 version.
- **Requirements:** NFR-014.
- **Acceptance:** The one-liner in §5 prints `True` for `geo-routes`.
- **Tests:** TC-076.
- **Failure modes:** pipx install of SAM fails on Python 3.14; `unzip` is missing.
- **Fallback:** Use the SAM native installer (needs sudo) or `uv tool install aws-sam-cli`. Install `unzip` with apt.

#### T-03 Gate A: route probe (timebox 30 min, plus at most 30 min more)

- **Objective:** Verify account access and the real response schema.
- **Duration:** 30–60 min.
- **Dependencies:** T-02, plus an account from T-00.
- **Files:** `tools/probe_route.py`, `src/corridors.json`.
- **Instructions:**
  1. Call `calculate_routes` with the exact parameters from [04 §6.1](04-system-design.md) for `delhi_agra`.
  2. Print **only:**
     - route and leg counts;
     - leg `Type` and `TravelMode`;
     - whether `Geometry.LineString` is present, and its vertex count;
     - the key names under `VehicleLegDetails.Summary.Overview`;
     - `Summary.Distance` and `Summary.Duration`, converted and rounded (km, h);
     - `PricingBucket` and notice codes.
  3. Never write the response to disk.
- **Outputs:** A pass or fail line with rounded totals in `gates.md`.
- **Requirements:** FR-005, FR-006, AC-03, AC-04.
- **Acceptance:** Gate A row in [06 §6](06-aws-architecture.md).
- **Tests:** —
- **Failure modes:** AccessDenied (account plan or IAM); unsupported region; old SDK; unexpected units or schema.
- **Fallback:** After 60 min, set `LIVE_ENABLED=false`, continue with the core and replay, and revisit in M5. Disclose this in the README. Never present replay as Amazon Location output.

#### T-04 Gate B: weather probe along the real route

- **Objective:** Confirm `ecmwf_ifs` coverage along the actual route.
- **Duration:** 15 min.
- **Dependencies:** T-03.
- **Files:** `tools/probe_weather.py`.
- **Instructions:**
  1. Take N ≈ 12 points evenly spaced along the probe route geometry (a probe-local approximation until T-11 exists).
  2. Make one request with `models=ecmwf_ifs`, `timezone=GMT`, and `start_hour`/`end_hour` covering now to now + 30 h.
  3. Print the list length, units, and for each point: min, max, distinct count and grid offset.
  4. Store nothing.
- **Outputs:** `data_valid` and `useful_variation_observed` flags in `gates.md`.
- **Requirements:** FR-008, FR-009.
- **Acceptance:** A valid list of N series, units `m`, full window coverage.
- **Tests:** —
- **Failure modes:** 429 or IP block; flat data.
- **Fallback:** Flat data is a valid result: proceed and expect `no_material_benefit`. For provider failure, retry later. If it persists, demo with replay and show the truthful error.

#### T-05 Gate C: cloud path

- **Objective:** Prove deploy, runtime SDK and egress before building features.
- **Duration:** 30–45 min.
- **Dependencies:** T-02.
- **Files:** A temporary `template.yaml` and hello `src/handler.py` (replaced in T-22 and T-31).
- **Instructions:**
  1. The hello handler returns JSON with `boto3.__version__`, whether `geo-routes` is available, and the HTTP status of an Open-Meteo GET (3 s timeout).
  2. Run `sam validate --lint`, `sam build` and `sam deploy --guided`.
  3. Load the URL in a signed-out browser.
  4. Run `aws lambda get-account-settings` and record the concurrency values.
- **Outputs:** URL works; concurrency recorded.
- **Requirements:** FR-001, NFR-004.
- **Acceptance:** Gate C row in [06 §6](06-aws-architecture.md).
- **Tests:** TC-061 (preliminary).
- **Failure modes:** SAM or IAM capability errors; HTTP API creation fails.
- **Fallback:** Timebox 45 min. Then try a Lambda Function URL instead of the HTTP API (not both) and disclose it. Last resort: `sam local` plus a real Location call, shown in the video.

### M1: core mechanism (pure, no AWS required)

#### T-10 Route normalization

- **Objective:** Turn legs into validated, deduplicated geometry.
- **Duration:** 30 min.
- **Dependencies:** T-01.
- **Files:** `src/core/models.py`, `src/core/route.py`, `tests/unit/test_route.py`.
- **Instructions:**
  1. Haversine with R = 6,371,008.8 m.
  2. Implement [04 §5.1](04-system-design.md) and raise `RouteInvalid(reason, unsupported)`.
- **Outputs:** `normalize_route`.
- **Requirements:** FR-006.
- **Acceptance:** Tests green.
- **Tests:** TC-001 to TC-004.
- **Failure modes:** Floating-point edge cases at the dateline (not relevant for India).
- **Fallback:** —

#### T-11 Sampling

- **Objective:** Bins with weights, midpoints, ETA offsets and durations.
- **Duration:** 60 min.
- **Dependencies:** T-10.
- **Files:** `src/core/route.py`, `tests/unit/test_route.py`.
- **Instructions:** Implement [04 §5.2](04-system-design.md), including leg-boundary crossing and the fraction mapping.
- **Outputs:** `bin_count`, `sample_route`.
- **Requirements:** FR-007.
- **Acceptance:** Oracle offsets 600/1800/2850/3750 s; conservation holds.
- **Tests:** TC-005 to TC-009.
- **Failure modes:** Off-by-one at the last bin or at leg boundaries.
- **Fallback:** —

#### T-12 Timeseries

- **Objective:** Strict hourly interpolation.
- **Duration:** 30 min.
- **Dependencies:** T-01.
- **Files:** `src/core/timeseries.py`, `tests/unit/test_timeseries.py`.
- **Instructions:** Implement [04 §5.3](04-system-design.md) with `bisect`.
- **Outputs:** `HourlySeries`, `interpolate`.
- **Requirements:** FR-011.
- **Acceptance:** Tests green.
- **Tests:** TC-010 to TC-015.
- **Failure modes:** —
- **Fallback:** —

#### T-13 Exposure evaluation

- **Objective:** Candidates, three-scenario burden, diagnostics and coverage.
- **Duration:** 45 min.
- **Dependencies:** T-11, T-12.
- **Files:** `src/core/exposure.py`, `tests/unit/test_exposure.py`.
- **Instructions:** Implement [04 §5.4–5.5](04-system-design.md).
- **Outputs:** `evaluate`.
- **Requirements:** FR-010, FR-012, FR-013, FR-014, NFR-002.
- **Acceptance:** Oracle values exact (absolute tolerance 1e-9 on burdens).
- **Tests:** TC-016 to TC-022, TC-031, TC-077.
- **Failure modes:** Using the wrong multiplier for the diagnostics.
- **Fallback:** —

#### T-14 Selection

- **Objective:** The exact selection rule and statuses.
- **Duration:** 15 min.
- **Dependencies:** T-13.
- **Files:** `src/core/exposure.py`, `tests/unit/test_selection.py`, `tests/unit/test_invariants.py`.
- **Instructions:** Implement [04 §5.6](04-system-design.md).
- **Outputs:** `select`, `analyse`.
- **Requirements:** FR-015.
- **Acceptance:** Every budget case in [04 §5.10](04-system-design.md) passes.
- **Tests:** TC-019, TC-023 to TC-030.
- **Failure modes:** Rounding before ranking.
- **Fallback:** —

#### T-15 Synthetic fixture and replay loader

- **Objective:** A reproducible scenario and its oracle tests.
- **Duration:** 30 min.
- **Dependencies:** T-11, T-14.
- **Files:** `src/fixtures/morning_fog_v1.json`, `src/replay.py`, `tests/unit/test_oracle_morning_fog.py`.
- **Instructions:**
  1. Author the fixture exactly as in [04 §5.10 and §8.2](04-system-design.md).
  2. The loader validates the schema ([04 §8.1](04-system-design.md)).
  3. The oracle constants live in the test file.
- **Outputs:** The fixture and loader.
- **Requirements:** FR-017.
- **Acceptance:** Oracle table reproduced; invalid fixtures are rejected.
- **Tests:** TC-020, TC-021, TC-023 to TC-026, TC-054.
- **Failure modes:** The fixture's hours don't cover B = 6.
- **Fallback:** —

### M2: backend

#### T-20 Location adapter

- **Objective:** A bounded, normalized `geo-routes` call.
- **Duration:** 45 min.
- **Dependencies:** T-03, T-10.
- **Files:** `src/adapters/location.py`, `tests/contract/test_location_adapter.py`, `tests/data/route_two_legs.json` (**authored**, made-up coordinates).
- **Instructions:**
  1. Implement [04 §6.1](04-system-design.md) with the paths confirmed at Gate A.
  2. Use manual retry with deadline checks.
  3. Write Stubber-based tests.
  4. Confirm the `total_max_attempts` behaviour.
- **Outputs:** `LocationClient`.
- **Requirements:** FR-005, FR-006.
- **Acceptance:** Tests green.
- **Tests:** TC-032 to TC-035.
- **Failure modes:** Schema differs from Gate A.
- **Fallback:** Adjust the mapping. Never guess fields.

#### T-21 Weather adapter

- **Objective:** A strict Open-Meteo client.
- **Duration:** 45 min.
- **Dependencies:** T-04, T-12.
- **Files:** `src/adapters/weather.py`, `tests/contract/test_weather_adapter.py`, `tests/data/openmeteo_*.json` (authored).
- **Instructions:**
  1. Implement [04 §6.2](04-system-design.md).
  2. Inject the HTTP opener so tests can fake responses and timeouts.
- **Outputs:** `fetch_visibility`.
- **Requirements:** FR-008, FR-009.
- **Acceptance:** Tests green.
- **Tests:** TC-036 to TC-041.
- **Failure modes:** Element 0 returns `location_id` in future API versions.
- **Fallback:** Accept `location_id` absent or equal to the index.

#### T-22 Handler, validation, config, errors and logging

- **Objective:** The HTTP contract end to end.
- **Duration:** 60 min.
- **Dependencies:** T-14, T-20, T-21.
- **Files:** `src/handler.py`, `src/validation.py`, `src/config.py`, `src/errors.py`, `src/corridors.json`, `tests/unit/test_validation.py`, `tests/integration/test_handler.py`, `tests/integration/test_logging.py`.
- **Instructions:**
  1. Implement routing, validation ([05 §4](05-api-specification.md)), the deadline, the envelope ([05 §5–6](05-api-specification.md)), the kill switch and `request_summary`.
  2. Serve static files from a fixed map.
- **Outputs:** `lambda_handler`.
- **Requirements:** FR-001, FR-002 to FR-004, FR-014, FR-016, FR-024, FR-026, FR-027.
- **Acceptance:** Tests green.
- **Tests:** TC-042 to TC-051, TC-080.
- **Failure modes:** Bool accepted as int; naive datetimes accepted.
- **Fallback:** —

#### T-23 Replay wiring

- **Objective:** Run replay through the handler with no network.
- **Duration:** 15 min.
- **Dependencies:** T-15, T-22.
- **Files:** `src/handler.py`, `tests/integration/test_replay.py`.
- **Instructions:** Use the fixture clock. The network blocker fixture must be active in the tests.
- **Outputs:** Replay path.
- **Requirements:** FR-017, NFR-003.
- **Acceptance:** Determinism holds.
- **Tests:** TC-052, TC-053.
- **Failure modes:** —
- **Fallback:** —

#### T-24 Dev server and local end-to-end

- **Objective:** A fast local loop without Docker.
- **Duration:** 15 min.
- **Dependencies:** T-22.
- **Files:** `tools/dev_server.py`.
- **Instructions:**
  1. Use `http.server` bound to 127.0.0.1.
  2. Build payload-2.0 events (`rawPath`, `requestContext.http.method`, lower-cased headers, body).
  3. Pass a fake context with `aws_request_id` and `get_remaining_time_in_millis`.
- **Outputs:** Local app.
- **Requirements:** —
- **Acceptance:** In a browser, replay matches the oracle; live returns JSON with the dev profile.
- **Tests:** Manual.
- **Failure modes:** —
- **Fallback:** `sam local start-api`.

### M3: vertical slice

#### T-30 UI skeleton

- **Objective:** A usable page from end to end.
- **Duration:** 75 min.
- **Dependencies:** T-24.
- **Files:** `src/web/index.html`, `src/web/app.css`, `src/web/app.js`.
- **Instructions:**
  1. Build the form, replay panel, status region, mode banner, comparison cards and a plain candidates table, following [04 §9](04-system-design.md).
  2. Implement the state machine with `AbortController` (25 s).
  3. Use `textContent` only.
- **Outputs:** A working page.
- **Requirements:** FR-001 to FR-004, FR-020, FR-023.
- **Acceptance:** Replay and live render without errors.
- **Tests:** TC-057, TC-058 (partial).
- **Failure modes:** IST conversion bugs.
- **Fallback:** —

#### T-31 SAM template and MVP deploy

- **Objective:** **Early MVP gate.**
- **Duration:** 75 min.
- **Dependencies:** T-05, T-30.
- **Files:** `template.yaml`, `samconfig.toml`.
- **Instructions:**
  1. Implement [06 §3](06-aws-architecture.md).
  2. Deploy.
  3. Run the verification in [06 §4.3](06-aws-architecture.md).
  4. Tag the deploy.
- **Outputs:** A public URL.
- **Requirements:** FR-001, FR-026, FR-027, NFR-004, NFR-005.
- **Acceptance:** A signed-out browser runs replay and live (or sees a truthful coded error).
- **Tests:** TC-061, TC-063.
- **Failure modes:** `ThrottlingRateLimit` rejected by SAM; package too large.
- **Fallback:** Use `update-stage` for the throttles ([06 §2.2](06-aws-architecture.md)). Package size is not expected to be a problem.

### M4: signature feature

#### T-40 Fog Exposure Frontier

- **Objective:** The signature chart.
- **Duration:** 2 h.
- **Dependencies:** T-30.
- **Files:** `src/web/app.js`, `src/web/app.css`.
- **Instructions:**
  1. **Load the `dataviz` skill first.**
  2. Implement [04 §9.3](04-system-design.md) with `createElementNS`.
  3. Add the table alternative.
- **Outputs:** The chart.
- **Requirements:** FR-018.
- **Acceptance:** Replay shows 5 points, the 0.8–1.2 band, a tolerance line at 1.6, and "Selected" at +3 h.
- **Tests:** TC-055.
- **Failure modes:** y-scale breaks when every value is 0.
- **Fallback:** Clamp the y-axis maximum to at least 1.

#### T-41 Candidate picker, segment strip and tables

- **Objective:** Explain where the burden comes from.
- **Duration:** 1.5 h.
- **Dependencies:** T-40.
- **Files:** `src/web/app.js`, `src/web/app.css`.
- **Instructions:** Implement [04 §9.4](04-system-design.md), with button `aria-pressed` states and chart clicks synced to the picker.
- **Outputs:** Strip and tables.
- **Requirements:** FR-019, FR-020.
- **Acceptance:** Every bin has text values.
- **Tests:** TC-056.
- **Failure modes:** —
- **Fallback:** —

#### T-42 Provenance, limitations and attribution

- **Objective:** Trust and compliance.
- **Duration:** 30 min.
- **Dependencies:** T-30.
- **Files:** `src/web/*`, `src/handler.py` (warning texts).
- **Instructions:** Build panels from the `provenance` and `warnings` fields; add the attribution footer.
- **Outputs:** Panels.
- **Requirements:** FR-021, FR-022, FR-025.
- **Acceptance:** Everything in FR-021 is visible.
- **Tests:** TC-060.
- **Failure modes:** —
- **Fallback:** —

### M5: hardening

#### T-50 Timeouts, retries and error mapping

- **Objective:** Truthful failures within the time budget.
- **Duration:** 60 min.
- **Dependencies:** T-22.
- **Files:** adapters, handler, `tests/integration/test_failures.py`.
- **Instructions:** Inject slow responses, errors and malformed payloads.
- **Outputs:** Failure tests.
- **Requirements:** FR-005, FR-008, FR-023, NFR-001, NFR-003.
- **Acceptance:** Every coded path returns within the deadline plus 1 s.
- **Tests:** TC-035, TC-040, TC-047, TC-049, TC-050.
- **Failure modes:** A retry exceeds the deadline.
- **Fallback:** Lower the per-attempt timeouts.

#### T-51 Security headers, CSP and input fuzzing

- **Objective:** Safe by default.
- **Duration:** 45 min.
- **Dependencies:** T-22, T-30.
- **Files:** handler, validation, tests.
- **Instructions:**
  1. Fuzz the table of malformed bodies.
  2. Check that the CSP blocks inline script, using the browser console.
  3. Grep `app.js` for `innerHTML` and `eval`.
- **Outputs:** Tests.
- **Requirements:** FR-024, NFR-005.
- **Acceptance:** No 500 responses from bad input; no CSP violations in normal use.
- **Tests:** TC-042, TC-043, TC-075.
- **Failure modes:** CSP breaks SVG styling.
- **Fallback:** Use classes and SVG presentation attributes, not inline styles.

#### T-52 Cloud controls verification

- **Objective:** Bound the cost and permissions.
- **Duration:** 45 min.
- **Dependencies:** T-31.
- **Files:** `template.yaml`, `docs/evidence/gates.md`.
- **Instructions:**
  1. Run a burst test for 429s.
  2. Read back the IAM policies and log retention.
  3. Flip the kill switch and restore it.
  4. Confirm the budget exists.
- **Outputs:** Evidence lines.
- **Requirements:** FR-026, FR-027, NFR-011, NFR-012.
- **Acceptance:** All checks pass.
- **Tests:** TC-062 to TC-065, TC-079.
- **Failure modes:** Throttles weren't applied.
- **Fallback:** `update-stage`.

#### T-53 Accessibility and mobile

- **Objective:** Meet NFR-008 and NFR-009.
- **Duration:** 60 min.
- **Dependencies:** T-41, T-42.
- **Files:** `src/web/*`.
- **Instructions:** Keyboard-only pass, a 360 px viewport check, contrast check, screen-reader labels.
- **Outputs:** Fixes.
- **Requirements:** NFR-007 to NFR-009.
- **Acceptance:** Checklist passes.
- **Tests:** TC-056, TC-059.
- **Failure modes:** —
- **Fallback:** —

### M6: validation and freeze

#### T-60 Integration tests and live smoke

- **Objective:** Confidence across the whole stack.
- **Duration:** 1.75 h.
- **Dependencies:** M5.
- **Files:** `tests/contract/test_api_schema.py`, `tests/live/test_live_smoke.py`, `docs/evidence/live-smoke.md`.
- **Instructions:**
  1. Validate responses against the [05](05-api-specification.md) field reference.
  2. Run `pytest -m live` locally and against the deployed URL.
  3. Measure coverage.
- **Outputs:** Evidence.
- **Requirements:** FR-016, NFR-010.
- **Acceptance:** All green; core coverage ≥ 90%.
- **Tests:** TC-044 to TC-046, TC-066, TC-078, TC-080.
- **Failure modes:** Live forecast is flat.
- **Fallback:** Flat is a valid outcome. Record it as observed.

#### T-61 P0 freeze checklist

- **Objective:** Lock the P0 scope.
- **Duration:** 45 min.
- **Dependencies:** T-60.
- **Files:** `TASKS.md`.
- **Instructions:**
  1. Run every P0 test case.
  2. Run the signed-out check.
  3. Tag `p0-freeze` and deploy.
- **Outputs:** Tag.
- **Requirements:** All P0.
- **Acceptance:** Definition of done (§12) is met for P0.
- **Tests:** All P0 TCs.
- **Failure modes:** A blocker is found.
- **Fallback:** Fix only blockers. P1 starts only after the freeze.

### M7: P1, in strict order, hard stop at Sat 23:30

#### T-70 Archived fog-night replay (P1-1)

- **Duration:** 1.5 h.
- **Dependencies:** T-61.
- **Files:** `tools/capture_archived_fixture.py`, `src/fixtures/archived_fog_2025_12_30.json`, `tests/integration/test_archived_replay.py`.
- **Instructions:** Follow [04 §8.3](04-system-design.md): one Historical Forecast API request; labels and attribution; add to the allowlists.
- **Requirements:** FR-028.
- **Tests:** TC-070.
- **Fallback:** Drop it if it isn't green by 22:15.

#### T-71 Model run time (P1-2)

- **Duration:** 30 min.
- **Dependencies:** T-61.
- **Files:** `src/adapters/weather.py`, tests.
- **Instructions:** Follow [04 §6.3](04-system-design.md).
- **Requirements:** FR-029.
- **Tests:** TC-071.
- **Fallback:** Drop it; the UI already shows "run time unavailable".

#### T-72 Second corridor (P1-3)

- **Duration:** 15 min.
- **Dependencies:** T-61.
- **Files:** `src/corridors.json`, `validation.py` allowlist, `web/`.
- **Instructions:** Enable `delhi_karnal` (endpoints `[77.2090, 28.6139]` → `[76.9905, 29.6857]`) only after its live smoke test passes.
- **Requirements:** FR-030.
- **Tests:** TC-072.
- **Fallback:** Drop it.

#### T-73 Latency tooling (P1-4)

- **Duration:** 30 min.
- **Dependencies:** T-61.
- **Files:** `tools/measure_latency.py`, `docs/evidence/latency.md`.
- **Instructions:** Write a client-side timer for n requests per mode and save the Logs Insights queries.
- **Requirements:** FR-031.
- **Tests:** TC-067, TC-073.
- **Fallback:** Report the basic measurement only.

### M8 and submission

#### T-80 Evidence collection

- **Duration:** 1.25 h.
- **Instructions:**
  1. Run 2–3 live smoke runs: record the retrieval time, model, coverage, whether variation exists, the burdens and the selected delay (aggregates only).
  2. Measure 3 cold and 10 warm requests.
  3. Run the baseline comparisons and the 1.1× sensitivity check on the fixtures.
- **Requirements:** FR-031, NFR-001.
- **Tests:** TC-066 to TC-069.

#### T-81 Documentation

- **Duration:** 2.5 h.
- **Instructions:** Write the README:
  - problem, architecture diagram and AWS responsibilities;
  - setup and deploy;
  - how to run the tests;
  - **measured** results with n;
  - limitations, costs and controls;
  - attributions and third-party notices;
  - **AI coding-tool disclosure**.

  Update the docs where the implementation diverged.
- **Requirements:** FR-025, NFR-013.

#### T-82 Repo audit and publish

- **Duration:** 30 min.
- **Instructions:**
  1. `git grep` for secrets (`AKIA`, `aws_secret`, `BEGIN PRIVATE KEY`), `LineString`, captured provider payloads and personal data.
  2. Check that dependencies are pinned and that `.env` is absent.
  3. Re-run the grep after T-81 is committed, then make the repo public.
- **Requirements:** NFR-005, NFR-013.
- **Tests:** TC-074, TC-076.

#### T-83 Demo video and write-up (owner)

- **Duration:** 3 h.
- **Instructions:**
  1. Record a ≤ 3 min video that shows the AWS console or logs and the deployed URL. Keep in it a live run (honest result), the replay, the frontier and stress band, and the "no material benefit" case.
  2. Upload to YouTube, set it to unlisted or public, and check it signed-out.
  3. Write the write-up: problem, build, where AWS fits, AI tools used.
- **Requirements:** —

#### T-84 Submission

- **Duration:** 1 h.
- **Instructions:**
  1. Submit the form.
  2. Open the repo, video and app links in a signed-out browser.
  3. Keep the confirmation.
- **Requirements:** —

---

## 10. Critical path and parallel work

```mermaid
flowchart LR
  T03["T-03 Gate A"] --> T20["T-20 Location adapter"]
  T10["T-10 Normalize"] --> T11["T-11 Sample"]
  T11 --> T13["T-13 Evaluate"]
  T12["T-12 Interpolate"] --> T13
  T13 --> T14["T-14 Select"]
  T14 --> T22["T-22 Handler"]
  T20 --> T22
  T21["T-21 Weather adapter"] --> T22
  T22 --> T24["T-24 Dev server"]
  T24 --> T30["T-30 UI skeleton"]
  T05["T-05 Gate C"] --> T31["T-31 Deploy MVP"]
  T30 --> T31
  T31 --> T40["T-40 Frontier"]
  T40 --> T41["T-41 Strip"]
  T41 --> T60["T-60 Integration"]
  T60 --> T61["T-61 P0 freeze"]
  T61 --> T84["T-84 Submit"]
```

- **Critical path:** T-03 → T-20 → T-22 → T-24 → T-30 → T-31 → T-40 → T-41 → T-60 → T-61 → T-84. The core chain T-10 → T-11 → T-13 → T-14 feeds T-22.
- **Independent of AWS:** T-10, T-11, T-12, T-13, T-14 and T-15, T-21 (contract tests), T-30 (against replay JSON), and the capture part of T-70. Do these first if AWS access is blocked.

---

## 11. Cut rules and fallback ladder

1. **Friday-night MVP gate missed:** drop all P1. Fix the path before any UI polish.
2. **Live weather is flat:** show `no_material_benefit` truthfully and demonstrate with the labelled replays. Never change thresholds to create a benefit.
3. **Amazon Location is unavailable after the timeboxes:** keep the Lambda and HTTP API deployment with replay, set `LIVE_ENABLED=false`, and disclose that the live route is missing. The submission is weaker, but honest.
4. **Deployment is blocked:** run `sam local start-api` plus a real Location call on camera, and disclose. SAM CLI is an AWS tool the rules recognise.
5. **Time is tight:** one corridor, one scenario, one chart, one deploy. **Never cut** validation, labels, the stress test, abstention, signed-out checks or the submission buffer.

---

## 12. Definition of done

- **Task:** Code and tests are written, `ruff` and `pytest -q` are green, the related docs are updated if the behaviour changed, and the work is committed.
- **P0, at freeze:**
  - every P0 test case passes;
  - the signed-out cloud URL runs replay, and runs live or shows a truthful coded error;
  - replay is deterministic;
  - provenance, limitations and attribution are visible;
  - IAM, throttles, log retention, the kill switch and the budget are verified.
- **Submission:**
  - the public repo passes the audit;
  - the README has measured results with n, limitations, costs, attributions and the AI-tool disclosure;
  - the video is ≤ 3 min, shows AWS, and is reachable signed-out;
  - the write-up is submitted before Sun 20:00 IST.
