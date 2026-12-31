// LocalAI Studio IDE — Full Git Source Control Panel

function escAttr(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export class IdeGitPanel {
  constructor(opts) {
    this.listEl = opts.listEl;
    this.historyEl = opts.historyEl;
    this.msgInput = opts.msgInput;
    this.branchSelect = opts.branchSelect;
    this.onStatusUpdated = opts.onStatusUpdated || (() => {});
    this.onOpenDiff = opts.onOpenDiff;
    this.onNotify = opts.onNotify || (() => {});
    this.lastStatus = null;
  }

  async refresh() {
    const [st, br, hist] = await Promise.all([
      fetch("/api/ide/git/status").then((r) => r.json()).catch(() => ({ ok: false })),
      fetch("/api/ide/git/branches").then((r) => r.json()).catch(() => ({ ok: false, branches: [] })),
      fetch("/api/ide/git/history?limit=25").then((r) => r.json()).catch(() => ({ ok: false, commits: [] })),
    ]);
    this.lastStatus = st;
    this.onStatusUpdated(st);

    if (this.branchSelect && br.ok) {
      this.branchSelect.innerHTML = (br.branches || [])
        .map((b) => `<option value="${escAttr(b.name)}" ${b.current ? "selected" : ""}>${escAttr(b.name)}</option>`)
        .join("");
    }
    if (!this.listEl) return;
    if (!st.is_repo) {
      this.listEl.innerHTML = `<div style="padding:10px;color:#7e8aa6;font-size:12px">Bu klasör bir Git deposu değil.</div>`;
      if (this.historyEl) this.historyEl.innerHTML = "";
      return;
    }

    let html = "";
    const section = (title, items, kind) => {
      if (!items.length) return;
      const bulk = kind === "staged"
        ? `<button class="ide-icon-btn" data-gact="unstage-all" title="Tümünü çıkar">−</button>`
        : `<button class="ide-icon-btn" data-gact="stage-all" title="Tümünü ekle">+</button>`;
      html += `<div class="ide-git-sec-hdr"><span>${title} (${items.length})</span>${bulk}</div>`;
      for (const it of items) {
        const safeRel = escAttr(it.rel);
        const safeName = escAttr(it.rel.replace(/\/+$/, "").split("/").pop() || it.rel);
        const btns = kind === "staged"
          ? `<button class="ide-icon-btn" data-gact="unstage" data-rel="${safeRel}" title="Unstage">−</button>`
          : `<button class="ide-icon-btn" data-gact="stage" data-rel="${safeRel}" title="Stage">+</button>` +
            `<button class="ide-icon-btn" data-gact="discard" data-untracked="${kind === "untracked" ? "1" : "0"}" data-rel="${safeRel}" title="Geri al">↩</button>`;
        html +=
          `<div class="ide-git-item" data-open-diff="${safeRel}" data-staged="${kind === "staged" ? "1" : "0"}">` +
          `<span class="ide-git-tag ide-git-${escAttr(it.status[0])}">${escAttr(it.status)}</span>` +
          `<span class="ide-git-item-name" title="${safeRel}">${safeName}</span>` +
          `<span class="ide-git-item-btns">${btns}</span></div>`;
      }
    };
    section("Hazır (Staged)", st.staged || [], "staged");
    section("Değişiklikler", st.unstaged || [], "unstaged");
    section("İzlenmeyen", st.untracked || [], "untracked");
    section("Çakışmalar", st.conflicts || [], "conflicts");
    if (!html) html = `<div style="padding:10px;color:#7e8aa6;font-size:12px">Çalışma ağacı temiz.</div>`;
    this.listEl.innerHTML = html;

    this.listEl.querySelectorAll("[data-open-diff]").forEach((row) => {
      row.onclick = async (e) => {
        if (e.target.closest("button")) return;
        const rel = row.dataset.openDiff;
        const staged = row.dataset.staged === "1";
        const d = await fetch(`/api/ide/git/diff?path=${encodeURIComponent(rel)}&staged=${staged ? "1" : "0"}`).then((r) => r.json());
        if (d.ok) this.onOpenDiff(rel, d.original, d.modified);
      };
    });
    this.listEl.querySelectorAll("button[data-gact]").forEach((btn) => {
      btn.onclick = async () => {
        const act = btn.dataset.gact;
        const rel = btn.dataset.rel || "";
        if (act === "stage" || act === "stage-all") {
          await fetch("/api/ide/git/stage", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: rel, all: act === "stage-all" }) });
        } else if (act === "unstage" || act === "unstage-all") {
          await fetch("/api/ide/git/unstage", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: rel, all: act === "unstage-all" }) });
        } else if (act === "discard") {
          if (!confirm(`'${rel}' değişiklikleri geri alınsın mı?`)) return;
          await fetch("/api/ide/git/discard", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: rel, untracked: btn.dataset.untracked === "1" }) });
        }
        this.refresh();
      };
    });

    if (this.historyEl && hist.ok) {
      this.historyEl.innerHTML = (hist.commits || [])
        .map((c) => `<div class="ide-git-commit-row" title="${escAttr(c.subject)}"><strong>${escAttr(c.subject)}</strong><span>${escAttr(c.short)} · ${escAttr(c.author)} · ${escAttr(c.date)}</span></div>`)
        .join("");
    }
  }

  async commit() {
    const msg = (this.msgInput?.value || "").trim();
    if (!msg) return this.onNotify("error", "Commit mesajı yazın veya AI ile üretin.");
    const stageAll = !(this.lastStatus?.staged?.length);
    const r = await fetch("/api/ide/git/commit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: msg, stage_all: stageAll }),
    }).then((x) => x.json());
    if (!r.ok) return this.onNotify("error", r.output || r.error || "Commit başarısız");
    if (this.msgInput) this.msgInput.value = "";
    this.onNotify("info", "Commit oluşturuldu.");
    this.refresh();
  }

  async generateAiCommitMsg() {
    if (this.msgInput) this.msgInput.placeholder = "AI diff analiz ediyor...";
    const r = await fetch("/api/ide/git/ai-commit-msg", { method: "POST" }).then((x) => x.json());
    if (!r.ok) {
      this.onNotify("error", r.error || "AI mesaj üretilemedi");
      return;
    }
    if (this.msgInput) this.msgInput.value = r.message || "";
  }

  async sync(action) {
    const r = await fetch("/api/ide/git/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action }),
    }).then((x) => x.json());
    this.onNotify(r.ok ? "info" : "error", r.output || r.error || action);
    this.refresh();
  }

  async switchBranch(name, create = false) {
    const r = await fetch("/api/ide/git/checkout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ branch: name, create }),
    }).then((x) => x.json());
    if (!r.ok) this.onNotify("error", r.output || r.error);
    this.refresh();
  }
}
