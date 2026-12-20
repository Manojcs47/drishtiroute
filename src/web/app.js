// DrishtiRoute UI (ES2020, no frameworks). Dynamic text is set with textContent only.
"use strict";

(() => {
  const TIMEOUT_MS = 25000;
  const MAX_AHEAD_MS = 12 * 3600 * 1000;
  const IST_OFFSET_MS = 5.5 * 3600 * 1000;
  const TZ = "Asia/Kolkata";

  const $ = (id) => document.getElementById(id);
  const ui = {
    liveForm: $("live-form"),
    replayForm: $("replay-form"),
    corridor: $("corridor"),
    delay: $("delay"),
    startNow: $("start-now"),
    startLater: $("start-later"),
    laterTime: $("later-time"),
    timeError: $("time-error"),
    analyse: $("analyse"),
    runReplay: $("run-replay"),
    scenario: $("scenario"),
    status: $("status"),
    modeBanner: $("mode-banner"),
    statusTitle: $("status-title"),
    statusReason: $("status-reason"),
    retry: $("retry"),
    idle: $("idle"),
    result: $("result"),
    cards: $("cards"),
    tbody: $("candidates-body"),
    algo: $("algo-version"),
    frontierFigure: $("frontier-figure"),
    legendRef: $("legend-ref"),
    frontier: $("frontier"),
    frontierDesc: $("frontier-desc"),
    picker: $("picker"),
    segCaption: $("segments-caption"),
    stripFigure: $("strip-figure"),
    strip: $("strip"),
    stripDesc: $("strip-desc"),
    segBody: $("segments-body"),
    provList: $("provenance-list"),
    warnList: $("warnings-list"),
    attrList: $("attribution-list"),
  };
  const SVG_NS = "http://www.w3.org/2000/svg";
  const CUTOFF_M = 1000;
  // Current result and the candidate being inspected (client-side only; no extra requests).
  const view = { data: null, body: null, pickedId: null };

  // ---------- formatting -------------------------------------------------------------

  const timeFmt = new Intl.DateTimeFormat("en-IN", {
    timeZone: TZ, hour: "2-digit", minute: "2-digit", hour12: false,
  });
  const dateFmt = new Intl.DateTimeFormat("en-IN", { timeZone: TZ, day: "numeric", month: "short" });
  const fullDateFmt = new Intl.DateTimeFormat("en-IN", { timeZone: TZ, day: "numeric", month: "short", year: "numeric" });
  const dayKeyFmt = new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" });
  const one = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

  function fmtTime(iso) {
    const d = new Date(iso);
    const t = timeFmt.format(d);
    return dayKeyFmt.format(d) === dayKeyFmt.format(new Date()) ? `${t} IST` : `${t} IST, ${dateFmt.format(d)}`;
  }
  const fmtTimeFull = (iso) => `${timeFmt.format(new Date(iso))} IST, ${fullDateFmt.format(new Date(iso))}`;
  const fmtNum = (x) => (x === null || x === undefined ? "—" : one.format(x));
  const fmtWait = (k) => (k === 0 ? "Leave now" : `+${k} h`);

  // ---------- small DOM helpers --------------------------------------------------------

  function el(tag, opts = {}, text) {
    const node = document.createElement(tag);
    if (opts.className) node.className = opts.className;
    if (opts.attrs) for (const [k, v] of Object.entries(opts.attrs)) node.setAttribute(k, v);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function stat(label, value, unit) {
    const wrap = el("div", { className: "stat" });
    wrap.append(el("dt", {}, label));
    const dd = el("dd", {}, value);
    if (unit && value !== "—") dd.append(" ", el("span", { className: "unit" }, unit));
    wrap.append(dd);
    return wrap;
  }

  // ---------- start time (IST) ------------------------------------------------------------

  // Returns {iso} for the next occurrence of HH:MM in IST (today, or tomorrow if already past),
  // or {error}. The server re-validates; this only avoids sending an obviously bad request.
  function plannedStartIso(hhmm, nowMs) {
    const m = /^(\d{2}):(\d{2})$/.exec(hhmm || "");
    if (!m) return { error: "Enter a time, for example 06:00." };
    const istNow = new Date(nowMs + IST_OFFSET_MS);
    let target = Date.UTC(istNow.getUTCFullYear(), istNow.getUTCMonth(), istNow.getUTCDate(),
      Number(m[1]), Number(m[2])) - IST_OFFSET_MS;
    if (target < nowMs - 60 * 1000) target += 24 * 3600 * 1000;
    if (target - nowMs > MAX_AHEAD_MS) return { error: "Choose a time within the next 12 hours." };
    const ist = new Date(target + IST_OFFSET_MS);
    const pad = (n) => String(n).padStart(2, "0");
    const iso = `${ist.getUTCFullYear()}-${pad(ist.getUTCMonth() + 1)}-${pad(ist.getUTCDate())}` +
      `T${pad(ist.getUTCHours())}:${pad(ist.getUTCMinutes())}:00+05:30`;
    return { iso };
  }

  // ---------- state machine: Idle -> Loading -> Result | Error -----------------------------

  let inflight = null;       // {controller, timer, timedOut}
  let lastRequest = null;    // body of the last submitted request, for "Try again"

  function setLoading(isLoading) {
    for (const b of [ui.analyse, ui.runReplay, ui.retry]) b.disabled = isLoading;
    ui.analyse.textContent = isLoading ? "Analysing… (up to 25 s)" : "Analyse live forecast";
    ui.runReplay.textContent = isLoading ? "Analysing… (up to 25 s)" : "Run replay";
    ui.result.setAttribute("aria-busy", isLoading ? "true" : "false");
    ui.result.classList.toggle("is-stale", isLoading);
  }

  function showStatus({ mode, banner, title, reason, error = false, retry = false }) {
    ui.status.classList.toggle("is-error", error);
    if (banner) {
      ui.modeBanner.hidden = false;
      ui.modeBanner.className = `mode-banner ${mode}`;
      ui.modeBanner.textContent = banner;
    } else {
      ui.modeBanner.hidden = true;
    }
    ui.statusTitle.textContent = title;
    ui.statusReason.textContent = reason;
    ui.retry.hidden = !retry;
  }

  async function submit(body) {
    if (inflight) {
      inflight.controller.abort();
      clearTimeout(inflight.timer);
    }
    const controller = new AbortController();
    const req = { controller, timedOut: false, timer: 0 };
    req.timer = setTimeout(() => { req.timedOut = true; controller.abort(); }, TIMEOUT_MS);
    inflight = req;
    lastRequest = body;
    setLoading(true);
    showStatus({
      mode: body.mode,
      banner: body.mode === "live" ? "LIVE · Model forecast" : "REPLAY",
      title: "Analysing…",
      reason: body.mode === "live"
        ? "Fetching the route and the forecast. This can take up to 25 seconds."
        : "Running the illustrative replay.",
    });

    let response;
    let data = null;
    try {
      response = await fetch("/analyse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: controller.signal,
        credentials: "same-origin",
        cache: "no-store",
      });
      const type = response.headers.get("Content-Type") || "";
      if (type.startsWith("application/json")) {
        try { data = await response.json(); } catch (_) { data = null; }
      }
    } catch (err) {
      if (inflight !== req) return; // superseded by a newer request
      finish(req);
      if (req.timedOut) {
        renderError(body.mode, "Request timed out",
          "The analysis took longer than 25 seconds and was stopped. No recommendation was made.", true);
      } else {
        renderError(body.mode, "Network error",
          "The service could not be reached. Check your connection and try again.", true);
      }
      return;
    }
    if (inflight !== req) return;
    finish(req);

    if (response.ok && data && data.status && data.status !== "error") {
      renderResult(data, body);
    } else if (data && data.status === "error" && data.error) {
      renderError(body.mode, errorTitle(data.error.code), data.error.message, Boolean(data.error.retryable));
    } else if (response.status === 429) {
      renderError(body.mode, "Too many requests", "Too many requests — wait a few seconds and try again.", true);
    } else {
      renderError(body.mode, "Service error", `Service error (HTTP ${response.status}). No recommendation was made.`, true);
    }
  }

  function finish(req) {
    clearTimeout(req.timer);
    inflight = null;
    setLoading(false);
  }

  const ERROR_TITLES = {
    BAD_INPUT: "Request not accepted",
    NOT_FOUND: "Not found",
    INTERNAL: "Unexpected server error",
    UPSTREAM_SCHEMA: "Unexpected data from a provider",
    UNSUPPORTED_ROUTE: "Route outside supported limits",
    ROUTE_UNAVAILABLE: "Route service unavailable",
    WEATHER_UNAVAILABLE: "Weather service unavailable",
    TIMEOUT: "Analysis timed out",
    LIVE_DISABLED: "Live analysis is switched off",
  };
  const errorTitle = (code) => ERROR_TITLES[code] || "Something went wrong";

  function renderError(mode, title, message, retryable) {
    // Never switch modes automatically: the replay stays a separate, user-started action.
    showStatus({
      mode,
      banner: mode === "live" ? "LIVE · request failed" : "REPLAY · request failed",
      title,
      reason: message,
      error: true,
      retry: retryable,
    });
    ui.result.hidden = true;
    ui.idle.hidden = true;
  }

  // ---------- result rendering ----------------------------------------------------------------

  function bannerFor(data) {
    const p = data.provenance || {};
    if (data.mode === "live") return "LIVE · Model forecast";
    if (p.data_kind === "archived_model") return "REPLAY · ARCHIVED MODEL";
    return "REPLAY · SYNTHETIC";
  }

  function reasonFor(data, body) {
    const sel = data.selection;
    const cands = data.candidates;
    const base = cands[0];
    if (data.status === "comparison_available") {
      const chosen = cands.find((c) => c.id === data.selected_candidate_id);
      return `Leaving at ${fmtTime(chosen.departure_utc)} (+${chosen.delay_hours} h) lowers the ` +
        `worst-case low-visibility burden from ${fmtNum(base.burden.max)} to ${fmtNum(chosen.burden.max)} ` +
        `equivalent km (nominal ${fmtNum(base.burden.nominal)} → ${fmtNum(chosen.burden.nominal)}).`;
    }
    if (data.status === "no_material_benefit") {
      if (sel.reason_code === "ZERO_DELAY_BUDGET") return "No later departure permitted by your delay budget.";
      let text = `No material benefit from waiting: no departure within your ${body.max_delay_hours} h budget ` +
        `lowers the worst-case burden by more than ${fmtNum(sel.tolerance_equivalent_km)} equivalent km.`;
      if (cands.every((c) => c.burden && c.burden.max === 0)) {
        text += " The model shows no visibility below 1 km along this route for any departure in your window.";
      }
      return text;
    }
    const incomplete = cands.filter((c) => !c.rankable).length;
    return `Forecast data are incomplete for ${incomplete} of ${cands.length} departures, so no recommendation is made.`;
  }

  const TITLES = {
    comparison_available: "A later departure lowers the modelled low-visibility burden",
    no_material_benefit: "No material benefit from waiting",
    insufficient_data: "Not enough forecast data",
  };

  function card(c, kind) {
    const node = el("article", { className: kind === "selected" ? "card selected" : "card" });
    const kicker = kind === "baseline" ? "Leave as planned (baseline)" : `Selected: wait ${c.delay_hours} h`;
    node.append(el("p", { className: "card-kicker" }, kicker));
    node.append(el("p", { className: "card-time" }, fmtTime(c.departure_utc)));
    const dl = el("dl", { className: "stats" });
    const b = c.burden;
    dl.append(
      stat("Worst-case burden", b ? fmtNum(b.max) : "—", "eq-km"),
      stat("Nominal burden", b ? fmtNum(b.nominal) : "—", "eq-km"),
      stat("Distance below 500 m (model)", fmtNum(c.km_below_500), "km"),
      stat("Time below 500 m (model)", fmtNum(c.minutes_below_500), "min"),
      stat("Lowest visibility on route", fmtNum(c.min_visibility_m), "m"),
      stat("Data coverage", `${Math.round(c.coverage * 100)}%`),
    );
    node.append(dl);
    if (!c.rankable) node.append(el("p", { className: "hint" }, "Incomplete: some forecast values were missing."));
    return node;
  }

  function renderCards(data) {
    const cands = data.candidates;
    const base = cands[0];
    const nodes = [card(base, "baseline")];
    const chosen = cands.find((c) => c.id === data.selected_candidate_id);
    if (data.status === "comparison_available" && chosen) nodes.push(card(chosen, "selected"));
    ui.cards.replaceChildren(...nodes);
  }

  function renderTable(data) {
    const rows = data.candidates.map((c) => {
      const tr = el("tr");
      if (c.id === data.selected_candidate_id) tr.className = "is-selected";
      const b = c.burden;
      const notes = [];
      if (c.id === data.selected_candidate_id) notes.push(c.delay_hours === 0 ? "Selected (baseline)" : "Selected");
      if (!c.rankable) notes.push(`Incomplete (${Math.round(c.coverage * 100)}% coverage)`);
      tr.append(
        el("td", {}, fmtTime(c.departure_utc)),
        el("td", {}, fmtWait(c.delay_hours)),
        el("td", { className: "num" }, b ? fmtNum(b.max) : "—"),
        el("td", { className: "num" }, b ? fmtNum(b.nominal) : "—"),
        el("td", { className: "num" }, b ? `${fmtNum(b.min)}–${fmtNum(b.max)}` : "—"),
        el("td", { className: "num" }, fmtNum(c.km_below_500)),
        el("td", { className: "num" }, fmtNum(c.min_visibility_m)),
        el("td", { className: "tag" }, notes.join("; ")),
      );
      return tr;
    });
    ui.tbody.replaceChildren(...rows);
  }

  function renderResult(data, body) {
    const p = data.provenance || {};
    const label = data.mode === "replay" && p.data_label ? ` — ${p.data_label}` : "";
    showStatus({
      mode: data.mode,
      banner: bannerFor(data) + label,
      title: TITLES[data.status] || data.status,
      reason: reasonFor(data, body),
    });
    if (data.algorithm_version) ui.algo.textContent = data.algorithm_version;
    view.data = data;
    view.body = body;
    view.pickedId = data.selected_candidate_id || data.candidates[0].id;
    renderCards(data);
    renderTable(data);
    renderProvenance(data);
    ui.idle.hidden = true;
    ui.result.hidden = false;
    // Charts measure their container, so draw them after the result view is visible.
    renderPicker();
    renderCharts();
  }

  function renderCharts() {
    if (!view.data || ui.result.hidden) return;
    renderFrontier(view.data);
    renderSegments(view.data);
  }

  function pick(id, { focus = false } = {}) {
    if (!view.data || !view.data.candidates.some((c) => c.id === id)) return;
    view.pickedId = id;
    renderCharts(); // redraw first so a focus-triggered tooltip lands on the new chart
    for (const b of ui.picker.querySelectorAll("button")) {
      const on = b.dataset.id === id;
      b.setAttribute("aria-pressed", on ? "true" : "false");
      if (on && focus) b.focus();
    }
  }

  // ---------- SVG helpers --------------------------------------------------------------------------

  function svg(tag, attrs = {}, text) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function niceTicks(max) {
    const raw = max / 4;
    const pow = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * pow).find((s) => raw <= s);
    const ticks = [];
    for (let v = 0; v <= max + step * 1e-9; v += step) ticks.push(Number(v.toFixed(6)));
    return ticks;
  }

  const shortTime = (iso) => timeFmt.format(new Date(iso));
  const approxTextW = (text, px = 12) => text.length * px * 0.58;

  // A tooltip drawn inside the SVG (positioning via attributes keeps the CSP strict).
  function makeTooltip(root, bounds, clearY = 0) {
    const g = svg("g", { "pointer-events": "none", visibility: "hidden" });
    const bg = svg("rect", { class: "tip-bg", rx: 6, ry: 6 });
    g.append(bg);
    root.append(g);
    return {
      show(x, y, lines) {
        for (const t of [...g.querySelectorAll("text")]) t.remove();
        const lineH = 17;
        let w = 0;
        lines.forEach((line, i) => {
          const t = svg("text", { x: 10, y: 18 + i * lineH, class: line.strong ? "t-strong" : "" }, line.text);
          g.append(t);
          w = Math.max(w, approxTextW(line.text, 12));
        });
        const width = Math.ceil(w + 20);
        const height = lines.length * lineH + 10;
        bg.setAttribute("width", width);
        bg.setAttribute("height", height);
        let tx = x + 12;
        if (tx + width > bounds.right) tx = x - 12 - width;
        tx = Math.max(bounds.left, tx);
        // Frontier tips sit clear of the point and its "Selected" label: above when there is
        // room, otherwise below. Strip tips are centred on the cell.
        let ty = y - height / 2;
        if (clearY > 0) ty = y - clearY - height >= bounds.top ? y - clearY - height : y + clearY;
        ty = Math.max(bounds.top, Math.min(ty, bounds.bottom - height));
        g.setAttribute("transform", `translate(${tx},${ty})`);
        g.setAttribute("visibility", "visible");
      },
      hide() { g.setAttribute("visibility", "hidden"); },
    };
  }

  // ---------- T-40: Fog Exposure Frontier -----------------------------------------------------------

  let frontierTip = null;

  function renderFrontier(data) {
    const cands = data.candidates;
    const sel = data.selection;
    const B = cands.length - 1;
    const W = Math.max(300, Math.round(ui.frontierFigure.clientWidth || 640));
    const H = 320;
    const m = { top: 28, right: 16, bottom: 76, left: 52 };
    const pw = W - m.left - m.right;
    const ph = H - m.top - m.bottom;
    const root = ui.frontier;
    root.setAttribute("viewBox", `0 0 ${W} ${H}`);
    root.setAttribute("width", W);
    root.setAttribute("height", H);

    const tol = sel.min_worst_case_equivalent_km === null ? null
      : sel.min_worst_case_equivalent_km + sel.tolerance_equivalent_km;
    ui.legendRef.hidden = tol === null; // no line is drawn when nothing is rankable
    const bandMax = Math.max(0, ...cands.filter((c) => c.burden).map((c) => c.burden.max));
    // The y maximum also covers the tolerance line, so it stays visible when all burdens are 0.
    const yMax = Math.max(1, 1.1 * Math.max(bandMax, tol || 0));
    const x = (k) => m.left + (B === 0 ? pw / 2 : (k / B) * pw);
    const y = (v) => m.top + ph - (v / yMax) * ph;
    const step = B === 0 ? pw : pw / B;
    const nodes = [];

    // Gridlines and y ticks.
    for (const t of niceTicks(yMax)) {
      if (t > yMax) continue;
      nodes.push(svg("line", { class: t === 0 ? "axis" : "grid", x1: m.left, x2: m.left + pw, y1: y(t), y2: y(t) }));
      nodes.push(svg("text", { x: m.left - 8, y: y(t) + 4, "text-anchor": "end" }, fmtNum(t)));
    }
    nodes.push(svg("text", { class: "t-title", x: m.left, y: m.top - 12 }, "Low-visibility burden (equivalent km)"));

    // Inspected candidate: a soft column behind the data.
    const picked = cands.findIndex((c) => c.id === view.pickedId);
    if (picked >= 0) {
      const w = Math.min(step, 44);
      nodes.push(svg("rect", { class: "picked", x: x(picked) - w / 2, y: m.top, width: w, height: ph, rx: 4 }));
    }

    // Contiguous runs of rankable candidates: incomplete ones leave a gap.
    const runs = [];
    let run = [];
    for (const c of cands) {
      if (c.burden) run.push(c);
      else if (run.length) { runs.push(run); run = []; }
    }
    if (run.length) runs.push(run);
    for (const r of runs) {
      if (r.length === 1) {
        const c = r[0];
        nodes.push(svg("line", { class: "range-bar", x1: x(c.delay_hours), x2: x(c.delay_hours), y1: y(c.burden.min), y2: y(c.burden.max) }));
        continue;
      }
      const top = r.map((c) => `${x(c.delay_hours)},${y(c.burden.max)}`);
      const bottom = r.slice().reverse().map((c) => `${x(c.delay_hours)},${y(c.burden.min)}`);
      nodes.push(svg("polygon", { class: "band", points: [...top, ...bottom].join(" ") }));
    }

    // Tolerance reference line, labelled with its name and number at the end away from the
    // "Selected" label so the two never collide.
    const chosen = cands.find((c) => c.id === data.selected_candidate_id);
    let refSpan = null; // [x0, x1, baselineY] of the reference-line label
    if (tol !== null) {
      nodes.push(svg("line", { class: "ref", x1: m.left, x2: m.left + pw, y1: y(tol), y2: y(tol) }));
      const atLeft = Boolean(chosen) && x(chosen.delay_hours) > m.left + pw / 2;
      const rx = atLeft ? m.left + 4 : m.left + pw;
      // Room up to the selected ring; on narrow charts fall back to the short name (the legend
      // carries the full one).
      const room = !chosen ? pw : atLeft ? x(chosen.delay_hours) - 14 - rx : rx - x(chosen.delay_hours) - 14;
      let refText = `Best worst case + tolerance: ${fmtNum(tol)}`;
      if (approxTextW(refText) > room) refText = `Tolerance: ${fmtNum(tol)}`;
      const refW = approxTextW(refText);
      refSpan = atLeft ? [rx, rx + refW, y(tol) - 6] : [rx - refW, rx, y(tol) - 6];
      nodes.push(svg("text", { x: rx, y: y(tol) - 6, "text-anchor": atLeft ? "start" : "end" }, refText));
    }

    for (const r of runs) {
      if (r.length > 1) {
        const d = r.map((c, i) => `${i ? "L" : "M"}${x(c.delay_hours)},${y(c.burden.nominal)}`).join(" ");
        nodes.push(svg("path", { class: "nominal", d }));
      }
      for (const c of r) nodes.push(svg("circle", { class: "marker", cx: x(c.delay_hours), cy: y(c.burden.nominal), r: 5 }));
    }

    // Selected marker: a ring plus a text label (never colour alone).
    if (chosen && chosen.burden) {
      const cx = x(chosen.delay_hours);
      nodes.push(svg("circle", { class: "selected-ring", cx, cy: y(chosen.burden.nominal), r: 10 }));
      const label = chosen.delay_hours === 0 ? "Selected (leave now)" : "Selected";
      const labelW = approxTextW(label);
      let anchor = "middle";
      if (cx + labelW / 2 > m.left + pw) anchor = "end";
      if (cx - labelW / 2 < m.left) anchor = "start";
      const lx0 = anchor === "start" ? cx : anchor === "end" ? cx - labelW : cx - labelW / 2;
      let labelY = y(chosen.burden.max) - 16;
      if (tol !== null && Math.abs(labelY - y(tol)) < 14) labelY = y(tol) - 16; // clear the dashed line
      // On narrow charts the reference label can reach the selected point: stack above it.
      if (refSpan && lx0 < refSpan[1] && lx0 + labelW > refSpan[0] && Math.abs(labelY - refSpan[2]) < 14) {
        labelY = refSpan[2] - 16;
      }
      labelY = Math.max(m.top + 12, labelY);
      nodes.push(svg("text", { class: "t-strong", x: cx, y: labelY, "text-anchor": anchor }, label));
    }

    // X axis: "+k h" (or "Leave now"), IST time beneath, "incomplete" for unrankable candidates.
    for (const c of cands) {
      const cx = x(c.delay_hours);
      const anchor = B > 0 && c.delay_hours === 0 ? "start" : B > 0 && c.delay_hours === B ? "end" : "middle";
      const tx = anchor === "start" ? cx - 6 : anchor === "end" ? cx + 6 : cx;
      nodes.push(svg("text", { x: tx, y: m.top + ph + 24, "text-anchor": anchor, class: "t-strong" },
        c.delay_hours === 0 ? (step < 80 ? "Now" : "Leave now") : `+${c.delay_hours} h`));
      nodes.push(svg("text", { x: tx, y: m.top + ph + 39, "text-anchor": anchor }, shortTime(c.departure_utc)));
      if (!c.burden) nodes.push(svg("text", { x: tx, y: m.top + ph + 54, "text-anchor": anchor }, "incomplete"));
    }
    nodes.push(svg("text", { class: "t-title", x: m.left + pw / 2, y: H - 6, "text-anchor": "middle" },
      "Departure (wait in hours, time in IST)"));

    // Hover layer: one hit column per candidate, wider than the marks. Click picks the candidate.
    const hover = svg("line", { class: "hover-line", y1: m.top, y2: m.top + ph, visibility: "hidden" });
    nodes.push(hover);
    root.replaceChildren(...nodes);
    frontierTip = makeTooltip(root, { left: 0, right: W, top: 0, bottom: H }, 30);
    for (const c of cands) {
      const cx = x(c.delay_hours);
      const left = Math.max(m.left - 12, cx - step / 2);
      const right = Math.min(m.left + pw + 12, cx + step / 2);
      const hit = svg("rect", { class: "hit", x: left, y: m.top, width: Math.max(24, right - left), height: ph });
      hit.addEventListener("pointerenter", () => showFrontierTip(c, cx, hover, y));
      hit.addEventListener("pointerleave", () => { hover.setAttribute("visibility", "hidden"); frontierTip.hide(); });
      hit.addEventListener("click", () => pick(c.id));
      root.insertBefore(hit, hover);
    }
    frontierTip.y = y;
    frontierTip.x = x;
    frontierTip.hover = hover;

    ui.frontierDesc.textContent = frontierSummary(data);
  }

  function frontierLines(c) {
    const head = { text: `${c.delay_hours === 0 ? "Leave now" : `+${c.delay_hours} h`} · ${fmtTime(c.departure_utc)}` };
    if (!c.burden) return [head, { text: "Incomplete forecast data", strong: true }];
    return [
      head,
      { text: `Worst case ${fmtNum(c.burden.max)} eq-km`, strong: true },
      { text: `Nominal ${fmtNum(c.burden.nominal)} eq-km` },
      { text: `0.8×–1.2× range ${fmtNum(c.burden.min)}–${fmtNum(c.burden.max)}` },
    ];
  }

  function showFrontierTip(c, cx, hover, y) {
    hover.setAttribute("x1", cx);
    hover.setAttribute("x2", cx);
    hover.setAttribute("visibility", "visible");
    frontierTip.show(cx, c.burden ? y(c.burden.nominal) : y(0) - 40, frontierLines(c));
  }

  function frontierSummary(data) {
    const cands = data.candidates;
    const first = cands[0];
    const last = cands[cands.length - 1];
    let text = `Chart of low-visibility burden for ${cands.length} departures from ` +
      `${fmtTime(first.departure_utc)} to ${fmtTime(last.departure_utc)}. `;
    const chosen = cands.find((c) => c.id === data.selected_candidate_id);
    if (first.burden) text += `Leaving now, the worst case is ${fmtNum(first.burden.max)} equivalent km. `;
    if (chosen && chosen.burden && chosen !== first) {
      text += `The selected departure, +${chosen.delay_hours} h, has a worst case of ${fmtNum(chosen.burden.max)}. `;
    }
    const incomplete = cands.filter((c) => !c.burden).length;
    if (incomplete) text += `${incomplete} departures have incomplete data. `;
    return text + "The same values are in the table below the chart.";
  }

  // ---------- T-41: candidate picker, segment strip and segment table -------------------------------

  function renderPicker() {
    const data = view.data;
    const buttons = data.candidates.map((c) => {
      const b = el("button", { attrs: { type: "button", "aria-pressed": c.id === view.pickedId ? "true" : "false" } });
      b.dataset.id = c.id;
      b.append(el("span", { className: "p-main" }, c.delay_hours === 0 ? "Leave now" : `+${c.delay_hours} h`));
      let sub = shortTime(c.departure_utc);
      if (c.id === data.selected_candidate_id) sub += " · selected";
      if (!c.rankable) sub += " · incomplete";
      b.append(el("span", { className: "p-sub" }, sub));
      b.addEventListener("click", () => pick(c.id));
      b.addEventListener("focus", () => {
        if (!frontierTip) return;
        const cx = frontierTip.x(c.delay_hours);
        showFrontierTip(c, cx, frontierTip.hover, frontierTip.y);
      });
      b.addEventListener("blur", () => { if (frontierTip) { frontierTip.hide(); frontierTip.hover.setAttribute("visibility", "hidden"); } });
      return b;
    });
    ui.picker.replaceChildren(...buttons);
  }

  // Arrow keys move between picker buttons (Tab still reaches each one).
  ui.picker.addEventListener("keydown", (event) => {
    if (!view.data || !["ArrowLeft", "ArrowRight"].includes(event.key)) return;
    const ids = view.data.candidates.map((c) => c.id);
    const i = ids.indexOf(view.pickedId);
    const next = event.key === "ArrowRight" ? Math.min(ids.length - 1, i + 1) : Math.max(0, i - 1);
    event.preventDefault();
    pick(ids[next], { focus: true });
  });

  function visClass(v) {
    if (v === null || v === undefined) return "vis-missing";
    if (v >= 1000) return "vis-c0";
    if (v >= 500) return "vis-c1";
    if (v >= 200) return "vis-c2";
    return "vis-c3";
  }
  const penalty = (v) => Math.min(1, Math.max(0, (CUTOFF_M - v) / CUTOFF_M));
  const fmtVis = (v) => (v === null || v === undefined ? "no data" : `${Math.round(v).toLocaleString("en-IN")} m`);

  function niceKmStep(totalKm, maxTicks) {
    for (const s of [5, 10, 20, 25, 50, 100, 200]) if (totalKm / s <= maxTicks) return s;
    return 500;
  }

  function renderSegments(data) {
    const c = data.candidates.find((x) => x.id === view.pickedId) || data.candidates[0];
    const bins = data.route.bins;
    const totalM = data.route.distance_m;
    const W = Math.max(300, Math.round(ui.stripFigure.clientWidth || 640));
    const H = 112;
    const m = { top: 8, right: 12, bottom: 44, left: 12 };
    const pw = W - m.left - m.right;
    const barH = 36;
    const xm = (meters) => m.left + (meters / totalM) * pw;
    const root = ui.strip;
    root.setAttribute("viewBox", `0 0 ${W} ${H}`);
    root.setAttribute("width", W);
    root.setAttribute("height", H);
    const nodes = [];

    const label = c.delay_hours === 0 ? "leaving now" : `waiting ${c.delay_hours} h`;
    ui.segCaption.textContent = `Departure ${fmtTime(c.departure_utc)} (${label}): ` +
      (c.burden ? `nominal burden ${fmtNum(c.burden.nominal)} eq-km, worst case ${fmtNum(c.burden.max)} eq-km.`
        : "forecast data are incomplete for this departure.");

    const etaRow = m.top + barH + 16;
    bins.forEach((bin, i) => {
      const v = c.bins[i].visibility_m;
      const x0 = xm(bin.start_m) + (i === 0 ? 0 : 1);       // 2px surface gap between cells
      const x1 = xm(bin.end_m) - (i === bins.length - 1 ? 0 : 1);
      const w = Math.max(1, x1 - x0);
      const cls = visClass(v);
      const rect = svg("rect", { class: `seg ${cls}`, x: x0, y: m.top, width: w, height: barH, rx: 3 });
      const tipLines = [
        { text: `Segment ${i + 1} · ${fmtNum(bin.start_m / 1000)}–${fmtNum(bin.end_m / 1000)} km` },
        { text: fmtVis(v), strong: true },
        { text: `ETA ${fmtTime(c.bins[i].eta_utc)}` },
      ];
      rect.addEventListener("pointerenter", () => stripTip.show(x0 + w / 2, m.top + barH / 2, tipLines));
      rect.addEventListener("pointerleave", () => stripTip.hide());
      nodes.push(rect);
      // Value inside the cell only when it fits; the table always has it.
      const text = v === null || v === undefined ? "no data" : Math.round(v).toLocaleString("en-IN");
      if (approxTextW(text, 12) + 8 <= w) {
        const ink = cls === "vis-missing" ? "on-missing" : (cls === "vis-c0" || cls === "vis-c1") ? "on-light" : "on-dark";
        nodes.push(svg("text", { class: ink, x: x0 + w / 2, y: m.top + barH / 2 + 4, "text-anchor": "middle", "pointer-events": "none" }, text));
      }
      const eta = shortTime(c.bins[i].eta_utc);
      if (approxTextW(eta, 12) + 6 <= w) {
        nodes.push(svg("text", { x: x0 + w / 2, y: etaRow, "text-anchor": "middle" }, eta));
      }
    });

    // km scale.
    const totalKm = totalM / 1000;
    const kmStep = niceKmStep(totalKm, Math.max(2, Math.floor(pw / 60)));
    const axisY = etaRow + 10;
    nodes.push(svg("line", { class: "axis", x1: m.left, x2: m.left + pw, y1: axisY, y2: axisY }));
    for (let km = 0; km <= totalKm + 1e-9; km += kmStep) {
      const xx = xm(km * 1000);
      const anchor = km === 0 ? "start" : xx > m.left + pw - 20 ? "end" : "middle";
      nodes.push(svg("line", { class: "axis", x1: xx, x2: xx, y1: axisY, y2: axisY + 4 }));
      nodes.push(svg("text", { x: xx, y: axisY + 17, "text-anchor": anchor }, km === 0 ? "0 km" : `${km}`));
    }
    root.replaceChildren(...nodes);
    const stripTip = makeTooltip(root, { left: 0, right: W, top: 0, bottom: H });

    ui.stripDesc.textContent = `Route strip of ${bins.length} segments over ${fmtNum(totalKm)} km for the departure at ` +
      `${fmtTime(c.departure_utc)}. Lowest modelled visibility ${fmtVis(c.min_visibility_m)}. ` +
      "Every segment's value is in the segments table.";

    const rows = bins.map((bin, i) => {
      const v = c.bins[i].visibility_m;
      const p = v === null || v === undefined ? null : penalty(v);
      const tr = el("tr");
      tr.append(
        el("td", {}, String(i + 1)),
        el("td", { className: "num" }, `${fmtNum(bin.start_m / 1000)}–${fmtNum(bin.end_m / 1000)}`),
        el("td", {}, fmtTime(c.bins[i].eta_utc)),
        el("td", { className: "num" }, v === null || v === undefined ? "no data" : fmtNum(v)),
        el("td", { className: "num" }, p === null ? "—" : `${Math.round(p * 100)}%`),
        el("td", { className: "num" }, p === null ? "—" : fmtNum((bin.distance_m / 1000) * p)),
      );
      return tr;
    });
    ui.segBody.replaceChildren(...rows);
  }

  // ---------- T-42: provenance, notices and attribution ---------------------------------------------

  function fact(dt, dd) {
    return [el("dt", {}, dt), el("dd", {}, dd)];
  }

  function renderProvenance(data) {
    const p = data.provenance || {};
    const r = data.route;
    const s = data.selection;
    const live = data.mode === "live";
    const archived = !live && p.data_kind === "archived_model";
    const kind = live ? "LIVE · model forecast" : p.data_kind === "archived_model" ? "REPLAY · archived model output" : "REPLAY · synthetic";
    const offsets = r.bins.map((b) => b.grid_offset_km).filter((o) => o !== null && o !== undefined);
    const facts = [
      ...fact("Data", `${kind}. ${p.data_label || ""}`.trim()),
      ...fact("Route", `${r.label} — ${fmtNum(r.distance_m / 1000)} km, about ${fmtNum(r.nominal_duration_s / 3600)} h. ` +
        (r.source === "amazon_location" ? "Source: Amazon Location Service." : "Source: authored synthetic route (not Amazon Location output).")),
      ...fact("Route fetched", p.route_retrieved_utc ? fmtTime(p.route_retrieved_utc) : "Not applicable (replay)"),
      ...fact("Weather", p.weather_provider === "open-meteo" ? `Open-Meteo forecast, model ${p.weather_model}`
        : archived ? `Archived model output (${p.weather_model}) from the Open-Meteo Historical Forecast API; not observations`
        : "Fixture values (no weather model)"),
      ...(archived
        ? fact("Weather captured", p.weather_retrieved_utc ? fmtTimeFull(p.weather_retrieved_utc) : "Unknown")
        : fact("Weather fetched", p.weather_retrieved_utc ? fmtTime(p.weather_retrieved_utc) : "Not applicable (fixture)")),
      ...fact("Model run time", !live ? "Not applicable (replay)"
        : p.model_run_utc ? `${fmtTimeFull(p.model_run_utc)} (latest available run when fetched)` : "Run time unavailable"),
      ...fact("Segments", `${r.bin_count} equal-distance segments of about ${fmtNum(r.distance_m / 1000 / r.bin_count)} km` +
        (offsets.length ? `; largest distance to a model grid point ${fmtNum(Math.max(...offsets))} km.`
          : archived ? "; model grid distances are in the scenario notes." : "; no model grid (fixture).")),
      ...fact("Baseline departure", fmtTime(data.baseline_departure_utc)),
      ...fact("Travel-time scenarios", s.timing_multipliers.map((x) => `${x.toFixed(1)}×`).join(", ")),
      ...fact("Penalty", `Linear below ${s.penalty_cutoff_m.toLocaleString("en-IN")} m: a km at 0 m counts as 1 equivalent km, ` +
        "a km at 500 m as 0.5, and nothing counts at 1,000 m or more."),
      ...fact("Tolerance", `${fmtNum(s.tolerance_equivalent_km)} equivalent km (the larger of 1 km and 2% of the route).`),
      ...fact("Selection rule", "The earliest departure whose worst case is within the tolerance of the best worst case. " +
        "If that is the baseline, no later departure is suggested."),
      ...fact("Algorithm version", data.algorithm_version),
      ...fact("Request ID", data.request_id),
    ];
    if (p.scenario) {
      facts.push(...fact("Scenario", p.scenario.description));
      for (const note of p.scenario.notes || []) facts.push(...fact("Scenario note", note));
    }
    ui.provList.replaceChildren(...facts);

    ui.warnList.replaceChildren(...(data.warnings || []).map((w) => el("li", {}, w.message)));

    const links = (p.attribution || []).map((a) => {
      const li = el("li");
      if (typeof a.url === "string" && a.url.startsWith("https://")) {
        const link = el("a", { attrs: { href: a.url, rel: "noopener" } }, a.text);
        li.append(link);
      } else {
        li.textContent = a.text;
      }
      return li;
    });
    if (!links.length) links.push(el("li", {}, "No external data was used for this result (authored fixture)."));
    ui.attrList.replaceChildren(...links);
  }

  let lastWidth = 0;
  if (typeof ResizeObserver === "function") {
    new ResizeObserver((entries) => {
      const w = Math.round(entries[0].contentRect.width);
      if (w && Math.abs(w - lastWidth) > 4) { lastWidth = w; renderCharts(); }
    }).observe(ui.frontierFigure);
  }

  // ---------- wiring -------------------------------------------------------------------------------

  function delayHours() {
    const n = Number.parseInt(ui.delay.value, 10);
    return Number.isInteger(n) && n >= 0 && n <= 6 ? n : 4;
  }

  function syncStartChoice() {
    ui.laterTime.disabled = !ui.startLater.checked;
    if (!ui.startLater.checked) {
      ui.timeError.hidden = true;
      ui.laterTime.removeAttribute("aria-invalid");
    }
  }

  ui.startNow.addEventListener("change", syncStartChoice);
  ui.startLater.addEventListener("change", syncStartChoice);

  ui.liveForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const body = { mode: "live", corridor_id: ui.corridor.value, max_delay_hours: delayHours() };
    if (ui.startLater.checked) {
      const result = plannedStartIso(ui.laterTime.value, Date.now());
      if (result.error) {
        ui.timeError.textContent = result.error;
        ui.timeError.hidden = false;
        ui.laterTime.setAttribute("aria-invalid", "true");
        ui.laterTime.focus();
        return;
      }
      ui.timeError.hidden = true;
      ui.laterTime.removeAttribute("aria-invalid");
      body.planned_start_utc = result.iso;
    }
    submit(body);
  });

  ui.replayForm.addEventListener("submit", (event) => {
    event.preventDefault();
    submit({ mode: "replay", scenario_id: ui.scenario.value, max_delay_hours: delayHours() });
  });

  ui.retry.addEventListener("click", () => {
    if (lastRequest) submit(lastRequest);
  });

  syncStartChoice();
})();
