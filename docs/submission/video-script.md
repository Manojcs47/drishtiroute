# Demo video script and shot list (T-83)

Target length is **2:45**, which leaves 15 s of slack under the 3:00 limit. Record at 1280 × 720 or larger, with the browser at 100% zoom. Every number on screen comes from the app or from `docs/evidence/`. Don't say anything the screen doesn't support.

**Wording rules:**
- say "low visibility (model)" or "modelled visibility", never "fog detected";
- never say "safe", "unsafe", "risk" or "probability";
- always call the replay a replay, and never present it as live data or as Amazon Location output.

## Before recording

1. Open <https://2nobr56iu7.execute-api.ap-south-1.amazonaws.com/> in a **signed-out / private** window.
2. In the AWS console (`ap-south-1`), open these tabs in advance:
   - Lambda → `drishtiroute-api` → Configuration;
   - API Gateway → the HTTP API → Throttling;
   - CloudWatch → Log groups → `/aws/lambda/drishtiroute-api`;
   - IAM → the function's execution role → its policy;
   - CloudFormation → `drishtiroute` → Resources;
   - Billing → Budgets → `drishtiroute-monthly-5usd`.
3. Hide or blur the **account ID** in the console header, and any ARN that contains it, before recording, or blur them in the edit.
4. Make **one live request a few minutes before recording**, so the Lambda is warm and the take isn't a cold start. POST `/analyse` is throttled to 1 request a second, so don't double-click.

## Shot list

| Time | Screen | Voice-over (about 150 words a minute) |
| --- | --- | --- |
| 0:00–0:15 | Landing page: the hero and the "How it works" steps | "Every winter, dense fog shuts down visibility on north-Indian highways, usually overnight, and it clears at different times in different places. If your drive is flexible, the real question is: leave now, or wait? DrishtiRoute answers that for one real road route." |
| 0:15–0:40 | Replay panel: choose **Fog night, 30 Dec 2025**, delay **Up to 4 h**, then **Run replay**. Point at the two cards. | "This is a replay of archived ECMWF model output for a real fog night. It's not observations, and the route is drawn by hand. Leaving at 06:00, the worst-case low-visibility burden is 178.6 equivalent kilometres. Waiting four hours brings it to zero." |
| 0:40–1:00 | Frontier chart: hover the markers and trace the band and the tolerance line. | "This is the Fog Exposure Frontier. Each departure is tested at 0.8, 1.0 and 1.2 times the travel time; that's the band. A later departure is picked only if its worst case sits within the tolerance line." |
| 1:00–1:15 | Set the delay to **Up to 2 h** and run the replay again. Show "No material benefit". | "And it can say no. With a two-hour budget, the nominal case looks better at +2 h. But if the trip runs fast you reach the fog sooner, so the worst case barely improves, and DrishtiRoute declines to suggest waiting." |
| 1:15–1:30 | Segment strip: click **Leave now**, then **+4 h**. | "Here's where the burden comes from: every segment below 200 metres of modelled visibility at 06:00, and every segment at or above 1,000 metres four hours later." |
| 1:30–1:55 | Live panel: route **Delhi → Karnal**, delay 4 h, **Analyse live forecast**. Open **How this was calculated**. | "Live mode calls Amazon Location for a real route and Open-Meteo for the ECMWF forecast, right now. *(If the result is no material benefit:)* The forecast on this route is clear right now, so the honest answer is: no benefit from waiting. *(If it suggests a later departure, read the reason sentence aloud instead.)* The provenance panel shows the route source, the model run time, the tolerance and every warning." |
| 1:55–2:30 | AWS console, about 6 s per tab: Lambda config → API Gateway throttles → CloudWatch `request_summary` line → IAM policy → CloudFormation resources → Budget. | "It's one Python Lambda behind an API Gateway HTTP API, deployed with SAM. Amazon Location Routes is called with IAM, with no API key. The stage is throttled. Every request writes exactly one summary log line, with no coordinates and no payloads. The role can only call CalculateRoutes. And a five-dollar budget alarm is in place." |
| 2:30–2:45 | README on GitHub: Measured results, then Limitations. | "Everything is measured, not claimed: 1,062 tests, latency with sample sizes, and the limitations up front. Model output, not observations. A planning aid, not a safety tool. That's DrishtiRoute." |

## After recording

- Check that the length is ≤ 3:00.
- Upload as **Unlisted** or **Public**.
- Open the link in a signed-out window, and check that it plays and the audio is clear.
- Put the link in the README (next to the live URL) and in the submission form.
