// LocalAI Studio IDE — Master Shell Orchestrator (Lazy Loaded on Chat <-> IDE Switch)

import { IdeEditorManager } from "./ide_editor.js?v=20261231_obsidian1";
import { IdeExplorer } from "./ide_explorer.js";
import { IdeGitPanel } from "./ide_git.js?v=20261231_ext1";
import { IdeTerminalManager } from "./ide_terminal.js?v=20261231_ext1";
import { IdePalette } from "./ide_palette.js";
import { IdePanels } from "./ide_panels.js?v=20261231_ext1";
import { IdeAiBridge } from "./ide_ai_bridge.js?v=20261231_ext1";
import { IdeExtensionsPanel } from "./ide_extensions.js?v=20261231_ext1";

function loadIdeCss() {
  if (document.querySelector('link[href*="/static/ide/ide.css"]')) return;
  const l = document.createElement("link");
  l.rel = "stylesheet";
  l.href = "/static/ide/ide.css?v=20261231_obsidian1";
  l.setAttribute("data-ide-css", "1");
  document.head.appendChild(l);
}

class LocalAiIdeShell {
  constructor() {
    this.active = false;
    this.mounted = false;
    this.cfg = { theme: "localai-obsidian", font_size: 13, tab_size: 4, word_wrap: "off", minimap: true, sticky_scroll: true, auto_save: true, fim_enabled: false, fim_model: "", show_ignored: false };
    this.ws = null;
    this.sideTab = "explorer";
    this.bottomTab = "terminal";
    this.ctxMenuEl = null;
    this._savedChatAnchor = null;
  }

  _notify(level, text) {
    if (typeof window.appendNotice === "function") window.appendNotice(level, text);
    else console.log(`[IDE ${level}]`, text);
  }

  async initShell() {
    if (this.mounted) return;
    loadIdeCss();
    const cfgRes = await fetch("/api/ide/config").then((r) => r.json()).catch(() => ({ ok: false }));
    if (cfgRes.ok && cfgRes.config) this.cfg = { ...this.cfg, ...cfgRes.config };

    const mainCanvas = document.querySelector(".main-canvas");
    const root = document.createElement("div");
    root.id = "ideShell";
    root.className = "ide-shell";
    root.hidden = true;
    root.innerHTML = this._template();
    mainCanvas.appendChild(root);
    this.root = root;

    this._initModules();
    this._wireUi();
    this._connectIdeWs();
    this.mounted = true;
  }

