// LocalAI Studio IDE — Monaco Editor, Multi-Tab, Split, Diff, Git Gutter, Ctrl+K & Tab FIM

const EXT_LANG = {
  ".py": "python", ".pyw": "python", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript",
  ".jsx": "javascript", ".ts": "typescript", ".tsx": "typescript", ".json": "json",
  ".html": "html", ".htm": "html", ".css": "css", ".scss": "scss", ".less": "less",
  ".md": "markdown", ".markdown": "markdown", ".yml": "yaml", ".yaml": "yaml",
  ".xml": "xml", ".svg": "xml", ".sql": "sql", ".sh": "shell", ".bash": "shell",
  ".ps1": "powershell", ".bat": "bat", ".cmd": "bat", ".rs": "rust", ".go": "go",
  ".c": "c", ".h": "c", ".cpp": "cpp", ".hpp": "cpp", ".cs": "csharp", ".java": "java",
  ".php": "php", ".rb": "ruby", ".toml": "ini", ".ini": "ini", ".env": "ini", ".txt": "plaintext",
};

export function guessLang(rel = "") {
  const low = String(rel || "").toLowerCase();
  const dot = low.lastIndexOf(".");
  if (dot >= 0 && EXT_LANG[low.slice(dot)]) return EXT_LANG[low.slice(dot)];
  if (low.endsWith("dockerfile")) return "dockerfile";
  return "plaintext";
}

function loadMonacoAmd() {
  if (window.monaco) return Promise.resolve(window.monaco);
  return new Promise((resolve, reject) => {
    const startReq = () => {
      window.require.config({ paths: { vs: "/static/vendor/monaco/vs" } });
      window.require(["vs/editor/editor.main"], () => resolve(window.monaco), reject);
    };
    if (window.require) {
      startReq();
      return;
    }
    const sc = document.createElement("script");
    sc.src = "/static/vendor/monaco/vs/loader.js";
    sc.onload = startReq;
    sc.onerror = () => reject(new Error("Monaco Editor yerel dosyası yüklenemedi."));
    document.head.appendChild(sc);
  });
}

function registerThemes(monaco) {
  monaco.editor.defineTheme("localai-obsidian", {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "comment", foreground: "5f6b88", fontStyle: "italic" },
      { token: "keyword", foreground: "a5b4fc" },
      { token: "string", foreground: "7dd3fc" },
      { token: "number", foreground: "fbbf24" },
      { token: "type", foreground: "c4b5fd" },
    ],
    colors: {
      "editor.background": "#080b12",
      "editor.foreground": "#e4e9f5",
      "editorLineNumber.foreground": "#47526d",
      "editorLineNumber.activeForeground": "#9db0ff",
      "editor.lineHighlightBackground": "#131726",
      "editor.selectionBackground": "#2a3b7588",
      "editorCursor.foreground": "#67e8f9",
      "editorGutter.background": "#0b0d14",
      "editorWidget.background": "#101420",
      "editorWidget.border": "#2a3350",
      "minimap.background": "#090b11",
    },
  });
  monaco.editor.defineTheme("one-dark", {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "comment", foreground: "5c6370", fontStyle: "italic" },
      { token: "keyword", foreground: "c678dd" },
      { token: "string", foreground: "98c379" },
      { token: "number", foreground: "d19a66" },
    ],
    colors: { "editor.background": "#181a1f", "editor.lineHighlightBackground": "#21252b" },
  });
  monaco.editor.defineTheme("github-dark", {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "keyword", foreground: "ff7b72" },
      { token: "string", foreground: "a5d6ff" },
      { token: "comment", foreground: "8b949e" },
    ],
    colors: { "editor.background": "#0d1117", "editor.lineHighlightBackground": "#161b22" },
  });
}

