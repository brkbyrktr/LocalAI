// LocalAI Studio IDE — Lazy File Explorer, Drag/Drop CRUD, Outline & Global Search/Replace

const FILE_ICONS = {
  ".py": ["py", "#7dd3fc"], ".js": ["JS", "#fbbf24"], ".mjs": ["JS", "#fbbf24"],
  ".ts": ["TS", "#60a5fa"], ".tsx": ["TX", "#38bdf8"], ".jsx": ["JX", "#67e8f9"],
  ".json": ["{}", "#fde68a"], ".html": ["<>", "#fb923c"], ".css": ["#", "#a78bfa"],
  ".md": ["MD", "#cbd5e1"], ".rs": ["RS", "#f97316"], ".go": ["GO", "#22d3ee"],
  ".sh": ["$_", "#4ade80"], ".ps1": [">_", "#60a5fa"], ".yml": ["YL", "#fda4af"],
  ".yaml": ["YL", "#fda4af"], ".sql": ["SQ", "#93c5fd"], ".toml": ["TM", "#cbd5e1"],
};

function iconFor(entry) {
  if (entry.is_dir) return ["▸", "#94a3b8"];
  return FILE_ICONS[entry.ext] || ["·", "#64748b"];
}

export class IdeExplorer {
  constructor(opts) {
    this.treeEl = opts.treeEl;
    this.outlineEl = opts.outlineEl;
    this.searchEl = opts.searchEl;
    this.onOpenFile = opts.onOpenFile;
    this.onShowCtxMenu = opts.onShowCtxMenu;
    this.onSendToAi = opts.onSendToAi;
    this.onNotify = opts.onNotify || (() => {});
    this.getShowIgnored = opts.getShowIgnored || (() => false);

    this.expanded = new Set([""]);
    this.childrenCache = new Map();
    this.gitMap = new Map();
    this.selectedRel = "";
    this.dragSrcRel = "";
  }

  setGitStatus(status) {
    this.gitMap.clear();
    if (!status?.is_repo) return;
    for (const x of status.staged || []) this.gitMap.set(x.rel, x.status);
    for (const x of status.unstaged || []) this.gitMap.set(x.rel, x.status);
    for (const x of status.untracked || []) this.gitMap.set(x.rel, "U");
    this.renderTree();
  }

  async refresh(rel = null) {
    if (rel === null) {
      this.childrenCache.clear();
      await this._loadDir("");
      for (const dir of [...this.expanded]) {
        if (dir) await this._loadDir(dir);
      }
    } else {
      await this._loadDir(rel);
    }
    this.renderTree();
  }

  async _loadDir(rel) {
    const ign = this.getShowIgnored() ? "1" : "0";
    const res = await fetch(`/api/ide/tree?path=${encodeURIComponent(rel)}&show_ignored=${ign}`).then((r) => r.json());
    if (res.ok) this.childrenCache.set(rel, res.entries || []);
  }

