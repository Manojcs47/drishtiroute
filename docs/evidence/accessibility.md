# Accessibility evidence (T-53: TC-056, TC-059)

Only real, measured results are recorded here, with dates.

## Automated audit (19 Dec 2026, between 09:05 and 09:40 IST; final run just before commit `f3d519e` at 09:40)

`tools/check_a11y.mjs` drives headless Google Chrome through the DevTools protocol against `tools/dev_server.py` (`LIVE_ENABLED=false`). For each configuration it runs the replay, opens every `<details>` and then measures:

- the contrast of every visible text run (HTML and SVG text) against the colours actually painted under it, blending translucent layers;
- horizontal scroll;
- controls with no accessible name in Chrome's accessibility tree.

It then does a keyboard-only pass.

### Contrast, 360 px and labels (TC-059)

Results are from the final run, after the fix below.

| Scheme | Width | Text runs checked | Below 4.5:1 (3:1 for large text) | Lowest ratio | Horizontal scroll | Unnamed controls |
| --- | --- | --- | --- | --- | --- | --- |
| Light | 1280 | 213 | 0 | 5.16 (`p.hint` in the replay panel) | No | 0 |
| Light | 360 | 209 | 0 | 5.16 | No (360 / 360) | 0 |
| Dark | 1280 | 213 | 0 | 5.73 (the "Analyse live forecast" button) | No | 0 |
| Dark | 360 | 209 | 0 | 5.73 | No (360 / 360) | 0 |

Wide tables scroll inside their own `.table-wrap`, which is intended. The page itself never scrolls sideways.

**Fix made.** In the first run, the time line (`.p-sub`) on the pressed candidate button measured **4.37:1 in light mode and 3.85:1 in dark mode**. The secondary grey sits on `--accent-soft`. The pressed button now uses `--text-primary` for that line (`src/web/app.css`).

**Tool correction.** The first run also reported 1.15:1 for some table cells in dark mode at 360 px. Those cells were off-screen inside the scrolling table, where hit-testing returns nothing, so the tool fell back to white. The tool now scrolls such cells into view before measuring. After that correction no table cell failed.

Not measured automatically: the non-text contrast of chart lines and bands (WCAG 1.4.11). The chart colours come from the validated palette used in T-40, and every chart has a table alternative.

### Keyboard (TC-056)

| Check | Result |
| --- | --- |
| Replay started with Tab and Enter only | Yes |
| Tab stops after a replay | 18, in a logical order: results (table toggle, 5 candidate buttons, disclosures), then footer links, then the form controls and buttons |
| Visible focus on every tab stop | Yes: a 3 px outline in `--focus` |
| Tab to an unpressed candidate, then Enter | `aria-pressed` moved to that candidate; the segment caption and segment table both changed |
| ArrowRight in the picker | Focus and selection moved to the next candidate |
| Radio group | One tab stop; the disabled time input is skipped until "Later" is chosen |

Still manual: a real screen-reader pass and checks on a real phone.

## Re-run after the UI redesign (20 Dec 2026, 06:4x IST; committed 06:45)

The UI was restyled into a single dark theme:
- a top bar listing the stack;
- a hero with the question, method figures and the unchanged disclaimer;
- numbered console panels;
- a 4-step "How it works" empty state;
- a compact hero once a result is showing (CSS `:has()`).

Every element ID, the result markup, `app.js` and the chart's validated colour ramp are unchanged. The new panel surfaces sit at the luminance of the palette's validated dark surface.

Setup: `tools/dev_server.py` (`LIVE_ENABLED=false`) and headless Chrome, one run each.

| Check | Result |
| --- | --- |
| `tools/check_a11y.mjs`: contrast, both schemes, 1280 and 360 px | 225 / 218 text runs, **0 failures**, minimum 6.6:1. Both schemes render the dark theme |
| Horizontal scroll, unnamed controls | None at either width |
| Keyboard pass | Replay run by keyboard; 20 tab stops, all with visible focus. Picker: Tab, Enter and ArrowRight all work |
| `tools/check_ui.mjs` (TC-055, 057, 058, 060, TC-080 UI) | Output identical to the run before the redesign, after normalising request IDs |
| `tools/check_csp.mjs` | No violations in normal use. Inline script, style element and style attribute probes were blocked. The eval probe is inconclusive, as before: DevTools code is exempt from CSP |
