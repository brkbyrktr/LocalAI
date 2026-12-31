// LocalAI Studio IDE — Unified Command Palette (Ctrl+Shift+P), Quick Open (Ctrl+P), Symbols (@), Line (:)

export class IdePalette {
  constructor(opts) {
    this.getCommands = opts.getCommands || (() => []);
    this.onOpenFile = opts.onOpenFile;
    this.getActiveRel = opts.getActiveRel || (() => "");
    this.overlayEl = null;
    this.inputEl = null;
    this.listEl = null;
    this.filesCache = [];
    this.items = [];
    this.activeIdx = 0;
  }

  _ensureDom() {
    if (this.overlayEl) return;
    const ov = document.createElement("div");
    ov.className = "ide-palette-overlay";
    ov.hidden = true;
    ov.innerHTML =
      `<div class="ide-palette-box">` +
      `<input type="text" class="ide-palette-input" placeholder="Dosya ara (Ctrl+P), > komut, @ sembol, : satır..." />` +
      `<div class="ide-palette-list"></div></div>`;
    document.body.appendChild(ov);
    this.overlayEl = ov;
    this.inputEl = ov.querySelector("input");
    this.listEl = ov.querySelector(".ide-palette-list");

    ov.onclick = (e) => { if (e.target === ov) this.close(); };
    this.inputEl.oninput = () => this._refresh();
    this.inputEl.onkeydown = (e) => {
      if (e.key === "Escape") return this.close();
      if (e.key === "ArrowDown") { e.preventDefault(); this.activeIdx = Math.min(this.items.length - 1, this.activeIdx + 1); this._render(); }
      if (e.key === "ArrowUp") { e.preventDefault(); this.activeIdx = Math.max(0, this.activeIdx - 1); this._render(); }
      if (e.key === "Enter" && this.items[this.activeIdx]) {
        e.preventDefault();
        const chosen = this.items[this.activeIdx];
        this.close();
        chosen.run();
      }
    };
  }

  async open(initial = "") {
    this._ensureDom();
    this.overlayEl.hidden = false;
    this.inputEl.value = initial;
    this.inputEl.focus();
    if (!initial.startsWith(">") && !initial.startsWith(":")) {
      fetch("/api/ide/files-index").then((r) => r.json()).then((d) => {
        if (d.ok) { this.filesCache = d.files || []; this._refresh(); }
      }).catch(() => {});
    }
    this._refresh();
  }

  close() {
    if (this.overlayEl) this.overlayEl.hidden = true;
  }

  async _refresh() {
    const raw = (this.inputEl?.value || "").trim();
    this.activeIdx = 0;

    if (raw.startsWith(">")) {
      const q = raw.slice(1).trim().toLowerCase();
      this.items = this.getCommands()
        .filter((c) => !q || `${c.label} ${c.hint || ""}`.toLowerCase().includes(q))
        .map((c) => ({ title: c.label, hint: c.hint || "", run: c.run }));
      return this._render();
    }

    if (raw.startsWith(":")) {
      const ln = Number(raw.slice(1).trim());
      const rel = this.getActiveRel();
      this.items = (rel && Number.isFinite(ln) && ln > 0)
        ? [{ title: `Satır ${ln}'e git`, hint: rel, run: () => this.onOpenFile(rel, ln, 1) }]
        : [{ title: "Geçerli bir satır numarası girin (örn. :120)", hint: "", run: () => {} }];
      return this._render();
    }

    if (raw.startsWith("@")) {
      const rel = this.getActiveRel();
      if (!rel) { this.items = [{ title: "Açık dosya yok", hint: "", run: () => {} }]; return this._render(); }
      const q = raw.slice(1).trim().toLowerCase();
      const res = await fetch(`/api/ide/outline?path=${encodeURIComponent(rel)}`).then((r) => r.json()).catch(() => ({ ok: false }));
      const lines = String(res.outline || "").split("\n").slice(1);
      this.items = lines
        .filter((l) => !q || l.toLowerCase().includes(q))
        .slice(0, 60)
        .map((l) => {
          const m = l.match(/\[L(\d+)/);
          const ln = m ? Number(m[1]) : 1;
          return { title: l.trim(), hint: `L${ln}`, run: () => this.onOpenFile(rel, ln, 1) };
        });
      return this._render();
    }

    const q = raw.toLowerCase();
    const matches = this.filesCache.filter((f) => {
      if (!q) return true;
      return f.rel.toLowerCase().includes(q) || f.name.toLowerCase().includes(q);
    });
    matches.sort((a, b) => {
      const an = a.name.toLowerCase().startsWith(q) ? 0 : 1;
      const bn = b.name.toLowerCase().startsWith(q) ? 0 : 1;
      return an - bn || a.rel.length - b.rel.length;
    });
    this.items = matches.slice(0, 60).map((f) => ({
      title: f.name,
      hint: f.rel,
      run: () => this.onOpenFile(f.rel),
    }));
    this._render();
  }

  _render() {
    if (!this.listEl) return;
    if (!this.items.length) {
      this.listEl.innerHTML = `<div style="padding:12px;color:#7e8aa6;font-size:12px">Sonuç yok.</div>`;
      return;
    }
    this.listEl.innerHTML = this.items
      .map((it, i) => `<div class="ide-palette-row${i === this.activeIdx ? " active" : ""}" data-pi="${i}"><span>${it.title.replace(/</g, "&lt;")}</span><small>${(it.hint || "").replace(/</g, "&lt;")}</small></div>`)
      .join("");
    this.listEl.querySelectorAll("[data-pi]").forEach((row) => {
      row.onclick = () => {
        const it = this.items[Number(row.dataset.pi)];
        this.close();
        it?.run();
      };
    });
  }
}
