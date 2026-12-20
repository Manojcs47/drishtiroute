# DrishtiRoute

**Should I leave now, or wait for the fog to lift?** DrishtiRoute compares departure times for a winter drive from Delhi to Agra or Karnal. It scores each departure by its **modelled low-visibility burden**: how much of a real road route you would drive while a weather model expects visibility below 1 km.

- It tests every candidate departure under three travel-time assumptions: 0.8×, 1.0× and 1.2× the route's duration.
- It follows an explicit rule that either picks a departure or declines to.
- It shows where every number came from.

**Live:** <https://2nobr56iu7.execute-api.ap-south-1.amazonaws.com/> (AWS `ap-south-1`; throttled; may be taken down after judging)

**Demo video (2:57):** <https://youtu.be/YtnniIvUpmo> (captioned; the narration is a synthetic voice, see the [AI disclosure](#ai-coding-tool-disclosure))

> Planning aid only. Not a navigation aid and not a safety assessment; do not use while driving. Visibility values are **weather-model output, not observations**. Follow official advisories.

Built solo for WeMakeDevs × AWS Winter Hacks (December 2026).

![DrishtiRoute result for the archived fog-night replay: leaving at 06:00 IST has a worst-case burden of 178.6 equivalent km; waiting 4 h brings it to 0.0, shown on the Fog Exposure Frontier chart](docs/images/result-archived.png)

*Above: the archived fog-night replay (30 Dec 2025). The visibility is archived ECMWF IFS model output, **not observations**. The route is an approximate corridor drawn by hand, **not Amazon Location output**. A [phone-width view](docs/images/phone-archived.png) of the same result is also available.*

---

## Contents

