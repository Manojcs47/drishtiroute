# 01 — Project selection and constraint analysis

**Status:** Approved planning baseline, 18 Dec 2026 (IST).
**Decision:** Build exactly one project: **DrishtiRoute**.
**Inputs:** `RESEARCH.md` (read in full), official event pages, AWS and Open-Meteo documentation, a competitor scan, and live read-only Open-Meteo probes run on 18 Dec 2026, 09:38–09:50 IST.

Every source and every probe result is listed in [10-sources-and-assumptions.md](10-sources-and-assumptions.md). This document marks each statement as **Verified (docs)**, **Verified (probe)**, **Assumed** or **Unknown**.

---

## 1. Event facts

| Topic | Fact | Status |
| --- | --- | --- |
| Start | Thu 17 Dec 2026, 08:00 IST | Verified (docs) |
| Deadline | "Submissions close at midnight on Sunday, December 20" (FAQ) and "The form closes at midnight IST" (overview). We read this as **Mon 21 Dec 2026, 00:00 IST**. | Verified (docs). Exact instant is **Unknown**; confirm on the form. |
| Remaining time | At 09:50 IST on Fri 18 Dec there are **62 h 10 min** of wall-clock time left. After sleep and meals, that is about **34 focused hours**. | Computed |
| Internal hard stop | **Sun 20 Dec, 20:00 IST**. This leaves a 4 h buffer, but only under our reading of the deadline. | Decision |
| Theme | "Build for winter, run it on AWS". Examples include "help someone get home through the fog". | Verified (docs) |
| Judging criteria | Idea and impact; Built on AWS; Design and usability; Execution ("One feature that runs beats five that almost do"); Demo video (3 min). No weights are published, and scores are not published. | Verified (docs) |
| How judging works | There is no live demo and no call. Judges score only the submission. Local and deployed projects "are scored with the same care". | Verified (docs) |
| AWS requirement | Using AWS is mandatory to win a prize, and the **video must show it**. Naming AWS only in the write-up is not enough. AWS open-source tools such as SAM CLI count, as do AWS cloud services. | Verified (docs) |
| Credits | New AWS accounts get up to US$200 in Free Tier credits. More credits can be requested from the organisers. | Verified (docs) |
| AI tools | Allowed. You must list them in the write-up. | Verified (docs) |
| Third-party code | Open-source libraries, public APIs and templates are allowed. "Anything you did not write needs a credit and a licence." Judges score what you added during the event. | Verified (docs) |
| Existing projects | "Old projects do not count." **Repo history must match event dates**; a mismatch disqualifies the team. | Verified (docs) |
| Team | Solo or up to 4 people, one submission per team. | Verified (docs) |
| Submission | A public repository, a YouTube video **≤ 3 min** (public or unlisted, checked from a signed-out browser), and a short write-up covering the problem, the build and where AWS fits. | Verified (docs) |
| Prizes | Paid in AWS credits: 1st place US$3,000; 2nd–8th place US$1,000 each. | Verified (docs) |
| Amazon fast-track | Open to university students in India aged 18+, graduating in 2027 or 2028. At most 10 students; "ten is a ceiling, not a promise". Separate from prizes. Leads to a 6-month internship or a full-time role. Eligibility is checked against your registration and Builder Center profile. | Verified (docs) |
| Verification timing | The rules (§06) and the announcement blog say student verification must happen **before** the event. The overview and FAQ say "before or after you submit". | **Conflict.** The owner must confirm now. |
| Judges | 38 listed, mostly SWE, AI, DevOps and data engineers. One listed judge is from Amazon. | Verified (docs) |
| Contact | <contact@wemakedevs.org> | Verified (docs) |

### Constraints that shape the engineering

