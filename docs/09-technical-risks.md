# 09 — Technical risk register

**Scales:**
- Likelihood (L): Low, Med or High.
- Impact (I): Low, Med, High or Critical, judged against *a convincing, on-time submission*.
- The owner is **you** unless stated otherwise. "Claude" means a Claude Code implementation session, under your review.

| ID | Risk | L | I | Trigger / early signal | Mitigation | Fallback |
| --- | --- | --- | --- | --- | --- | --- |
| R-01 | **The live forecast shows no fog during the demo window.** The 18 Dec probe found no hour below 1 km through 20 Dec. | High | Med | Gate B (T-04) and the live smoke tests show every burden at 0 | Present `no_material_benefit` as correct behaviour. Show the provenance. Demo the labelled synthetic replay, plus the archived fog night (P1-1). | Never lower the cutoff or invent fog. Report the flat input as observed. |
| R-02 | ECMWF visibility on Open-Meteo changes or disappears (it replaced GFS after GFS failed, C1) | Low | High | Null series; `UPSTREAM_SCHEMA` | Pin `models=ecmwf_ifs`; validate strictly; coverage gating | Contingency model `ukmo_seamless` (it showed fog events in the archive). Switching requires a code change, docs update and re-test, never an automatic runtime fallback. |
| R-03 | Open-Meteo outage, rate limit or IP block. Lambda egress IPs are shared, so other tenants' traffic may count against the per-IP limits. | Low–Med | High | HTTP 429 or 5xx, timeouts in the logs | One retry on 5xx or timeout; truthful `WEATHER_UNAVAILABLE`; throttled gateway; replay unaffected | Record the demo's live segment when the provider is healthy. Explain any outage honestly in the README. |
| R-04 | **Amazon Location is inaccessible:** Free-plan restriction, region, IAM or an old SDK | Med | High | Gate A AccessDenied or UnknownService | Pinned recent boto3; IAM statement from the docs; ap-south-1 endpoint verified in the docs; upgrade the account plan if needed | Ladder in [07 §11](07-implementation-roadmap.md): replay plus Lambda, disclosed; or another documented region |
| R-05 | Route response schema or units differ from what we assumed (AC-04) | Med | Med | Gate A totals are implausible; fields missing | Gate A prints the key paths and rounded totals before T-20 | Fix the adapter mapping; never guess fields |
| R-06 | Reserved concurrency makes the deploy fail on a new-account quota | Med (if set) | Low | CloudFormation error about unreserved concurrency | Parameter defaults to 0 (C3); check the account settings at Gate C | Leave it off; rely on the gateway throttles |
| R-07 | **Fast-track eligibility:** student verification timing (the event pages conflict) | Unknown | Critical (for the objective) | No verification confirmation | T-00: verify now; email <contact@wemakedevs.org>; keep the reply | Not an engineering problem; escalate immediately |
| R-08 | Misreading the deadline | Low | Critical | Form or FAQ wording | Confirm the exact close; internal stop Sun 20:00 IST | Submit the release candidate early (by Sun 18:00) and update later if the form allows |
| R-09 | Licensing: Open-Meteo is non-commercial and a prize event is not explicitly covered; AWS §82 bars storing data | Low | Med | Provider or organiser query | Attribution everywhere; no Location data persisted or committed; optional email to Open-Meteo | Disclose the usage basis in the README; remove the archived fixture if the licence is questioned |
| R-10 | Public endpoint abuse drives up cost | Low | Med | Budget alert; log spikes | Throttles (1 rps on `/analyse`); kill switch; 7-day logs; budget alert | `LiveEnabled=false`, or `sam delete` |
| R-11 | **Schedule overrun, or solo fatigue** | High | High | A milestone gate is missed by > 1 h | Fixed exit gates; P1 only after the freeze; cut rules; sleep planned | Cut order ([02 §14](02-product-specification.md)); protect the submission buffer |
| R-12 | Grid-cell mismatch: bins snap to the same or a distant cell (about 9 km grid; land-cell selection) | Med | Low | `grid_offset_km` > 10 | Report the offsets; `LARGE_GRID_OFFSET` warning | Accept and label; no correction attempted |
| R-13 | Low visibility comes from haze or smog, not fog, and users or judges misread it | High | Low–Med | Multi-km lows in the forecast | Wording says "low visibility (model)"; `HAZE_NOT_FOG` warning | — |
| R-14 | Cold start with bundled boto3 is slow | Med | Low | First-request latency in TC-067 | 512 MB memory; lazy client creation | Report the measured cold start honestly |
| R-15 | A slow upstream hits the 30 s gateway limit | Low | Med | Timeouts in the logs | 18 s internal deadline; per-attempt timeouts; retries checked against the deadline | `TIMEOUT` coded error |
| R-16 | Competitor overlap lowers the innovation score | High | Med | — | Claim only the defensible combination ([01 §3](01-project-selection.md)); show the stress test and abstention clearly | — |
| R-17 | Repo history mismatch with the event dates (a disqualifier) | Low | Critical | Commits dated before 17 Dec 08:00 IST | `git init` during the event; never backdate or import old code | — |
| R-18 | The video doesn't show AWS clearly (required by the rules) | Med | High | Draft review | The video shows the deployed URL, the SAM stack or Lambda console, and a CloudWatch `request_summary` line | Re-record within the contingency window |
| R-19 | The undocumented `meta.json` endpoint changes (P1-2) | Med | Low | Null run times | Best-effort, with a null fallback | Show "run time unavailable" |
| R-20 | Users or judges read the result as safety advice | Med | High | Wording review | Persistent disclaimer; no safe/unsafe labels; limitations panel; `ADVISORY_ONLY` warning | — |

## Top five to watch

R-11 (time), R-04 (Location access), R-01 (flat live data), R-07 (eligibility) and R-18 (the video must show AWS).
