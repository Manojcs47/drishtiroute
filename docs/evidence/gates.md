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

## T-00 account checks (19 Dec 2026, 08:05–08:15 IST)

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

## Gate B (weather), Gate C (cloud)

Not run yet.
