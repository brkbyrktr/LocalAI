// LocalAI Studio IDE — Problems, Run/Tasks, LSP & Settings, Live Web Preview, and Review Changes Bar

export class IdePanels {
  constructor(opts) {
    this.problemsEl = opts.problemsEl;
    this.runEl = opts.runEl;
    this.settingsEl = opts.settingsEl;
    this.reviewBarEl = opts.reviewBarEl;
    this.previewWrapEl = opts.previewWrapEl;
    this.previewFrameEl = opts.previewFrameEl;
    this.previewUrlInput = opts.previewUrlInput;
    this.onOpenFile = opts.onOpenFile;
    this.onOpenDiff = opts.onOpenDiff;
    this.onRunCommand = opts.onRunCommand;
    this.onSendToAi = opts.onSendToAi;
    this.onConfigChange = opts.onConfigChange;
    this.onNotify = opts.onNotify || (() => {});
    this.getConfig = opts.getConfig || (() => ({}));
    this.getModels = opts.getModels || (() => []);
    this.getExtensionThemes = opts.getExtensionThemes || (() => []);
    this.onProblemsCount = opts.onProblemsCount || (() => {});

    this.problems = []; // { rel, line, severity, message }
    this.checkpoints = [];
  }

  addDiagnosticOutput(rel, text) {
    this.problems = this.problems.filter((p) => p.rel !== rel);
    const s = String(text || "").trim();
    if (s) {
      const m = s.match(/:(\d+)/);
      this.problems.push({
        rel,
        line: m ? Number(m[1]) : 1,
        severity: s.toLowerCase().includes("uyarı") ? "warning" : "error",
        message: s.replace(/\s+/g, " ").slice(0, 260),
      });
    }
    this.renderProblems();
    this.onProblemsCount(this.problems.length);
  }

  renderProblems() {
    if (!this.problemsEl) return;
    if (!this.problems.length) {
      this.problemsEl.innerHTML = `<div style="padding:10px;color:#7e8aa6;font-size:12px">Hata veya uyarı yok. Dosya kaydettiğinizde hızlı tanılama burada görünür.</div>`;
      return;
    }
    this.problemsEl.innerHTML = this.problems
      .map((p, idx) => (
        `<div class="ide-prob-row" data-pidx="${idx}">` +
        `<div style="min-width:0;overflow:hidden;text-overflow:ellipsis"><span class="ide-prob-${p.severity === "warning" ? "warn" : "err"}">${p.severity === "warning" ? "▲" : "✕"}</span> ` +
        `<strong>${p.rel}:${p.line}</strong> <span style="color:#9aa3b8">${p.message.replace(/</g, "&lt;")}</span></div>` +
        `<button type="button" class="mini-action" data-pfix="${idx}">AI ile Düzelt</button></div>`
      ))
      .join("");
    this.problemsEl.querySelectorAll("[data-pidx]").forEach((row) => {
      row.onclick = (e) => {
        if (e.target.dataset.pfix !== undefined) {
          const p = this.problems[Number(e.target.dataset.pfix)];
          return this.onSendToAi(`Şu sorunu düzelt: ${p.rel}:${p.line} — ${p.message} @file:${p.rel}`);
        }
        const p = this.problems[Number(row.dataset.pidx)];
        this.onOpenFile(p.rel, p.line, 1);
      };
    });
  }

