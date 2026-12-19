// Dev-only UI checklist runner (T-61: TC-055, TC-057, TC-058, TC-060, TC-080 UI part; T-70: archived replay).
// No dependencies; Node 22+. Same setup as tools/check_csp.mjs:
//   LIVE_ENABLED=false DEV_SERVER_PORT=8765 .venv/bin/python tools/dev_server.py &
//   google-chrome --headless=new --remote-debugging-port=9333 --user-data-dir=/tmp/ui-profile about:blank &
//   node tools/check_ui.mjs http://127.0.0.1:8765 <live_stub.json> <now_ms>
// <live_stub.json> is a live response the handler built from AUTHORED stub providers
// (tests/integration/support.py) for a 00:15 IST planned start; it stands in for /analyse so
// no AWS call is made. <now_ms> is the instant the page clock is set to for that scenario.
import { readFileSync } from "node:fs";

const PORT = 9333, BASE = process.argv[2], STUB = readFileSync(process.argv[3], "utf8"), NOW_MS = Number(process.argv[4]);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function tab() {
  const t = await (await fetch(`http://127.0.0.1:${PORT}/json/new?about:blank`, { method: "PUT" })).json();
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let id = 0; const pending = new Map(); const paused = [];
  ws.onmessage = (m) => { const msg = JSON.parse(m.data);
    if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
    else if (msg.method === "Fetch.requestPaused") paused.push(msg.params); };
  const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  const evaluate = async (expr) => (await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true })).result?.result?.value;
  await send("Page.enable"); await send("Runtime.enable"); await send("Network.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  return { ws, send, evaluate, paused };
}

const b64 = (s) => Buffer.from(s).toString("base64");
const fulfil = (send, p, code, type, body) => send("Fetch.fulfillRequest", { requestId: p.requestId, responseCode: code,
  responseHeaders: [{ name: "Content-Type", value: type }], body: b64(body) });

const STATE = `JSON.stringify({
  banner: document.getElementById('mode-banner').hidden ? null : document.getElementById('mode-banner').textContent,
  title: document.getElementById('status-title').textContent,
  reason: document.getElementById('status-reason').textContent,
  retryVisible: !document.getElementById('retry').hidden,
  resultHidden: document.getElementById('result').hidden,
  busy: document.getElementById('result').getAttribute('aria-busy'),
  analyseDisabled: document.getElementById('analyse').disabled,
  replayDisabled: document.getElementById('run-replay').disabled,
  analyseLabel: document.getElementById('analyse').textContent,
  disclaimerVisible: document.getElementById('disclaimer').checkVisibility(),
})`;

async function replay(scenarioId = null) {
  const { ws, send, evaluate } = await tab();
  await send("Page.navigate", { url: BASE + "/" }); await sleep(1000);
  if (scenarioId) await evaluate(`document.getElementById('scenario').value = ${JSON.stringify(scenarioId)}`);
  await evaluate("document.getElementById('run-replay').click()"); await sleep(1500);
  await evaluate("document.querySelectorAll('details').forEach((d) => (d.open = true))");
  const out = JSON.parse(await evaluate(`JSON.stringify({
    state: ${STATE},
    markers: document.querySelectorAll('#frontier circle.marker').length,
    band: document.querySelectorAll('#frontier polygon.band').length,
    toleranceLine: document.querySelectorAll('#frontier line.ref').length,
    selectedRing: document.querySelectorAll('#frontier circle.selected-ring').length,
    frontierText: [...document.querySelectorAll('#frontier text')].map((t) => t.textContent).filter((t) => /Selected|Tolerance|Leave|\\+\\d/.test(t)),
    chartLabel: document.getElementById('frontier-desc').textContent,
    cards: [...document.querySelectorAll('#cards .card')].map((c) => c.textContent.replace(/\\s+/g, ' ').trim()),
    provenance: [...document.querySelectorAll('#provenance-list dt')].map((dt) => dt.textContent + ': ' + (dt.nextElementSibling ? dt.nextElementSibling.textContent : '')),
    attribution: [...document.querySelectorAll('#attribution-list a')].map((a) => a.textContent + ' -> ' + a.href),
    footerLinks: [...document.querySelectorAll('footer a')].map((a) => a.href),
    limitationsItems: document.querySelectorAll('#limitations li').length,
    warnings: [...document.querySelectorAll('#warnings-list li')].map((li) => li.textContent),
    scenarioOptions: [...document.querySelectorAll('#scenario option')].map((o) => o.value + ': ' + o.textContent),
  })`));
  ws.close(); return out;
}

