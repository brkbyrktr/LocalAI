// LocalAI Studio IDE — Multi-Tab & Split ConPTY Terminal (xterm.js)

async function loadUmdScriptBypassAmd(src) {
  if (document.querySelector(`script[data-umd-src="${src}"]`)) return;
  const code = await fetch(src).then((r) => {
    if (!r.ok) throw new Error(`Yüklenemedi: ${src}`);
    return r.text();
  });
  // Bypass Monaco's global window.define.amd so xterm UMD scripts attach cleanly to window.*
  const prevDefine = window.define;
  const prevModule = window.module;
  const prevExports = window.exports;
  try {
    window.define = undefined;
    window.module = undefined;
    window.exports = undefined;
    const s = document.createElement("script");
    s.setAttribute("data-umd-src", src);
    s.textContent = code;
    document.head.appendChild(s);
  } finally {
    window.define = prevDefine;
    window.module = prevModule;
    window.exports = prevExports;
  }
}

function loadCssOnce(href) {
  if (document.querySelector(`link[href="${href}"]`)) return;
  const l = document.createElement("link");
  l.rel = "stylesheet";
  l.href = href;
  document.head.appendChild(l);
}

export class IdeTerminalManager {
  constructor(opts) {
    this.tabsEl = opts.tabsEl;
    this.hostEl = opts.hostEl;
    this.shellSelect = opts.shellSelect;
    this.onOpenFile = opts.onOpenFile || (() => {});
    this.onSendToAi = opts.onSendToAi || (() => {});
    this.sessions = []; // { sid, label, term, fit, ws, paneEl }
    this.activeSid = "";
    this.splitMode = false;
    this._ready = false;
  }

  async ensureLibs() {
    if (this._ready) return;
    loadCssOnce("/static/vendor/xterm/xterm.css");
    await loadUmdScriptBypassAmd("/static/vendor/xterm/xterm.js");
    await loadUmdScriptBypassAmd("/static/vendor/xterm/addon-fit.js");
    await loadUmdScriptBypassAmd("/static/vendor/xterm/addon-web-links.js");
    const sh = await fetch("/api/ide/shells").then((r) => r.json()).catch(() => ({ shells: [] }));
    if (this.shellSelect && sh.shells?.length) {
      this.shellSelect.innerHTML = sh.shells.map((s) => `<option value="${s.id}">${s.label}</option>`).join("");
    }
    this._ready = true;
  }

