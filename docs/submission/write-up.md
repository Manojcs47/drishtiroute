# DrishtiRoute: submission write-up (draft for T-84)

This is draft text for the submission form. Every figure is from `docs/evidence/` and the README. Adjust the headings to the form's fields.

## Links

- **Live app:** <https://2nobr56iu7.execute-api.ap-south-1.amazonaws.com/>
- **Repository:** <https://github.com/Manojcs47/drishtiroute>
- **Demo video (2:57):** <https://youtu.be/YtnniIvUpmo>

## One line

DrishtiRoute compares departure times for a winter intercity drive in north India by **modelled low-visibility burden** along a real road route. It stress-tests each option at 0.8×, 1.0× and 1.2× travel time, and says plainly when waiting would not help.

## The problem

Dense winter fog repeatedly reduces visibility on north-Indian highways. It forms overnight and clears from mid-morning, at different times in different places. Someone with a flexible drive, such as Delhi → Agra, faces a real trade-off: leave now, or wait a few hours. Weather apps show visibility for a point and an hour. They don't combine *when you reach each part of the road* with *the forecast for that place at that hour*, and they don't say when the difference between options is too small to matter.

## What it does

1. Gets one real road route from **Amazon Location Service (Routes V2)**.
2. Splits the route into 4–16 equal-distance segments and works out when a traveller reaches each one.
3. Fetches hourly **ECMWF IFS** visibility for every segment from Open-Meteo, in one batched request.
4. For each departure from now to +6 h, computes the burden in equivalent km. A km at 0 m visibility counts in full, a km at 500 m counts half, and a km at 1,000 m or more doesn't count.
5. Uses a worst-case rule across the three travel-time scenarios. It picks the earliest departure within a fixed tolerance of the best worst case, or abstains: `no_material_benefit` or `insufficient_data`.
6. Draws the **Fog Exposure Frontier**: each departure's burden as a stress band, with the selected departure marked. A per-segment strip shows where the burden comes from.

There are two modes:
- **Live:** Delhi → Agra or Delhi → Karnal, right now or up to 12 h ahead.
- **Replay:** clearly labelled fixed scenarios, including archived ECMWF output from the fog night of 30 Dec 2025.

## How it uses AWS

- **One Python 3.14 Lambda** behind an **API Gateway HTTP API** in `ap-south-1`, deployed with **AWS SAM** (CloudFormation).
- **Amazon Location Service Routes V2**, signed with the function's IAM role. There is no API key, and one call per live analysis. Route data is used in memory only and never stored or logged.
- **IAM:** least privilege. The role can only call `geo-routes:CalculateRoutes` on the default provider, plus basic logging.
- **API Gateway throttles:** 1 request/s on `/analyse`.
- **CloudWatch Logs:** exactly one structured `request_summary` line per request, with no coordinates or payloads, and 7-day retention.
- **Controls:**
  - a `LiveEnabled` kill switch, verified to return 503 `LIVE_DISABLED` while replay keeps working;
  - a US$5 AWS Budget.
- **Not used:** no database, no S3 for the app, no CloudFront, and no runtime AI. The app is stateless by design.

## Measured results (19–20 Dec 2026)

- **Tests:** 1,062 automated tests pass with the network blocked. Line coverage is 99% for the pure scoring core. A hand-worked oracle and a brute-force cross-check agree for every delay budget.
- **Live latency** (deployed, client in India):
  - warm: median 1.55 s client, 1.24 s server (n = 10);
  - cold: median 4.81 s client (n = 3).
- **Live runs:** every live run on 19–20 Dec returned `no_material_benefit`, because the forecast was clear on both routes, with lowest modelled visibility 3.6–4.4 km. That is the abstention path working as designed. Nothing was tuned to make a benefit appear.
- **Archived fog night (30 Dec 2025):**
  - With a 4 h budget, the worst-case burden falls from 178.6 to 0.0 equivalent km by leaving at +4 h.
  - With a 2 h budget, a nominal-only rule would pick +2 h. The worst-case rule declines, because a faster trip reaches the fog sooner (176.3 against 178.6).
  - This is one night on one hand-drawn route: an illustration, not an accuracy claim.
- **Operations:**
  - a parallel burst of 10 requests gave 5 × 200 and 5 × 429 at the gateway;
  - 0 browser CSP violations;
  - 0 WCAG AA contrast failures at 1280 px and 360 px.

## Honest limitations

- Visibility is **weather-model output on a ~9 km grid, not observations**, and low model visibility can also mean haze or smog.
- Timing uses Amazon Location's no-traffic duration and constant speed within each leg.
- Departures are compared hourly.
- There are two fixed live corridors.
- It is not validated against accidents or observed fog.
- It is a **planning aid only**: not a safety assessment, and not for use while driving.

## What's next

- Compare more than one weather model.
- Add road-weather observations where they are available.
- Support more corridors.
- Compare departures at sub-hourly steps.

## AI coding-tool disclosure

Built solo with an AI coding assistant, **Claude Code** (Anthropic), using Claude Opus models. The assistant drafted the planning docs, wrote most of the code, tests, tools and evidence write-ups, and ran the measurement commands. The owner chose the project and scope, set up and controls the AWS account, approved each gate, scope change and deploy, and made the recorded decisions. The demo video's narration is a synthetic voice (Piper text-to-speech, generated locally). The full disclosure is in the README.