  _template() {
    return `
      <div class="ide-body">
        <nav class="ide-activity-bar">
          <div class="ide-act-group">
            <button type="button" class="ide-act-btn active" data-side="explorer" title="Gezgin (Ctrl+B)">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/></svg>
            </button>
            <button type="button" class="ide-act-btn" data-side="search" title="Proje İçi Arama (Ctrl+Shift+F)">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
            </button>
            <button type="button" class="ide-act-btn" data-side="git" title="Kaynak Kontrolü (Git)">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="6" cy="6" r="2.5"/><circle cx="18" cy="18" r="2.5"/><circle cx="6" cy="18" r="2.5"/><path d="M6 8.5v7M8.5 6H13a3 3 0 0 1 3 3v6.5"/></svg>
              <span class="ide-act-badge" id="ideGitBadge" hidden>0</span>
            </button>
            <button type="button" class="ide-act-btn" data-side="run" title="Çalıştır & Görevler">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><polygon points="6 4 20 12 6 20 6 4"/></svg>
            </button>
            <button type="button" class="ide-act-btn" data-side="extensions" title="Eklentiler (Open VSX & .vsix)">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3" y="3" width="7" height="7" rx="1.4"/><rect x="14" y="3" width="7" height="7" rx="1.4"/><rect x="3" y="14" width="7" height="7" rx="1.4"/><path d="M17.5 14v7M14 17.5h7"/></svg>
              <span class="ide-act-badge" id="ideExtBadge" hidden>0</span>
            </button>
          </div>
          <div class="ide-act-group">
            <button type="button" class="ide-act-btn" data-side="settings" title="LSP, Tema & IDE Ayarları">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.77 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>
            </button>
          </div>
        </nav>

        <aside class="ide-sidebar" id="ideSidebar">
          <div class="ide-side-pane" id="ideSideExplorer">
            <div class="ide-side-head">
              <span>Gezgin</span>
              <div class="ide-head-actions">
                <button type="button" class="ide-icon-btn" id="ideNewFileBtn" title="Yeni Dosya">+</button>
                <button type="button" class="ide-icon-btn" id="ideNewDirBtn" title="Yeni Klasör">▤</button>
                <button type="button" class="ide-icon-btn" id="ideRefreshTreeBtn" title="Yenile">↻</button>
              </div>
            </div>
            <div class="ide-tree-scroll" id="ideTreeEl"></div>
            <div class="ide-outline-box">
              <div class="ide-side-head"><span>Semboller (Outline)</span></div>
              <div class="ide-outline-list" id="ideOutlineEl"></div>
            </div>
          </div>

          <div class="ide-side-pane" id="ideSideSearch" hidden>
            <div class="ide-side-head"><span>Arama &amp; Değiştir</span></div>
            <div class="ide-search-box">
              <div class="ide-input-row">
                <input id="ideSearchQ" class="ide-input" placeholder="Projede ara..." />
                <button type="button" class="ide-flag-btn" id="ideFlagCase" title="Büyük/küçük harf">Aa</button>
                <button type="button" class="ide-flag-btn" id="ideFlagWord" title="Tam kelime">ab</button>
                <button type="button" class="ide-flag-btn" id="ideFlagRegex" title="Regex">.*</button>
              </div>
              <div class="ide-input-row">
                <input id="ideSearchRepl" class="ide-input" placeholder="Değiştir (opsiyonel)" />
                <button type="button" class="mini-action" id="ideReplAllBtn" title="Tümünü değiştir">Tümü</button>
              </div>
              <div class="ide-input-row">
                <input id="ideSearchInc" class="ide-input" placeholder="Dahil (*.py,*.js)" />
              </div>
            </div>
            <div class="ide-search-results" id="ideSearchResults"></div>
          </div>

          <div class="ide-side-pane" id="ideSideGit" hidden>
            <div class="ide-side-head">
              <span>Kaynak Kontrolü</span>
              <div class="ide-head-actions">
                <button type="button" class="ide-icon-btn" id="ideGitPullBtn" title="Pull">↓</button>
                <button type="button" class="ide-icon-btn" id="ideGitPushBtn" title="Push">↑</button>
                <button type="button" class="ide-icon-btn" id="ideGitRefreshBtn" title="Yenile">↻</button>
              </div>
            </div>
            <div class="ide-git-box">
              <div class="ide-input-row">
                <select id="ideGitBranch" class="hub-sort-select" style="flex:1"></select>
                <button type="button" class="mini-action" id="ideGitNewBranchBtn" title="Yeni dal">+</button>
              </div>
              <textarea id="ideGitMsg" class="ide-git-msg" placeholder="Commit mesajı..."></textarea>
              <div class="ide-input-row">
                <button type="button" class="primary-btn compact" id="ideGitCommitBtn" style="flex:1">Commit</button>
                <button type="button" class="mini-action" id="ideGitAiMsgBtn" title="AI ile commit mesajı üret">✨ AI</button>
                <button type="button" class="mini-action" id="ideGitStashBtn" title="Stash">Stash</button>
              </div>
            </div>
            <div class="ide-list-scroll" id="ideGitList"></div>
            <div class="ide-outline-box">
              <div class="ide-side-head"><span>Geçmiş</span></div>
              <div class="ide-list-scroll" id="ideGitHistory"></div>
            </div>
          </div>

          <div class="ide-side-pane" id="ideSideRun" hidden>
            <div class="ide-side-head"><span>Çalıştır &amp; Görevler</span></div>
            <div class="ide-list-scroll" id="ideRunList"></div>
          </div>

          <div class="ide-side-pane" id="ideSideExtensions" hidden>
            <div class="ide-side-head">
              <span>Eklentiler</span>
              <div class="ide-head-actions">
                <button type="button" class="ide-icon-btn" id="ideExtVsixBtn" title=".vsix Dosyasından Kur">⇪</button>
                <button type="button" class="ide-icon-btn" id="ideExtRefreshBtn" title="Yenile">↻</button>
              </div>
            </div>
            <div class="ide-ext-toolbar">
              <input id="ideExtSearch" class="ide-input" placeholder="Open VSX eklenti ara (tema, snippet…)" />
              <div class="ide-ext-tabs">
                <button type="button" class="ide-btab active" data-ext-tab="marketplace">Mağaza</button>
                <button type="button" class="ide-btab" data-ext-tab="installed">Kurulu</button>
              </div>
              <div class="ide-ext-chips" id="ideExtChips"></div>
              <input type="file" id="ideExtVsixInput" accept=".vsix,.zip" hidden />
            </div>
            <div class="ide-list-scroll" id="ideExtList"></div>
          </div>

          <div class="ide-side-pane" id="ideSideSettings" hidden>
            <div class="ide-side-head"><span>LSP, Tema &amp; Ayarlar</span></div>
            <div class="ide-list-scroll" id="ideSettingsList"></div>
          </div>
        </aside>

        <div class="ide-sash-v" id="ideSashLeft"></div>

        <section class="ide-center">
          <div class="ide-review-bar" id="ideReviewBar" hidden></div>
          <div class="ide-tabs-bar" id="ideTabsBar">
            <div class="ide-tabs-tools">
              <button type="button" class="ide-icon-btn" id="ideBtnPalette" title="Komut Paleti (Ctrl+Shift+P)">⌘</button>
              <button type="button" class="ide-icon-btn" id="ideBtnPreview" title="Canlı Web Önizleme">◎</button>
              <button type="button" class="ide-icon-btn" id="ideBtnSplit" title="Editörü Böl">▥</button>
              <button type="button" class="ide-icon-btn" id="ideBtnTermToggle" title="Terminal Aç/Kapat (Ctrl+J)">&gt;_</button>
              <button type="button" class="ide-icon-btn" id="ideBtnAgentToggle" title="Ajan Paneli Aç/Kapat">✦</button>
            </div>
          </div>
          <div class="ide-breadcrumbs" id="ideBreadcrumbs"></div>
          <div class="ide-conflict-bar" id="ideConflictBar" hidden>
            <span>Bu dosya diskte değiştirildi. Kaydedilmemiş değişiklikleriniz var.</span>
            <button type="button" class="mini-action" id="ideReloadConflictBtn">Diskten Yeniden Yükle</button>
          </div>
          <div class="ide-editor-stage">
            <div class="ide-editor-slot" id="idePrimaryEditor"></div>
            <div class="ide-editor-slot" id="ideSplitEditor" hidden></div>
            <div class="ide-editor-empty" id="ideEditorEmpty">
              <div style="font-size:15px;color:#aeb9d4;font-weight:600">LocalAI Studio IDE</div>
              <div>Dosya açmak için <kbd>Ctrl+P</kbd> · Komut Paleti <kbd>Ctrl+Shift+P</kbd></div>
              <div>Satır içi AI düzenleme <kbd>Ctrl+K</kbd> · Terminal <kbd>Ctrl+J</kbd> · Sohbet Modu <kbd>Ctrl+Alt+I</kbd></div>
            </div>
            <div class="ide-inline-widget" id="ideInlineWidget" hidden></div>
            <div class="ide-preview-wrap" id="idePreviewWrap" hidden>
              <div class="ide-preview-bar">
                <input id="idePreviewUrl" class="ide-input" placeholder="http://127.0.0.1:3000" />
                <button type="button" class="mini-action" id="idePrevGo">Git</button>
                <button type="button" class="mini-action" data-pvw="">Tam</button>
                <button type="button" class="mini-action" data-pvw="768">Tablet</button>
                <button type="button" class="mini-action" data-pvw="390">Mobil</button>
                <button type="button" class="mini-action" id="idePrevClose">Kapat</button>
              </div>
              <div class="ide-preview-frame-host"><iframe id="idePreviewFrame" sandbox="allow-scripts allow-same-origin allow-forms allow-popups"></iframe></div>
            </div>
          </div>

          <div class="ide-sash-h" id="ideSashBottom"></div>
          <div class="ide-bottom" id="ideBottomPanel">
            <div class="ide-bottom-tabs">
              <div class="ide-btab-group">
                <button type="button" class="ide-btab active" data-btab="terminal">Terminal</button>
                <button type="button" class="ide-btab" data-btab="problems">Sorunlar <span id="ideProbBadge"></span></button>
              </div>
              <div class="ide-head-actions">
                <select id="ideShellSelect" class="hub-sort-select" style="height:24px;font-size:11px"></select>
                <button type="button" class="ide-icon-btn" id="ideTermNewBtn" title="Yeni Terminal">+</button>
                <button type="button" class="ide-icon-btn" id="ideTermSplitBtn" title="Terminali Böl">▥</button>
                <button type="button" class="ide-icon-btn" id="ideTermAiBtn" title="Hatayı AI'a Gönder">✦</button>
                <button type="button" class="ide-icon-btn" id="ideTermClearBtn" title="Temizle">⌫</button>
                <button type="button" class="ide-icon-btn" id="ideBottomCloseBtn" title="Gizle">×</button>
              </div>
            </div>
            <div class="ide-bottom-body" id="ideBotTerminal">
              <div class="ide-term-tabs" id="ideTermTabs"></div>
              <div class="ide-term-host" id="ideTermHost"></div>
            </div>
            <div class="ide-bottom-body" id="ideBotProblems" hidden>
              <div class="ide-list-scroll" id="ideProblemsList"></div>
            </div>
          </div>
        </section>

        <div class="ide-sash-v" id="ideSashRight"></div>

        <aside class="ide-agent-dock" id="ideAgentDock">
          <div class="ide-agent-head">
            <span>✦ LocalAI Ajan (@dosya · @seçim · @git)</span>
            <button type="button" class="ide-icon-btn" id="ideAgentCollapseBtn" title="Gizle">×</button>
          </div>
          <div class="ide-agent-mount" id="ideAgentMount"></div>
          <div class="ide-mention-pop" id="ideMentionPop" hidden></div>
        </aside>
      </div>

      <footer class="ide-statusbar">
        <div class="ide-sb-group">
          <span class="ide-sb-item" id="ideSbBranch" title="Git dalı">⎇ —</span>
          <span class="ide-sb-item" id="ideSbProblems" title="Sorunlar">✕ 0</span>
          <span class="ide-sb-item" id="ideSbFlash"></span>
        </div>
        <div class="ide-sb-group">
          <span class="ide-sb-item" id="ideSbCursor">Ln 1, Col 1</span>
          <span class="ide-sb-item" id="ideSbEol">LF</span>
          <span class="ide-sb-item" id="ideSbLang">—</span>
          <span class="ide-sb-item" id="ideSbFim" title="Akıllı Satır Tamamlama (FIM)">FIM: Kapalı</span>
        </div>
      </footer>
    `;
  }