  updateCheckpoints(items) {
    this.checkpoints = Array.isArray(items) ? items : [];
    if (!this.reviewBarEl) return;
    if (!this.checkpoints.length) {
      this.reviewBarEl.hidden = true;
      return;
    }
    this.reviewBarEl.hidden = false;
    const names = [...new Set(this.checkpoints.map((c) => c.rel))];
    this.reviewBarEl.innerHTML =
      `<span><strong>${names.length} dosya</strong> ajan tarafından güncellendi: <code>${names.slice(0, 3).join(", ")}${names.length > 3 ? "…" : ""}</code></span>` +
      `<div style="display:flex;gap:6px">` +
      `<button type="button" class="mini-action" id="ideRevDiffBtn">Diff Gör</button>` +
      `<button type="button" class="mini-action" id="ideRevRevertBtn" style="color:#fda4af">Tümünü Geri Al</button>` +
      `<button type="button" class="primary-btn compact" id="ideRevAcceptBtn">Tümünü Kabul Et</button>` +
      `</div>`;
    this.reviewBarEl.querySelector("#ideRevDiffBtn").onclick = async () => {
      const first = this.checkpoints[0];
      const d = await fetch(`/api/ide/checkpoints/${first.id}/diff`).then((r) => r.json());
      if (d.ok) this.onOpenDiff(`${d.rel} (Ajan Öncesi ↔ Sonrası)`, d.original, d.modified);
    };
    this.reviewBarEl.querySelector("#ideRevRevertBtn").onclick = async () => {
      if (!confirm("Ajanın yaptığı son dosya değişiklikleri geri alınsın mı?")) return;
      await fetch("/api/ide/checkpoints/all/revert", { method: "POST" });
      this.onNotify("info", "Ajan değişiklikleri geri alındı.");
    };
    this.reviewBarEl.querySelector("#ideRevAcceptBtn").onclick = async () => {
      await fetch("/api/ide/checkpoints/all/accept", { method: "POST" });
    };
  }

  async loadRunConfigs() {
    if (!this.runEl) return;
    const res = await fetch("/api/ide/run-configs").then((r) => r.json()).catch(() => ({ ok: false, configs: [] }));
    const cfgs = res.configs || [];
    if (!cfgs.length) {
      this.runEl.innerHTML = `<div style="padding:10px;color:#7e8aa6;font-size:12px">Otomatik çalıştırma yapılandırması bulunamadı (package.json / pytest / launch.json).</div>`;
      return;
    }
    this.runEl.innerHTML = cfgs
      .map((c, i) => (
        `<div class="ide-settings-card">` +
        `<div class="ide-settings-row"><strong>${c.label}</strong><button type="button" class="primary-btn compact" data-runcmd="${i}">Çalıştır</button></div>` +
        `<code style="font-size:11px;color:#8c98b5">${c.cmd}</code></div>`
      ))
      .join("");
    this.runEl.querySelectorAll("[data-runcmd]").forEach((btn) => {
      btn.onclick = () => this.onRunCommand(cfgs[Number(btn.dataset.runcmd)].cmd);
    });
  }

