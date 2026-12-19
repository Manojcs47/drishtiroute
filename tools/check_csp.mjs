// Dev-only CSP and XSS check (T-51, TC-075). No dependencies; Node 22+ (global fetch/WebSocket).
// Usage:
//   LIVE_ENABLED=false DEV_SERVER_PORT=8765 .venv/bin/python tools/dev_server.py &
//   google-chrome --headless=new --remote-debugging-port=9333 --user-data-dir=/tmp/csp-profile about:blank &
//   node tools/check_csp.mjs http://127.0.0.1:8765 1280          # normal use, desktop
//   node tools/check_csp.mjs http://127.0.0.1:8765 360           # normal use, 360 px
//   node tools/check_csp.mjs http://127.0.0.1:8765 1280 inject   # labels replaced with XSS payloads
// Note: code evaluated through DevTools is exempt from CSP, so the eval probe is not meaningful.
const PORT = 9333, BASE = process.argv[2], WIDTH = Number(process.argv[3] || 1280), INJECT = process.argv[4] === "inject";
const PAYLOAD = '<script>window.__xss=1</script><img src=x onerror="window.__xss=2">';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const target = await (await fetch(`http://127.0.0.1:${PORT}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let id = 0; const pending = new Map(); const events = [];
ws.onmessage = (m) => {
  const msg = JSON.parse(m.data);
  if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); }
  else if (msg.method) events.push(msg);
};
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const evaluate = async (expr) => (await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true })).result?.result?.value;

await send("Page.enable"); await send("Runtime.enable"); await send("Log.enable");
await send("Emulation.setDeviceMetricsOverride", { width: WIDTH, height: 900, deviceScaleFactor: 1, mobile: WIDTH < 500 });
await send("Page.addScriptToEvaluateOnNewDocument", { source:
  "window.__cspv=[];document.addEventListener('securitypolicyviolation',e=>window.__cspv.push(e.violatedDirective+' '+(e.blockedURI||'')));" });
if (INJECT) await send("Fetch.enable", { patterns: [{ urlPattern: "*/analyse", requestStage: "Response" }] });
let injected = 0;
const handleFetch = async () => {
  for (const e of events.splice(0)) {
    if (e.method === "Fetch.requestPaused") {
      const body = await send("Fetch.getResponseBody", { requestId: e.params.requestId });
      const raw = body.result.base64Encoded ? Buffer.from(body.result.body, "base64").toString() : body.result.body;
      const b = JSON.parse(raw);
      if (b.route) b.route.label = PAYLOAD;
      if (b.provenance?.scenario) { b.provenance.scenario.label = PAYLOAD; b.provenance.scenario.description = PAYLOAD; }
      if (Array.isArray(b.warnings) && b.warnings[0]) b.warnings[0].message = PAYLOAD;
      injected++;
      await send("Fetch.fulfillRequest", { requestId: e.params.requestId, responseCode: 200,
        responseHeaders: e.params.responseHeaders, body: Buffer.from(JSON.stringify(b)).toString("base64") });
    } else keep.push(e);
  }
};
const keep = [];
await send("Page.navigate", { url: BASE + "/" });
await sleep(1500);
await evaluate("document.getElementById('run-replay').click()");
for (let i = 0; i < 20; i++) { await handleFetch(); await sleep(150); }
await sleep(800); await handleFetch();

const normal = await evaluate("JSON.stringify({cspv: window.__cspv, svgs: document.querySelectorAll('svg').length, styled: document.querySelectorAll('[style]').length, xss: window.__xss ?? null, payloadAsText: document.body.textContent.includes('<script>window.__xss=1</script>'), scrollW: document.documentElement.scrollWidth})");
const normalCount = keep.length;
// Probes: these SHOULD be blocked by the CSP.
const probe = await evaluate(`(async()=>{
  const s=document.createElement('script'); s.textContent='window.__inline=1'; document.body.appendChild(s);
  const d=document.createElement('div'); d.setAttribute('style','color:red'); document.body.appendChild(d);
  const st=document.createElement('style'); st.textContent='body{outline:1px solid red}'; document.head.appendChild(st);
  let evalBlocked=false; try { eval('1'); } catch(e) { evalBlocked=true; }
  await new Promise(r=>setTimeout(r,300));
  return JSON.stringify({inlineRan: window.__inline===1, colorApplied: getComputedStyle(d).color==='rgb(255, 0, 0)', evalBlocked, cspv: window.__cspv});
})()`);
await handleFetch();
const fmt = (arr) => arr.filter((e) => (e.method === "Log.entryAdded" && ["error","warning"].includes(e.params.entry.level)) || e.method === "Runtime.exceptionThrown" || (e.method === "Runtime.consoleAPICalled" && e.params.type === "error"))
  .map((e) => e.method === "Log.entryAdded" ? `${e.params.entry.level}: ${e.params.entry.text}` : e.method === "Runtime.exceptionThrown" ? `exception: ${e.params.exceptionDetails.exception?.description || e.params.exceptionDetails.text}` : `console.error: ${JSON.stringify(e.params.args.map(a=>a.value))}`);
const consoleErrors = { normalUse: fmt(keep.slice(0, normalCount)), duringProbes: fmt(keep.slice(normalCount)).length };
console.log(JSON.stringify({ width: WIDTH, inject: INJECT, injected, normal: JSON.parse(normal), probe: JSON.parse(probe), consoleErrors }, null, 1));
ws.close(); process.exit(0);
