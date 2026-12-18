# 10 — Sources, evidence and assumptions

Every claim in docs 01–09 falls into one of four classes:

- **Verified (docs):** read on an official page on 18 Dec 2026.
- **Verified (probe):** observed in a live read-only call, at the time stated.
- **Unverified:** still to be checked at the gates.
- **Design assumption:** an engineering choice.

## 1. Sources

### 1.1 Event (WeMakeDevs × AWS Winter Hacks)

1. Overview, FAQ and judging: <https://www.wemakedevs.org/aws/winter>
2. Rules (last updated 16 Dec 2026): <https://www.wemakedevs.org/aws/winter/rules>
3. Judges: <https://www.wemakedevs.org/aws/winter/judges>
4. Tour page: <https://www.wemakedevs.org/aws>
5. Announcement (7 Dec 2026): <https://www.wemakedevs.org/blogs/announcing-winter-hacks>
6. Past projects: <https://www.wemakedevs.org/aws/first-commit/projects> and <https://www.wemakedevs.org/aws/env/projects>

### 1.2 AWS

7. Boto3 `geo-routes` `calculate_routes`: <https://docs.aws.amazon.com/boto3/latest/reference/services/geo-routes/client/calculate_routes.html>
8. CalculateRoutes API reference: <https://docs.aws.amazon.com/location/latest/APIReference/API_CalculateRoutes.html> (not fetched; consult it at T-20 for response units)
9. Amazon Location endpoints and quotas: <https://docs.aws.amazon.com/general/latest/gr/location.html>
10. IAM actions for `geo-routes`: <https://docs.aws.amazon.com/service-authorization/latest/reference/list_geo-routes.html>
11. Routes pricing buckets: <https://docs.aws.amazon.com/location/latest/developerguide/routes-pricing.html,> plus <https://aws.amazon.com/location/pricing/>
12. AWS Service Terms §82 (Amazon Location; last updated 4 Dec 2026): <https://aws.amazon.com/service-terms/>
13. Data attribution: <https://docs.aws.amazon.com/location/latest/developerguide/data-attribution.html>
14. Lambda runtimes: <https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtimes.html.> Python: <https://docs.aws.amazon.com/lambda/latest/dg/lambda-python.html>
15. Lambda concurrency and quotas: <https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html> and <https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html>
16. HTTP API quotas, throttling and Lambda payload 2.0:
    - <https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-quotas.html>
    - <https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-throttling.html>
    - <https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-develop-integrations-lambda.html>
17. SAM resources:
    - <https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-resource-httpapi.html>
    - <https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-resource-function.html>
18. SAM CLI install: <https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html>
19. Pricing and Free Tier: <https://aws.amazon.com/lambda/pricing/,> <https://aws.amazon.com/api-gateway/pricing/,> <https://aws.amazon.com/free/>

### 1.3 Open-Meteo

20. Forecast API: <https://open-meteo.com/en/docs>
21. ECMWF API: <https://open-meteo.com/en/docs/ecmwf-api>
22. Historical Forecast API: <https://open-meteo.com/en/docs/historical-forecast-api>
23. Terms: <https://open-meteo.com/en/terms.> Pricing and limits: <https://open-meteo.com/en/pricing.> Licence: <https://open-meteo.com/en/licence>
24. GFS API: <https://open-meteo.com/en/docs/gfs-api>
25. ECMWF open data: <https://www.ecmwf.int/en/forecasts/datasets/open-data>

### 1.4 Competitors and context

26. weatherroute.io (Highway Weather): <https://weatherroute.io>
27. Drive Weather: <https://driveweatherapp.com>
28. Weather on the Way: <https://apps.apple.com/us/app/weather-on-the-way/id1471394318>
29. RouteCAST: <https://apps.apple.com/app/id6762310429>
30. Google Maps fog and flood alerts (Oct 2024): <https://www.digit.in/news/apps/google-maps-will-now-send-alerts-for-fog-and-floods-gets-ai-features-to-save-your-time-too.html>
31. Google Maps India safety alerts (Nov 2025): <https://blog.google/intl/en-in/products/explore-communicate/google-maps-in-india-keeping-you-informed-with-new-safety-disruption-alerts/>
32. NHAI and Jio fog-alert MoU (Dec 2025): <https://www.autocarpro.in/news/nhai-reliance-jio-sign-mou-for-highway-safety-alert-system-130011>
33. IMD fog warning portal: <https://dss.imd.gov.in/dwr_img/GIS/fogwarningportal/main.html>

