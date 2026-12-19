# Security evidence (T-51)

Only real, measured results are recorded here, with dates.

## Input fuzzing (19 Dec 2026, n = 600 generated requests)

`tests/integration/test_fuzz.py`, seed `20261219`, runs on every `pytest -q`. The generator mixes:

- random JSON objects over the allowed and unknown keys, with wrong types, huge integers, `-0.0`, `1e308`, control and bidi characters, path-traversal and `<script>` strings, and timestamps with and without offsets or out of range;
- raw bodies: truncated JSON, nesting 500 to 4000 levels deep, `NaN`, duplicate keys, `1e400`, a 4000-digit integer, random Unicode, non-object top levels and over-size padding;
- broken event shapes: missing or non-text bodies, invalid base64, odd `isBase64Encoded` values, non-dict headers, and missing or malformed `requestContext` and `rawPath`.

Result: all 600 cases passed. No 500 responses, every non-200 body had the documented error shape, every 400 was `BAD_INPUT` with zero provider calls, and no traceback text appeared. A companion test confirms that the corpus produces 200, 400 and 404 outcomes.

## Unsafe-code scan (TC-075, static part)

`tests/unit/test_web_sinks.py`: `app.js` has no `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`, `new Function`, string timers, `style` or `on*` attributes set from JS, `javascript:` URLs, `DOMParser` or `createContextualFragment`. `index.html` has no inline script, `<style>`, `style=` or `on*=` attributes, and loads only `/static/` assets plus the empty `data:,` favicon. `app.css` imports nothing external.

## Browser CSP and XSS check (19 Dec 2026, finished before 09:03 IST)

Headless Google Chrome via the DevTools protocol (`tools/check_csp.mjs`) against `tools/dev_server.py` with `LIVE_ENABLED=false`. Each run loads `/` and runs the replay. One run each:

| Run | CSP violations in normal use | Console errors and exceptions | Elements with a `style` attribute | SVGs rendered | Page width |
| --- | --- | --- | --- | --- | --- |
| Desktop, 1280 px | 0 | 0 | 0 | 5 | 1265 (no horizontal scroll) |
| 360 px | 0 | 0 | 0 | 5 | 360 (no horizontal scroll) |
| 1280 px, labels injected | 0 | 0 | 0 | 5 | 1265 |

**Probes the CSP must block** (run after the replay, all three runs):

| Probe | Result |
| --- | --- |
| Inserted inline `<script>` | Blocked (`script-src-elem`); did not run |
| `style="color:red"` attribute | Blocked (`style-src-attr`); not applied |
| Inserted `<style>` element | Blocked (`style-src-elem`) |
| `eval('1')` | **Inconclusive.** Code evaluated through DevTools is exempt from CSP. The CSP has no `'unsafe-eval'`, and the static scan shows `app.js` never calls `eval`. |

**TC-075 browser part.** The `/analyse` response was intercepted, and `route.label`, the scenario `label` and `description`, and the first warning message were replaced with `<script>window.__xss=1</script><img src=x onerror="window.__xss=2">`. The payload appeared on the page as literal text, and `window.__xss` stayed unset.

The deployed stack serves the same handler, CSP and static files; this check ran against the local dev server, not the cloud URL.
