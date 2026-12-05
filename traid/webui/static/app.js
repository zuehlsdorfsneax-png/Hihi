/* TRAID – neue Oberfläche (Version 4.0).
 * Ohne Fremd-Framework: kleine Helfer für Elemente, eine Seite je Navigationspunkt, regelmäßiges Nachladen.
 * Alle Texte aus dem Programm werden als Text gesetzt (nie als HTML) – Namen von Kursquellen sind fremde Daten.
 * Diagramme: TradingView Lightweight Charts (Apache 2.0, siehe vendor/NOTICE-lightweight-charts.txt). */
"use strict";
(() => {
  const S = {
    token: "", page: "overview", session: null, state: null, toastSeen: 0, timers: [], current: null,
    online: true, theme: "system",
  };
  const nf2 = new Intl.NumberFormat("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const nf0 = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 0 });
  const eur = (v) => (v == null ? "–" : nf2.format(v) + " €");
  const TZ = -new Date().getTimezoneOffset() * 60;          // Diagramme zeigen Ortszeit
  const tone = (v) => (v > 0 ? "pos" : v < 0 ? "neg" : "");

  // ------------------------------------------------------------------ Grundlagen
  function initToken() {
    const hash = location.hash || "";
    const t = /[#&]t=([^&]+)/.exec(hash);
    if (t) {
      S.token = decodeURIComponent(t[1]);
      try { sessionStorage.setItem("traid-t", S.token); } catch (e) { /* privat */ }
      const p = /[#&]p=([^&]+)/.exec(hash);
      if (p) S.page = decodeURIComponent(p[1]);
      history.replaceState(null, "", location.pathname);    // Zugangscode nicht in der Adresszeile stehen lassen
    } else {
      try { S.token = sessionStorage.getItem("traid-t") || ""; } catch (e) { S.token = ""; }
    }
  }

  async function api(path, body) {
    const opts = { headers: { "X-Traid-Token": S.token } };
    if (body !== undefined) {
      opts.method = "POST";
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    let res;
    try {
      res = await fetch("/api/" + path, opts);
    } catch (e) {
      setOnline(false);
      throw new Error("TRAID antwortet nicht.");
    }
    setOnline(true);
    let data = {};
    try { data = await res.json(); } catch (e) { data = {}; }
    if (!res.ok) {
      const err = new Error(data.error || "Fehler " + res.status);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "class") el.className = v;
        else if (k === "text") el.textContent = v;
        else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
        else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
        else if (v === true) el.setAttribute(k, "");
        else el.setAttribute(k, String(v));
      }
    }
    for (const kid of kids.flat()) {
      if (kid === null || kid === undefined || kid === false) continue;
      el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    }
    return el;
  }
  const clear = (el) => { while (el.firstChild) el.removeChild(el.firstChild); return el; };

  const ICONS = {
    home: "M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z",
    chart: "M4 19V5M4 19h16M8 15l3.5-4 3 2.5L20 7",
    clock: "M12 7v5l3 2M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18z",
    analysis: "M5 20V11M10 20V6M15 20v-8M20 20V9",
    pulse: "M3 12h4l2.5-6 4 12 2.5-6H21",
    doc: "M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6",
    gear: "M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM19.4 13.5l1.6 1.2-1.8 3.1-1.9-.6a7 7 0 0 1-2.1 1.2L15 20.5h-3.6l-.4-2.1a7 7 0 0 1-2.1-1.2l-1.9.6-1.8-3.1 1.6-1.2a7 7 0 0 1 0-2.6L3.2 9.3 5 6.2l1.9.6A7 7 0 0 1 9 5.6L9.4 3.5H13l.4 2.1a7 7 0 0 1 2.1 1.2l1.9-.6 1.8 3.1-1.6 1.2a7 7 0 0 1 0 2.6z",
    classic: "M4 5h16v12H4zM9 21h6M12 17v4",
    logout: "M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10",
    stop: "M12 3l9 16H3zM12 10v4M12 17.5v.5",
    play: "M8 5v14l11-7z",
    pause: "M8 5h3v14H8zM13 5h3v14h-3z",
    trade: "M4 8h13l-3-3M20 16H7l3 3",
    list: "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01",
    target: "M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18zM12 16a4 4 0 1 1 0-8 4 4 0 0 1 0 8zM12 12h.01",
    shield: "M12 3l8 3v6c0 4.5-3.4 8-8 9-4.6-1-8-4.5-8-9V6z",
    expert: "M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M14 4v4M8 10v4M16 16v4",
  };
  function icon(name) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", ICONS[name] || "");
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "1.7");
    path.setAttribute("stroke-linecap", "round");
    path.setAttribute("stroke-linejoin", "round");
    svg.append(path);
    return svg;
  }

  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function applyTheme(theme) {
    S.theme = theme || "system";
    const root = document.documentElement;
    if (S.theme === "light" || S.theme === "dark") root.dataset.theme = S.theme;
    else root.dataset.theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (S.theme === "system") { applyTheme("system"); rerender(); }
  });

  let offlineBar = null;
  function setOnline(on) {
    if (on === S.online) return;
    S.online = on;
    if (!on) {
      offlineBar = h("div", { class: "offline", text: "Keine Verbindung zu TRAID – das Programm wurde beendet oder ist beschäftigt." });
      document.body.append(offlineBar);
    } else if (offlineBar) {
      offlineBar.remove();
      offlineBar = null;
    }
  }

  // ------------------------------------------------------------------ Hinweise und Dialoge
  function toast(title, text, kind) {
    const box = document.getElementById("toasts");
    const el = h("div", { class: "toast " + (kind || "") }, h("b", { text: title }), text ? h("div", { text }) : null);
    box.append(el);
    while (box.children.length > 4) box.firstChild.remove();
    setTimeout(() => el.remove(), kind === "neg" || kind === "warn" ? 12000 : 8000);
    el.addEventListener("click", () => el.remove());
  }

  function dialog({ title, text, ok = "OK", cancel = "Abbrechen", danger = false, input = null }) {
    return new Promise((resolve) => {
      const root = document.getElementById("modal-root");
      let field = null;
      if (input) field = h("input", { type: input.type || "text", placeholder: input.placeholder || "", "aria-label": input.label || title });
      const close = (value) => { clear(root); document.removeEventListener("keydown", onKey); resolve(value); };
      const okBtn = h("button", { class: "btn " + (danger ? "danger" : "primary"), text: ok,
        onclick: () => close(field ? field.value : true) });
      const onKey = (e) => {
        if (e.key === "Escape") close(null);
        if (e.key === "Enter" && field) close(field.value);
      };
      document.addEventListener("keydown", onKey);
      const box = h("div", { class: "backdrop", onclick: (e) => { if (e.target === box) close(null); } },
        h("div", { class: "dialog", role: "dialog", "aria-modal": "true", "aria-label": title },
          h("h3", { text: title }),
          ...(Array.isArray(text) ? text : [text]).map((t) => h("p", { text: t })),
          field,
          h("div", { class: "actions" }, cancel ? h("button", { class: "btn", text: cancel, onclick: () => close(null) }) : null, okBtn)));
      root.append(box);
      (field || okBtn).focus();
    });
  }

  // ---- Stufe wechseln (Version 4.1): ohne alles zu verkaufen, mit Vorschau auf den eigenen Bestand
  const PLAN_MARK = { sell: "−", keep: "=", new: "+", drop: "×", manual: "·", info: "i" };
  async function levelDialog(preselect, after) {
    let levels;
    try { levels = (await api("levels")).levels; } catch (e) { toast("Nicht möglich", e.message, "neg"); return; }
    const current = (levels.find((l) => l.current) || {}).key || null;
    let key = preselect || current || (levels.find((l) => l.recommended) || levels[0]).key;
    const root = document.getElementById("modal-root");
    const list = h("div", { class: "pick-list", role: "radiogroup", "aria-label": "Stufe" });
    const preview = h("div", { class: "plan", "aria-live": "polite" });
    const okBtn = h("button", { class: "btn primary", text: "Wechseln", disabled: true });
    let seq = 0;
    const onKey = (e) => { if (e.key === "Escape") close(); };
    function close() { clear(root); document.removeEventListener("keydown", onKey); }
    function mark() { list.querySelectorAll("label").forEach((r) => r.classList.toggle("sel", r.dataset.key === key)); }
    async function load() {
      const mine = ++seq;
      okBtn.disabled = true;
      clear(preview);
      preview.append(h("p", { class: "muted", text: "Vorschau wird berechnet …" }));
      let plan;
      try { plan = await api("level/plan?key=" + encodeURIComponent(key)); } catch (e) {
        if (mine !== seq) return;
        clear(preview); preview.append(h("p", { text: e.message })); return;
      }
      if (mine !== seq) return;
      clear(preview).append(...planLines(plan));
      okBtn.disabled = plan.same;
      okBtn.textContent = plan.same ? "Schon eingestellt" : plan.broker ? "Im klassischen Fenster bestätigen" : `Zu „${plan.title}“ wechseln`;
    }
    for (const l of levels) {
      const radio = h("input", { type: "radio", name: "lvl", value: l.key, checked: l.key === key, "aria-label": l.name });
      radio.addEventListener("change", () => { key = l.key; mark(); load(); });
      list.append(h("label", { class: "pick", "data-key": l.key }, radio,
        h("span", { class: "grow" }, h("b", { text: l.name + (l.current ? " · jetzt" : l.recommended ? " · empfohlen" : "") }), h("small", { text: l.what })),
        h("span", { class: "num small" }, h("span", { text: l.from2018 }), h("small", { class: "neg", text: l.dd2018 }))));
    }
    okBtn.addEventListener("click", async () => {
      okBtn.disabled = true;
      const res = await run(() => api("level", { key }), "Stufe");
      if (res) { close(); if (after) after(); } else okBtn.disabled = false;
    });
    document.addEventListener("keydown", onKey);
    const box = h("div", { class: "backdrop", onclick: (e) => { if (e.target === box) close(); } },
      h("div", { class: "dialog wide", role: "dialog", "aria-modal": "true", "aria-label": "Stufe wechseln" },
        h("h3", { text: "Stufe wechseln" }),
        h("p", { text: "Dein Bestand bleibt – TRAID verkauft nur, was nicht zur neuen Stufe gehört, und handelt sonst nur die Unterschiede." }),
        list,
        h("h4", { text: "Was mit deinem Depot passiert" }),
        preview,
        h("p", { class: "faint small", text: "Zahlen: was aus 10.000 € von 2018 bis Ende November 2026 wurde und der größte Rückgang (Live-Simulation, vor Steuern). Vergangenheit – keine Vorhersage. Gewinn ist nicht garantiert." }),
        h("div", { class: "actions" }, h("button", { class: "btn", text: "Abbrechen", onclick: close }), okBtn)));
    root.append(box);
    mark();
    load();
    okBtn.focus();
  }

  function planLines(plan) {
    return plan.lines.map((ln) => h("div", { class: "line " + ln.kind }, h("i", { text: PLAN_MARK[ln.kind] || "·", "aria-hidden": "true" }), h("span", { text: ln.text })));
  }

  // ---- Eigene Auswahl „was der Autopilot kaufen darf“ übernehmen (Version 4.2): Vorschau wie beim Stufenwechsel
  async function selectionDialog(sel, after) {
    const qs = "assets=" + encodeURIComponent(sel.assets.join(",")) + Object.entries(sel.flags).map(([k, v]) => `&${k}=${v ? 1 : 0}`).join("");
    let plan;
    try { plan = await api("assets/plan?" + qs); } catch (e) { toast("Nicht möglich", e.message, "neg"); return; }
    const intro = plan.key ? `Deine Häkchen entsprechen genau der Stufe „${plan.title}“.` :
      "Eigene Auswahl: Dafür gibt es keine gemessenen Zahlen – gemessen sind nur die fünf Stufen.";
    const ok = await dialog({ title: "Auswahl übernehmen", ok: plan.same ? "Schließen" : plan.broker ? "Im klassischen Fenster ändern" : "Übernehmen",
      cancel: plan.same ? null : "Abbrechen", text: [intro, ...plan.lines.map((l) => l.text), "Gewinn ist nicht garantiert."] });
    if (!ok || plan.same) return;
    const res = await run(() => api("assets", { assets: sel.assets, ...sel.flags }), "Auswahl");
    if (res && after) after();
  }

  async function run(fn, okTitle) {
    try {
      const res = await fn();
      if (okTitle && res && res.message) toast(okTitle, res.message, "pos");
      return res;
    } catch (e) {
      toast("Nicht möglich", e.message, "neg");
      return null;
    }
  }

  // ------------------------------------------------------------------ Diagramme
  function chartTheme() {
    return {
      text: cssVar("--muted"), grid: cssVar("--chart-grid"), line: cssVar("--chart-line"), fill: cssVar("--chart-fill"),
      bench: cssVar("--chart-bench"), pos: cssVar("--pos"), neg: cssVar("--neg"), border: cssVar("--border"),
      font: cssVar("--font"),
    };
  }

  function makeChart(el, extra) {
    if (!window.LightweightCharts) return null;
    const c = chartTheme();
    const chart = LightweightCharts.createChart(el, Object.assign({
      autoSize: true,
      layout: { background: { type: "solid", color: "transparent" }, textColor: c.text, fontFamily: c.font, fontSize: 12,
                attributionLogo: true },
      grid: { vertLines: { visible: false }, horzLines: { color: c.grid } },
      rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.12, bottom: 0.08 } },
      timeScale: { borderVisible: false, timeVisible: true, secondsVisible: false, fixLeftEdge: true, fixRightEdge: true },
      crosshair: { mode: 0, vertLine: { labelBackgroundColor: c.text }, horzLine: { labelBackgroundColor: c.text } },
      localization: { locale: "de-DE", priceFormatter: (p) => nf2.format(p) },
      handleScale: { axisPressedMouseMove: { time: true, price: false } },
    }, extra || {}));
    return chart;
  }

  const localTime = (points) => points.map(([t, v]) => ({ time: t + TZ, value: v }));
  const dayKey = (t) => new Date(t * 1000).toISOString().slice(0, 10);
  function samePoints(a, b) {
    return a && b && a.length === b.length && (!a.length || (a[a.length - 1][0] === b[b.length - 1][0] && a[a.length - 1][1] === b[b.length - 1][1]));
  }

  function setPlaceholder(box, text) {
    let ph = box.querySelector(".placeholder");
    if (!text) { if (ph) ph.remove(); return; }
    if (!ph) { ph = h("div", { class: "placeholder" }); box.append(ph); }
    ph.textContent = text;
  }

  // ------------------------------------------------------------------ Gerüst
  const NAV = [
    ["overview", "Übersicht", "home"], ["charts", "Charts", "chart"], ["timetravel", "Zeitreise", "clock"],
    ["analysis", "Analyse", "analysis"], ["activity", "Verlauf", "pulse"], ["reports", "Berichte", "doc"],
    ["settings", "Einstellungen", "gear"],
  ];
  // Expertenansicht (Version 4.2): zusätzliche Seiten, Schalter unten in der Seitenleiste
  const NAV_EXPERT = [
    ["trade", "Handel", "trade"], ["positions", "Positionen", "list"], ["signals", "Signale", "target"], ["risk", "Risiko", "shield"],
  ];
  const TITLES = Object.fromEntries(NAV.concat(NAV_EXPERT).map(([k, t]) => [k, t]));
  const isExpertPage = (key) => NAV_EXPERT.some(([k]) => k === key);

  function stopTimers() {
    for (const t of S.timers) clearInterval(t);
    S.timers = [];
    if (S.current && S.current.destroy) S.current.destroy();
    S.current = null;
  }
  function every(ms, fn) {
    fn();
    S.timers.push(setInterval(fn, ms));
  }

  async function start() {
    initToken();
    if (!S.token) {
      document.getElementById("app").textContent = "Bitte TRAID über das Programm öffnen (Zugangscode fehlt).";
      return;
    }
    ping();
    setInterval(ping, 4000);
    document.addEventListener("visibilitychange", ping);
    await route();
  }

  function ping() {
    api("ping", { visible: document.visibilityState === "visible" }).catch(() => {});
  }

  async function route() {
    try {
      S.session = await api("session");
    } catch (e) {
      setTimeout(route, 1500);
      return;
    }
    applyTheme(S.session.theme);
    if (S.session.stage === "login") renderLogin();
    else renderShell();
  }

  function rerender() {
    if (!S.session) return;
    if (S.session.stage === "login") renderLogin();
    else showPage(S.page);
  }

  function renderShell() {
    stopTimers();
    const app = clear(document.getElementById("app"));
    app.className = "app";
    const acct = S.session.account || {};
    const navBtn = ([key, label, ic]) => h("button", { "data-page": key, onclick: () => showPage(key) }, icon(ic), h("span", { text: label }));
    const expert = !!S.session.expert;
    const nav = h("nav", { class: "nav", "aria-label": "Seiten" }, NAV.slice(0, 2).map(navBtn),
      expert ? h("div", { class: "nav-label", text: "Experte" }) : null, expert ? NAV_EXPERT.map(navBtn) : null,
      expert ? h("div", { class: "nav-label", text: "Mehr" }) : null, NAV.slice(2).map(navBtn));
    const side = h("aside", { class: "side" },
      h("div", { class: "brand" }, h("img", { src: "icon.svg", alt: "" }), h("span", { text: "TRAID" })),
      h("div", { class: "acct" }, h("div", { class: "name", text: acct.name || "Konto" }),
        h("div", { class: "meta" }, h("span", { class: "tag" + (acct.live ? " live" : ""), text: acct.kind || "" }),
          h("span", { id: "side-level" }))),
      nav,
      h("div", { class: "spacer" }),
      h("div", { class: "foot nav" },
        h("button", { onclick: toggleExpert, "aria-pressed": expert ? "true" : "false", title: "Mehr sehen: Handel von Hand, Positionen, Signale, Risiko" },
          icon("expert"), h("span", { text: expert ? "Expertenansicht aus" : "Expertenansicht" })),
        h("button", { onclick: () => run(() => api("classic", { page: "" })), title: "Alle Einstellungen, Broker, Echtgeld, Experten-Seiten" },
          icon("classic"), h("span", { text: "Klassische Ansicht" })),
        h("button", { onclick: logout }, icon("logout"), h("span", { text: "Konto wechseln" }))),
      h("div", { class: "version", text: "Version " + S.session.version }));
    const top = h("div", { class: "top" },
      h("h1", { id: "page-title" }),
      h("div", { class: "state", id: "top-state" }, h("span", { class: "dot", id: "top-dot" }), h("span", { id: "top-text" })),
      h("button", { class: "btn primary", id: "btn-auto", onclick: toggleAutopilot }, h("span", { text: "Autopilot starten" })),
      h("button", { class: "btn danger", id: "btn-notaus", onclick: notaus, title: "Alle Aufträge stornieren und alle Positionen schließen" },
        icon("stop"), h("span", { text: "Not-Aus" })));
    const main = h("main", { class: "main", id: "main" }, top, h("div", { class: "page", id: "page" }));
    app.append(side, main);
    S.timers = [];
    if (S.topTimer) clearInterval(S.topTimer);
    S.topTimer = setInterval(topLoop, 2000);
    topLoop();
    showPage(TITLES[S.page] && (expert || !isExpertPage(S.page)) ? S.page : "overview");
  }

  async function toggleExpert() {
    const res = await run(() => api("expert", { on: !S.session.expert }));
    if (!res) return;
    S.session.expert = !!res.expert;
    if (!S.session.expert && isExpertPage(S.page)) S.page = "overview";
    renderShell();
  }

  async function topLoop() {
    if (!S.session || S.session.stage !== "open") return;
    try {
      const st = await api("state?toast=" + S.toastSeen);
      S.state = st;
      updateTop(st);
      for (const t of st.toasts || []) {
        S.toastSeen = Math.max(S.toastSeen, t.id);
        toast(t.title, t.text, t.tone === "pos" ? "pos" : t.tone === "warn" ? "warn" : "");
      }
    } catch (e) {
      if (e.status === 409) route();          // Konto wurde geschlossen
    }
  }

  function updateTop(st) {
    const dot = document.getElementById("top-dot");
    const txt = document.getElementById("top-text");
    const btn = document.getElementById("btn-auto");
    const lvl = document.getElementById("side-level");
    if (!dot) return;
    dot.className = "dot" + (st.trading ? " on" : st.notaus ? " warn" : "");
    txt.textContent = st.notaus ? "Not-Aus aktiv" : st.trading ? "Autopilot arbeitet" : st.loading ? "Konto wird geladen …" : "Autopilot aus";
    clear(btn).append(st.trading ? icon("pause") : icon("play"), h("span", { text: st.trading ? "Autopilot anhalten" : "Autopilot starten" }));
    btn.className = "btn " + (st.trading ? "" : "primary");
    if (lvl) lvl.textContent = st.level || "";
  }

  async function toggleAutopilot() {
    const st = S.state || {};
    if (st.trading) {
      await run(() => api("autopilot", { action: "pause" }), "Autopilot angehalten");
    } else {
      if (st.account && st.account.live) {
        const ok = await dialog({ title: "Echtes Geld", text: ["Der Start mit echtem Geld wird im klassischen Fenster bestätigt – mit dem Wort ECHTGELD, Häkchen, Budget-Deckel und PIN, wie bisher.", "Gewinn ist nicht garantiert."], ok: "Weiter zur Bestätigung" });
        if (!ok) return;
      }
      await run(() => api("autopilot", { action: "start" }), "Autopilot");
    }
    topLoop();
  }

  async function notaus() {
    const ok = await dialog({ title: "Not-Aus auslösen?", danger: true, ok: "Not-Aus auslösen",
      text: ["Alle offenen Aufträge werden storniert und ALLE Positionen sofort zum Marktpreis geschlossen. Der Autopilot stoppt.",
             "Gedacht für Notfälle – bei echtem Geld entstehen dabei Gebühren und eventuell Steuern."] });
    if (!ok) return;
    await run(() => api("notaus", {}), "Not-Aus");
    topLoop();
  }

  async function logout() {
    const ok = await dialog({ title: "Konto wechseln?", ok: "Abmelden",
      text: (S.state && S.state.trading) ? ["Der Autopilot läuft. Beim Abmelden hört er auf zu handeln – dein Bestand bleibt im Konto und ist beim nächsten Öffnen wieder da."] : ["Zurück zur Kontenauswahl."] });
    if (!ok) return;
    await run(() => api("logout", {}));
    setTimeout(route, 900);
  }

  function showPage(key) {
    stopTimers();
    S.page = key;
    document.querySelectorAll(".nav button[data-page]").forEach((b) => {
      if (b.dataset.page === key) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    });
    const title = document.getElementById("page-title");
    if (title) title.textContent = TITLES[key] || "";
    const page = clear(document.getElementById("page"));
    const main = document.getElementById("main");
    if (main) main.scrollTop = 0;
    S.current = (PAGES[key] || PAGES.overview)(page);
  }

  // ------------------------------------------------------------------ Kontenauswahl
  function renderLogin() {
    stopTimers();
    if (S.topTimer) { clearInterval(S.topTimer); S.topTimer = null; }
    const app = clear(document.getElementById("app"));
    app.className = "app login";
    const list = h("div", { class: "accounts" });
    const wrap = h("div", { class: "login-wrap" },
      h("div", { class: "brand" }, h("img", { src: "icon.svg", alt: "", style: { width: "30px", height: "30px" } }), h("span", { text: "TRAID" })),
      h("p", { class: "muted", text: "Wähle ein Konto. Jedes Konto ist ein eigenes Depot mit eigenem Geld, eigenen Einstellungen und eigener Geschichte." }),
      h("div", { id: "notice" }),
      list,
      h("div", { class: "card mt" }, h("header", {}, h("h2", { text: "Neues Simulationskonto" })),
        h("div", { class: "body" }, newAccountForm())),
      h("p", { class: "muted small mt" }, "Echtgeld- und Demokonten (Kraken, Interactive Brokers, Alpaca) richtest du in der ",
        h("a", { href: "#", onclick: (e) => { e.preventDefault(); toClassic(); }, text: "klassischen Ansicht" }),
        " ein – mit PIN, Budget-Deckel und Prüfung des API-Schlüssels."));
    app.append(wrap);
    loadAccounts(list);
    S.timers.push(setInterval(() => loadAccounts(list), 5000));
  }

  async function toClassic() {
    const ok = await dialog({ title: "Klassische Ansicht", text: "TRAID startet die klassische Kontenauswahl. Die neue Oberfläche schließt sich.", ok: "Wechseln" });
    if (ok) api("classic", {}).catch(() => {});
  }

  async function loadAccounts(list) {
    let data;
    try { data = await api("accounts"); } catch (e) { return; }
    if (S.session && S.session.stage === "login") {
      const s = await api("session").catch(() => null);
      if (s && s.stage === "open") { S.session = s; renderShell(); return; }
    }
    const notice = document.getElementById("notice");
    if (notice) {
      clear(notice);
      if (data.notice) notice.append(h("div", { class: "notice", text: data.notice }));
    }
    if (list.dataset.sig === JSON.stringify(data.accounts)) return;
    list.dataset.sig = JSON.stringify(data.accounts);
    clear(list);
    if (!data.accounts.length) list.append(h("div", { class: "empty", text: "Noch kein Konto – lege unten ein Simulationskonto an." }));
    for (const a of data.accounts) {
      const pinBox = h("div");
      const row = h("button", { class: "account" + (a.live ? " live" : ""), onclick: () => openAccount(a, pinBox) },
        h("div", {},
          h("div", { class: "n", text: a.name }),
          h("div", { class: "m" }, h("span", { class: "tag" + (a.live ? " live" : ""), text: a.kind }), "  ",
            (a.risk ? a.risk.split(" (")[0] + " · " : "") + "eröffnet am " + a.created + (a.pin ? " · PIN" : "")),
          pinBox),
        h("div", { class: "v" }, h("b", { text: a.valueText }), h("span", { class: a.pnlText ? tone(a.pnl) : "muted small", text: a.pnlText ? a.pnlText + " seit Eröffnung" : (a.valueNote || "") })));
      list.append(row);
    }
  }

  async function openAccount(a, pinBox) {
    if (a.pin && !pinBox.firstChild) {
      const field = h("input", { type: "password", inputmode: "numeric", placeholder: "PIN", "aria-label": "PIN", style: { width: "140px" },
        onclick: (e) => e.stopPropagation(), onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); go(); } } });
      const go = async () => {
        try {
          await api("accounts/open", { id: a.id, pin: field.value });
          waitOpen();
        } catch (e) { toast("Anmelden", e.message, "neg"); field.select(); }
      };
      pinBox.append(h("div", { class: "pinrow" }, field, h("span", { class: "btn primary small", role: "button", tabindex: "0", text: "Öffnen", onclick: (e) => { e.stopPropagation(); go(); } })));
      field.focus();
      return;
    }
    if (a.pin) return;
    try {
      await api("accounts/open", { id: a.id, pin: "" });
      waitOpen();
    } catch (e) { toast("Anmelden", e.message, "neg"); }
  }

  function waitOpen() {
    const app = document.getElementById("app");
    clear(app).append(h("div", { class: "boot", text: "Konto wird geöffnet …" }));
    let tries = 0;
    const t = setInterval(async () => {
      tries += 1;
      const s = await api("session").catch(() => null);
      if (s && s.stage === "open") { clearInterval(t); S.session = s; applyTheme(s.theme); renderShell(); }
      else if (s && s.notice) { clearInterval(t); renderLogin(); }
      else if (tries > 120) { clearInterval(t); renderLogin(); }
    }, 400);
  }

  function newAccountForm() {
    const name = h("input", { type: "text", placeholder: "z. B. Mein Testdepot", "aria-label": "Name" });
    const cash = h("input", { type: "text", value: "10.000", "aria-label": "Startgeld" });
    const level = h("select", { "aria-label": "Stufe" });
    api("levels").then((d) => {
      for (const l of d.levels) level.append(h("option", { value: l.key, text: `${l.name} – ${l.what}${l.recommended ? " (empfohlen)" : ""}`, selected: l.recommended }));
    }).catch(() => {});
    const create = async () => {
      try {
        const res = await api("accounts/new", { name: name.value, cash: cash.value, level: level.value });
        await api("accounts/open", { id: res.id, pin: "" });
        waitOpen();
      } catch (e) { toast("Neues Konto", e.message, "neg"); }
    };
    return h("div", { class: "stack" },
      h("div", { class: "grid", style: { gridTemplateColumns: "1.4fr 1fr 1.6fr", gap: "12px" } },
        h("label", { class: "field" }, "Name", name), h("label", { class: "field" }, "Startgeld (virtuell, €)", cash),
        h("label", { class: "field" }, "Stufe", level)),
      h("div", { class: "row between" }, h("span", { class: "muted small", text: "Simulation mit echten Kursen – kein echtes Geld, kein Broker nötig." }),
        h("button", { class: "btn primary", text: "Anlegen und öffnen", onclick: create })));
  }

  // ------------------------------------------------------------------ Seiten
  const PAGES = {};

  // ---- Übersicht
  PAGES.overview = (page) => {
    const value = h("div", { class: "value", text: "–" });
    const change = h("div", { class: "change" });
    const lines = h("div", { class: "lines" });
    const box = h("div", { class: "chart" });
    const ranges = h("div", { class: "seg", role: "group", "aria-label": "Zeitraum" });
    let range = "all";
    for (const [k, label] of [["1w", "1 W"], ["1m", "1 M"], ["3m", "3 M"], ["1y", "1 J"], ["all", "Alles"]]) {
      ranges.append(h("button", { "aria-pressed": k === range ? "true" : "false", text: label, onclick: (e) => {
        range = k;
        ranges.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === e.currentTarget ? "true" : "false"));
        applyRange();
      } }));
    }
    const statusText = h("span", { class: "grow" });
    const levelTag = h("button", { class: "tag accent link", type: "button", title: "Stufe wechseln – ohne alles zu verkaufen",
      onclick: () => levelDialog() });
    const markets = h("span", { class: "muted small" });
    const hero = h("section", { class: "card" },
      h("div", { class: "hero" },
        h("div", {}, h("div", { class: "label", text: "Depotwert" }), value, change, lines),
        h("div", { class: "chartbox" }, h("div", { class: "row" }, ranges), box)),
      h("div", { class: "status" }, h("span", { class: "dot", id: "ov-dot" }), statusText, levelTag, markets));
    const holdBody = h("div", { class: "body" });
    const allocBody = h("div", { class: "body" });
    const tradeBody = h("div", { class: "body" });
    const allocCard = h("section", { class: "card" }, h("header", {}, h("h2", { text: "Aufteilung" })), allocBody);
    page.append(hero,
      h("div", { class: "grid two mt" },
        h("section", { class: "card" }, h("header", {}, h("h2", { text: "Bestand" }), h("span", { class: "muted small", id: "ov-cash" })), holdBody),
        h("div", { class: "stack" }, allocCard,
          h("section", { class: "card" }, h("header", {}, h("h2", { text: "Letzte Käufe und Verkäufe" })), tradeBody))));

    let chart = null, series = null, lastCurve = null;
    function applyRange() {
      if (!chart || !lastCurve || !lastCurve.length) return;
      const end = lastCurve[lastCurve.length - 1][0] + TZ;
      const span = { "1w": 7, "1m": 31, "3m": 92, "1y": 366 }[range];
      if (!span) chart.timeScale().fitContent();
      else chart.timeScale().setVisibleRange({ from: Math.max(lastCurve[0][0] + TZ, end - span * 86400), to: end });
    }
    function update(st) {
      value.textContent = st.valueText;
      change.className = "change " + tone(st.change);
      change.textContent = st.changeText || "";
      clear(lines);
      if (st.paidText) lines.append(h("div", { text: st.paidText }));
      if (st.recentText) lines.append(h("div", { text: st.recentText }));
      if (st.updated) lines.append(h("div", { class: "faint", text: "Kurse " + st.updated }));
      statusText.textContent = st.status;
      document.getElementById("ov-dot").className = "dot" + (st.trading ? " on" : "");
      levelTag.textContent = st.levelKey ? `Stufe ${st.level} · wechseln` : `${st.level} · Stufe wählen`;
      markets.textContent = st.markets;
      document.getElementById("ov-cash").textContent = st.cashText ? "Bargeld " + st.cashText : "";
      // Kurve
      if (st.curve.length >= 2) {
        setPlaceholder(box, "");
        if (!chart) {
          const c = chartTheme();
          chart = makeChart(box, { rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.15, bottom: 0.05 } } });
          if (chart) series = chart.addAreaSeries({ lineColor: c.line, topColor: c.fill, bottomColor: "rgba(0,0,0,0)", lineWidth: 2, priceLineVisible: false });
        }
        if (series && !samePoints(lastCurve, st.curve)) {
          const first = !lastCurve;
          lastCurve = st.curve;
          series.setData(localTime(st.curve));
          if (first) applyRange();
        }
      } else {
        setPlaceholder(box, "Die Kurve beginnt mit den ersten gespeicherten Depotwerten.");
      }
      // Bestand
      clear(holdBody);
      if (!st.holdings.length) holdBody.append(h("div", { class: "empty", text: st.pendingText || (st.trading ? "Noch nichts gekauft – TRAID wartet auf ein Kaufsignal." : "Noch nichts gekauft.") }));
      else {
        const rows = st.holdings.map((x) => h("tr", { class: "click", onclick: () => { S.chartSymbol = x.symbol; showPage("charts"); }, title: x.reason || "" },
          h("td", {}, h("div", { class: "name", text: x.name + (x.short ? " · Short" : "") }), h("div", { class: "sub", text: x.venue + (x.since ? " · seit " + x.since : "") }),
            x.leaving ? h("div", { class: "sub warn", text: x.leaving }) : null),
          h("td", { class: "num", text: x.costText }),
          h("td", { class: "num", text: x.valueText }),
          h("td", { class: "num " + tone(x.pnl) }, h("div", { text: x.pnlText }), h("div", { class: "small", text: x.pctText }))));
        holdBody.append(h("table", { class: "t" }, h("thead", {}, h("tr", {}, h("th", { text: "Wert" }), h("th", { class: "num", text: "Einstand" }), h("th", { class: "num", text: "Jetzt" }), h("th", { class: "num", text: "Ergebnis" }))), h("tbody", {}, rows)));
        if (st.holdings.some((x) => x.short)) holdBody.append(h("p", { class: "muted small", text: "Short = Wette auf fallende Kurse; der Betrag zählt gegen das Depot. Bestand und Bargeld ergeben zusammen den Depotwert." }));
        if (st.pendingText) holdBody.append(h("p", { class: "muted small", text: st.pendingText }));
      }
      // Aufteilung
      allocCard.classList.toggle("hidden", !st.allocation.length);
      clear(allocBody);
      if (st.allocation.length) {
        const list = h("div", { class: "alloc" });
        for (const a of st.allocation) {
          list.append(h("div", {},
            h("div", { class: "head" }, h("div", {}, h("b", { text: a.name }), h("div", { class: "what", text: a.what })),
              h("div", { class: "num" }, h("div", { text: a.valueText }), h("div", { class: "small muted", text: `${a.nowText} von Ziel ${a.targetText}` }))),
            h("div", { class: "bar", title: `Ziel ${a.targetText}, jetzt ${a.nowText}` },
              h("i", { style: { width: Math.min(a.now * 100, 100) + "%", background: a.safe ? "var(--pos)" : "var(--accent)" } }),
              h("b", { style: { left: Math.min(a.target * 100, 100) + "%" } })),
            a.note ? h("div", { class: "what", text: a.note }) : null));
        }
        allocBody.append(list, h("div", { class: "legend" }, h("span", {}, h("i"), "jetzt angelegt"), h("span", { text: "| Strich = Ziel-Anteil" })));
      }
      // Aufträge
      clear(tradeBody);
      if (!st.trades.length) tradeBody.append(h("div", { class: "empty", text: "Noch keine Käufe oder Verkäufe." }));
      else tradeBody.append(h("div", { class: "feed" }, st.trades.map((t) => h("div", { class: "item" },
        h("span", { class: "side-mark " + (t.buy ? "buy" : "sell"), text: t.buy ? "K" : "V", title: t.side }),
        h("div", {}, h("div", { class: "title", text: t.name }), h("div", { class: "muted small", text: `${t.side} · ${t.when}` })),
        h("div", { class: "num", text: t.amountText })))));
    }
    every(1500, async () => {
      try { update(await api("state")); } catch (e) { /* Verbindung: Leiste oben */ }
    });
    return { destroy() { if (chart) chart.remove(); } };
  };

  // ---- Charts
  PAGES.charts = (page) => {
    const tabs = h("div", { class: "symbols" });
    const legend = h("div", { class: "chart-legend" });
    const box = h("div", { class: "chart tall" });
    const info = h("div", { class: "body" });
    page.append(h("section", { class: "card" }, tabs, legend, h("div", { style: { padding: "6px 12px 12px" } }, box)), h("section", { class: "card mt" }, info));
    let chart = null, candles = null, sma = null, line = null, symbol = S.chartSymbol || "";
    async function load(sym) {
      let d;
      try { d = await api("chart?symbol=" + encodeURIComponent(sym || "")); } catch (e) { setPlaceholder(box, e.message); return; }
      symbol = d.symbol;
      S.chartSymbol = symbol;
      const st = S.state || {};
      const watch = Object.fromEntries((st.watch || []).map((w) => [w.symbol, w]));
      clear(tabs);
      for (const s of d.symbols) {
        const w = watch[s.symbol] || {};
        tabs.append(h("button", { "aria-pressed": s.symbol === symbol ? "true" : "false", onclick: () => load(s.symbol) },
          h("span", { class: "s1", text: s.name }),
          h("span", { class: "s2" }, h("span", { text: (w.priceText || "") + " " }), h("span", { class: tone(w.dayPct), text: w.dayText || "" }))));
      }
      const c = chartTheme();
      if (chart) { chart.remove(); chart = null; }
      clear(box);
      chart = makeChart(box, { timeScale: { borderVisible: false, timeVisible: false, fixLeftEdge: true, fixRightEdge: true } });
      if (!chart) return;
      clear(legend);
      if (d.candles.length) {
        candles = chart.addCandlestickSeries({ upColor: c.pos, downColor: c.neg, borderVisible: false, wickUpColor: c.pos, wickDownColor: c.neg, priceLineVisible: false });
        candles.setData(d.candles.map((x) => ({ time: dayKey(x.time), open: x.open, high: x.high, low: x.low, close: x.close })));
        if (d.sma.length) {
          sma = chart.addLineSeries({ color: c.bench, lineWidth: 1.5, lineStyle: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
          sma.setData(d.sma.map((x) => ({ time: dayKey(x.time), value: x.value })));
        }
        candles.setMarkers(d.markers.map((m) => ({ time: dayKey(m.time), position: m.position, shape: m.shape, color: m.buy ? c.pos : c.neg, text: m.text })));
        legend.append(...[h("span", {}, h("i", { style: { background: c.pos } }), "Tageskerzen"),
          d.sma.length ? h("span", {}, h("i", { style: { background: c.bench } }), "200-Tage-Linie") : null,
          d.markers.length ? h("span", { text: `▲ Kauf  ▼ Verkauf (${d.markers.length})` }) : null].filter(Boolean));
        chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, d.candles.length - 260), to: d.candles.length + 3 });
      } else if (d.line.length) {
        line = chart.addLineSeries({ color: c.line, lineWidth: 2, priceLineVisible: false });
        line.setData(d.line.map(([t, v]) => ({ time: dayKey(t), value: v })));
        chart.timeScale().fitContent();
      } else {
        setPlaceholder(box, "Noch keine Kurse – sie erscheinen, sobald das Konto Kurse geladen hat.");
      }
      // Hinweise zum Wert
      clear(info);
      const held = (st.holdings || []).find((x) => x.symbol === symbol);
      const w = watch[symbol] || {};
      info.append(h("div", { class: "kpis inline" },
        kpi("Kurs", w.priceText || "–", w.dayText ? "heute " + w.dayText : ""),
        kpi("Im Bestand", held ? held.valueText : "nichts", held ? held.pnlText + (held.pctText ? " (" + held.pctText + ")" : "") : ""),
        kpi("Seit", held && held.since ? held.since : "–", ""),
        kpi("Käufe/Verkäufe", String(d.markers.length), "in diesem Konto")));
      if (held && held.reason) info.append(h("p", { class: "muted small", text: "Regel: " + held.reason }));
    }
    load(symbol);
    return { destroy() { if (chart) chart.remove(); } };
  };

  function kpi(label, value, hint, cls) {
    return h("div", { class: "kpi" }, h("div", { class: "label", text: label }), h("div", { class: "value " + (cls || ""), text: value }), hint ? h("div", { class: "hint", text: hint }) : null);
  }

  // ---- Zeitreise
  PAGES.timetravel = (page) => {
    const today = new Date();
    const yesterday = new Date(today.getTime() - 86400000).toISOString().slice(0, 10);
    const f = {
      start: h("input", { type: "date", value: "2022-01-03", "aria-label": "Start" }),
      end: h("input", { type: "date", value: yesterday, "aria-label": "Ende" }),
      cash: h("input", { type: "text", value: "10.000", "aria-label": "Startgeld" }),
      level: h("select", { "aria-label": "Strategie" }, h("option", { value: "mine", text: "Meine Einstellungen" })),
      real: h("input", { type: "checkbox", checked: true }),
    };
    api("levels").then((d) => { for (const l of d.levels) f.level.append(h("option", { value: l.key, text: `${l.name} – ${l.what}` })); }).catch(() => {});
    let speed = "max";
    const speeds = h("div", { class: "seg", role: "group", "aria-label": "Tempo" });
    for (const [k, label] of [["1", "1×"], ["5", "5×"], ["25", "25×"], ["100", "100×"], ["max", "Max"]]) {
      speeds.append(h("button", { type: "button", "aria-pressed": k === speed ? "true" : "false", text: label, onclick: (e) => {
        speed = k;
        speeds.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === e.currentTarget ? "true" : "false"));
        if (last && last.running) api("tt/speed", { speed }).catch(() => {});
      } }));
    }
    const quick = h("div", { class: "quick" });
    const lastYear = new Date(today.getTime() - 365 * 86400000).toISOString().slice(0, 10);
    for (const [label, d] of [["vor 1 Jahr", lastYear], ["Bärenmarkt 2022", "2022-01-03"], ["Corona 2020", "2020-01-02"], ["2018", "2018-01-02"]]) {
      quick.append(h("button", { type: "button", class: "btn small", text: label, onclick: () => { f.start.value = d; } }));
    }
    const btnStart = h("button", { type: "submit", class: "btn primary" }, icon("play"), h("span", { text: "Zeitreise starten" }));
    const btnPause = h("button", { type: "button", class: "btn", text: "Pause", onclick: () => api("tt/pause", {}).catch((e) => toast("Zeitreise", e.message, "neg")) });
    const btnStop = h("button", { type: "button", class: "btn", text: "Stopp", onclick: () => api("tt/stop", {}).catch(() => {}) });
    const form = h("form", { onsubmit: async (e) => {
      e.preventDefault();
      const cash = Number(String(f.cash.value).replace(/\./g, "").replace(",", ".")) || 10000;
      await run(() => api("tt/start", { start: f.start.value, end: f.end.value, cash, level: f.level.value, speed, realistic: f.real.checked }));
      shownResult = null;
      poll();
    } },
      h("p", { class: "muted small", style: { margin: 0 }, text: "TRAID handelt ab einem Tag deiner Wahl Tag für Tag mit den damaligen Kursen – mit dem echten Programmablauf und ohne Blick in die Zukunft. Dein Depot bleibt unberührt." }),
      h("div", { class: "pair" }, h("label", { class: "field" }, "Start", f.start), h("label", { class: "field" }, "Ende", f.end)),
      quick,
      h("div", { class: "pair wide2" }, h("label", { class: "field" }, "Startgeld (€)", f.cash), h("label", { class: "field" }, "Strategie", f.level)),
      h("label", { class: "field" }, "Tempo", speeds),
      h("label", { class: "check" }, f.real, h("span", {}, "Wie im echten Leben", h("small", { text: "Kleiner Zufall bei Kurs im Tagesverlauf, Ausführung und Uhrzeit – jeder Durchlauf etwas anders." }))),
      h("div", { class: "row wrap" }, btnStart, btnPause, btnStop));
    const clock = h("div", { class: "clock", text: "–" });
    const dayText = h("div", { class: "muted small", text: "Noch nicht gestartet" });
    const bar = h("i");
    const kpis = h("div", { class: "kpis inline" });
    const box = h("div", { class: "chart mid" });
    const resultBox = h("div");
    const fills = h("div", { class: "body" });
    page.append(h("div", { class: "tt" },
      h("section", { class: "card" }, h("header", {}, h("h2", { text: "Reise einstellen" })), h("div", { class: "body" }, form)),
      h("div", { class: "stack" },
        resultBox,
        h("section", { class: "card" },
          h("div", { class: "body" },
            h("div", { class: "row between" }, h("div", {}, clock, dayText), h("span", { class: "tag", id: "tt-state", text: "bereit" })),
            h("div", { class: "progress mt" }, bar),
            h("div", { class: "mt" }, kpis)),
          h("div", { style: { padding: "0 12px 12px" } }, box),
          h("div", { class: "chart-legend", style: { paddingBottom: "14px" } }, h("span", {}, h("i", { style: { background: chartTheme().line } }), "TRAID"), h("span", {}, h("i", { style: { background: chartTheme().bench } }), "Einfach halten (gleich verteilt gekauft, liegen gelassen)"))),
        h("section", { class: "card" }, h("header", {}, h("h2", { text: "Käufe und Verkäufe der Reise" })), fills))));
    setPlaceholder(box, "Zeitraum wählen und „Zeitreise starten“ drücken.");
    let chart = null, main = null, bench = null, last = null, shownResult = null, lastCurve = null, lastBench = null;
    function ensureChart() {
      if (chart || !window.LightweightCharts) return;
      const c = chartTheme();
      chart = makeChart(box);
      main = chart.addAreaSeries({ lineColor: c.line, topColor: c.fill, bottomColor: "rgba(0,0,0,0)", lineWidth: 2, priceLineVisible: false, title: "TRAID" });
      bench = chart.addLineSeries({ color: c.bench, lineWidth: 1.5, lineStyle: 2, priceLineVisible: false, lastValueVisible: true, title: "Halten" });
    }
    function render(d) {
      last = d;
      const running = d.running;
      btnStart.disabled = running;
      btnPause.disabled = !running || !["läuft", "pausiert"].includes(d.state);
      btnPause.textContent = d.state === "pausiert" ? "Weiter" : "Pause";
      btnStop.disabled = !running;
      const tag = document.getElementById("tt-state");
      if (tag) { tag.textContent = d.state === "neu" ? "bereit" : d.state; tag.className = "tag" + (d.state === "läuft" ? " accent" : d.state === "fertig" ? " pos" : d.state === "fehler" ? " live" : ""); }
      if (d.state === "neu") return;
      clock.textContent = d.clock || "–";
      dayText.textContent = d.state === "lädt" ? (d.message || "Lade Kurse …") : d.state === "fehler" ? "Fehler: " + d.message : d.dayText;
      bar.style.width = Math.round((d.progress || 0) * 1000) / 10 + "%";
      if (d.value != null) {
        clear(kpis).append(
          kpi("Depotwert", d.valueText, d.retText + " seit Start", tone(d.ret)),
          kpi("Einfach halten", d.benchText, d.diffText),
          kpi("Größter Rückgang", d.ddText, "vom Höchststand", d.dd > 0.2 ? "neg" : ""),
          kpi("Käufe und Verkäufe", String(d.trades), "Kosten " + d.costsText));
      }
      if (d.curve && d.curve.length >= 2) {
        setPlaceholder(box, "");
        ensureChart();
        if (main && !samePoints(lastCurve, d.curve)) { lastCurve = d.curve; main.setData(localTime(d.curve)); }
        if (bench && d.bench && d.bench.length && !samePoints(lastBench, d.bench)) { lastBench = d.bench; bench.setData(localTime(d.bench)); }
        if (chart) chart.timeScale().fitContent();
      }
      clear(fills);
      if (d.fills && d.fills.length) fills.append(h("div", { class: "feed" }, d.fills.map((t) => h("div", { class: "item" },
        h("span", { class: "side-mark " + (t.buy ? "buy" : "sell"), text: t.buy ? "K" : "V" }),
        h("div", {}, h("div", { class: "title", text: t.name }), h("div", { class: "muted small", text: `${t.side} · ${t.when}` })),
        h("div", { class: "num", text: t.amountText })))));
      else fills.append(h("div", { class: "empty", text: "Noch keine – TRAID wartet auf ein Signal." }));
      // Ergebnis sofort zeigen (früher: erst nach einem Fensterwechsel)
      if (d.summary && shownResult !== d.start + d.end + d.seed + d.state) {
        shownResult = d.start + d.end + d.seed + d.state;
        const s = d.summary;
        clear(resultBox).append(h("section", { class: "result" + (s.beat ? "" : " lost"), id: "tt-result" },
          h("h3", { text: d.state === "fertig" ? "Ergebnis der Zeitreise" : "Zeitreise angehalten" }),
          h("div", { class: "big", text: s.endText }),
          h("div", { text: `${s.retText} insgesamt · ${s.cagrText} pro Jahr · Einfach halten ${s.benchText} · größter Rückgang ${s.ddText} · ${s.trades} Käufe und Verkäufe · Kosten ${s.costsText}` }),
          h("p", { class: "muted small", style: { margin: "8px 0 0" }, text: "Vergangenheit, kein Versprechen für die Zukunft. Gewinn ist nicht garantiert." })));
        if (d.state === "fertig") toast("Zeitreise fertig", d.result, "pos");
      }
      if (!d.summary) clear(resultBox);
    }
    async function poll() {
      try { render(await api("tt")); } catch (e) { /* still */ }
    }
    let fast = null;
    every(1000, async () => {
      await poll();
      const running = last && last.running;
      if (running && !fast) fast = setInterval(poll, 350);
      if (!running && fast) { clearInterval(fast); fast = null; }
    });
    return { destroy() { if (fast) clearInterval(fast); if (chart) chart.remove(); } };
  };

  // ---- Analyse
  PAGES.analysis = (page) => {
    const tiles = h("div", { class: "kpis" });
    const heat = h("div", { class: "body" });
    const ddBox = h("div", { class: "chart" });
    const note = h("p", { class: "muted small" });
    page.append(note, tiles,
      h("section", { class: "card mt" }, h("header", {}, h("h2", { text: "Rückgang vom Höchststand" }), h("span", { class: "muted small", text: "So tief lag das Depot jeweils unter seinem bisherigen Hoch." })), h("div", { style: { padding: "6px 12px 12px" } }, ddBox)),
      h("section", { class: "card mt" }, h("header", {}, h("h2", { text: "Monatsrenditen" })), heat));
    let chart = null;
    (async () => {
      let d;
      try { d = await api("analysis"); } catch (e) { note.textContent = e.message; return; }
      if (!d.tiles.length) { note.textContent = "Noch keine Daten – Kennzahlen erscheinen, sobald das Konto ein paar Tage gelaufen ist."; return; }
      note.textContent = `Seit ${d.start} · gerechnet aus dem Kassenbuch dieses Kontos. Kennzahlen beschreiben die Vergangenheit.`;
      for (const t of d.tiles) tiles.append(h("div", { class: "kpi", title: t.hint }, h("div", { class: "label", text: t.label }), h("div", { class: "value " + (t.tone > 0 ? "pos" : t.tone < 0 ? "neg" : ""), text: t.value }), h("div", { class: "hint", text: t.hint })));
      // Heatmap
      const head = h("tr", {}, h("th", { text: "Jahr" }), d.monthNames.map((m) => h("th", { text: m })), h("th", { text: "Jahr" }));
      const rows = d.years.map((y) => h("tr", {}, h("td", { class: "year", text: String(y.year) }),
        y.months.map((v, i) => h("td", { text: y.texts[i], style: cellStyle(v) })),
        h("td", { class: "total", text: y.totalText, style: cellStyle(y.total) })));
      heat.append(h("table", { class: "heat" }, h("thead", {}, head), h("tbody", {}, rows)),
        h("p", { class: "muted small", text: "Ein- und Auszahlungen (z. B. Sparplan) sind in den Monatswerten nicht herausgerechnet." }));
      // Rückgang (Unterwasser-Kurve)
      const curve = (S.state && S.state.curve) || [];
      if (curve.length > 2) {
        const c = chartTheme();
        chart = makeChart(ddBox);
        const s = chart.addAreaSeries({ lineColor: c.neg, topColor: "rgba(0,0,0,0)", bottomColor: c.neg + "33", lineWidth: 1.5, priceLineVisible: false,
          priceFormat: { type: "custom", formatter: (p) => nf2.format(p) + " %" } });
        let peak = -Infinity;
        s.setData(curve.map(([t, v]) => { peak = Math.max(peak, v); return { time: t + TZ, value: peak > 0 ? (v / peak - 1) * 100 : 0 }; }));
        chart.timeScale().fitContent();
      } else setPlaceholder(ddBox, "Noch zu wenige Depotwerte.");
    })();
    return { destroy() { if (chart) chart.remove(); } };
  };

  function cellStyle(v) {
    if (v == null) return {};
    const a = Math.min(Math.abs(v) / 0.12, 1) * 0.55 + 0.08;
    const col = v >= 0 ? "13, 122, 57" : "181, 48, 42";
    return { background: `rgba(${col}, ${a.toFixed(3)})`, color: a > 0.4 ? "#fff" : "inherit" };
  }

  // ---- Verlauf
  PAGES.activity = (page) => {
    const list = h("div", { class: "events" });
    const all = h("input", { type: "checkbox" });
    page.append(h("div", { class: "row between", style: { marginBottom: "12px" } },
      h("p", { class: "muted", style: { margin: 0 }, text: "Was TRAID getan und bemerkt hat – neueste oben. Gespeichert seit dem Öffnen dieses Fensters; ältere Einträge stehen in den Tagesberichten." }),
      h("label", { class: "check" }, all, h("span", { text: "Alle Einträge (mit Technik)" }))),
      h("section", { class: "card" }, h("div", { class: "body" }, list)));
    all.addEventListener("change", () => load());
    async function load() {
      let d;
      try { d = await api("events?after=0" + (all.checked ? "&all=1" : "")); } catch (e) { return; }
      clear(list);
      if (!d.events.length) { list.append(h("div", { class: "empty", text: "Noch nichts passiert." })); return; }
      for (const e of d.events.slice().reverse()) {
        list.append(h("div", { class: "ev " + (e.level === "warn" ? "warn" : e.level === "error" ? "error" : "") },
          h("div", { class: "muted small", text: e.when }), h("div", { class: "txt", text: e.text })));
      }
    }
    every(3000, load);
    return {};
  };

  // ---- Berichte
  PAGES.reports = (page) => {
    const list = h("div", { class: "list" });
    const frame = h("iframe", { title: "Bericht", sandbox: "" });
    let current = null;
    page.append(h("div", { class: "row wrap", style: { marginBottom: "12px" } },
      h("button", { class: "btn primary", text: "Bericht für heute", onclick: () => make("tag") }),
      h("button", { class: "btn", text: "Wochenbericht", onclick: () => make("woche") }),
      h("button", { class: "btn", text: "Monatsbericht", onclick: () => make("monat") }),
      h("span", { style: { flex: 1 } }),
      h("button", { class: "btn ghost", text: "Im Browser öffnen", onclick: () => current && run(() => api("reports/open", { name: current })) }),
      h("button", { class: "btn ghost", text: "Ordner öffnen", onclick: () => run(() => api("folder", { which: "berichte" })) })),
      h("div", { class: "reports" }, h("section", { class: "card" }, list), h("section", { class: "card", style: { padding: "6px" } }, frame)));
    function show(name) {
      current = name;
      list.querySelectorAll("button").forEach((b) => b.setAttribute("aria-current", b.dataset.name === name ? "true" : "false"));
      frame.src = "/report?name=" + encodeURIComponent(name) + "&t=" + encodeURIComponent(S.token);
    }
    async function load(select) {
      let d;
      try { d = await api("reports"); } catch (e) { return; }
      clear(list);
      if (!d.reports.length) { list.append(h("div", { class: "empty", style: { padding: "10px" }, text: "Noch keine Berichte. Sie entstehen jeden Tag von selbst – oder sofort mit „Bericht für heute“." })); return; }
      for (const r of d.reports) {
        list.append(h("button", { "data-name": r.name, onclick: () => show(r.name) }, h("div", { text: r.title }), h("div", { class: "muted small", text: `${r.kind} · ${r.when}` })));
      }
      show(select || d.reports[0].name);
    }
    async function make(kind) {
      const res = await run(() => api("report", { kind }), "Bericht");
      if (res) load(res.name);
    }
    load();
    return {};
  };

  // ---- Einstellungen
  PAGES.settings = (page) => {
    (async () => {
      let d;
      try { d = await api("settings"); } catch (e) { page.append(h("p", { text: e.message })); return; }
      // Stufe
      const tbody = h("tbody");
      for (const l of d.levels) {
        const radio = h("input", { type: "radio", name: "level", value: l.key, checked: l.current, disabled: !d.canChangeLevel, "aria-label": l.name });
        const tr = h("tr", { class: l.current ? "sel" : "", onclick: () => { if (d.canChangeLevel) radio.checked = true; tbody.querySelectorAll("tr").forEach((r) => r.classList.toggle("sel", r === tr)); } },
          h("td", { style: { width: "28px" } }, radio),
          h("td", {}, h("div", { class: "name", text: l.name + (l.recommended ? "  · empfohlen" : "") }), h("div", { class: "sub", text: l.what })),
          h("td", { class: "num", text: l.from2018 }), h("td", { class: "num neg", text: l.dd2018 }),
          h("td", { class: "num", text: l.from2022 }), h("td", { class: "num neg", text: l.dd2022 }));
        tbody.append(tr);
      }
      const saveLevel = h("button", { class: "btn primary", text: "Wechseln …", disabled: !d.canChangeLevel, onclick: () => {
        const sel = tbody.querySelector("input:checked");
        levelDialog(sel ? sel.value : null, () => showPage("settings"));
      } });
      page.append(h("section", { class: "card" }, h("div", { class: "body" },
        h("h2", { class: "section-title", text: "Risikostufe" }),
        h("p", { class: "section-note", text: "Wechseln geht jederzeit, auch mit gekauftem Bestand: TRAID verkauft nur, was nicht zur neuen Stufe gehört, und handelt sonst nur die Unterschiede. Zahlen: was aus 10.000 € bis Ende November 2026 wurde (Live-Simulation, Gebühren eingerechnet, vor Steuern) und der größte Rückgang zwischendurch. Vergangenheit – keine Vorhersage." + (d.broker ? " Broker-Konto: Bestätigung im klassischen Fenster mit PIN" + (d.live ? " und ECHTGELD." : ".") : "") }),
        h("table", { class: "t levels" }, h("thead", {}, h("tr", {}, h("th"), h("th", { text: "Stufe" }), h("th", { class: "num", text: "Start 2018" }), h("th", { class: "num", text: "Rückgang" }), h("th", { class: "num", text: "Start 2022" }), h("th", { class: "num", text: "Rückgang" }))), tbody),
        h("div", { class: "row between mt" }, h("span", { class: "muted small", text: d.running ? "Vor dem Wechsel siehst du, was bleibt und was verkauft wird." : "" }), saveLevel))));
      if (S.session && S.session.expert) page.append(await assetsCard());
      // Benachrichtigungen
      const n = d.notify;
      const box = (key, label, hint) => {
        const el = h("input", { type: "checkbox", checked: !!n[key], onchange: () => run(() => api("settings", { notify: { [key]: el.checked } }), "Benachrichtigungen") });
        return h("label", { class: "check" }, el, h("span", {}, label, hint ? h("small", { text: hint }) : null));
      };
      page.append(h("section", { class: "card mt" }, h("div", { class: "body" },
        h("h2", { class: "section-title", text: "Benachrichtigungen aufs Handy" }),
        h("p", { class: "section-note", text: n.channel ? `Weg: ${n.channel}. Einrichten und testen in der klassischen Ansicht.` : "Noch kein Weg eingerichtet (ntfy, Telegram oder E-Mail) – das geht in der klassischen Ansicht unter Einstellungen → Benachrichtigungen." }),
        box("trades", "Käufe und Verkäufe"), box("problems", "Probleme und Warnungen"), box("daily", "Tagesbericht"),
        box("paused", "Vorübergehend stumm", "Nichts senden, bis du es wieder ausschaltest."))));
      // Alarme
      page.append(alertsCard(d));
      // Darstellung und Start
      const themeSeg = seg([["system", "Wie Windows"], ["light", "Hell"], ["dark", "Dunkel"]], d.theme || "system", async (v) => {
        applyTheme(v);
        if (S.session) S.session.theme = v;
        await run(() => api("preference", { farben: v }));
        showPage("settings");
      });
      const startSeg = seg([["neu", "Neue Oberfläche"], ["klassisch", "Klassische Ansicht"]], (S.session && S.session.start) || "neu", (v) => run(() => api("preference", { start: v }), "Start"));
      page.append(h("section", { class: "card mt" }, h("div", { class: "body" },
        h("h2", { class: "section-title", text: "Darstellung" }),
        h("div", { class: "row wrap", style: { gap: "28px" } },
          h("label", { class: "field" }, "Farben", themeSeg), h("label", { class: "field" }, "Beim Start von TRAID", startSeg)))));
      // Erweitert
      const classic = (page2, label, hint) => h("div", { class: "a" }, h("div", {}, h("div", { class: "name", text: label }), h("div", { class: "muted small", text: hint })),
        h("button", { class: "btn", text: "Öffnen", onclick: () => run(() => api("classic", { page: page2 })) }));
      page.append(h("section", { class: "card mt" }, h("div", { class: "body alerts" },
        h("h2", { class: "section-title", text: "Weitere Einstellungen (klassische Ansicht)" }),
        h("p", { class: "section-note", text: "Selten gebraucht und bewusst geschützt – öffnen sich im klassischen Fenster." }),
        classic("settings", "Broker, echtes Geld, PIN, Handy", "Kraken, Interactive Brokers, Alpaca verbinden; Budget-Deckel; PIN; Handy-Webseite; Sparplan; Steuer."),
        classic("dashboard", "Experten-Seiten", "Dashboard, Handel von Hand, Positionen, Transaktionen, Strategien & Backtest, Risiko, Nachrichten."),
        classic("compare", "Konten vergleichen", "Mehrere Stufen nebeneinander testen."))));
      // Über
      page.append(h("section", { class: "card mt" }, h("div", { class: "body" },
        h("h2", { class: "section-title", text: "Über TRAID" }),
        h("p", { class: "section-note", text: `Version ${S.session.version}. Automatischer Handel ist riskant – Verluste bis zum Totalverlust sind möglich. Gewinn ist nicht garantiert.` }),
        h("p", { class: "muted small" }, "Diagramme: TradingView Lightweight Charts™, Copyright © 2024 TradingView, Inc., ",
          h("a", { href: "https://www.tradingview.com/", target: "_blank", rel: "noopener noreferrer", text: "tradingview.com" }), " (Apache License 2.0)."),
        h("button", { class: "btn ghost", text: "Datenordner öffnen", onclick: () => run(() => api("folder", { which: "daten" })) }))));
    })();
    return {};
  };

  async function assetsCard() {
    let d;
    try { d = await api("assets"); } catch (e) { return h("p", { text: e.message }); }
    const boxes = [];
    const list = h("div", { class: "assets" });
    for (const c of d.classes) {
      const el = h("input", { type: "checkbox", checked: c.checked, "aria-label": c.name });
      boxes.push(["asset", c.key, el]);
      list.append(h("label", { class: "check" }, el, h("span", {},
        h("b", { text: c.name }), h("small", { text: `${c.level} · ${"★".repeat(c.stars)}${"☆".repeat(5 - c.stars)} · ${c.text}` }),
        c.symbols.length ? h("small", { class: "faint", text: c.symbols.join(", ") }) : null)));
    }
    const flags = h("div", { class: "assets" });
    for (const f of d.flags) {
      const el = h("input", { type: "checkbox", checked: f.checked, "aria-label": f.name });
      boxes.push(["flag", f.key, el]);
      flags.append(h("label", { class: "check" }, el, h("span", {}, h("b", { text: f.name }), h("small", { text: f.text }), f.fact ? h("small", { class: "faint", text: "Gemessen: " + f.fact }) : null)));
    }
    const apply = h("button", { class: "btn primary", text: "Übernehmen …", onclick: () => {
      const sel = { assets: boxes.filter(([t, , el]) => t === "asset" && el.checked).map(([, k]) => k),
                    flags: Object.fromEntries(boxes.filter(([t]) => t === "flag").map(([, k, el]) => [k, el.checked])) };
      if (!sel.assets.length) { toast("Auswahl", "Bitte mindestens eine Anlageklasse anhaken.", "warn"); return; }
      selectionDialog(sel, () => showPage("settings"));
    } });
    return h("section", { class: "card mt" }, h("div", { class: "body" },
      h("h2", { class: "section-title", text: "Was der Autopilot kaufen darf" }),
      h("p", { class: "section-note", text: `Jetzt: ${d.level} · ${d.riskText}. Häkchen setzen, dann „Übernehmen …“ – vorher siehst du, was bleibt und was verkauft wird. Gemessen sind nur die fünf Stufen oben; eine eigene Auswahl hat keine gemessenen Zahlen.` + (d.broker ? " Broker-Konto: Änderung im klassischen Fenster mit PIN." : "") }),
      list, h("h3", { class: "sub-title", text: "Zusätze" }), flags,
      h("div", { class: "row between mt" }, h("span", { class: "muted small", text: "Einzelne Werte kaufst du unter „Handel“ von Hand." }), apply)));
  }

  // ---- Expertenseiten (Version 4.2)
  PAGES.trade = (page) => {
    let quote = null, action = "buy", unit = "amount", timer = null, chart = null, closed = false;
    const search = h("input", { type: "text", placeholder: "Name oder Kürzel – z. B. Apple, SAP, Bitcoin, MSCI World", "aria-label": "Wert suchen" });
    const hits = h("div", { class: "hits" });
    const chips = h("div", { class: "chips" });
    const assetHead = h("div", { class: "asset-head" });
    const chartBox = h("div", { class: "chart mini" });
    const facts = h("div", { class: "kv" });
    const managed = h("p", { class: "muted small" });
    const value = h("input", { type: "text", value: "500", "aria-label": "Betrag oder Stück", style: { width: "140px" } });
    const limitOn = h("input", { type: "checkbox", "aria-label": "Mit Limit" });
    const limit = h("input", { type: "text", placeholder: "Limit-Kurs", "aria-label": "Limit-Kurs", style: { width: "140px" } });
    const preview = h("p", { class: "preview" });
    const send = h("button", { class: "btn primary", text: "Prüfen und senden …", disabled: true });
    const actions = h("div", { class: "seg", role: "group", "aria-label": "Aktion" });
    const units = seg([["amount", "Betrag (€)"], ["qty", "Stück"]], unit, (v) => { unit = v; value.value = v === "qty" ? "1" : "500"; updatePreview(); });
    const order = h("div", { class: "order hidden" },
      h("div", { class: "row wrap" }, actions, units),
      h("div", { class: "row wrap mt" }, h("label", { class: "field" }, "Menge", value),
        h("label", { class: "check inline" }, limitOn, h("span", { text: "Mit Limit" })), limit),
      preview, h("div", { class: "row between" }, h("span", { class: "muted small", id: "trade-note" }), send));
    const empty = h("div", { class: "empty", text: "Links einen Wert suchen oder aus der Schnellwahl wählen." });
    page.append(h("div", { class: "grid trade" },
      h("section", { class: "card" }, h("header", {}, h("h2", { text: "Wert suchen" })),
        h("div", { class: "body" }, search, hits, h("h3", { class: "sub-title", text: "Schnellwahl" }), chips)),
      h("section", { class: "card" }, h("header", {}, h("h2", { text: "Kaufen und verkaufen" })),
        h("div", { class: "body" }, empty, assetHead, chartBox, facts, managed, order))));
    limit.disabled = true;
    limitOn.addEventListener("change", () => { limit.disabled = !limitOn.checked; updatePreview(); });
    value.addEventListener("input", () => updatePreview());

    function setActions(allowShort, held) {
      const opts = [["buy", "Kaufen"], ["sell", "Verkaufen"]];
      if (allowShort) opts.push(["short", "Short"]);
      if (allowShort || held < 0) opts.push(["cover", "Zurückkaufen"]);
      if (held < 0 && action === "buy") action = "cover";      // Short im Bestand: erst zurückkaufen
      clear(actions);
      for (const [k, label] of opts) actions.append(h("button", { type: "button", "aria-pressed": k === action ? "true" : "false", text: label, onclick: (e) => {
        action = k; actions.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === e.currentTarget ? "true" : "false")); updatePreview();
      } }));
    }
    async function updatePreview() {
      if (!quote) return;
      clearTimeout(timer);
      timer = setTimeout(async () => {
        const price = limitOn.checked && limit.value.trim() ? limit.value.trim().replace(",", ".") : quote.price;
        try {
          const p = await api(`trade/preview?symbol=${encodeURIComponent(quote.symbol)}&action=${action}&unit=${unit}&value=${encodeURIComponent(value.value)}&price=${encodeURIComponent(price)}`);
          preview.textContent = p.text; preview.className = "preview" + (p.ok ? "" : " warn"); send.disabled = !p.ok || closed;
        } catch (e) { preview.textContent = e.message; send.disabled = true; }
      }, 250);
    }
    async function select(symbol, hitName) {
      empty.classList.add("hidden");
      clear(assetHead).append(h("div", { class: "muted", text: "Kurs wird geladen …" }));
      order.classList.add("hidden");
      try { quote = await api("quote?symbol=" + encodeURIComponent(symbol)); } catch (e) {
        clear(assetHead).append(h("div", { class: "warn", text: e.message })); quote = null; return;
      }
      const ex = S.expertData || {};
      if (hitName && quote.name === quote.symbol) quote.name = hitName;
      closed = !quote.open && !quote.crypto;
      clear(assetHead).append(h("div", {}, h("div", { class: "name", text: quote.name }), h("div", { class: "muted small", text: `${quote.symbol} · ${quote.venue} · ${quote.state}` })),
        h("div", { class: "num" }, h("div", { class: "price", text: quote.priceText + " " + (quote.ccy === "EUR" ? "€" : quote.ccy) }),
          quote.yearText ? h("div", { class: "small " + tone(quote.yearPct), text: quote.yearText + " in 12 Monaten" }) : null));
      clear(facts).append(h("div", {}, h("span", { text: "Im Bestand" }), h("b", { text: quote.heldText + (quote.heldValueText ? " · " + quote.heldValueText : "") })),
        h("div", {}, h("span", { text: "Bargeld" }), h("b", { text: ex.cashText || "–" })),
        h("div", {}, h("span", { text: "Handelszeit" }), h("b", { text: quote.hours || "–" })));
      managed.textContent = quote.managed;
      if (quote.series.length >= 2) {
        if (!chart) { chart = makeChart(chartBox, { handleScroll: false, handleScale: false }); if (chart) chart._s = chart.addAreaSeries({ lineColor: chartTheme().line, topColor: chartTheme().fill, bottomColor: "rgba(0,0,0,0)", lineWidth: 2, priceLineVisible: false }); }
        if (chart && chart._s) { chart._s.setData(localTime(quote.series)); chart.timeScale().fitContent(); }
        chartBox.classList.remove("hidden");
      } else chartBox.classList.add("hidden");
      if (action === "short" && !ex.allowShort) action = "buy";
      if (action === "cover" && !(quote.held < 0) && !ex.allowShort) action = "buy";
      setActions(!!ex.allowShort, quote.held);
      document.getElementById("trade-note").textContent = closed ? `Börse geschlossen (${quote.state}) – Aufträge gehen nur zu Handelszeiten, Krypto rund um die Uhr.` :
        ex.live ? "Echtes Geld: Du bestätigst im klassischen Fenster." : "Geht auch, wenn der Autopilot angehalten ist.";
      document.getElementById("trade-note").className = closed ? "warn small" : "muted small";
      order.classList.remove("hidden");
      updatePreview();
    }
    send.addEventListener("click", async () => {
      if (!quote) return;
      const verb = { buy: "Kaufen", sell: "Verkaufen", short: "Short eröffnen", cover: "Short zurückkaufen" }[action];
      const live = (S.expertData || {}).live;
      const ok = await dialog({ title: `${verb}: ${quote.name}`, ok: live ? "Weiter zum klassischen Fenster" : "Senden", danger: action === "short",
        text: [preview.textContent, limitOn.checked ? `Mit Limit ${limit.value} – ausgeführt nur zu diesem Kurs oder besser.` : "Ausgeführt zum nächsten Kurs (Börse offen, Krypto rund um die Uhr).",
               quote.managed, live ? "Echtes Geld: Bestätigung im klassischen Fenster." : "Gewinn ist nicht garantiert."] });
      if (!ok) return;
      const res = await run(() => api("trade", { symbol: quote.symbol, action, unit, value: value.value, limit: limitOn.checked ? limit.value : "" }), verb);
      if (res) { await loadExpert(); select(quote.symbol); }
    });
    async function loadExpert() {
      try { S.expertData = await api("expert"); } catch (e) { return; }
      const seen = new Set();
      clear(chips);
      const add = (symbol, name, tag) => { if (seen.has(symbol)) return; seen.add(symbol); chips.append(h("button", { class: "chip", type: "button", title: symbol, onclick: () => select(symbol, name) }, h("span", { text: name }), tag ? h("small", { text: tag }) : null)); };
      for (const x of S.expertData.positions) add(x.symbol, x.name, "im Bestand");
      for (const w of ((S.state && S.state.watch) || [])) add(w.symbol, w.name, "");
    }
    let searchTimer = null;
    search.addEventListener("input", () => {
      clearTimeout(searchTimer);
      const q = search.value.trim();
      if (q.length < 2) { clear(hits); return; }
      searchTimer = setTimeout(async () => {
        clear(hits).append(h("div", { class: "muted small", text: "Suche …" }));
        try {
          const d = await api("search?q=" + encodeURIComponent(q));
          clear(hits);
          if (!d.hits.length) hits.append(h("div", { class: "muted small", text: "Nichts gefunden." }));
          for (const x of d.hits) hits.append(h("button", { class: "hit" + (x.ok ? "" : " off"), type: "button", disabled: !x.ok, title: x.problem || "", onclick: () => select(x.symbol, x.name) },
            h("span", { class: "name", text: x.name }), h("span", { class: "muted small", text: `${x.symbol} · ${x.exchange} · ${x.kind}` + (x.currency ? ` · ${x.currency}` : "") }),
            x.ok ? null : h("span", { class: "small warn", text: x.problem })));
        } catch (e) { clear(hits).append(h("div", { class: "warn small", text: e.message })); }
      }, 350);
    });
    loadExpert();
    return { destroy: () => { if (chart) chart.remove(); } };
  };

  PAGES.positions = (page) => {
    const holdBody = h("div", { class: "body" }), orderBody = h("div", { class: "body" }), txBody = h("div", { class: "body" });
    const sums = h("span", { class: "muted small" });
    page.append(h("section", { class: "card" }, h("header", {}, h("h2", { text: "Bestand" }), sums), holdBody),
      h("section", { class: "card mt" }, h("header", {}, h("h2", { text: "Offene Aufträge" })), orderBody),
      h("section", { class: "card mt" }, h("header", {}, h("h2", { text: "Alle Käufe und Verkäufe" })), txBody));
    const table = (head, rows) => h("table", { class: "t" }, h("thead", {}, h("tr", {}, head.map(([t, num]) => h("th", { class: num ? "num" : "", text: t })))), h("tbody", {}, rows));
    every(5000, async () => {
      let d;
      try { d = await api("expert"); } catch (e) { return; }
      S.expertData = d;
      sums.textContent = d.cashText ? `Bargeld ${d.cashText} · Kaufkraft ${d.buyingPowerText}` : "";
      clear(holdBody).append(d.positions.length ? table([["Wert"], ["Stück", 1], ["Einstand", 1], ["Kurs", 1], ["Wert jetzt", 1], ["Ergebnis", 1], ["Anteil", 1]],
        d.positions.map((x) => h("tr", {}, h("td", {}, h("div", { class: "name", text: x.name + (x.short ? " · Short" : "") }), h("div", { class: "sub" + (x.managed.startsWith("wird") ? " warn" : ""), text: `${x.symbol} · ${x.managed}` })),
          h("td", { class: "num", text: x.qtyText }), h("td", { class: "num", text: x.avgText }), h("td", { class: "num", text: x.priceText }),
          h("td", { class: "num", text: x.valueText }), h("td", { class: "num " + tone(x.pnl) }, h("div", { text: x.pnlText }), h("div", { class: "small", text: x.pctText })),
          h("td", { class: "num", text: x.share != null ? (x.share * 100).toFixed(1).replace(".", ",") + " %" : "" })))) :
        h("div", { class: "empty", text: "Noch nichts im Bestand." }));
      clear(orderBody).append(d.orders.length ? table([["Wert"], ["Seite"], ["Stück", 1], ["Art"], ["Seit"], ["Von"]],
        d.orders.map((o) => h("tr", {}, h("td", { class: "name", text: o.name }), h("td", { class: o.buy ? "pos" : "neg", text: o.side }), h("td", { class: "num", text: o.qtyText }),
          h("td", { text: o.type }), h("td", { text: o.when }), h("td", { text: o.by })))) : h("div", { class: "empty", text: "Keine offenen Aufträge." }));
      clear(txBody).append(d.transactions.length ? table([["Zeit"], ["Wert"], ["Seite"], ["Stück", 1], ["Kurs", 1], ["Betrag", 1], ["Gebühr", 1], ["Ergebnis", 1], ["Von"]],
        d.transactions.map((t) => h("tr", {}, h("td", { text: t.when }), h("td", { class: "name", text: t.name }), h("td", { class: t.buy ? "pos" : "neg", text: t.side }),
          h("td", { class: "num", text: t.qtyText }), h("td", { class: "num", text: t.priceText }), h("td", { class: "num", text: t.amountText }),
          h("td", { class: "num", text: t.feeText }), h("td", { class: "num " + tone(t.pnl), text: t.pnlText }), h("td", { text: t.by })))) :
        h("div", { class: "empty", text: "Noch keine Käufe oder Verkäufe." }));
    });
    return {};
  };

  PAGES.signals = (page) => {
    const head = h("div", { class: "body" }), body = h("div", { class: "body" }), shadow = h("section", { class: "card mt hidden" });
    page.append(h("section", { class: "card" }, h("header", {}, h("h2", { text: "Regel" })), head),
      h("section", { class: "card mt" }, h("header", {}, h("h2", { text: "Was der Autopilot gerade will" })), body), shadow);
    every(10000, async () => {
      let d;
      try { d = (await api("expert")).signals; } catch (e) { return; }
      clear(head).append(h("p", { text: d.strategy || "Noch keine Angaben – erscheinen nach dem Laden der Kurse." }),
        d.label ? h("p", { class: "muted small", text: "Gerade gewählt: " + d.label }) : null,
        h("p", { class: "muted small", text: "Ziel = Anteil, den die Regel für diesen Wert will. Das Depot wird nur umgeschichtet, wenn die Abweichung groß genug ist (spart Gebühren)." }));
      clear(body).append(d.rows.length ? h("table", { class: "t" }, h("thead", {}, h("tr", {}, h("th", { text: "Wert" }), h("th", { text: "Ziel" }), h("th", { text: "Grund" }))),
        h("tbody", {}, d.rows.map((r) => h("tr", {}, h("td", {}, h("div", { class: "name", text: r.name }), h("div", { class: "sub", text: r.symbol + (r.held ? " · im Bestand" : "") + (r.pending ? " · wartet auf Börsenöffnung" : "") })),
          h("td", { class: r.target > 0 ? "pos" : r.target < 0 ? "neg" : "", text: r.targetText }), h("td", { class: "small", text: r.reason }))))) :
        h("div", { class: "empty", text: "Noch keine Signale – sie entstehen mit den ersten Kursen." }));
      clear(shadow);
      shadow.classList.toggle("hidden", !d.shadow.length);
      if (d.shadow.length) shadow.append(h("header", {}, h("h2", { text: "Schatten-Depots (Vergleich der Kandidaten)" })), h("div", { class: "body" },
        h("table", { class: "t" }, h("thead", {}, h("tr", {}, h("th", { text: "Kandidat" }), h("th", { class: "num", text: "Rendite p. a." }), h("th", { class: "num", text: "Größter Rückgang" }), h("th", { text: "" }))),
          h("tbody", {}, d.shadow.map((x) => h("tr", {}, h("td", { class: x.active ? "name" : "", text: x.name }), h("td", { class: "num", text: x.cagr }), h("td", { class: "num neg", text: x.dd }), h("td", { text: x.active ? "aktiv" : "" }))))),
        h("p", { class: "muted small", text: "Gemessen im zurückliegenden Bewertungsfenster – keine Vorhersage." })));
    });
    return {};
  };

  PAGES.risk = (page) => {
    const tiles = h("div", { class: "kpis" }), lock = h("div", {}), body = h("div", { class: "body" });
    page.append(tiles, lock, h("section", { class: "card mt" }, h("header", {}, h("h2", { text: "Aktive Grenzen" })), body));
    every(5000, async () => {
      let d;
      try { d = (await api("expert")).risk; } catch (e) { return; }
      clear(tiles).append(...d.tiles.map((t) => h("div", { class: "kpi" }, h("div", { class: "label", text: t.label }), h("div", { class: "value " + t.tone, text: t.value }))));
      clear(lock);
      if (d.locked) lock.append(h("section", { class: "card mt banner warn" }, h("div", { class: "body row between" },
        h("span", { text: "Sperre aktiv: " + d.lockReason + " – TRAID kauft nichts Neues, Verkaufen bleibt erlaubt." }),
        h("button", { class: "btn", text: "Im klassischen Fenster aufheben", onclick: () => run(() => api("classic", { page: "risk" })) }))));
      clear(body).append(h("div", { class: "limits" }, d.limits.map((l) => h("div", { class: "limit" }, h("div", {}, h("b", { text: l.label }), h("div", { class: "muted small", text: l.hint })), h("div", { class: "num", text: l.value })))),
        h("p", { class: "muted small mt", text: d.note }));
    });
    return {};
  };

  function seg(options, value, onChange) {
    const box = h("div", { class: "seg", role: "group" });
    for (const [k, label] of options) {
      box.append(h("button", { type: "button", "aria-pressed": k === value ? "true" : "false", text: label, onclick: (e) => {
        box.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === e.currentTarget ? "true" : "false"));
        onChange(k);
      } }));
    }
    return box;
  }

  function alertsCard(d) {
    const list = h("div", { class: "alerts" });
    let alerts = (d.alerts || []).slice();
    const kind = h("select", { "aria-label": "Art" },
      h("option", { value: "depot_unter", text: "Depotwert fällt unter …" }),
      h("option", { value: "depot_ueber", text: "Depotwert steigt über …" }),
      h("option", { value: "tagesverlust", text: "Tagesverlust größer als … %" }),
      h("option", { value: "kurs_unter", text: "Kurs eines Werts fällt unter …" }),
      h("option", { value: "kurs_ueber", text: "Kurs eines Werts steigt über …" }));
    const sym = h("select", { "aria-label": "Wert" }, (d.symbols || []).map((s) => h("option", { value: s.symbol, text: s.name })));
    const val = h("input", { type: "text", placeholder: "Betrag oder %", "aria-label": "Grenze", style: { width: "140px" } });
    const symWrap = h("label", { class: "field hidden" }, "Wert", sym);
    kind.addEventListener("change", () => symWrap.classList.toggle("hidden", !kind.value.startsWith("kurs")));
    function draw() {
      clear(list);
      if (!alerts.length) list.append(h("div", { class: "empty", text: "Keine Alarme." }));
      alerts.forEach((a, i) => list.append(h("div", { class: "a" }, h("div", { text: a.label || a.kind }),
        h("button", { class: "btn small ghost", text: "Entfernen", onclick: () => { alerts.splice(i, 1); save(); } }))));
    }
    async function save() {
      const res = await run(() => api("alerts", { alerts }), "Alarme");
      if (res) {
        const fresh = await api("settings").catch(() => null);
        if (fresh) alerts = fresh.alerts || [];
      }
      draw();
    }
    draw();
    return h("section", { class: "card mt" }, h("div", { class: "body" },
      h("h2", { class: "section-title", text: "Alarme" }),
      h("p", { class: "section-note", text: "TRAID meldet sich einmal, wenn die Grenze erreicht ist – hier im Fenster und, falls eingerichtet, aufs Handy. Danach ist der Alarm erledigt; bei Tagesverlust gilt er wieder ab dem nächsten Tag." }),
      list,
      h("div", { class: "row wrap mt", style: { alignItems: "flex-end" } },
        h("label", { class: "field" }, "Wenn", kind), symWrap, h("label", { class: "field" }, "Grenze", val),
        h("button", { class: "btn", text: "Alarm hinzufügen", onclick: () => {
          const v = Number(String(val.value).replace(/\./g, "").replace(",", ".").replace("%", "").trim());
          if (!Number.isFinite(v) || v <= 0) { toast("Alarm", "Bitte eine Zahl größer als 0 eingeben.", "neg"); return; }
          alerts.push({ kind: kind.value, value: v, symbol: kind.value.startsWith("kurs") ? sym.value : "" });
          val.value = "";
          save();
        } }))));
  }

  document.addEventListener("DOMContentLoaded", start);
})();
