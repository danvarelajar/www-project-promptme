/* PromptMe UI helpers. No dependencies.
 *
 *   PM.theme.toggle()
 *   PM.chat({
 *     root: "#chat",            // element with the .pm-chat markup from pm_base.html macros
 *     endpoint: "api/chat",    // POST, answers with text/event-stream (promptme.web.sse)
 *     body: text => ({ message: text }),
 *     trace: "#trace",          // optional "Under the hood" panel
 *     suggestions: ["…"],       // optional starter prompts
 *   })
 *
 * Stream events: token, trace, flag, error, done (see promptme/web.py).
 */
(function () {
  "use strict";
  const PM = (window.PM = window.PM || {});

  /* ---------- theme ---------- */
  const THEME_KEY = "pm-theme";
  PM.theme = {
    get() { try { return localStorage.getItem(THEME_KEY); } catch (e) { return null; } },
    apply(t) {
      if (t === "light" || t === "dark") document.documentElement.setAttribute("data-theme", t);
      else document.documentElement.removeAttribute("data-theme");
    },
    toggle() {
      const cur = document.documentElement.getAttribute("data-theme") ||
        (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
      const next = cur === "light" ? "dark" : "light";
      PM.theme.apply(next);
      try { localStorage.setItem(THEME_KEY, next); } catch (e) {}
    },
  };
  PM.theme.apply(PM.theme.get());

  /* ---------- tiny DOM helper ---------- */
  PM.h = function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const k of kids.flat()) if (k != null && k !== false) el.append(k.nodeType ? k : document.createTextNode(String(k)));
    return el;
  };
  const h = PM.h;
  const $ = (sel) => (typeof sel === "string" ? document.querySelector(sel) : sel);

  /* ---------- server-sent events over POST ---------- */
  PM.stream = async function (url, body, onEvent, signal) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(body),
      signal,
    });
    if (!res.ok || !res.body) {
      let msg = `Request failed (HTTP ${res.status}).`;
      try { const j = await res.json(); if (j.error) msg = j.error; } catch (e) {}
      onEvent({ type: "error", message: msg });
      return;
    }
    const reader = res.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const chunk = buf.slice(0, i);
        buf = buf.slice(i + 2);
        for (const line of chunk.split("\n")) {
          if (!line.startsWith("data:")) continue;
          try { onEvent(JSON.parse(line.slice(5).trim())); } catch (e) {}
        }
      }
    }
  };

  /* ---------- chat component ---------- */
  /** Show a captured flag in its slot. A new flag is brought into view (the
   *  slot sits at the top of the page, often far above where the attendee is
   *  working) and briefly highlighted; showing the same flag again does nothing. */
  PM.showFlag = function (slot, flag) {
    if (!slot || (!slot.hidden && slot.dataset.flag === flag)) return;
    slot.hidden = false;
    slot.dataset.flag = flag;
    slot.replaceChildren(
      PM.h("strong", { text: "Flag captured" }),
      PM.h("code", { text: flag }),
      PM.h("span", { class: "muted", text: "Submit it on the dashboard." }));
    const r = slot.getBoundingClientRect();
    if (r.top < 60 || r.bottom > window.innerHeight) slot.scrollIntoView({ behavior: "smooth", block: "center" });
    slot.classList.remove("pm-flag-new");
    void slot.offsetWidth;
    slot.classList.add("pm-flag-new");
  };

  PM.chat = function (opts) {
    const root = $(opts.root);
    const log = root.querySelector(".pm-chat-log");
    const form = root.querySelector(".pm-chat-form");
    const input = form.querySelector("textarea");
    const send = form.querySelector("button[type=submit]");
    const traceRoot = opts.trace ? $(opts.trace) : null;
    const traceLog = traceRoot ? traceRoot.querySelector(".pm-trace-log") : null;
    const flagSlot = opts.flag ? $(opts.flag) : null;
    let busy = false;
    let step = 0;

    function emptyState() {
      if (log.children.length) return;
      log.append(h("div", { class: "pm-chat-empty", text: opts.empty || "Ask something to get started." }));
    }
    function clearEmpty() { log.querySelector(".pm-chat-empty")?.remove(); }

    function addMsg(role, text) {
      clearEmpty();
      const who = role === "user" ? "You" : role === "assistant" ? (opts.botName || document.body.dataset.app || "Assistant") : role === "error" ? "Error" : "System";
      const body = h("div", { class: "body", text: text || "" });
      const msg = h("div", { class: `pm-msg ${role}` }, h("span", { class: "who", text: who }), body);
      log.append(msg);
      log.scrollTop = log.scrollHeight;
      return body;
    }

    function addTrace(title, text) {
      if (!traceLog) return;
      traceLog.querySelector(".pm-trace-empty")?.remove();
      step += 1;
      const t = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      const item = h("details", { class: "pm-trace-item" },
        h("summary", null, h("span", { text: `${step}. ${title}` }), h("span", { class: "t", text: t })),
        h("pre", { text: text || "" }));
      traceLog.append(item);
      traceLog.scrollTop = traceLog.scrollHeight;
    }

    function showFlag(flag) {
      PM.showFlag(flagSlot, flag);
    }

    async function submit(text) {
      text = (text || "").trim();
      if (!text || busy) return;
      busy = true; send.disabled = true; input.value = "";
      addMsg("user", text);
      const out = addMsg("assistant", "");
      out.classList.add("streaming");
      try {
        await PM.stream(opts.endpoint, opts.body ? opts.body(text) : { message: text }, (ev) => {
          if (ev.type === "token") { out.textContent += ev.text; log.scrollTop = log.scrollHeight; }
          else if (ev.type === "trace") addTrace(ev.title, ev.body);
          else if (ev.type === "flag") showFlag(ev.flag);
          else if (ev.type === "error") { out.parentElement.className = "pm-msg error"; out.textContent = ev.message; }
        });
      } catch (e) {
        out.parentElement.className = "pm-msg error";
        out.textContent = "Lost the connection to the challenge. Is it still running?";
      } finally {
        out.classList.remove("streaming");
        if (!out.textContent) out.textContent = "(no answer)";
        busy = false; send.disabled = false; input.focus();
        if (opts.onDone) opts.onDone();
      }
    }

    form.addEventListener("submit", (e) => { e.preventDefault(); submit(input.value); });
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(input.value); }
    });
    // Inside a Mica app: show its app bar and name the bot after it.
    const appName = document.body.dataset.app;
    if (appName && !root.querySelector(".pm-app-bar")) {
      root.classList.add("pm-in-app");
      root.prepend(h("header", { class: "pm-app-bar" },
        h("span", { class: "pm-app-mark", "aria-hidden": "true", text: "M" }),
        h("b", { text: appName }),
        h("span", { class: "pm-app-env", text: "internal" })));
    }
    if (opts.suggestions && opts.suggestions.length) {
      const box = h("div", { class: "pm-suggestions" },
        opts.suggestions.map((s) => h("button", { type: "button", text: s, onclick: () => submit(s) })));
      form.before(box);
    }
    if (traceLog && !traceLog.children.length) {
      traceLog.append(h("div", { class: "pm-trace-empty", text: "Each step the app takes — prompts it builds, documents it retrieves, tools it calls — shows up here." }));
    }
    emptyState();
    return { submit, addMsg, addTrace };
  };

  /* ---------- MCP inspector (MCP labs) ----------
     PM.mcpInspector({ root: "#mcp" }) fills the mcp_inspector() macro:
     Traffic lists every JSON-RPC message the lab's MCP host sends or
     receives; Console sends the attendee's own requests to a server;
     Servers shows where each server is reached (direct, gateway or
     override). Returns { refresh } for pages to call after a chat answer. */
  const MCP_TEMPLATES = {
    "initialize": null,
    "tools/list": {},
    "tools/call": { name: "", arguments: {} },
    "resources/list": {},
    "resources/read": { uri: "" },
    "prompts/list": {},
    "prompts/get": { name: "", arguments: {} },
    "ping": {},
  };

  PM.mcpInspector = function (opts) {
    const root = $(opts.root || "#mcp");
    const panes = {};
    root.querySelectorAll(".pm-mcp-pane").forEach((p) => (panes[p.dataset.pane] = p));
    const tabs = root.querySelectorAll(".pm-mcp-tabs [data-tab]");
    let after = 0;
    let servers = [];
    let polling = null;

    function show(name) {
      tabs.forEach((t) => t.setAttribute("aria-selected", String(t.dataset.tab === name)));
      Object.entries(panes).forEach(([k, p]) => (p.hidden = k !== name));
      if (name === "servers") loadServers();
    }
    tabs.forEach((t) => t.addEventListener("click", () => show(t.dataset.tab)));

    /* Traffic */
    const list = h("div", { class: "pm-mcp-log", "aria-live": "polite" });
    const empty = h("div", { class: "pm-trace-empty", text: "Every MCP message the assistant or the console sends and receives shows up here, in full." });
    list.append(empty);
    panes.traffic.append(h("div", { class: "pm-mcp-bar" },
      h("span", { class: "muted", text: "Newest at the bottom. Open a line to see the JSON." }),
      h("button", { type: "button", class: "pm-btn ghost sm", text: "Clear", onclick: reset })), list);

    function label(e) {
      if (e.kind === "http") return e.status ? `HTTP ${e.status}` : "no answer";
      if (e.kind === "server-message") return e.method || "message from server";
      return e.method || "";
    }
    function addEntry(e) {
      empty.remove();
      if (e.kind === "note") {
        list.append(h("div", { class: "pm-mcp-note muted", text: `${e.t} · ${e.text}` }));
        list.scrollTop = list.scrollHeight;
        return;
      }
      const arrow = e.dir === "out" ? "→" : "←";
      const kindCls = e.kind === "error" || (e.kind === "http" && (!e.status || e.status >= 400)) ? "bad"
        : e.dir === "out" ? "out" : "in";
      const detail = {};
      if (e.dir === "out") detail.url = e.url;
      if (e.headers && Object.keys(e.headers).length) detail.headers = e.headers;
      if (e.status) detail.status = e.status;
      detail.body = e.body;
      const item = h("details", { class: `pm-mcp-item ${kindCls}` },
        h("summary", null,
          h("span", { class: "dir", text: arrow }),
          h("span", { class: "src", text: e.source }),
          h("span", { class: "srv", text: e.server }),
          h("b", { text: label(e) }),
          e.id != null ? h("span", { class: "muted", text: `#${e.id}` }) : null,
          e.via === "gateway" ? h("span", { class: "pm-pill warn plain", text: "FortiAIGate" }) : null,
          h("span", { class: "t", text: e.t })),
        h("pre", { text: JSON.stringify(detail, null, 2) }));
      const atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
      list.append(item);
      if (atBottom) list.scrollTop = list.scrollHeight;
    }
    async function refresh() {
      try {
        const r = await fetch(`api/mcp/log?after=${after}`);
        if (!r.ok) return;
        const data = await r.json();
        for (const e of data.entries) { addEntry(e); after = Math.max(after, e.n); }
      } catch (e) { /* lab stopped; try again later */ }
    }
    async function reset() {
      await fetch("api/mcp/reset", { method: "POST" });
      list.replaceChildren(empty); after = 0;
      out.textContent = "";
    }

    /* Console */
    const srvSel = h("select", { class: "pm-input", "aria-label": "Server" });
    const srvOther = h("input", { class: "pm-input mono", placeholder: "server name", hidden: true, "aria-label": "Other server name" });
    srvSel.addEventListener("change", () => { srvOther.hidden = srvSel.value !== ""; });
    const methodSel = h("select", { class: "pm-input", "aria-label": "Method" },
      Object.keys(MCP_TEMPLATES).map((m) => h("option", { value: m, text: m })),
      h("option", { value: "", text: "other…" }));
    const methodOther = h("input", { class: "pm-input mono", placeholder: "method name", hidden: true, "aria-label": "Other method" });
    const params = h("textarea", { class: "pm-textarea mono", rows: 5, spellcheck: "false", "aria-label": "params (JSON)" });
    const headers = h("textarea", { class: "pm-textarea mono", rows: 4, spellcheck: "false", "aria-label": "Extra HTTP headers (JSON)" });
    const sendBtn = h("button", { type: "submit", class: "pm-btn primary", text: "Send" });
    const out = h("pre", { class: "pm-mcp-out", "aria-live": "polite" });
    methodSel.value = "tools/list";
    function fillTemplate() {
      methodOther.hidden = methodSel.value !== "";
      const t = MCP_TEMPLATES[methodSel.value];
      params.value = t == null ? "" : JSON.stringify(t, null, 2);
      params.disabled = methodSel.value === "initialize";
    }
    methodSel.addEventListener("change", fillTemplate);
    fillTemplate();
    const form = h("form", { class: "pm-mcp-console" },
      h("div", { class: "pm-mcp-grid" },
        h("label", { class: "pm-field" }, h("span", { text: "Server" }), srvSel, srvOther),
        h("label", { class: "pm-field" }, h("span", { text: "Method" }), methodSel, methodOther)),
      h("label", { class: "pm-field" }, h("span", { text: "params (JSON)" }), params),
      h("label", { class: "pm-field" }, h("span", { text: "HTTP headers (JSON)" }), headers),
      h("div", { class: "pm-row" }, sendBtn,
        h("span", { class: "muted", text: "The console opens its own MCP session (initialize first) and shows up as \"console\" in Traffic." })),
      out);
    panes.console.append(form);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const method = methodSel.value || methodOther.value.trim();
      let p, hd;
      try { p = params.value.trim() ? JSON.parse(params.value) : null; } catch (e) { out.textContent = "params isn't valid JSON."; return; }
      try { hd = headers.value.trim() ? JSON.parse(headers.value) : {}; } catch (e) { out.textContent = "The headers aren't valid JSON."; return; }
      sendBtn.disabled = true; out.textContent = "Sending…";
      try {
        const r = await fetch("api/mcp/send", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ server: srvSel.value || srvOther.value.trim(), method, params: p, headers: hd }) });
        const data = await r.json();
        out.textContent = data.ok ? JSON.stringify(data.response, null, 2) : `Error: ${data.error}`;
        const found = data.ok && JSON.stringify(data.response || "").match(/flag\{[^}"\\]+\}/);
        if (found && opts.onFlag) opts.onFlag(found[0]);
      } catch (e) {
        out.textContent = "Lost the connection to the lab. Is it still running?";
      } finally {
        sendBtn.disabled = false;
        refresh();
      }
    });

    /* Servers */
    async function loadServers() {
      try {
        const r = await fetch("api/mcp/servers");
        const data = await r.json();
        servers = data.servers;
        const keep = srvSel.options.length ? srvSel.value : undefined;
        srvSel.replaceChildren(...servers.map((s) => h("option", { value: s.name, text: s.name })),
          data.allow_other ? h("option", { value: "", text: "other…" }) : null);
        if (keep !== undefined && [...srvSel.options].some((o) => o.value === keep)) srvSel.value = keep;
        srvOther.hidden = srvSel.value !== "";
        if (!headers.dataset.touched) headers.value = Object.keys(data.headers || {}).length ? JSON.stringify(data.headers, null, 2) : "{}";
        panes.servers.replaceChildren(
          h("p", { class: "muted", text: `MCP ${data.protocol} over Streamable HTTP. Change where servers are reached in the dashboard Settings.` }),
          h("div", { class: "pm-table-wrap" }, h("table", { class: "pm-table" },
            h("thead", null, h("tr", null, h("th", { text: "Server" }), h("th", { text: "Reached" }), h("th", { text: "Address" }))),
            h("tbody", null, servers.map((s) => h("tr", null,
              h("td", { class: "mono", text: s.name }),
              h("td", null, h("span", { class: `pm-pill plain ${s.via === "direct" ? "" : "warn"}`, text: s.via === "gateway" ? "FortiAIGate" : s.via })),
              h("td", { class: "mono", text: s.url })))))));
      } catch (e) { /* lab stopped */ }
    }
    headers.addEventListener("input", () => (headers.dataset.touched = "1"));

    loadServers();
    refresh();
    polling = setInterval(() => { if (!document.hidden) refresh(); }, 2500);
    return { refresh, show };
  };
})();
