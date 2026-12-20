# Demo video script (T-83), as rendered

The demo video is **2:57** long (177.1 s), under the 3:00 limit. It is 1920 × 1080 at 30 fps, with a narrated audio track, burned-in captions and a separate `.srt` file. It was rendered outside the repo because it is a build output, not source.

**How it was made:**

- **App scenes:** a screen recording of the deployed URL in a fresh browser profile, so no sign-in or cookies. It shows the archived replay at 4 h and 2 h, the segment strip, and one real live request for Delhi → Karnal.
- **AWS scenes:** real AWS CLI output with the account ID masked. The console is not shown.
- **Cards:** HTML cards for the title, problem, architecture, AWS and results. Every figure on them comes from [docs/evidence/](../evidence/).
- **Voice-over:** synthetic narration made with Piper text-to-speech (en_GB "cori" voice, trained on public-domain LibriVox recordings), generated on the build machine. See the AI disclosure in the [README](../../README.md#ai-coding-tool-disclosure).
- **Sync:** where a spoken line runs longer than the on-screen action, the frame is held still until the line ends. Recorded motion is never sped up. The holds add 8.5 s across the app section.

**Wording rules:**

- say "low visibility (model)" or "modelled visibility", never "fog detected";
- never say "safe", "unsafe", "risk" or "probability";
- always call the replay a replay, and never present it as live data or as Amazon Location output.

## Timeline and narration

The captions match the narration. A few spoken lines differ slightly in wording from their captions, for pronunciation or length.

| Time | Screen | Narration |
| --- | --- | --- |
| 0:00 | Title card | "DrishtiRoute. Leave now, or wait for the low visibility to clear? It compares departure times by modelled low-visibility burden, along a real road route." |
| 0:10 | Problem card | "For a flexible drive, the real question is when to leave, not just whether it is foggy now. That means matching when you reach each part of the road with the forecast for that place, at that hour. And the answer must hold up if the trip runs faster or slower, and say so when waiting won't clearly help." |
| 0:27 | App: landing page | "Here is the live app on AWS. Pick a route and how long you can wait, or run a labelled replay." |
| | Replay: **Fog night, 30 Dec 2025**, delay **Up to 4 h** | "The replay uses archived ECMWF model output for the fog night of thirty December, twenty twenty-five." (Caption adds: not observations; hand-drawn route.) "Leaving at 6 a.m., the worst case is 178.6 equivalent kilometres. Waiting four hours brings it to zero." |
| | Fog Exposure Frontier chart | "This is the Fog Exposure Frontier. Each departure is tested at 0.8, 1 and 1.2 times the travel time; the band is that range. A later departure is picked only if its worst case sits within the tolerance line of the best." |
| | Segment strip: **Leave now**, then **+4 h** | "Leaving at six, every segment is below 200 metres of modelled visibility. Four hours later, every segment is at or above 1,000 metres." |
| | Replay again with **Up to 2 h** | "It can also say no. With a two-hour budget, the nominal case looks better at plus two hours. But a faster trip reaches the fog sooner. The worst case barely improves, so no later departure is suggested." |
| | Live: **Delhi → Karnal**, then the provenance panel | "Live mode makes one Amazon Location route call, and one batched ECMWF forecast request to Open-Meteo, fetched now. The live result for Delhi to Karnal: no material benefit from waiting. Provenance lists the route source, fetch times, model run time, segments, tolerance, the rule, and every warning." |
| 1:52 | Architecture card | "Under the hood, it is one Python Lambda behind an API Gateway HTTP API, deployed with AWS SAM. Amazon Location Routes is called with the function's IAM role. There is no API key, and the route is used in memory only." |
| 2:08 | AWS CLI: SAM stack and Lambda configuration | "This is real AWS command line output, with the account ID masked: the SAM stack, and the Lambda configuration." |
| 2:16 | AWS CLI: gateway throttles and IAM policy | "The gateway allows one request per second on the analyse route, and the role may only call CalculateRoutes." |
| 2:23 | AWS CLI: log line and budget | "Each request writes one summary log line, with no coordinates and no payloads, and a five-dollar budget alarm is set." |
| 2:31 | Results card | "1,062 tests pass with the network blocked. The warm live server median is 1.24 seconds, over ten runs. Every live run so far found no material benefit, since the forecast was clear. Every figure is in the repo's evidence folder." |
| 2:48–2:57 | Closing card | "DrishtiRoute is a planning aid, built on AWS. It shows model output, not observations, and it is not for use while driving." |

The live result is whatever the forecast said at recording time. The recorded run returned "No material benefit from waiting". If the video is ever re-recorded and the result differs, rewrite that line to match the screen.

## Before uploading (owner)

- Watch it once with sound, and check that the voice is clear and in step with the screen.
- Upload as **Unlisted** or **Public**, with the `.srt` as the subtitle track. Put "Narration: synthetic voice (Piper TTS)" in the description.
- Open the link in a signed-out window, and check that it plays with audio.
- Put the link in the README (next to the live URL) and in the submission form.