### 1.5 Input research

34. `RESEARCH.md` (workspace). It is superseded where [01 §7](01-project-selection.md) says so. Its MoRTH, NHAI and IMD context links are not re-verified here; check them before quoting any of them in the write-up.

## 2. Verified by documentation

| Fact | Source |
| --- | --- |
| Deadline wording "midnight on Sunday, December 20" (IST); start 17 Dec 08:00 IST | 1 |
| Judging criteria, no live demo, local and deployed scored equally, AWS must be shown in the video | 1, 2 |
| Fast-track eligibility (India, 18+, 2027/2028 graduates, ≤ 10 students, separate from prizes); conflict over when verification is required | 1, 2, 5 |
| AI tools allowed with disclosure; third-party code needs a credit and licence; repo history must match the event dates | 2 |
| `calculate_routes` parameters (Origin/Destination as [lon, lat], LegGeometryFormat, LegAdditionalFeatures including Summary, MaxAlternatives 0–5, Traffic.Usage, Key optional with SigV4) | 7 |
| Response contains `Routes[].Summary`, `Legs[].Type`, `Legs[].Geometry.LineString`, `PricingBucket` and `Notices` | 7 |
| Routes endpoint `routes.geo.ap-south-1.amazonaws.com`; quota 100 CalculateRoutes requests per second | 9 |
| IAM action `geo-routes:CalculateRoutes` on `arn:${Partition}:geo-routes:${Region}::provider/default`; no service condition keys | 10 |
| Car without tolls is Core; Tolls or Intermodal is Premium; free tier of 10k Core routes a month for 3 months | 11 |
| §82.4: no storing or caching, except route results for ≤ 30 days with HERE or Esri; attribution must be passed through | 12, 13 (§82 read through a summary, not verbatim) |
| Lambda supports `python3.12` to `python3.15`; `python3.14` deprecation Jun 2029; AWS recommends bundling the SDK | 14 |
| Reserved concurrency ≤ unreserved minus 100; new accounts have reduced quotas | 15 |
| HTTP API integration timeout 30 s (fixed); throttles are "targets"; payload 2.0 field names | 16 |
| ECMWF IFS HRES 9 km provides native visibility; hourly for the first 90 h, then 3-hourly; runs every 6 h; 15-day range | 21 |
| Multi-location requests return a list; `start_hour`/`end_hour` exist; error format `{"error": true, "reason": …}` with HTTP 400 | 20 |
| Free API limits: 600 calls/min, 5,000/h, 10,000/day, 300k/month; non-commercial use only; data licensed CC BY 4.0 with the attribution "Weather data by Open-Meteo.com" | 23 |
| Historical Forecast API stitches the first hours of each model run into one series | 22 |

## 3. Verified by probe

All probes were read-only, free GETs to Open-Meteo on **Fri 18 Dec 2026, 09:38–09:50 IST**. No AWS calls were made.

