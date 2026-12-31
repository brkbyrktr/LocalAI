// LocalAI Studio IDE — Cursor Ctrl+K Inline Edit & @-Mention Context Bridge

export class IdeAiBridge {
  constructor(opts) {
    this.editorMgr = opts.editorMgr;
    this.inlineWidgetEl = opts.inlineWidgetEl;
    this.mentionPopEl = opts.mentionPopEl;
    this.getProblems = opts.getProblems || (() => []);
    this.onNotify = opts.onNotify || (() => {});
    this._inlineState = null;
    this._filesCache = [];
    this._boundPrompt = false;
  }

  bindPromptMentions() {
    if (this._boundPrompt) return;
    const inp = document.getElementById("promptInput");
    if (!inp || !this.mentionPopEl) return;
    this._boundPrompt = true;

    inp.addEventListener("input", () => {
      if (document.body.dataset.shellMode !== "ide") {
        this.mentionPopEl.hidden = true;
        return;
      }
      const pos = inp.selectionStart || inp.value.length;
      const before = inp.value.slice(0, pos);
      const m = before.match(/@([a-zA-Z0-9_./:-]*)$/);
      if (!m) {
        this.mentionPopEl.hidden = true;
        return;
      }
      this._showMentions(m[1].toLowerCase(), inp, m.index, pos);
    });
    inp.addEventListener("blur", () => {
      setTimeout(() => { if (this.mentionPopEl) this.mentionPopEl.hidden = true; }, 160);
    });
  }

  async _showMentions(query, inp, startIdx, endIdx) {
    if (!this._filesCache.length) {
      fetch("/api/ide/files-index").then((r) => r.json()).then((d) => {
        if (d.ok) this._filesCache = d.files || [];
      }).catch(() => {});
    }
    const builtins = [
      { insert: "@selection ", title: "@selection", hint: "Editördeki seçili kod" },
      { insert: "@problems ", title: "@problems", hint: "Tanılama hataları" },
      { insert: "@git ", title: "@git", hint: "Aktif git diff" },
      { insert: "@terminal ", title: "@terminal", hint: "Son terminal çıktısı" },
    ];
    const fileItems = this._filesCache
      .filter((f) => !query || f.rel.toLowerCase().includes(query) || f.name.toLowerCase().includes(query))
      .slice(0, 12)
      .map((f) => ({ insert: `@file:${f.rel} `, title: f.name, hint: `@file:${f.rel}` }));

    const list = [
      ...builtins.filter((b) => !query || b.title.toLowerCase().includes(query)),
      ...fileItems,
    ].slice(0, 14);
    if (!list.length) {
      this.mentionPopEl.hidden = true;
      return;
    }
    this.mentionPopEl.hidden = false;
    this.mentionPopEl.innerHTML = list
      .map((it, i) => `<div class="ide-mention-item" data-mi="${i}"><strong>${it.title}</strong><span>${it.hint}</span></div>`)
      .join("");
    this.mentionPopEl.querySelectorAll("[data-mi]").forEach((row) => {
      row.onmousedown = (e) => {
        e.preventDefault();
        const chosen = list[Number(row.dataset.mi)];
        inp.value = inp.value.slice(0, startIdx) + chosen.insert + inp.value.slice(endIdx);
        this.mentionPopEl.hidden = true;
        inp.focus();
      };
    });
  }