async function liveStubAcrossMidnight() {
  const { ws, send, evaluate, paused } = await tab();
  await send("Page.addScriptToEvaluateOnNewDocument", { source: `(() => { const R = Date, off = ${NOW_MS} - R.now();
    class D extends R { constructor(...a) { if (a.length) super(...a); else super(R.now() + off); } static now() { return R.now() + off; } }
    window.Date = D; })();` });
  await send("Fetch.enable", { patterns: [{ urlPattern: "*/analyse", requestStage: "Request" }] });
  await send("Page.navigate", { url: BASE + "/" }); await sleep(1000);
  await evaluate(`(() => { const r = document.getElementById('start-later'); r.click();
    const t = document.getElementById('later-time'); t.value = '00:15'; t.dispatchEvent(new Event('input', { bubbles: true })); t.dispatchEvent(new Event('change', { bubbles: true })); })()`);
  await evaluate("document.getElementById('analyse').click()");
  let sent = null;
  for (let i = 0; i < 30 && !paused.length; i++) await sleep(100);
  if (paused.length) { const p = paused.shift(); sent = p.request.postData; await fulfil(send, p, 200, "application/json", STUB); }
  await sleep(1200);
  await evaluate("document.querySelectorAll('details').forEach((d) => (d.open = true))");
  const out = JSON.parse(await evaluate(`JSON.stringify({
    state: ${STATE},
    pageClockIST: new Intl.DateTimeFormat('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' }).format(new Date()),
    cards: [...document.querySelectorAll('#cards .card')].map((c) => c.textContent.replace(/\\s+/g, ' ').trim()),
    picker: [...document.querySelectorAll('#picker button')].map((b) => b.textContent.trim()),
    baselineFact: [...document.querySelectorAll('#provenance-list dt')].filter((dt) => /Baseline/.test(dt.textContent)).map((dt) => dt.nextElementSibling.textContent),
    firstEtas: [...document.querySelectorAll('#segments-body tr')].slice(0, 2).map((tr) => tr.textContent.replace(/\\s+/g, ' ').trim()),
  })`));
  out.requestBody = sent;
  ws.close(); return out;
}

async function liveFailure(kind) {
  const { ws, send, evaluate, paused } = await tab();
  await send("Page.navigate", { url: BASE + "/" }); await sleep(1000);
  if (kind === "after-replay") { await evaluate("document.getElementById('run-replay').click()"); await sleep(1200); }
  await send("Fetch.enable", { patterns: [{ urlPattern: "*/analyse", requestStage: "Request" }] });
  if (kind === "offline") await send("Network.emulateNetworkConditions", { offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  await evaluate("document.getElementById('analyse').click()");
  for (let i = 0; i < 30 && !paused.length; i++) await sleep(100);
  const p = paused.shift();
  const coded = JSON.stringify({ request_id: "ui-check", mode: "live", status: "error", algorithm_version: "1.0",
    error: { code: "WEATHER_UNAVAILABLE", message: "The weather service did not respond. No recommendation was made.", retryable: true, field: null }, warnings: [] });
  let midway = null;
  if (kind === "429") await fulfil(send, p, 429, "text/plain", "Too Many Requests");
  else if (kind === "503" || kind === "after-replay") await fulfil(send, p, 503, "application/json", coded);
  else if (kind === "offline") await send("Fetch.continueRequest", { requestId: p.requestId });
  else if (kind === "hang") { await sleep(3000); midway = JSON.parse(await evaluate(STATE)); await sleep(24000); }
  await sleep(800);
  const out = { kind, midway, after: JSON.parse(await evaluate(STATE)) };
  ws.close(); return out;
}

const results = { replay: await replay(), replayArchived: await replay("archived_fog_2025_12_30"), liveAcrossMidnight: await liveStubAcrossMidnight(), failures: [] };
for (const k of ["429", "503", "offline", "after-replay", "hang"]) results.failures.push(await liveFailure(k));
console.log(JSON.stringify(results, null, 1));
process.exit(0);