export class IdeEditorManager {
  constructor(opts) {
    this.primaryEl = opts.primaryEl;
    this.splitEl = opts.splitEl;
    this.tabsBarEl = opts.tabsBarEl;
    this.breadcrumbsEl = opts.breadcrumbsEl;
    this.emptyEl = opts.emptyEl;
    this.conflictBarEl = opts.conflictBarEl;
    this.onStatusChange = opts.onStatusChange || (() => {});
    this.onActiveFileChange = opts.onActiveFileChange || (() => {});
    this.onDiagnostics = opts.onDiagnostics || (() => {});
    this.onOpenInlineEdit = opts.onOpenInlineEdit || (() => {});
    this.onSendToAi = opts.onSendToAi || (() => {});
    this.getConfig = opts.getConfig || (() => ({}));

    this.monaco = null;
    this.editor = null;
    this.splitEditor = null;
    this.diffEditor = null;
    this.tabs = []; // { rel, path, name, model, savedContent, dirty, eol, bom, mtime, pinned, viewState }
    this.activeRel = "";
    this.splitActive = false;
    this.diffMode = false;
    this.gutterDecoIds = [];
    this.autoSaveTimer = null;
    this._fimDisposable = null;
    this._fimAbort = null;
    this._fimTimer = null;
    this._extDisposables = [];
    this._extThemes = [];
    this._extLangExts = {};
    this.conflictRel = "";
  }

  async ensureReady() {
    if (this.editor) return;
    this.monaco = await loadMonacoAmd();
    registerThemes(this.monaco);
    const cfg = this.getConfig();
    this.editor = this.monaco.editor.create(this.primaryEl, this._editorOpts(cfg));
    this._bindEditorEvents();
    this._registerFimProvider();
    this.applyConfig(cfg);
    if (!this.tabs.length && !this.diffMode) {
      this.primaryEl.hidden = true;
      if (this.emptyEl) this.emptyEl.hidden = false;
    }
  }

  _bindEditorEvents() {
    if (!this.editor || !this.monaco) return;
    this.editor.onDidChangeCursorPosition(() => this._emitStatus());
    this.editor.onDidChangeCursorSelection(() => this._emitStatus());
    this.editor.onDidChangeModelContent(() => this._handleDirtyChange());
    const M = this.monaco;
    this.editor.addCommand(M.KeyMod.CtrlCmd | M.KeyCode.KeyS, () => this.saveActive());
    this.editor.addCommand(M.KeyMod.CtrlCmd | M.KeyCode.KeyK, () => this.onOpenInlineEdit());
    this.editor.addAction({
      id: "localai.explain",
      label: "LocalAI: Seçili Kodu Açıkla",
      contextMenuGroupId: "9_cutcopypaste",
      run: () => this.onSendToAi("Açıkla: @selection"),
    });
    this.editor.addAction({
      id: "localai.refactor",
      label: "LocalAI: Yeniden Düzenle (Refactor)",
      contextMenuGroupId: "9_cutcopypaste",
      run: () => this.onOpenInlineEdit("Bu kodu daha temiz, okunabilir ve performanslı yeniden düzenle"),
    });
    this.editor.addAction({
      id: "localai.tests",
      label: "LocalAI: Birim Testi Yaz",
      contextMenuGroupId: "9_cutcopypaste",
      run: () => this.onSendToAi("Bu kod için kapsamlı pytest/birim testleri yaz: @selection"),
    });
  }

  _editorOpts(cfg) {
    return {
      theme: cfg.theme || "localai-obsidian",
      fontSize: Number(cfg.font_size || 13),
      tabSize: Number(cfg.tab_size || 4),
      wordWrap: cfg.word_wrap === "on" ? "on" : "off",
      minimap: { enabled: cfg.minimap !== false && window.innerWidth > 768 },
      stickyScroll: { enabled: cfg.sticky_scroll !== false },
      automaticLayout: true,
      smoothScrolling: true,
      cursorBlinking: "smooth",
      cursorSmoothCaretAnimation: "on",
      bracketPairColorization: { enabled: true },
      fontFamily: '"Cascadia Code", "JetBrains Mono", Consolas, monospace',
      fontLigatures: true,
      renderWhitespace: "selection",
      scrollBeyondLastLine: false,
      inlineSuggest: { enabled: true },
    };
  }

  getExtensionThemes() {
    return this._extThemes.slice();
  }