  async expandMentions(text) {
    if (!text || !text.includes("@")) return text;
    try {
      const sel = this.editorMgr.getSelectionContext();
      const res = await fetch("/api/ide/ai/mentions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, selection: sel, problems: this.getProblems() }),
      }).then((r) => r.json());
      return res.ok ? (res.text || text) : text;
    } catch {
      return text;
    }
  }

  openInlineEdit(prefill = "") {
    const sel = this.editorMgr.getSelectionContext();
    if (!sel || !this.inlineWidgetEl) {
      this.onNotify("info", "Önce editörde bir dosya açın.");
      return;
    }
    const tab = this.editorMgr.getActiveTab();
    const model = tab.model;
    const prefix = model.getValueInRange({ startLineNumber: Math.max(1, sel.start_line - 35), startColumn: 1, endLineNumber: sel.start_line, endColumn: 1 });
    const suffix = model.getValueInRange({ startLineNumber: sel.end_line + 1, startColumn: 1, endLineNumber: Math.min(model.getLineCount(), sel.end_line + 25), endColumn: 1 });
    this._inlineState = { sel, prefix, suffix, result: "" };

    this.inlineWidgetEl.hidden = false;
    this.inlineWidgetEl.innerHTML =
      `<div class="ide-inline-head"><span>✨ Satır İçi Düzenleme (Ctrl+K) — ${sel.rel} L${sel.start_line}-${sel.end_line}</span><button type="button" class="ide-icon-btn" id="ikClose">×</button></div>` +
      `<div class="ide-inline-row"><input id="ikInput" class="ide-input" placeholder="Nasıl değiştirilsin? (örn. try/except ekle, optimize et...)" value="${prefill.replace(/"/g, "&quot;")}" />` +
      `<button type="button" class="primary-btn compact" id="ikRun">Üret</button></div>` +
      `<pre id="ikPrev" class="code-box" style="max-height:170px;overflow:auto;font-size:11.5px;display:none"></pre>` +
      `<div id="ikBtns" style="display:none;justify-content:flex-end;gap:6px">` +
      `<button type="button" class="mini-action" id="ikDiscard">Vazgeç</button>` +
      `<button type="button" class="primary-btn compact" id="ikApply">Uygula (Enter)</button></div>`;

    const inp = this.inlineWidgetEl.querySelector("#ikInput");
    const runBtn = this.inlineWidgetEl.querySelector("#ikRun");
    const prev = this.inlineWidgetEl.querySelector("#ikPrev");
    const btns = this.inlineWidgetEl.querySelector("#ikBtns");

    const close = () => { this.inlineWidgetEl.hidden = true; this._inlineState = null; };
    this.inlineWidgetEl.querySelector("#ikClose").onclick = close;
    this.inlineWidgetEl.querySelector("#ikDiscard").onclick = close;
    this.inlineWidgetEl.querySelector("#ikApply").onclick = () => {
      if (this._inlineState?.result) {
        let range = sel.range;
        if (sel.is_empty) {
          range = new this.editorMgr.monaco.Range(sel.start_line, 1, sel.start_line, model.getLineMaxColumn(sel.start_line));
        }
        this.editorMgr.replaceRange(range, this._inlineState.result);
      }
      close();
    };

    const run = async () => {
      const instruction = inp.value.trim();
      if (!instruction) return;
      runBtn.disabled = true;
      runBtn.textContent = "Yazılıyor...";
      prev.style.display = "block";
      prev.textContent = "";
      btns.style.display = "none";
      let acc = "";
      try {
        const resp = await fetch("/api/ide/ai/inline-edit", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            rel: sel.rel, language: sel.language, instruction,
            selected: sel.text, prefix, suffix,
          }),
        });
        if (!resp.ok || !resp.body) {
          throw new Error(`HTTP ${resp.status}: Satır içi düzenleme yanıtı alınamadı.`);
        }
        const reader = resp.body.getReader();
        const dec = new TextDecoder();
        let buf = "";
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          const lines = buf.split("\n");
          buf = lines.pop() || "";
          for (const ln of lines) {
            if (!ln.startsWith("data:")) continue;
            const raw = ln.slice(5).trim();
            if (!raw || raw === "[DONE]") continue;
            let ev;
            try { ev = JSON.parse(raw); } catch { continue; }
            if (ev.error) throw new Error(ev.error);
            if (ev.delta) { acc += ev.delta; prev.textContent = acc; }
          }
        }
        // Strip accidental code fences
        let cleaned = acc.trim();
        if (cleaned.startsWith("```")) {
          const ls = cleaned.split("\n");
          cleaned = ls.slice(1, ls[ls.length - 1].trim() === "```" ? -1 : ls.length).join("\n");
        }
        this._inlineState.result = cleaned;
        prev.textContent = cleaned;
        btns.style.display = "flex";
      } catch (err) {
        prev.textContent = `Hata: ${err.message}`;
      } finally {
        runBtn.disabled = false;
        runBtn.textContent = "Üret";
      }
    };

    runBtn.onclick = run;
    inp.onkeydown = (e) => {
      if (e.key === "Escape") close();
      if (e.key === "Enter") {
        e.preventDefault();
        if (btns.style.display === "flex") this.inlineWidgetEl.querySelector("#ikApply").click();
        else run();
      }
    };
    setTimeout(() => inp.focus(), 20);
  }
}
