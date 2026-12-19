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
  };

  // ---------- formatting -------------------------------------------------------------

  const timeFmt = new Intl.DateTimeFormat("en-IN", {
    timeZone: TZ, hour: "2-digit", minute: "2-digit", hour12: false,
  });
  const dateFmt = new Intl.DateTimeFormat("en-IN", { timeZone: TZ, day: "numeric", month: "short" });
  const dayKeyFmt = new Intl.DateTimeFormat("en-CA", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" });
  const one = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

  function fmtTime(iso) {
    const d = new Date(iso);
    const t = timeFmt.format(d);
    return dayKeyFmt.format(d) === dayKeyFmt.format(new Date()) ? `${t} IST` : `${t} IST, ${dateFmt.format(d)}`;
  }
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
    renderCards(data);
    renderTable(data);
    ui.idle.hidden = true;
    ui.result.hidden = false;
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