  async createTerminal(shellId = "", initialCmd = "") {
    await this.ensureLibs();
    const chosenShell = shellId || this.shellSelect?.value || "";
    const paneEl = document.createElement("div");
    paneEl.className = "ide-term-pane";
    this.hostEl.appendChild(paneEl);

    const term = new window.Terminal({
      theme: {
        background: "#090b10",
        foreground: "#dce4ff",
        cursor: "#67e8f9",
        selectionBackground: "rgba(123,150,255,0.32)",
        black: "#111827", red: "#fb7185", green: "#4ade80", yellow: "#fbbf24",
        blue: "#7b96ff", magenta: "#c084fc", cyan: "#22d3ee", white: "#e5e9f5",
      },
      fontFamily: '"Cascadia Code", "JetBrains Mono", Consolas, monospace',
      fontSize: 12.5,
      cursorBlink: true,
      scrollback: 3000,
    });
    const fit = new window.FitAddon.FitAddon();
    term.loadAddon(fit);
    if (window.WebLinksAddon?.WebLinksAddon) term.loadAddon(new window.WebLinksAddon.WebLinksAddon());
    term.open(paneEl);
    fit.fit();

    const sid = Math.random().toString(36).slice(2, 10);
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const qs = new URLSearchParams({ sid, shell: chosenShell, cols: String(term.cols), rows: String(term.rows) });
    const ws = new WebSocket(`${proto}://${location.host}/ws/terminal?${qs.toString()}`);

    const sess = { sid, label: chosenShell || "Shell", term, fit, ws, paneEl };
    this.sessions.push(sess);

    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === "meta" && msg.info?.label) {
          sess.label = msg.info.label;
          this.renderTabs();
          if (initialCmd) {
            setTimeout(() => ws.readyState === 1 && ws.send(JSON.stringify({ type: "in", data: `${initialCmd}\r` })), 180);
          }
        } else if (msg.type === "out") {
          term.write(msg.data || "");
        }
      } catch {}
    };
    term.onData((data) => {
      if (ws.readyState === 1) ws.send(JSON.stringify({ type: "in", data }));
    });
    term.onResize(({ cols, rows }) => {
      if (ws.readyState === 1) ws.send(JSON.stringify({ type: "resize", cols, rows }));
    });

    // Clickable file:line detection helper on double-click
    paneEl.addEventListener("dblclick", () => {
      const sel = term.getSelection().trim();
      const m = sel.match(/([A-Za-z0-9_./\\-]+\.[A-Za-z0-9]+):(\d+)/);
      if (m) this.onOpenFile(m[1].replace(/\\/g, "/"), Number(m[2]), 1);
    });

    this.activeSid = sid;
    this.applyVisibility();
    this.renderTabs();
    term.focus();
    return sess;
  }

  runCommand(cmd) {
    const cur = this.sessions.find((s) => s.sid === this.activeSid);
    if (!cur || cur.ws.readyState !== 1) return this.createTerminal("", cmd);
    cur.ws.send(JSON.stringify({ type: "in", data: `${cmd}\r` }));
    cur.term.focus();
  }

  sendSelectionToAi() {
    const cur = this.sessions.find((s) => s.sid === this.activeSid);
    const sel = cur?.term?.getSelection()?.trim() || "";
    this.onSendToAi(sel ? `Bu terminal çıktısını analiz et ve çöz:\n\`\`\`\n${sel}\n\`\`\`` : "Son terminal çıktısındaki hatayı çöz: @terminal");
  }

  toggleSplit() {
    this.splitMode = !this.splitMode;
    if (this.splitMode && this.sessions.length < 2) this.createTerminal();
    this.applyVisibility();
  }

  clearActive() {
    this.sessions.find((s) => s.sid === this.activeSid)?.term?.clear();
  }

  kill(sid) {
    const idx = this.sessions.findIndex((s) => s.sid === sid);
    if (idx < 0) return;
    const s = this.sessions[idx];
    try { s.ws.send(JSON.stringify({ type: "kill" })); s.ws.close(); } catch {}
    s.term.dispose();
    s.paneEl.remove();
    this.sessions.splice(idx, 1);
    if (this.activeSid === sid) this.activeSid = this.sessions[this.sessions.length - 1]?.sid || "";
    this.applyVisibility();
    this.renderTabs();
  }

  fitAll() {
    for (const s of this.sessions) {
      if (!s.paneEl.hidden) {
        try { s.fit.fit(); } catch {}
      }
    }
  }

  applyVisibility() {
    const showTwo = this.splitMode && this.sessions.length >= 2;
    this.sessions.forEach((s, i) => {
      const visible = showTwo ? (i >= this.sessions.length - 2) : (s.sid === this.activeSid);
      s.paneEl.hidden = !visible;
      s.paneEl.classList.toggle("split-border", showTwo && i === this.sessions.length - 1);
    });
    setTimeout(() => this.fitAll(), 40);
  }

  renderTabs() {
    if (!this.tabsEl) return;
    this.tabsEl.innerHTML = this.sessions
      .map((s) => `<div class="ide-term-chip${s.sid === this.activeSid ? " active" : ""}" data-tsid="${s.sid}"><span>${s.label}</span><button type="button" class="ide-tab-close" data-tkill="${s.sid}">×</button></div>`)
      .join("");
    this.tabsEl.querySelectorAll("[data-tsid]").forEach((el) => {
      el.onclick = (e) => {
        if (e.target.dataset.tkill) return this.kill(e.target.dataset.tkill);
        this.activeSid = el.dataset.tsid;
        this.applyVisibility();
        this.renderTabs();
      };
    });
  }
}