  applyExtensionContributions(contribs) {
    if (!this.monaco || !contribs) return;
    const M = this.monaco;
    for (const d of this._extDisposables) {
      try { d.dispose(); } catch {}
    }
    this._extDisposables = [];
    this._extThemes = [];
    this._extLangExts = {};

    // 1. Register VS Code color themes converted to Monaco themes
    for (const th of contribs.themes || []) {
      if (!th?.id || !th?.label) continue;
      try {
        M.editor.defineTheme(th.id, {
          base: th.base || "vs-dark",
          inherit: th.inherit !== false,
          rules: Array.isArray(th.rules) ? th.rules : [],
          colors: th.colors && typeof th.colors === "object" ? th.colors : {},
        });
        this._extThemes.push({ id: th.id, label: th.label, ext_id: th.ext_id || "" });
      } catch {}
    }

    // 2. Register additional language IDs & extensions
    for (const lg of contribs.languages || []) {
      if (!lg?.id) continue;
      try {
        M.languages.register({
          id: lg.id,
          aliases: lg.aliases || [],
          extensions: lg.extensions || [],
          filenames: lg.filenames || [],
        });
        for (const ext of lg.extensions || []) {
          EXT_LANG[String(ext).toLowerCase()] = lg.id;
        }
      } catch {}
    }

    // 3. Register snippets as Monaco completion providers
    for (const pack of contribs.snippets || []) {
      const lang = String(pack?.language || "").trim();
      const entries = Array.isArray(pack?.entries) ? pack.entries : [];
      if (!lang || !entries.length) continue;
      try {
        const disp = M.languages.registerCompletionItemProvider(lang, {
          provideCompletionItems: (model, position) => {
            const word = model.getWordUntilPosition(position);
            const range = {
              startLineNumber: position.lineNumber,
              endLineNumber: position.lineNumber,
              startColumn: word.startColumn,
              endColumn: word.endColumn,
            };
            const suggestions = entries.map((sn) => ({
              label: sn.prefix,
              kind: M.languages.CompletionItemKind.Snippet,
              documentation: sn.description || sn.label || "",
              detail: sn.label || "Snippet",
              insertText: sn.body,
              insertTextRules: M.languages.CompletionItemInsertTextRule.InsertAsSnippet,
              range,
            }));
            return { suggestions };
          },
        });
        this._extDisposables.push(disp);
      } catch {}
    }

    const activeCfg = this.getConfig();
    if (activeCfg?.theme) {
      this.applyConfig(activeCfg);
    }
  }

  applyConfig(cfg) {
    if (!this.monaco || !this.editor) return;
    let th = cfg.theme === "light-studio" ? "vs" : (cfg.theme === "hc-black" ? "hc-black" : (cfg.theme || "localai-obsidian"));
    if (String(th).startsWith("ext:") && !this._extThemes.some((x) => x.id === th)) {
      th = "localai-obsidian";
    }
    this.monaco.editor.setTheme(th);
    this.editor.updateOptions(this._editorOpts(cfg));
    if (this.splitEditor) this.splitEditor.updateOptions(this._editorOpts(cfg));
    if (this.diffEditor) this.diffEditor.updateOptions({ theme: th });
  }

