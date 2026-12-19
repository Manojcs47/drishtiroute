# Gate and toolchain evidence

Only real, measured results are recorded here, with dates.

## T-02 toolchain (19 Dec 2026, IST morning, x86_64 Linux dev machine)

| Tool | Version | How installed |
| --- | --- | --- |
| Python | 3.14.4 | system |
| uv | 0.11.21 | pre-installed |
| AWS CLI | 2.44.5 | official user-local installer (`~/.local/aws-cli`) |
| SAM CLI | 1.175.0 | `pipx install aws-sam-cli` |
| boto3 / botocore | 1.45.5 / 1.45.5 | pinned with `==` in `src/requirements.txt` |
| pytest / pytest-cov / ruff | 9.2.0 / 7.1.0 / 0.17.8 | pinned in `requirements-dev.txt` |

`'geo-routes' in boto3.session.Session().get_available_services()` printed `True` with boto3 1.45.5.

## T-00 account checks (19 Dec 2026, before 08:19 IST)

| Check | Result |
| --- | --- |
| `aws sts get-caller-identity --profile drishtiroute-dev` | `user/drishtiroute-dev` (not root) |
| Dev user policy | `AdministratorAccess` attached |
| Root MFA (`iam get-account-summary` → `AccountMFAEnabled`) | 1 |
| Budget (TC-079) | `drishtiroute-monthly-5usd`: COST, MONTHLY, 5 USD; email alerts at ACTUAL > 50%, 80%, 100% and FORECASTED > 100% |

## Gate A: route (19 Dec 2026, 08:19 and 08:20 IST, n = 2)

`tools/probe_route.py delhi_agra`, run as `user/drishtiroute-dev` in `ap-south-1` with the request parameters from docs/04 §6.1. Only the summary below was printed; nothing was saved.

| Item | Observed | Pass condition (docs/06 §6) |
| --- | --- | --- |
| Call | Succeeded | Success |
| Routes / legs | 1 / 1 | 1 route |
| Leg type / travel mode | `Vehicle` / `Car` | `Vehicle` / `Car` |
| `Geometry.LineString` | Present, 2260 vertices | Populated |
| `VehicleLegDetails.Summary.Overview` keys | `BestCaseDuration`, `Distance`, `Duration` | (confirm at Gate A) |
| Notice codes (leg / route) | none / none | — |
| `PricingBucket` | `Core` | Recorded |
| `Summary.Distance` | 212.7 km | about 200–260 km ✅ |
| `Summary.Duration` | 2.71 h | about 3–5 h as written at the time ❌; 2–5 h after the change below ✅ |

Result against the written condition: **FAIL, on the duration band only.** Every other check passed.

**Change after the first run (owner decision, 08:20 IST).** The duration band was only a units sanity check. 2.71 h is consistent with seconds and with nothing else (minutes would give about 162 h), and the request uses `IgnoreTrafficData`, so a free-flow time under 3 h is expected. The band was widened to 2–5 h in docs/04 §6.1, docs/06 §6 and `tools/probe_route.py`. No algorithm constant changed.

**Second run (08:20 IST) with the committed probe:** identical summary (1 route, 1 `Vehicle`/`Car` leg, 2260 vertices, `Core`, 212.7 km, 2.71 h), printed `GATE A: PASS`.

**Gate A: PASS.** Limitation for the README: the no-traffic duration is optimistic; the 1.2× stress case (about 3.25 h) is the closer match for real Delhi traffic.

## Gate B: weather (19 Dec 2026, 08:22 IST, n = 1)

`tools/probe_weather.py delhi_agra 30`, run as `user/drishtiroute-dev`. One route call (held in memory only) gave the real geometry; `core.route.sample_route` produced 11 bin midpoints; one batched Open-Meteo request (`models=ecmwf_ifs`, `timezone=GMT`) went through `adapters.weather.fetch_visibility`, so the adapter's schema checks ran. Only the summary below was printed; nothing was saved.

