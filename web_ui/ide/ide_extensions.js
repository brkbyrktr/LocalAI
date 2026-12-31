// LocalAI Studio IDE — VS Code / Open VSX & .vsix Extensions Panel

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtDownloads(n) {
  const num = Number(n || 0);
  if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(1)}M`;
  if (num >= 1_000) return `${(num / 1_000).toFixed(1)}K`;
  return String(num);
}

export class IdeExtensionsPanel {
  constructor(opts) {
    this.rootEl = opts.rootEl;
    this.searchInput = opts.searchInput;
    this.listEl = opts.listEl;
    this.chipsEl = opts.chipsEl;
    this.vsixInput = opts.vsixInput;
    this.onContributionsChanged = opts.onContributionsChanged || (() => {});
    this.onNotify = opts.onNotify || (() => {});
    this.onBadgeCount = opts.onBadgeCount || (() => {});

    this.mode = "marketplace"; // "marketplace" | "installed"
    this.curated = [];
    this.installed = [];
    this._searchTimer = null;
    this._busyIds = new Set();
  }

  async init() {
    if (!this.listEl) return;
    await this.loadInstalled();
    await this.loadMarketplace("");
  }

  setMode(mode) {
    this.mode = mode === "installed" ? "installed" : "marketplace";
    this.rootEl?.querySelectorAll("[data-ext-tab]").forEach((b) => {
      b.classList.toggle("active", b.dataset.extTab === this.mode);
    });
    if (this.chipsEl) this.chipsEl.hidden = this.mode !== "marketplace";
    if (this.mode === "installed") {
      this.loadInstalled();
    } else {
      this.loadMarketplace(this.searchInput?.value || "");
    }
  }

  debouncedSearch(q) {
    if (this._searchTimer) clearTimeout(this._searchTimer);
    this._searchTimer = setTimeout(() => {
      if (this.mode !== "marketplace") this.setMode("marketplace");
      this.loadMarketplace(q);
    }, 320);
  }

  async loadInstalled() {
    const res = await fetch("/api/ide/extensions/installed").then((r) => r.json()).catch(() => ({ ok: false, extensions: [] }));
    this.installed = res.extensions || [];
    if (Array.isArray(res.curated) && res.curated.length) {
      this.curated = res.curated;
      this._renderChips();
    }
    this.onBadgeCount(this.installed.filter((x) => x.enabled !== false).length);
    if (this.mode === "installed") this._renderInstalled();
  }

  async loadMarketplace(query = "") {
    if (!this.listEl) return;
    this.listEl.innerHTML = `<div class="ide-ext-empty">Open VSX aranıyor…</div>`;
    const qs = new URLSearchParams({ q: String(query || "").trim(), size: "20" });
    const res = await fetch(`/api/ide/extensions/search?${qs.toString()}`).then((r) => r.json()).catch(() => ({ ok: false, error: "Ağ hatası" }));
    if (!res.ok) {
      this.listEl.innerHTML = `<div class="ide-ext-empty">${esc(res.error || "Open VSX yüklenemedi.")}<br/><small>Çevrimdışıysanız yukarıdan .vsix dosyası yükleyebilirsiniz.</small></div>`;
      return;
    }
    if (Array.isArray(res.curated) && res.curated.length) {
      this.curated = res.curated;
      this._renderChips();
    }
    this._renderMarketplace(res.extensions || []);
  }

  async uploadVsix(file) {
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    this.onNotify("info", `Kuruluyor: ${file.name}…`);
    const res = await fetch("/api/ide/extensions/install-vsix", { method: "POST", body: fd })
      .then((r) => r.json())
      .catch((err) => ({ ok: false, error: String(err) }));
    if (!res.ok) {
      this.onNotify("error", res.error || ".vsix kurulamadı.");
      return;
    }
    this.onNotify("info", `Kuruldu: ${res.extension?.display_name || file.name} v${res.extension?.version || ""}`);
    if (res.contributions) this.onContributionsChanged(res.contributions);
    await this.loadInstalled();
    this.setMode("installed");
  }

  _renderChips() {
    if (!this.chipsEl || !this.curated.length) return;
    this.chipsEl.innerHTML = this.curated
      .map((c) => `<button type="button" class="ide-ext-chip" data-ext-q="${esc(c.query)}">${esc(c.label)}</button>`)
      .join("");
    this.chipsEl.querySelectorAll("[data-ext-q]").forEach((btn) => {
      btn.onclick = () => {
        if (this.searchInput) this.searchInput.value = btn.dataset.extQ;
        this.loadMarketplace(btn.dataset.extQ);
      };
    });
  }

  _renderMarketplace(items) {
    if (!this.listEl) return;
    if (!items.length) {
      this.listEl.innerHTML = `<div class="ide-ext-empty">Eşleşen eklenti bulunamadı.</div>`;
      return;
    }
    this.listEl.innerHTML = items.map((it) => {
      const iconHtml = it.icon_url
        ? `<img class="ide-ext-ico" src="${esc(it.icon_url)}" alt="" loading="lazy" onerror="this.style.visibility='hidden'" />`
        : `<div class="ide-ext-ico ide-ext-ico-ph">◇</div>`;
      const verified = it.verified ? `<span class="ide-ext-ver" title="Doğrulanmış Yayıncı">✓</span>` : "";
      const busy = this._busyIds.has(it.id);
      const btn = it.installed
        ? `<button type="button" class="mini-action" data-ext-uninst="${esc(it.id)}">Kaldır</button>`
        : `<button type="button" class="primary-btn compact" data-ext-inst="${esc(it.id)}" data-ext-ns="${esc(it.namespace)}" data-ext-nm="${esc(it.name)}" ${busy || !it.has_download ? "disabled" : ""}>${busy ? "Kuruluyor…" : "Kur"}</button>`;
      return (
        `<div class="ide-ext-card">` +
        iconHtml +
        `<div class="ide-ext-meta">` +
        `<div class="ide-ext-title"><strong>${esc(it.display_name)}</strong> ${verified} <small>v${esc(it.version)}</small></div>` +
        `<div class="ide-ext-pub">${esc(it.namespace)} · ↓ ${fmtDownloads(it.download_count)}</div>` +
        `<div class="ide-ext-desc">${esc(it.description)}</div>` +
        `<div class="ide-ext-actions">${btn}</div>` +
        `</div></div>`
      );
    }).join("");

    this.listEl.querySelectorAll("[data-ext-inst]").forEach((btn) => {
      btn.onclick = async () => {
        const eid = btn.dataset.extInst;
        this._busyIds.add(eid);
        btn.disabled = true;
        btn.textContent = "Kuruluyor…";
        const res = await fetch("/api/ide/extensions/install", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ namespace: btn.dataset.extNs, name: btn.dataset.extNm }),
        }).then((r) => r.json()).catch((e) => ({ ok: false, error: String(e) }));
        this._busyIds.delete(eid);
        if (!res.ok) {
          this.onNotify("error", res.error || "Eklenti kurulamadı.");
          btn.disabled = false;
          btn.textContent = "Kur";
          return;
        }
        const sum = res.extension?.summary || {};
        const parts = [];
        if (sum.themes) parts.push(`${sum.themes} tema`);
        if (sum.snippets) parts.push(`${sum.snippets} snippet`);
        if (sum.languages) parts.push(`${sum.languages} dil`);
        const suffix = parts.length ? ` (${parts.join(", ")} etkinleşti)` : "";
        this.onNotify("info", `Kuruldu: ${res.extension?.display_name || eid}${suffix}`);
        if (res.contributions) this.onContributionsChanged(res.contributions);
        await this.loadInstalled();
        this.loadMarketplace(this.searchInput?.value || "");
      };
    });

    this.listEl.querySelectorAll("[data-ext-uninst]").forEach((btn) => {
      btn.onclick = async () => {
        await this._uninstall(btn.dataset.extUninst);
        this.loadMarketplace(this.searchInput?.value || "");
      };
    });
  }

  _renderInstalled() {
    if (!this.listEl) return;
    if (!this.installed.length) {
      this.listEl.innerHTML = `<div class="ide-ext-empty">Henüz kurulu eklenti yok.<br/><strong>Mağaza</strong> sekmesinden Open VSX eklentilerini arayabilir veya <code>.vsix</code> dosyası yükleyebilirsiniz.</div>`;
      return;
    }
    this.listEl.innerHTML = this.installed.map((it) => {
      const iconHtml = it.icon_url
        ? `<img class="ide-ext-ico" src="${esc(it.icon_url)}" alt="" loading="lazy" onerror="this.style.visibility='hidden'" />`
        : `<div class="ide-ext-ico ide-ext-ico-ph">◇</div>`;
      const sum = it.summary || {};
      const badges = [];
      if (sum.themes) badges.push(`<span class="ide-ext-badge theme">${sum.themes} Tema</span>`);
      if (sum.snippets) badges.push(`<span class="ide-ext-badge snip">${sum.snippets} Snippet</span>`);
      if (sum.languages) badges.push(`<span class="ide-ext-badge lang">${sum.languages} Dil</span>`);
      if (it.requires_js_host && !badges.length) {
        badges.push(`<span class="ide-ext-badge warn" title="VS Code JS extension host kodu güvenlik/uyumluluk nedeniyle Monaco içinde çalıştırılmaz.">JS Host gerekli</span>`);
      } else if (it.requires_js_host) {
        badges.push(`<span class="ide-ext-badge note" title="Tema, snippet ve dil tanımları aktiftir; JS host kodu çalıştırılmaz.">Bildirimsel mod</span>`);
      }
      const on = it.enabled !== false;
      return (
        `<div class="ide-ext-card${on ? "" : " is-disabled"}">` +
        iconHtml +
        `<div class="ide-ext-meta">` +
        `<div class="ide-ext-title"><strong>${esc(it.display_name || it.name)}</strong> <small>v${esc(it.version)}</small></div>` +
        `<div class="ide-ext-pub">${esc(it.namespace)} · ${esc(it.source || "local")}</div>` +
        `<div class="ide-ext-desc">${esc(it.description || "")}</div>` +
        `<div class="ide-ext-badges">${badges.join("")}</div>` +
        `<div class="ide-ext-actions">` +
        `<button type="button" class="mini-action" data-ext-tgl="${esc(it.id)}" data-ext-en="${on ? "0" : "1"}">${on ? "Devre Dışı" : "Etkinleştir"}</button>` +
        `<button type="button" class="mini-action" data-ext-del="${esc(it.id)}" style="color:#fda4af">Kaldır</button>` +
        `</div></div></div>`
      );
    }).join("");

    this.listEl.querySelectorAll("[data-ext-tgl]").forEach((btn) => {
      btn.onclick = async () => {
        const eid = btn.dataset.extTgl;
        const enabled = btn.dataset.extEn === "1";
        const res = await fetch(`/api/ide/extensions/${encodeURIComponent(eid)}/toggle`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ enabled }),
        }).then((r) => r.json()).catch(() => ({ ok: false }));
        if (res.ok) {
          this.installed = res.extensions || [];
          this.onBadgeCount(this.installed.filter((x) => x.enabled !== false).length);
          if (res.contributions) this.onContributionsChanged(res.contributions);
          this._renderInstalled();
        }
      };
    });

    this.listEl.querySelectorAll("[data-ext-del]").forEach((btn) => {
      btn.onclick = async () => {
        await this._uninstall(btn.dataset.extDel);
        this._renderInstalled();
      };
    });
  }

  async _uninstall(eid) {
    const res = await fetch(`/api/ide/extensions/${encodeURIComponent(eid)}`, { method: "DELETE" })
      .then((r) => r.json())
      .catch(() => ({ ok: false }));
    if (!res.ok) {
      this.onNotify("error", res.error || "Eklenti kaldırılamadı.");
      return;
    }
    this.onNotify("info", `Kaldırıldı: ${eid}`);
    this.installed = res.extensions || [];
    this.onBadgeCount(this.installed.filter((x) => x.enabled !== false).length);
    if (res.contributions) this.onContributionsChanged(res.contributions);
  }
}