  _registerFimProvider() {
    if (this._fimDisposable) this._fimDisposable.dispose();
    const mgr = this;
    this._fimDisposable = this.monaco.languages.registerInlineCompletionsProvider({ pattern: "**" }, {
      provideInlineCompletions: async (model, position, _ctx, token) => {
        const cfg = mgr.getConfig();
        if (!cfg.fim_enabled || mgr.diffMode) return { items: [] };
        const tab = mgr.tabs.find((t) => t.model === model);
        if (!tab) return { items: [] };
        const prefix = model.getValueInRange({ startLineNumber: Math.max(1, position.lineNumber - 40), startColumn: 1, endLineNumber: position.lineNumber, endColumn: position.column });
        const suffix = model.getValueInRange({ startLineNumber: position.lineNumber, startColumn: position.column, endLineNumber: Math.min(model.getLineCount(), position.lineNumber + 18), endColumn: 1 });
        if (prefix.trim().length < 6) return { items: [] };
        if (mgr._fimTimer) clearTimeout(mgr._fimTimer);
        if (mgr._fimAbort) mgr._fimAbort.abort();
        return new Promise((resolve) => {
          mgr._fimTimer = setTimeout(async () => {
            if (token.isCancellationRequested) return resolve({ items: [] });
            const ctrl = new AbortController();
            mgr._fimAbort = ctrl;
            try {
              const r = await fetch("/api/ide/ai/complete", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                signal: ctrl.signal,
                body: JSON.stringify({ rel: tab.rel, language: guessLang(tab.rel), prefix, suffix }),
              });
              const d = await r.json();
              const txt = String(d.completion || "");
              if (!txt) return resolve({ items: [] });
              resolve({ items: [{ insertText: txt, range: new mgr.monaco.Range(position.lineNumber, position.column, position.lineNumber, position.column) }] });
            } catch {
              resolve({ items: [] });
            }
          }, 260);
        });
      },
      freeInlineCompletions: () => {},
    });
  }

  async openFile(relOrPath, line = 0, col = 1) {
    await this.ensureReady();
    this.closeDiff();
    const res = await fetch(`/api/ide/file?path=${encodeURIComponent(relOrPath)}`).then((r) => r.json());
    if (!res.ok) throw new Error(res.error || "Dosya açılamadı");
    if (res.is_binary) {
      throw new Error(`İkili dosya düzenleyicide açılamıyor: ${res.name}`);
    }
    let tab = this.tabs.find((t) => t.rel === res.rel);
    if (!tab) {
      const lang = guessLang(res.rel);
      const model = this.monaco.editor.createModel(res.content || "", lang);
      tab = {
        rel: res.rel, path: res.path, name: res.name, model,
        savedContent: res.content || "", dirty: false,
        eol: res.eol || "LF", bom: Boolean(res.bom), mtime: res.mtime || 0,
        pinned: false, viewState: null, lang,
      };
      this.tabs.push(tab);
    }
    this._switchToTab(tab);
    if (line > 0) {
      this.editor.revealLineInCenter(line);
      this.editor.setPosition({ lineNumber: line, column: Math.max(1, col) });
      this.editor.focus();
    }
    this._refreshGutter(tab.rel);
    return tab;
  }

  _switchToTab(tab) {
    if (this.activeRel && this.activeRel !== tab.rel) {
      const prev = this.tabs.find((t) => t.rel === this.activeRel);
      if (prev && this.editor) prev.viewState = this.editor.saveViewState();
    }
    this.activeRel = tab.rel;
    this.emptyEl.hidden = true;
    this.primaryEl.hidden = false;
    this.editor.setModel(tab.model);
    if (tab.viewState) this.editor.restoreViewState(tab.viewState);
    this.editor.layout();
    this.renderTabs();
    this.renderBreadcrumbs(tab.rel);
    this._emitStatus();
    this.onActiveFileChange(tab);
  }

  _handleDirtyChange() {
    const tab = this.getActiveTab();
    if (!tab) return;
    const nowDirty = tab.model.getValue() !== tab.savedContent;
    if (nowDirty !== tab.dirty) {
      tab.dirty = nowDirty;
      this.renderTabs();
    }
    if (nowDirty && this.getConfig().auto_save) {
      if (this.autoSaveTimer) clearTimeout(this.autoSaveTimer);
      this.autoSaveTimer = setTimeout(() => {
        if (this.getActiveTab()?.rel === tab.rel && tab.dirty) this.saveTab(tab);
      }, 1100);
    }
  }

  async saveActive() {
    const tab = this.getActiveTab();
    if (tab) return this.saveTab(tab);
  }

  async saveTab(tab) {
    if (!tab) return;
    const content = tab.model.getValue();
    const res = await fetch("/api/ide/file", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: tab.rel, content, eol: tab.eol, bom: tab.bom }),
    }).then((r) => r.json());
    if (!res.ok) throw new Error(res.error || "Kaydedilemedi");
    tab.savedContent = content;
    tab.dirty = false;
    tab.mtime = res.mtime || tab.mtime;
    this.renderTabs();
    this._emitStatus("Kaydedildi");
    this._refreshGutter(tab.rel);
    if (res.diagnostics !== undefined) {
      this.onDiagnostics(tab.rel, String(res.diagnostics || ""));
    }
  }

  async openDiff(title, originalText, modifiedText, language = "plaintext") {
    await this.ensureReady();
    this.diffMode = true;
    this.emptyEl.hidden = true;
    this.primaryEl.hidden = false;
    if (this.diffEditor) {
      this.diffEditor.dispose();
      this.diffEditor = null;
    }
    this.primaryEl.innerHTML = "";
    this.diffEditor = this.monaco.editor.createDiffEditor(this.primaryEl, {
      ...this._editorOpts(this.getConfig()),
      readOnly: true,
      renderSideBySide: true,
    });
    const origM = this.monaco.editor.createModel(originalText || "", language);
    const modM = this.monaco.editor.createModel(modifiedText || "", language);
    this.diffEditor.setModel({ original: origM, modified: modM });
    this.renderBreadcrumbs(`DIFF · ${title}`);
    this._emitStatus(`Diff: ${title}`);
  }

  closeDiff() {
    if (!this.diffMode) return;
    this.diffMode = false;
    if (this.diffEditor) {
      const m = this.diffEditor.getModel();
      this.diffEditor.dispose();
      m?.original?.dispose();
      m?.modified?.dispose();
      this.diffEditor = null;
    }
    this.primaryEl.innerHTML = "";
    this.editor = this.monaco.editor.create(this.primaryEl, this._editorOpts(this.getConfig()));
    this._bindEditorEvents();
    const active = this.getActiveTab();
    if (active) {
      this.primaryEl.hidden = false;
      this.emptyEl.hidden = true;
      this.editor.setModel(active.model);
      this.editor.layout();
      this.renderBreadcrumbs(active.rel);
      this._refreshGutter(active.rel);
    } else {
      this.primaryEl.hidden = true;
      this.emptyEl.hidden = false;
    }
  }

  toggleSplit() {
    if (!this.monaco) return;
    this.splitActive = !this.splitActive;
    if (this.splitActive) {
      this.splitEl.hidden = false;
      this.splitEl.classList.add("split-border");
      if (!this.splitEditor) {
        this.splitEditor = this.monaco.editor.create(this.splitEl, { ...this._editorOpts(this.getConfig()), readOnly: false });
      }
      const tab = this.getActiveTab();
      if (tab) this.splitEditor.setModel(tab.model);
    } else {
      this.splitEl.hidden = true;
      if (this.splitEditor) {
        this.splitEditor.dispose();
        this.splitEditor = null;
      }
    }
  }

  closeTab(rel) {
    const idx = this.tabs.findIndex((t) => t.rel === rel);
    if (idx < 0) return;
    const tab = this.tabs[idx];
    if (tab.dirty && !confirm(`'${tab.name}' kaydedilmemiş değişiklikler içeriyor. Kapatılsın mı?`)) return;
    tab.model.dispose();
    this.tabs.splice(idx, 1);
    if (this.activeRel === rel) {
      const next = this.tabs[Math.min(idx, this.tabs.length - 1)];
      if (next) this._switchToTab(next);
      else {
        this.activeRel = "";
        this.editor?.setModel(null);
        this.primaryEl.hidden = true;
        this.emptyEl.hidden = false;
        this.renderBreadcrumbs("");
        this.onActiveFileChange(null);
      }
    }
    this.renderTabs();
  }

  getActiveTab() {
    return this.tabs.find((t) => t.rel === this.activeRel) || null;
  }

  getSelectionContext() {
    const tab = this.getActiveTab();
    if (!tab || !this.editor) return null;
    const sel = this.editor.getSelection();
    if (!sel) return null;
    const text = sel.isEmpty()
      ? tab.model.getLineContent(sel.startLineNumber)
      : tab.model.getValueInRange(sel);
    return {
      rel: tab.rel,
      path: tab.path,
      language: tab.lang,
      start_line: sel.startLineNumber,
      end_line: sel.endLineNumber,
      text,
      is_empty: sel.isEmpty(),
      range: sel,
    };
  }

  replaceRange(range, newText) {
    if (!this.editor) return;
    this.editor.executeEdits("localai-inline", [{ range, text: newText, forceMoveMarkers: true }]);
  }

  async _refreshGutter(rel) {
    if (!this.editor || !this.monaco || !rel || this.diffMode) return;
    try {
      const d = await fetch(`/api/ide/git/gutter?path=${encodeURIComponent(rel)}`).then((r) => r.json());
      if (!d.ok || this.getActiveTab()?.rel !== rel) return;
      const decos = [];
      for (const [s, e] of d.added || []) {
        decos.push({ range: new this.monaco.Range(s, 1, e, 1), options: { isWholeLine: true, linesDecorationsClassName: "ide-gutter-add" } });
      }
      for (const [s, e] of d.modified || []) {
        decos.push({ range: new this.monaco.Range(s, 1, e, 1), options: { isWholeLine: true, linesDecorationsClassName: "ide-gutter-mod" } });
      }
      for (const ln of d.deleted || []) {
        decos.push({ range: new this.monaco.Range(ln, 1, ln, 1), options: { isWholeLine: true, linesDecorationsClassName: "ide-gutter-del" } });
      }
      this.gutterDecoIds = this.editor.deltaDecorations(this.gutterDecoIds, decos);
    } catch {}
  }

  async handleExternalChange(changedRels) {
    for (const rel of changedRels) {
      const tab = this.tabs.find((t) => t.rel === rel);
      if (!tab) continue;
      if (!tab.dirty) {
        try {
          const res = await fetch(`/api/ide/file?path=${encodeURIComponent(rel)}`).then((r) => r.json());
          if (res.ok && !res.is_binary && res.content !== tab.savedContent) {
            tab.savedContent = res.content;
            tab.model.setValue(res.content);
            tab.mtime = res.mtime || tab.mtime;
            if (tab.rel === this.activeRel) this._refreshGutter(rel);
          }
        } catch {}
      } else if (tab.rel === this.activeRel) {
        this.conflictRel = rel;
        if (this.conflictBarEl) this.conflictBarEl.hidden = false;
      }
    }
  }

  async reloadConflictFile() {
    if (!this.conflictRel) return;
    const tab = this.tabs.find((t) => t.rel === this.conflictRel);
    this.conflictRel = "";
    if (this.conflictBarEl) this.conflictBarEl.hidden = true;
    if (!tab) return;
    const res = await fetch(`/api/ide/file?path=${encodeURIComponent(tab.rel)}`).then((r) => r.json());
    if (res.ok && !res.is_binary) {
      tab.savedContent = res.content;
      tab.dirty = false;
      tab.model.setValue(res.content);
      this.renderTabs();
    }
  }

  gotoLinePrompt() {
    if (!this.editor) return;
    const n = prompt("Satır numarası:", "1");
    const ln = Number(n);
    if (Number.isFinite(ln) && ln > 0) {
      this.editor.revealLineInCenter(ln);
      this.editor.setPosition({ lineNumber: ln, column: 1 });
      this.editor.focus();
    }
  }

  renderTabs() {
    const tools = this.tabsBarEl.querySelector(".ide-tabs-tools");
    this.tabsBarEl.querySelectorAll(".ide-tab").forEach((n) => n.remove());
    for (const tab of this.tabs) {
      const el = document.createElement("div");
      el.className = `ide-tab${tab.rel === this.activeRel ? " active" : ""}`;
      el.title = tab.rel;
      el.innerHTML =
        `<span>${tab.pinned ? "📌 " : ""}${tab.name.replace(/</g, "&lt;")}</span>` +
        (tab.dirty ? `<span class="ide-tab-dirty" title="Kaydedilmedi"></span>` : "") +
        `<button type="button" class="ide-tab-close" title="Kapat">×</button>`;
      el.onclick = (e) => {
        if (e.target.classList.contains("ide-tab-close")) return this.closeTab(tab.rel);
        this.closeDiff();
        this._switchToTab(tab);
      };
      el.onauxclick = (e) => { if (e.button === 1) this.closeTab(tab.rel); };
      if (tools) this.tabsBarEl.insertBefore(el, tools);
      else this.tabsBarEl.appendChild(el);
    }
  }

  renderBreadcrumbs(rel) {
    if (!rel) { this.breadcrumbsEl.innerHTML = ""; return; }
    const parts = rel.split("/");
    this.breadcrumbsEl.innerHTML = parts
      .map((p, i) => `<span>${p.replace(/</g, "&lt;")}</span>${i < parts.length - 1 ? `<span class="ide-bc-sep">›</span>` : ""}`)
      .join("");
  }

  _emitStatus(flash = "") {
    const tab = this.getActiveTab();
    const pos = this.editor?.getPosition();
    this.onStatusChange({
      line: pos?.lineNumber || 1,
      col: pos?.column || 1,
      lang: tab?.lang || "—",
      eol: tab?.eol || "LF",
      rel: tab?.rel || "",
      flash,
    });
  }
}