1. **The video and the repository are the product as judges see it.** Every claim must be visible in a ≤ 3 min recording or readable in the repo.
2. **AWS must appear in the video.** Show the deployed endpoint and a CloudWatch log line. If deployment is impossible, a SAM CLI local invocation that makes a real Amazon Location call is the fallback.
3. **Repo history must start inside the event.** Run `git init` after 17 Dec 08:00 IST (it hasn't been run yet), commit often, and never backdate.
4. **Time is the binding constraint.** About 34 focused hours remain, with at least 20% reserved for integration, deployment validation and submission.
5. **Execution beats breadth.** "One feature that runs beats five that almost do." This justifies a narrow, fully working scope.

---

## 2. Judges, past winners and categories to avoid

- **Judges.** The panel is mostly working engineers and scores only the submission. Expect them to reward visible correctness, honest limits and a clear video.
- **First Commit** (WeMakeDevs × AWS, Sept 2026). Winners were Suraksha (a care agent), Beacon Night Shift (a voice on-call agent) and CampusEvac.
- **Environmental Hacks** (Oct 2026). Track winners were JunkSnap, The Vayu Project and WristHeat. Runners-up included **Dhuaan, "a weather forecast for smoke"**. This shows a forecast-style tool can place.
- **Saturation (our own count, not a published statement).** About half of the named winners and runners-up across recent WeMakeDevs events are agents, copilots or RAG tools.
- **Avoid:** generic chatbots, RAG, LLM wrappers, planners and plain dashboards.
- **Organiser sample ideas.** These are not competitors, but they show what the organisers value. "Fog Mode" is a train-connection risk alert. "Clear Air Window" picks a time and ground for practice using AQI readings, and its stated hard part is comparing stale and distant data. DrishtiRoute is not a copy of either. It shares their emphasis on **handling uncertain, coarse data honestly**.

---

## 3. Competitor landscape

| Product | What it does | Gap DrishtiRoute addresses |
| --- | --- | --- |
| RouteCAST (Pro) | "Best Time to Leave": chooses the departure in the next 12–24 h with the lowest weather severity. | Not fog-specific. No travel-time stress test, no "no material benefit" verdict, no Indian corridors. |
| weatherroute.io (Highway Weather) | Departure assistant that suggests a start time; US and Canada interstates. | No India coverage; not fog-specific. |
| Drive Weather | Departure slider with fog shown; US and Canada. | Manual comparison only; no India coverage. |
| Weather on the Way | Departure slider (Pro) with visibility; 70+ countries. | The user picks the time. No ranking, stress test or abstention. |
| Google Maps (India) | Fog alerts based on user reports (announced Oct 2024). | Reactive. No forecast and no departure advice. |
| NHAI + Jio | Pilot SMS and voice alerts for fog-affected areas (MoU of Dec 2025). | Reactive and operator-limited. No departure comparison. |
| IMD fog portal | Fog warnings by highway segment, per day, for days 1–5. | Day-level only. No route-time integration and no departure tool. |

**Differentiation claim (honest).** "Best time to leave" is **not new**. The defensible combination is:

1. A **distance-weighted low-visibility burden** along a real road route.
2. **North-Indian corridors**, which the incumbents don't cover.
3. A **0.8× / 1.0× / 1.2× travel-time stress test**.
4. An explicit **"no material benefit" or "insufficient data" answer**.
5. A **reproducible decision audit**: every number behind the pick is shown.

We claim nothing beyond that.

---

## 4. Independent validation of RESEARCH.md

| Research claim or decision | Verdict | Evidence and correction |
| --- | --- | --- |
| Use Open-Meteo `models=gfs_seamless` for visibility | **Rejected (critical)** | Verified (probe): GFS returns a constant **24,140 m**, the 15-mile cap, for all 72 h at Delhi and Agra. In the 1 Dec 2025 – 15 Feb 2026 archive, GFS **never went below 1 km** (minimum 9,840 m at Delhi and 4,200 m at Agra). **C1:** use `ecmwf_ifs`. |
| A coarse model may not distinguish departure windows | **Partly resolved** | Verified (probe): ECMWF IFS HRES 9 km had **129 h on 32 days** (Delhi) and **175 h on 28 days** (Agra) below 1 km over the same archive. It shows clear morning-fog clearing gradients (see §5). |
| A useful live example may not exist | **Confirmed for this weekend** | Verified (probe): the ECMWF forecast from 18 Dec 04:00Z to 20 Dec 18:00Z has **no sub-1 km hour** at six corridor points (forward minima 2.3–5.5 km). The live demo will most likely, and correctly, return `no_material_benefit`. |
| A live deployment is required for the AWS objective | **Softened** | The rules score local and deployed projects equally. We still deploy, because a signed-out URL is stronger evidence, but a blocked deploy is no longer fatal. |
| Reserved concurrency of 2 "if the account permits" | **Corrected** | Docs: you can only reserve up to "unreserved minus 100", and new accounts have reduced quotas. **C3:** make it a parameter that is off by default and rely on HTTP API throttles. |
| Python 3.12 | **Adjusted** | Lambda supports python3.12–3.15, and the local interpreter is 3.14.4. **C4:** use `python3.14` with a pinned, bundled boto3. |
| HTML with inline CSS and JS | **Adjusted** | **C6:** serve three files so a strict CSP doesn't need `unsafe-inline`. |
| Error code list | **Extended** | **C5:** add `LIVE_DISABLED` (kill switch) and `INTERNAL` (unexpected error). |
| "No S3" | **Clarified** | **C8:** `sam deploy` uses a managed artifact bucket. That is deployment plumbing, not an application data store. |
| "No archive integration" | **Kept for runtime** | **C9:** add one *static* archived-model replay fixture (CC BY 4.0, attributed) as P1-1. Nothing at runtime touches the archive. |
| Model run time "unknown" | **Improved** | Verified (probe): `/data/ecmwf_ifs/static/meta.json` returns `last_run_initialisation_time`. The endpoint is undocumented. **C10:** use it best-effort (P1-2). |
| Forecast window via `forecast_days=3` | **Adjusted** | Verified (probe): `start_hour` and `end_hour` work. **C2:** request exactly the window needed. |
| Local development loop | **Adjusted** | **C7:** `sam local` needs Docker. A stdlib `tools/dev_server.py` gives a faster loop, and `sam local` stays optional. |
| Algorithm (§8), statuses, abstention, P0 scope | **Kept** | Clarifications are in [04-system-design.md](04-system-design.md) §5. |

---

## 5. Why the live path is still worth building

The archived ECMWF series for the night of 29–30 Dec 2025 shows a real clearing gradient along the corridor. These are stitched short-lead model values, **not observations**:

| IST, 30 Dec 2025 | Delhi | Noida | Gr. Noida | Jewar | Mathura | Agra |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 05:30 | 60 | 100 | 80 | 80 | 60 | 80 |
| 08:30 | 140 | 80 | 80 | 60 | 60 | 80 |
| 09:30 | 7,060 | 260 | 140 | 80 | 60 | 80 |
| 10:30 | 12,160 | 10,960 | 10,960 | 9,160 | 60 | 140 |
| 11:30 | 14,520 | 13,560 | 13,580 | 10,420 | 8,240 | 5,460 |

Values are visibility in metres. When the model forecasts fog, *when* you leave changes how many fogged kilometres you drive. That is the decision DrishtiRoute audits.

---

## 6. Re-scoring the three finalists

This uses the owner's framework, **not** the official rubric, which publishes no weights.

| Criterion (weight) | DrishtiRoute | RaatSahara | FestiveFlow |
| --- | ---: | ---: | ---: |
| Innovation & differentiation (20) | 12 | 12 | 9 |
| Theme alignment & impact (20) | 19 | 16 | 13 |
| Technical depth (15) | 11 | 12 | 12 |
| Implementation feasibility (20) | 17 | 10 | 8 |
| Meaningful AWS integration (10) | 7 | 7 | 6 |
| Demonstration potential (10) | 8 | 6 | 8 |
| Usability (5) | 4 | 3 | 3 |
| **Total (100)** | **78** | **66** | **59** |

- **DrishtiRoute.** The theme fits almost literally ("get home through the fog"). The weather feasibility risk is now backed by evidence for one model, the computation is deterministic and testable, and Amazon Location is a genuine runtime dependency. The weaknesses are that "best time to leave" already exists and that the live forecast this weekend is fog-free.
- **RaatSahara** (shelter capacity matching). There is no real capacity data source, it overlaps the organisers' own "Blanket Run" sample idea, and a concurrent reservation system brings correctness and privacy duties.
- **FestiveFlow** (crowd analytics). It needs calibrated computer vision and rights-cleared footage, and an uncalibrated "safety" signal would be an unacceptable claim.
- **Sensitivity.** DrishtiRoute stays ahead even if feasibility drops to 7/20, for example if Amazon Location is unusable and the build falls back to Lambda plus replay only: 68 against 66. A pivot would not remove RaatSahara's missing-data problem.

---

## 7. Decision and corrections (normative)

**Build DrishtiRoute only.** The other finalists are rejected and must not be implemented.

| ID | Correction | Where it is specified |
| --- | --- | --- |
| C1 | Weather model `ecmwf_ifs` (ECMWF IFS HRES 9 km). No runtime model fallback. `ukmo_seamless` is a documented contingency only, never an automatic switch. | 04 §5, 05, 06 |
| C2 | Weather window via `start_hour`/`end_hour`, set to [floor_hour(d0), ceil_hour(d0 + max_delay + 1.2·T)] in UTC. | 04 §5.4 |
| C3 | SAM parameter `ReservedConcurrency`, default 0 (off). Throttling uses HTTP API route settings. | 06 §3 |
| C4 | Runtime `python3.14`; boto3/botocore pinned and bundled. | 06, 07 |
| C5 | Add error codes `LIVE_DISABLED` (503) and `INTERNAL` (500). | 05 §6 |
| C6 | Static files `/`, `/static/app.js`, `/static/app.css`, served under a strict CSP. | 05 §3 |
| C7 | Local development uses `tools/dev_server.py` (stdlib). `sam local` is optional. | 07 §5 |
| C8 | The SAM managed artifact bucket is deployment plumbing only. | 06 §2 |
| C9 | P1-1: a static archived-model replay of the 29–30 Dec 2025 fog night. | 02, 04 §8 |
| C10 | P1-2: model run time from Open-Meteo metadata, best-effort with a null fallback. | 04 §6, 05 |

**Owner actions before coding** (see [07-implementation-roadmap.md](07-implementation-roadmap.md), task T-00):

1. Confirm Builder Center student verification. If it isn't complete, email <contact@wemakedevs.org>.
2. Confirm the exact submission close time.
3. Confirm the AWS account's billing or credits, and whether it is on the Free or Paid plan.
4. Set a US$5 budget alert.
