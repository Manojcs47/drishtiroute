// Dev-only accessibility audit (T-53: TC-056, TC-059). No dependencies; Node 22+.
// Usage (same setup as tools/check_csp.mjs):
//   LIVE_ENABLED=false DEV_SERVER_PORT=8765 .venv/bin/python tools/dev_server.py &
//   google-chrome --headless=new --remote-debugging-port=9333 --user-data-dir=/tmp/a11y-profile about:blank &
//   node tools/check_a11y.mjs http://127.0.0.1:8765
// For light and dark colour schemes at 1280 px and 360 px it runs the replay, opens every
// <details>, and checks: text contrast (WCAG 1.4.3, measured against the painted layers under
// each text run), horizontal scroll, and unnamed controls in the accessibility tree. It then
// does a keyboard-only pass (Tab order, visible focus, Enter/arrow keys on the candidate picker).
const PORT = 9333, BASE = process.argv[2] || "http://127.0.0.1:8765";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function session() {
  const t = await (await fetch(`http://127.0.0.1:${PORT}/json/new?about:blank`, { method: "PUT" })).json();
  const ws = new WebSocket(t.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let id = 0; const pending = new Map();
  ws.onmessage = (m) => { const msg = JSON.parse(m.data); if (msg.id && pending.has(msg.id)) { pending.get(msg.id)(msg); pending.delete(msg.id); } };
  const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  const evaluate = async (expr) => {
    const r = await send("Runtime.evaluate", { expression: expr, returnByValue: true, awaitPromise: true });
    if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 400));
    return r.result?.result?.value;
  };
  return { ws, send, evaluate };
}

const key = async (send, k, code, vk) => {
  await send("Input.dispatchKeyEvent", { type: "rawKeyDown", key: k, code, windowsVirtualKeyCode: vk });
  if (k === "Enter") await send("Input.dispatchKeyEvent", { type: "char", key: k, text: "\r" });
  await send("Input.dispatchKeyEvent", { type: "keyUp", key: k, code, windowsVirtualKeyCode: vk });
};

// Runs in the page: contrast of every visible text run against the layers painted under it.
const CONTRAST_JS = `(() => {
  for (const e of document.querySelectorAll('*')) e.style.pointerEvents = 'auto';
  const parse = (s) => { const m = s && s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null;
    const p = m[1].split(/[ ,\\/]+/).filter(Boolean).map(Number); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const over = (top, bot) => ({ r: top.r * top.a + bot.r * (1 - top.a), g: top.g * top.a + bot.g * (1 - top.a), b: top.b * top.a + bot.b * (1 - top.a), a: 1 });
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const SHAPES = new Set(['rect', 'circle', 'path', 'polygon', 'ellipse']);
  const layerColor = (el) => {
    const cs = getComputedStyle(el); const op = Number(cs.opacity);
    if (el instanceof SVGElement) {
      if (!SHAPES.has(el.tagName)) return null;
      const c = parse(cs.fill); if (!c || cs.fill === 'none') return null;
      return { ...c, a: c.a * Number(cs.fillOpacity) * op };
    }
    const c = parse(cs.backgroundColor); if (!c || c.a === 0) return null; return { ...c, a: c.a * op };
  };
  const out = []; const seen = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = n.parentElement; const text = n.textContent.trim();
    if (!text || !el || ['SCRIPT', 'STYLE', 'OPTION', 'NOSCRIPT'].includes(el.tagName)) continue;
    if (el.closest('.visually-hidden, [hidden], [aria-hidden="true"]')) continue;
    if (!el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue;
    const range = document.createRange(); range.selectNodeContents(n);
    let rect = [...range.getClientRects()].find((r) => r.width > 0 && r.height > 0); if (!rect) continue;
    const wrap = el.closest('.table-wrap');
    if (wrap && (rect.right > innerWidth || rect.left < 0)) {
      // Cells off-screen inside a horizontally scrolling table: scroll them in before hit-testing.
      wrap.scrollLeft += rect.left - innerWidth / 2;
      rect = [...range.getClientRects()].find((r) => r.width > 0 && r.height > 0);
    }
    if (rect.right > innerWidth || rect.left < 0) continue;
    const cx = rect.left + rect.width / 2, cy = rect.top + rect.height / 2;
    const cs = getComputedStyle(el);
    const fg = parse(el instanceof SVGElement ? cs.fill : cs.color); if (!fg) continue;
    const layers = [];
    for (const under of document.elementsFromPoint(cx, cy)) {
      if (under === el && !(el instanceof SVGElement)) { const c = layerColor(under); if (c) layers.push(c); if (c && c.a >= 1) break; continue; }
      if (under === el) continue;
      const c = layerColor(under); if (c) { layers.push(c); if (c.a >= 1) break; }
    }
    let bg = { r: 255, g: 255, b: 255, a: 1 };
    for (const c of layers.reverse()) bg = over(c, bg);
    const fgEff = fg.a < 1 ? over(fg, bg) : fg;
    const size = parseFloat(cs.fontSize), bold = Number(cs.fontWeight) >= 700;
    const large = size >= 24 || (bold && size >= 18.66);
    const need = large ? 3 : 4.5; const r = ratio(fgEff, bg);
    const id = (el.id ? '#' + el.id : el.tagName.toLowerCase() + (el.getAttribute('class') ? '.' + el.getAttribute('class').split(' ')[0] : '')) + ' "' + text.slice(0, 40) + '"';
    if (seen.has(id)) continue; seen.add(id);
    out.push({ id, ratio: Math.round(r * 100) / 100, need, fg: cs.color, svg: el instanceof SVGElement });
  }
  return JSON.stringify({ checked: out.length, failures: out.filter((o) => o.ratio < o.need), minimum: out.reduce((m, o) => (o.ratio < m.ratio ? o : m), { ratio: 99 }) });
})()`;