| Probe | Result |
| --- | --- |
| `gfs_seamless`, `gfs_global`, `gfs025` at Delhi (28.6139, 77.2090) and Agra (27.1767, 78.0081), next 72 h | Constant **24,140 m** at both points (1 distinct value) |
| `ecmwf_ifs` (and `best_match`, which matched it exactly), same points and window | Delhi 5,460–8,800 m (18 distinct values); Agra 2,340–8,880 m (42 distinct values) |
| `ukmo_seamless` | Delhi 18,760–21,640 m; Agra 14,260–19,480 m |
| `icon_*`, `jma_seamless`, `gem_seamless`, `meteofrance_seamless`, `bom_access_global`, `kma_seamless`, `ecmwf_ifs025`, `ecmwf_aifs025`, `gfs013`, `ncep_aigfs025`, `gfs_graphcast025` | `visibility` returned as all-null |
| `cma_grapes_global` | Constant 30,000 m |
| Historical Forecast archive, 1 Dec 2025 – 15 Feb 2026, `ecmwf_ifs` | Delhi: minimum 60 m; **129 h below 1 km on 32 days**; 108 h below 500 m. Agra: minimum 60 m; **175 h below 1 km on 28 days**; 165 h below 500 m. |
| Same archive, `gfs_seamless` | Delhi minimum **9,840 m**; Agra minimum **4,200 m**; **0 h below 1 km** |
| Same archive, `ukmo_seamless` | Delhi 71 h below 1 km on 22 days; Agra 143 h below 1 km on 26 days |
| Archive, 29–30 Dec 2025, six corridor points, `ecmwf_ifs` | 60–140 m everywhere at 05:30–08:30 IST; clearing from Delhi (about 09:30) to Agra (about 11:30–12:30 IST). Table in [01 §5](01-project-selection.md). |
| Forecast for 18 Dec 04:00Z – 20 Dec 18:00Z, six corridor points, `ecmwf_ifs` | **No hour below 1 km.** Minimums: Delhi 5,480; Noida 5,500; Greater Noida 4,680; Jewar 4,620; Mathura 3,600; Agra 2,340 m |
| Past days (`past_days=2`), 17 Dec 02:00Z (07:30 IST) | Noida 220 m; Greater Noida 120 m; Jewar 1,700 m; Delhi 3,740 m |
| Response shape | JSON list in request order; `location_id` absent on element 0 and `1` on element 1; `hourly_units.visibility = "m"`; `utc_offset_seconds = 0`; grid cells offset from the requested points (e.g. Delhi → 28.576, 77.187 for `ecmwf_ifs`) |
| `start_hour=2026-12-18T04:00&end_hour=2026-12-19T03:00` | 24 hourly values, 04:00 to 03:00 |
| Invalid model | HTTP 400 `{"error":true,"reason":"Invalid value: …"}` |
| `/data/ecmwf_ifs/static/meta.json` | `last_run_initialisation_time` 1797530400 (= 2026-12-17T18:00Z); `last_run_availability_time` 1797551813 (= 2026-12-17T23:56:53Z). Undocumented endpoint. |
| Local tooling | Python 3.14.4, git, Docker, Node, pipx and uv present; **AWS CLI and SAM CLI absent** |

Corridor coordinates used in the probes are authored approximate city and town centres, not AWS route output.

## 4. Unverified (checked at the gates or later)

| Item | Gate / task |
| --- | --- |
| Account access to `geo-routes` in ap-south-1 (Free vs Paid plan, IAM) | T-00, T-03 |
| Response units of `Distance` (m?) and `Duration` (s?) | T-03 |
| `LineString` populated for `Simple`; the `VehicleLegDetails.Summary.Overview` paths | T-03 |
| Data provider for ap-south-1 routes (relevant only to the §82 30-day exception, which we don't use) | Not needed |
| Per-1,000 Routes price in ap-south-1 | Pricing page, before T-05 |
| Whether SAM accepts `ThrottlingRateLimit` in `RouteSettings` | T-31 |
| Account concurrency quota | T-05 |
| botocore `total_max_attempts` semantics | T-20 |
| How Open-Meteo counts multi-location calls against limits | Not needed at our volume (≤ 16 points per request) |
| Whether a hackathon entry counts as non-commercial use | Optional email (T-00) |
| Exact submission close time | T-00 |
| Lambda bundled-boto3 cold start | T-80 |

## 5. Design assumptions (transparent choices, not validated thresholds)

| Assumption | Value | Rationale |
| --- | --- | --- |
| Penalty cutoff | 1000 m, linear down to 0 m | WMO fog definition (< 1 km); continuous, so rankings have no jumps |
| Diagnostics thresholds | 500 m and 200 m (strict) | Easy to read; reported, never added together |
| Timing multipliers | 0.8 / 1.0 / 1.2 | Engineering stress scenarios, **not** probabilities |
| Tolerance ε | max(1 equivalent km, 2% of route km) | Stops recommending a wait for tiny modelled gains |
| Bin count | min(16, max(4, ceil(km/20))) | About 20 km bins, a scale comparable to a few 9 km model cells |
| Delay budget | 0–6 h integer, default 4 | Typical morning-fog clearing horizon; bounded compute |
| Planned-start horizon | ≤ 12 h ahead, ≥ now − 5 min | Keeps the window inside ECMWF's hourly 90 h range |
| Internal deadline | 18 s (Lambda 25 s, gateway 30 s) | Leaves a margin for responding |
| Cost target | ≤ US$5 | Fits within the event credits |
| Effort estimates | See [07](07-implementation-roadmap.md) | Engineering judgement, not measured velocity |