  renderTree() {
    if (!this.treeEl) return;
    const frag = document.createDocumentFragment();
    const renderLevel = (rel, depth) => {
      const items = this.childrenCache.get(rel) || [];
      for (const it of items) {
        const row = document.createElement("div");
        const isExp = it.is_dir && this.expanded.has(it.rel);
        const [ico, col] = iconFor(it);
        const gitSt = this.gitMap.get(it.rel) || "";
        row.className = `ide-tree-row${it.rel === this.selectedRel ? " selected" : ""}${it.ignored ? " is-ignored" : ""}`;
        row.style.paddingLeft = `${8 + depth * 14}px`;
        row.draggable = true;
        row.dataset.rel = it.rel;
        row.dataset.dir = it.is_dir ? "1" : "0";
        row.innerHTML =
          `<span class="ide-tree-chev">${it.is_dir ? (isExp ? "▾" : "▸") : ""}</span>` +
          `<span class="ide-tree-ico" style="color:${col}">${it.is_dir ? "▤" : ico}</span>` +
          `<span class="ide-tree-name">${it.name.replace(/</g, "&lt;")}</span>` +
          (gitSt ? `<span class="ide-git-tag ide-git-${gitSt}">${gitSt}</span>` : "");

        row.onclick = async () => {
          this.selectedRel = it.rel;
          if (it.is_dir) {
            if (this.expanded.has(it.rel)) this.expanded.delete(it.rel);
            else {
              this.expanded.add(it.rel);
              if (!this.childrenCache.has(it.rel)) await this._loadDir(it.rel);
            }
            this.renderTree();
          } else {
            this.renderTree();
            this.onOpenFile(it.rel);
          }
        };
        row.oncontextmenu = (e) => {
          e.preventDefault();
          this.selectedRel = it.rel;
          this.renderTree();
          this._openCtx(e.clientX, e.clientY, it);
        };
        row.ondragstart = () => { this.dragSrcRel = it.rel; };
        if (it.is_dir) {
          row.ondragover = (e) => { e.preventDefault(); row.classList.add("drop-target"); };
          row.ondragleave = () => row.classList.remove("drop-target");
          row.ondrop = async (e) => {
            e.preventDefault();
            row.classList.remove("drop-target");
            if (!this.dragSrcRel || this.dragSrcRel === it.rel) return;
            await fetch("/api/ide/move", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ src: this.dragSrcRel, dst_dir: it.rel }),
            });
            this.dragSrcRel = "";
            this.refresh();
          };
        }
        frag.appendChild(row);
        if (isExp) renderLevel(it.rel, depth + 1);
      }
    };
    renderLevel("", 0);
    this.treeEl.innerHTML = "";
    this.treeEl.appendChild(frag);
  }

  _baseDirForCreate() {
    if (!this.selectedRel) return "";
    const items = [...this.childrenCache.values()].flat();
    const found = items.find((x) => x.rel === this.selectedRel);
    if (found?.is_dir) return found.rel;
    const idx = this.selectedRel.lastIndexOf("/");
    return idx >= 0 ? this.selectedRel.slice(0, idx) : "";
  }

  async promptCreate(isDir = false, baseOverride = null) {
    const base = baseOverride !== null ? baseOverride : this._baseDirForCreate();
    const name = prompt(isDir ? "Yeni klasör adı:" : "Yeni dosya adı (örn. utils.py):");
    if (!name?.trim()) return;
    const target = base ? `${base}/${name.trim()}` : name.trim();
    const res = await fetch("/api/ide/entry", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: target, is_dir: isDir }),
    }).then((r) => r.json());
    if (!res.ok) return this.onNotify("error", res.error || "Oluşturulamadı");
    if (base) this.expanded.add(base);
    await this.refresh();
    if (!isDir) this.onOpenFile(res.rel);
  }

  _openCtx(x, y, item) {
    const parent = item.is_dir ? item.rel : (item.rel.includes("/") ? item.rel.slice(0, item.rel.lastIndexOf("/")) : "");
    this.onShowCtxMenu(x, y, [
      { label: "Yeni Dosya", action: () => this.promptCreate(false, parent) },
      { label: "Yeni Klasör", action: () => this.promptCreate(true, parent) },
      { sep: true },
      { label: "Sohbete Ekle (@file)", action: () => this.onSendToAi(`@${item.is_dir ? "folder" : "file"}:${item.rel} `) },
      { label: "Yolu Kopyala", action: () => { navigator.clipboard?.writeText(item.rel).catch(() => {}); this.onNotify("info", `Kopyalandı: ${item.rel}`); } },
      { label: "Dosya Gezgininde Göster", action: () => fetch("/api/ide/reveal", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: item.rel }) }) },
      { sep: true },
      {
        label: "Yeniden Adlandır",
        action: async () => {
          const nn = prompt("Yeni ad:", item.name);
          if (!nn || nn === item.name) return;
          const r = await fetch("/api/ide/rename", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: item.rel, new_name: nn }) }).then((x) => x.json());
          if (!r.ok) this.onNotify("error", r.error);
          this.refresh();
        },
      },
      {
        label: "Çoğalt (Duplicate)",
        action: async () => {
          await fetch("/api/ide/duplicate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: item.rel }) });
          this.refresh();
        },
      },
      {
        label: "Sil",
        danger: true,
        action: async () => {
          if (!confirm(`'${item.name}' kalıcı olarak silinsin mi?`)) return;
          const r = await fetch(`/api/ide/entry?path=${encodeURIComponent(item.rel)}`, { method: "DELETE" }).then((x) => x.json());
          if (!r.ok) this.onNotify("error", r.error);
          this.refresh();
        },
      },
    ]);
  }

  async loadOutline(rel) {
    if (!this.outlineEl) return;
    if (!rel) {
      this.outlineEl.innerHTML = `<div style="opacity:.6">Açık dosya yok.</div>`;
      return;
    }
    const res = await fetch(`/api/ide/outline?path=${encodeURIComponent(rel)}`).then((r) => r.json());
    if (!res.ok) {
      this.outlineEl.textContent = res.error || "Sembol alınamadı";
      return;
    }
    const lines = String(res.outline || "").split("\n").slice(1);
    if (!lines.length) {
      this.outlineEl.textContent = "Sembol bulunamadı.";
      return;
    }
    this.outlineEl.innerHTML = "";
    for (const ln of lines) {
      const m = ln.match(/\[L(\d+)/);
      const div = document.createElement("div");
      div.className = "ide-outline-item";
      div.textContent = ln;
      div.title = ln;
      if (m) div.onclick = () => this.onOpenFile(rel, Number(m[1]), 1);
      this.outlineEl.appendChild(div);
    }
  }

  async runSearch({ q, repl = "", regex = false, cs = false, whole = false, inc = "", exc = "", doReplace = false }) {
    if (!this.searchEl) return;
    if (doReplace) {
      if (!confirm(`'${q}' eşleşmelerinin tümü '${repl}' ile değiştirilsin mi?`)) return;
      const r = await fetch("/api/ide/replace", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: q, replacement: repl, regex, case: cs, whole, include: inc, exclude: exc }),
      }).then((x) => x.json());
      if (!r.ok) return this.onNotify("error", r.error || "Değiştirilemedi");
      this.onNotify("info", `${r.replacements} değişiklik (${r.files_changed.length} dosya) uygulandı.`);
    }
    const qs = new URLSearchParams({ q, regex: regex ? "1" : "0", case: cs ? "1" : "0", whole: whole ? "1" : "0", include: inc, exclude: exc });
    const res = await fetch(`/api/ide/search?${qs.toString()}`).then((r) => r.json());
    if (!res.ok) {
      this.searchEl.innerHTML = `<div style="color:#fb7185;padding:8px">${res.error}</div>`;
      return;
    }
    if (!res.results?.length) {
      this.searchEl.innerHTML = `<div style="color:#7e8aa6;padding:8px">Eşleşme bulunamadı.</div>`;
      return;
    }
    this.searchEl.innerHTML = `<div style="font-size:11px;color:#8c98b5;padding:0 4px">${res.total} eşleşme (${res.engine})</div>`;
    for (const grp of res.results) {
      const fh = document.createElement("div");
      fh.className = "ide-sr-file";
      fh.textContent = `${grp.rel} (${grp.matches.length})`;
      this.searchEl.appendChild(fh);
      for (const hit of grp.matches) {
        const el = document.createElement("div");
        el.className = "ide-sr-hit";
        el.textContent = `${hit.line}: ${hit.text.trim()}`;
        el.onclick = () => this.onOpenFile(grp.rel, hit.line, hit.col);
        this.searchEl.appendChild(el);
      }
    }
  }
}