const UNNAMED_ROLES = new Set(["button", "combobox", "textbox", "radio", "checkbox", "link", "img", "spinbutton", "listbox"]);

async function audit(scheme, width) {
  const { ws, send, evaluate } = await session();
  await send("Page.enable"); await send("Runtime.enable"); await send("Accessibility.enable");
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: scheme }] });
  await send("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: width < 500 });
  await send("Page.navigate", { url: BASE + "/" }); await sleep(1200);
  await evaluate("document.getElementById('run-replay').click()"); await sleep(1500);
  await evaluate("document.querySelectorAll('details').forEach((d) => (d.open = true))"); await sleep(300);
  const scroll = await evaluate("JSON.stringify({scrollW: document.documentElement.scrollWidth, innerW: innerWidth, h: document.documentElement.scrollHeight})");
  const { scrollW, innerW, h } = JSON.parse(scroll);
  const wide = await evaluate(`JSON.stringify([...document.querySelectorAll('body *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 0.5 && !e.closest('.table-wrap')).slice(0, 5).map((e) => e.tagName + (e.id ? '#' + e.id : '')))`);
  await send("Emulation.setDeviceMetricsOverride", { width, height: Math.min(h + 50, 12000), deviceScaleFactor: 1, mobile: width < 500 });
  await sleep(300);
  const contrast = JSON.parse(await evaluate(CONTRAST_JS));
  const ax = await send("Accessibility.getFullAXTree");
  const unnamed = (ax.result?.nodes || []).filter((n) => !n.ignored && UNNAMED_ROLES.has(n.role?.value) && !(n.name?.value || "").trim())
    .map((n) => n.role.value);
  ws.close();
  return { scheme, width, horizontalScroll: scrollW > innerW, scrollW, innerW, overflowingOutsideTableWrap: JSON.parse(wide), contrast, unnamedControls: unnamed };
}

async function keyboard() {
  const { ws, send, evaluate } = await session();
  await send("Page.enable"); await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url: BASE + "/" }); await sleep(1200);
  // Run the replay with the keyboard only: Tab to the button, press Enter.
  let reachedReplay = false;
  for (let i = 0; i < 30 && !reachedReplay; i++) { await key(send, "Tab", "Tab", 9); reachedReplay = await evaluate("document.activeElement?.id === 'run-replay'"); }
  if (reachedReplay) await key(send, "Enter", "Enter", 13);
  await sleep(1500);
  const describe = `(() => { const e = document.activeElement; if (!e || e === document.body) return null;
    const cs = getComputedStyle(e); const visible = (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0) || cs.boxShadow !== 'none';
    return JSON.stringify({ el: e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.closest('#picker') ? '[picker]' : ''), text: (e.textContent || e.value || '').trim().slice(0, 30), visible, outline: cs.outlineColor + ' ' + cs.outlineWidth }); })()`;
  const order = [];
  await evaluate("document.activeElement.blur(); window.scrollTo(0, 0)");
  for (let i = 0; i < 60; i++) {
    await key(send, "Tab", "Tab", 9);
    const d = await evaluate(describe); if (!d) continue;
    const o = JSON.parse(d); if (order.length && order[0].el === o.el && order[0].text === o.text) break; order.push(o);
  }
  // Candidate picker: focus the first unpressed button by Tab, press Enter, check the update.
  await evaluate("document.activeElement.blur(); window.scrollTo(0, 0)");
  let onTarget = false;
  for (let i = 0; i < 60 && !onTarget; i++) {
    await key(send, "Tab", "Tab", 9);
    onTarget = await evaluate("!!(document.activeElement?.closest('#picker') && document.activeElement.getAttribute('aria-pressed') === 'false')");
  }
  const before = await evaluate("JSON.stringify({caption: document.getElementById('segments-caption').textContent, rows: document.getElementById('segments-body').textContent})");
  const target = await evaluate("document.activeElement.textContent.trim()");
  await key(send, "Enter", "Enter", 13); await sleep(300);
  const after = await evaluate("JSON.stringify({caption: document.getElementById('segments-caption').textContent, rows: document.getElementById('segments-body').textContent, pressed: [...document.querySelectorAll('#picker button')].filter((b) => b.getAttribute('aria-pressed') === 'true').map((b) => b.textContent.trim())})");
  const a = JSON.parse(after), b = JSON.parse(before);
  await key(send, "ArrowRight", "ArrowRight", 39); await sleep(200);
  const arrow = await evaluate("JSON.stringify({focused: document.activeElement.textContent.trim(), pressed: [...document.querySelectorAll('#picker button')].filter((b) => b.getAttribute('aria-pressed') === 'true').map((b) => b.textContent.trim())})");
  ws.close();
  return {
    replayRunByKeyboard: reachedReplay,
    tabStops: order.length,
    tabOrder: order.map((o) => `${o.el} ${o.text}`.trim()),
    focusNotVisible: order.filter((o) => !o.visible).map((o) => o.el),
    picker: { reachedUnpressedByTab: onTarget, target, pressedAfterEnter: a.pressed, captionChanged: a.caption !== b.caption, tableChanged: a.rows !== b.rows, afterArrowRight: JSON.parse(arrow) },
  };
}

const results = [];
for (const scheme of ["light", "dark"]) for (const width of [1280, 360]) results.push(await audit(scheme, width));
const kb = await keyboard();
console.log(JSON.stringify({ visual: results, keyboard: kb }, null, 1));
process.exit(0);