- [The problem](#the-problem)
- [What it does](#what-it-does)
- [Try it](#try-it)
- [Architecture on AWS](#architecture-on-aws)
- [The method](#the-method)
- [Measured results](#measured-results)
- [Limitations](#limitations)
- [Costs and controls](#costs-and-controls)
- [Run, test and deploy](#run-test-and-deploy)
- [Repository layout](#repository-layout)
- [Data, attributions and third-party notices](#data-attributions-and-third-party-notices)
- [AI coding-tool disclosure](#ai-coding-tool-disclosure)
- [License](#license)

## The problem

In December and January, dense fog forms overnight across north India and lifts during the morning, at different times in different places. A traveller with a flexible 2–5 hour drive has a real choice: leave now, or wait a few hours.

City forecasts describe a place on a day. They don't answer the traveller's question:

> If I leave at 06:00 instead of 09:00, how much of my route will I drive in low visibility, and is waiting actually worth it?

Answering it means combining when you reach each part of the road with the forecast for that place at that hour. The answer also has to hold up when the drive runs faster or slower than planned, and be honest when waiting won't help.

## What it does

1. Gets one real road route from **Amazon Location Service** (Routes V2).
2. Splits the route into 4–16 equal-distance segments and works out when a traveller reaches the midpoint of each one.
3. Makes one batched request for **hourly visibility forecasts** at all midpoints: the ECMWF IFS model, via Open-Meteo. A second, best-effort request reads the model's latest run time for the provenance panel; if it fails, the panel says "run time unavailable" and the result is unchanged.
4. For each departure (now, +1 h, … up to your delay budget of 0–6 h), computes a distance-weighted **low-visibility burden** in *equivalent km*.
   - It does this at 0.8×, 1.0× and 1.2× of the route's travel time.
5. Picks the **earliest departure whose worst-case burden is within a small tolerance of the best**. Otherwise it says why it won't pick one.
6. Draws the **Fog Exposure Frontier**: each departure's burden as a stress band from the 0.8× to the 1.2× value, with the selected departure ringed. A per-segment strip shows where the burden comes from.

Every response has exactly one status:

| Status | Meaning |
| --- | --- |
| `comparison_available` | A later departure lowers the worst-case burden by more than the tolerance. |
| `no_material_benefit` | Leaving as planned is within the tolerance of the best option, so it does not suggest waiting. |
| `insufficient_data` | Some forecast values are missing, so no departure is ranked. |

A provenance panel lists the route source, weather model, fetch times, segment sizes, tolerance, rule and algorithm version. A warnings list states each caveat that applies.

## Try it

Open the live URL above. Two modes are available.

- **Replay** uses a fixed, labelled scenario. It makes no external calls and is deterministic.
  - *Morning fog clearing (synthetic):* an 80 km scenario written by hand to demonstrate the method.
  - *Fog night, 30 Dec 2025 (archived model output):* real archived ECMWF IFS visibility for that morning, along an approximate Delhi → Agra corridor drawn by hand. These are stitched short-lead forecasts, **not observations**.
- **Live** calls Amazon Location and Open-Meteo now for the Delhi → Agra or Delhi → Karnal corridor.
  - You choose a planned start up to 12 h ahead and a delay budget of 0–6 h.
  - If the forecast shows no visibility below 1 km, the honest answer is `no_material_benefit`. That is the result every live run recorded on 19 and 20 Dec 2026 (see [Measured results](#measured-results)).

![Segment strip for the 06:00 departure in the archived replay: all ten segments are below 200 m modelled visibility](docs/images/segments-archived.png)

*"Where the burden comes from" for the 06:00 departure in the same replay: every segment is below 200 m of modelled visibility when you would reach it. Picking +4 h in the app shows every segment at or above 1,000 m.*

The API is also usable directly:

```bash
curl -s -X POST https://2nobr56iu7.execute-api.ap-south-1.amazonaws.com/analyse \
  -H 'content-type: application/json' \
  -d '{"mode":"replay","scenario_id":"archived_fog_2025_12_30","max_delay_hours":4}'
```

The request and response contract, including every error code, is in [docs/05](docs/05-api-specification.md).

## Architecture on AWS

```mermaid
flowchart LR
  user["Browser"] -->|"HTTPS"| api["API Gateway HTTP API ($default stage, throttled)"]
  subgraph acct["AWS account, ap-south-1 (one SAM stack)"]
    api --> fn["Lambda drishtiroute-api (Python 3.14, 512 MB, 25 s)"]
    fn --> lg["CloudWatch Logs (7-day retention)"]
    role["IAM role: geo-routes:CalculateRoutes + basic logging"] -.-> fn
  end
  fn -->|"CalculateRoutes (SigV4)"| loc["Amazon Location Service Routes V2"]
  fn -->|"HTTPS, one batched request + best-effort run-time lookup"| om["Open-Meteo forecast API (ecmwf_ifs)"]
```

The page, its static files and the API all come from one origin: `GET /`, `GET /static/{app.js|app.css}` and `POST /analyse`.

| AWS service | What it does here |
| --- | --- |
| **Amazon Location Service (Routes V2)** | One `CalculateRoutes` call per live analysis: car, no traffic, no alternatives, signed with the function's IAM role. No API key. The route is used in memory and never stored, logged or returned as geometry ([AWS Service Terms §82](https://aws.amazon.com/service-terms/)). |
| **AWS Lambda** | One function holds the HTTP handler, input validation, request deadline, both provider adapters and the scoring core. Dependencies are `boto3` and `botocore` only; everything else is the standard library. |
| **Amazon API Gateway (HTTP API)** | The public HTTPS edge, with stage throttles: 5 requests/s (burst 10) by default and 1 request/s (burst 3) on `POST /analyse`. |
| **Amazon CloudWatch Logs** | Exactly one `request_summary` JSON line per request: mode, status, timings, call counts and cold start. No bodies, coordinates, IPs, headers or provider payloads. Retention is 7 days. |
| **AWS IAM** | The execution role may only call `geo-routes:CalculateRoutes` on `arn:aws:geo-routes:ap-south-1::provider/default`, plus basic logging. Deploys use a non-root IAM user. |
| **AWS CloudFormation / SAM** | [template.yaml](template.yaml) defines the whole stack. It includes a `LiveEnabled` kill switch: set to `false`, live requests return 503 `LIVE_DISABLED` while replay keeps working. |
| **AWS Budgets** | A US$5 monthly budget with email alerts (set up in the console, outside the stack). |

Deliberately not used: databases, application S3, CloudFront, VPC/NAT, Bedrock or any runtime AI, and Maps/Places API keys. The app stores nothing. That is a product choice, and §82 also limits storing route data. Design details are in [docs/04](docs/04-system-design.md) and [docs/06](docs/06-aws-architecture.md).

## The method

Full pseudocode, worked oracle and correctness arguments: [docs/04 §5](docs/04-system-design.md).

- **Penalty:**
  - p(v) = min(1, max(0, (1000 − v) / 1000)) for model visibility v in metres.
  - A km driven at 0 m counts as 1 equivalent km, a km at 500 m as 0.5, and a km at 1000 m or more as 0.
  - The 1000 m cutoff is the WMO fog threshold. This is a product heuristic, **not** a risk model.
- **Segments:** N = clamp(ceil(km / 20), 4, 16) equal-distance bins. Each bin's visibility comes from the forecast at its midpoint, interpolated linearly in time. Gaps longer than 1 h count as missing, and nothing is extrapolated.
- **Burden:** for each departure and each multiplier s ∈ {0.8, 1.0, 1.2}, the sum over bins of bin km × p(visibility at departure + s × midpoint time).
  - The worst case is the largest of the three.
  - The multipliers are engineering stress scenarios, not probabilities.
- **Selection:** tolerance ε = max(1 equivalent km, 2% of route km).
  - The tool picks the **earliest** departure whose worst case is within ε of the best worst case.
  - If that is "leave as planned", the result is `no_material_benefit`.
  - Any missing value gives `insufficient_data`.
- **No tuning:** the cutoff, ε and the multipliers were fixed before any data was seen, and they have not been changed to produce a benefit.

## Measured results

Everything below was measured on 19 and 20 Dec 2026 with the stated sample sizes. Raw records with times are in [docs/evidence/](docs/evidence/). None of these are estimates.

### Correctness

- 1,062 automated tests pass (`pytest -q`, network blocked; 20 Dec). Four more live tests are opt-in.
- Line coverage is 99% for the pure core `src/core` (266 statements, 3 missed) and 97% for all of `src`.
- A hand-worked oracle (`morning_fog_v1`) and invariant tests pin down the algorithm.
- The archived replay matches a separate brute-force evaluator in the test suite, for every delay budget from 0 to 6 h.
- 600 seeded fuzz requests produced no 500s and no stack traces. Every rejected request made zero provider calls.

### Latency

Deployed stack, client on a home connection in India, cold starts forced; times in ms. Replay was measured on 19 Dec; live was re-measured on 20 Dec after the run-time lookup was added.

| Mode | Kind | n | Client median / max | Server total median / max |
| --- | --- | --- | --- | --- |
| Replay | cold | 3 | 824 / 1017 | 2 / 3 |
| Replay | warm | 10 | 228 / 651 | 1 / 1 |
| Live | cold | 3 | 4810 / 5007 | 4283 / 4312 |
| Live | warm | 10 | 1554 / 1602 | 1238 / 1254 |

The cold live time is dominated by the first Amazon Location call in a new execution environment (about 3.2 s, against 0.15 s warm). Weather takes about 0.5–0.6 s. The best-effort run-time lookup adds about 0.5 s: before it existed, the warm live server median was 722 ms (n = 10, 19 Dec). Every request stayed far inside the 18 s internal deadline.

### Live forecasts on 19 and 20 Dec 2026

- **Runs:** on 19 Dec, 3 single-request live runs and 13 latency samples; on 20 Dec, 6 single-request live runs (3 Delhi → Agra, 3 Delhi → Karnal) and 13 latency samples. All returned `no_material_benefit` with full data coverage.
- **Visibility:** the ECMWF IFS forecast showed no visibility below 1 km on the route through about 07:00 IST on 20 Dec. In the three recorded 19 Dec runs the lowest modelled value was 3.6 km; in the six 20 Dec runs it was 4.4 km. Every burden was 0. Visibility was not recorded for the latency samples.
- **Interpretation:** this is the abstention path working as designed. Nothing was tuned to make a benefit appear.

### Archived fog night

30 Dec 2025, archived model output, 191 km corridor drawn by hand, ε = 3.8:

| Delay budget | Result | Worst-case burden: baseline → selected (equivalent km) |
| --- | --- | --- |
| 0–2 h | `no_material_benefit` | 178.6 → 178.6 |
| 3 h | `comparison_available`, +3 h | 178.6 → 43.1 |
| 4–6 h | `comparison_available`, +4 h | 178.6 → 0.0 |

At a 2 h budget, a rule that looked only at the nominal (1.0×) travel time would pick +2 h, because its nominal burden is 18.3 equivalent km lower. The worst-case rule declines:

- The fog lifts during that trip.
- At 0.8× the driver reaches the fog sooner, and the burden is 176.3, only 2.3 below leaving on time.
- That gap is inside the tolerance.

This is one night on one route drawn by hand. It illustrates the rule; it is not an accuracy claim ([evaluation.md](docs/evidence/evaluation.md)).

### Operations and security

On the deployed stack:

| Check | Result |
| --- | --- |
| Throttle | One burst of 10 parallel `POST /analyse` gave 5 × 200 and 5 × 429. The 429s never reached Lambda. |
| Kill switch | `LiveEnabled=false` made live return 503 `LIVE_DISABLED` while replay kept working. Restoring it brought live back. |
| IAM | The role holds only `geo-routes:CalculateRoutes` on `provider/default`, plus basic logging. |
| Browser checks | Headless Chrome, 1280 px and 360 px: 0 Content Security Policy violations. |
| Accessibility | At both widths, under both OS colour-scheme settings (the UI uses one dark theme since the 20 Dec redesign): 0 text runs below WCAG AA contrast (minimum 6.6:1), 0 unnamed controls, and a keyboard-only pass. |
| Repo audit | No credentials, account IDs or captured Amazon Location data in the files or the git history. |

Details: [gates.md](docs/evidence/gates.md), [security.md](docs/evidence/security.md), [accessibility.md](docs/evidence/accessibility.md), [live-smoke.md](docs/evidence/live-smoke.md) and [repo-audit.md](docs/evidence/repo-audit.md).

## Limitations

- **Model output, not observations.** ECMWF IFS visibility comes from grid cells about 9 km across. Local fog patches can be missed. Low model visibility may also mean haze or smog.
- **Midpoint sampling.** Each segment is about 17–20 km, and fog inside a segment but away from its midpoint is not seen.
- **Timing is approximate.** Amazon Location's duration ignores traffic (2.71 h for 212.7 km), which is optimistic for Delhi. The 1.2× stress case (about 3.25 h) is closer to typical conditions. Speed is assumed constant within each route leg, and the route is fixed.
- **Hourly candidates only.** The true best departure can fall between whole hours.
- **The tolerance hides small gains.** Differences under 1 equivalent km, or under 2% of the route, are treated as no benefit.
- **The model run time is best-effort.** It is read from an undocumented Open-Meteo metadata file and is the latest run when fetched; a new run can land between the two requests. If the lookup fails, the UI says "run time unavailable".
- **Two live corridors** (Delhi → Agra, Delhi → Karnal); no free-text places. The archived replay route is drawn by hand through town centres, assumes 70 km/h, and is not Amazon Location output.
- **Forecast licence.** Open-Meteo's free API is for non-commercial use and has no availability guarantee. If it is down, live returns a coded error and replay still works.
- **Accessibility testing was automated only.** It used headless Chrome; no real screen-reader pass or real-phone test has been done.
- **Not validated against accidents or observed fog.** The burden is a planning heuristic. It is not a probability of anything.

## Costs and controls

- **Spend to date:** the AWS budget reported **US$0.00** actual spend for the month on 19 Dec 2026. It was last refreshed at 08:15 IST and does not include taxes.
- **Free Tier coverage:** expected use is within the Free Tier allowances for Lambda, API Gateway and CloudWatch, and for Amazon Location's 10,000 Core routes a month (first 3 months, account-dependent).
- **Expected cost:** the target for the whole event is US$5 or less. The full estimate is in [docs/06 §5](docs/06-aws-architecture.md).
- **Controls:**
  - stage throttles;
  - one Amazon Location call per live analysis, and none for replay;
  - an 18 s internal deadline with bounded retries;
  - input limits: body ≤ 4 KB, allowlisted IDs, delay 0–6 h, start ≤ 12 h ahead;
  - the `LiveEnabled` kill switch;
  - 7-day log retention;
  - the US$5 budget alert;
  - `sam delete` after judging.

## Run, test and deploy

Prerequisites: Python 3.14, [uv](https://docs.astral.sh/uv/) (or pip), AWS CLI v2 and SAM CLI. Tested with AWS CLI 2.44.5 and SAM CLI 1.175.0.

```bash
uv venv --python 3.14 .venv && source .venv/bin/activate
uv pip install -r requirements-dev.txt

# Tests: the default suite blocks the network
ruff check src tests tools
pytest -q

# Local app, replay only (no AWS needed): http://127.0.0.1:8000
LIVE_ENABLED=false python tools/dev_server.py
```

Live mode, locally or in the opt-in live tests, needs an AWS profile with `geo-routes:CalculateRoutes`. Credentials stay in `~/.aws`; none are read from the repo.

```bash
cp .env.example .env            # profile name, region, flags; no secrets
set -a; source .env; set +a
python tools/dev_server.py      # live + replay
pytest -m live                  # real AWS and Open-Meteo calls; opt-in
```

Deploy (uses [samconfig.toml](samconfig.toml): stack `drishtiroute`, region `ap-south-1`):

```bash
export AWS_PROFILE=<your non-root profile>
sam validate --lint
sam build && sam deploy
# Kill switch:  sam deploy --parameter-overrides LiveEnabled=false ReservedConcurrency=0
# Teardown:     sam delete --stack-name drishtiroute --region ap-south-1
```

Post-deploy checks and rollback are in [docs/06 §4](docs/06-aws-architecture.md).

## Repository layout

```text
src/                 Lambda code (the SAM CodeUri)
  core/              pure algorithm: route normalisation, sampling, interpolation, scoring, selection
  adapters/          Amazon Location and Open-Meteo clients (the only provider code)
  handler.py         HTTP routing, validation, deadline, logging
  config.py          the only module that reads the environment
  fixtures/          replay scenarios (one synthetic, one archived model output)
  web/               index.html, app.js, app.css: vanilla JS, SVG built by hand, strict CSP
tests/               unit, contract, integration and opt-in live tests
tools/               dev-only: dev server, gate probes, fixture capture, latency and browser checks
docs/                specification, design, API, AWS architecture, tests, risks, sources;
                     evidence/ (measured results), images/ (screenshots), submission/ (video script, write-up draft)
docs/evidence/       measured results with dates and sample sizes
template.yaml        the SAM stack
```

## Data, attributions and third-party notices

- **Weather:** data by [Open-Meteo.com](https://open-meteo.com/), licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The model is ECMWF IFS.
  - The archived replay uses the Open-Meteo Historical Forecast API.
  - Its fixture, `src/fixtures/archived_fog_2025_12_30.json`, is labelled with its source and capture time.
- **Routing:** [Amazon Location Service](https://docs.aws.amazon.com/location/latest/developerguide/data-attribution.html), whose data-attribution page is linked from the app footer. No Amazon Location output is stored in this repository or anywhere else.
- **Test data:** every route and forecast in `tests/data/` is written by hand.
- **Software:** the Lambda bundles `boto3` and `botocore` (Apache-2.0) and their own dependencies. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## AI coding-tool disclosure

This project was built with an AI coding assistant: **Claude Code** (Anthropic), using Claude Opus models.

- **What the assistant did:**
  - drafted the planning documents in `docs/` from the owner's research and decisions;
  - wrote most of the code, tests, tools and evidence write-ups;
  - ran the commands that produced the recorded measurements;
  - scripted, recorded and assembled the demo video.
- **What the owner did:**
  - chose the project and scope;
  - set up and controls the AWS account;
  - approved each gate, scope change and deploy;
  - made the decisions recorded in [TASKS.md](TASKS.md);
  - ran the manual browser checks.
- **Commit trailers:** the first 11 commits (18–19 Dec) were made with a `Co-Authored-By: Claude` trailer. On 19 Dec 2026 at 07:49 IST the first 18 commits were rewritten to remove those trailers and edit message wording, then force-pushed. Code, authors and dates are unchanged, and the originals remain viewable by commit ID (for example `ce6aaec`). Later commits omit the trailer at the owner's request. This disclosure covers the whole repository.
- **Synthetic voice-over:** the demo video's narration is computer-generated, not a human voice. It was synthesized on the build machine with [Piper](https://github.com/OHF-Voice/piper1-gpl) text-to-speech using the en_GB "cori" voice, which was trained on public-domain LibriVox recordings. No script text was sent to an online service.
- **No AI at runtime:** the deployed app makes no calls to any AI model.
- **Measurements:** every figure in this README comes from a real run recorded in [docs/evidence/](docs/evidence/), with its date and sample size.

## License

[MIT](LICENSE) © 2026 Manojcs47. Third-party components keep their own licences ([THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