  _initModules() {
    const q = (sel) => this.root.querySelector(sel);
    this.editorMgr = new IdeEditorManager({
      primaryEl: q("#idePrimaryEditor"),
      splitEl: q("#ideSplitEditor"),
      tabsBarEl: q("#ideTabsBar"),
      breadcrumbsEl: q("#ideBreadcrumbs"),
      emptyEl: q("#ideEditorEmpty"),
      conflictBarEl: q("#ideConflictBar"),
      getConfig: () => this.cfg,
      onStatusChange: (st) => {
        q("#ideSbCursor").textContent = `Ln ${st.line}, Col ${st.col}`;
        q("#ideSbLang").textContent = st.lang;
        q("#ideSbEol").textContent = st.eol;
        if (st.flash) {
          q("#ideSbFlash").textContent = st.flash;
          setTimeout(() => { if (q("#ideSbFlash").textContent === st.flash) q("#ideSbFlash").textContent = ""; }, 2000);
        }
      },
      onActiveFileChange: (tab) => {
        this.explorer.loadOutline(tab?.rel || "");
      },
      onDiagnostics: (rel, txt) => this.panels.addDiagnosticOutput(rel, txt),
      onOpenInlineEdit: (prefill) => this.aiBridge.openInlineEdit(prefill),
      onSendToAi: (text) => this._insertIntoPrompt(text),
    });

    this.panels = new IdePanels({
      problemsEl: q("#ideProblemsList"),
      runEl: q("#ideRunList"),
      settingsEl: q("#ideSettingsList"),
      reviewBarEl: q("#ideReviewBar"),
      previewWrapEl: q("#idePreviewWrap"),
      previewFrameEl: q("#idePreviewFrame"),
      previewUrlInput: q("#idePreviewUrl"),
      getConfig: () => this.cfg,
      getModels: () => window.state?.serverState?.models || [],
      getExtensionThemes: () => this.editorMgr.getExtensionThemes(),
      onOpenFile: (rel, l, c) => this.openFile(rel, l, c),
      onOpenDiff: (t, o, m) => this.editorMgr.openDiff(t, o, m),
      onRunCommand: (cmd) => { this._setBottomTab("terminal"); q("#ideBottomPanel").hidden = false; q("#ideSashBottom").hidden = false; this.terminals.runCommand(cmd); },
      onSendToAi: (txt) => this._insertIntoPrompt(txt),
      onConfigChange: (patch) => this.updateConfig(patch),
      onNotify: (lvl, msg) => this._notify(lvl, msg),
      onProblemsCount: (n) => {
        q("#ideSbProblems").textContent = `✕ ${n}`;
        q("#ideProbBadge").textContent = n > 0 ? `(${n})` : "";
      },
    });

    this.explorer = new IdeExplorer({
      treeEl: q("#ideTreeEl"),
      outlineEl: q("#ideOutlineEl"),
      searchEl: q("#ideSearchResults"),
      getShowIgnored: () => Boolean(this.cfg.show_ignored),
      onOpenFile: (rel, l, c) => this.openFile(rel, l, c),
      onShowCtxMenu: (x, y, items) => this._showCtxMenu(x, y, items),
      onSendToAi: (txt) => this._insertIntoPrompt(txt),
      onNotify: (lvl, msg) => this._notify(lvl, msg),
    });

    this.git = new IdeGitPanel({
      listEl: q("#ideGitList"),
      historyEl: q("#ideGitHistory"),
      msgInput: q("#ideGitMsg"),
      branchSelect: q("#ideGitBranch"),
      onStatusUpdated: (st) => {
        this.explorer.setGitStatus(st);
        const badge = q("#ideGitBadge");
        const cnt = Number(st?.total_changes || 0);
        badge.hidden = cnt <= 0;
        badge.textContent = cnt > 99 ? "99+" : String(cnt);
        q("#ideSbBranch").textContent = st?.is_repo ? `⎇ ${st.branch}${st.ahead ? ` ↑${st.ahead}` : ""}${st.behind ? ` ↓${st.behind}` : ""}` : "⎇ —";
      },
      onOpenDiff: (rel, o, m) => this.editorMgr.openDiff(rel, o, m),
      onNotify: (lvl, msg) => this._notify(lvl, msg),
    });

    this.terminals = new IdeTerminalManager({
      tabsEl: q("#ideTermTabs"),
      hostEl: q("#ideTermHost"),
      shellSelect: q("#ideShellSelect"),
      onOpenFile: (rel, l, c) => this.openFile(rel, l, c),
      onSendToAi: (txt) => this._insertIntoPrompt(txt),
    });

    this.aiBridge = new IdeAiBridge({
      editorMgr: this.editorMgr,
      inlineWidgetEl: q("#ideInlineWidget"),
      mentionPopEl: q("#ideMentionPop"),
      getProblems: () => this.panels.problems,
      onNotify: (lvl, msg) => this._notify(lvl, msg),
    });

    this.extensions = new IdeExtensionsPanel({
      rootEl: q("#ideSideExtensions"),
      searchInput: q("#ideExtSearch"),
      listEl: q("#ideExtList"),
      chipsEl: q("#ideExtChips"),
      vsixInput: q("#ideExtVsixInput"),
      onContributionsChanged: (c) => {
        this.editorMgr.applyExtensionContributions(c);
        if (this.sideTab === "settings") this.panels.loadSettingsAndLsp();
      },
      onNotify: (lvl, msg) => this._notify(lvl, msg),
      onBadgeCount: (n) => {
        const b = q("#ideExtBadge");
        if (!b) return;
        b.hidden = n <= 0;
        b.textContent = n > 99 ? "99+" : String(n);
      },
    });

    this.palette = new IdePalette({
      onOpenFile: (rel, l, c) => this.openFile(rel, l, c),
      getActiveRel: () => this.editorMgr.getActiveTab()?.rel || "",
      getCommands: () => [
        { label: "Sohbet Moduna Dön", hint: "Ctrl+Alt+I", run: () => this.toggleMode("chat") },
        { label: "Zen Modu Aç / Kapat", hint: "Alt+Z", run: () => document.body.classList.toggle("ide-zen") },
        { label: "Editörü Böl", hint: "Split", run: () => this.editorMgr.toggleSplit() },
        { label: "Aktif Dosyayı Kaydet", hint: "Ctrl+S", run: () => this.editorMgr.saveActive() },
        { label: "Satıra Git...", hint: "Ctrl+G", run: () => this.editorMgr.gotoLinePrompt() },
        { label: "Satır İçi AI Düzenle", hint: "Ctrl+K", run: () => this.aiBridge.openInlineEdit() },
        { label: "Terminal Aç / Kapat", hint: "Ctrl+J", run: () => this._toggleBottom() },
        { label: "Yeni Terminal", hint: "ConPTY", run: () => { this._setBottomTab("terminal"); this.terminals.createTerminal(); } },
        { label: "Terminali Böl", hint: "Split", run: () => this.terminals.toggleSplit() },
        { label: "Canlı Web Önizlemeyi Aç", hint: "Preview", run: () => this.panels.openPreview("http://127.0.0.1:3000") },
        { label: "Eklentiler (Open VSX & .vsix)", hint: "Extensions", run: () => this._setSideTab("extensions") },
        { label: "Git Yenile", hint: "SCM", run: () => { this._setSideTab("git"); this.git.refresh(); } },
        { label: "AI ile Commit Mesajı Oluştur", hint: "Git", run: () => { this._setSideTab("git"); this.git.generateAiCommitMsg(); } },
        { label: "Tab FIM Otomatik Tamamlama Aç / Kapat", hint: "AI", run: () => this.updateConfig({ fim_enabled: !this.cfg.fim_enabled }) },
        { label: "Tema: LocalAI Obsidian", hint: "Theme", run: () => this.updateConfig({ theme: "localai-obsidian" }) },
        { label: "Tema: GitHub Dark", hint: "Theme", run: () => this.updateConfig({ theme: "github-dark" }) },
        { label: "Tema: One Dark Pro", hint: "Theme", run: () => this.updateConfig({ theme: "one-dark" }) },
        { label: "Tema: Light Studio", hint: "Theme", run: () => this.updateConfig({ theme: "light-studio" }) },
        ...this.editorMgr.getExtensionThemes().map((t) => ({
          label: `Tema: ${t.label}`,
          hint: "Extension",
          run: () => this.updateConfig({ theme: t.id }),
        })),
        { label: "LSP ve Ayarlar", hint: "Config", run: () => this._setSideTab("settings") },
      ],
    });
    this._syncFimStatus();
  }