- Window: 2026-12-19T02:00Z to 2026-12-20T08:00Z, 31 hourly samples per point (covers the app's largest window: 12 h ahead + 6 h delay + 1.2 × 2.71 h).
- Series returned: 11 of 11; units `m` (adapter check); no missing samples at any point.
- Grid offset: 0.7–5.0 km (no `LARGE_GRID_OFFSET`).

| Bin | km at midpoint | Min (m) | Max (m) | Distinct values | Samples < 1000 m |
| --- | --- | --- | --- | --- | --- |
| 0 | 9.7 | 4680 | 7580 | 10 | 0 |
| 1 | 29.0 | 5480 | 8800 | 10 | 0 |
| 2 | 48.3 | 4640 | 8800 | 12 | 0 |
| 3 | 67.7 | 4620 | 8740 | 12 | 0 |
| 4 | 87.0 | 4580 | 8660 | 13 | 0 |
| 5 | 106.4 | 4560 | 8620 | 10 | 0 |
| 6 | 125.7 | 4500 | 7340 | 12 | 0 |
| 7 | 145.0 | 3600 | 7280 | 10 | 0 |
| 8 | 164.4 | 3560 | 8360 | 15 | 0 |
| 9 | 183.7 | 3560 | 7280 | 22 | 0 |
| 10 | 203.1 | 4420 | 8560 | 24 | 0 |

- `data_valid`: **True**.
- `useful_variation_observed`: **False**. The series do vary (10–24 distinct values per point, so not the flat 24,140 m seen from GFS), but no point drops below the 1000 m cutoff in this window. A live run now should return `no_material_benefit`, which is the documented fallback for flat data (docs/07 T-04); replay remains the demonstration of the frontier.

**Gate B: PASS.**

## Gate C: cloud path (19 Dec 2026, 08:24–08:29 IST)

A temporary hello stack, `drishtiroute-gatec`, was deployed instead of overwriting the real `src/handler.py` (T-22 already exists). It is an HTTP API (`GET /`) in front of one Lambda: `python3.14`, x86_64, 512 MB, 25 s, with the pinned `boto3==1.45.5` / `botocore==1.45.5` bundled as in the real app. Its function and log group names do not collide with the real `drishtiroute` stack. It is deleted after the gate.

| Check | Result |
| --- | --- |
| `sam validate --lint` | Valid |
| `sam build` (local python3.14, no container) | Succeeded |
| `sam deploy` (`--resolve-s3 --capabilities CAPABILITY_IAM`) | `CREATE_COMPLETE`, 08:24:44 → 08:27:21 IST (about 2.6 min, first deploy) |
| Unauthenticated `curl` of the API URL, call 1 | HTTP 200 in 1.96 s (first call after deploy, n = 1) |
| Unauthenticated `curl`, call 2 | HTTP 200 in 0.92 s (n = 1) |
| Inside Lambda: `boto3.__version__` | `1.45.5` |
| Inside Lambda: `"geo-routes"` available | `true` |
| Inside Lambda: Open-Meteo `ecmwf_ifs` GET, 3 s timeout | HTTP 200 (egress works) |
| `aws lambda get-account-settings` | `ConcurrentExecutions` = 10, `UnreservedConcurrentExecutions` = 10 |

The two latencies are single client-side samples from the dev machine; they are not the T-80 latency measurements.

**Concurrency (C3).** The account quota is the reduced new-account value of 10. That is below the 102 needed to reserve anything, so `ReservedConcurrency` stays at its default of 0 (docs/06 §3, R-06); the API Gateway throttle is the abuse control.

**Gate C: PASS.**

## T-20 local live end-to-end (19 Dec 2026, shortly before 08:48 IST, n = 1)

`handler.handle` with the default providers (the new `adapters/location.py` and `adapters/weather.py`), run locally as `user/drishtiroute-dev`, body `{"mode": "live", "corridor_id": "delhi_agra", "max_delay_hours": 4}`. Only status fields and the `request_summary` line were printed.

| Item | Observed |
| --- | --- |
| HTTP / status | 200 / `no_material_benefit` (reason `BASELINE_NEAR_BEST`), consistent with Gate B (no forecast below 1000 m) |
| Candidates | 5 |
| Calls | route 1, weather 1, retries 0 |
| Timings (local machine, single sample) | route 1093 ms, weather 1135 ms, total 2232 ms |
| Bins / pricing bucket | 11 / `Core` |

These timings are one local sample, not the T-80 latency measurements.

## T-31 first deploy of `drishtiroute` (19 Dec 2026, deploy 08:52:40–08:56:18 IST, checks before 08:57)

`sam validate --lint`, `sam build`, `sam deploy` (settings from `samconfig.toml`; `--no-confirm-changeset` on the command line) as `user/drishtiroute-dev`. `CREATE_COMPLETE` 08:52:40 → 08:56:18 IST. Package: 37 MB unzipped, `CodeSize` 18,587,283 bytes.

Checks from docs/06 §4.3, run with unauthenticated `curl` from the dev machine (single samples):

| Check | Result |
| --- | --- |
| `GET /` | 200, `text/html; charset=utf-8`, CSP, `nosniff`, `no-referrer`, `no-store` |
| `GET /static/app.js`, `/static/app.css` | 200 with the right content types |
| `GET /static/../handler.py` | 404 |
| Replay `morning_fog_v1`, delay 4 | 200 `comparison_available`, selected `d+3`, route provider `fixture`; 0.26 s client-side |
| Live `delhi_agra`, delay 4 | 200 `no_material_benefit` (`BASELINE_NEAR_BEST`), 5 candidates; 3.89 s client-side; summary: route 3054 ms, weather 587 ms, total 3679 ms, 1 route call, 1 weather call, 11 bins, `Core` |
| Coordinate keys in the live body | none found |
| Stage throttles (`get-stages`) | `$default` auto-deploy; default 5 rps / burst 10; `POST /analyse` 1 rps / burst 3 |
| Routes | `GET /`, `GET /static/{file}`, `POST /analyse` |
| Function | `python3.14`, x86_64, 512 MB, 25 s, `handler.lambda_handler`, no VPC, env `LIVE_ENABLED=true`, `WEATHER_MODEL=ecmwf_ifs`, log group `/aws/lambda/drishtiroute-api` |
| Reserved concurrency | none (parameter 0; account quota 10, see Gate C) |
| IAM (TC-063) | Managed `AWSLambdaBasicExecutionRole` plus one inline statement: Allow `geo-routes:CalculateRoutes` on `arn:aws:geo-routes:ap-south-1::provider/default`. Nothing else. |
| Log group (part of TC-064) | `/aws/lambda/drishtiroute-api`, retention 7 days; one `request_summary` line per request, no bodies, coordinates or payloads |
| Cold start | `Init Duration` 200.84 ms on the first (static) request (n = 1) |

TC-061 (signed-out **browser**, desktop and 360 px) is the owner's manual check and is still open.

## T-52 cloud controls (19 Dec 2026, 09:40–09:43 IST)

Built from `de7baa9` (includes the T-53 contrast fix) and deployed twice: with the kill switch on, then restored. Tag `deploy-20261219-0942`.

| Test | Check | Result |
| --- | --- | --- |
| TC-065 kill switch | `sam deploy --parameter-overrides LiveEnabled=false ReservedConcurrency=0` (09:40:44 → 09:42:07 IST); env read back `LIVE_ENABLED=false` | Live POST: **503 `LIVE_DISABLED`**, `retryable: false`, mode `live`. Replay POST: 200. |
| TC-065 restore | `sam deploy` with `samconfig.toml` (09:42:23 → 09:42:53 IST); env read back `LIVE_ENABLED=true` | Live POST: 200 `no_material_benefit`, 1 route call, 1 weather call, 3641 ms, cold start, `Core` |
| TC-062 throttle | 10 parallel replay POSTs to `/analyse` (n = 1 burst) and 1 more straight after | **5 × 200, 5 × 429**, then the follow-up also 429. Body `{"message":"Too Many Requests"}`, `content-type: application/json`. The UI takes its 429 branch for this body ("Too many requests", retryable), since the body has no `status` field. |
| TC-062 throttled requests never reach Lambda | `request_summary` lines from 09:40 to 09:43 IST | 9 lines: 6 replay 200 (5 burst + 1 kill-switch check), 1 live 503, 1 live 200, 1 static. No line for any 429. |
| TC-063 IAM | Function role read back | Managed `AWSLambdaBasicExecutionRole` plus one inline statement: Allow `geo-routes:CalculateRoutes` on `arn:aws:geo-routes:ap-south-1::provider/default`. Nothing else. |
| TC-064 logs | Log group and contents | `/aws/lambda/drishtiroute-api`, retention **7 days**. Application output is only `request_summary` JSON lines (keys: type, request_id, mode, id, max_delay_hours, status, error_code, http_status, route/weather calls, retries, timings, cold_start, bin_count, pricing_bucket); no bodies, coordinates, provider payloads, IPs or headers. |
| TC-079 budget | `describe-budgets` | `drishtiroute-monthly-5usd`, 5 USD monthly; actual spend so far 0.0 USD |

The burst is one sample; HTTP API throttles are targets rather than guaranteed ceilings, so the 200/429 split can vary.