  async loadSettingsAndLsp() {
    if (!this.settingsEl) return;
    const cfg = this.getConfig();
    const models = this.getModels();
    const lsp = await fetch("/api/ide/lsp/status").then((r) => r.json()).catch(() => ({ servers: [] }));

    const modelOpts = `<option value="">Aktif sohbet modelini kullan</option>` +
      models.map((m) => `<option value="${m.id}" ${cfg.fim_model === m.id ? "selected" : ""}>${m.label || m.id}</option>`).join("");

    const extThemeOpts = this.getExtensionThemes()
      .map((t) => `<option value="${t.id}" ${cfg.theme === t.id ? "selected" : ""}>${t.label.replace(/</g, "&lt;")}</option>`)
      .join("");

    this.settingsEl.innerHTML =
      `<div class="ide-settings-card">` +
      `<div class="ide-settings-row"><strong>Tema</strong><select id="ideSetTheme" class="hub-sort-select">` +
      `<option value="localai-obsidian" ${cfg.theme === "localai-obsidian" ? "selected" : ""}>LocalAI Obsidian</option>` +
      `<option value="github-dark" ${cfg.theme === "github-dark" ? "selected" : ""}>GitHub Dark</option>` +
      `<option value="one-dark" ${cfg.theme === "one-dark" ? "selected" : ""}>One Dark Pro</option>` +
      `<option value="hc-black" ${cfg.theme === "hc-black" ? "selected" : ""}>High Contrast</option>` +
      `<option value="light-studio" ${cfg.theme === "light-studio" ? "selected" : ""}>Light Studio</option>` +
      extThemeOpts + `</select></div>` +
      `<div class="ide-settings-row"><strong>Font Boyutu</strong><input id="ideSetFont" type="number" min="10" max="24" value="${cfg.font_size || 13}" class="ide-input" style="max-width:74px" /></div>` +
      `<div class="ide-settings-row"><strong>Sekme (Tab) Boyutu</strong><select id="ideSetTab" class="hub-sort-select"><option value="2" ${cfg.tab_size === 2 ? "selected" : ""}>2</option><option value="4" ${cfg.tab_size !== 2 ? "selected" : ""}>4</option></select></div>` +
      `<div class="ide-settings-row"><label>Satır Kaydırma</label><input id="ideSetWrap" type="checkbox" ${cfg.word_wrap === "on" ? "checked" : ""} /></div>` +
      `<div class="ide-settings-row"><label>Mini Harita</label><input id="ideSetMini" type="checkbox" ${cfg.minimap !== false ? "checked" : ""} /></div>` +
      `<div class="ide-settings-row"><label>Otomatik Kaydet</label><input id="ideSetAutoSave" type="checkbox" ${cfg.auto_save !== false ? "checked" : ""} /></div>` +
      `</div>` +
      `<div class="ide-settings-card">` +
      `<strong>Akıllı Satır Tamamlama (FIM)</strong>` +
      `<div class="ide-settings-row"><label>Tab Hayalet Tamamlama</label><input id="ideSetFim" type="checkbox" ${cfg.fim_enabled ? "checked" : ""} /></div>` +
      `<div style="font-size:11px;color:#8c98b5">Ücretsiz API kotasını korumak için varsayılan kapalıdır. Yerel veya hızlı bir model seçin:</div>` +
      `<select id="ideSetFimModel" class="hub-sort-select" style="width:100%">${modelOpts}</select>` +
      `</div>` +
      `<div class="ide-settings-card"><strong>Dil Sunucuları (LSP)</strong>` +
      `<div style="font-size:11px;color:#8c98b5">JS/TS/JSON/HTML/CSS Monaco ile dahili çalışır. Ek diller için LSP sunucuları:</div>` +
      (lsp.servers || []).map((s) => (
        `<div class="ide-settings-row">` +
        `<div><strong style="font-size:11.5px">${s.label}</strong><div style="font-size:10.5px;color:#7e8aa6">${s.installed ? "Kurulu" : s.install_hint}</div></div>` +
        (s.installed
          ? `<span class="fit-badge fit-full_gpu">Hazır</span>`
          : (s.can_auto_install ? `<button type="button" class="mini-action" data-lspinst="${s.id}">Kur</button>` : `<span class="fit-badge fit-cpu_only">Manuel</span>`)) +
        `</div>`
      )).join("") +
      `</div>`;

    const push = (patch) => this.onConfigChange(patch);
    this.settingsEl.querySelector("#ideSetTheme").onchange = (e) => push({ theme: e.target.value });
    this.settingsEl.querySelector("#ideSetFont").onchange = (e) => push({ font_size: Number(e.target.value) });
    this.settingsEl.querySelector("#ideSetTab").onchange = (e) => push({ tab_size: Number(e.target.value) });
    this.settingsEl.querySelector("#ideSetWrap").onchange = (e) => push({ word_wrap: e.target.checked ? "on" : "off" });
    this.settingsEl.querySelector("#ideSetMini").onchange = (e) => push({ minimap: e.target.checked });
    this.settingsEl.querySelector("#ideSetAutoSave").onchange = (e) => push({ auto_save: e.target.checked });
    this.settingsEl.querySelector("#ideSetFim").onchange = (e) => push({ fim_enabled: e.target.checked });
    this.settingsEl.querySelector("#ideSetFimModel").onchange = (e) => push({ fim_model: e.target.value });
    this.settingsEl.querySelectorAll("[data-lspinst]").forEach((btn) => {
      btn.onclick = async () => {
        btn.disabled = true;
        btn.textContent = "Kuruluyor...";
        const r = await fetch("/api/ide/lsp/install", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: btn.dataset.lspinst }),
        }).then((x) => x.json());
        this.onNotify(r.ok ? "info" : "error", r.ok ? "LSP kuruldu!" : (r.error || r.output));
        this.loadSettingsAndLsp();
      };
    });
  }

  openPreview(url) {
    if (!this.previewWrapEl || !this.previewFrameEl) return;
    this.previewWrapEl.hidden = false;
    if (this.previewUrlInput) this.previewUrlInput.value = url;
    this.previewFrameEl.src = url;
  }

  closePreview() {
    if (this.previewWrapEl) this.previewWrapEl.hidden = true;
  }

  setPreviewViewport(widthPx) {
    if (!this.previewFrameEl) return;
    this.previewFrameEl.style.width = widthPx ? `${widthPx}px` : "100%";
  }
}