  _wireUi() {
    const q = (sel) => this.root.querySelector(sel);
    this.root.querySelectorAll(".ide-act-btn[data-side]").forEach((btn) => {
      btn.onclick = () => this._setSideTab(btn.dataset.side);
    });
    this.root.querySelectorAll(".ide-btab[data-btab]").forEach((btn) => {
      btn.onclick = () => this._setBottomTab(btn.dataset.btab);
    });
    q("#ideNewFileBtn").onclick = () => this.explorer.promptCreate(false);
    q("#ideNewDirBtn").onclick = () => this.explorer.promptCreate(true);
    q("#ideRefreshTreeBtn").onclick = () => this.explorer.refresh();

    // Search
    const runSrch = (doReplace = false) => this.explorer.runSearch({
      q: q("#ideSearchQ").value,
      repl: q("#ideSearchRepl").value,
      regex: q("#ideFlagRegex").classList.contains("active"),
      cs: q("#ideFlagCase").classList.contains("active"),
      whole: q("#ideFlagWord").classList.contains("active"),
      inc: q("#ideSearchInc").value,
      doReplace,
    });
    ["#ideFlagCase", "#ideFlagWord", "#ideFlagRegex"].forEach((id) => {
      q(id).onclick = () => { q(id).classList.toggle("active"); runSrch(false); };
    });
    q("#ideSearchQ").onkeydown = (e) => { if (e.key === "Enter") runSrch(false); };
    q("#ideReplAllBtn").onclick = () => runSrch(true);

    // Git
    q("#ideGitRefreshBtn").onclick = () => this.git.refresh();
    q("#ideGitCommitBtn").onclick = () => this.git.commit();
    q("#ideGitAiMsgBtn").onclick = () => this.git.generateAiCommitMsg();
    q("#ideGitPullBtn").onclick = () => this.git.sync("pull");
    q("#ideGitPushBtn").onclick = () => this.git.sync("push");
    q("#ideGitStashBtn").onclick = () => this.git.sync("stash");
    q("#ideGitBranch").onchange = (e) => this.git.switchBranch(e.target.value, false);
    q("#ideGitNewBranchBtn").onclick = () => {
      const b = prompt("Yeni dal (branch) adı:");
      if (b?.trim()) this.git.switchBranch(b.trim(), true);
    };

    // Toolbar
    q("#ideBtnPalette").onclick = () => this.palette.open(">");
    q("#ideBtnSplit").onclick = () => this.editorMgr.toggleSplit();
    q("#ideBtnTermToggle").onclick = () => this._toggleBottom();
    q("#ideBtnAgentToggle").onclick = () => this._toggleAgent();
    q("#ideAgentCollapseBtn").onclick = () => this._toggleAgent();
    q("#ideBottomCloseBtn").onclick = () => this._toggleBottom(false);
    q("#ideReloadConflictBtn").onclick = () => this.editorMgr.reloadConflictFile();

    // Preview
    q("#ideBtnPreview").onclick = () => {
      const tab = this.editorMgr.getActiveTab();
      const def = tab?.rel?.endsWith(".html") ? "http://127.0.0.1:8787" : "http://127.0.0.1:3000";
      this.panels.openPreview(q("#idePreviewUrl").value || def);
    };
    q("#idePrevGo").onclick = () => this.panels.openPreview(q("#idePreviewUrl").value.trim());
    q("#idePrevClose").onclick = () => this.panels.closePreview();
    this.root.querySelectorAll("[data-pvw]").forEach((b) => {
      b.onclick = () => this.panels.setPreviewViewport(b.dataset.pvw ? Number(b.dataset.pvw) : 0);
    });

    // Terminal
    q("#ideTermNewBtn").onclick = () => this.terminals.createTerminal();
    q("#ideTermSplitBtn").onclick = () => this.terminals.toggleSplit();
    q("#ideTermClearBtn").onclick = () => this.terminals.clearActive();
    q("#ideTermAiBtn").onclick = () => this.terminals.sendSelectionToAi();

    // Extensions
    q("#ideExtSearch").oninput = (e) => this.extensions.debouncedSearch(e.target.value);
    q("#ideExtRefreshBtn").onclick = () => (this.extensions.mode === "installed" ? this.extensions.loadInstalled() : this.extensions.loadMarketplace(q("#ideExtSearch").value));
    q("#ideExtVsixBtn").onclick = () => q("#ideExtVsixInput").click();
    q("#ideExtVsixInput").onchange = (e) => {
      const f = e.target.files?.[0];
      if (f) this.extensions.uploadVsix(f);
      e.target.value = "";
    };
    this.root.querySelectorAll("[data-ext-tab]").forEach((b) => {
      b.onclick = () => this.extensions.setMode(b.dataset.extTab);
    });

    // Statusbar shortcuts
    q("#ideSbBranch").onclick = () => this._setSideTab("git");
    q("#ideSbProblems").onclick = () => { this._toggleBottom(true); this._setBottomTab("problems"); };
    q("#ideSbCursor").onclick = () => this.editorMgr.gotoLinePrompt();
    q("#ideSbFim").onclick = () => this.updateConfig({ fim_enabled: !this.cfg.fim_enabled });

    // Resizable split sashes
    this._bindSash(q("#ideSashLeft"), q("#ideSidebar"), "left");
    this._bindSash(q("#ideSashRight"), q("#ideAgentDock"), "right");
    this._bindSash(q("#ideSashBottom"), q("#ideBottomPanel"), "bottom");

    // Global shortcuts
    document.addEventListener("keydown", (e) => {
      if (e.ctrlKey && e.altKey && e.key.toLowerCase() === "i") {
        e.preventDefault();
        return this.toggleMode();
      }
      if (!this.active) return;
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "p") { e.preventDefault(); this.palette.open(">"); }
      else if (e.ctrlKey && !e.shiftKey && e.key.toLowerCase() === "p") { e.preventDefault(); this.palette.open(""); }
      else if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "o") { e.preventDefault(); this.palette.open("@"); }
      else if (e.ctrlKey && !e.shiftKey && e.key.toLowerCase() === "g") { e.preventDefault(); this.palette.open(":"); }
      else if (e.ctrlKey && !e.shiftKey && e.key.toLowerCase() === "j") { e.preventDefault(); this._toggleBottom(); }
      else if (e.ctrlKey && !e.shiftKey && e.key.toLowerCase() === "b") { e.preventDefault(); const sb = q("#ideSidebar"); sb.hidden = !sb.hidden; q("#ideSashLeft").hidden = sb.hidden; }
      else if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "f") { e.preventDefault(); this._setSideTab("search"); q("#ideSearchQ").focus(); }
      else if (e.altKey && e.key.toLowerCase() === "z") { e.preventDefault(); document.body.classList.toggle("ide-zen"); }
    });
    window.addEventListener("click", () => { if (this.ctxMenuEl) { this.ctxMenuEl.remove(); this.ctxMenuEl = null; } });
    window.addEventListener("resize", () => { if (this.active) this.terminals.fitAll(); });
  }

  _bindSash(sash, target, side) {
    sash.onmousedown = (e) => {
      e.preventDefault();
      sash.classList.add("dragging");
      const startX = e.clientX;
      const startY = e.clientY;
      const rect = target.getBoundingClientRect();
      const move = (ev) => {
        if (side === "left") target.style.width = `${Math.max(170, Math.min(520, rect.width + (ev.clientX - startX)))}px`;
        else if (side === "right") target.style.width = `${Math.max(260, Math.min(680, rect.width - (ev.clientX - startX)))}px`;
        else if (side === "bottom") {
          target.style.height = `${Math.max(90, Math.min(window.innerHeight * 0.65, rect.height - (ev.clientY - startY)))}px`;
          this.terminals.fitAll();
        }
      };
      const up = () => {
        sash.classList.remove("dragging");
        window.removeEventListener("mousemove", move);
        window.removeEventListener("mouseup", up);
      };
      window.addEventListener("mousemove", move);
      window.addEventListener("mouseup", up);
    };
  }

  _showCtxMenu(x, y, items) {
    if (this.ctxMenuEl) this.ctxMenuEl.remove();
    const m = document.createElement("div");
    m.className = "ide-ctx-menu";
    m.style.left = `${Math.min(x, window.innerWidth - 210)}px`;
    m.style.top = `${Math.min(y, window.innerHeight - 280)}px`;
    for (const it of items) {
      if (it.sep) {
        const s = document.createElement("div"); s.className = "ide-ctx-sep"; m.appendChild(s); continue;
      }
      const d = document.createElement("div");
      d.className = `ide-ctx-item${it.danger ? " danger" : ""}`;
      d.textContent = it.label;
      d.onclick = (e) => { e.stopPropagation(); m.remove(); this.ctxMenuEl = null; it.action(); };
      m.appendChild(d);
    }
    document.body.appendChild(m);
    this.ctxMenuEl = m;
  }

  _setSideTab(tab) {
    const sb = this.root.querySelector("#ideSidebar");
    if (this.sideTab === tab && !sb.hidden) {
      sb.hidden = true;
      this.root.querySelector("#ideSashLeft").hidden = true;
      return;
    }
    sb.hidden = false;
    this.root.querySelector("#ideSashLeft").hidden = false;
    this.sideTab = tab;
    this.root.querySelectorAll(".ide-act-btn[data-side]").forEach((b) => b.classList.toggle("active", b.dataset.side === tab));
    ["explorer", "search", "git", "run", "extensions", "settings"].forEach((k) => {
      this.root.querySelector(`#ideSide${k[0].toUpperCase()}${k.slice(1)}`).hidden = k !== tab;
    });
    if (tab === "git") this.git.refresh();
    if (tab === "run") this.panels.loadRunConfigs();
    if (tab === "extensions") this.extensions.init();
    if (tab === "settings") this.panels.loadSettingsAndLsp();
  }

  _setBottomTab(tab) {
    this.bottomTab = tab;
    this.root.querySelectorAll(".ide-btab[data-btab]").forEach((b) => b.classList.toggle("active", b.dataset.btab === tab));
    this.root.querySelector("#ideBotTerminal").hidden = tab !== "terminal";
    this.root.querySelector("#ideBotProblems").hidden = tab !== "problems";
    if (tab === "terminal") setTimeout(() => this.terminals.fitAll(), 40);
  }

  _toggleBottom(force = null) {
    const bp = this.root.querySelector("#ideBottomPanel");
    const sh = this.root.querySelector("#ideSashBottom");
    const show = force !== null ? force : bp.hidden;
    bp.hidden = !show;
    sh.hidden = !show;
    if (show && this.bottomTab === "terminal") {
      if (!this.terminals.sessions.length) this.terminals.createTerminal();
      else setTimeout(() => this.terminals.fitAll(), 50);
    }
  }

  _toggleAgent() {
    const dock = this.root.querySelector("#ideAgentDock");
    const sh = this.root.querySelector("#ideSashRight");
    dock.hidden = !dock.hidden;
    sh.hidden = dock.hidden;
  }

  _insertIntoPrompt(text) {
    const dock = this.root.querySelector("#ideAgentDock");
    if (dock && dock.hidden) this._toggleAgent();
    const inp = document.getElementById("promptInput");
    if (!inp) return;
    inp.value = inp.value ? `${inp.value.trimEnd()} ${text}` : text;
    inp.focus();
  }

  _syncFimStatus() {
    const el = this.root?.querySelector("#ideSbFim");
    if (!el) return;
    el.textContent = `FIM: ${this.cfg.fim_enabled ? "Açık" : "Kapalı"}`;
    el.classList.toggle("is-on", Boolean(this.cfg.fim_enabled));
  }

  async updateConfig(patch) {
    const r = await fetch("/api/ide/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }).then((x) => x.json()).catch(() => ({ ok: false }));
    if (r.ok && r.config) this.cfg = r.config;
    else this.cfg = { ...this.cfg, ...patch };
    this.editorMgr.applyConfig(this.cfg);
    this._syncFimStatus();
  }

  _connectIdeWs() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const connect = () => {
      const ws = new WebSocket(`${proto}://${location.host}/ws/ide`);
      this.ws = ws;
      ws.onmessage = (ev) => {
        if (ev.data === "pong") return;
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === "ide_ready") this.panels.updateCheckpoints(msg.checkpoints || []);
          else if (msg.type === "checkpoints_updated") this.panels.updateCheckpoints(msg.items || []);
          else if (msg.type === "extensions_updated") {
            if (msg.contributions) this.editorMgr.applyExtensionContributions(msg.contributions);
            if (this.sideTab === "extensions") this.extensions.loadInstalled();
          }
          else if (msg.type === "fs_change") {
            this.editorMgr.handleExternalChange(msg.files || []);
            if (this.active) { this.explorer.refresh(); this.git.refresh(); }
          } else if (msg.type === "root_changed") {
            if (this.active) { this.explorer.refresh(); this.git.refresh(); }
          } else if (msg.type === "preview_url") {
            this._notify("info", `Yerel sunucu algılandı: ${msg.url} — Sağ üstten Canlı Önizlemeyi açabilirsiniz.`);
            const ui = this.root.querySelector("#idePreviewUrl");
            if (ui) ui.value = msg.url;
          }
        } catch {}
      };
      ws.onclose = () => setTimeout(connect, 2500);
    };
    connect();
  }

  async openFile(rel, line = 0, col = 1) {
    if (!this.active) await this.toggleMode("ide");
    try {
      await this.editorMgr.openFile(rel, line, col);
      if (window.innerWidth <= 768) {
        this.root.querySelector("#ideSidebar").hidden = true;
      }
    } catch (err) {
      this._notify("error", err.message);
    }
  }

  async toggleMode(forceMode = "") {
    await this.initShell();
    const nextMode = forceMode || (this.active ? "chat" : "ide");
    const wantIde = nextMode === "ide";
    this.active = wantIde;
    document.body.dataset.shellMode = nextMode;
    document.querySelectorAll(".shell-mode-btn").forEach((b) => b.classList.toggle("active", b.dataset.smode === nextMode));

    const feed = document.getElementById("feedScroll");
    const dock = document.querySelector(".composer-dock");
    const mainCanvas = document.querySelector(".main-canvas");
    const mount = this.root.querySelector("#ideAgentMount");

    if (wantIde) {
      this.root.hidden = false;
      if (window.innerWidth <= 768) {
        this.root.querySelector("#ideSidebar").hidden = true;
        this.root.querySelector("#ideAgentDock").hidden = true;
      }
      if (feed && dock && mount) {
        mount.appendChild(feed);
        mount.appendChild(dock);
      }
      this.aiBridge.bindPromptMentions();
      await Promise.all([
        this.editorMgr.ensureReady(),
        this.explorer.refresh(),
        this.git.refresh(),
      ]);
      fetch("/api/ide/extensions/contributions").then((r) => r.json()).then((d) => {
        if (d.ok && d.contributions) this.editorMgr.applyExtensionContributions(d.contributions);
      }).catch(() => {});
      this.extensions.loadInstalled().catch(() => {});
      if (!this.terminals.sessions.length && !this.root.querySelector("#ideBottomPanel").hidden) {
        this.terminals.createTerminal();
      } else {
        setTimeout(() => this.terminals.fitAll(), 80);
      }
    } else {
      document.body.classList.remove("ide-zen");
      this.root.hidden = true;
      if (feed && dock && mainCanvas) {
        mainCanvas.insertBefore(feed, this.root);
        mainCanvas.insertBefore(dock, this.root);
      }
    }
    try { localStorage.setItem("localai_shell_mode", nextMode); } catch {}
  }

  async expandMentions(text) {
    if (!this.mounted || !this.active) return text;
    return this.aiBridge.expandMentions(text);
  }

  handleBack() {
    if (!this.mounted || !this.active) return false;
    if (this.ctxMenuEl) {
      this.ctxMenuEl.remove();
      this.ctxMenuEl = null;
      return true;
    }
    const paletteOverlay = document.querySelector(".ide-palette-overlay");
    if (paletteOverlay && !paletteOverlay.hidden) {
      if (typeof this.palette?.close === "function") this.palette.close();
      else paletteOverlay.hidden = true;
      return true;
    }
    const inlineWidget = this.root?.querySelector("#ideInlineWidget");
    if (inlineWidget && !inlineWidget.hidden) {
      inlineWidget.hidden = true;
      return true;
    }
    const previewWrap = this.root?.querySelector("#idePreviewWrap");
    if (previewWrap && !previewWrap.hidden) {
      previewWrap.hidden = true;
      return true;
    }
    if (window.innerWidth <= 768) {
      const dock = this.root?.querySelector("#ideAgentDock");
      if (dock && !dock.hidden) {
        dock.hidden = true;
        return true;
      }
      const sb = this.root?.querySelector("#ideSidebar");
      if (sb && !sb.hidden) {
        sb.hidden = true;
        return true;
      }
    }
    return false;
  }

  onAgentEvent(msg) {
    if (!this.mounted) return;
    if (msg.type === "diff" || msg.type === "tool_end") {
      if (this.active) { this.git.refresh(); }
    }
  }
}

window.localaiIde = new LocalAiIdeShell();
