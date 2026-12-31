/* LocalAI Studio — Minimalist Chronological Glass Controller */

const SVG = {
  folder: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/></svg>`,
  file: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></svg>`,
  globe: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15 15 0 0 1 0 20M12 2a15 15 0 0 0 0 20"/></svg>`,
  chevron: `<svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M9 18l6-6-6-6"/></svg>`,
  brand: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9L12 3z"/><circle cx="12" cy="12" r="2.5" fill="currentColor" stroke="none"/></svg>`,
  terminal: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><polyline points="4 17 10 11 4 5"/><line x1="12" y1="19" x2="20" y2="19"/></svg>`,
  edit: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>`,
  search: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.3-4.3"/></svg>`,
  layers: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>`,
  camera: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/></svg>`,
  plug: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M12 22v-5M9 8V2M15 8V2M18 8v4a6 6 0 0 1-12 0V8h12z"/></svg>`,
  checkCircle: `<svg viewBox="0 0 24 24" fill="none" stroke="#4ade80" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M8.5 12.5l2.3 2.3 4.7-4.8"/></svg>`,
  pendingCircle: `<svg viewBox="0 0 24 24" fill="none" stroke="#8590a8" stroke-width="1.7"><circle cx="12" cy="12" r="8"/></svg>`,
  pausedCircle: `<svg viewBox="0 0 24 24" fill="none" stroke="#fbbf24" stroke-width="1.8"><circle cx="12" cy="12" r="8"/><path d="M10 9v6M14 9v6"/></svg>`,
  activeCircle: `<svg viewBox="0 0 24 24" fill="none" stroke="#7b96ff" stroke-width="2"><circle cx="12" cy="12" r="8" stroke-dasharray="28 14"/></svg>`,
  errorCircle: `<svg viewBox="0 0 24 24" fill="none" stroke="#fb7185" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M15 9l-6 6M9 9l6 6"/></svg>`,
  trash: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/></svg>`,
  chat: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>`,
  refresh: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>`,
  sendArrow: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M12 19V5M5 12l7-7 7 7"/></svg>`,
  queueAdd: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M4 6h11M4 12h11M4 18h7"/><path d="M18 14v6M15 17h6"/></svg>`,
  xClose: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 6L6 18M6 6l12 12"/></svg>`,
  copy: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>`,
  undo: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M3 7v6h6"/><path d="M21 17a9 9 0 0 0-9-9 9 9 0 0 0-6 2.3L3 13"/></svg>`,
};

const state = {
  ws: null,
  connected: false,
  bootId: "",
  serverState: null,
  conversationId: "",
  running: false,
  passive: false,
  telemetryTimerId: null,
  queuedPrompts: [],
  attachments: [],
  fileAttachments: [],
  activeTurn: null,
  subagentRefs: new Map(),
  confirmId: null,
  pendingDeleteConvId: null,
  pendingEditTurn: null,
  fsCurrentPath: "",
  fsSelectedFile: "",
  inspectorTab: null,
  historyRestored: false,
  liveTimerId: null,
  liveStartTs: 0,
  liveThinkRaw: "",
  liveThinkVisible: true,
  liveSubagents: new Map(), // role -> { action, done, elapsed }
  mcpTab: "servers",
  mcpTransport: "stdio",
  mcpFilterServer: "",
  lightboxSrc: "",
};

const $ = (id) => document.getElementById(id);

function escHtml(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

async function copyPlainText(text, btnEl = null, labelSpan = null, origText = "Kopyala") {
  const val = String(text || "");
  if (!val) return;
  let ok = false;
  if (navigator.clipboard && navigator.clipboard.writeText) {
    try {
      await navigator.clipboard.writeText(val);
      ok = true;
    } catch {
      ok = false;
    }
  }
  if (!ok) {
    const ta = document.createElement("textarea");
    ta.value = val;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    ta.remove();
  }
  if (ok && btnEl) {
    const target = labelSpan || btnEl;
    const prev = target.textContent;
    target.textContent = "Kopyalandı";
    btnEl.classList.add("copied");
    setTimeout(() => {
      target.textContent = origText || prev;
      btnEl.classList.remove("copied");
    }, 1400);
  }
}

function renderMarkdown(md) {
  const src = String(md || "").replace(/\r\n/g, "\n");
  const codeBlocks = [];
  const tokenized = src.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const idx = codeBlocks.length;
    codeBlocks.push({ lang: lang || "text", code });
    return `\u0000CODEBLOCK_${idx}\u0000`;
  });

  const lines = tokenized.split("\n");
  const out = [];
  let inList = null;

  const closeList = () => {
    if (inList) {
      out.push(`</${inList}>`);
      inList = null;
    }
  };

  const inlineFmt = (txt) => {
    let h = escHtml(txt);
    h = h.replace(/`([^`]+)`/g, "<code>$1</code>");
    h = h.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    h = h.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    h = h.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    return h;
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();

    if (trimmed.startsWith("\u0000CODEBLOCK_") && trimmed.endsWith("\u0000")) {
      closeList();
      const idx = Number(trimmed.slice(11, -1));
      const blk = codeBlocks[idx];
      out.push(
        `<div class="code-card">` +
        `<div class="code-card-top"><span>${escHtml(blk.lang)}</span>` +
        `<button class="mini-action copy-code-btn" type="button">Kopyala</button></div>` +
        `<pre><code>${escHtml(blk.code)}</code></pre></div>`
      );
      continue;
    }

    if (/^\|.*\|$/.test(trimmed) && i + 1 < lines.length && /^\|[\s:|-]+\|$/.test(lines[i + 1].trim())) {
      closeList();
      const parseRow = (r) => r.trim().slice(1, -1).split("|").map((c) => c.trim());
      const headers = parseRow(trimmed);
      i += 2;
      const rows = [];
      while (i < lines.length && /^\|.*\|$/.test(lines[i].trim())) {
        rows.push(parseRow(lines[i]));
        i++;
      }
      i--;
      out.push(
        `<table><thead><tr>${headers.map((h) => `<th>${inlineFmt(h)}</th>`).join("")}</tr></thead>` +
        `<tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${inlineFmt(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`
      );
      continue;
    }

    const hMatch = trimmed.match(/^(#{1,3})\s+(.+)$/);
    if (hMatch) {
      closeList();
      out.push(`<h${hMatch[1].length}>${inlineFmt(hMatch[2])}</h${hMatch[1].length}>`);
      continue;
    }

    const ulMatch = trimmed.match(/^[-*]\s+(.+)$/);
    if (ulMatch) {
      if (inList !== "ul") {
        closeList();
        inList = "ul";
        out.push("<ul>");
      }
      out.push(`<li>${inlineFmt(ulMatch[1])}</li>`);
      continue;
    }

    const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
    if (olMatch) {
      if (inList !== "ol") {
        closeList();
        inList = "ol";
        out.push("<ol>");
      }
      out.push(`<li>${inlineFmt(olMatch[1])}</li>`);
      continue;
    }

    closeList();
    if (!trimmed) out.push("");
    else out.push(`<p>${inlineFmt(line)}</p>`);
  }
  closeList();
  return out.join("\n");
}

function wireCopyButtons(container) {
  container.querySelectorAll(".copy-code-btn").forEach((btn) => {
    btn.onclick = async () => {
      const pre = btn.closest(".code-card")?.querySelector("pre");
      if (!pre) return;
      await navigator.clipboard.writeText(pre.textContent || "");
      btn.textContent = "Kopyalandı";
      setTimeout(() => (btn.textContent = "Kopyala"), 1400);
    };
  });
}

function isToolErrorText(res) {
  const s = String(res || "").trim();
  return (
    s.startsWith("Hata:") ||
    s.startsWith("Araç hatası:") ||
    s.startsWith("ERİŞİM ENGELLENDİ:") ||
    s.startsWith("Kullanıcı değişikliği reddetti") ||
    s.startsWith("Kullanıcı yazmayı reddetti") ||
    s.startsWith("Kullanıcı komutu reddetti")
  );
}

function addImageAttachmentFromUrl(src) {
  const clean = String(src || "").trim();
  if (!clean) return;
  let storeVal = clean;
  if (clean.startsWith(location.origin + "/api/media/")) {
    storeVal = clean.slice(location.origin.length);
  }
  if (!state.attachments.includes(storeVal)) {
    if (state.attachments.length >= 6) {
      appendNotice("warn", "En fazla 6 referans görsel ekleyebilirsiniz.");
      return;
    }
    state.attachments.push(storeVal);
    renderAttachments();
  }
  const input = $("promptInput");
  if (input) {
    input.focus();
    if (!input.value.trim()) {
      input.placeholder = "Referans görseli nasıl düzenleyelim? (Örn: Arka planı gece stüdyosuna çevir...)";
    }
  }
}

function formatToolLabel(name, args) {
  const a = args || {};
  const baseName = (p) => String(p || "").split(/[/\\]/).filter(Boolean).pop() || String(p || "");
  switch (name) {
    case "read_file":
      return { icon: SVG.file, title: "Okunuyor", doneTitle: "Okundu", failTitle: "Dosya okunamadı", detail: baseName(a.path) + (a.start_line ? `:${a.start_line}` : "") };
    case "edit_file":
      return { icon: SVG.edit, title: "Düzenleniyor", doneTitle: "Düzenlendi", failTitle: "Düzenlenemedi", detail: baseName(a.path) };
    case "write_file":
      return { icon: SVG.edit, title: a.append ? "Ekleniyor" : "Yazılıyor", doneTitle: a.append ? "Dosyaya eklendi" : "Yazıldı", failTitle: "Dosya yazılamadı", detail: baseName(a.path) };
    case "delete_file":
      return { icon: SVG.trash, title: "Siliniyor", doneTitle: "Silindi", failTitle: "Dosya silinemedi", detail: baseName(a.path) };
    case "list_files":
      return { icon: SVG.folder, title: "Listeleniyor", doneTitle: "Listelendi", failTitle: "Listelenemedi", detail: a.subpath || "." };
    case "find_files":
      return { icon: SVG.search, title: "Aranıyor", doneTitle: "Dosya arandı", failTitle: "Arama başarısız", detail: a.pattern || "*" };
    case "search_text":
      return { icon: SVG.search, title: "Kodda aranıyor", doneTitle: "Kodda arandı", failTitle: "Arama başarısız", detail: a.query || "" };
    case "run_command":
      return {
        icon: SVG.terminal,
        title: a.background ? "Arka plan komutu başlatılıyor" : "Komut çalışıyor",
        doneTitle: "Komut tamam",
        failTitle: "Komut başarısız",
        detail: String(a.command || "").slice(0, 70),
      };
    case "run_python":
      return {
        icon: SVG.terminal,
        title: "Geçici Python çalışıyor",
        doneTitle: "Python tamam (temizlendi)",
        failTitle: "Python başarısız",
        detail: String(a.code || "").split("\n")[0].slice(0, 70),
      };
    case "stop_background":
      return { icon: SVG.terminal, title: "Arka plan durduruluyor", doneTitle: "Süreç durduruldu", failTitle: "Süreç durdurulamadı", detail: a.pid ? `PID ${a.pid}` : "tümü" };
    case "capture_screen":
      return { icon: SVG.camera, title: "Ekran yakalanıyor", doneTitle: "Ekran yakalandı", failTitle: "Ekran yakalanamadı", detail: a.source || "auto" };
    case "inspect_image":
      return { icon: SVG.camera, title: "Görsel inceleniyor", doneTitle: "Görsel incelendi", failTitle: "Görsel incelenemedi", detail: baseName(a.path) };
    case "generate_image":
      return { icon: SVG.camera, title: "Görsel çiziliyor (ComfyUI)", doneTitle: "Görsel üretildi", failTitle: "Görsel üretilemedi", detail: String(a.prompt || "").slice(0, 70) };
    case "spawn_subagents":
      return { icon: SVG.layers, title: "Alt ajanlar çalışıyor", doneTitle: "Alt ajanlar tamam", failTitle: "Alt ajan hatası", detail: `${(a.tasks || []).length} paralel görev` };
    case "continue_subagents":
      return { icon: SVG.layers, title: "Alt ajanlara devam görevi", doneTitle: "Alt ajan devamı tamam", failTitle: "Alt ajan devam hatası", detail: `${(a.followups || []).length} sıcak ajan` };
    case "update_plan":
      return { icon: SVG.checkCircle, title: "Plan güncelleniyor", doneTitle: "Plan güncellendi", failTitle: "Plan güncellenemedi", detail: `${(a.steps || []).length} adım` };
    case "submit_plan":
      return { icon: SVG.checkCircle, title: "Uygulama planı hazırlanıyor", doneTitle: "Uygulama planı sunuldu", failTitle: "Plan sunulamadı", detail: a.title || "" };
    case "web_search":
      return { icon: SVG.globe, title: "Web'de aranıyor", doneTitle: "Web araması", failTitle: "Web araması başarısız", detail: a.query || "" };
    case "web_fetch":
      return { icon: SVG.globe, title: "Sayfa okunuyor", doneTitle: "Sayfa okundu", failTitle: "Sayfa okunamadı", detail: a.url || "" };
    case "web_browser": {
      const bm = { open: "Tarayıcı açılıyor", search: "Tarayıcıda aranıyor", click: "Sayfada tıklanıyor", type: "Forma yazılıyor", scroll: "Sayfa kaydırılıyor", snapshot: "Tarayıcı ekranı alınıyor", eval_js: "Sayfa inceleniyor", back: "Geri gidiliyor", close: "Tarayıcı kapatılıyor" };
      return { icon: SVG.globe, title: bm[a.action] || "Tarayıcı kontrol ediliyor", doneTitle: "Tarayıcı sayfası incelendi", failTitle: "Tarayıcı hatası", detail: a.url || a.query || a.selector || a.text || a.action || "" };
    }
    case "mcp_call":
      return { icon: SVG.plug, title: `MCP · ${a.server || ""}`, doneTitle: `MCP · ${a.server || ""}`, failTitle: `MCP hatası · ${a.server || ""}`, detail: a.tool || "" };
    case "mcp_search_tools":
      return { icon: SVG.plug, title: "MCP aranıyor", doneTitle: "MCP araçları arandı", failTitle: "MCP arama hatası", detail: a.query || a.server || "tümü" };
    case "self_prepare_staging":
      return { icon: SVG.layers, title: "Staging sandbox hazırlanıyor", doneTitle: "Staging kopyası hazır", failTitle: "Staging hazırlanamadı", detail: a.reset ? "sıfırdan kopyalandı" : ".self_dev/staging" };
    case "self_test_sandbox":
      return { icon: SVG.camera, title: "Sandbox test & önizleme çalışıyor", doneTitle: "Sandbox testi geçti (1440 & 390)", failTitle: "Sandbox testi başarısız", detail: "py_compile · node · Playwright" };
    case "self_promote_update":
      return { icon: SVG.refresh, title: "Canlıya Blue/Green geçiş yapılıyor", doneTitle: "Yeni sürüm canlıya alındı", failTitle: "Canlıya alma başarısız", detail: a.summary || "" };
    case "self_rollback_update":
      return { icon: SVG.undo, title: "Önceki yedeğe dönülüyor", doneTitle: "Önceki sürüme geri dönüldü", failTitle: "Geri alma başarısız", detail: a.snapshot_id || "son snapshot" };
    default:
      return { icon: SVG.terminal, title: name, doneTitle: name, failTitle: `${name} başarısız`, detail: JSON.stringify(a).slice(0, 70) };
  }
}

async function postJson(url, body = {}) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || data.info || `İstek başarısız (HTTP ${res.status}).`);
  return data;
}

function connectWs() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(`${proto}//${location.host}/ws/agent`);
  state.ws = ws;

  ws.onopen = () => {
    state.connected = true;
    $("wsDot").style.background = "var(--mint)";
  };

  ws.onclose = () => {
    state.connected = false;
    $("wsDot").style.background = "var(--rose)";
    setTimeout(connectWs, 1600);
  };

  ws.onmessage = (ev) => {
    try {
      handleEvent(JSON.parse(ev.data));
    } catch (e) {
      console.error("WS parse error", e);
    }
  };
}

function hideHero() {
  const hero = $("heroEmpty");
  if (hero) hero.hidden = true;
}

function scrollFeed(force = false) {
  const sc = $("feedScroll");
  const distFromBottom = sc.scrollHeight - sc.scrollTop - sc.clientHeight;
  if (force || distFromBottom < 140) {
    sc.scrollTop = sc.scrollHeight;
  }
}

/* Bottom Live Activity Dock Helpers */
function startLiveDock(stepLabel = "Başlatılıyor", actionText = "Hazırlanıyor...") {
  $("liveDock").hidden = false;
  $("liveDockStep").textContent = stepLabel;
  $("liveDockAction").textContent = actionText;
  if (!state.liveTimerId) {
    state.liveStartTs = performance.now();
    $("liveDockTimer").textContent = "0.0s";
    state.liveTimerId = setInterval(() => {
      $("liveDockTimer").textContent = `${((performance.now() - state.liveStartTs) / 1000).toFixed(1)}s`;
    }, 200);
  }
}

function setLiveAction(actionText, clearThink = false) {
  if (!state.running) return;
  $("liveDock").hidden = false;
  $("liveDockAction").textContent = actionText;
  if (clearThink) {
    state.liveThinkRaw = "";
    $("liveDockThink").textContent = "";
    $("liveDockThink").hidden = true;
    $("liveThinkToggleBtn").hidden = true;
  }
}

function pushLiveThink(delta, agentName = null) {
  if (!state.running || !delta) return;
  $("liveDock").hidden = false;
  state.liveThinkRaw += delta;
  if (state.liveThinkRaw.length > 2400) {
    state.liveThinkRaw = "..." + state.liveThinkRaw.slice(-2200);
  }
  const peek = $("liveDockThink");
  peek.textContent = state.liveThinkRaw.trim();
  $("liveThinkToggleBtn").hidden = false;
  peek.hidden = !state.liveThinkVisible;
  peek.scrollTop = peek.scrollHeight;
  $("liveDockAction").textContent = agentName ? `[${agentName}] Düşünüyor...` : "Düşünüyor...";
}

function renderLiveSubagentPills() {
  const bar = $("liveDockSubagents");
  if (!state.liveSubagents.size) {
    bar.hidden = true;
    bar.innerHTML = "";
    return;
  }
  bar.hidden = false;
  bar.innerHTML = Array.from(state.liveSubagents.entries())
    .map(([role, info]) => {
      const cls = info.done ? "live-sub-pill done" : "live-sub-pill";
      const tail = info.done ? `${info.elapsed}s ✓` : info.action || "Çalışıyor...";
      return `<span class="${cls}"><strong>${escHtml(role)}</strong><span>· ${escHtml(tail)}</span></span>`;
    })
    .join("");
}

function stopLiveDock() {
  if (state.liveTimerId) {
    clearInterval(state.liveTimerId);
    state.liveTimerId = null;
  }
  state.liveThinkRaw = "";
  state.liveSubagents.clear();
  $("liveDock").hidden = true;
  $("liveDockThink").hidden = true;
  $("liveDockThink").textContent = "";
  $("liveThinkToggleBtn").hidden = true;
  $("liveDockSubagents").hidden = true;
  $("liveDockSubagents").innerHTML = "";
}

/* Chronological Turn Builders */
function createTurnElement(modelLabelText = "LocalAI", isWorking = true) {
  hideHero();
  state.historyRestored = true;
  const wrap = document.createElement("div");
  wrap.className = isWorking ? "agent-turn is-working" : "agent-turn";
  wrap.innerHTML = `
    <div class="turn-header">
      <span class="turn-avatar">${SVG.brand}</span>
      <span class="turn-model">${escHtml(modelLabelText)}</span>
      <div class="turn-head-right">
        <button class="turn-copy-btn" type="button" title="Yanıtı Kopyala" ${isWorking ? "hidden" : ""}>${SVG.copy}<span>Kopyala</span></button>
        <span class="turn-badge ${isWorking ? "working" : ""}">${isWorking ? `<span class="mini-spin"></span><span>Başlatılıyor...</span>` : "Tamamlandı"}</span>
      </div>
    </div>
    <div class="turn-stream"></div>
    <div class="turn-working-panel" ${isWorking ? "" : "hidden"}>
      <div class="working-status-line">
        <span class="working-orb" aria-hidden="true"></span>
        <span class="working-label">Yanıt hazırlanıyor...</span>
      </div>
      <div class="working-skeleton">
        <div class="skel-line w-lg"></div>
        <div class="skel-line w-md"></div>
      </div>
    </div>
  `;
  $("timeline").appendChild(wrap);
  const copyBtn = wrap.querySelector(".turn-copy-btn");
  if (copyBtn) {
    const spanEl = copyBtn.querySelector("span");
    copyBtn.onclick = () => {
      const flow = wrap.querySelector(".turn-stream");
      const mdText = [...flow.querySelectorAll(".markdown")]
        .map((el) => (el.innerText || el.textContent || "").trim())
        .filter(Boolean)
        .join("\n\n");
      const fallback = (flow.innerText || "").trim();
      copyPlainText(mdText || fallback, copyBtn, spanEl, "Kopyala");
    };
  }
  return {
    root: wrap,
    modelLabel: wrap.querySelector(".turn-model"),
    stepLabel: wrap.querySelector(".turn-badge"),
    flowEl: wrap.querySelector(".turn-stream"),
    workingPanel: wrap.querySelector(".turn-working-panel"),
    workingLabel: wrap.querySelector(".working-label"),
    skeletonEl: wrap.querySelector(".working-skeleton"),
    hasOutput: false,
    curThought: null,
    curText: null,
    stepThoughtStreamed: false,
    openTools: [],
    imageStage: null,
  };
}

function ensureImagePreviewStage(turn, info = {}) {
  if (!turn) return null;
  if (!turn.imageStage || !turn.imageStage.root?.isConnected) {
    const stage = document.createElement("div");
    stage.className = "img-gen-stage";
    stage.innerHTML =
      `<div class="img-stage-canvas">` +
      `  <div class="img-stage-placeholder">` +
      `    <span class="img-stage-orb"></span>` +
      `    <span class="img-stage-wait">Model &amp; referanslar hazırlanıyor...</span>` +
      `  </div>` +
      `  <img class="img-stage-preview" hidden alt="Canlı Üretim Önizlemesi"/>` +
      `  <div class="img-stage-scan"></div>` +
      `</div>` +
      `<div class="img-stage-meta">` +
      `  <div class="img-stage-top">` +
      `    <span class="img-stage-model"><span class="live-pulse"></span><b>NoctQ V4</b></span>` +
      `    <span class="img-stage-stat">Başlatılıyor · %2</span>` +
      `  </div>` +
      `  <div class="img-stage-bar"><div class="img-stage-fill" style="width:2%"></div></div>` +
      `</div>`;
    turn.flowEl.appendChild(stage);
    turn.imageStage = {
      root: stage,
      placeholder: stage.querySelector(".img-stage-placeholder"),
      waitEl: stage.querySelector(".img-stage-wait"),
      imgEl: stage.querySelector(".img-stage-preview"),
      modelEl: stage.querySelector(".img-stage-model b"),
      statEl: stage.querySelector(".img-stage-stat"),
      fillEl: stage.querySelector(".img-stage-fill"),
    };
    scrollFeed(true);
  }
  return updateImagePreviewStage(turn, info);
}

function updateImagePreviewStage(turn, info = {}) {
  const st = turn?.imageStage || ensureImagePreviewStage(turn, info);
  if (!st) return null;
  const pct = Math.max(2, Math.min(99, Number(info.percent ?? 2)));
  const modelTxt = String(info.model || "NoctQ V4").replace(" Uncensored", "");
  if (st.modelEl) st.modelEl.textContent = info.ref_count ? `${modelTxt} · ${info.ref_count} Ref` : modelTxt;
  const stepTxt = info.total_steps && info.step ? `Adım ${info.step}/${info.total_steps} · %${pct}` : (info.stage ? `${info.stage}` : `%${pct}`);
  if (st.statEl) st.statEl.textContent = stepTxt;
  if (st.fillEl) st.fillEl.style.width = `${pct}%`;
  if (info.stage && st.waitEl) st.waitEl.textContent = info.stage;
  if (info.b64 && st.imgEl) {
    const wasHidden = st.imgEl.hidden;
    const mime = info.mime || "image/jpeg";
    if (wasHidden) st.imgEl.onload = () => scrollFeed(true);
    st.imgEl.src = `data:${mime};base64,${info.b64}`;
    st.imgEl.hidden = false;
    const blurPx = Math.max(0, ((100 - pct) / 100) * 3.2).toFixed(1);
    st.imgEl.style.filter = `blur(${blurPx}px)`;
    if (st.placeholder) st.placeholder.hidden = true;
    if (wasHidden) scrollFeed(true);
  }
  return st;
}

function clearImagePreviewStage(turn) {
  if (turn?.imageStage?.root) {
    turn.imageStage.root.remove();
    turn.imageStage = null;
  }
}

function updateTurnWorking(turn, labelText, hideSkeleton = false) {
  if (!turn) return;
  if (turn.workingPanel) turn.workingPanel.hidden = false;
  if (labelText && turn.workingLabel) turn.workingLabel.textContent = labelText;
  if (hideSkeleton) {
    turn.hasOutput = true;
    if (turn.skeletonEl) turn.skeletonEl.hidden = true;
  }
}

function setTurnBadge(turn, mode, text) {
  if (!turn || !turn.stepLabel) return;
  turn.stepLabel.className = "turn-badge" + (mode === "working" ? " working" : (mode === "cancelled" ? " cancelled" : ""));
  if (mode === "working") {
    turn.stepLabel.innerHTML = `<span class="mini-spin"></span><span>${escHtml(text)}</span>`;
  } else {
    turn.stepLabel.textContent = text;
  }
}

function finishTurnWorking(turn, cancelled = false) {
  if (!turn) return;
  if (turn.root) turn.root.classList.remove("is-working");
  if (turn.workingPanel) turn.workingPanel.hidden = true;
  const copyBtn = turn.root?.querySelector(".turn-copy-btn");
  if (copyBtn) {
    const flowTxt = (turn.flowEl?.querySelector(".markdown")?.innerText || turn.flowEl?.innerText || "").trim();
    copyBtn.hidden = !flowTxt;
  }
  setTurnBadge(turn, cancelled ? "cancelled" : "done", cancelled ? "Durduruldu" : "Tamamlandı");
}

function modelDisplayName(modelId, compact = false) {
  const id = String(modelId || "");
  const list = state.serverState?.models || [];
  const found = list.find((m) => m.id === id);
  if (found && found.label) {
    const lbl = String(found.label);
    return compact && lbl.length > 22 ? lbl.slice(0, 20) + "…" : lbl;
  }
  if (id === "qwythos-9b-v2") return compact ? "Qwythos · 9B" : "Qwythos 9B";
  if (id === "qwen4-35b-heretic") return compact ? "Qwen 4 · 35B" : "Qwen 4 35B";
  if (id === "qwen3.6-35b-a3b-heretic") return compact ? "Qwen 3.6 · 35B" : "Qwen 3.6 35B";
  const short = id.includes("::") ? id.split("::").pop() : id;
  return compact && short.length > 22 ? short.slice(0, 20) + "…" : (short || (compact ? "Model seç…" : "Model kurulu değil"));
}

function renderModelPopover(models, activeId, filterText = "") {
  const host = $("modelListHost");
  if (!host) return;
  const q = String(filterText || "").trim().toLowerCase();
  const list = Array.isArray(models) ? models : [];
  const filtered = q
    ? list.filter((m) => `${m.label || ""} ${m.id || ""} ${m.provider || ""}`.toLowerCase().includes(q))
    : list;
  const hasConnectedApi = (state.serverState?.providers || []).some((p) => p.connected && !p.is_local);
  if (!filtered.length) {
    if (!q && !list.length) {
      host.innerHTML = `<div class="empty-state" style="padding:12px 10px;line-height:1.45">Henüz kurulu veya bağlı model yok.<br/>Aşağıdan <strong>Yerel İndir</strong> ile istediğiniz bir GGUF modeli indirin veya <strong>Bulut / API</strong> sağlayıcısı bağlayın.</div>`;
      return;
    }
    const cta = (q && hasConnectedApi)
      ? `<button type="button" class="pop-empty-cta" id="popSearchApiBtn">"${escHtml(filterText.trim())}" için tüm API modellerinde ara →</button>`
      : "";
    host.innerHTML = `<div class="empty-state" style="padding:10px">Eşleşen model yok.${cta}</div>`;
    if ($("popSearchApiBtn")) {
      $("popSearchApiBtn").onclick = () => {
        $("modelPopover").hidden = true;
        openHubModal("api", { query: filterText.trim() });
      };
    }
    return;
  }
  const groups = new Map();
  for (const m of filtered) {
    const p = m.provider || (m.is_local ? "local" : "cloud");
    if (!groups.has(p)) groups.set(p, []);
    groups.get(p).push(m);
  }
  let html = "";
  for (const [prov, items] of groups.entries()) {
    html += `<div class="model-group-label">${escHtml(prov.toUpperCase())} (${items.length})</div>`;
    for (const m of items) {
      const badges = [
        m.is_local ? "Yerel" : "Bulut",
        m.vision ? "Vision" : "",
        m.thinking ? "Düşünme" : "",
        m.context_window ? `${Math.round(m.context_window / 1000)}K` : "",
      ].filter(Boolean).join(" · ");
      const star = m.is_favorite ? `<span class="pop-star">★</span>` : "";
      const act = m.id === activeId ? " active" : "";
      html += `<button class="pop-item${act}" data-model="${escHtml(m.id)}" type="button">` +
        `<div><strong>${star}${escHtml(m.label || m.id)}</strong><span>${escHtml(badges)}</span></div>` +
        `<svg class="pop-check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 6L9 17l-5-5"/></svg>` +
        `</button>`;
    }
  }
  if (q && hasConnectedApi) {
    html += `<button type="button" class="pop-empty-cta" id="popSearchApiMoreBtn">Tüm API kataloğunda "${escHtml(filterText.trim())}" ara →</button>`;
  }
  host.innerHTML = html;
  host.querySelectorAll(".pop-item").forEach((it) => {
    it.onclick = () => {
      $("modelPopover").hidden = true;
      updateConfig({ model: it.dataset.model });
    };
  });
  if ($("popSearchApiMoreBtn")) {
    $("popSearchApiMoreBtn").onclick = () => {
      $("modelPopover").hidden = true;
      openHubModal("api", { query: filterText.trim() });
    };
  }
}

function renderContextPopover(usage, statusText = "", statusKind = "") {
  const pop = $("ctxPopover");
  if (!pop || !usage) return;
  const pct = Number(usage.context_pct || 0);
  const used = Number(usage.last_prompt_tokens || 0);
  const win = Number(usage.context_window || 65536);
  const rem = Number(usage.remaining_tokens ?? Math.max(0, win - used));
  const sysTok = Number(usage.system_tokens || 0);
  const chatTok = Number(usage.conversation_tokens || 0);
  const pt = Number(usage.prompt_tokens || 0);
  const ct = Number(usage.completion_tokens || 0);
  const cached = Number(usage.cached_tokens || 0);
  const cost = Number(usage.estimated_cost_usd || 0);
  const turns = Number(usage.user_turns || 0);
  const msgCount = Number(usage.message_count || 0);
  const canCompact = usage.can_compact !== undefined ? Boolean(usage.can_compact) : turns > 3;
  const isEst = Boolean(usage.is_estimated);

  const levelCls = pct >= 85 ? "high" : pct >= 65 ? "warn" : "";
  if ($("ctxPopPct")) {
    $("ctxPopPct").textContent = `${pct.toFixed(1)}%`;
    $("ctxPopPct").className = `ctx-pop-pct${levelCls ? " " + levelCls : ""}`;
  }
  if ($("ctxPopModel")) {
    const mid = usage.model_id || state.serverState?.model || "";
    $("ctxPopModel").textContent = mid ? modelDisplayName(mid, false) : "Aktif model seçilmedi";
  }
  if ($("ctxBarFill")) {
    $("ctxBarFill").style.width = `${Math.max(pct > 0 ? 1.5 : 0, Math.min(100, pct))}%`;
    $("ctxBarFill").className = `ctx-bar-fill${levelCls ? " " + levelCls : ""}`;
  }
  if ($("ctxPopUsed")) $("ctxPopUsed").textContent = `${isEst ? "~" : ""}${used.toLocaleString("tr-TR")} token`;
  if ($("ctxPopMax")) $("ctxPopMax").textContent = `/ ${win.toLocaleString("tr-TR")}`;
  if ($("ctxPopSys")) $("ctxPopSys").textContent = `~${sysTok.toLocaleString("tr-TR")}`;
  if ($("ctxPopChat")) $("ctxPopChat").textContent = `~${chatTok.toLocaleString("tr-TR")} (${msgCount} msj · ${turns} tur)`;
  if ($("ctxPopRem")) $("ctxPopRem").textContent = `${rem.toLocaleString("tr-TR")}`;
  if ($("ctxPopIO")) $("ctxPopIO").textContent = `${pt.toLocaleString("tr-TR")} / ${ct.toLocaleString("tr-TR")}`;
  if ($("ctxPopCacheRow")) {
    $("ctxPopCacheRow").hidden = cached <= 0;
    if ($("ctxPopCache")) $("ctxPopCache").textContent = cached.toLocaleString("tr-TR");
  }
  if ($("ctxPopCostRow")) {
    $("ctxPopCostRow").hidden = cost <= 0;
    if ($("ctxPopCost")) $("ctxPopCost").textContent = `$${cost.toFixed(4)}`;
  }

  const hint = $("ctxStatusLine");
  const btn = $("ctxRunCompactBtn");
  if (hint) {
    if (statusText) {
      hint.textContent = statusText;
      hint.className = `ctx-pop-hint${statusKind ? " " + statusKind : ""}`;
    } else if (state.running) {
      hint.textContent = "Ajan çalışırken bağlam sıkıştırılamaz.";
      hint.className = "ctx-pop-hint warn";
    } else if (!canCompact) {
      hint.textContent = `Sıkıştırma için en az 4 kullanıcı turu gerekli (şu an: ${turns}).`;
      hint.className = "ctx-pop-hint";
    } else {
      hint.textContent = "Eski turları özetleyerek bağlam alanını açar; son 3 tur korunur.";
      hint.className = "ctx-pop-hint";
    }
  }
  if (btn) {
    btn.disabled = Boolean(state.running) || !canCompact;
    if (!state.running && btn.textContent !== "Sıkıştırılıyor...") {
      btn.textContent = "Bağlamı Sıkıştır (/compact)";
    }
  }
}

function renderUsagePill(usage) {
  const pill = $("ctxCompactBtn");
  const lbl = $("ctxPctLabel");
  if (!pill || !lbl || !usage) return;
  state.lastUsage = usage;
  if (state.serverState) state.serverState.usage = usage;
  const pct = Number(usage.context_pct || 0);
  lbl.textContent = `${pct.toFixed(0)}%`;
  pill.classList.toggle("warn", pct >= 65 && pct < 85);
  pill.classList.toggle("high", pct >= 85);
  const cost = Number(usage.estimated_cost_usd || 0);
  const used = Number(usage.last_prompt_tokens || 0);
  const win = Number(usage.context_window || 0);
  pill.title = `Bağlam: ${used.toLocaleString("tr-TR")} / ${win.toLocaleString("tr-TR")} token (${pct}%)${cost > 0 ? ` · ~$${cost.toFixed(4)}` : ""} — Detaylar için tıkla`;
  if ($("ctxPopover") && !$("ctxPopover").hidden) {
    renderContextPopover(usage);
  }
}

function ensureActiveTurn() {
  if (!state.activeTurn) {
    const mName = modelDisplayName(state.serverState?.model, false);
    state.activeTurn = createTurnElement(mName, true);
    scrollFeed(true);
  }
  return state.activeTurn;
}

function createThoughtNode(turn, initialText = "", label = "Düşünüyor...", isStreaming = false) {
  const det = document.createElement("details");
  det.className = isStreaming ? "thought-drawer streaming" : "thought-drawer";
  det.innerHTML = `<summary>${SVG.chevron}<span class="thought-label">${escHtml(label)}</span></summary><div class="thought-body"></div>`;
  const body = det.querySelector(".thought-body");
  body.textContent = initialText;
  turn.flowEl.appendChild(det);
  return {
    box: det,
    label: det.querySelector(".thought-label"),
    body,
    raw: initialText,
    startTs: performance.now(),
    done: !isStreaming,
  };
}

function closeActiveThought(turn) {
  if (turn && turn.curThought && !turn.curThought.done) {
    const secs = ((performance.now() - turn.curThought.startTs) / 1000).toFixed(1);
    turn.curThought.label.textContent = `Düşündü · ${secs} sn`;
    turn.curThought.box.classList.remove("streaming");
    turn.curThought.done = true;
  }
  if (turn) turn.curThought = null;
}

function formatClock(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  const m = Math.floor(s / 60);
  return `${m}:${String(s % 60).padStart(2, "0")}`;
}

function renderMusicCard(track) {
  const wrap = document.createElement("div");
  wrap.className = "music-card";
  wrap.dataset.trackId = track.id || "";
  const title = escHtml(track.title || "LocalAI Track");
  const genreLabel = escHtml(track.genre_label || track.genre || "Müzik");
  const vocalLabel = track.vocal_mode === "instrumental" ? "Enstrümantal" : "Vokalli";
  const durHint = formatClock(track.duration_seconds || 0);
  const coverSrc = escHtml(track.cover_url || "");
  const audioSrc = escHtml(track.audio_url || "");
  const dlName = escHtml(`${(track.title || "localai_music").replace(/[^a-zA-Z0-9çğıöşüÇĞİÖŞÜ _-]/g, "_")}.mp3`);
  const tags = [
    `<span class="music-tag genre">${genreLabel}</span>`,
    track.bpm ? `<span class="music-tag">${Number(track.bpm)} BPM</span>` : "",
    `<span class="music-tag">${vocalLabel}</span>`,
    track.size_kb ? `<span class="music-tag">${Number(track.size_kb)} KB</span>` : "",
  ].filter(Boolean).join("");
  const aiBtnHtml = track.comfy_available
    ? `<button type="button" class="music-ai-cover-btn" title="ComfyUI ile şarkıya özel AI kapak görseli üret">${track.cover_is_ai ? "Kapağı Yenile" : "AI Kapak"}</button>`
    : "";
  const lyricsHtml = track.lyrics
    ? `<details class="music-lyrics-box"><summary>Şarkı Sözleri</summary><pre>${escHtml(track.lyrics)}</pre></details>`
    : "";

  const PLAY_SVG = `<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>`;
  const PAUSE_SVG = `<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="5" width="4" height="14" rx="1"/><rect x="14" y="5" width="4" height="14" rx="1"/></svg>`;
  const VOL_ON_SVG = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.5 8.5a5 5 0 0 1 0 7M19 5a9.5 9.5 0 0 1 0 14"/></svg>`;
  const VOL_OFF_SVG = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/></svg>`;
  const DL_SVG = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>`;

  wrap.innerHTML =
    `<div class="music-cover-wrap">` +
    (coverSrc ? `<img src="${coverSrc}" class="music-cover-img" alt="${title}" />` : "") +
    `</div>` +
    `<div class="music-body">` +
    `<div class="music-head"><div class="music-title-row"><strong class="music-title">${title}</strong>${aiBtnHtml}</div><div class="music-tags">${tags}</div></div>` +
    `<div class="music-controls">` +
    `<button type="button" class="music-play-btn" title="Oynat / Duraklat">${PLAY_SVG}</button>` +
    `<div class="music-scrub-wrap">` +
    `<div class="music-seek-track" title="İleri/geri sar"><div class="music-seek-fill"></div></div>` +
    `<div class="music-times"><span class="music-cur">0:00</span><span class="music-dur">${durHint}</span></div>` +
    `</div>` +
    `<button type="button" class="music-icon-btn music-mute-btn" title="Sesi aç/kapat">${VOL_ON_SVG}</button>` +
    (audioSrc ? `<a class="music-icon-btn" href="${audioSrc}" download="${dlName}" title="MP3 İndir">${DL_SVG}</a>` : "") +
    `</div>` +
    lyricsHtml +
    `<audio preload="metadata" src="${audioSrc}"></audio>` +
    `</div>`;

  const audio = wrap.querySelector("audio");
  const playBtn = wrap.querySelector(".music-play-btn");
  const muteBtn = wrap.querySelector(".music-mute-btn");
  const seekTrack = wrap.querySelector(".music-seek-track");
  const seekFill = wrap.querySelector(".music-seek-fill");
  const curEl = wrap.querySelector(".music-cur");
  const durEl = wrap.querySelector(".music-dur");
  const coverImg = wrap.querySelector(".music-cover-img");
  const aiBtn = wrap.querySelector(".music-ai-cover-btn");

  if (coverImg) coverImg.onclick = () => openLightbox(coverImg.src);

  if (playBtn && audio) {
    playBtn.onclick = () => {
      if (!audioSrc) { appendNotice("warn", "Ses dosyası bulunamadı."); return; }
      if (audio.paused) {
        document.querySelectorAll(".music-card audio").forEach((other) => {
          if (other !== audio && !other.paused) other.pause();
        });
        audio.play().catch((err) => appendNotice("error", `Ses oynatılamadı: ${err.message}`));
      } else {
        audio.pause();
      }
    };
    audio.addEventListener("play", () => {
      wrap.classList.add("playing");
      playBtn.innerHTML = PAUSE_SVG;
    });
    audio.addEventListener("pause", () => {
      wrap.classList.remove("playing");
      playBtn.innerHTML = PLAY_SVG;
    });
    audio.addEventListener("ended", () => {
      wrap.classList.remove("playing");
      playBtn.innerHTML = PLAY_SVG;
      seekFill.style.width = "0%";
      curEl.textContent = "0:00";
    });
    audio.addEventListener("loadedmetadata", () => {
      if (isFinite(audio.duration) && audio.duration > 0) durEl.textContent = formatClock(audio.duration);
    });
    audio.addEventListener("timeupdate", () => {
      const total = isFinite(audio.duration) && audio.duration > 0 ? audio.duration : (track.duration_seconds || 1);
      const pct = Math.min(100, Math.max(0, (audio.currentTime / total) * 100));
      seekFill.style.width = `${pct}%`;
      curEl.textContent = formatClock(audio.currentTime);
    });
  }
  if (seekTrack && audio) {
    seekTrack.onclick = (e) => {
      const rect = seekTrack.getBoundingClientRect();
      const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / Math.max(1, rect.width)));
      const total = isFinite(audio.duration) && audio.duration > 0 ? audio.duration : (track.duration_seconds || 0);
      if (total > 0) audio.currentTime = ratio * total;
    };
  }
  if (muteBtn && audio) {
    muteBtn.onclick = () => {
      audio.muted = !audio.muted;
      muteBtn.innerHTML = audio.muted ? VOL_OFF_SVG : VOL_ON_SVG;
    };
  }
  if (aiBtn) {
    aiBtn.onclick = async () => {
      aiBtn.disabled = true;
      const prev = aiBtn.textContent;
      aiBtn.textContent = "Çiziliyor...";
      try {
        const res = await postJson("/api/music/cover", {
          track_id: track.id,
          conv_id: track.conv_id || state.conversationId,
          title: track.title,
          genre_label: track.genre_label,
          prompt: track.prompt,
        });
        if (res.cover_url && coverImg) coverImg.src = res.cover_url;
        aiBtn.textContent = "Yenile";
      } catch (err) {
        aiBtn.textContent = prev;
        appendNotice("error", err.message || "AI kapak üretilemedi.");
      } finally {
        aiBtn.disabled = false;
      }
    };
  }
  return wrap;
}

function renderMediaGallery(images, toolName = "", captionText = "") {
  const wrap = document.createElement("div");
  wrap.className = "chat-media-gallery";
  const isGen = toolName === "generate_image";
  for (const im of images || []) {
    const src = im.url || `data:${im.mime};base64,${im.b64}`;
    const card = document.createElement("div");
    card.className = isGen ? "chat-media-card generated" : "chat-media-card";
    const label = im.caption || captionText || (isGen ? "Üretilen Görsel (NoctQ V4)" : "Ekran Görüntüsü");
    card.innerHTML =
      `<img src="${escHtml(src)}" class="chat-media-img" alt="${escHtml(label)}"/>` +
      `<div class="chat-media-foot">` +
      `<span class="chat-media-cap" title="${escHtml(label)}">${escHtml(label)}</span>` +
      `<div class="chat-media-actions">` +
      `<button type="button" class="chat-media-ref" title="Bu görseli yeni prompta referans olarak ekle">+ Prompta Ekle</button>` +
      `<a class="chat-media-dl" href="${escHtml(src)}" download>İndir</a>` +
      `</div></div>`;
    card.querySelector(".chat-media-img").onclick = () => openLightbox(src);
    card.querySelector(".chat-media-ref").onclick = () => addImageAttachmentFromUrl(src);
    const dlLink = card.querySelector(".chat-media-dl");
    if (dlLink && window.ReactNativeWebView) {
      dlLink.onclick = (e) => {
        e.preventDefault();
        window.ReactNativeWebView.postMessage(JSON.stringify({ type: "SAVE_IMAGE", url: src, filename: `localai_${Date.now()}.png` }));
      };
    }
    wrap.appendChild(card);
  }
  return wrap;
}

function updateUserBubbleFiles(turnId, filesTouched) {
  if (!turnId) return;
  const list = Array.isArray(filesTouched) ? filesTouched : [];
  document.querySelectorAll(".msg-user").forEach((el) => {
    if (el.dataset.turnId === turnId) {
      el._promptMeta = { ...(el._promptMeta || {}), turnId, filesTouched: list };
      const pill = el.querySelector(".msg-cp-pill");
      if (pill) {
        pill.hidden = list.length === 0;
        pill.textContent = `${list.length} dosya yedeği`;
        pill.title = list.join(", ");
      }
    }
  });
}

function fileBadgeText(fileObj) {
  const ext = String(fileObj?.ext || "").replace(/^\./, "").toUpperCase();
  if (ext) return ext.slice(0, 4);
  const name = String(fileObj?.name || "");
  const m = name.match(/\.([a-zA-Z0-9]{1,5})$/);
  return m ? m[1].toUpperCase().slice(0, 4) : "FILE";
}

function fileSizeLabel(bytes) {
  const n = Math.max(0, Number(bytes || 0));
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

function appendUserBubble(text, images = [], meta = {}) {
  hideHero();
  state.historyRestored = true;
  const files = Array.isArray(meta.filesTouched) ? meta.filesTouched : [];
  const attachedFiles = Array.isArray(meta.files) ? meta.files : [];
  const div = document.createElement("div");
  div.className = "msg-user";
  if (meta.turnId) div.dataset.turnId = meta.turnId;
  if (meta.turnIndex !== undefined && meta.turnIndex !== null) div.dataset.turnIndex = String(meta.turnIndex);
  if (meta.pendingTurn) div.dataset.pendingTurn = "1";
  div._promptMeta = {
    text: String(text || ""),
    images: [...(images || [])],
    files: [...attachedFiles],
    turnId: meta.turnId || "",
    turnIndex: meta.turnIndex ?? null,
    filesTouched: files,
  };

  const imgHtml = images.length
    ? `<div class="msg-user-imgs">${images
        .map(
          (u, idx) =>
            `<span class="msg-user-img-wrap"><img src="${escHtml(u)}" class="zoom-img" alt="Ek"/>${
              images.length > 1 ? `<span class="attach-idx">${idx + 1}</span>` : ""
            }</span>`
        )
        .join("")}</div>`
    : "";
  const fileHtml = attachedFiles.length
    ? `<div class="msg-user-files">${attachedFiles
        .map((f) => {
          const badge = escHtml(fileBadgeText(f));
          const kind = escHtml(f.kind || "file");
          const name = escHtml(f.name || "dosya");
          const sz = escHtml(f.size_label || fileSizeLabel(f.size));
          const href = escHtml(f.url || "#");
          return `<a class="msg-file-chip" href="${href}" target="_blank" download="${name}" title="${name} (${sz})"><span class="file-ext-badge ${kind}">${badge}</span><span class="file-chip-name">${name}</span><span class="file-chip-size">${sz}</span></a>`;
        })
        .join("")}</div>`
    : "";
  const fallbackTxt = images.length && !attachedFiles.length ? "Ekli görsel" : (attachedFiles.length && !images.length ? "Ekli dosya" : "Ekler");
  div.innerHTML =
    `<div class="msg-user-bubble"><div>${escHtml(text || fallbackTxt)}</div>${fileHtml}${imgHtml}</div>` +
    `<div class="msg-user-actions">` +
    `<span class="msg-cp-pill" ${files.length ? "" : "hidden"} title="${escHtml(files.join(", "))}">${files.length} dosya yedeği</span>` +
    `<button type="button" class="msg-act-btn copy" title="Mesajı Kopyala">${SVG.copy}<span>Kopyala</span></button>` +
    `<button type="button" class="msg-act-btn edit" title="Düzenle &amp; Dosyaları Geri Al">${SVG.edit}<span>Düzenle</span></button>` +
    `</div>`;

  div.querySelectorAll(".zoom-img").forEach((img) => {
    img.onclick = () => openLightbox(img.src);
  });
  const copyBtn = div.querySelector(".msg-act-btn.copy");
  copyBtn.onclick = () => copyPlainText(div._promptMeta.text, copyBtn, copyBtn.querySelector("span"), "Kopyala");
  div.querySelector(".msg-act-btn.edit").onclick = () => openEditPromptModal(div);

  $("timeline").appendChild(div);
  scrollFeed(true);
  return div;
}

function appendNotice(level, text) {
  const host = state.activeTurn ? state.activeTurn.flowEl : $("timeline");
  const last = host?.lastElementChild;
  if (last && last.classList?.contains("notice-line") && last.textContent === text) {
    last.className = `notice-line ${level || "info"}`;
    scrollFeed();
    return;
  }
  const div = document.createElement("div");
  div.className = `notice-line ${level || "info"}`;
  div.textContent = text;
  host.appendChild(div);
  scrollFeed();
}

function renderDiffNode(filename, diffText) {
  let addCount = 0;
  let delCount = 0;
  const linesHtml = String(diffText || "")
    .split("\n")
    .map((l) => {
      let cls = "d-line";
      if (l.startsWith("+") && !l.startsWith("+++")) {
        cls += " d-add";
        addCount++;
      } else if (l.startsWith("-") && !l.startsWith("---")) {
        cls += " d-del";
        delCount++;
      } else if (l.startsWith("@@")) {
        cls += " d-hunk";
      }
      return `<div class="${cls}">${escHtml(l)}</div>`;
    })
    .join("");
  const card = document.createElement("div");
  card.className = "diff-block";
  card.innerHTML =
    `<div class="diff-bar"><span>${escHtml(filename)}</span>` +
    `<span class="diff-counts"><span class="add">+${addCount}</span><span class="del">-${delCount}</span></span></div>` +
    `<div class="diff-code">${linesHtml}</div>`;
  return card;
}

function createToolNode(name, args, result = "", isDone = false, images = [], isError = false) {
  const info = formatToolLabel(name, args);
  const failed = Boolean(isDone && (isError || isToolErrorText(result)));
  const det = document.createElement("details");
  det.className = isDone ? (failed ? "step-row failed" : "step-row") : "step-row running";
  const titleText = !isDone ? info.title : failed ? info.failTitle : info.doneTitle;
  const stateHtml = !isDone
    ? `<span class="mini-spin"></span><span>çalışıyor</span>`
    : failed
      ? "hata"
      : "tamam";
  const stateCls = !isDone ? "step-state" : failed ? "step-state error" : "step-state done";
  det.innerHTML =
    `<summary><span class="step-icon">${info.icon}</span>` +
    `<span class="step-title">${escHtml(titleText)}</span>` +
    `<span class="step-detail">${escHtml(info.detail)}</span>` +
    `<span class="${stateCls}">${stateHtml}</span></summary>` +
    `<div class="step-output">Argümanlar:\n${escHtml(JSON.stringify(args || {}, null, 2))}` +
    (result ? `\n\nSonuç:\n${escHtml(result)}` : "") +
    `</div><div class="step-images" ${images.length ? "" : "hidden"}>${images
      .map((im) => {
        const src = im.url || `data:${im.mime};base64,${im.b64}`;
        return `<img src="${escHtml(src)}" class="zoom-img" alt="Ekran"/>`;
      })
      .join("")}</div>`;
  det.querySelectorAll(".zoom-img").forEach((img) => {
    img.onclick = () => openLightbox(img.src);
  });
  return det;
}

function renderPlanArtifactNode(blk) {
  const pid = String(blk.id || "");
  const st = String(blk.status || "pending");
  const stLabels = { pending: "Onay Bekliyor", approved: "Onaylandı", revised: "Revize Edildi", rejected: "İptal Edildi" };
  const steps = blk.steps || [];

  const card = document.createElement("div");
  card.className = "plan-artifact-card";
  card.dataset.planId = pid;
  card.innerHTML =
    `<div class="plan-art-head">` +
    `<div class="plan-art-title-wrap"><span class="plan-art-tag">UYGULAMA PLANI</span>` +
    `<span class="plan-art-title">${escHtml(blk.title || "Uygulama Planı")}</span></div>` +
    `<span class="plan-art-status ${escHtml(st)}">${escHtml(stLabels[st] || st)}</span>` +
    `</div>` +
    `<div class="plan-art-body markdown"></div>` +
    (steps.length
      ? `<div class="plan-art-steps">${steps
        .map((s, idx) => `<div class="plan-row">${SVG.pendingCircle}<span>${idx + 1}. ${escHtml(s.title)}</span></div>`)
        .join("")}</div>`
      : "") +
    `<div class="plan-art-actions" ${st === "pending" ? "" : "hidden"}>` +
    `<input type="text" class="plan-rev-input" placeholder="Planda değişiklik veya ekleme iste..."/>` +
    `<button type="button" class="subtle-btn compact btn-plan-revise">Revize Et</button>` +
    `<button type="button" class="subtle-btn compact danger btn-plan-reject">İptal</button>` +
    `<button type="button" class="primary-btn compact btn-plan-approve">Onayla ve Uygula</button>` +
    `</div>`;

  const bodyEl = card.querySelector(".plan-art-body");
  bodyEl.innerHTML = renderMarkdown(blk.markdown || "");
  wireCopyButtons(bodyEl);

  const revInput = card.querySelector(".plan-rev-input");
  card.querySelector(".btn-plan-approve").onclick = () => {
    postJson("/api/plan/approve", { id: pid }).catch((e) => appendNotice("error", e.message));
  };
  card.querySelector(".btn-plan-reject").onclick = () => {
    postJson("/api/plan/reject", { id: pid }).catch((e) => appendNotice("error", e.message));
  };
  card.querySelector(".btn-plan-revise").onclick = () => {
    const fb = (revInput.value || "").trim();
    if (!fb) {
      revInput.focus();
      return;
    }
    postJson("/api/plan/revise", { id: pid, feedback: fb }).catch((e) => appendNotice("error", e.message));
  };
  revInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      card.querySelector(".btn-plan-revise").click();
    }
  });
  return card;
}

function updatePlanArtifactStatusUI(pid, newStatus) {
  const stLabels = { pending: "Onay Bekliyor", approved: "Onaylandı", revised: "Revize Edildi", rejected: "İptal Edildi" };
  document.querySelectorAll(".plan-artifact-card").forEach((card) => {
    if (!pid || card.dataset.planId === pid) {
      const badge = card.querySelector(".plan-art-status");
      if (badge) {
        badge.className = `plan-art-status ${newStatus}`;
        badge.textContent = stLabels[newStatus] || newStatus;
      }
      const actions = card.querySelector(".plan-art-actions");
      if (actions && newStatus !== "pending") actions.hidden = true;
    }
  });
}

function restoreHistory(history) {
  if (state.historyRestored) return;
  state.historyRestored = true;
  if (!history || !history.length) return;
  $("timeline").querySelectorAll(".msg-user, .agent-turn, .notice-line").forEach((n) => n.remove());
  hideHero();
  let userIdx = 0;
  for (const item of history) {
    if (item.role === "user") {
      appendUserBubble(item.text, item.images || [], {
        turnId: item.turn_id || "",
        turnIndex: userIdx++,
        filesTouched: item.files_touched || [],
        files: item.files || [],
      });
    } else if (item.role === "assistant") {
      const mLabel = modelDisplayName(item.model, false);
      const isWorkingHist = !item.done && !item.cancelled;
      const turn = createTurnElement(mLabel, isWorkingHist);
      for (const blk of item.blocks || []) {
        if (blk.kind === "thought" && blk.text) {
          createThoughtNode(turn, blk.text, "Düşünce süreci", false);
        } else if (blk.kind === "tool") {
          turn.flowEl.appendChild(createToolNode(blk.name, blk.args, blk.result, Boolean(blk.done), blk.images || [], Boolean(blk.is_error)));
        } else if (blk.kind === "diff") {
          turn.flowEl.appendChild(renderDiffNode(blk.filename || "diff", blk.diff));
        } else if (blk.kind === "subagents") {
          const strip = document.createElement("div");
          strip.className = "subagent-strip";
          for (const t of blk.tasks || []) {
            const tile = document.createElement("div");
            tile.className = `subagent-tile ${t.done ? "done" : ""}`;
            const idBadge = t.id ? `<span class="subagent-tag">${escHtml(t.id)}</span>` : "";
            const resBadge = t.resumed ? `<span class="subagent-tag resumed">DEVAM</span>` : "";
            tile.innerHTML =
              `<div class="subagent-top"><span class="subagent-title-wrap">${idBadge}${resBadge}<span>${escHtml(t.role)}</span></span>` +
              `<span class="subagent-timer">${t.elapsed != null ? `${t.elapsed}s` : (t.done ? "tamam" : "")}</span></div>` +
              `<div class="subagent-log">${escHtml(t.subpath ? `Kapsam: ${t.subpath}` : "Tamamlandı")}</div>`;
            strip.appendChild(tile);
          }
          turn.flowEl.appendChild(strip);
        } else if (blk.kind === "notice") {
          const n = document.createElement("div");
          n.className = `notice-line ${blk.level || "info"}`;
          n.textContent = blk.text || "";
          turn.flowEl.appendChild(n);
        } else if (blk.kind === "plan_artifact") {
          turn.flowEl.appendChild(renderPlanArtifactNode(blk));
        } else if (blk.kind === "media" && Array.isArray(blk.images) && blk.images.length) {
          turn.flowEl.appendChild(renderMediaGallery(blk.images, blk.tool || "", blk.caption || ""));
        } else if (blk.kind === "music" && blk.track) {
          turn.flowEl.appendChild(renderMusicCard(blk.track));
        } else if (blk.kind === "text" && blk.text) {
          const md = document.createElement("div");
          md.className = "markdown";
          md.innerHTML = renderMarkdown(blk.text);
          wireCopyButtons(md);
          turn.flowEl.appendChild(md);
        }
      }
      if (isWorkingHist) {
        state.activeTurn = turn;
        setTurnBadge(turn, "working", "Çalışıyor...");
        startLiveDock("Çalışıyor", "İşlem devam ediyor...");
      } else {
        finishTurnWorking(turn, Boolean(item.cancelled));
      }
    }
  }
  scrollFeed(true);
}

function handleEvent(ev) {
  switch (ev.type) {
    case "state_sync":
      applyServerState(ev.state);
      break;

    case "history_replaced":
      state.activeTurn = null;
      state.subagentRefs.clear();
      state.historyRestored = false;
      stopLiveDock();
      $("timeline").querySelectorAll(".msg-user, .agent-turn, .notice-line").forEach((n) => n.remove());
      if (Array.isArray(ev.turns) && ev.turns.length) {
        restoreHistory(ev.turns);
      } else if ($("heroEmpty")) {
        $("heroEmpty").hidden = false;
      }
      if (Array.isArray(ev.restored_files) && ev.restored_files.length) {
        appendNotice("info", ev.restored_files.join(" · "));
      }
      break;

    case "turn_files_updated":
      updateUserBubbleFiles(ev.turn_id, ev.files_touched || []);
      break;

    case "chat_cleared":
    case "conversation_loaded":
      state.activeTurn = null;
      state.subagentRefs.clear();
      state.historyRestored = false;
      state.conversationId = "";
      state.lastUsage = null;
      stopLiveDock();
      $("timeline").querySelectorAll(".msg-user, .agent-turn, .notice-line").forEach((n) => n.remove());
      if ($("heroEmpty")) $("heroEmpty").hidden = false;
      if (ev.type === "conversation_loaded" && ev.state) {
        applyServerState(ev.state);
      } else {
        renderPlan([]);
        renderSubagentMonitor([]);
      }
      break;

    case "screen_updated":
      updateScreenPreview(ev.screen);
      setInspectorTab("screen", true);
      break;

    case "plan":
      renderPlan(ev.steps || []);
      if (!state.inspectorTab) setInspectorTab("plan", true);
      break;

    case "step":
      if (ev.agent) {
        const sub = state.liveSubagents.get(ev.agent);
        if (sub) {
          sub.action = `Adım ${ev.step}/${ev.max_steps || 14}`;
          renderLiveSubagentPills();
        }
        break;
      }
      {
        const turn = ensureActiveTurn();
        turn.curText = null;
        turn.stepThoughtStreamed = false;
        turn.modelLabel.textContent = modelDisplayName(ev.model, false);
        const stepStr = ev.max_steps && ev.max_steps > 0 ? `Adım ${ev.step}/${ev.max_steps}` : `Adım ${ev.step}`;
        setTurnBadge(turn, "working", stepStr);
        updateTurnWorking(turn, "Model yanıtı hazırlanıyor...", turn.hasOutput);
        $("liveStepBadge").hidden = false;
        $("liveStepBadge").textContent = stepStr;
        startLiveDock(stepStr, "Model yanıtı hazırlanıyor...");
      }
      break;

    case "reasoning_delta": {
      pushLiveThink(ev.delta || "", ev.agent || null);
      if (ev.agent) break;
      const turn = ensureActiveTurn();
      turn.curText = null;
      turn.stepThoughtStreamed = true;
      updateTurnWorking(turn, "Düşünüyor...", true);
      if (!turn.curThought || turn.curThought.done) {
        turn.curThought = createThoughtNode(turn, "", "Düşünüyor...", true);
      }
      turn.curThought.raw += ev.delta || "";
      turn.curThought.body.textContent = turn.curThought.raw;
      turn.curThought.body.scrollTop = turn.curThought.body.scrollHeight;
      scrollFeed();
      break;
    }

    case "reasoning_done": {
      if (ev.agent) break;
      const turn = ensureActiveTurn();
      if (!turn.stepThoughtStreamed && ev.text && (!turn.curThought || turn.curThought.done)) {
        turn.curThought = createThoughtNode(turn, ev.text, "Düşünce süreci", false);
      }
      updateTurnWorking(turn, "Yanıt veya adım hazırlanıyor...", true);
      closeActiveThought(turn);
      break;
    }

    case "reasoning_discard": {
      if (ev.agent) {
        state.liveThinkRaw = "";
        $("liveDockThink").textContent = "";
        $("liveDockThink").hidden = true;
        break;
      }
      const turn = state.activeTurn;
      if (turn?.curThought?.box) {
        turn.curThought.box.remove();
      }
      if (turn) {
        turn.curThought = null;
        turn.stepThoughtStreamed = false;
      }
      state.liveThinkRaw = "";
      $("liveDockThink").textContent = "";
      $("liveDockThink").hidden = true;
      break;
    }

    case "content_delta": {
      if (ev.agent) break;
      const turn = ensureActiveTurn();
      closeActiveThought(turn);
      updateTurnWorking(turn, "Yanıt yazılıyor...", true);
      setLiveAction("Yanıt yazılıyor...", true);
      if (!turn.curText) {
        const mdEl = document.createElement("div");
        mdEl.className = "markdown";
        turn.flowEl.appendChild(mdEl);
        turn.curText = { el: mdEl, raw: "" };
      }
      turn.curText.raw += ev.delta || "";
      turn.curText.el.innerHTML = renderMarkdown(turn.curText.raw);
      scrollFeed();
      break;
    }

    case "diff": {
      const turn = ensureActiveTurn();
      closeActiveThought(turn);
      turn.curText = null;
      turn.flowEl.appendChild(renderDiffNode(ev.filename || ev.path, ev.diff));
      window.localaiIde?.onAgentEvent?.(ev);
      scrollFeed();
      break;
    }

    case "subagents_start": {
      const turn = ensureActiveTurn();
      closeActiveThought(turn);
      turn.curText = null;
      const strip = document.createElement("div");
      strip.className = "subagent-strip";
      for (const ref of state.subagentRefs.values()) clearInterval(ref.timerId);
      state.subagentRefs.clear();
      state.liveSubagents.clear();
      const monItems = [];

      for (const t of ev.tasks || []) {
        const key = t.agent || t.role;
        const tile = document.createElement("div");
        tile.className = "subagent-tile";
        const idBadge = t.id ? `<span class="subagent-tag">${escHtml(t.id)}</span>` : "";
        const resBadge = t.resumed ? `<span class="subagent-tag resumed">DEVAM</span>` : "";
        tile.innerHTML =
          `<div class="subagent-top"><span class="subagent-title-wrap">${idBadge}${resBadge}<span>${escHtml(t.role)}</span></span><span class="subagent-timer">0.0s</span></div>` +
          `<div class="subagent-log">${escHtml(t.subpath ? `Kapsam: ${t.subpath}` : (t.resumed ? "Sıcak bağlamla devam ediyor..." : "Çalışıyor..."))}</div>`;
        strip.appendChild(tile);
        const startTs = performance.now();
        const timerEl = tile.querySelector(".subagent-timer");
        const timerId = setInterval(() => {
          timerEl.textContent = `${((performance.now() - startTs) / 1000).toFixed(1)}s`;
        }, 250);
        state.subagentRefs.set(key, {
          id: t.id || "",
          role: t.role,
          tile,
          logEl: tile.querySelector(".subagent-log"),
          timerEl,
          timerId,
          done: false,
        });
        state.liveSubagents.set(key, { action: t.resumed ? "Devam görevi" : "Başlatıldı", done: false, elapsed: 0 });
        monItems.push({ id: t.id || "", role: t.role, status: "running", elapsed: 0, turns: 0 });
      }
      turn.flowEl.appendChild(strip);
      if (!state.serverState?.subagents?.length) renderSubagentMonitor(monItems);
      updateTurnWorking(turn, `${(ev.tasks || []).length} paralel alt ajan çalışıyor...`, true);
      setLiveAction(`${(ev.tasks || []).length} paralel alt ajan çalışıyor...`, true);
      renderLiveSubagentPills();
      scrollFeed(true);
      break;
    }

    case "subagent_done": {
      const key = ev.agent || ev.role;
      const ref = state.subagentRefs.get(key) || state.subagentRefs.get(ev.role);
      if (ref) {
        clearInterval(ref.timerId);
        ref.done = true;
        ref.tile.classList.add("done");
        ref.timerEl.textContent = `${ev.elapsed}s`;
        ref.logEl.textContent += `\nTamamlandı (${ev.elapsed}s · tur #${ev.turns || 1})`;
      }
      const lsub = state.liveSubagents.get(key) || state.liveSubagents.get(ev.role);
      if (lsub) {
        lsub.done = true;
        lsub.elapsed = ev.elapsed;
      }
      if (state.activeTurn && Array.from(state.liveSubagents.values()).every((x) => x.done)) {
        updateTurnWorking(state.activeTurn, "Alt ajan sonuçları değerlendiriliyor...", true);
      }
      renderLiveSubagentPills();
      break;
    }

    case "subagent_pool":
      if (state.serverState) state.serverState.subagents = ev.subagents || [];
      renderSubagentMonitor(ev.subagents || []);
      break;

    case "tool_start": {
      const info = formatToolLabel(ev.name, ev.args);
      if (ev.agent && state.subagentRefs.has(ev.agent)) {
        const ref = state.subagentRefs.get(ev.agent);
        ref.logEl.textContent += `\n${info.title}: ${info.detail}`;
        ref.logEl.scrollTop = ref.logEl.scrollHeight;
        const lsub = state.liveSubagents.get(ev.agent);
        if (lsub) {
          lsub.action = `${info.title}: ${info.detail}`.slice(0, 42);
          renderLiveSubagentPills();
        }
        setLiveAction(`[${ev.agent}] ${info.title}: ${info.detail}`, true);
        break;
      }
      const turn = ensureActiveTurn();
      closeActiveThought(turn);
      turn.curText = null;
      const det = createToolNode(ev.name, ev.args, "", false, []);
      turn.flowEl.appendChild(det);
      turn.openTools.push({ name: ev.name, node: det });
      if (ev.name === "generate_image") {
        ensureImagePreviewStage(turn, {
          stage: "Görsel üretimi başlatılıyor...",
          percent: 2,
          model: state.serverState?.image_model === "moss" ? "MOSS" : "NoctQ V4",
        });
      }
      updateTurnWorking(turn, `${info.title}...`, true);
      setLiveAction(`${info.title}: ${info.detail}`, true);
      scrollFeed();
      break;
    }

    case "image_preview": {
      if (ev.agent) break;
      const turn = ensureActiveTurn();
      closeActiveThought(turn);
      updateImagePreviewStage(turn, ev);
      if (ev.stage) {
        updateTurnWorking(turn, ev.stage, true);
        setLiveAction(ev.stage, true);
      }
      break;
    }

    case "tool_end": {
      const info = formatToolLabel(ev.name, {});
      const mediaList = (ev.media_items && ev.media_items.length)
        ? ev.media_items
        : ((ev.images || []).map((im) => ({ url: `data:${im.mime};base64,${im.b64}`, mime: im.mime })));
      if (ev.agent && state.subagentRefs.has(ev.agent)) {
        const ref = state.subagentRefs.get(ev.agent);
        const line = String(ev.result || "").split("\n")[0].slice(0, 80);
        ref.logEl.textContent += `\n  ${line}`;
        ref.logEl.scrollTop = ref.logEl.scrollHeight;
        const lsub = state.liveSubagents.get(ev.agent);
        if (lsub) {
          lsub.action = `${info.doneTitle} (${line.slice(0, 26)})`;
          renderLiveSubagentPills();
        }
        if (mediaList.length && state.activeTurn) {
          const cap = String(ev.result || "").split("\n")[0].slice(0, 180);
          state.activeTurn.flowEl.appendChild(renderMediaGallery(mediaList, ev.name || "", cap));
          scrollFeed(true);
        }
        break;
      }
      const turn = ensureActiveTurn();
      if (ev.name === "generate_image") {
        clearImagePreviewStage(turn);
      }
      const entry = [...turn.openTools].reverse().find((x) => x.name === ev.name);
      const isErr = Boolean(ev.is_error) || isToolErrorText(ev.result);
      if (entry) {
        const det = entry.node;
        det.classList.remove("running");
        if (isErr) det.classList.add("failed");
        const tMeta = formatToolLabel(ev.name, {});
        det.querySelector(".step-title").textContent = isErr ? tMeta.failTitle : tMeta.doneTitle;
        const st = det.querySelector(".step-state");
        st.textContent = isErr ? "hata" : "tamam";
        st.classList.remove("done", "error");
        st.classList.add(isErr ? "error" : "done");
        det.querySelector(".step-output").textContent += `\n\nSonuç:\n${ev.result || ""}`;
        if (mediaList.length) {
          const box = det.querySelector(".step-images");
          box.hidden = false;
          box.innerHTML = mediaList
            .map((im) => `<img src="${escHtml(im.url)}" class="zoom-img" alt="Ekran"/>`)
            .join("");
          box.querySelectorAll(".zoom-img").forEach((img) => {
            img.onclick = () => openLightbox(img.src);
          });
        }
      }
      if (mediaList.length) {
        const cap = String(ev.result || "").split("\n")[0].slice(0, 180);
        turn.flowEl.appendChild(renderMediaGallery(mediaList, ev.name || "", cap));
      }
      updateTurnWorking(turn, "Sonraki adım değerlendiriliyor...", true);
      setLiveAction("Sonraki adım değerlendiriliyor...");
      scrollFeed(Boolean(mediaList.length));
      break;
    }

    case "music_track":
      if (ev.track) {
        const turn = ensureActiveTurn();
        turn.flowEl.appendChild(renderMusicCard(ev.track));
        updateTurnWorking(turn, "Sonraki adım değerlendiriliyor...", true);
        scrollFeed(true);
      }
      break;

    case "music_cover_updated":
      if (ev.track_id && ev.cover_url) {
        document.querySelectorAll(`.music-card[data-track-id="${CSS.escape(ev.track_id)}"]`).forEach((card) => {
          const img = card.querySelector(".music-cover-img");
          if (img) img.src = ev.cover_url;
          const btn = card.querySelector(".music-ai-cover-btn");
          if (btn) btn.textContent = "Yenile";
        });
      }
      break;

    case "status":
      if (!ev.agent) {
        appendNotice(ev.level, ev.text);
        if (state.activeTurn) updateTurnWorking(state.activeTurn, ev.text, state.activeTurn.hasOutput);
        setLiveAction(ev.text);
      }
      break;

    case "confirm_request":
      setLiveAction("Kullanıcı onayı bekleniyor...", true);
      window.pywebview?.api?.notify?.("LocalAI Studio — Onay Bekleniyor", "Ajan bir işlem için onayınızı bekliyor.");
      openConfirmModal(ev);
      break;

    case "plan_artifact": {
      const turn = ensureActiveTurn();
      closeActiveThought(turn);
      turn.curText = null;
      turn.flowEl.appendChild(renderPlanArtifactNode(ev));
      window.pywebview?.api?.notify?.("LocalAI Studio — Plan Hazır", "İncelemeniz için yeni bir uygulama planı oluşturuldu.");
      scrollFeed(true);
      break;
    }

    case "plan_status_updated":
      updatePlanArtifactStatusUI(ev.id, ev.status);
      break;

    case "queue_updated":
      renderQueue(ev.queued_prompts || []);
      break;

    case "user_prompt_started": {
      const pending = $("timeline").querySelector('.msg-user[data-pending-turn="1"]');
      if (pending) {
        delete pending.dataset.pendingTurn;
        if (ev.turn_id) {
          pending.dataset.turnId = ev.turn_id;
          if (pending._promptMeta) pending._promptMeta.turnId = ev.turn_id;
        }
      } else {
        appendUserBubble(ev.text || "", ev.images || [], { turnId: ev.turn_id || "", files: ev.files || [] });
        setRunning(true);
        const t = ensureActiveTurn();
        updateTurnWorking(t, state.passive ? "Pasif moddan uyandırılıyor & model hazırlanıyor..." : "Görev başlatılıyor...", false);
        startLiveDock("Adım 1", "Görev başlatılıyor...");
      }
      break;
    }

    case "user_prompt_echo":
      appendUserBubble(ev.text || "", ev.images || [], { turnId: ev.turn_id || "", files: ev.files || [] });
      setRunning(true);
      {
        const t = ensureActiveTurn();
        updateTurnWorking(t, state.passive ? "Pasif moddan uyandırılıyor & model hazırlanıyor..." : "Görev başlatılıyor...", false);
      }
      startLiveDock("Adım 1", "Sıradaki görev başlatılıyor...");
      break;

    case "turn_done": {
      if (ev.slash_only) {
        if (!state.running) setRunning(false);
        break;
      }
      for (const ref of state.subagentRefs.values()) clearInterval(ref.timerId);
      if (state.activeTurn) {
        const turn = state.activeTurn;
        clearImagePreviewStage(turn);
        closeActiveThought(turn);
        if (ev.text && (!turn.curText || ev.text !== turn.curText.raw)) {
          if (!turn.curText) {
            const mdEl = document.createElement("div");
            mdEl.className = "markdown";
            turn.flowEl.appendChild(mdEl);
            turn.curText = { el: mdEl, raw: "" };
          }
          turn.curText.raw = ev.text;
          turn.curText.el.innerHTML = renderMarkdown(ev.text);
        }
        turn.flowEl.querySelectorAll(".markdown").forEach(wireCopyButtons);
        finishTurnWorking(turn, Boolean(ev.cancelled));
      }
      if (ev.turn_id && Array.isArray(ev.files_touched)) {
        updateUserBubbleFiles(ev.turn_id, ev.files_touched);
      }
      state.activeTurn = null;
      setRunning(false);
      stopLiveDock();
      $("liveStepBadge").hidden = true;
      if (state.serverState?.plan_steps) renderPlan(state.serverState.plan_steps);
      if (!ev.cancelled) {
        window.pywebview?.api?.notify?.("LocalAI Studio", "Ajan görevi tamamlandı.");
      }
      scrollFeed(true);
      break;
    }

    case "usage_updated":
      renderUsagePill(ev.usage);
      break;

    case "skydive_status": {
      const active = Boolean(ev.active);
      const paused = Boolean(ev.paused);
      const autoHide = ev.auto_hide_window !== undefined ? Boolean(ev.auto_hide_window) : ev.auto_hide !== false;
      if (state.serverState) {
        state.serverState.skydive_active = active;
        state.serverState.skydive_paused = paused;
        state.serverState.skydive_auto_hide_window = autoHide;
      }
      syncSkydiveBanner(active, paused, ev.status_text || ev.reason || "");
      if (autoHide && window.pywebview?.api) {
        if (active) window.pywebview.api.hide_for_skydive?.();
        else window.pywebview.api.restore_from_skydive?.();
      }
      if (active) setLiveAction(paused ? "Skydive duraklatıldı" : "Skydive aktif — Esc×2 durdurur");
      break;
    }

    case "hub_download_update":
      if ($("hubModal") && !$("hubModal").hidden) {
        loadHubDownloads();
      }
      if (ev.job?.status === "completed") {
        appendNotice("info", `Model indirildi ve hazır: ${ev.job.model_id}`);
        fetch("/api/state").then((r) => r.json()).then(applyServerState).catch(() => {});
      }
      break;
  }
}

function renderQueue(items) {
  state.queuedPrompts = Array.isArray(items) ? items : [];
  const box = $("queueStrip");
  if (!box) return;
  if (!state.queuedPrompts.length) {
    box.hidden = true;
    box.innerHTML = "";
    return;
  }
  box.hidden = false;
  box.innerHTML =
    `<div class="queue-head">` +
    `<span class="queue-head-left">${SVG.queueAdd}<span>Sırada (${state.queuedPrompts.length}) — mevcut işlem bitince otomatik çalışır</span></span>` +
    `<button type="button" class="queue-clear-btn">Tümünü Temizle</button>` +
    `</div>` +
    `<div class="queue-items">${state.queuedPrompts
      .map(
        (q, i) =>
          `<div class="queue-item" data-qid="${escHtml(q.id)}">` +
          `<span class="queue-idx">#${i + 1}</span>` +
          `<span class="queue-text">${escHtml(q.prompt || (q.file_count ? "[Dosya]" : "[Görsel]"))}</span>` +
          (q.file_count ? `<span class="queue-img-tag">${q.file_count} dosya</span>` : "") +
          (q.image_count ? `<span class="queue-img-tag">${q.image_count} görsel</span>` : "") +
          `<button type="button" class="queue-edit-btn" title="Düzenle">${SVG.edit}</button>` +
          `<button type="button" class="queue-del-btn" title="Sıradan Kaldır">${SVG.xClose}</button>` +
          `</div>`
      )
      .join("")}</div>`;

  const clearBtn = box.querySelector(".queue-clear-btn");
  if (clearBtn) {
    clearBtn.onclick = () => {
      const prev = state.queuedPrompts.slice();
      renderQueue([]);
      postJson("/api/queue/clear").catch((err) => {
        renderQueue(prev);
        appendNotice("error", err.message);
      });
    };
  }
  const startInlineQueueEdit = (row) => {
    const qid = row?.dataset.qid;
    const textEl = row?.querySelector(".queue-text");
    if (!qid || !textEl || row.querySelector(".queue-edit-input")) return;
    const item = state.queuedPrompts.find((x) => x.id === qid);
    if (!item) return;
    const orig = String(item.prompt || "");
    const inp = document.createElement("input");
    inp.type = "text";
    inp.className = "queue-edit-input";
    inp.value = orig;
    let finished = false;
    const commit = (save) => {
      if (finished) return;
      finished = true;
      const next = inp.value.trim();
      if (!save || next === orig) {
        renderQueue(state.queuedPrompts);
        return;
      }
      if (!next && !item.image_count && !item.file_count) {
        appendNotice("warn", "Sıradaki mesaj boş olamaz.");
        renderQueue(state.queuedPrompts);
        return;
      }
      const prev = state.queuedPrompts.map((x) => ({ ...x }));
      const updated = state.queuedPrompts.map((x) => (x.id === qid ? { ...x, prompt: next } : x));
      renderQueue(updated);
      fetch(`/api/queue/${encodeURIComponent(qid)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: next }),
      })
        .then(async (r) => {
          const data = await r.json().catch(() => ({}));
          if (!r.ok) {
            throw new Error(data.error || "Sıradaki prompt güncellenemedi.");
          }
        })
        .catch((err) => {
          renderQueue(prev);
          appendNotice("error", err.message);
        });
    };
    inp.onkeydown = (ev) => {
      ev.stopPropagation();
      if (ev.key === "Enter") { ev.preventDefault(); commit(true); }
      else if (ev.key === "Escape") { ev.preventDefault(); commit(false); }
    };
    inp.onblur = () => commit(true);
    textEl.replaceWith(inp);
    inp.focus();
    inp.select();
  };
  box.querySelectorAll(".queue-item .queue-edit-btn").forEach((btn) => {
    btn.onclick = () => startInlineQueueEdit(btn.closest(".queue-item"));
  });
  box.querySelectorAll(".queue-item .queue-text").forEach((el) => {
    el.ondblclick = () => startInlineQueueEdit(el.closest(".queue-item"));
    el.title = "Düzenlemek için çift tıkla veya kalem simgesine bas";
  });
  box.querySelectorAll(".queue-item .queue-del-btn").forEach((btn) => {
    btn.onclick = () => {
      const qid = btn.closest(".queue-item")?.dataset.qid;
      if (!qid) return;
      const prev = state.queuedPrompts.slice();
      renderQueue(prev.filter((q) => q.id !== qid));
      fetch(`/api/queue/${encodeURIComponent(qid)}`, { method: "DELETE" })
        .then((r) => { if (!r.ok) throw new Error("Kuyruk öğesi silinemedi."); })
        .catch((err) => {
          renderQueue(prev);
          appendNotice("error", err.message);
        });
    };
  });
}

function setRunning(flag) {
  state.running = Boolean(flag);
  const stopBtn = $("stopBtn");
  stopBtn.hidden = !state.running;
  stopBtn.disabled = false;
  stopBtn.title = "Durdur";
  const sendBtn = $("sendBtn");
  if (sendBtn) {
    sendBtn.hidden = false;
    sendBtn.classList.toggle("queue-mode", state.running);
    sendBtn.title = state.running ? "Sıraya Ekle (Enter)" : "Gönder (Enter)";
    sendBtn.innerHTML = state.running ? SVG.queueAdd : SVG.sendArrow;
  }
  const promptEl = $("promptInput");
  if (promptEl && state.serverState) {
    promptEl.placeholder = state.serverState.image_mode
      ? "Görsel Modu aktif — ne çizmek istediğini yaz (metinsiz direkt görsel üretilir)..."
      : state.serverState.plan_mode
        ? "Plan Modu aktif — ajan önce salt-okunur araştırıp Uygulama Planı sunacak..."
        : state.running
          ? "Çalışıyor — yeni mesaj yazarsan sıraya eklenir..."
          : "Bir görev yaz, dosya/görsel sürükle veya '/' komutu kullan...";
  }
  const sleepBtn = $("sleepToggleBtn");
  if (sleepBtn) sleepBtn.disabled = state.running;
  if (!state.running) stopLiveDock();
  if ($("ctxPopover") && !$("ctxPopover").hidden) {
    const u = state.lastUsage || state.serverState?.usage;
    if (u) renderContextPopover(u);
  }
  scheduleTelemetry();
}

function updateDrawerBackdrop() {
  const bd = $("drawerBackdrop");
  if (!bd) return;
  const mobile = window.innerWidth <= 980;
  const sideOpen = !$("sidebar").classList.contains("collapsed");
  const inspOpen = !$("inspector").hidden;
  bd.hidden = !(mobile && (sideOpen || inspOpen));
}

function setInspectorTab(tabName, forceOpen = false) {
  const insp = $("inspector");
  const isSame = state.inspectorTab === tabName && !insp.hidden;
  if (isSame && !forceOpen) {
    insp.hidden = true;
    state.inspectorTab = null;
  } else {
    state.inspectorTab = tabName;
    insp.hidden = false;
    $("panePlan").hidden = tabName !== "plan";
    $("paneScreen").hidden = tabName !== "screen";
    $("paneMcp").hidden = tabName !== "mcp";
    const titles = { plan: "Görev Planı & Alt Ajanlar", screen: "Cihaz Ekranı & Vision", mcp: "MCP Araçları" };
    $("inspectorTitle").textContent = titles[tabName] || "";
  }
  document.querySelectorAll(".insp-tab").forEach((btn) => {
    btn.classList.toggle("active", !insp.hidden && btn.dataset.tab === state.inspectorTab);
  });
  updateDrawerBackdrop();
}

const IMAGE_DIM_LABELS = {
  auto: "Kaynak / 1024 × 1024",
  "1:1": "1024 × 1024",
  "9:16": "736 × 1280",
  "16:9": "1280 × 736",
  "3:4": "896 × 1152",
  "4:3": "1152 × 896",
  "2:3": "832 × 1216",
  "3:2": "1216 × 832",
  "21:9": "1344 × 576",
};

const IMAGE_MODEL_META = {
  noctq_v4: { short: "NoctQ V4", hint: "Referansa sadık", foot: "NoctQ V4 · Referans kimliği ve anatomiye en sadık mod" },
  moss: { short: "MOSS", hint: "Uncensored LoRA", foot: "MOSS SFT + NSFW LoRA · Ölçeklendirilmiş referans & serbest stil" },
  auto: { short: "Oto", hint: "NoctQ Öncelikli", foot: "Otomatik · Varsayılan olarak NoctQ V4 kullanılır" },
};

function renderImageModelsGrid(selectedModel) {
  const grid = $("imgModelGrid");
  if (!grid) return;
  const models = state.serverState?.image_gen?.models;
  if (!Array.isArray(models) || !models.length) return;
  const availModels = models.filter((m) => m.available !== false);
  const shown = availModels.length ? availModels : models;
  const cur = selectedModel || state.serverState?.image_model || "noctq_v4";
  grid.innerHTML = shown.map((m) => {
    const id = String(m.id || "");
    const active = id === cur;
    const sub = m.kind === "checkpoint"
      ? `${m.size_gb ? m.size_gb + " GB · " : ""}Checkpoint`
      : m.kind === "diffusion"
        ? `${m.size_gb ? m.size_gb + " GB · " : ""}UNET`
        : (id === "noctq_v4" ? "Sadık & Net" : id === "moss" ? "SFT + LoRA" : "NoctQ Öncelik");
    return (
      `<button type="button" class="img-model-card${active ? " active" : ""}" data-img-model="${escHtml(id)}" title="${escHtml(m.desc || m.label || id)}">` +
      `<strong>${escHtml(m.label || id)}</strong>` +
      `<span>${escHtml(sub)}</span>` +
      `</button>`
    );
  }).join("");
  grid.querySelectorAll(".img-model-card").forEach((btn) => {
    btn.onclick = () => {
      const m = btn.dataset.imgModel || "noctq_v4";
      syncImageStudioUI(state.serverState?.image_aspect || "auto", Number($("imgStepsRange")?.value || 24), m);
      updateConfig({ image_model: m });
    };
  });
}

function syncImageStudioUI(aspect, steps, imageModel) {
  const asp = aspect || "auto";
  const st = Number(steps || 24);
  const im = imageModel || state.serverState?.image_model || "noctq_v4";
  const list = state.serverState?.image_gen?.models || [];
  const dynMeta = list.find((x) => x.id === im);
  const meta = IMAGE_MODEL_META[im] || (dynMeta
    ? { short: dynMeta.short || dynMeta.label || im, hint: dynMeta.desc || "Özel model", foot: `${dynMeta.label || im} · ${dynMeta.desc || "ComfyUI özel model"}` }
    : IMAGE_MODEL_META.noctq_v4);
  renderImageModelsGrid(im);
  if ($("imgSettingsLabel")) {
    $("imgSettingsLabel").textContent = `${meta.short} · ${asp === "auto" ? "Oto" : asp} · ${st}`;
  }
  if ($("imgModelHint")) $("imgModelHint").textContent = meta.hint;
  if ($("imgPopFoot")) $("imgPopFoot").textContent = meta.foot;
  if ($("imgBtnAspectGlyph")) {
    $("imgBtnAspectGlyph").className = `ar-mini-glyph ar-${asp.replace(":", "-")}`;
  }
  if ($("imgDimHint")) {
    $("imgDimHint").textContent = IMAGE_DIM_LABELS[asp] || "1024 × 1024";
  }
  if ($("imgStepsBadge")) $("imgStepsBadge").textContent = `${st} adım`;
  if ($("imgStepsRange")) $("imgStepsRange").value = String(st);
  document.querySelectorAll("#imgAspectGrid .ar-card").forEach((b) => {
    b.classList.toggle("active", b.dataset.aspect === asp);
  });
  document.querySelectorAll("#imgStepsPresets .step-pre-btn").forEach((b) => {
    b.classList.toggle("active", Number(b.dataset.steps) === st);
  });
}

let _audiocppPollTimer = null;

function _stopAudiocppPoll() {
  if (_audiocppPollTimer) {
    clearTimeout(_audiocppPollTimer);
    _audiocppPollTimer = null;
  }
}

function _fmtBytesShort(bytes) {
  const n = Number(bytes || 0);
  if (n >= 1024 ** 3) return `${(n / (1024 ** 3)).toFixed(2)} GB`;
  if (n >= 1024 ** 2) return `${(n / (1024 ** 2)).toFixed(1)} MB`;
  if (n >= 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${Math.max(0, n)} B`;
}

function _fmtEtaShort(sec) {
  const s = Math.max(0, Math.floor(Number(sec || 0)));
  if (s <= 0) return "";
  if (s < 60) return `~${s} sn`;
  if (s < 3600) return `~${Math.ceil(s / 60)} dk`;
  const h = Math.floor(s / 3600);
  const m = Math.ceil((s % 3600) / 60);
  return `~${h} sa ${m} dk`;
}

function renderAudiocppInstallState(inst) {
  const wrap = $("audiocppProgressWrap");
  const fill = $("audiocppProgressFill");
  const txt = $("audiocppProgressText");
  const actions = $("audiocppActions");
  if (!wrap || !fill || !txt) return;
  if (inst && inst.active) {
    wrap.hidden = false;
    if (actions) actions.hidden = true;
    const pct = Math.max(0, Math.min(100, Number(inst.percent || 0)));
    fill.style.width = `${Math.max(2, pct)}%`;
    const totalPkg = Number(inst.total_package_bytes || 0);
    const donePkg = Number(inst.downloaded_package_bytes || 0);
    const spd = Number(inst.speed_bps || 0);
    const eta = _fmtEtaShort(inst.eta_seconds);
    if (inst.stage === "scanning") {
      txt.textContent = "Dosya boyutları hesaplanıyor...";
    } else if (totalPkg > 0) {
      const bits = [`${pct.toFixed(1)}%`, `${_fmtBytesShort(donePkg)} / ${_fmtBytesShort(totalPkg)}`];
      if (spd > 1024) bits.push(`${(spd / (1024 ** 2)).toFixed(1)} MB/s`);
      if (eta) bits.push(eta);
      txt.textContent = bits.join(" · ");
      txt.title = inst.current_file ? `${inst.file_index}/${inst.file_count} · ${inst.current_file}` : "";
    } else {
      const cur = inst.current_file ? `${inst.file_index}/${inst.file_count} · ${inst.current_file}` : (inst.stage || "Başlatılıyor...");
      txt.textContent = `${pct.toFixed(1)}% · ${cur}`;
    }
  } else {
    wrap.hidden = true;
    if (inst && inst.stage === "error" && inst.error) {
      appendNotice("error", `audio.cpp indirme hatası: ${inst.error}`);
    }
  }
}

async function pollAudiocppInstall() {
  _stopAudiocppPoll();
  try {
    const res = await fetch("/api/media/audiocpp/status").then((r) => r.json());
    if (!res?.ok) return;
    renderAudiocppInstallState(res.install);
    if (res.install?.active) {
      _audiocppPollTimer = setTimeout(pollAudiocppInstall, 1000);
    } else if (res.install?.stage === "completed") {
      await refreshMediaModels();
      appendNotice("info", "audio.cpp modeli indirildi ve seçime hazır.");
    } else if (state.serverState) {
      syncMusicModelSelects(state.serverState.music_gen, state.serverState.music_model, state.serverState.music_lm_model);
    }
  } catch {
    // ignore transient poll errors
  }
}

async function startAudiocppInstall(packageId) {
  try {
    const resp = await fetch("/api/media/audiocpp/install", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ package_id: packageId }),
    });
    const res = await resp.json();
    if (res?.install?.active) {
      renderAudiocppInstallState(res.install);
      pollAudiocppInstall();
      return;
    }
    if (!res?.ok) {
      appendNotice("error", res?.error || "audio.cpp indirme başlatılamadı.");
      return;
    }
    renderAudiocppInstallState(res.install);
    pollAudiocppInstall();
  } catch (err) {
    appendNotice("error", `audio.cpp indirme hatası: ${err.message}`);
  }
}

async function cancelAudiocppInstall() {
  try {
    await fetch("/api/media/audiocpp/cancel", { method: "POST" });
    _stopAudiocppPoll();
    if ($("audiocppProgressWrap")) $("audiocppProgressWrap").hidden = true;
    if ($("audiocppActions")) $("audiocppActions").hidden = false;
  } catch {
    // ignore
  }
}

function _fmtMusicModelDisplay(m) {
  if (!m) return { title: "Varsayılan", sub: "", tag: "Oto", tagCls: "auto" };
  if (m.engine === "audiocpp" || String(m.id || "").startsWith("audiocpp:")) {
    const raw = String(m.label || m.id || "");
    const title = raw.replace(/\s*\([^)]*\)\s*$/, "").trim() || raw;
    const pkg = String(m.package_id || "");
    const quantMatch = pkg.match(/(q4_k|q4_0|q8_0|bf16|f16)/i);
    const bits = [];
    if (quantMatch) bits.push(quantMatch[1].toUpperCase());
    if (m.size_gb) bits.push(`${Number(m.size_gb).toFixed(1)} GB`);
    return { title, sub: bits.join(" · ") || "GGUF paketi", tag: "audio.cpp", tagCls: "ac" };
  }
  return {
    title: String(m.label || m.id || ""),
    sub: m.kind === "lm" ? "5Hz LM" : "DiT checkpoint",
    tag: "ACE-Step",
    tagCls: "",
  };
}

function _shortMusicPillLabel(musicModel) {
  const s = String(musicModel || "");
  if (!s) return "";
  if (s.startsWith("audiocpp:")) {
    const acList = state.serverState?.music_gen?.audiocpp?.models || [];
    const rec = acList.find((x) => x.id === s);
    if (rec) {
      return _fmtMusicModelDisplay(rec).title.replace(/MiniMax Music\s*/i, "MiniMax ").slice(0, 14);
    }
    return s.slice(9).replace(/-GGUF$/i, "").replace(/MiniMax-Music/i, "MiniMax ").slice(0, 14);
  }
  return s.replace(/^acestep-/i, "").slice(0, 14);
}

function renderMusicModelGrid(musicGen, selectedDit) {
  const grid = $("musicModelGrid");
  if (!grid) return;
  const ditList = Array.isArray(musicGen?.dit_models) ? musicGen.dit_models : [];
  const acList = Array.isArray(musicGen?.audiocpp?.models) ? musicGen.audiocpp.models : [];
  const selVal = selectedDit || "";
  const autoTarget = ditList[0]?.id || (acList[0] ? _fmtMusicModelDisplay(acList[0]).title : "varsayılan");
  const card = (id, title, sub, tag, tagCls, active) => (
    `<button type="button" class="music-model-card${active ? " active" : ""}" role="option" aria-selected="${active ? "true" : "false"}" data-music-model="${escHtml(id)}">` +
    `<div class="music-model-card-info"><strong>${escHtml(title)}</strong><span>${escHtml(sub)}</span></div>` +
    `<span class="music-engine-tag${tagCls ? " " + tagCls : ""}">${escHtml(tag)}</span>` +
    `</button>`
  );
  let html = card("", "Otomatik", autoTarget, "Oto", "auto", selVal === "");
  if (ditList.length) {
    html += `<div class="music-model-group-label">ACE-Step 1.5</div>`;
    html += ditList.map((m) => {
      const d = _fmtMusicModelDisplay(m);
      return card(m.id, d.title, d.sub, d.tag, d.tagCls, selVal === m.id);
    }).join("");
  }
  if (acList.length) {
    html += `<div class="music-model-group-label">audio.cpp (GGUF)</div>`;
    html += acList.map((m) => {
      const d = _fmtMusicModelDisplay(m);
      return card(m.id, d.title, d.sub, d.tag, d.tagCls, selVal === m.id);
    }).join("");
  }
  grid.innerHTML = html;
  grid.querySelectorAll(".music-model-card").forEach((btn) => {
    btn.onclick = () => {
      const m = btn.dataset.musicModel || "";
      syncMusicStudioUI(state.serverState?.music_genre, state.serverState?.music_vocal_mode, state.serverState?.music_length, m, state.serverState?.music_lm_model);
      updateConfig({ music_model: m });
    };
  });
}

function syncMusicModelSelects(musicGen, selectedDit, selectedLm) {
  const lmSel = $("musicLmModelSelect");
  const lmSec = $("musicLmSection");
  const panel = $("audiocppStatusPanel");
  const badge = $("audiocppRuntimeBadge");
  const hint = $("musicExtAudioHint");
  const actions = $("audiocppActions");
  const bf16Btn = $("audiocppInstallBf16Btn");
  const lmList = Array.isArray(musicGen?.lm_models) ? musicGen.lm_models : [];
  const acInfo = musicGen?.audiocpp || {};
  const acRt = acInfo?.runtime || {};
  const acList = Array.isArray(acInfo?.models) ? acInfo.models : [];
  const extList = Array.isArray(musicGen?.external_audio) ? musicGen.external_audio : [];
  const selVal = selectedDit || "";
  const isAcSelected = selVal.startsWith("audiocpp:");

  renderMusicModelGrid(musicGen, selVal);
  if (lmSec) lmSec.hidden = isAcSelected;
  if (lmSel) {
    lmSel.innerHTML = `<option value="">Otomatik</option>` +
      lmList.map((m) => `<option value="${escHtml(m.id)}">${escHtml(m.label || m.id)}</option>`).join("");
    lmSel.value = selectedLm || "";
  }
  if (panel) {
    const showPanel = Boolean(acRt.installed || acList.length || extList.length);
    panel.hidden = !showPanel;
    if (badge) {
      badge.classList.toggle("ok", Boolean(acRt.installed));
      badge.textContent = acRt.installed
        ? `audio.cpp · ${String(acRt.backend || "cpu").toUpperCase()} hazır (${acList.length} paket)`
        : "audio.cpp kurulu değil";
    }
    const incSupported = extList.filter((x) => x.supported && !x.complete);
    const incOther = extList.filter((x) => !x.supported);
    if (hint) {
      if (incSupported.length) {
        hint.hidden = false;
        const first = incSupported[0];
        hint.textContent = `${first.label}: ${first.reason || "Eksik bileşenler var."}`;
      } else if (incOther.length) {
        hint.hidden = false;
        hint.textContent = `Uyumsuz ses GGUF: ${incOther.map((x) => `${x.label} (${x.arch})`).join(", ")}`;
      } else {
        hint.hidden = true;
        hint.textContent = "";
      }
    }
    const instActive = Boolean(acInfo?.install?.active);
    if (instActive) {
      renderAudiocppInstallState(acInfo.install);
      if (!_audiocppPollTimer) pollAudiocppInstall();
    }
    if (actions) {
      const hasMissingMinimax = incSupported.some((x) => x.family === "minimax_music3");
      const hasBf16Loose = incSupported.some((x) => String(x.label || "").toLowerCase().includes("bf16"));
      actions.hidden = !(acRt.installed && hasMissingMinimax && !instActive);
      if (bf16Btn) bf16Btn.hidden = !hasBf16Loose;
    }
  }
}

async function refreshMediaModels() {
  try {
    const res = await fetch("/api/media/models").then((r) => r.json());
    if (res?.ok && state.serverState) {
      state.serverState.image_gen = res.image_gen;
      state.serverState.music_gen = res.music_gen;
      syncComposerMenus(state.serverState);
      syncImageStudioUI(state.serverState.image_aspect || "auto", state.serverState.image_steps || 24, state.serverState.image_model || "noctq_v4");
      const acCnt = (res.music_gen?.audiocpp_models || []).length;
      appendNotice("info", `Modeller yenilendi · Görsel: ${(res.image_gen?.models || []).filter((m) => m.available !== false).length} | ACE-Step: ${(res.music_gen?.dit_models || []).length} DiT / ${(res.music_gen?.lm_models || []).length} LM | audio.cpp: ${acCnt}`);
    }
  } catch (err) {
    appendNotice("error", `Model tarama hatası: ${err.message}`);
  }
}

function syncMusicStudioUI(genre, vocalMode, length, musicModel, musicLmModel) {
  const g = genre || "";
  const v = vocalMode || "";
  const ln = length || "";
  const genreLabels = {
    pop: "Pop", rock: "Rock", anatolian_rock: "Anadolu Rock", arabesque: "Arabesque",
    edm: "EDM", lofi: "Lo-fi", jazz: "Jazz", ballad: "Ballad", cinematic: "Cinematik", custom: "Özel",
  };
  const lenLabels = { short: "30 sn", standard: "90 sn", long: "180 sn" };
  const ditShort = _shortMusicPillLabel(musicModel);
  if ($("musicSettingsLabel")) {
    const parts = [ditShort, genreLabels[g] || "Oto", lenLabels[ln] || "Oto"].filter(Boolean);
    $("musicSettingsLabel").textContent = parts.join(" · ");
  }
  if ($("musicGenreSelect")) $("musicGenreSelect").value = g;
  syncMusicModelSelects(state.serverState?.music_gen, musicModel ?? state.serverState?.music_model, musicLmModel ?? state.serverState?.music_lm_model);
  document.querySelectorAll("#musicVocalGroup .seg-item").forEach((b) => {
    b.classList.toggle("active", (b.dataset.vocal || "") === v);
  });
  document.querySelectorAll("#musicLengthGroup .seg-item").forEach((b) => {
    b.classList.toggle("active", (b.dataset.len || "") === ln);
  });
}

function syncComposerMenus(s) {
  if (!s) return;
  const isImg = Boolean(s.image_mode);
  const isMusic = !isImg && Boolean(s.music_mode);
  const isPlan = !isImg && !isMusic && Boolean(s.plan_mode);
  const isSkydive = !isImg && !isMusic && !isPlan && Boolean(s.skydive_mode);
  const isAsk = !isImg && !isMusic && !isPlan && !isSkydive && s.agent_mode === "ask";
  const modeKey = isImg ? "image" : isMusic ? "music" : isPlan ? "plan" : isSkydive ? "skydive" : isAsk ? "ask" : "build";
  const modeLabels = { build: "Build", ask: "Ask", plan: "Plan", image: "Görsel", music: "Müzik", skydive: "Skydive" };
  if ($("modeBtnLabel")) $("modeBtnLabel").textContent = modeLabels[modeKey];
  if ($("modeMenuBtn")) {
    $("modeMenuBtn").classList.toggle("is-ask", isAsk);
    $("modeMenuBtn").classList.toggle("is-plan", isPlan);
    $("modeMenuBtn").classList.toggle("is-image", isImg);
    $("modeMenuBtn").classList.toggle("is-music", isMusic);
    $("modeMenuBtn").classList.toggle("is-skydive", isSkydive);
  }
  if ($("chipBuildMode")) $("chipBuildMode").classList.toggle("active", modeKey === "build");
  if ($("chipAskMode")) $("chipAskMode").classList.toggle("active", modeKey === "ask");
  if ($("chipPlanMode")) $("chipPlanMode").classList.toggle("active", modeKey === "plan");
  if ($("chipImageMode")) $("chipImageMode").classList.toggle("active", modeKey === "image");
  if ($("chipMusicMode")) $("chipMusicMode").classList.toggle("active", modeKey === "music");
  if ($("chipSkydiveMode")) $("chipSkydiveMode").classList.toggle("active", modeKey === "skydive");
  if ($("chipImageModeSub")) {
    const imgAvail = (s.image_gen?.models || []).filter((m) => m.available !== false && m.id !== "auto");
    const customCnt = Number(s.image_gen?.custom_count || 0);
    $("chipImageModeSub").textContent = imgAvail.length
      ? `${imgAvail.length} model hazır${customCnt > 0 ? ` (+${customCnt} özel)` : ""}`
      : "Kurulu görsel modeli yok";
  }
  if ($("chipMusicModeSub")) {
    const musicReady = Boolean(s.music_gen?.ready);
    const ditCnt = (s.music_gen?.dit_models || []).length;
    const lmCnt = (s.music_gen?.lm_models || []).length;
    const acCnt = (s.music_gen?.audiocpp_models || []).length;
    if (musicReady) {
      const parts = [];
      if (ditCnt) parts.push(`${ditCnt} DiT · ${lmCnt} LM`);
      if (acCnt) parts.push(`${acCnt} audio.cpp`);
      $("chipMusicModeSub").textContent = `${parts.join(" + ")} hazır`;
    } else {
      $("chipMusicModeSub").textContent = "Kurulu model yok — mağazada ara";
    }
  }
  if ($("imgSettingsWrap")) $("imgSettingsWrap").hidden = !isImg;
  if ($("musicSettingsWrap")) $("musicSettingsWrap").hidden = !isMusic;
  if ($("skydiveSettingsWrap")) $("skydiveSettingsWrap").hidden = !isSkydive;
  syncMusicStudioUI(s.music_genre, s.music_vocal_mode, s.music_length, s.music_model, s.music_lm_model);
  if (s.skydive_config) syncSkydiveSettingsUI(s.skydive_config, null);
  syncSkydiveBanner(Boolean(s.skydive_active), Boolean(s.skydive_paused), "");

  const hasYolo = Boolean(s.yolo);
  const hasAdbTool = Boolean(s.allow_adb) && Boolean(s.optional_services?.adb);
  if ($("chipThinking")) $("chipThinking").classList.toggle("active", Boolean(s.enable_thinking));
  if ($("chipYolo")) $("chipYolo").classList.toggle("active", hasYolo);
  if ($("chipShell")) $("chipShell").classList.toggle("active", Boolean(s.allow_shell));
  if ($("chipAdb")) $("chipAdb").classList.toggle("active", Boolean(s.allow_adb));
  if ($("toolsYoloDot")) $("toolsYoloDot").hidden = !hasYolo;
  if ($("toolsMenuBtn")) $("toolsMenuBtn").classList.toggle("has-yolo", hasYolo);
  if ($("toolsBtnLabel")) $("toolsBtnLabel").textContent = hasYolo ? "YOLO" : "Araçlar";
  if ($("btnScreenAnalyze")) $("btnScreenAnalyze").hidden = !hasAdbTool;
  if ($("tabBtnScreen")) $("tabBtnScreen").hidden = !hasAdbTool;
  if (!hasAdbTool && state.inspectorTab === "screen") {
    $("inspector").hidden = true;
    state.inspectorTab = null;
    document.querySelectorAll(".insp-tab").forEach((b) => b.classList.remove("active"));
    updateDrawerBackdrop();
  }
}

function applyServerState(s) {
  const nextBootId = String(s.boot_id || "");
  if (state.bootId && nextBootId && nextBootId !== state.bootId) {
    state.bootId = nextBootId;
    if (!s.running) {
      setTimeout(() => window.location.reload(), 180);
      return;
    }
    state.historyRestored = false;
  }
  if (nextBootId) state.bootId = nextBootId;
  state.serverState = s;
  state.passive = Boolean(s.passive_mode);
  const trayKey = `${s.running ? 1 : 0}:${s.passive_mode ? 1 : 0}`;
  if (state._lastTrayKey !== trayKey) {
    state._lastTrayKey = trayKey;
    window.pywebview?.api?.set_tray_hint?.(Boolean(s.running), Boolean(s.passive_mode), "");
  }
  if ($("passiveBadge")) $("passiveBadge").hidden = !state.passive;
  if ($("idleSleepSelect") && s.idle_sleep_sec !== undefined) {
    $("idleSleepSelect").value = String(s.idle_sleep_sec);
  }
  const sleepBtn = $("sleepToggleBtn");
  if (sleepBtn) {
    sleepBtn.textContent = state.passive ? "Uyandır" : "Pasife Al";
    sleepBtn.classList.toggle("wake", state.passive);
    sleepBtn.disabled = Boolean(s.running);
  }
  if (state.passive) {
    $("routerDot").className = "dot passive";
    $("routerStatusText").textContent = "Pasif (Uyku Modu)";
    $("ensureRouterBtn").hidden = true;
    $("gpuNameText").textContent = "GPU Beklemede";
    $("vramNumbers").textContent = "0 VRAM · Uyku";
    $("vramBar").style.width = "0%";
  }
  setRunning(Boolean(s.running));
  renderQueue(s.queued_prompts || []);
  if (!s.running) $("liveStepBadge").hidden = true;
  const nextCid = String(s.conversation_id || "");
  if (state.conversationId && nextCid && nextCid !== state.conversationId) {
    state.activeTurn = null;
    state.subagentRefs.clear();
    state.historyRestored = false;
    $("timeline").querySelectorAll(".msg-user, .agent-turn, .notice-line").forEach((n) => n.remove());
    if ($("heroEmpty")) $("heroEmpty").hidden = false;
  }
  state.conversationId = nextCid;
  if (!state.historyRestored && !$("timeline").querySelector(".msg-user, .agent-turn")) {
    restoreHistory(s.history);
  } else {
    state.historyRestored = true;
  }

  const labels = { folder: "KLASÖR", file: "DOSYA", unrestricted: "SERBEST" };
  $("scopeModeBadge").textContent = labels[s.scope_mode] || "KLASÖR";
  $("activeTargetName").textContent = s.target_name || s.target;
  $("activeTargetPath").textContent = s.target;
  $("activeTargetPath").title = s.target;
  $("headerScopeLabel").textContent = s.target_name || s.target;
  $("scopeIconHost").innerHTML = s.scope_mode === "unrestricted" ? SVG.globe : (s.scope_mode === "file" ? SVG.file : SVG.folder);

  document.querySelectorAll("#scopeTabs .seg-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.scope === s.scope_mode);
  });

  const rec = $("recentTargetsList");
  rec.innerHTML = (s.recent_targets || [])
    .slice(0, 5)
    .map((p) => {
      const name = p.split(/[/\\]/).filter(Boolean).pop() || p;
      return `<button class="recent-item" data-path="${escHtml(p)}" title="${escHtml(p)}">${SVG.folder}<span>${escHtml(name)}</span></button>`;
    })
    .join("");
  rec.querySelectorAll(".recent-item").forEach((b) => {
    b.onclick = () => updateConfig({ target: b.dataset.path, unrestricted: false });
  });

  $("modelBtnLabel").textContent = modelDisplayName(s.model, true);
  if ($("modelPopover") && !$("modelPopover").hidden) {
    renderModelPopover(s.models || [], s.model, $("modelSearchInput")?.value || "");
  }
  if (s.usage) renderUsagePill(s.usage);
  if (s.optional_services) {
    const hasComfy = Boolean(s.optional_services.comfyui);
    const hasAdb = Boolean(s.optional_services.adb);
    if ($("chipImageMode")) $("chipImageMode").hidden = !hasComfy;
    if ($("chipAdb")) $("chipAdb").hidden = !hasAdb;
  }
  if (s.needs_onboarding && !state.onboardingDismissed && localStorage.getItem("localai_onboarding_done") !== "1" && $("onboardingModal")) {
    $("onboardingModal").hidden = false;
    fetch("/api/hardware").then((r) => r.json()).then((d) => {
      if (d?.hardware && $("onboardHwSummary")) {
        const g = d.hardware.gpu || {};
        $("onboardHwSummary").textContent = `GPU: ${g.name || "CPU"} (${g.vram_total_gb || 0} GB VRAM) · RAM: ${d.hardware.ram_total_gb} GB · Boş Disk: ${d.hardware.disk_free_gb} GB`;
      }
    }).catch(() => {});
  }

  syncComposerMenus(s);
  syncImageStudioUI(s.image_aspect || "auto", s.image_steps || 24, s.image_model || "noctq_v4");
  $("promptInput").placeholder = s.image_mode
    ? "Görsel Modu aktif — ne çizmek istediğini yaz (metinsiz direkt görsel üretilir)..."
    : s.music_mode
      ? "Müzik Modu aktif — nasıl bir şarkı, tür veya beat istediğini yaz..."
      : s.skydive_mode
        ? "Skydive aktif — bilgisayarda ne yapmamı istersin? (Esc×2 durdurur)"
        : s.plan_mode
          ? "Plan Modu aktif — ajan önce salt-okunur araştırıp Uygulama Planı sunacak..."
          : state.running
            ? "Çalışıyor — yeni mesaj yazarsan sıraya eklenir..."
            : "Bir görev yaz, dosya/görsel sürükle veya '/' komutu kullan...";
  $("toggleConfirmEdit").checked = Boolean(s.confirm_edit);

  const mcpFp = JSON.stringify((s.mcp?.servers || []).map((x) => [x.name, x.connected, x.tool_count, x.error]));
  if (state._lastMcpFp !== mcpFp) {
    state._lastMcpFp = mcpFp;
    renderMcpInline(s.mcp);
  }
  const convFp = JSON.stringify([s.conversation_id, s.running_conv_ids || [], (s.conversations || []).map((c) => [c.id, c.title, c.updated_at, c.running ? 1 : 0])]);
  if (state._lastConvFp !== convFp) {
    state._lastConvFp = convFp;
    renderConversationsList(s.conversations || []);
  }
  if (s.plan_steps) renderPlan(s.plan_steps);
  if (Array.isArray(s.subagents)) renderSubagentMonitor(s.subagents);
  const scrFp = s.last_screen ? `${s.last_screen.url || ""}:${s.last_screen.ts || ""}` : "";
  if (state._lastScrFp !== scrFp) {
    state._lastScrFp = scrFp;
    updateScreenPreview(s.last_screen || null);
  }
  const rb = $("resumeBanner");
  if (rb) {
    const ist = s.interrupted_state;
    const showRes = !s.running && Boolean(ist && ist.active);
    rb.hidden = !showRes;
    if (showRes) {
      $("resumeBannerTitle").textContent = `Yarım kalan görev (${ist.last_step ? `Adım ${ist.last_step}` : "duraklatıldı"})`;
      $("resumeBannerSub").textContent = ist.reason || "Kaldığın adımdan sıfırdan başlamadan devam et.";
    }
  }
}

function renderConversationsList(convs) {
  $("convCountBadge").textContent = String(convs.length);
  const searchEl = $("convSearchInput");
  searchEl.hidden = convs.length < 4;
  const q = (searchEl.value || "").trim().toLowerCase();
  const filtered = q
    ? convs.filter((c) => (c.title || "").toLowerCase().includes(q) || (c.target_name || "").toLowerCase().includes(q))
    : convs;

  const box = $("conversationsList");
  if (!filtered.length) {
    box.innerHTML = `<div class="empty-state" style="padding:8px 4px">Kayıtlı sohbet henüz yok.</div>`;
    return;
  }

  box.innerHTML = filtered
    .map((c) => {
      const dt = new Date((c.updated_at || 0) * 1000);
      const timeStr = dt.toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
      const dateStr = dt.toLocaleDateString("tr-TR", { day: "2-digit", month: "2-digit" });
      return (
        `<div class="conv-item ${c.active ? "active" : ""} ${c.running ? "is-running" : ""}" data-cid="${escHtml(c.id)}">` +
        `${c.running ? `<span class="conv-running-dot" title="Arka planda çalışıyor"></span>` : SVG.chat}` +
        `<div class="conv-meta"><div class="conv-title">${escHtml(c.title)}</div>` +
        `<div class="conv-sub">${escHtml(c.target_name || "—")} · ${dateStr} ${timeStr}</div></div>` +
        `<div class="conv-actions">` +
        `<button class="conv-act-btn ren" type="button" title="Yeniden Adlandır">${SVG.edit}</button>` +
        `<button class="conv-act-btn del" type="button" title="Sohbeti Sil">${SVG.trash}</button>` +
        `</div></div>`
      );
    })
    .join("");

  box.querySelectorAll(".conv-item").forEach((row) => {
    const cid = row.dataset.cid;
    row.onclick = (e) => {
      if (e.target.closest(".conv-act-btn")) return;
      box.querySelectorAll(".conv-item.active").forEach((el) => el.classList.remove("active"));
      row.classList.add("active");
      postJson("/api/conversations/select", { id: cid }).catch((err) => appendNotice("error", err.message));
      if (window.innerWidth <= 980) {
        $("sidebar").classList.add("collapsed");
        $("expandSidebarBtn").hidden = false;
        updateDrawerBackdrop();
      }
    };
    row.querySelector(".ren").onclick = (e) => {
      e.stopPropagation();
      const titleEl = row.querySelector(".conv-title");
      if (!titleEl || titleEl.querySelector("input")) return;
      const curTitle = titleEl.textContent || "";
      const inp = document.createElement("input");
      inp.type = "text";
      inp.value = curTitle;
      inp.className = "conv-title-edit";
      inp.style.cssText = "width:100%;background:rgba(255,255,255,0.08);border:1px solid rgba(123,150,255,0.5);border-radius:6px;padding:1px 6px;color:inherit;font:inherit;outline:none;";
      let done = false;
      const finish = (save) => {
        if (done) return;
        done = true;
        const next = inp.value.trim();
        if (save && next && next !== curTitle) {
          titleEl.textContent = next;
          if (state.serverState?.conversations) {
            const c = state.serverState.conversations.find((x) => x.id === cid);
            if (c) c.title = next;
            state._lastConvFp = "";
          }
          postJson("/api/conversations/rename", { id: cid, title: next }).catch((err) => {
            titleEl.textContent = curTitle;
            appendNotice("error", err.message);
          });
        } else {
          titleEl.textContent = curTitle;
        }
      };
      inp.onclick = (ev) => ev.stopPropagation();
      inp.onkeydown = (ev) => {
        ev.stopPropagation();
        if (ev.key === "Enter") { ev.preventDefault(); finish(true); }
        else if (ev.key === "Escape") { ev.preventDefault(); finish(false); }
      };
      inp.onblur = () => finish(true);
      titleEl.textContent = "";
      titleEl.appendChild(inp);
      inp.focus();
      inp.select();
    };
    row.querySelector(".del").onclick = async (e) => {
      e.stopPropagation();
      const curTitle = row.querySelector(".conv-title").textContent || "Sohbet";
      openDeleteConvModal(cid, curTitle);
    };
  });
}

function renderMcpInline(mcp) {
  if (!mcp) return;
  $("navMcpCount").textContent = String(mcp.total_tools || 0);
  const host = $("mcpInlineList");
  host.innerHTML = (mcp.servers || [])
    .map(
      (srv) =>
        `<div class="mcp-card"><div class="mcp-card-top"><strong>${escHtml(srv.name)}</strong>` +
        (srv.connected
          ? `<span class="muted-stat" style="color:var(--mint)">${srv.tool_count} araç</span>`
          : `<button class="mini-action" data-connect="${escHtml(srv.name)}">Bağlan</button>`) +
        `</div><small>${escHtml(srv.target)}</small></div>`
    )
    .join("");
  host.querySelectorAll("button[data-connect]").forEach((btn) => {
    btn.onclick = () => connectMcpServer(btn.dataset.connect, btn);
  });
}

function renderPlan(steps) {
  if (state.serverState) state.serverState.plan_steps = steps;
  const badge = $("planTabBadge");
  if (!steps || !steps.length) {
    badge.hidden = true;
    $("planProgressBadge").textContent = "0/0";
    $("planProgressBar").style.width = "0%";
    $("planList").innerHTML = `<div class="empty-state">Çok adımlı görevlerde ajan planı burada otomatik oluşur.</div>`;
    return;
  }
  const doneCount = steps.filter((s) => s.status === "done").length;
  badge.hidden = false;
  badge.textContent = `${doneCount}/${steps.length}`;
  $("planProgressBadge").textContent = `${doneCount}/${steps.length}`;
  $("planProgressBar").style.width = `${Math.round((doneCount / steps.length) * 100)}%`;

  $("planList").innerHTML = steps
    .map((s) => {
      let icon = SVG.pendingCircle;
      let cls = s.status || "pending";
      if (s.status === "done") icon = SVG.checkCircle;
      else if (s.status === "failed") icon = SVG.errorCircle;
      else if (s.status === "in_progress") {
        // Show paused amber icon if the turn already ended without finishing this step
        icon = state.running ? SVG.activeCircle : SVG.pausedCircle;
      }
      return `<div class="plan-row ${escHtml(cls)}">${icon}<span>${escHtml(s.title)}</span></div>`;
    })
    .join("");
}

function renderSubagentMonitor(items) {
  const list = Array.isArray(items) ? items : [];
  const activeCount = list.filter((x) => x.status === "running" || String(x.status).includes("Çalışıyor")).length;
  $("subagentCountBadge").textContent = activeCount
    ? `${activeCount} aktif · ${list.length} havuz`
    : (list.length ? `${list.length} sıcak · 2 slot` : "2 slot hazır");
  if (!list.length) {
    $("subagentMonitor").innerHTML = `<div class="empty-state">Alt ajanlar başlatıldığında canlı durum ve sıcak hafıza burada izlenir.</div>`;
    return;
  }
  $("subagentMonitor").innerHTML = list
    .map((x) => {
      const isRun = x.status === "running" || String(x.status).includes("Çalışıyor");
      const statusTxt = isRun ? "Çalışıyor..." : (x.status === "error" ? "Hata" : "Hazır (hafızada)");
      const perms = ["okuma"];
      if (x.allow_write) perms.push("yazma");
      if (x.allow_shell) perms.push("shell");
      if (x.allow_adb) perms.push("adb");
      const meta = [
        x.id ? x.id : "",
        x.turns ? `${x.turns} tur` : "",
        x.elapsed != null ? `${x.elapsed}s` : "",
        perms.join("+"),
      ].filter(Boolean).join(" · ");
      return (
        `<div class="mcp-card">` +
        `<div class="mcp-card-top"><strong>${escHtml(x.role)}</strong><span class="muted-stat">${escHtml(statusTxt)}</span></div>` +
        `<div class="subagent-meta-line">${escHtml(meta || (x.subpath || "kök"))}</div>` +
        `</div>`
      );
    })
    .join("");
}

function updateScreenPreview(screen) {
  const img = $("liveScreenImg");
  if (!screen || (!screen.b64 && !screen.url)) {
    img.hidden = true;
    img.removeAttribute("src");
    $("screenPlaceholder").hidden = false;
    $("screenMeta").textContent = "ADB ekran görüntüsü bekleniyor";
    img.onclick = null;
    return;
  }
  img.src = screen.url || `data:${screen.mime};base64,${screen.b64}`;
  img.hidden = false;
  $("screenPlaceholder").hidden = true;
  $("screenMeta").textContent = screen.info || "Ekran yakalandı";
  img.onclick = () => openLightbox(img.src);
}

function scheduleTelemetry() {
  if (state.telemetryTimerId) {
    clearTimeout(state.telemetryTimerId);
    state.telemetryTimerId = null;
  }
  if (document.hidden || state.passive) return;
  const delayMs = state.running ? 5000 : 25000;
  state.telemetryTimerId = setTimeout(async () => {
    await refreshTelemetry();
    scheduleTelemetry();
  }, delayMs);
}

async function refreshTelemetry(force = false) {
  if (!force && (document.hidden || state.passive)) return;
  try {
    const res = await fetch(force ? "/api/telemetry?force=1" : "/api/telemetry");
    const data = await res.json();
    if (data.passive) {
      $("routerDot").className = "dot passive";
      $("routerStatusText").textContent = "Pasif (Uyku Modu)";
      $("ensureRouterBtn").hidden = true;
      $("gpuNameText").textContent = "GPU Beklemede";
      $("vramNumbers").textContent = "0 VRAM · Uyku";
      $("vramBar").style.width = "0%";
      return;
    }
    const dot = $("routerDot");
    const txt = $("routerStatusText");
    if (data.router?.online) {
      dot.className = "dot online";
      const loaded = (data.router.models || []).find((m) => m.status === "loaded");
      txt.textContent = loaded ? `Router · ${loaded.id.split("-")[0]}` : "Router Çevrimiçi (Boşta)";
      $("ensureRouterBtn").hidden = true;
    } else {
      dot.className = "dot offline";
      txt.textContent = "Router Kapalı";
      $("ensureRouterBtn").hidden = false;
    }
    if (data.gpu?.available) {
      const used = (data.gpu.vram_used_mb / 1024).toFixed(1);
      const tot = (data.gpu.vram_total_mb / 1024).toFixed(1);
      $("gpuNameText").textContent = `RTX 5070 · ${data.gpu.temp_c}°C`;
      $("vramNumbers").textContent = `${used} / ${tot} GB`;
      $("vramBar").style.width = `${Math.min(100, Math.round((data.gpu.vram_used_mb / data.gpu.vram_total_mb) * 100))}%`;
    }
  } catch {
    // ignore transient poll failure
  }
}

async function updateConfig(patch) {
  // Optimistic instant visual feedback on every toggle/chip/model click
  if (state.serverState) {
    const next = { ...state.serverState, ...patch };
    if ("agent_mode" in patch) next.plan_mode = patch.agent_mode === "plan";
    if ("plan_mode" in patch) {
      if (patch.plan_mode) { next.agent_mode = "plan"; next.image_mode = false; next.skydive_mode = false; }
      else if (next.agent_mode === "plan") next.agent_mode = "build";
    }
    if (patch.image_mode) { next.plan_mode = false; next.music_mode = false; next.skydive_mode = false; }
    if (patch.music_mode) { next.plan_mode = false; next.image_mode = false; next.skydive_mode = false; }
    if (patch.skydive_mode) { next.plan_mode = false; next.image_mode = false; next.music_mode = false; next.agent_mode = "build"; }
    if (patch.plan_mode) { next.image_mode = false; next.music_mode = false; next.skydive_mode = false; }
    state.serverState = next;
    syncComposerMenus(next);
    if ("confirm_edit" in patch && $("toggleConfirmEdit")) $("toggleConfirmEdit").checked = Boolean(patch.confirm_edit);
    if ("model" in patch && $("modelBtnLabel")) $("modelBtnLabel").textContent = modelDisplayName(patch.model, true);
  }
  try {
    await postJson("/api/config", patch);
  } catch (err) {
    appendNotice("error", err.message);
    if (state.serverState) applyServerState(state.serverState);
  }
}

function sendPrompt(customText = null) {
  const input = $("promptInput");
  const text = customText !== null ? customText : input.value.trim();
  const images = customText !== null ? [] : [...state.attachments];
  const pendingUploads = customText !== null ? false : state.fileAttachments.some((f) => f.status === "uploading");
  if (pendingUploads) {
    appendNotice("warn", "Dosyalar henüz yükleniyor, tamamlanınca tekrar gönderin.");
    return;
  }
  const files = customText !== null
    ? []
    : state.fileAttachments
        .filter((f) => f.status === "ready" && f.saved_name)
        .map(({ saved_name, name, url, size, size_label, ext, kind }) => ({ saved_name, name, url, size, size_label, ext, kind }));
  if (!text && !images.length && !files.length) return;
  if (!state.connected) {
    appendNotice("error", "WebSocket bağlantısı bekleniyor...");
    return;
  }

  if (customText === null) {
    input.value = "";
    input.style.height = "auto";
    state.attachments = [];
    state.fileAttachments = [];
    renderAttachments();
  }

  const isSlashOnly = !images.length && !files.length && text.startsWith("/") && text.toLowerCase() !== "/screen";
  if (!isSlashOnly && !state.running) {
    appendUserBubble(text, images, { pendingTurn: true, files });
    setRunning(true);
    const turn = ensureActiveTurn();
    updateTurnWorking(
      turn,
      state.passive ? "Pasif moddan uyandırılıyor & model hazırlanıyor..." : "Analiz ediliyor...",
      false
    );
    startLiveDock("Adım 1", state.passive ? "Model yükleniyor..." : "Görev başlatılıyor...");
  }
  if (window.localaiIde?.active && !isSlashOnly && text.includes("@")) {
    window.localaiIde.expandMentions(text)
      .then((expanded) => state.ws.send(JSON.stringify({ type: "run", prompt: expanded || text, images, files })))
      .catch(() => state.ws.send(JSON.stringify({ type: "run", prompt: text, images, files })));
    return;
  }
  state.ws.send(JSON.stringify({ type: "run", prompt: text, images, files }));
}

function renderAttachments() {
  const strip = $("attachmentsStrip");
  if (!state.attachments.length && !state.fileAttachments.length) {
    strip.hidden = true;
    strip.innerHTML = "";
    return;
  }
  strip.hidden = false;
  const imgHtml = state.attachments
    .map(
      (u, i) =>
        `<div class="attach-chip"><span class="attach-idx">${i + 1}</span><img src="${escHtml(u)}" alt="Ek"/><button data-rm-img="${i}" type="button" title="Kaldır">×</button></div>`
    )
    .join("");
  const fileHtml = state.fileAttachments
    .map((f, i) => {
      const badge = escHtml(fileBadgeText(f));
      const kind = escHtml(f.kind || "file");
      const name = escHtml(f.name || "dosya");
      const sub = f.status === "uploading"
        ? "Yükleniyor..."
        : f.status === "error"
          ? escHtml(f.error || "Yüklenemedi")
          : escHtml(f.size_label || fileSizeLabel(f.size));
      const cls = f.status === "uploading" ? "uploading" : f.status === "error" ? "error" : "";
      return (
        `<div class="attach-file-chip ${cls}" title="${name} · ${sub}">` +
        `<span class="file-ext-badge ${kind}">${badge}</span>` +
        `<div class="attach-file-meta"><strong>${name}</strong><span>${sub}</span></div>` +
        `<button data-rm-file="${i}" type="button" title="Kaldır">×</button></div>`
      );
    })
    .join("");
  strip.innerHTML = imgHtml + fileHtml;
  strip.querySelectorAll("button[data-rm-img]").forEach((btn) => {
    btn.onclick = () => {
      state.attachments.splice(Number(btn.dataset.rmImg), 1);
      renderAttachments();
    };
  });
  strip.querySelectorAll("button[data-rm-file]").forEach((btn) => {
    btn.onclick = () => {
      state.fileAttachments.splice(Number(btn.dataset.rmFile), 1);
      renderAttachments();
    };
  });
}

function addImageFiles(fileList) {
  for (const file of fileList) {
    if (!file.type.startsWith("image/")) continue;
    const reader = new FileReader();
    reader.onload = () => {
      if (state.attachments.length < 6) {
        state.attachments.push(String(reader.result));
        renderAttachments();
      }
    };
    reader.readAsDataURL(file);
  }
}

async function uploadFileAttachment(file) {
  if (state.fileAttachments.length >= 8) {
    appendNotice("warn", "Tek mesajda en fazla 8 dosya ekleyebilirsiniz.");
    return;
  }
  const m = String(file.name || "").match(/(\.[a-zA-Z0-9]+)$/);
  const entry = {
    id: `f_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
    name: file.name || "dosya",
    ext: m ? m[1].toLowerCase() : "",
    kind: "file",
    size: file.size || 0,
    size_label: fileSizeLabel(file.size || 0),
    status: "uploading",
  };
  state.fileAttachments.push(entry);
  renderAttachments();
  try {
    const fd = new FormData();
    fd.append("file", file, file.name || "dosya");
    const res = await fetch("/api/upload", { method: "POST", body: fd });
    const data = await res.json().catch(() => ({}));
    if (!res.ok || !data.ok || !data.file) {
      throw new Error(data.error || "Dosya yüklenemedi.");
    }
    const idx = state.fileAttachments.indexOf(entry);
    if (idx !== -1) {
      state.fileAttachments[idx] = { ...data.file, id: entry.id, status: "ready" };
      renderAttachments();
    }
  } catch (err) {
    const idx = state.fileAttachments.indexOf(entry);
    if (idx !== -1) {
      state.fileAttachments[idx] = { ...entry, status: "error", error: err.message || "Hata" };
      renderAttachments();
    }
    appendNotice("error", `${entry.name}: ${err.message || "Yüklenemedi."}`);
  }
}

function addAttachedFiles(fileList) {
  const imgs = [];
  for (const file of Array.from(fileList || [])) {
    if (file.type && file.type.startsWith("image/") && !/\.svg$/i.test(file.name || "")) {
      imgs.push(file);
    } else {
      uploadFileAttachment(file);
    }
  }
  if (imgs.length) addImageFiles(imgs);
}

function openConfirmModal(ev) {
  state.confirmId = ev.id;
  $("confirmTitle").textContent = ev.prompt || "İşlemi onaylıyor musunuz?";
  const d = ev.details || {};
  let meta = "";
  let code = "";
  if (d.kind === "shell") {
    meta = `PowerShell (${d.cwd || ""})`;
    code = d.command || "";
  } else if (d.kind === "edit" || d.kind === "write") {
    meta = `Dosya: ${d.path || d.filename || ""}`;
    code = d.diff || "";
  } else if (d.kind === "adb") {
    meta = "Canlı Emülatör / ADB";
    code = d.description || "";
  } else {
    code = JSON.stringify(d, null, 2);
  }
  $("confirmMeta").textContent = meta;
  $("confirmCode").textContent = code;
  $("confirmModal").hidden = false;
}

function sendConfirmDecision(approved, enableYolo = false) {
  if (!state.confirmId || !state.ws) return;
  state.ws.send(JSON.stringify({ type: "confirm_response", id: state.confirmId, approved, enable_yolo: enableYolo }));
  state.confirmId = null;
  $("confirmModal").hidden = true;
}

async function loadFsDir(path) {
  const res = await fetch(`/api/fs/list?path=${encodeURIComponent(path || "")}`);
  const data = await res.json();
  if (!res.ok) {
    appendNotice("error", data.error || "Klasör açılamadı");
    return;
  }
  state.fsCurrentPath = data.path || "";
  $("fsPathInput").value = state.fsCurrentPath || "Bilgisayar";
  $("fsUpBtn").disabled = data.parent === null;
  $("fsUpBtn").dataset.parent = data.parent || "";
  $("fsSelectDirBtn").disabled = !state.fsCurrentPath;

  const list = $("fsList");
  list.innerHTML = (data.entries || [])
    .map(
      (e) =>
        `<div class="fs-entry" data-path="${escHtml(e.path)}" data-dir="${e.is_dir}">` +
        `${e.is_dir ? SVG.folder : SVG.file}<span>${escHtml(e.name)}</span></div>`
    )
    .join("");
  list.querySelectorAll(".fs-entry").forEach((row) => {
    row.onclick = () => {
      if (row.dataset.dir === "true") loadFsDir(row.dataset.path);
      else previewFsFile(row.dataset.path);
    };
  });
}

async function previewFsFile(path) {
  state.fsSelectedFile = path;
  $("fsPreviewName").textContent = path.split(/[/\\]/).pop() || path;
  $("fsLockFileBtn").hidden = false;
  $("fsPreviewCode").textContent = "Yükleniyor...";
  try {
    const res = await fetch(`/api/fs/preview?path=${encodeURIComponent(path)}`);
    const data = await res.json();
    $("fsPreviewCode").textContent = res.ok ? data.content || "(boş)" : data.error || "Önizleme kapalı (kilitleyebilirsiniz).";
  } catch (e) {
    $("fsPreviewCode").textContent = String(e);
  }
}

function setMcpModalTab(tab) {
  state.mcpTab = tab;
  $("mcpTabServers").hidden = tab !== "servers";
  $("mcpTabAdd").hidden = tab !== "add";
  $("mcpTabJson").hidden = tab !== "json";
  document.querySelectorAll("#mcpModalTabs .seg-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.mtab === tab);
  });
  if (tab === "json") loadMcpJsonConfig();
  if (tab === "add") loadMcpPresets();
}

function setMcpTransport(tr) {
  state.mcpTransport = tr;
  $("mcpStdioFields").hidden = tr !== "stdio";
  $("mcpHttpFields").hidden = tr === "stdio";
  document.querySelectorAll("#mcpTransportTabs .seg-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.tr === tr);
  });
}

function addKvRow(containerId, key = "", val = "") {
  const row = document.createElement("div");
  row.className = "kv-row";
  row.innerHTML =
    `<input type="text" class="field-input mono kv-k" placeholder="ANAHTAR" value="${escHtml(key)}"/>` +
    `<input type="text" class="field-input mono kv-v" placeholder="Değer" value="${escHtml(val)}"/>` +
    `<button type="button" class="conv-act-btn del kv-rm" title="Kaldır">${SVG.trash}</button>`;
  row.querySelector(".kv-rm").onclick = () => row.remove();
  $(containerId).appendChild(row);
}

function readKvRows(containerId) {
  const map = {};
  $(containerId).querySelectorAll(".kv-row").forEach((row) => {
    const k = row.querySelector(".kv-k").value.trim();
    const v = row.querySelector(".kv-v").value;
    if (k) map[k] = v;
  });
  return map;
}

async function loadMcpPresets() {
  const res = await fetch("/api/mcp/presets");
  const data = await res.json();
  const grid = $("mcpPresetsGrid");
  grid.innerHTML = (data.presets || [])
    .map(
      (p) =>
        `<button type="button" class="mcp-preset-card" data-pid="${escHtml(p.id)}">` +
        `<strong>${escHtml(p.title)}</strong><span>${escHtml(p.desc)}</span></button>`
    )
    .join("");
  grid.querySelectorAll(".mcp-preset-card").forEach((btn, idx) => {
    const preset = data.presets[idx];
    btn.onclick = () => {
      $("mcpAddName").value = preset.id;
      setMcpTransport(preset.transport || "stdio");
      if (preset.transport === "stdio") {
        $("mcpAddCommand").value = preset.command || "";
        $("mcpAddArgs").value = preset.args || "";
        $("mcpEnvRows").innerHTML = "";
        for (const [k, v] of Object.entries(preset.env || {})) addKvRow("mcpEnvRows", k, v);
      } else {
        $("mcpAddUrl").value = preset.url || "https://";
        $("mcpHeaderRows").innerHTML = "";
        for (const [k, v] of Object.entries(preset.headers || {})) addKvRow("mcpHeaderRows", k, v);
      }
      $("mcpAddStatus").hidden = true;
    };
  });
}

async function loadMcpJsonConfig() {
  try {
    const res = await fetch("/api/mcp/config");
    const data = await res.json();
    $("mcpJsonEditor").value = data.json_text || "{\n  \"mcpServers\": {}\n}";
    $("mcpJsonStatus").hidden = true;
  } catch (e) {
    $("mcpJsonStatus").hidden = false;
    $("mcpJsonStatus").className = "notice-line error";
    $("mcpJsonStatus").textContent = String(e);
  }
}

async function loadMcpModal() {
  const res = await fetch("/api/mcp");
  const data = await res.json();
  $("mcpTotalBadge").textContent = `${data.total_tools || 0} araç`;
  const list = $("mcpServerList");
  list.innerHTML = (data.servers || [])
    .map((s) => {
      const dotCls = s.connected ? "online" : (s.error ? "offline" : "");
      const envEntries = Object.entries(s.env_masked || {}).concat(Object.entries(s.headers_masked || {}));
      const envHtml = envEntries.length
        ? `<div class="mcp-env-badges">${envEntries
          .map(([k, v]) => `<span class="mcp-env-badge">${escHtml(k)}=${escHtml(v)}</span>`)
          .join("")}</div>`
        : "";
      return (
        `<div class="mcp-srv-card ${state.mcpFilterServer === s.name ? "selected" : ""}" data-srv="${escHtml(s.name)}">` +
        `<div class="mcp-srv-top">` +
        `<span class="dot ${dotCls}"></span>` +
        `<span class="mcp-srv-name">${escHtml(s.name)}</span>` +
        `<span class="mcp-tr-tag">${escHtml(s.transport)}</span>` +
        (s.connected ? `<span class="muted-stat" style="color:var(--mint)">${s.tool_count} araç</span>` : "") +
        `<div class="mcp-srv-actions">` +
        `<button type="button" class="conv-act-btn mcp-ref" title="Yeniden Bağlan">${SVG.refresh}</button>` +
        `<button type="button" class="conv-act-btn del mcp-del" title="Sunucuyu Kaldır">${SVG.trash}</button>` +
        `<input type="checkbox" class="ios-switch mcp-tog" ${s.connected ? "checked" : ""} title="Aç/Kapat"/>` +
        `</div></div>` +
        `<div class="mcp-srv-target" title="${escHtml(s.target)}">${escHtml(s.target)}</div>` +
        envHtml +
        (s.error ? `<small style="color:var(--rose)">${escHtml(s.error)}</small>` : "") +
        `</div>`
      );
    })
    .join("");

  list.querySelectorAll(".mcp-srv-card").forEach((card) => {
    const name = card.dataset.srv;
    card.onclick = (e) => {
      if (e.target.closest(".mcp-srv-actions")) return;
      state.mcpFilterServer = state.mcpFilterServer === name ? "" : name;
      loadMcpModal();
    };
    card.querySelector(".mcp-tog").onclick = async (e) => {
      e.stopPropagation();
      const enabled = e.target.checked;
      const dot = card.querySelector(".dot");
      if (dot) dot.className = enabled ? "dot online" : "dot";
      try {
        await postJson("/api/mcp/toggle", { name, enabled });
      } catch (err) {
        e.target.checked = !enabled;
        appendNotice("error", err.message);
      } finally {
        loadMcpModal();
      }
    };
    card.querySelector(".mcp-ref").onclick = async (e) => {
      e.stopPropagation();
      const btn = e.currentTarget;
      btn.disabled = true;
      try {
        await postJson("/api/mcp/reconnect", { name });
      } catch (err) {
        appendNotice("error", err.message);
      } finally {
        btn.disabled = false;
        loadMcpModal();
      }
    };
    card.querySelector(".mcp-del").onclick = async (e) => {
      e.stopPropagation();
      // Instant optimistic removal from UI
      card.remove();
      if (state.mcpFilterServer === name) state.mcpFilterServer = "";
      fetch(`/api/mcp/${encodeURIComponent(name)}`, { method: "DELETE" })
        .then(() => loadMcpModal())
        .catch((err) => {
          appendNotice("error", err.message || "Sunucu kaldırılamadı.");
          loadMcpModal();
        });
    };
  });

  $("mcpToolsHeaderLabel").textContent = state.mcpFilterServer
    ? `Araç Kataloğu (${state.mcpFilterServer})`
    : "Araç Kataloğu (Tümü)";
  $("mcpClearFilterBtn").hidden = !state.mcpFilterServer;
  searchMcpTools($("mcpToolSearchInput").value || "");
}

async function connectMcpServer(name, btnEl = null) {
  if (btnEl) btnEl.textContent = "Bağlanıyor...";
  try {
    const res = await postJson("/api/mcp/connect", { name });
    appendNotice("info", res.message || `${name} bağlandı.`);
  } catch (err) {
    appendNotice("error", err.message);
  }
}

async function searchMcpTools(q) {
  const srv = state.mcpFilterServer || "";
  const res = await fetch(`/api/mcp/tools?server=${encodeURIComponent(srv)}&q=${encodeURIComponent(q || "")}`);
  const data = await res.json();
  $("mcpToolsList").innerHTML = (data.tools || [])
    .map(
      (t) =>
        `<details class="mcp-tool-det"><summary><div class="mcp-card-top"><strong>${escHtml(t.tool)}</strong>` +
        `<span class="muted-stat">${escHtml(t.server)}</span></div>` +
        `<small style="color:var(--text-muted)">${escHtml(t.description)}</small></summary>` +
        `<pre class="mcp-tool-schema">${escHtml(JSON.stringify(t.parameters || {}, null, 2))}</pre></details>`
    )
    .join("") || `<div class="empty-state">Araç bulunamadı.</div>`;
}

function openLightbox(src) {
  state.lightboxSrc = src;
  $("lightboxImg").src = src;
  if ($("lightboxDownloadBtn")) $("lightboxDownloadBtn").href = src;
  $("lightboxModal").hidden = false;
}

function closeComposerPopovers(exceptId = "") {
  for (const pid of ["modelPopover", "modePopover", "toolsPopover", "imgSettingsPopover", "musicSettingsPopover", "skydiveSettingsPopover", "ctxPopover"]) {
    if (pid !== exceptId && $(pid)) $(pid).hidden = true;
  }
}

function init() {
  connectWs();
  refreshTelemetry(true).finally(scheduleTelemetry);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !state.passive) {
      refreshTelemetry(true).finally(scheduleTelemetry);
    } else {
      scheduleTelemetry();
    }
  });

  const input = $("promptInput");
  input.addEventListener("input", () => {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 170)}px`;
  });
  const isMobileInputEnv = () => {
    if (window.ReactNativeWebView) return true;
    if (/Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent || "")) return true;
    try {
      return window.matchMedia("(pointer: coarse) and (hover: none)").matches;
    } catch {
      return false;
    }
  };
  input.setAttribute("enterkeyhint", isMobileInputEnv() ? "enter" : "send");
  input.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.isComposing) return;
    if (e.ctrlKey || e.metaKey) {
      e.preventDefault();
      sendPrompt();
      return;
    }
    if (isMobileInputEnv()) {
      // On mobile/touch keyboards, Enter inserts a newline; tap Send button to submit.
      return;
    }
    if (!e.shiftKey) {
      e.preventDefault();
      sendPrompt();
    }
  });
  input.addEventListener("paste", (e) => {
    if (e.clipboardData?.files?.length) addAttachedFiles(e.clipboardData.files);
  });

  let dragDepth = 0;
  const dropOv = $("dropOverlay");
  const hasDraggedFiles = (e) => Array.from(e.dataTransfer?.types || []).includes("Files");
  document.body.addEventListener("dragenter", (e) => {
    if (!hasDraggedFiles(e)) return;
    e.preventDefault();
    dragDepth++;
    if (dropOv) dropOv.hidden = false;
  });
  document.body.addEventListener("dragover", (e) => {
    if (hasDraggedFiles(e)) e.preventDefault();
  });
  document.body.addEventListener("dragleave", (e) => {
    if (!hasDraggedFiles(e)) return;
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0 && dropOv) dropOv.hidden = true;
  });
  document.body.addEventListener("drop", (e) => {
    e.preventDefault();
    dragDepth = 0;
    if (dropOv) dropOv.hidden = true;
    if (e.dataTransfer?.files?.length) addAttachedFiles(e.dataTransfer.files);
  });

  if ($("fileInput")) {
    $("fileInput").onchange = (e) => {
      if (e.target.files?.length) addAttachedFiles(e.target.files);
      e.target.value = "";
    };
  }
  if ($("imageInput")) {
    $("imageInput").onchange = (e) => {
      if (e.target.files?.length) addImageFiles(e.target.files);
      e.target.value = "";
    };
  }

  $("sendBtn").onclick = () => sendPrompt();
  $("stopBtn").onclick = () => {
    const sb = $("stopBtn");
    sb.disabled = true;
    sb.title = "Durduruluyor...";
    setLiveAction("Durduruluyor...");
    if (state.activeTurn) {
      setTurnBadge(state.activeTurn, "working", "Durduruluyor...");
      updateTurnWorking(state.activeTurn, "Durduruluyor...", false);
    }
    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
      state.ws.send(JSON.stringify({ type: "stop" }));
    } else {
      fetch("/api/stop", { method: "POST" }).catch(() => {});
    }
  };

  $("liveThinkToggleBtn").onclick = () => {
    state.liveThinkVisible = !state.liveThinkVisible;
    $("liveDockThink").hidden = !state.liveThinkVisible;
    $("liveThinkToggleBtn").classList.toggle("collapsed", !state.liveThinkVisible);
  };

  document.querySelectorAll(".starter").forEach((b) => {
    b.onclick = () => sendPrompt(b.dataset.prompt);
  });

  $("collapseSidebarBtn").onclick = () => {
    $("sidebar").classList.add("collapsed");
    $("expandSidebarBtn").hidden = false;
    updateDrawerBackdrop();
  };
  $("expandSidebarBtn").onclick = () => {
    $("sidebar").classList.remove("collapsed");
    $("expandSidebarBtn").hidden = true;
    updateDrawerBackdrop();
  };
  if (window.innerWidth <= 980) {
    $("sidebar").classList.add("collapsed");
    $("expandSidebarBtn").hidden = false;
    updateDrawerBackdrop();
  }
  if ($("drawerBackdrop")) {
    $("drawerBackdrop").onclick = () => {
      $("sidebar").classList.add("collapsed");
      $("expandSidebarBtn").hidden = false;
      $("inspector").hidden = true;
      document.querySelectorAll(".insp-tab").forEach((b) => b.classList.remove("active"));
      updateDrawerBackdrop();
    };
  }
  if ($("mobileNewChatBtn")) {
    $("mobileNewChatBtn").onclick = () => postJson("/api/conversations/new").catch((e) => appendNotice("error", e.message));
  }
  if ($("btnResumeInterrupted")) {
    $("btnResumeInterrupted").onclick = () => {
      if ($("resumeBanner")) $("resumeBanner").hidden = true;
      postJson("/api/conversations/resume", {}).catch((e) => appendNotice("error", e.message));
    };
  }
  if ($("btnDismissResume")) {
    $("btnDismissResume").onclick = () => {
      if ($("resumeBanner")) $("resumeBanner").hidden = true;
    };
  }
  window.addEventListener("resize", updateDrawerBackdrop);
  window.__localaiNativeBack = () => {
    if ($("voiceModal") && !$("voiceModal").hidden) {
      closeVoiceModal();
      return true;
    }
    if ($("confirmModal") && !$("confirmModal").hidden) {
      sendConfirmDecision(false, false);
      return true;
    }
    if ($("onboardingModal") && !$("onboardingModal").hidden) {
      $("onboardingModal").hidden = true;
      state.onboardingDismissed = true;
      try { localStorage.setItem("localai_onboarding_done", "1"); } catch {}
      return true;
    }
    if ($("editPromptModal") && !$("editPromptModal").hidden) {
      closeEditPromptModal();
      return true;
    }
    if ($("deleteConvModal") && !$("deleteConvModal").hidden) {
      closeDeleteConvModal();
      return true;
    }
    const closeables = [
      "lightboxModal",
      "hubModal",
      "providersModal",
      "fsModal",
      "mcpModal",
      "mobileInfoModal",
      "settingsMenuModal",
      "modelPopover",
      "modePopover",
      "toolsPopover",
      "imgSettingsPopover",
      "musicSettingsPopover",
      "ctxPopover",
    ];
    for (const id of closeables) {
      const el = $(id);
      if (el && !el.hidden) {
        el.hidden = true;
        return true;
      }
    }
    if (window.localaiIde?.active && window.localaiIde.handleBack?.()) {
      return true;
    }
    if (window.innerWidth <= 980) {
      if (!$("inspector").hidden) {
        $("inspector").hidden = true;
        document.querySelectorAll(".insp-tab").forEach((b) => b.classList.remove("active"));
        updateDrawerBackdrop();
        return true;
      }
      if (!$("sidebar").classList.contains("collapsed")) {
        $("sidebar").classList.add("collapsed");
        $("expandSidebarBtn").hidden = false;
        updateDrawerBackdrop();
        return true;
      }
    }
    return false;
  };

  $("newChatBtn").onclick = () => {
    postJson("/api/conversations/new").catch((e) => appendNotice("error", e.message));
    if (window.innerWidth <= 980) {
      $("sidebar").classList.add("collapsed");
      $("expandSidebarBtn").hidden = false;
      updateDrawerBackdrop();
    }
  };
  $("convSearchInput").oninput = () => {
    if (state.serverState?.conversations) renderConversationsList(state.serverState.conversations);
  };

  $("modelMenuBtn").onclick = (e) => {
    e.stopPropagation();
    closeComposerPopovers("modelPopover");
    const willOpen = $("modelPopover").hidden;
    $("modelPopover").hidden = !willOpen;
    if (willOpen) {
      renderModelPopover(state.serverState?.models || [], state.serverState?.model, $("modelSearchInput")?.value || "");
      if ($("modelSearchInput")) setTimeout(() => $("modelSearchInput").focus(), 20);
    }
  };
  if ($("modeMenuBtn")) {
    $("modeMenuBtn").onclick = (e) => {
      e.stopPropagation();
      closeComposerPopovers("modePopover");
      if ($("modePopover")) $("modePopover").hidden = !$("modePopover").hidden;
    };
  }
  if ($("toolsMenuBtn")) {
    $("toolsMenuBtn").onclick = (e) => {
      e.stopPropagation();
      closeComposerPopovers("toolsPopover");
      if ($("toolsPopover")) $("toolsPopover").hidden = !$("toolsPopover").hidden;
    };
  }
  if ($("modePopover")) $("modePopover").onclick = (e) => e.stopPropagation();
  if ($("toolsPopover")) $("toolsPopover").onclick = (e) => e.stopPropagation();
  if ($("modelSearchInput")) {
    $("modelSearchInput").onclick = (e) => e.stopPropagation();
    $("modelSearchInput").oninput = () => {
      renderModelPopover(state.serverState?.models || [], state.serverState?.model, $("modelSearchInput").value);
    };
  }
  if ($("popOpenApiModelsBtn")) {
    $("popOpenApiModelsBtn").onclick = () => { $("modelPopover").hidden = true; openHubModal("api"); };
  }
  if ($("popOpenHubBtn")) {
    $("popOpenHubBtn").onclick = () => { $("modelPopover").hidden = true; openHubModal("discover"); };
  }
  if ($("popOpenProvidersBtn")) {
    $("popOpenProvidersBtn").onclick = () => { $("modelPopover").hidden = true; openProvidersModal(); };
  }
  if ($("chipBuildMode")) {
    $("chipBuildMode").onclick = () => {
      if ($("modePopover")) $("modePopover").hidden = true;
      updateConfig({ agent_mode: "build", plan_mode: false, image_mode: false, music_mode: false, skydive_mode: false });
    };
  }
  if ($("chipAskMode")) {
    $("chipAskMode").onclick = () => {
      if ($("modePopover")) $("modePopover").hidden = true;
      updateConfig({ agent_mode: "ask", plan_mode: false, image_mode: false, music_mode: false, skydive_mode: false });
    };
  }
  if ($("chipSkydiveMode")) {
    $("chipSkydiveMode").onclick = () => {
      if ($("modePopover")) $("modePopover").hidden = true;
      updateConfig({ agent_mode: "build", skydive_mode: true, plan_mode: false, image_mode: false, music_mode: false });
    };
  }
  if ($("chipMusicMode")) {
    $("chipMusicMode").onclick = () => {
      if ($("modePopover")) $("modePopover").hidden = true;
      if (!state.serverState?.music_gen?.ready) {
        appendNotice("info", "Kurulu müzik modeli bulunamadı — Model Mağazası'nda müzik modelleri aratılıyor.");
        openHubModal("discover", { query: "music", category: "music" });
        return;
      }
      updateConfig({ music_mode: true, image_mode: false, plan_mode: false, skydive_mode: false });
    };
  }
  if ($("musicSettingsBtn")) {
    $("musicSettingsBtn").onclick = (e) => {
      e.stopPropagation();
      closeComposerPopovers("musicSettingsPopover");
      if ($("musicSettingsPopover")) $("musicSettingsPopover").hidden = !$("musicSettingsPopover").hidden;
    };
  }
  if ($("musicSettingsPopover")) $("musicSettingsPopover").onclick = (e) => e.stopPropagation();
  wireSkydiveUI();
  if ($("musicLmModelSelect")) {
    $("musicLmModelSelect").onchange = (e) => {
      const lm = e.target.value || "";
      syncMusicStudioUI(state.serverState?.music_genre, state.serverState?.music_vocal_mode, state.serverState?.music_length, state.serverState?.music_model, lm);
      updateConfig({ music_lm_model: lm });
    };
  }
  if ($("musicModelsRefreshBtn")) $("musicModelsRefreshBtn").onclick = refreshMediaModels;
  if ($("imgModelsRefreshBtn")) $("imgModelsRefreshBtn").onclick = refreshMediaModels;
  if ($("audiocppInstallQ4Btn")) $("audiocppInstallQ4Btn").onclick = () => startAudiocppInstall("minimax_music3_q4_0");
  if ($("audiocppInstallBf16Btn")) $("audiocppInstallBf16Btn").onclick = () => startAudiocppInstall("minimax_music3_bf16");
  if ($("audiocppCancelBtn")) $("audiocppCancelBtn").onclick = cancelAudiocppInstall;
  if ($("musicGenreSelect")) {
    $("musicGenreSelect").onchange = (e) => {
      const g = e.target.value || "";
      syncMusicStudioUI(g, state.serverState?.music_vocal_mode, state.serverState?.music_length, state.serverState?.music_model, state.serverState?.music_lm_model);
      updateConfig({ music_genre: g });
    };
  }
  document.querySelectorAll("#musicVocalGroup .seg-item").forEach((b) => {
    b.onclick = () => {
      const v = b.dataset.vocal || "";
      syncMusicStudioUI(state.serverState?.music_genre, v, state.serverState?.music_length);
      updateConfig({ music_vocal_mode: v });
    };
  });
  document.querySelectorAll("#musicLengthGroup .seg-item").forEach((b) => {
    b.onclick = () => {
      const ln = b.dataset.len || "";
      syncMusicStudioUI(state.serverState?.music_genre, state.serverState?.music_vocal_mode, ln);
      updateConfig({ music_length: ln });
    };
  });
  if ($("ctxCompactBtn")) {
    $("ctxCompactBtn").onclick = (e) => {
      e.stopPropagation();
      closeComposerPopovers("ctxPopover");
      const pop = $("ctxPopover");
      if (!pop) return;
      const willOpen = pop.hidden;
      pop.hidden = !willOpen;
      if (willOpen) {
        const u = state.lastUsage || state.serverState?.usage;
        if (u) renderContextPopover(u);
      }
    };
  }
  if ($("ctxPopover")) {
    $("ctxPopover").onclick = (e) => e.stopPropagation();
  }
  if ($("ctxRunCompactBtn")) {
    $("ctxRunCompactBtn").onclick = async () => {
      const btn = $("ctxRunCompactBtn");
      btn.disabled = true;
      btn.textContent = "Sıkıştırılıyor...";
      try {
        const res = await postJson("/api/compact", {});
        btn.textContent = "Bağlamı Sıkıştır (/compact)";
        const nextUsage = res.usage || state.lastUsage || state.serverState?.usage;
        if (res.usage) renderUsagePill(res.usage);
        renderContextPopover(nextUsage, res.message || "Sıkıştırma tamamlandı.", res.ok ? "ok" : "warn");
      } catch (err) {
        btn.textContent = "Bağlamı Sıkıştır (/compact)";
        renderContextPopover(state.lastUsage || state.serverState?.usage, err.message, "error");
      }
    };
  }
  wireHubAndProvidersUI();
  wireVoiceUI();
  $("imgSettingsBtn").onclick = (e) => {
    e.stopPropagation();
    closeComposerPopovers("imgSettingsPopover");
    $("imgSettingsPopover").hidden = !$("imgSettingsPopover").hidden;
  };
  document.querySelectorAll("#imgModelGrid .img-model-card").forEach((btn) => {
    btn.onclick = () => {
      const m = btn.dataset.imgModel || "noctq_v4";
      syncImageStudioUI(state.serverState?.image_aspect || "auto", Number($("imgStepsRange")?.value || 24), m);
      updateConfig({ image_model: m });
    };
  });
  document.querySelectorAll("#imgAspectGrid .ar-card").forEach((btn) => {
    btn.onclick = () => {
      const asp = btn.dataset.aspect || "auto";
      syncImageStudioUI(asp, Number($("imgStepsRange")?.value || 24), state.serverState?.image_model || "noctq_v4");
      updateConfig({ image_aspect: asp });
    };
  });
  $("imgStepsRange").oninput = (e) => {
    const val = Number(e.target.value) || 24;
    syncImageStudioUI(state.serverState?.image_aspect || "auto", val, state.serverState?.image_model || "noctq_v4");
  };
  $("imgStepsRange").onchange = (e) => {
    const val = Number(e.target.value) || 24;
    updateConfig({ image_steps: val });
  };
  document.querySelectorAll("#imgStepsPresets .step-pre-btn").forEach((btn) => {
    btn.onclick = () => {
      const val = Number(btn.dataset.steps) || 24;
      syncImageStudioUI(state.serverState?.image_aspect || "auto", val, state.serverState?.image_model || "noctq_v4");
      updateConfig({ image_steps: val });
    };
  });
  document.addEventListener("click", (e) => {
    if (!$("modelPopover").hidden && !e.target.closest("#modelWrap")) {
      $("modelPopover").hidden = true;
    }
    if ($("modePopover") && !$("modePopover").hidden && !e.target.closest("#modeWrap")) {
      $("modePopover").hidden = true;
    }
    if ($("toolsPopover") && !$("toolsPopover").hidden && !e.target.closest("#toolsWrap")) {
      $("toolsPopover").hidden = true;
    }
    if ($("imgSettingsPopover") && !$("imgSettingsPopover").hidden && !e.target.closest("#imgSettingsWrap")) {
      $("imgSettingsPopover").hidden = true;
    }
    if ($("musicSettingsPopover") && !$("musicSettingsPopover").hidden && !e.target.closest("#musicSettingsWrap")) {
      $("musicSettingsPopover").hidden = true;
    }
    if ($("skydiveSettingsPopover") && !$("skydiveSettingsPopover").hidden && !e.target.closest("#skydiveSettingsWrap")) {
      $("skydiveSettingsPopover").hidden = true;
    }
    if ($("ctxPopover") && !$("ctxPopover").hidden && !e.target.closest("#ctxWrap") && !e.target.closest("#ctxPopover")) {
      $("ctxPopover").hidden = true;
    }
  });

  $("chipPlanMode").onclick = () => {
    if ($("modePopover")) $("modePopover").hidden = true;
    updateConfig({ agent_mode: "plan", plan_mode: true, image_mode: false, music_mode: false, skydive_mode: false });
  };
  $("chipImageMode").onclick = () => {
    if ($("modePopover")) $("modePopover").hidden = true;
    updateConfig({ image_mode: true, plan_mode: false, music_mode: false, skydive_mode: false });
  };
  $("chipThinking").onclick = () => updateConfig({ enable_thinking: !state.serverState?.enable_thinking });
  $("chipYolo").onclick = () => updateConfig({ yolo: !state.serverState?.yolo });
  $("chipShell").onclick = () => updateConfig({ allow_shell: !state.serverState?.allow_shell });
  $("chipAdb").onclick = () => updateConfig({ allow_adb: !state.serverState?.allow_adb });
  $("toggleConfirmEdit").onchange = (e) => updateConfig({ confirm_edit: e.target.checked });

  document.querySelectorAll("#scopeTabs .seg-item").forEach((btn) => {
    btn.onclick = () => {
      const m = btn.dataset.scope;
      if (m === "unrestricted") {
        updateConfig({ unrestricted: true });
      } else if (m === "file") {
        if (state.serverState?.is_dir) {
          $("fsModal").hidden = false;
          loadFsDir(state.serverState.target);
        } else {
          updateConfig({ unrestricted: false });
        }
      } else {
        if (state.serverState && !state.serverState.is_dir) {
          $("fsModal").hidden = false;
          loadFsDir("");
        } else {
          updateConfig({ unrestricted: false });
        }
      }
    };
  });

  document.querySelectorAll(".insp-tab").forEach((btn) => {
    btn.onclick = () => setInspectorTab(btn.dataset.tab, false);
  });
  $("closeInspectorBtn").onclick = () => {
    $("inspector").hidden = true;
    state.inspectorTab = null;
    document.querySelectorAll(".insp-tab").forEach((b) => b.classList.remove("active"));
    updateDrawerBackdrop();
  };

  $("sleepToggleBtn").onclick = async () => {
    const btn = $("sleepToggleBtn");
    const wasPassive = state.passive;
    btn.disabled = true;
    btn.textContent = wasPassive ? "Uyandırılıyor..." : "Pasife alınıyor...";
    try {
      await postJson(wasPassive ? "/api/wake" : "/api/sleep");
      if (!state.passive) refreshTelemetry(true);
    } catch (err) {
      btn.textContent = wasPassive ? "Uyandır" : "Pasife Al";
      appendNotice("error", err.message);
    } finally {
      btn.disabled = state.running;
    }
  };
  $("idleSleepSelect").onchange = (e) => {
    updateConfig({ idle_sleep_sec: Number(e.target.value) });
  };

  $("ensureRouterBtn").onclick = async () => {
    $("ensureRouterBtn").textContent = "Açılıyor...";
    try {
      await postJson("/api/server/ensure");
      refreshTelemetry(true);
    } catch (err) {
      appendNotice("error", err.message);
    } finally {
      $("ensureRouterBtn").textContent = "Başlat";
    }
  };

  const snapAction = async (analyze) => {
    const btns = [$("btnQuickSnap"), $("btnAnalyzeSnap"), $("btnScreenAnalyze")].filter(Boolean);
    btns.forEach((b) => (b.disabled = true));
    if ($("screenMeta")) $("screenMeta").textContent = "Ekran yakalanıyor...";
    try {
      const res = await postJson("/api/screen", { analyze });
      if (!res || res.ok === false) {
        throw new Error(res?.error || res?.info || "Ekran yakalanamadı.");
      }
      if (res.screen) updateScreenPreview(res.screen);
      else if (res.info && $("screenMeta")) $("screenMeta").textContent = res.info;
    } catch (err) {
      const msg = err?.message || "Ekran yakalanamadı.";
      if ($("screenMeta")) $("screenMeta").textContent = msg;
      appendNotice("error", msg);
    } finally {
      btns.forEach((b) => (b.disabled = false));
    }
  };
  $("btnQuickSnap").onclick = () => snapAction(false);
  $("btnAnalyzeSnap").onclick = () => snapAction(true);
  $("btnScreenAnalyze").onclick = () => snapAction(true);

  $("btnAdbDevices").onclick = async () => {
    $("screenMeta").textContent = "Cihazlar taranıyor...";
    try {
      const res = await fetch("/api/adb/devices");
      const data = await res.json();
      if (!res.ok) {
        $("screenMeta").textContent = data.error || "Cihazlar kontrol edilemedi.";
        return;
      }
      const devs = Array.isArray(data.devices) ? data.devices : [];
      if (!devs.length) {
        $("screenMeta").textContent = "Bağlı Android cihaz bulunamadı. USB Hata Ayıklama'nın açık olduğundan emin olun.";
        return;
      }
      const stateMap = { device: "hazır", unauthorized: "onay bekliyor", offline: "çevrimdışı" };
      $("screenMeta").textContent = devs
        .map((d) => {
          const name = d.model || d.serial;
          const st = stateMap[d.state] || d.state;
          return `${name} (${st})`;
        })
        .join(" · ");
    } catch (e) {
      $("screenMeta").textContent = String(e);
    }
  };

  const img = $("liveScreenImg");
  const hud = $("coordHud");
  img.addEventListener("mousemove", (e) => {
    if (img.hidden || !img.naturalWidth) return;
    const rect = img.getBoundingClientRect();
    const x = Math.round(((e.clientX - rect.left) / rect.width) * img.naturalWidth);
    const y = Math.round(((e.clientY - rect.top) / rect.height) * img.naturalHeight);
    hud.hidden = false;
    hud.textContent = `X: ${x} · Y: ${y}`;
  });
  img.addEventListener("mouseleave", () => (hud.hidden = true));

  $("openNativePickerBtn").onclick = async () => {
    const mode = state.serverState?.scope_mode === "file" ? "file" : "folder";
    try {
      const res = window.pywebview?.api?.pick_path
        ? await window.pywebview.api.pick_path(mode)
        : await postJson("/api/browse-native", { mode });
      if (res.ok && res.path) updateConfig({ target: res.path, unrestricted: false });
    } catch (err) {
      appendNotice("error", err.message);
    }
  };

  const openFs = () => {
    $("fsModal").hidden = false;
    loadFsDir(state.serverState?.is_dir ? state.serverState.target : "");
  };
  $("openFsModalBtn").onclick = openFs;
  $("navOpenFiles").onclick = openFs;
  $("closeFsModal").onclick = () => ($("fsModal").hidden = true);
  $("fsUpBtn").onclick = () => loadFsDir($("fsUpBtn").dataset.parent || "");
  $("fsGoBtn").onclick = () => loadFsDir($("fsPathInput").value);
  $("fsSelectDirBtn").onclick = async () => {
    if (state.fsCurrentPath) {
      await updateConfig({ target: state.fsCurrentPath, unrestricted: false });
      $("fsModal").hidden = true;
    }
  };
  $("fsLockFileBtn").onclick = async () => {
    if (state.fsSelectedFile) {
      await updateConfig({ target: state.fsSelectedFile, unrestricted: false });
      $("fsModal").hidden = true;
    }
  };

  const openMcp = (initialTab = "servers") => {
    $("mcpModal").hidden = false;
    setMcpModalTab(initialTab);
    loadMcpModal();
  };
  $("navOpenMcp").onclick = () => openMcp("servers");
  $("openMcpModalFromInsp").onclick = () => openMcp("servers");
  $("mcpJumpAddBtn").onclick = () => setMcpModalTab("add");
  $("mcpClearFilterBtn").onclick = () => {
    state.mcpFilterServer = "";
    loadMcpModal();
  };
  $("closeMcpModal").onclick = () => ($("mcpModal").hidden = true);

  document.querySelectorAll("#mcpModalTabs .seg-item").forEach((b) => {
    b.onclick = () => setMcpModalTab(b.dataset.mtab);
  });
  document.querySelectorAll("#mcpTransportTabs .seg-item").forEach((b) => {
    b.onclick = () => setMcpTransport(b.dataset.tr);
  });
  $("mcpAddEnvRowBtn").onclick = () => addKvRow("mcpEnvRows");
  $("mcpAddHeaderRowBtn").onclick = () => addKvRow("mcpHeaderRows");

  $("mcpToolSearchBtn").onclick = () => searchMcpTools($("mcpToolSearchInput").value);
  $("mcpToolSearchInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") searchMcpTools($("mcpToolSearchInput").value);
  });

  $("mcpAddForm").onsubmit = async (e) => {
    e.preventDefault();
    const statusEl = $("mcpAddStatus");
    const submitBtn = $("mcpAddSubmitBtn");
    statusEl.hidden = false;
    statusEl.className = "notice-line";
    statusEl.textContent = "Sunucuya bağlanılıyor ve araçlar test ediliyor...";
    submitBtn.disabled = true;
    try {
      const payload = {
        name: $("mcpAddName").value,
        transport: state.mcpTransport,
        command: $("mcpAddCommand").value,
        args: $("mcpAddArgs").value,
        env: readKvRows("mcpEnvRows"),
        url: $("mcpAddUrl").value,
        headers: readKvRows("mcpHeaderRows"),
        save: $("mcpAddSave").checked,
      };
      const res = await postJson("/api/mcp/add", payload);
      statusEl.className = "notice-line";
      statusEl.textContent = res.message || "Bağlandı.";
      $("mcpAddName").value = "";
      $("mcpAddCommand").value = "";
      $("mcpAddArgs").value = "";
      $("mcpAddUrl").value = "";
      $("mcpEnvRows").innerHTML = "";
      $("mcpHeaderRows").innerHTML = "";
      await loadMcpModal();
      setTimeout(() => setMcpModalTab("servers"), 650);
    } catch (err) {
      statusEl.className = "notice-line error";
      statusEl.textContent = err.message;
    } finally {
      submitBtn.disabled = false;
    }
  };

  $("mcpJsonReloadBtn").onclick = loadMcpJsonConfig;
  $("mcpJsonSaveBtn").onclick = async () => {
    const statusEl = $("mcpJsonStatus");
    statusEl.hidden = false;
    statusEl.className = "notice-line";
    statusEl.textContent = "JSON doğrulanıyor ve sunucular uygulanıyor...";
    try {
      const res = await postJson("/api/mcp/config", { json_text: $("mcpJsonEditor").value });
      statusEl.textContent = res.message || "Uygulandı.";
      await loadMcpModal();
    } catch (err) {
      statusEl.className = "notice-line error";
      statusEl.textContent = err.message;
    }
  };

  $("btnConfirmApprove").onclick = () => sendConfirmDecision(true, false);
  $("btnConfirmReject").onclick = () => sendConfirmDecision(false, false);
  $("btnConfirmClose").onclick = () => sendConfirmDecision(false, false);
  $("btnConfirmYolo").onclick = () => sendConfirmDecision(true, true);

  $("btnDelConvClose").onclick = closeDeleteConvModal;
  $("btnDelConvCancel").onclick = closeDeleteConvModal;
  $("deleteConvModal").onclick = (e) => {
    if (e.target === $("deleteConvModal")) closeDeleteConvModal();
  };

  $("btnEditPromptClose").onclick = closeEditPromptModal;
  $("btnEditPromptCancel").onclick = closeEditPromptModal;
  $("editPromptModal").onclick = (e) => {
    if (e.target === $("editPromptModal")) closeEditPromptModal();
  };
  $("btnEditPromptOnlyRevert").onclick = async () => {
    const meta = state.pendingEditTurn;
    if (!meta) return;
    const btn = $("btnEditPromptOnlyRevert");
    btn.disabled = true;
    try {
      const res = await postJson("/api/conversations/revert", {
        turn_id: meta.turnId || null,
        turn_index: meta.turnIndex,
      });
      closeEditPromptModal();
      $("promptInput").value = res.original_text || meta.text || "";
      $("promptInput").focus();
    } catch (err) {
      appendNotice("error", err.message);
    } finally {
      btn.disabled = false;
    }
  };
  $("btnEditPromptResend").onclick = async () => {
    const meta = state.pendingEditTurn;
    const newText = ($("editPromptInput").value || "").trim();
    if (!meta || !newText) return;
    const btn = $("btnEditPromptResend");
    btn.disabled = true;
    try {
      await postJson("/api/conversations/edit_prompt", {
        turn_id: meta.turnId || null,
        turn_index: meta.turnIndex,
        prompt: newText,
      });
      closeEditPromptModal();
    } catch (err) {
      appendNotice("error", err.message);
    } finally {
      btn.disabled = false;
    }
  };
  $("editPromptInput").addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      $("btnEditPromptResend").click();
    }
  });

  $("navOpenMobile").onclick = () => {
    if (window.ReactNativeWebView) {
      window.ReactNativeWebView.postMessage(JSON.stringify({ type: "OPEN_SERVER_SETTINGS" }));
      return;
    }
    openMobileInfoModal();
  };
  $("btnMobileClose").onclick = () => ($("mobileInfoModal").hidden = true);
  $("mobileInfoModal").onclick = (e) => {
    if (e.target === $("mobileInfoModal")) $("mobileInfoModal").hidden = true;
  };
  $("btnCopyMobileUrl").onclick = () => {
    copyPlainText($("mobileLanUrl").textContent, $("btnCopyMobileUrl"), $("btnCopyMobileUrl"), "Kopyala");
  };
  $("btnDelConvConfirm").onclick = () => {
    const cid = state.pendingDeleteConvId;
    if (!cid) return;
    // Instant optimistic close & DOM removal (0ms visual response!)
    closeDeleteConvModal();
    const row = document.querySelector(`.conv-item[data-cid="${CSS.escape(cid)}"]`);
    if (row) row.remove();
    if (state.serverState?.conversations) {
      state.serverState.conversations = state.serverState.conversations.filter((c) => c.id !== cid);
      $("convCountBadge").textContent = String(state.serverState.conversations.length);
      state._lastConvFp = "";
    }
    fetch(`/api/conversations/${encodeURIComponent(cid)}`, { method: "DELETE" })
      .then(async (res) => {
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          throw new Error(data.error || "Sohbet silinemedi.");
        }
      })
      .catch((err) => {
        appendNotice("error", err.message);
        fetch("/api/state").then((r) => r.json()).then(applyServerState).catch(() => {});
      });
  };

  $("closeLightbox").onclick = () => ($("lightboxModal").hidden = true);
  if ($("lightboxDownloadBtn")) {
    $("lightboxDownloadBtn").onclick = (e) => {
      if (window.ReactNativeWebView && state.lightboxSrc) {
        e.preventDefault();
        window.ReactNativeWebView.postMessage(
          JSON.stringify({ type: "SAVE_IMAGE", url: state.lightboxSrc, filename: `localai_${Date.now()}.png` })
        );
      }
    };
  }
  $("lightboxUseRefBtn").onclick = () => {
    if (state.lightboxSrc) addImageAttachmentFromUrl(state.lightboxSrc);
    $("lightboxModal").hidden = true;
  };
  $("lightboxModal").onclick = (e) => {
    if (e.target === $("lightboxModal")) $("lightboxModal").hidden = true;
  };

  document.addEventListener("click", (e) => {
    const api = window.pywebview?.api;
    if (!api?.open_external) return;
    const link = e.target?.closest?.("a[href]");
    if (!link) return;
    const href = link.getAttribute("href") || "";
    if (/^https?:\/\//i.test(href) && !href.startsWith(location.origin)) {
      e.preventDefault();
      api.open_external(href);
    }
  });

  document.addEventListener("keydown", (e) => {
    if (window.pywebview?.api && (e.key === "F5" || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "r"))) {
      e.preventDefault();
      window.location.reload();
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "l") {
      e.preventDefault();
      postJson("/api/conversations/new").catch(() => { });
    } else if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "m") {
      e.preventDefault();
      toggleVoiceDictation();
    } else if (e.key === "Escape") {
      if ($("skydiveSkillsModal") && !$("skydiveSkillsModal").hidden) {
        $("skydiveSkillsModal").hidden = true;
        return;
      }
      if (voiceDictate.recording) {
        cancelVoiceDictation();
        return;
      }
      if ($("voiceModal") && !$("voiceModal").hidden) {
        closeVoiceModal();
        return;
      }
      $("modelPopover").hidden = true;
      if ($("modePopover")) $("modePopover").hidden = true;
      if ($("toolsPopover")) $("toolsPopover").hidden = true;
      if ($("imgSettingsPopover")) $("imgSettingsPopover").hidden = true;
      if ($("musicSettingsPopover")) $("musicSettingsPopover").hidden = true;
      if ($("ctxPopover")) $("ctxPopover").hidden = true;
      $("fsModal").hidden = true;
      $("mcpModal").hidden = true;
      $("mobileInfoModal").hidden = true;
      if ($("settingsMenuModal")) $("settingsMenuModal").hidden = true;
      $("lightboxModal").hidden = true;
      if ($("hubModal")) $("hubModal").hidden = true;
      if ($("providersModal")) $("providersModal").hidden = true;
      if ($("onboardingModal")) {
        $("onboardingModal").hidden = true;
        state.onboardingDismissed = true;
        try { localStorage.setItem("localai_onboarding_done", "1"); } catch {}
      }
      if ($("confirmModal") && !$("confirmModal").hidden) {
        sendConfirmDecision(false, false);
        return;
      }
      closeEditPromptModal();
      closeDeleteConvModal();
    }
  });
}

function openEditPromptModal(msgEl) {
  if (state.running) {
    appendNotice("warn", "Ajan çalışırken düzenleme ve geri alma yapılamaz; önce durdurun.");
    return;
  }
  const allUsers = [...$("timeline").querySelectorAll(".msg-user")];
  const domIdx = allUsers.indexOf(msgEl);
  const meta = msgEl._promptMeta || {};
  const turnId = msgEl.dataset.turnId || meta.turnId || "";
  const turnIndex = domIdx >= 0 ? domIdx : (meta.turnIndex ?? 0);
  state.pendingEditTurn = { turnId, turnIndex, text: meta.text || "" };

  const downstreamFiles = new Set();
  for (let i = Math.max(0, turnIndex); i < allUsers.length; i++) {
    const fm = allUsers[i]._promptMeta?.filesTouched || [];
    for (const f of fm) downstreamFiles.add(f);
  }
  const fArr = [...downstreamFiles];
  $("editPromptFilesInfo").textContent = fArr.length
    ? `Bu adımdan itibaren değiştirilen/oluşturulan ${fArr.length} dosya yedeğe geri yüklenecek: ${fArr.join(", ")}`
    : "Bu adım sonrasında kaydedilmiş dosya değişikliği yok; yalnızca sohbet bu adıma sarılıp yeni mesajınız çalıştırılacak.";
  $("editPromptInput").value = meta.text || "";
  $("editPromptModal").hidden = false;
  setTimeout(() => $("editPromptInput").focus(), 40);
}

function closeEditPromptModal() {
  state.pendingEditTurn = null;
  $("editPromptModal").hidden = true;
}

let _mobileInfoCache = null;
let _mobileQrMode = "pair";

async function _refreshMobileQr(mode = _mobileQrMode) {
  _mobileQrMode = mode;
  document.querySelectorAll("#mobileQrTabs .seg-item").forEach((b) => b.classList.toggle("active", b.dataset.qrmode === mode));
  const frame = $("mobileQrFrame");
  const cap = $("mobileQrCap");
  const pairEl = $("mobilePairUrl");
  if (frame) frame.textContent = "QR yükleniyor...";
  const labels = {
    pair: "Cihazı otomatik algılar: Android APK indirir veya iOS PWA rehberini açar.",
    apk: "Okutunca Android APK doğrudan indirilir.",
    ios: "iPhone / iPad için Safari Ana Ekrana Ekle (PWA) ve IPA kurulum sayfası açılır.",
    web: "Kurulum yapmadan mobil tarayıcıda açar.",
  };
  if (cap) cap.textContent = labels[mode] || "";
  if (_mobileInfoCache && pairEl) {
    let u = _mobileInfoCache.pair_url;
    if (mode === "apk") u = _mobileInfoCache.apk_url;
    else if (mode === "ios") u = _mobileInfoCache.ios_pair_url || _mobileInfoCache.pair_url;
    else if (mode === "web") u = _mobileInfoCache.web_url;
    pairEl.textContent = u || _mobileInfoCache.primary_url || "—";
  }
  try {
    const resp = await fetch(`/api/mobile/qr?mode=${encodeURIComponent(mode)}&t=${Date.now()}`);
    if (!resp.ok) throw new Error("QR üretilemedi");
    const svg = await resp.text();
    if (frame) frame.innerHTML = svg;
  } catch (err) {
    if (frame) frame.textContent = err.message;
  }
}

async function openMobileInfoModal() {
  $("mobileInfoModal").hidden = false;
  $("mobileLanUrl").textContent = "Yükleniyor...";
  document.querySelectorAll("#mobileQrTabs .seg-item").forEach((b) => {
    b.onclick = () => _refreshMobileQr(b.dataset.qrmode);
  });
  if ($("btnCopyPairUrl")) {
    $("btnCopyPairUrl").onclick = () => copyPlainText($("mobilePairUrl").textContent, $("btnCopyPairUrl"), $("btnCopyPairUrl"), "Kopyala");
  }
  if ($("btnMobileEnableLan")) {
    $("btnMobileEnableLan").onclick = async () => {
      const r = await postJson("/api/security", { lan_enabled: true, lan_require_token: true });
      if (r.ok) {
        appendNotice("info", "LAN erişimi açıldı (bağlama adresi için sunucu yeniden başlatılabilir).");
        openMobileInfoModal();
      }
    };
  }
  try {
    const res = await fetch("/api/mobile/info");
    const data = await res.json();
    _mobileInfoCache = data;
    $("mobileLanUrl").textContent = data.primary_url || "—";
    if ($("mobileApkPill")) {
      if (data.apk_available) {
        $("mobileApkPill").className = "mobile-apk-pill";
        $("mobileApkPill").textContent = `✓ Android APK: ${data.apk_name} (${data.apk_size_mb} MB)`;
      } else {
        $("mobileApkPill").className = "mobile-apk-pill missing";
        $("mobileApkPill").textContent = "Android APK bulunamadı (Tarayıcı modu hazır)";
      }
    }
    if ($("mobileIosPill")) {
      if (data.ipa_available) {
        $("mobileIosPill").className = "mobile-apk-pill ios";
        $("mobileIosPill").textContent = `✓ iOS IPA & PWA Hazır: ${data.ipa_name} (${data.ipa_size_mb} MB)`;
      } else {
        $("mobileIosPill").className = "mobile-apk-pill ios";
        $("mobileIosPill").textContent = "✓ iOS Hazır (Safari Ana Ekrana Ekle · PWA)";
      }
    }
    if ($("mobileLanWarn")) $("mobileLanWarn").hidden = Boolean(data.lan_enabled);
    const hasAdb = Boolean(data.adb_available);
    if ($("mobileAdbBox")) $("mobileAdbBox").hidden = !hasAdb;
    $("mobileUsbUrl").textContent = data.adb_usb_url || "http://127.0.0.1:8787";
    const devs = data.adb_devices || [];
    const instBtn = $("btnMobileAdbInstall");
    if (instBtn) {
      instBtn.hidden = !(hasAdb && devs.length && data.apk_available);
      instBtn.onclick = async () => {
        instBtn.disabled = true;
        instBtn.textContent = "Kuruluyor...";
        const serial = String(devs[0] || "").split(/\s+/)[0] || "";
        try {
          const r = await postJson("/api/mobile/adb-install", { serial });
          $("mobileAdbStatus").textContent = r.message || "APK kuruldu ve başlatıldı!";
          appendNotice("info", r.message || "Telefon uygulaması kuruldu.");
        } catch (err) {
          $("mobileAdbStatus").textContent = `ADB kurulum hatası: ${err.message}`;
        } finally {
          instBtn.disabled = false;
          instBtn.textContent = "USB'den Kur & Aç";
        }
      };
    }
    if (!hasAdb) {
      $("mobileAdbStatus").textContent = "Aynı Wi-Fi ağındaki QR kodla anında bağlanabilirsiniz.";
    } else {
      $("mobileAdbStatus").textContent = devs.length
        ? `Bağlı USB/ADB cihazı: ${devs.length} adet — tek tıkla kurulum hazır.`
        : "Bağlı USB/ADB cihazı yok (Wi-Fi QR kodu kullanılabilir).";
    }
    _refreshMobileQr(_mobileQrMode);
  } catch (err) {
    $("mobileAdbStatus").textContent = String(err);
  }
}

function openDeleteConvModal(cid, title) {
  state.pendingDeleteConvId = cid;
  $("delConvTitle").textContent = `"${title}" sohbetini silmek istediğinize emin misiniz?`;
  $("deleteConvModal").hidden = false;
}

function closeDeleteConvModal() {
  state.pendingDeleteConvId = null;
  $("deleteConvModal").hidden = true;
}

const hubApiState = {
  loaded: false,
  loading: false,
  providers: [],
  models: [],
  selectedProvider: "all",
  filter: "all",
  sort: "recommended",
  query: "",
  renderLimit: 80,
};

function setHubTab(tab) {
  document.querySelectorAll("#hubTabs .seg-item").forEach((b) => b.classList.toggle("active", b.dataset.htab === tab));
  if ($("hubPaneApi")) $("hubPaneApi").hidden = tab !== "api";
  $("hubPaneDiscover").hidden = tab !== "discover";
  $("hubPaneInstalled").hidden = tab !== "installed";
  $("hubPaneDownloads").hidden = tab !== "downloads";
  if ($("hubSubtitle")) {
    const map = {
      api: "Bağlı API'lerin desteklediği tüm modelleri ara, seç, favorile veya özel Model ID ekle",
      discover: "Donanımına uygun yerel HuggingFace GGUF modellerini keşfet ve indir",
      installed: "Bilgisayarında kurulu yerel GGUF modellerini yönet",
      downloads: "Aktif ve tamamlanan yerel model indirmeleri",
    };
    $("hubSubtitle").textContent = map[tab] || "";
  }
  if (tab === "api") loadHubApiCatalog(false);
  if (tab === "installed") loadHubInstalled();
  if (tab === "downloads") loadHubDownloads();
}

function openHubModal(tab = "", opts = null) {
  if (!$("hubModal")) return;
  $("hubModal").hidden = false;
  const hasConnectedApi = (state.serverState?.providers || []).some((p) => p.connected && !p.is_local);
  const chosenTab = tab || (hasConnectedApi ? "api" : "discover");
  if (opts && chosenTab === "api") {
    if (opts.provider !== undefined) hubApiState.selectedProvider = String(opts.provider || "all");
    if (opts.query !== undefined) {
      hubApiState.query = String(opts.query || "");
      if ($("hubApiSearchInput")) $("hubApiSearchInput").value = hubApiState.query;
    }
    hubApiState.renderLimit = 80;
    setHubTab("api");
    return;
  }
  setHubTab(chosenTab);
  if (opts && (opts.query || opts.category)) {
    const q = String(opts.query || "");
    const cat = String(opts.category || "");
    if ($("hubSearchInput")) $("hubSearchInput").value = q;
    document.querySelectorAll("#hubCatRow .mini-action").forEach((b) => {
      b.classList.toggle("active", (b.dataset.cat || "") === cat);
    });
    runHubSearch(q, cat);
    loadHubHardwareOnly();
    return;
  }
  if (chosenTab === "discover") loadHubHardwareAndRecs();
}

function _formatCtxShort(n) {
  const v = Number(n || 0);
  if (!v) return "";
  if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(v % 1_000_000 === 0 ? 0 : 1)}M`;
  return `${Math.round(v / 1000)}K`;
}

function _formatPrice(inC, outC) {
  const a = Number(inC || 0);
  const b = Number(outC || 0);
  if (a <= 0 && b <= 0) return "";
  const fmt = (x) => (x < 0.01 ? x.toFixed(4) : x < 1 ? x.toFixed(3) : x.toFixed(2));
  return `$${fmt(a)} / $${fmt(b)} /M`;
}

async function loadHubApiCatalog(forceRefresh = false) {
  const host = $("hubApiList");
  if (!host) return;
  if (hubApiState.loading) return;
  if (hubApiState.loaded && !forceRefresh) {
    renderHubApiProviderPills();
    renderHubApiList();
    return;
  }
  hubApiState.loading = true;
  if ($("hubApiRefreshBtn")) {
    $("hubApiRefreshBtn").disabled = true;
    $("hubApiRefreshBtn").textContent = "Yükleniyor...";
  }
  host.innerHTML = `<div class="empty-state">Bağlı API sağlayıcılarından canlı model listesi çekiliyor...</div>`;
  try {
    const res = await fetch(`/api/providers/catalog?refresh=${forceRefresh ? "1" : "0"}`).then((r) => r.json());
    if (!res.ok) throw new Error(res.error || "API kataloğu okunamadı");
    hubApiState.providers = res.providers || [];
    hubApiState.models = res.models || [];
    hubApiState.loaded = true;
    if (
      hubApiState.selectedProvider !== "all" &&
      !hubApiState.providers.some((p) => p.id === hubApiState.selectedProvider)
    ) {
      hubApiState.selectedProvider = "all";
    }
    renderHubApiProviderPills();
    renderHubApiList();
  } catch (err) {
    host.innerHTML = `<div class="empty-state">${escHtml(err.message)}</div>`;
  } finally {
    hubApiState.loading = false;
    if ($("hubApiRefreshBtn")) {
      $("hubApiRefreshBtn").disabled = false;
      $("hubApiRefreshBtn").textContent = "Yenile";
    }
  }
}

function renderHubApiProviderPills() {
  const host = $("hubApiProvPills");
  const sel = $("hubApiCustomProv");
  const errBox = $("hubApiErrors");
  const customRow = $("hubApiCustomRow");
  const provs = hubApiState.providers || [];
  if (host) {
    if (!provs.length) {
      host.innerHTML = "";
    } else {
      const total = provs.reduce((acc, p) => acc + Number(p.total_models || 0), 0);
      const pills = [
        `<button class="mini-action${hubApiState.selectedProvider === "all" ? " active" : ""}" data-apid="all" type="button">Tümü (${total})</button>`,
        ...provs.map((p) => (
          `<button class="mini-action${hubApiState.selectedProvider === p.id ? " active" : ""}" data-apid="${escHtml(p.id)}" type="button">` +
          `${escHtml(p.name)} (${p.total_models})</button>`
        )),
      ];
      host.innerHTML = pills.join("");
      host.querySelectorAll("button[data-apid]").forEach((btn) => {
        btn.onclick = () => {
          hubApiState.selectedProvider = btn.dataset.apid;
          hubApiState.renderLimit = 80;
          renderHubApiProviderPills();
          renderHubApiList();
        };
      });
    }
  }
  if (sel) {
    const prev = sel.value;
    sel.innerHTML = provs.map((p) => `<option value="${escHtml(p.id)}">${escHtml(p.name)}</option>`).join("");
    if (hubApiState.selectedProvider !== "all" && provs.some((p) => p.id === hubApiState.selectedProvider)) {
      sel.value = hubApiState.selectedProvider;
    } else if (prev && provs.some((p) => p.id === prev)) {
      sel.value = prev;
    }
  }
  if (customRow) customRow.hidden = provs.length === 0;
  if (errBox) {
    const errs = provs.filter((p) => p.error);
    if (!errs.length) {
      errBox.hidden = true;
    } else {
      errBox.hidden = false;
      errBox.innerHTML = errs.map((p) => `<div><strong>${escHtml(p.name)}:</strong> ${escHtml(p.error)} (yedek liste gösteriliyor)</div>`).join("");
    }
  }
}

function renderHubApiList() {
  const host = $("hubApiList");
  const sum = $("hubApiSummary");
  if (!host) return;
  const provs = hubApiState.providers || [];
  if (!provs.length) {
    if (sum) sum.hidden = true;
    host.innerHTML =
      `<div class="empty-state" style="padding:28px 18px">` +
      `<div style="font-size:14px;color:#e5e9f5;margin-bottom:6px">Bağlı API sağlayıcısı bulunamadı</div>` +
      `<div style="font-size:12px;color:#8c98b5;margin-bottom:14px">OpenAI, OpenRouter, Groq, Anthropic, Gemini, DeepSeek veya özel endpoint bağlayarak desteklenen tüm modelleri buradan seçip kullanabilirsin.</div>` +
      `<button class="primary-btn compact" id="hubEmptyConnectBtn" type="button">Sağlayıcı / API Bağla</button>` +
      `</div>`;
    if ($("hubEmptyConnectBtn")) {
      $("hubEmptyConnectBtn").onclick = () => { $("hubModal").hidden = true; openProvidersModal(); };
    }
    return;
  }

  const q = hubApiState.query.trim().toLowerCase();
  const activeModel = state.serverState?.model || "";
  let list = hubApiState.models.filter((m) => {
    if (hubApiState.selectedProvider !== "all" && m.provider !== hubApiState.selectedProvider) return false;
    if (hubApiState.filter === "enabled" && !m.enabled_in_dropdown) return false;
    if (hubApiState.filter === "favorite" && !m.is_favorite) return false;
    if (hubApiState.filter === "vision" && !m.vision) return false;
    if (hubApiState.filter === "thinking" && !m.thinking) return false;
    if (hubApiState.filter === "free" && !m.is_free) return false;
    if (q) {
      const hay = `${m.label || ""} ${m.raw_id || ""} ${m.provider || ""} ${m.provider_name || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (hubApiState.sort === "name") {
    list.sort((a, b) => String(a.label || a.raw_id).localeCompare(String(b.label || b.raw_id)));
  } else if (hubApiState.sort === "context") {
    list.sort((a, b) => Number(b.context_window || 0) - Number(a.context_window || 0));
  } else if (hubApiState.sort === "price") {
    list.sort((a, b) => {
      const pa = a.is_free ? 0 : (Number(a.input_cost_per_m || 9999) + Number(a.output_cost_per_m || 9999));
      const pb = b.is_free ? 0 : (Number(b.input_cost_per_m || 9999) + Number(b.output_cost_per_m || 9999));
      return pa - pb;
    });
  } else {
    list.sort((a, b) => (
      (b.is_favorite ? 1 : 0) - (a.is_favorite ? 1 : 0) ||
      (b.enabled_in_dropdown ? 1 : 0) - (a.enabled_in_dropdown ? 1 : 0) ||
      (b.thinking ? 1 : 0) - (a.thinking ? 1 : 0) ||
      String(a.label || a.raw_id).localeCompare(String(b.label || b.raw_id))
    ));
  }

  const scopedAll = hubApiState.selectedProvider === "all"
    ? hubApiState.models
    : hubApiState.models.filter((m) => m.provider === hubApiState.selectedProvider);
  const enabledCount = scopedAll.filter((m) => m.enabled_in_dropdown).length;

  if (sum) {
    sum.hidden = false;
    const bulkBtns = hubApiState.selectedProvider !== "all"
      ? `<div class="api-summary-actions">` +
        `<button class="mini-action" id="hubApiEnableAllBtn" type="button">Tümünü Listeye Ekle</button>` +
        `<button class="mini-action" id="hubApiResetBtn" type="button">Varsayılana Dön</button>` +
        `</div>`
      : "";
    sum.innerHTML =
      `<span><strong>${list.length}</strong> model gösteriliyor · <strong>${enabledCount} / ${scopedAll.length}</strong> model sohbet listesinde</span>` +
      bulkBtns;
    if ($("hubApiEnableAllBtn")) {
      $("hubApiEnableAllBtn").onclick = () => bulkApiModelPref(hubApiState.selectedProvider, { enable_all: true });
    }
    if ($("hubApiResetBtn")) {
      $("hubApiResetBtn").onclick = () => bulkApiModelPref(hubApiState.selectedProvider, { reset_enabled: true });
    }
  }

  if (!list.length) {
    host.innerHTML = `<div class="empty-state">Filtreye uyan model bulunamadı. Yukarıdan özel Model ID ekleyebilir veya filtreyi temizleyebilirsin.</div>`;
    return;
  }

  const shown = list.slice(0, hubApiState.renderLimit);
  const rest = list.length - shown.length;
  host.innerHTML = shown.map((m) => {
    const isAct = m.id === activeModel;
    const ctxStr = _formatCtxShort(m.context_window);
    const priceStr = _formatPrice(m.input_cost_per_m, m.output_cost_per_m);
    const badges = [
      `<span class="api-badge api-badge-prov">${escHtml(String(m.provider || "").toUpperCase())}</span>`,
      ctxStr ? `<span class="api-badge">${escHtml(ctxStr)} bağlam</span>` : "",
      m.vision ? `<span class="api-badge api-badge-vis">Vision</span>` : "",
      m.thinking ? `<span class="api-badge api-badge-think">Düşünme</span>` : "",
      m.is_free ? `<span class="api-badge api-badge-free">Ücretsiz</span>` : (priceStr ? `<span class="api-badge">${escHtml(priceStr)}</span>` : ""),
      m.is_custom ? `<span class="api-badge api-badge-custom">Özel</span>` : "",
    ].filter(Boolean).join("");
    const rmBtn = m.is_custom
      ? `<button class="mini-action api-rm-btn" data-pid="${escHtml(m.provider)}" data-raw="${escHtml(m.raw_id)}" type="button" title="Özel modeli kaldır">Sil</button>`
      : "";
    return (
      `<div class="api-model-card${isAct ? " is-active" : ""}" data-qid="${escHtml(m.id)}">` +
      `<div class="api-model-row">` +
      `<div class="api-model-main">` +
      `<div class="api-model-title-line"><strong>${escHtml(m.label || m.raw_id)}</strong>${isAct ? `<span class="fit-badge fit-full_gpu">Aktif</span>` : ""}</div>` +
      `<div class="api-model-id" data-copy="${escHtml(m.raw_id)}" title="Model ID kopyalamak için tıkla">${escHtml(m.raw_id)}</div>` +
      `<div class="api-badges">${badges}</div>` +
      `</div>` +
      `<div class="api-model-actions">` +
      `<button class="api-star-btn${m.is_favorite ? " is-fav" : ""}" data-pid="${escHtml(m.provider)}" data-raw="${escHtml(m.raw_id)}" type="button" title="${m.is_favorite ? "Favoriden çıkar" : "Favorile"}">${m.is_favorite ? "★" : "☆"}</button>` +
      `<button class="api-toggle-btn${m.enabled_in_dropdown ? " is-on" : ""}" data-pid="${escHtml(m.provider)}" data-raw="${escHtml(m.raw_id)}" data-on="${m.enabled_in_dropdown ? "1" : "0"}" type="button" title="Sohbet model açılır listesinde göster/gizle">${m.enabled_in_dropdown ? "Listede ✓" : "Listeye Ekle"}</button>` +
      rmBtn +
      `<button class="primary-btn compact api-use-btn" data-pid="${escHtml(m.provider)}" data-raw="${escHtml(m.raw_id)}" data-qid="${escHtml(m.id)}" type="button">${isAct ? "Seçili" : "Kullan"}</button>` +
      `</div></div></div>`
    );
  }).join("") + (rest > 0 ? `<button class="subtle-btn compact hub-load-more-btn" id="hubApiLoadMoreBtn" type="button">Daha fazla göster (+${rest} model)</button>` : "");

  host.querySelectorAll(".api-model-id").forEach((el) => {
    el.onclick = () => {
      navigator.clipboard?.writeText(el.dataset.copy || "").catch(() => {});
      appendNotice("info", `Kopyalandı: ${el.dataset.copy}`);
    };
  });
  host.querySelectorAll(".api-star-btn").forEach((btn) => {
    btn.onclick = () => toggleApiModelPref(btn.dataset.pid, btn.dataset.raw, "favorite");
  });
  host.querySelectorAll(".api-toggle-btn").forEach((btn) => {
    btn.onclick = () => toggleApiModelPref(btn.dataset.pid, btn.dataset.raw, "enabled", btn.dataset.on !== "1");
  });
  host.querySelectorAll(".api-rm-btn").forEach((btn) => {
    btn.onclick = () => removeCustomApiModel(btn.dataset.pid, btn.dataset.raw);
  });
  host.querySelectorAll(".api-use-btn").forEach((btn) => {
    btn.onclick = () => useApiModel(btn.dataset.pid, btn.dataset.raw, btn.dataset.qid);
  });
  if ($("hubApiLoadMoreBtn")) {
    $("hubApiLoadMoreBtn").onclick = () => {
      hubApiState.renderLimit += 80;
      renderHubApiList();
    };
  }
}

async function toggleApiModelPref(pid, rawId, kind, enabledVal = true) {
  const m = hubApiState.models.find((x) => x.provider === pid && x.raw_id === rawId);
  if (!m) return;
  const prevFav = m.is_favorite;
  const prevEn = m.enabled_in_dropdown;
  if (kind === "favorite") {
    m.is_favorite = !m.is_favorite;
    if (m.is_favorite) m.enabled_in_dropdown = true;
  } else {
    m.enabled_in_dropdown = Boolean(enabledVal);
  }
  renderHubApiList();
  try {
    const body = kind === "favorite"
      ? { toggle_favorite: rawId }
      : { toggle_enabled: rawId, enabled_value: Boolean(enabledVal) };
    const res = await postJson(`/api/providers/${encodeURIComponent(pid)}/models`, body);
    if (res.state) applyServerState(res.state);
  } catch (err) {
    m.is_favorite = prevFav;
    m.enabled_in_dropdown = prevEn;
    renderHubApiList();
    appendNotice("error", err.message);
  }
}

async function bulkApiModelPref(pid, payload) {
  try {
    const res = await postJson(`/api/providers/${encodeURIComponent(pid)}/models`, payload);
    if (res.state) applyServerState(res.state);
    hubApiState.loaded = false;
    await loadHubApiCatalog(false);
  } catch (err) {
    appendNotice("error", err.message);
  }
}

async function removeCustomApiModel(pid, rawId) {
  hubApiState.models = hubApiState.models.filter((x) => !(x.provider === pid && x.raw_id === rawId && x.is_custom));
  renderHubApiList();
  try {
    const res = await postJson(`/api/providers/${encodeURIComponent(pid)}/models`, { remove_custom: rawId });
    if (res.state) applyServerState(res.state);
    hubApiState.loaded = false;
    await loadHubApiCatalog(false);
  } catch (err) {
    appendNotice("error", err.message);
    hubApiState.loaded = false;
    await loadHubApiCatalog(false);
  }
}

async function useApiModel(pid, rawId, qid) {
  const m = hubApiState.models.find((x) => x.id === qid);
  if (m && !m.enabled_in_dropdown) {
    m.enabled_in_dropdown = true;
    postJson(`/api/providers/${encodeURIComponent(pid)}/models`, { toggle_enabled: rawId, enabled_value: true })
      .then((res) => { if (res.state) applyServerState(res.state); })
      .catch(() => {});
  }
  $("hubModal").hidden = true;
  await updateConfig({ model: qid });
  appendNotice("info", `Aktif model: ${rawId} (${pid})`);
}

async function addCustomApiModel() {
  const pid = $("hubApiCustomProv")?.value || "";
  const rawId = ($("hubApiCustomId")?.value || "").trim();
  if (!pid || !rawId) {
    appendNotice("error", "Sağlayıcı seçin ve bir Model ID girin.");
    return;
  }
  try {
    const res = await postJson(`/api/providers/${encodeURIComponent(pid)}/models`, { add_custom: rawId });
    if (res.state) applyServerState(res.state);
    if ($("hubApiCustomId")) $("hubApiCustomId").value = "";
    const qid = `${pid}::${rawId}`;
    await updateConfig({ model: qid });
    hubApiState.loaded = false;
    await loadHubApiCatalog(false);
    appendNotice("info", `Özel model eklendi ve aktif edildi: ${rawId}`);
  } catch (err) {
    appendNotice("error", err.message);
  }
}

async function loadHubHardwareOnly() {
  try {
    const data = await fetch("/api/hardware").then((r) => r.json());
    if (data.hardware && $("hubHwBar")) {
      const g = data.hardware.gpu || {};
      $("hubHwBar").innerHTML =
        `<strong>Donanım:</strong> ${escHtml(g.name || "CPU")} (${g.vram_total_gb || 0} GB VRAM) · ` +
        `RAM: ${data.hardware.ram_total_gb} GB · Boş Disk: ${data.hardware.disk_free_gb} GB · Önerilen Motor: <strong>${escHtml(String(data.hardware.recommended_backend || "cpu").toUpperCase())}</strong>`;
    }
  } catch {}
}

async function loadHubHardwareAndRecs() {
  try {
    const data = await fetch("/api/hub/recommended").then((r) => r.json());
    if (data.hardware) {
      const g = data.hardware.gpu || {};
      $("hubHwBar").innerHTML =
        `<strong>Donanım:</strong> ${escHtml(g.name || "CPU")} (${g.vram_total_gb || 0} GB VRAM) · ` +
        `RAM: ${data.hardware.ram_total_gb} GB · Boş Disk: ${data.hardware.disk_free_gb} GB · Önerilen Motor: <strong>${escHtml(String(data.hardware.recommended_backend || "cpu").toUpperCase())}</strong>`;
    }
    renderHubSearchResults(data.items || []);
  } catch (err) {
    if ($("hubHwBar")) $("hubHwBar").textContent = `Donanım okunamadı: ${err.message}`;
  }
}

async function runHubSearch(query = "", category = "") {
  const host = $("hubResultsList");
  if (!host) return;
  host.innerHTML = `<div class="empty-state">HuggingFace GGUF modelleri aranıyor...</div>`;
  $("hubRepoDetail").hidden = true;
  try {
    const data = await fetch(`/api/hub/search?q=${encodeURIComponent(query)}&category=${encodeURIComponent(category)}`).then((r) => r.json());
    if (!data.ok) throw new Error(data.error || "Arama başarısız");
    renderHubSearchResults(data.items || []);
  } catch (err) {
    host.innerHTML = `<div class="empty-state">${escHtml(err.message)}</div>`;
  }
}

function renderHubSearchResults(items) {
  const host = $("hubResultsList");
  if (!host) return;
  if (!items.length) {
    host.innerHTML = `<div class="empty-state">Eşleşen GGUF model bulunamadı.</div>`;
    return;
  }
  host.innerHTML = items.map((it) => {
    const tags = [it.has_vision ? "Vision" : "", it.is_moe ? "MoE" : "", it.downloads ? `${it.downloads.toLocaleString()} indirme` : ""].filter(Boolean).join(" · ");
    return (
      `<div class="hub-card">` +
      `<div class="hub-card-top"><strong>${escHtml(it.title || it.repo_id)}</strong>` +
      `<button class="mini-action hub-inspect-btn" data-repo="${escHtml(it.repo_id)}" type="button">Sürümleri Gör</button></div>` +
      `<div class="hub-card-sub">${escHtml(it.desc || it.repo_id)}${tags ? ` · ${escHtml(tags)}` : ""}</div>` +
      `</div>`
    );
  }).join("");
  host.querySelectorAll(".hub-inspect-btn").forEach((btn) => {
    btn.onclick = () => inspectHubRepo(btn.dataset.repo);
  });
}

async function inspectHubRepo(repoId) {
  const box = $("hubRepoDetail");
  if (!box) return;
  box.hidden = false;
  box.innerHTML = `<div class="empty-state">${escHtml(repoId)} dosyaları ve uyumluluk analiz ediliyor...</div>`;
  try {
    const data = await fetch(`/api/hub/repo?repo_id=${encodeURIComponent(repoId)}`).then((r) => r.json());
    if (!data.ok) throw new Error(data.error || "Repo incelenemedi");
    const variants = (data.repo?.variants || []).slice(0, 14);
    box.innerHTML =
      `<div class="hub-card-top"><strong>${escHtml(repoId)}</strong>` +
      `<span class="hub-card-sub">${data.repo?.has_vision ? "Vision (mmproj) dahil" : "Metin/Kod"}</span></div>` +
      variants.map((v, idx) => {
        const fit = v.fit || {};
        const disabled = fit.fit_level === "incompatible" || !fit.enough_disk ? "disabled" : "";
        return (
          `<div class="hub-card">` +
          `<div class="hub-card-top"><span><strong>${escHtml(v.quant)}</strong> · ${fit.model_gb} GB${v.mmproj ? ` (+${fit.mmproj_gb} GB mmproj)` : ""}</span>` +
          `<span class="fit-badge fit-${escHtml(fit.fit_level || "cpu_only")}">${escHtml(fit.badge || "")}</span></div>` +
          `<div class="hub-card-top"><span class="hub-card-sub">${escHtml(fit.speed_hint || "")}${v.files.length > 1 ? ` · ${v.files.length} parça` : ""}</span>` +
          `<button class="primary-btn compact hub-dl-btn" data-idx="${idx}" type="button" ${disabled}>İndir &amp; Kullan</button></div>` +
          `</div>`
        );
      }).join("");
    box.querySelectorAll(".hub-dl-btn").forEach((btn) => {
      btn.onclick = async () => {
        const v = variants[Number(btn.dataset.idx)];
        try {
          const res = await postJson("/api/hub/download", {
            repo_id: repoId,
            model_id: v.id,
            files: v.files,
            mmproj: v.mmproj,
            total_bytes: v.total_bytes + (v.mmproj_bytes || 0),
            preset_params: v.fit?.recommended_preset || {},
          });
          if (res.ok) setHubTab("downloads");
        } catch (err) {
          appendNotice("error", err.message);
        }
      };
    });
  } catch (err) {
    box.innerHTML = `<div class="empty-state">${escHtml(err.message)}</div>`;
  }
}

async function loadHubInstalled() {
  const host = $("hubInstalledList");
  if (!host) return;
  try {
    const data = await fetch("/api/hub/installed").then((r) => r.json());
    const list = data.models || [];
    if (!list.length) {
      host.innerHTML = `<div class="empty-state">Henüz kurulu yerel GGUF model yok.</div>`;
      return;
    }
    host.innerHTML = list.map((m) => (
      `<div class="hub-card">` +
      `<div class="hub-card-top"><strong>${escHtml(m.id)}</strong><span class="hub-card-sub">${m.size_gb} GB${m.vision ? " · Vision" : ""}</span></div>` +
      `<div class="hub-card-top"><span class="hub-card-sub">${escHtml(m.path)}</span>` +
      `<div style="display:flex;gap:6px">` +
      `<button class="primary-btn compact hub-use-btn" data-id="${escHtml(m.id)}" type="button">Kullan</button>` +
      `<button class="mini-action hub-del-btn" data-id="${escHtml(m.id)}" type="button">Sil</button></div></div></div>`
    )).join("");
    host.querySelectorAll(".hub-use-btn").forEach((b) => {
      b.onclick = () => { updateConfig({ model: b.dataset.id }); $("hubModal").hidden = true; };
    });
    host.querySelectorAll(".hub-del-btn").forEach((b) => {
      b.onclick = () => {
        if (b.dataset.armed !== "1") {
          b.dataset.armed = "1";
          b.textContent = "Emin misin?";
          b.style.color = "#fb7185";
          setTimeout(() => {
            if (b.isConnected && b.dataset.armed === "1") {
              b.dataset.armed = "";
              b.textContent = "Sil";
              b.style.color = "";
            }
          }, 3000);
          return;
        }
        const id = b.dataset.id;
        b.closest(".hub-card")?.remove();
        fetch(`/api/hub/installed/${encodeURIComponent(id)}`, { method: "DELETE" })
          .then(async (r) => {
            if (!r.ok) {
              const d = await r.json().catch(() => ({}));
              throw new Error(d.error || "Silinemedi");
            }
          })
          .catch((err) => {
            appendNotice("error", err.message);
            loadHubInstalled();
          });
      };
    });
  } catch (err) {
    host.innerHTML = `<div class="empty-state">${escHtml(err.message)}</div>`;
  }
}

async function loadHubDownloads() {
  const host = $("hubDownloadsList");
  if (!host) return;
  try {
    const data = await fetch("/api/hub/downloads").then((r) => r.json());
    const jobs = data.jobs || [];
    if (!jobs.length) {
      host.innerHTML = `<div class="empty-state">Aktif veya geçmiş indirme yok.</div>`;
      return;
    }
    host.innerHTML = jobs.map((j) => (
      `<div class="hub-card">` +
      `<div class="hub-card-top"><strong>${escHtml(j.model_id)}</strong><span class="hub-card-sub">${escHtml(j.status)} · ${j.percent}%${j.speed_mb_s ? ` · ${j.speed_mb_s} MB/s` : ""}</span></div>` +
      `<div class="dl-bar"><div style="width:${j.percent}%"></div></div>` +
      (j.error ? `<div class="hub-card-sub" style="color:#fb7185">${escHtml(j.error)}</div>` : "") +
      `<div class="prov-form-row">` +
      (j.status === "downloading" ? `<button class="mini-action dl-act" data-jid="${j.job_id}" data-act="pause" type="button">Duraklat</button>` : "") +
      (j.status === "paused" || j.status === "error" ? `<button class="mini-action dl-act" data-jid="${j.job_id}" data-act="resume" type="button">Devam Et</button>` : "") +
      (j.status === "downloading" || j.status === "paused" ? `<button class="mini-action dl-act" data-jid="${j.job_id}" data-act="cancel" type="button">İptal</button>` : "") +
      (j.status === "completed" ? `<button class="primary-btn compact dl-use" data-id="${escHtml(j.model_id)}" type="button">Hemen Kullan</button>` : "") +
      `</div></div>`
    )).join("");
    host.querySelectorAll(".dl-act").forEach((b) => {
      b.onclick = () => {
        const card = b.closest(".hub-card");
        const stEl = card?.querySelector(".hub-card-sub");
        const act = b.dataset.act;
        if (stEl && act === "pause") stEl.textContent = "paused";
        if (stEl && act === "cancel") stEl.textContent = "cancelled";
        if (stEl && act === "resume") stEl.textContent = "downloading";
        postJson(`/api/hub/downloads/${b.dataset.jid}/${act}`, {})
          .then(() => loadHubDownloads())
          .catch((err) => appendNotice("error", err.message));
      };
    });
    host.querySelectorAll(".dl-use").forEach((b) => {
      b.onclick = () => { updateConfig({ model: b.dataset.id }); $("hubModal").hidden = true; };
    });
  } catch (err) {
    host.innerHTML = `<div class="empty-state">${escHtml(err.message)}</div>`;
  }
}

function openProvidersModal() {
  if (!$("providersModal")) return;
  $("providersModal").hidden = false;
  loadProvidersModal();
}

async function loadProvidersModal() {
  const host = $("providersList");
  const statusEl = $("provStatusLine");
  try {
    const [pData, sData] = await Promise.all([
      fetch("/api/providers").then((r) => r.json()),
      fetch("/api/security").then((r) => r.json()).catch(() => null),
    ]);
    if (sData?.ok && $("btnToggleLan")) {
      $("btnToggleLan").textContent = sData.lan_enabled ? "LAN Açık (Token Korumalı)" : "Sadece Localhost (Kapalı)";
      $("btnToggleLan").dataset.enabled = sData.lan_enabled ? "1" : "0";
    }
    const list = (pData.providers || []).filter((p) => p.id !== "local");
    host.innerHTML = list.map((p) => (
      `<div class="prov-card">` +
      `<div class="prov-card-top"><strong>${escHtml(p.name)}</strong>` +
      `<span class="fit-badge ${p.connected ? "fit-full_gpu" : "fit-cpu_only"}">${p.connected ? "Bağlı" : "Kapalı"}${p.key_masked ? ` · ${escHtml(p.key_masked)}` : ""}</span></div>` +
      `<div class="prov-form-row">` +
      (p.id === "custom" ? `<input type="text" class="prov-url-in" data-pid="${p.id}" value="${escHtml(p.base_url || "")}" placeholder="https://api.ornek.com/v1" />` : "") +
      (p.requires_key || p.id === "custom" ? `<input type="password" class="prov-key-in" data-pid="${p.id}" placeholder="API Anahtarı..." />` : "") +
      (p.id === "custom" ? `<input type="text" class="prov-model-in" data-pid="${p.id}" placeholder="Model ID (opsiyonel)" />` : "") +
      `<button class="primary-btn compact prov-save-btn" data-pid="${p.id}" type="button">${p.connected ? "Güncelle" : "Bağla"}</button>` +
      `<button class="mini-action prov-test-btn" data-pid="${p.id}" type="button">Test</button>` +
      (p.connected ? `<button class="mini-action prov-models-btn" data-pid="${p.id}" type="button">Modelleri Seç (${Number(p.model_count || 0)})</button>` : "") +
      (p.connected ? `<button class="mini-action prov-disc-btn" data-pid="${p.id}" type="button">Kes</button>` : "") +
      `</div></div>`
    )).join("");

    host.querySelectorAll(".prov-models-btn").forEach((btn) => {
      btn.onclick = () => {
        $("providersModal").hidden = true;
        hubApiState.loaded = false;
        openHubModal("api", { provider: btn.dataset.pid });
      };
    });

    host.querySelectorAll(".prov-save-btn").forEach((btn) => {
      btn.onclick = async () => {
        const pid = btn.dataset.pid;
        const keyIn = host.querySelector(`.prov-key-in[data-pid="${pid}"]`);
        const urlIn = host.querySelector(`.prov-url-in[data-pid="${pid}"]`);
        const modIn = host.querySelector(`.prov-model-in[data-pid="${pid}"]`);
        try {
          const res = await postJson(`/api/providers/${pid}/connect`, {
            api_key: keyIn?.value || undefined,
            base_url: urlIn?.value || undefined,
            custom_model: modIn?.value || undefined,
          });
          hubApiState.loaded = false;
          const cnt = Number(res.model_count || 0);
          if (statusEl) {
            statusEl.hidden = false;
            statusEl.className = res.catalog_error ? "notice-line error" : "notice-line";
            statusEl.textContent = res.catalog_error
              ? `${pid} kaydedildi (canlı liste uyarısı: ${res.catalog_error})`
              : `${pid} bağlandı — ${cnt} model bulundu. "Modelleri Seç" ile istediğini açabilirsin.`;
          }
          if (res.state) applyServerState(res.state);
          loadProvidersModal();
        } catch (err) {
          if (statusEl) { statusEl.hidden = false; statusEl.className = "notice-line error"; statusEl.textContent = err.message; }
        }
      };
    });
    host.querySelectorAll(".prov-test-btn").forEach((btn) => {
      btn.onclick = async () => {
        const pid = btn.dataset.pid;
        try {
          const res = await postJson(`/api/providers/${pid}/test`, {});
          if (statusEl) { statusEl.hidden = false; statusEl.className = "notice-line"; statusEl.textContent = res.message || "Bağlantı OK"; }
        } catch (err) {
          if (statusEl) { statusEl.hidden = false; statusEl.className = "notice-line error"; statusEl.textContent = err.message; }
        }
      };
    });
    host.querySelectorAll(".prov-disc-btn").forEach((btn) => {
      btn.onclick = () => {
        const card = btn.closest(".prov-card");
        const badge = card?.querySelector(".fit-badge");
        if (badge) { badge.className = "fit-badge fit-cpu_only"; badge.textContent = "Kapalı"; }
        btn.remove();
        fetch(`/api/providers/${btn.dataset.pid}/disconnect`, { method: "DELETE" })
          .then(() => loadProvidersModal())
          .catch((err) => appendNotice("error", err.message));
      };
    });
  } catch (err) {
    if (host) host.innerHTML = `<div class="empty-state">${escHtml(err.message)}</div>`;
  }
}

function wireHubAndProvidersUI() {
  if ($("navOpenHub")) $("navOpenHub").onclick = () => openHubModal("");
  if ($("closeHubModal")) $("closeHubModal").onclick = () => ($("hubModal").hidden = true);
  document.querySelectorAll("#hubTabs .seg-item").forEach((b) => { b.onclick = () => setHubTab(b.dataset.htab); });
  if ($("hubApiRefreshBtn")) $("hubApiRefreshBtn").onclick = () => loadHubApiCatalog(true);
  if ($("hubApiConnectBtn")) $("hubApiConnectBtn").onclick = () => { $("hubModal").hidden = true; openProvidersModal(); };
  if ($("hubApiSearchInput")) {
    $("hubApiSearchInput").addEventListener("input", () => {
      hubApiState.query = $("hubApiSearchInput").value;
      hubApiState.renderLimit = 80;
      renderHubApiList();
    });
  }
  if ($("hubApiSortSelect")) {
    $("hubApiSortSelect").onchange = () => {
      hubApiState.sort = $("hubApiSortSelect").value;
      renderHubApiList();
    };
  }
  document.querySelectorAll("#hubApiFilters .mini-action").forEach((b) => {
    b.onclick = () => {
      document.querySelectorAll("#hubApiFilters .mini-action").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      hubApiState.filter = b.dataset.af || "all";
      hubApiState.renderLimit = 80;
      renderHubApiList();
    };
  });
  if ($("hubApiCustomAddBtn")) $("hubApiCustomAddBtn").onclick = () => addCustomApiModel();
  if ($("hubApiCustomId")) {
    $("hubApiCustomId").addEventListener("keydown", (e) => {
      if (e.key === "Enter") addCustomApiModel();
    });
  }
  if ($("hubSearchBtn")) $("hubSearchBtn").onclick = () => runHubSearch($("hubSearchInput").value);
  if ($("hubSearchInput")) {
    $("hubSearchInput").addEventListener("keydown", (e) => {
      if (e.key === "Enter") runHubSearch($("hubSearchInput").value);
    });
  }
  document.querySelectorAll("#hubCatRow .mini-action").forEach((b) => {
    b.onclick = () => {
      document.querySelectorAll("#hubCatRow .mini-action").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      const cat = b.dataset.cat || "";
      if (!cat && !$("hubSearchInput").value.trim()) loadHubHardwareAndRecs();
      else runHubSearch($("hubSearchInput").value.trim(), cat);
    };
  });

  if ($("navOpenProviders")) $("navOpenProviders").onclick = () => openProvidersModal();
  if ($("closeProvidersModal")) $("closeProvidersModal").onclick = () => ($("providersModal").hidden = true);
  if ($("btnOpenRouterOAuth")) {
    $("btnOpenRouterOAuth").onclick = async () => {
      try {
        const res = await fetch("/api/auth/openrouter/start").then((r) => r.json());
        if (!res.ok || !res.auth_url) throw new Error(res.error || "OAuth başlatılamadı");
        if (window.pywebview?.api?.open_external) window.pywebview.api.open_external(res.auth_url);
        else window.open(res.auth_url, "_blank", "noopener");
      } catch (err) {
        if ($("provStatusLine")) { $("provStatusLine").hidden = false; $("provStatusLine").textContent = err.message; }
      }
    };
  }
  if ($("btnDiscoverLocal")) {
    $("btnDiscoverLocal").onclick = async () => {
      const res = await fetch("/api/providers/discover-local").then((r) => r.json());
      const eng = res.engines || {};
      const parts = [];
      if (eng.ollama?.online) parts.push(`Ollama (${eng.ollama.models.length} model)`);
      if (eng.lmstudio?.online) parts.push(`LM Studio (${eng.lmstudio.models.length} model)`);
      if ($("provStatusLine")) {
        $("provStatusLine").hidden = false;
        $("provStatusLine").textContent = parts.length ? `Bulundu: ${parts.join(", ")}` : "Yerel Ollama/LM Studio çalışmıyor.";
      }
    };
  }
  if ($("btnToggleLan")) {
    $("btnToggleLan").onclick = async () => {
      const cur = $("btnToggleLan").dataset.enabled === "1";
      const res = await postJson("/api/security", { lan_enabled: !cur, lan_require_token: true });
      if (res.ok) {
        $("btnToggleLan").textContent = res.lan_enabled ? "LAN Açık (Token Korumalı)" : "Sadece Localhost (Kapalı)";
        $("btnToggleLan").dataset.enabled = res.lan_enabled ? "1" : "0";
        appendNotice("info", "LAN ayarı kaydedildi (sunucu yeniden başlatıldığında bağlama adresi güncellenir).");
      }
    };
  }
  if ($("closeOnboardingModal")) $("closeOnboardingModal").onclick = () => {
    $("onboardingModal").hidden = true; state.onboardingDismissed = true;
    try { localStorage.setItem("localai_onboarding_done", "1"); } catch {}
  };
  if ($("onboardPickCloud")) $("onboardPickCloud").onclick = () => {
    $("onboardingModal").hidden = true; state.onboardingDismissed = true;
    try { localStorage.setItem("localai_onboarding_done", "1"); } catch {}
    openProvidersModal();
  };
  if ($("onboardPickLocal")) $("onboardPickLocal").onclick = () => {
    $("onboardingModal").hidden = true; state.onboardingDismissed = true;
    try { localStorage.setItem("localai_onboarding_done", "1"); } catch {}
    openHubModal("discover");
  };
}

// =========================================================================
// VOICE DICTATION & REALTIME FULL-DUPLEX VOICE CHAT + SKYDIVE ORB UI
// =========================================================================

const voiceDictate = {
  recording: false,
  finishing: false,
  ws: null,
  mediaStream: null,
  audioCtx: null,
  micSrc: null,
  micProc: null,
  analyser: null,
  rafId: null,
  timerId: null,
  startedAt: 0,
  cancelled: false,
  origValue: "",
  prefix: "",
  suffix: "",
  origStart: 0,
  origEnd: 0,
};

const voiceChat = {
  open: false,
  ws: null,
  stateName: "connecting",
  muted: false,
  skydive: true,
  audioCtx: null,
  mediaStream: null,
  micSource: null,
  micProc: null,
  micAnalyser: null,
  outAnalyser: null,
  playQueue: [],
  nextPlayTime: 0,
  activeSources: [],
  orbRaf: null,
  orbPhase: 0,
  smoothAmp: 0,
  assistantText: "",
  config: null,
};

function _fmtSec(sec) {
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

const _nativeMic = {
  active: false,
  reqSeq: 0,
  pending: new Map(),
  onFrame: null,
  onRms: null,
  onError: null,
  waveHist: new Array(24).fill(0),
};

function _hasNativeMic() {
  return Boolean(window.__LOCALAI_NATIVE_MIC__ && window.ReactNativeWebView);
}

window.__localaiNativeMicResult = (reqId, ok, errMsg) => {
  const entry = _nativeMic.pending.get(reqId);
  if (!entry) return;
  _nativeMic.pending.delete(reqId);
  if (ok) {
    _nativeMic.active = true;
    entry.resolve(true);
  } else {
    _nativeMic.active = false;
    entry.reject(new Error(errMsg || "Mikrofon başlatılamadı."));
  }
};

window.__localaiNativeMicFrame = (b64, rms) => {
  if (!_nativeMic.active) return;
  const r = Number(rms) || 0;
  _nativeMic.waveHist.shift();
  _nativeMic.waveHist.push(Math.min(1, r * 4.5));
  if (typeof _nativeMic.onRms === "function") _nativeMic.onRms(r);
  if (typeof _nativeMic.onFrame === "function" && b64) {
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    _nativeMic.onFrame(bytes.buffer);
  }
};

window.__localaiNativeMicError = (errMsg) => {
  _nativeMic.active = false;
  if (typeof _nativeMic.onError === "function") _nativeMic.onError(String(errMsg || "Mikrofon akışı kesildi."));
};

function _nativeMicStart(mode, onFrame, onRms, onError) {
  return new Promise((resolve, reject) => {
    const reqId = ++_nativeMic.reqSeq;
    _nativeMic.onFrame = onFrame;
    _nativeMic.onRms = onRms;
    _nativeMic.onError = onError;
    _nativeMic.waveHist.fill(0);
    const timer = setTimeout(() => {
      if (_nativeMic.pending.has(reqId)) {
        _nativeMic.pending.delete(reqId);
        reject(new Error("Mikrofon yanıt vermedi (zaman aşımı)."));
      }
    }, 15000);
    _nativeMic.pending.set(reqId, {
      resolve: (v) => { clearTimeout(timer); resolve(v); },
      reject: (e) => { clearTimeout(timer); reject(e); },
    });
    window.ReactNativeWebView.postMessage(JSON.stringify({ type: "NATIVE_MIC_START", mode, reqId }));
  });
}

function _nativeMicStop() {
  _nativeMic.active = false;
  _nativeMic.onFrame = null;
  _nativeMic.onRms = null;
  _nativeMic.onError = null;
  _nativeMic.waveHist.fill(0);
  if (_hasNativeMic()) {
    try { window.ReactNativeWebView.postMessage(JSON.stringify({ type: "NATIVE_MIC_STOP" })); } catch {}
  }
}

function _micUnavailableMsg() {
  if (!window.isSecureContext && location.hostname !== "127.0.0.1" && location.hostname !== "localhost") {
    return "Tarayıcı güvenlik kısıtlaması nedeniyle HTTP yerel ağ adresinde mikrofon kapalıdır. Güncel LocalAI Studio Android uygulamasını kullanın veya HTTPS / USB ADB (127.0.0.1) ile bağlanın.";
  }
  return "Mikrofon erişimi bu ortamda desteklenmiyor.";
}

function _stopDictateMedia() {
  if (voiceDictate.useNative) {
    _nativeMicStop();
    voiceDictate.useNative = false;
  }
  if (voiceDictate.rafId) cancelAnimationFrame(voiceDictate.rafId);
  if (voiceDictate.timerId) clearInterval(voiceDictate.timerId);
  voiceDictate.rafId = null;
  voiceDictate.timerId = null;
  if (voiceDictate.micProc) {
    try { voiceDictate.micProc.disconnect(); } catch {}
    voiceDictate.micProc = null;
  }
  if (voiceDictate.micSrc) {
    try { voiceDictate.micSrc.disconnect(); } catch {}
    voiceDictate.micSrc = null;
  }
  if (voiceDictate.mediaStream) {
    voiceDictate.mediaStream.getTracks().forEach((t) => t.stop());
    voiceDictate.mediaStream = null;
  }
  if (voiceDictate.audioCtx) {
    voiceDictate.audioCtx.close().catch(() => {});
    voiceDictate.audioCtx = null;
  }
  voiceDictate.analyser = null;
}

function _drawDictateWave() {
  const cvs = $("dictateWaveCanvas");
  if (!cvs || !voiceDictate.recording) return;
  if (!voiceDictate.useNative && !voiceDictate.analyser) return;
  const ctx = cvs.getContext("2d");
  const w = cvs.width;
  const h = cvs.height;
  const buf = voiceDictate.analyser ? new Uint8Array(voiceDictate.analyser.frequencyBinCount) : null;
  const loop = () => {
    if (!voiceDictate.recording) return;
    if (!voiceDictate.useNative && !voiceDictate.analyser) return;
    ctx.clearRect(0, 0, w, h);
    const bars = 24;
    const barW = 3.5;
    const gap = (w - bars * barW) / Math.max(1, bars - 1);
    if (voiceDictate.useNative) {
      for (let i = 0; i < bars; i++) {
        const v = _nativeMic.waveHist[i] || 0;
        const bh = Math.max(3, Math.min(h - 2, 3 + v * (h - 2)));
        const x = i * (barW + gap);
        const y = (h - bh) / 2;
        ctx.fillStyle = v > 0.35 ? "#f87171" : "rgba(248, 113, 113, 0.55)";
        ctx.fillRect(x, y, barW, bh);
      }
    } else {
      voiceDictate.analyser.getByteFrequencyData(buf);
      const step = Math.max(1, Math.floor((buf.length * 0.6) / bars));
      for (let i = 0; i < bars; i++) {
        const v = buf[i * step] / 255;
        const bh = Math.max(3, Math.min(h - 2, 3 + v * (h - 2)));
        const x = i * (barW + gap);
        const y = (h - bh) / 2;
        ctx.fillStyle = v > 0.35 ? "#f87171" : "rgba(248, 113, 113, 0.55)";
        ctx.fillRect(x, y, barW, bh);
      }
    }
    voiceDictate.rafId = requestAnimationFrame(loop);
  };
  loop();
}

function _applyLiveDictationText(text) {
  const ta = $("promptInput");
  if (!ta) return;
  const clean = String(text || "").trim();
  if (!clean) {
    ta.value = voiceDictate.prefix + voiceDictate.suffix;
    ta.setSelectionRange(voiceDictate.prefix.length, voiceDictate.prefix.length);
  } else {
    const needPre = voiceDictate.prefix.length > 0 && !/\s$/.test(voiceDictate.prefix) ? " " : "";
    const needPost = voiceDictate.suffix.length > 0 && !/^\s/.test(voiceDictate.suffix) ? " " : "";
    ta.value = voiceDictate.prefix + needPre + clean + needPost + voiceDictate.suffix;
    const cur = voiceDictate.prefix.length + needPre.length + clean.length;
    ta.setSelectionRange(cur, cur);
  }
  ta.dispatchEvent(new Event("input", { bubbles: true }));
  ta.scrollTop = ta.scrollHeight;
}

function _clearDictateUI() {
  const box = document.querySelector(".composer-box");
  if (box) box.classList.remove("is-dictating", "is-refining");
  if ($("promptInput")) $("promptInput").classList.remove("dictating");
  if ($("dictateStrip")) { $("dictateStrip").hidden = true; $("dictateStrip").classList.remove("busy"); }
  if ($("dictateLatency")) $("dictateLatency").hidden = true;
  if ($("voiceDictateBtn")) $("voiceDictateBtn").classList.remove("recording");
}

function cancelVoiceDictation() {
  if (!voiceDictate.recording && !voiceDictate.finishing) return;
  voiceDictate.cancelled = true;
  voiceDictate.recording = false;
  voiceDictate.finishing = false;
  if (voiceDictate.ws) {
    try {
      if (voiceDictate.ws.readyState === WebSocket.OPEN) {
        voiceDictate.ws.send(JSON.stringify({ type: "cancel" }));
      }
      voiceDictate.ws.close();
    } catch {}
    voiceDictate.ws = null;
  }
  _stopDictateMedia();
  const ta = $("promptInput");
  if (ta) {
    ta.value = voiceDictate.origValue;
    ta.setSelectionRange(voiceDictate.origStart, voiceDictate.origEnd);
    ta.dispatchEvent(new Event("input", { bubbles: true }));
    ta.focus();
  }
  _clearDictateUI();
}

async function finishVoiceDictation() {
  if (!voiceDictate.recording || voiceDictate.finishing) return;
  voiceDictate.cancelled = false;
  voiceDictate.recording = false;
  voiceDictate.finishing = true;
  const box = document.querySelector(".composer-box");
  if (box) box.classList.add("is-refining");
  if ($("dictateLabel")) $("dictateLabel").textContent = "Son hal veriliyor...";
  if ($("dictateStrip")) $("dictateStrip").classList.add("busy");
  if ($("voiceDictateBtn")) $("voiceDictateBtn").classList.remove("recording");
  _stopDictateMedia();
  if (voiceDictate.ws && voiceDictate.ws.readyState === WebSocket.OPEN) {
    try {
      voiceDictate.ws.send(JSON.stringify({ type: "finish" }));
      // Safety timeout so UI never gets stuck if socket dies mid-finish
      setTimeout(() => {
        if (voiceDictate.finishing) {
          voiceDictate.finishing = false;
          if (voiceDictate.ws) { try { voiceDictate.ws.close(); } catch {} voiceDictate.ws = null; }
          _clearDictateUI();
        }
      }, 22000);
      return;
    } catch {}
  }
  voiceDictate.finishing = false;
  _clearDictateUI();
}

async function startVoiceDictation() {
  if (voiceDictate.recording || voiceDictate.finishing) return;
  const useNative = _hasNativeMic();
  if (!useNative && !navigator.mediaDevices?.getUserMedia) {
    appendNotice("error", _micUnavailableMsg());
    return;
  }
  const ta = $("promptInput");
  voiceDictate.origValue = ta ? ta.value : "";
  voiceDictate.origStart = ta ? (ta.selectionStart ?? ta.value.length) : 0;
  voiceDictate.origEnd = ta ? (ta.selectionEnd ?? ta.value.length) : 0;
  voiceDictate.prefix = voiceDictate.origValue.slice(0, voiceDictate.origStart);
  voiceDictate.suffix = voiceDictate.origValue.slice(voiceDictate.origEnd);
  voiceDictate.cancelled = false;
  voiceDictate.finishing = false;
  voiceDictate.recording = true;
  voiceDictate.useNative = useNative;
  voiceDictate.startedAt = Date.now();

  const box = document.querySelector(".composer-box");
  if (box) box.classList.add("is-dictating");
  if (ta) { ta.classList.add("dictating"); ta.focus(); }
  if ($("dictateStrip")) { $("dictateStrip").hidden = false; $("dictateStrip").classList.remove("busy"); }
  if ($("dictateLabel")) $("dictateLabel").textContent = "Dinliyor...";
  if ($("dictateTimer")) $("dictateTimer").textContent = "00:00";
  if ($("dictateLatency")) $("dictateLatency").hidden = true;
  if ($("voiceDictateBtn")) $("voiceDictateBtn").classList.add("recording");

  try {
    let ac = null;
    let micSrc = null;
    if (!useNative) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      ac = new AudioCtx();
      if (ac.state === "suspended") await ac.resume().catch(() => {});
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
      });
      if (!voiceDictate.recording || voiceDictate.cancelled) {
        stream.getTracks().forEach((t) => t.stop());
        ac.close().catch(() => {});
        return;
      }
      voiceDictate.audioCtx = ac;
      voiceDictate.mediaStream = stream;
      micSrc = ac.createMediaStreamSource(stream);
      const an = ac.createAnalyser();
      an.fftSize = 128;
      micSrc.connect(an);
      voiceDictate.micSrc = micSrc;
      voiceDictate.analyser = an;
    }

    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/dictate`);
    ws.binaryType = "arraybuffer";
    voiceDictate.ws = ws;

    ws.onopen = async () => {
      if (!voiceDictate.recording || voiceDictate.cancelled) { ws.close(); return; }
      if (voiceDictate.prefix) {
        ws.send(JSON.stringify({ type: "context", text: voiceDictate.prefix.slice(-160) }));
      }
      if (useNative) {
        try {
          await _nativeMicStart(
            "dictate",
            (pcmBuf) => {
              if (voiceDictate.recording && ws.readyState === WebSocket.OPEN) ws.send(pcmBuf);
            },
            null,
            (errMsg) => {
              appendNotice("error", `Mikrofon hatası: ${errMsg}`);
              cancelVoiceDictation();
            },
          );
        } catch (err) {
          appendNotice("error", `Mikrofon açılamadı: ${err.message}`);
          cancelVoiceDictation();
        }
      } else {
        voiceDictate.micProc = await _attachPcmCapture(
          ac,
          micSrc,
          (pcmBuf) => {
            if (voiceDictate.recording && ws.readyState === WebSocket.OPEN) ws.send(pcmBuf);
          },
          null,
        );
      }
    };

    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        const mt = msg.type;
        if (mt === "dictate_state") {
          const st = msg.state;
          if ($("dictateLabel")) {
            $("dictateLabel").textContent = st === "speaking"
              ? "Anlık yazılıyor..."
              : st === "refining"
                ? "Netleştiriliyor..."
                : st === "finalizing"
                  ? "Son hal veriliyor..."
                  : "Dinliyor...";
          }
          if ($("dictateStrip")) $("dictateStrip").classList.toggle("busy", st === "finalizing" || st === "refining");
        } else if (mt === "dictate_update") {
          if (voiceDictate.cancelled) return;
          _applyLiveDictationText(msg.full || "");
          if (msg.stt_ms >= 40 && $("dictateLatency")) {
            $("dictateLatency").hidden = false;
            $("dictateLatency").textContent = `${msg.stt_ms} ms`;
          }
        } else if (mt === "dictate_final") {
          if (!voiceDictate.cancelled && msg.full !== undefined) {
            _applyLiveDictationText(msg.full || "");
          }
          voiceDictate.finishing = false;
          voiceDictate.recording = false;
          _stopDictateMedia();
          if (voiceDictate.ws) { try { voiceDictate.ws.close(); } catch {} voiceDictate.ws = null; }
          _clearDictateUI();
          if ($("promptInput")) $("promptInput").focus();
          if (!voiceDictate.cancelled && msg.auto_send && String(msg.full || "").trim()) {
            sendPrompt();
          }
        } else if (mt === "dictate_error") {
          appendNotice("error", `Sesli yazım hatası: ${msg.error || "bilinmeyen"}`);
        }
      } catch {}
    };

    ws.onerror = () => {
      if (voiceDictate.recording || voiceDictate.finishing) {
        appendNotice("error", "Canlı dikte bağlantısı kurulamadı.");
        cancelVoiceDictation();
      }
    };

    ws.onclose = () => {
      if (voiceDictate.finishing) {
        voiceDictate.finishing = false;
        _clearDictateUI();
      } else if (voiceDictate.recording) {
        voiceDictate.recording = false;
        _stopDictateMedia();
        _clearDictateUI();
      }
    };

    voiceDictate.timerId = setInterval(() => {
      if ($("dictateTimer")) $("dictateTimer").textContent = _fmtSec((Date.now() - voiceDictate.startedAt) / 1000);
    }, 250);
    _drawDictateWave();
  } catch (err) {
    voiceDictate.recording = false;
    _stopDictateMedia();
    _clearDictateUI();
    appendNotice("error", `Mikrofon açılamadı: ${err.message}`);
  }
}

function toggleVoiceDictation() {
  if (voiceDictate.recording) finishVoiceDictation();
  else startVoiceDictation();
}

function _setVoiceUIState(stName, detail = "") {
  voiceChat.stateName = stName;
  const labels = {
    connecting: "Bağlanıyor...",
    listening: "Dinliyor...",
    thinking: "Düşünüyor...",
    speaking: "Konuşuyor...",
    muted: "Mikrofon sessizde",
    skydive: "Skydive aktif",
  };
  const dot = $("voiceStateDot");
  if (dot) {
    dot.className = "voice-live-dot";
    if (voiceChat.skydive && stName !== "muted") dot.classList.add("skydive");
    else if (stName === "thinking" || stName === "speaking" || stName === "muted") dot.classList.add(stName);
  }
  if ($("voiceStateText")) $("voiceStateText").textContent = detail || labels[stName] || stName;
  if ($("voiceInterruptBtn")) $("voiceInterruptBtn").hidden = !(stName === "speaking" || stName === "thinking");
}

function _flushVoiceAudio() {
  for (const src of voiceChat.activeSources) {
    try { src.stop(0); } catch {}
  }
  voiceChat.activeSources = [];
  voiceChat.playQueue = [];
  if (voiceChat.audioCtx) voiceChat.nextPlayTime = voiceChat.audioCtx.currentTime;
}

async function _attachPcmCapture(ac, micSrc, onPcmFrame, onRms) {
  if (ac.audioWorklet && typeof AudioWorkletNode !== "undefined") {
    try {
      await ac.audioWorklet.addModule("/static/worklets/pcm_processor.js?v=20261223_sttpro1");
      const node = new AudioWorkletNode(ac, "localai-pcm-processor");
      node.port.onmessage = (ev) => {
        const d = ev.data;
        if (!d) return;
        if (typeof onRms === "function" && typeof d.rms === "number") onRms(d.rms);
        if (typeof onPcmFrame === "function" && d.pcm) onPcmFrame(d.pcm);
      };
      micSrc.connect(node);
      return node;
    } catch {}
  }
  const proc = ac.createScriptProcessor(1024, 1, 1);
  proc.onaudioprocess = (ev) => {
    const input = ev.inputBuffer.getChannelData(0);
    if (typeof onRms === "function") {
      let sq = 0;
      for (let i = 0; i < input.length; i++) sq += input[i] * input[i];
      onRms(Math.sqrt(sq / input.length));
    }
    if (typeof onPcmFrame === "function") {
      const pcm16 = _downsampleToPCM16(input, ac.sampleRate, 16000);
      onPcmFrame(pcm16.buffer);
    }
  };
  micSrc.connect(proc);
  proc.connect(ac.destination);
  return proc;
}

async function _enqueueVoiceAudioBuffer(arrayBuf) {
  if (!voiceChat.open || !voiceChat.audioCtx || !arrayBuf || !arrayBuf.byteLength) return;
  try {
    const audioBuf = await voiceChat.audioCtx.decodeAudioData(arrayBuf.slice(0));
    if (!voiceChat.open) return;
    const ac = voiceChat.audioCtx;
    if (ac.state === "suspended") await ac.resume().catch(() => {});
    const src = ac.createBufferSource();
    src.buffer = audioBuf;
    src.connect(voiceChat.outAnalyser || ac.destination);
    const now = ac.currentTime;
    const startAt = Math.max(now + 0.015, voiceChat.nextPlayTime || now);
    voiceChat.nextPlayTime = startAt + audioBuf.duration;
    voiceChat.activeSources.push(src);
    src.onended = () => {
      voiceChat.activeSources = voiceChat.activeSources.filter((s) => s !== src);
      if (voiceChat.activeSources.length === 0 && voiceChat.ws?.readyState === WebSocket.OPEN) {
        voiceChat.ws.send(JSON.stringify({ type: "speaking_done" }));
      }
    };
    src.start(startAt);
  } catch (err) {
    console.warn("Voice decode error:", err);
  }
}

async function _enqueueVoiceAudio(b64) {
  if (!b64) return;
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return _enqueueVoiceAudioBuffer(bytes.buffer);
}

function _downsampleToPCM16(floatArr, inRate, outRate) {
  if (inRate === outRate) {
    const out = new Int16Array(floatArr.length);
    for (let i = 0; i < floatArr.length; i++) {
      const s = Math.max(-1, Math.min(1, floatArr[i]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out;
  }
  const ratio = inRate / outRate;
  const newLen = Math.round(floatArr.length / ratio);
  const out = new Int16Array(newLen);
  for (let i = 0; i < newLen; i++) {
    const start = Math.round(i * ratio);
    const end = Math.min(floatArr.length, Math.round((i + 1) * ratio));
    let sum = 0;
    let cnt = 0;
    for (let j = start; j < end; j++) { sum += floatArr[j]; cnt++; }
    const s = Math.max(-1, Math.min(1, cnt ? sum / cnt : 0));
    out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return out;
}

function _startVoiceOrb() {
  const cvs = $("voiceOrbCanvas");
  if (!cvs) return;
  const ctx = cvs.getContext("2d");
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const cssSize = 280;
  cvs.width = cssSize * dpr;
  cvs.height = cssSize * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const freqBuf = new Uint8Array(64);

  const palettes = {
    listening: ["#38bdf8", "#6366f1", "#1d4ed8"],
    thinking: ["#a78bfa", "#818cf8", "#4c1d95"],
    speaking: ["#34d399", "#60a5fa", "#c084fc"],
    skydive: ["#fbbf24", "#38bdf8", "#0284c7"],
    muted: ["#64748b", "#475569", "#1e293b"],
    connecting: ["#60a5fa", "#818cf8", "#1e3a8a"],
  };

  const render = () => {
    if (!voiceChat.open) return;
    let rawAmp = 0;
    if (voiceChat.stateName === "speaking" && voiceChat.outAnalyser && !voiceChat.muted) {
      voiceChat.outAnalyser.getByteFrequencyData(freqBuf);
      let s = 0;
      for (let i = 0; i < 28; i++) s += freqBuf[i];
      rawAmp = Math.min(1, (s / 28) / 145);
    } else if (voiceChat.useNative && !voiceChat.muted) {
      rawAmp = Math.min(1, (voiceChat.nativeRms || 0) * 5.2);
    } else if (voiceChat.micAnalyser && !voiceChat.muted) {
      voiceChat.micAnalyser.getByteFrequencyData(freqBuf);
      let s = 0;
      for (let i = 0; i < 28; i++) s += freqBuf[i];
      rawAmp = Math.min(1, (s / 28) / 145);
    }
    voiceChat.smoothAmp = voiceChat.smoothAmp * 0.8 + rawAmp * 0.2;
    voiceChat.orbPhase += 0.025 + voiceChat.smoothAmp * 0.07 + (voiceChat.stateName === "thinking" ? 0.035 : 0);

    const palKey = voiceChat.skydive && voiceChat.stateName !== "muted" ? "skydive" : (voiceChat.stateName || "listening");
    const [c1, c2, c3] = palettes[palKey] || palettes.listening;

    ctx.clearRect(0, 0, cssSize, cssSize);
    const cx = cssSize / 2;
    const cy = cssSize / 2;
    const baseR = 76 + voiceChat.smoothAmp * 26;

    // Outer soft aura
    const aura = ctx.createRadialGradient(cx, cy, baseR * 0.25, cx, cy, baseR * 1.65);
    aura.addColorStop(0, c1 + "55");
    aura.addColorStop(0.55, c2 + "22");
    aura.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = aura;
    ctx.beginPath();
    ctx.arc(cx, cy, baseR * 1.65, 0, Math.PI * 2);
    ctx.fill();

    // Organic harmonic blob
    ctx.save();
    ctx.translate(cx, cy);
    const pts = 72;
    ctx.beginPath();
    for (let i = 0; i <= pts; i++) {
      const a = (i / pts) * Math.PI * 2;
      const w1 = Math.sin(a * 3 + voiceChat.orbPhase * 1.4) * (4 + voiceChat.smoothAmp * 14);
      const w2 = Math.cos(a * 5 - voiceChat.orbPhase * 2.1) * (2.5 + voiceChat.smoothAmp * 9);
      const r = baseR + w1 + w2;
      const x = Math.cos(a) * r;
      const y = Math.sin(a) * r;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.closePath();
    const grad = ctx.createLinearGradient(-baseR, -baseR, baseR, baseR);
    grad.addColorStop(0, c1);
    grad.addColorStop(0.52, c2);
    grad.addColorStop(1, c3);
    ctx.fillStyle = grad;
    ctx.fill();

    // Subtle specular inner core
    const core = ctx.createRadialGradient(-baseR * 0.25, -baseR * 0.25, 4, 0, 0, baseR * 0.9);
    core.addColorStop(0, "rgba(255,255,255,0.52)");
    core.addColorStop(0.45, "rgba(255,255,255,0.08)");
    core.addColorStop(1, "rgba(0,0,0,0.18)");
    ctx.fillStyle = core;
    ctx.fill();
    ctx.restore();

    voiceChat.orbRaf = requestAnimationFrame(render);
  };
  render();
}

async function _loadVoiceSettingsUI() {
  try {
    const [statusRes, voicesRes, skyRes] = await Promise.all([
      fetch("/api/voice/status").then((r) => r.json()),
      fetch("/api/voice/voices").then((r) => r.json()),
      fetch("/api/skydive/config").then((r) => r.json()).catch(() => ({ config: {} })),
    ]);
    const cfg = statusRes.config || {};
    voiceChat.config = cfg;
    if ($("voiceSttSelect")) {
      $("voiceSttSelect").value = cfg.stt_engine || "local_pro";
      const groqOpt = $("voiceSttSelect").querySelector('option[value="groq"]');
      if (groqOpt) {
        groqOpt.textContent = statusRes.groq_connected
          ? "Groq Whisper Large v3 Turbo (Bağlı ✓)"
          : "Groq Whisper Large v3 Turbo (API gerekli)";
      }
    }
    if ($("voiceDeviceSelect")) {
      $("voiceDeviceSelect").value = cfg.stt_device || "auto";
      const cudaOpt = $("voiceDeviceSelect").querySelector('option[value="cuda"]');
      if (cudaOpt) {
        cudaOpt.disabled = !statusRes.cuda_ready;
        cudaOpt.textContent = statusRes.cuda_ready
          ? `NVIDIA CUDA (${statusRes.gpu_name || "GPU"} · ${statusRes.free_vram_mb || 0} MB boş)`
          : "NVIDIA CUDA (Bu PC'de yok / CPU kullanılır)";
      }
    }
    if ($("voiceGroqBanner")) {
      $("voiceGroqBanner").hidden = Boolean(statusRes.groq_connected);
    }
    if ($("voiceTtsSelect")) $("voiceTtsSelect").value = cfg.tts_engine || "edge";
    if ($("voiceLangSelect")) $("voiceLangSelect").value = cfg.language || "tr";
    if ($("voiceRateSelect")) $("voiceRateSelect").value = cfg.tts_rate || "+6%";
    if ($("voiceSilenceInput")) $("voiceSilenceInput").value = String(cfg.silence_ms || 300);
    if ($("voiceAutoSendCheck")) $("voiceAutoSendCheck").checked = Boolean(cfg.auto_send_dictation);
    if ($("voiceBargeInCheck")) $("voiceBargeInCheck").checked = cfg.barge_in_enabled !== false;
    if ($("skydiveAutoHideCheck")) $("skydiveAutoHideCheck").checked = skyRes.config?.auto_hide_window !== false;
    const vm = $("voiceModelSelect");
    if (vm) {
      const models = state.serverState?.models || [];
      vm.innerHTML = `<option value="">Aktif Sohbet Modeli</option>` + models
        .map((m) => `<option value="${escHtml(m.id)}">${escHtml(m.label || m.id)}${m.is_local ? "" : " (Bulut)"}</option>`)
        .join("");
      vm.value = cfg.voice_model || "";
    }
    const vs = $("voiceVoiceSelect");
    if (vs && Array.isArray(voicesRes.voices)) {
      vs.innerHTML = voicesRes.voices
        .map((v) => `<option value="${escHtml(v.id)}"${v.ready ? "" : " disabled"}>${escHtml(v.label)}${v.ready ? "" : " (API gerekli)"}</option>`)
        .join("");
      vs.value = cfg.tts_voice || "tr-TR-EmelNeural";
    }
  } catch {}
}

async function openVoiceModal() {
  if (voiceDictate.recording) cancelVoiceDictation();
  if (!$("voiceModal")) return;
  $("voiceModal").hidden = false;
  voiceChat.open = true;
  voiceChat.muted = false;
  voiceChat.assistantText = "";
  if ($("voiceSubtitleUser")) $("voiceSubtitleUser").textContent = "";
  if ($("voiceSubtitleAssistant")) $("voiceSubtitleAssistant").textContent = "Konuşmaya başlayabilirsiniz...";
  if ($("voiceToolChip")) $("voiceToolChip").hidden = true;
  if ($("voiceErrorBar")) $("voiceErrorBar").hidden = true;
  if ($("voiceLatencyPill")) $("voiceLatencyPill").hidden = true;
  if ($("voiceMuteBtn")) $("voiceMuteBtn").classList.remove("muted");
  if ($("voiceMuteLabel")) $("voiceMuteLabel").textContent = "Sustur";
  if ($("voiceSkydiveBtn")) $("voiceSkydiveBtn").classList.toggle("active", Boolean(voiceChat.skydive));
  _setVoiceUIState("connecting", "Mikrofon ve ses motoru hazırlanıyor...");
  _loadVoiceSettingsUI();
  _startVoiceOrb();

  try {
    const useNative = _hasNativeMic();
    voiceChat.useNative = useNative;
    voiceChat.nativeRms = 0;
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const ac = new AudioCtx();
    if (ac.state === "suspended") await ac.resume().catch(() => {});
    const outAn = ac.createAnalyser();
    outAn.fftSize = 128;
    outAn.connect(ac.destination);
    voiceChat.audioCtx = ac;
    voiceChat.outAnalyser = outAn;
    voiceChat.nextPlayTime = ac.currentTime;

    let micSrc = null;
    if (!useNative) {
      if (!navigator.mediaDevices?.getUserMedia) {
        throw new Error(_micUnavailableMsg());
      }
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
      });
      if (!voiceChat.open) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      voiceChat.mediaStream = stream;
      micSrc = ac.createMediaStreamSource(stream);
      const micAn = ac.createAnalyser();
      micAn.fftSize = 128;
      micSrc.connect(micAn);
      voiceChat.micSource = micSrc;
      voiceChat.micAnalyser = micAn;
    }

    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/voice`);
    ws.binaryType = "arraybuffer";
    voiceChat.ws = ws;

    let _bargeStreakMs = 0;
    const _handleRms = (rms, dtMs) => {
      voiceChat.nativeRms = rms;
      // Instant 0 ms client-side barge-in cuts speaker audio without waiting for server roundtrip
      if (
        voiceChat.open && !voiceChat.muted && voiceChat.stateName === "speaking"
        && (voiceChat.config?.barge_in_enabled !== false)
        && voiceChat.activeSources.length > 0
      ) {
        if (rms > 0.065) {
          _bargeStreakMs += dtMs;
          if (_bargeStreakMs >= 160) {
            _bargeStreakMs = 0;
            _flushVoiceAudio();
            if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: "barge_in" }));
            _setVoiceUIState("listening", "Söz kesildi — dinleniyor...");
          }
        } else {
          _bargeStreakMs = Math.max(0, _bargeStreakMs - Math.round(dtMs / 2));
        }
      } else {
        _bargeStreakMs = 0;
      }
    };

    ws.onopen = async () => {
      if (!voiceChat.open) { ws.close(); return; }
      ws.send(JSON.stringify({ type: "skydive_toggle", enabled: Boolean(voiceChat.skydive) }));
      if (useNative) {
        try {
          await _nativeMicStart(
            "voice_chat",
            (pcmBuf) => {
              if (voiceChat.open && !voiceChat.muted && ws.readyState === WebSocket.OPEN) ws.send(pcmBuf);
            },
            (rms) => _handleRms(rms, 40),
            (errMsg) => {
              if ($("voiceErrorBar")) {
                $("voiceErrorBar").hidden = false;
                $("voiceErrorBar").textContent = errMsg;
              }
              _setVoiceUIState("muted", "Mikrofon hatası");
            },
          );
          if (!voiceChat.open) { _nativeMicStop(); return; }
          _setVoiceUIState("listening", "Dinliyor...");
        } catch (err) {
          if ($("voiceErrorBar")) {
            $("voiceErrorBar").hidden = false;
            $("voiceErrorBar").textContent = `Mikrofon başlatılamadı: ${err.message}`;
          }
          _setVoiceUIState("muted", "Mikrofon hatası");
        }
      } else {
        _setVoiceUIState("listening", "Dinliyor...");
        voiceChat.micProc = await _attachPcmCapture(
          ac,
          micSrc,
          (pcmBuf) => {
            if (voiceChat.open && !voiceChat.muted && ws.readyState === WebSocket.OPEN) ws.send(pcmBuf);
          },
          (rms) => _handleRms(rms, 20),
        );
      }
    };

    ws.onmessage = (ev) => {
      if (ev.data instanceof ArrayBuffer) {
        const view = new Uint8Array(ev.data);
        if (view.byteLength > 5 && view[0] === 0x01) {
          _enqueueVoiceAudioBuffer(ev.data.slice(5));
        }
        return;
      }
      try {
        const msg = JSON.parse(ev.data);
        const mt = msg.type;
        if (mt === "voice_state") {
          _setVoiceUIState(msg.state || "listening", msg.detail || "");
        } else if (mt === "user_transcript") {
          if ($("voiceSubtitleUser")) $("voiceSubtitleUser").textContent = `“${msg.text || ""}”`;
          voiceChat.assistantText = "";
          if ($("voiceSubtitleAssistant")) $("voiceSubtitleAssistant").textContent = "";
          if (msg.stt_ms && $("voiceLatencyPill")) {
            $("voiceLatencyPill").hidden = false;
            $("voiceLatencyPill").textContent = `STT ${msg.stt_ms} ms`;
          }
        } else if (mt === "voice_metrics") {
          if ($("voiceLatencyPill")) {
            $("voiceLatencyPill").hidden = false;
            $("voiceLatencyPill").textContent = msg.reflex
              ? `REFLEKS ${msg.tts_ttfa_ms || 0} ms`
              : `STT ${msg.stt_ms || 0} · LLM ${msg.llm_ttft_ms || 0} · TTS ${msg.tts_ttfa_ms || 0} ms`;
          }
        } else if (mt === "assistant_delta") {
          voiceChat.assistantText += msg.delta || "";
          if ($("voiceSubtitleAssistant")) $("voiceSubtitleAssistant").textContent = voiceChat.assistantText;
        } else if (mt === "assistant_audio") {
          _enqueueVoiceAudio(msg.b64);
        } else if (mt === "assistant_done") {
          if ($("voiceToolChip")) $("voiceToolChip").hidden = true;
        } else if (mt === "audio_flush") {
          _flushVoiceAudio();
        } else if (mt === "voice_tool") {
          if ($("voiceToolChip")) {
            $("voiceToolChip").hidden = false;
            $("voiceToolChip").textContent = `Araç: ${msg.name || ""}`;
          }
        } else if (mt === "voice_error") {
          if ($("voiceErrorBar")) {
            $("voiceErrorBar").hidden = false;
            $("voiceErrorBar").textContent = msg.error || "Ses hatası";
          }
        }
      } catch {}
    };

    ws.onclose = () => {
      if (voiceChat.useNative) _nativeMicStop();
      if (voiceChat.open) _setVoiceUIState("muted", "Bağlantı kapandı");
    };
  } catch (err) {
    if ($("voiceErrorBar")) {
      $("voiceErrorBar").hidden = false;
      $("voiceErrorBar").textContent = `Mikrofon başlatılamadı: ${err.message}`;
    }
    _setVoiceUIState("muted", "Mikrofon hatası");
  }
}

function closeVoiceModal() {
  voiceChat.open = false;
  if (voiceChat.useNative) {
    _nativeMicStop();
    voiceChat.useNative = false;
  }
  voiceChat.nativeRms = 0;
  if (voiceChat.orbRaf) cancelAnimationFrame(voiceChat.orbRaf);
  voiceChat.orbRaf = null;
  _flushVoiceAudio();
  if (voiceChat.micProc) {
    try { voiceChat.micProc.disconnect(); } catch {}
    voiceChat.micProc = null;
  }
  if (voiceChat.micSource) {
    try { voiceChat.micSource.disconnect(); } catch {}
    voiceChat.micSource = null;
  }
  if (voiceChat.mediaStream) {
    voiceChat.mediaStream.getTracks().forEach((t) => t.stop());
    voiceChat.mediaStream = null;
  }
  if (voiceChat.ws) {
    try { voiceChat.ws.close(); } catch {}
    voiceChat.ws = null;
  }
  if (voiceChat.audioCtx) {
    voiceChat.audioCtx.close().catch(() => {});
    voiceChat.audioCtx = null;
  }
  voiceChat.micAnalyser = null;
  voiceChat.outAnalyser = null;
  if ($("voiceModal")) $("voiceModal").hidden = true;
}

function wireVoiceUI() {
  if ($("voiceDictateBtn")) $("voiceDictateBtn").onclick = toggleVoiceDictation;
  if ($("dictateCancelBtn")) $("dictateCancelBtn").onclick = cancelVoiceDictation;
  if ($("dictateDoneBtn")) $("dictateDoneBtn").onclick = finishVoiceDictation;
  if ($("voiceChatBtn")) $("voiceChatBtn").onclick = openVoiceModal;
  if ($("voiceCloseBtn")) $("voiceCloseBtn").onclick = closeVoiceModal;
  if ($("voiceEndBtn")) $("voiceEndBtn").onclick = closeVoiceModal;

  if ($("voiceMuteBtn")) {
    $("voiceMuteBtn").onclick = () => {
      voiceChat.muted = !voiceChat.muted;
      $("voiceMuteBtn").classList.toggle("muted", voiceChat.muted);
      if ($("voiceMuteLabel")) $("voiceMuteLabel").textContent = voiceChat.muted ? "Mikrofonu Aç" : "Sustur";
      if (voiceChat.ws?.readyState === WebSocket.OPEN) {
        voiceChat.ws.send(JSON.stringify({ type: "mute", muted: voiceChat.muted }));
      }
      _setVoiceUIState(voiceChat.muted ? "muted" : "listening");
    };
  }
  if ($("voiceInterruptBtn")) {
    $("voiceInterruptBtn").onclick = () => {
      _flushVoiceAudio();
      if (voiceChat.ws?.readyState === WebSocket.OPEN) {
        voiceChat.ws.send(JSON.stringify({ type: "barge_in" }));
      }
      _setVoiceUIState("listening", "Söz kesildi — dinleniyor...");
    };
  }
  if ($("voiceSkydiveBtn")) {
    $("voiceSkydiveBtn").onclick = () => {
      voiceChat.skydive = !voiceChat.skydive;
      $("voiceSkydiveBtn").classList.toggle("active", voiceChat.skydive);
      if (voiceChat.ws?.readyState === WebSocket.OPEN) {
        voiceChat.ws.send(JSON.stringify({ type: "skydive_toggle", enabled: voiceChat.skydive }));
      }
      _setVoiceUIState(voiceChat.muted ? "muted" : (voiceChat.stateName === "connecting" ? "connecting" : "listening"), voiceChat.skydive ? "Skydive Canlı Ekran aktif" : "Dinliyor...");
    };
  }
  if ($("voiceSettingsToggleBtn")) {
    $("voiceSettingsToggleBtn").onclick = () => {
      if ($("voiceSettingsDrawer")) $("voiceSettingsDrawer").hidden = !$("voiceSettingsDrawer").hidden;
    };
  }

  const saveVoicePatch = (patch) => postJson("/api/voice/config", patch).catch((err) => appendNotice("error", err.message));
  if ($("voiceSttSelect")) $("voiceSttSelect").onchange = (e) => saveVoicePatch({ stt_engine: e.target.value, preload: true });
  if ($("voiceDeviceSelect")) $("voiceDeviceSelect").onchange = (e) => saveVoicePatch({ stt_device: e.target.value });
  if ($("voiceConnectGroqBtn")) {
    $("voiceConnectGroqBtn").onclick = () => {
      closeVoiceModal();
      openProvidersModal();
    };
  }
  if ($("voiceModelSelect")) $("voiceModelSelect").onchange = (e) => saveVoicePatch({ voice_model: e.target.value });
  if ($("voiceTtsSelect")) $("voiceTtsSelect").onchange = (e) => saveVoicePatch({ tts_engine: e.target.value });
  if ($("voiceVoiceSelect")) $("voiceVoiceSelect").onchange = (e) => saveVoicePatch({ tts_voice: e.target.value });
  if ($("voiceLangSelect")) $("voiceLangSelect").onchange = (e) => saveVoicePatch({ language: e.target.value });
  if ($("voiceRateSelect")) $("voiceRateSelect").onchange = (e) => saveVoicePatch({ tts_rate: e.target.value });
  if ($("voiceSilenceInput")) $("voiceSilenceInput").onchange = (e) => saveVoicePatch({ silence_ms: Number(e.target.value || 420) });
  if ($("voiceAutoSendCheck")) $("voiceAutoSendCheck").onchange = (e) => saveVoicePatch({ auto_send_dictation: e.target.checked });
  if ($("voiceBargeInCheck")) $("voiceBargeInCheck").onchange = (e) => saveVoicePatch({ barge_in_enabled: e.target.checked });
  if ($("skydiveAutoHideCheck")) {
    $("skydiveAutoHideCheck").onchange = (e) => {
      const val = Boolean(e.target.checked);
      if ($("skyAutoHideCheck")) $("skyAutoHideCheck").checked = val;
      postJson("/api/skydive/config", { auto_hide_window: val }).catch(() => {});
    };
  }
}

function syncSkydiveBanner(active, paused, statusText) {
  const banner = $("skydiveLiveBanner");
  if (!banner) return;
  banner.hidden = !active;
  if (!active) return;
  banner.classList.toggle("paused", Boolean(paused));
  if ($("skydiveBannerTitle")) {
    $("skydiveBannerTitle").textContent = paused ? "Skydive Duraklatıldı" : "Skydive Canlı Kontrol";
  }
  if ($("skydiveBannerStatus")) {
    $("skydiveBannerStatus").textContent = statusText || (paused
      ? "Devam etmek için Devam'a tıkla veya Esc×2 ile kapat"
      : "Esc×2 acil durdurur · Fare hareketi duraklatır");
  }
  if ($("btnSkydivePause")) {
    $("btnSkydivePause").textContent = paused ? "Devam" : "Duraklat";
  }
}

function syncSkydiveSettingsUI(cfg, monitors) {
  if (!cfg) return;
  const autoHide = cfg.auto_hide_window !== false;
  const showAnn = cfg.show_annotations !== false;
  const confirmSens = cfg.confirm_sensitive !== false;
  const px = Number(cfg.mouse_override_px || 35);
  const monIdx = Number(cfg.default_monitor || 1);

  if ($("skyAutoHideCheck")) $("skyAutoHideCheck").checked = autoHide;
  if ($("skydiveAutoHideCheck")) $("skydiveAutoHideCheck").checked = autoHide;
  if ($("skyShowAnnCheck")) $("skyShowAnnCheck").checked = showAnn;
  if ($("skyConfirmSensCheck")) $("skyConfirmSensCheck").checked = confirmSens;
  if ($("skyOverrideRange")) $("skyOverrideRange").value = String(px);
  if ($("skyOverrideBadge")) $("skyOverrideBadge").textContent = `${px} px`;
  if ($("skyBlockedInput") && document.activeElement !== $("skyBlockedInput")) {
    $("skyBlockedInput").value = Array.isArray(cfg.blocked_apps) ? cfg.blocked_apps.join(", ") : "";
  }
  if (Array.isArray(monitors) && monitors.length && $("skyMonitorSelect")) {
    $("skyMonitorSelect").innerHTML = monitors
      .map((m) => `<option value="${Number(m.index)}">Monitör ${Number(m.index)} (${m.width}×${m.height}${m.is_primary ? " · Birincil" : ""})</option>`)
      .join("");
  }
  if ($("skyMonitorSelect")) $("skyMonitorSelect").value = String(monIdx);
  if ($("skydiveSettingsLabel")) {
    $("skydiveSettingsLabel").textContent = `M${monIdx} · ${confirmSens ? "Korumalı" : "Hızlı"}`;
  }
}

async function loadSkydiveStatus() {
  try {
    const res = await fetch("/api/skydive/status").then((r) => r.json());
    if (res?.ok) {
      if (state.serverState) state.serverState.skydive_config = res.config;
      syncSkydiveSettingsUI(res.config, res.monitors);
      syncSkydiveBanner(Boolean(res.active), Boolean(res.paused), res.status_text || res.reason || "");
    }
  } catch {}
  try {
    const sk = await fetch("/api/skydive/skills?limit=1").then((r) => r.json());
    if (sk?.stats && $("skySkillCountBadge")) {
      $("skySkillCountBadge").textContent = String(sk.stats.total || 0);
    }
  } catch {}
}

function renderSkySkillsStats(st) {
  const row = $("skySkillsStatsRow");
  if (!row || !st) return;
  if ($("skySkillCountBadge")) $("skySkillCountBadge").textContent = String(st.total || 0);
  row.innerHTML = [
    `<span class="sky-stat-pill">Toplam<strong>${Number(st.total || 0)}</strong></span>`,
    `<span class="sky-stat-pill">Yerleşik<strong>${Number(st.builtin || 0)}</strong></span>`,
    `<span class="sky-stat-pill">Otomatik Öğrenilen<strong>${Number(st.auto || 0)}</strong></span>`,
    `<span class="sky-stat-pill">Özel / Ajan<strong>${Number(st.user || 0)}</strong></span>`,
    `<span class="sky-stat-pill">Sabitli<strong>${Number(st.pinned || 0)}</strong></span>`,
    `<span class="sky-stat-pill">Deneyim Kaydı<strong>${Number(st.episodes || 0)}</strong></span>`,
  ].join("");
}

async function loadSkySkillsModal() {
  const q = encodeURIComponent($("skySkillSearchInput")?.value?.trim() || "");
  const dom = encodeURIComponent($("skySkillDomainFilter")?.value || "all");
  const host = $("skySkillsListHost");
  try {
    const res = await fetch(`/api/skydive/skills?q=${q}&domain=${dom}&limit=80`).then((r) => r.json());
    if (!res?.ok) throw new Error(res?.error || "Yüklenemedi");
    renderSkySkillsStats(res.stats);
    const items = Array.isArray(res.skills) ? res.skills : [];
    if (!host) return;
    if (!items.length) {
      host.innerHTML = `<div class="empty-state">Aramaya uyan beceri bulunamadı. "+ Yeni Beceri" ile ekleyebilir veya Skydive görevlerini çalıştırarak otomatik öğrenmesini sağlayabilirsin.</div>`;
      return;
    }
    const srcMap = { builtin: "Yerleşik", auto: "Otomatik", agent: "Ajan", user: "Kullanıcı" };
    const domMap = { desktop: "Masaüstü", browser: "Tarayıcı", system: "Sistem", coding: "Kodlama", general: "Genel" };
    host.innerHTML = items.map((sk) => {
      const pct = Math.round(Number(sk.confidence || 0) * 100);
      const confCol = pct >= 80 ? "#4ade80" : pct >= 55 ? "#fbbf24" : "#f87171";
      const stepsHtml = (Array.isArray(sk.steps) ? sk.steps : [])
        .map((s) => `<li>${escHtml(String(s))}</li>`)
        .join("");
      const pitHtml = sk.pitfalls ? `<div class="sky-skill-pitfall">${escHtml(String(sk.pitfalls))}</div>` : "";
      return (
        `<div class="sky-skill-card${sk.pinned ? " pinned" : ""}" data-sid="${Number(sk.id)}">` +
        `<div class="sky-skill-head">` +
        `<div class="sky-skill-title-wrap">` +
        `<strong>${escHtml(sk.title)}</strong>` +
        `<span class="sky-badge src-${escHtml(sk.source || "user")}">${escHtml(srcMap[sk.source] || sk.source)}</span>` +
        `<span class="sky-badge">${escHtml(domMap[sk.domain] || sk.domain)}</span>` +
        (sk.app_hint ? `<span class="sky-badge">${escHtml(sk.app_hint)}</span>` : "") +
        `</div>` +
        `<span class="sky-skill-conf" style="color:${confCol}">%${pct} güven</span>` +
        `</div>` +
        `<ol class="sky-skill-steps">${stepsHtml}</ol>` +
        pitHtml +
        `<div class="sky-skill-foot">` +
        `<span class="sky-skill-meta">✓ ${Number(sk.success_count || 0)} · ✗ ${Number(sk.fail_count || 0)} · #${Number(sk.id)}</span>` +
        `<div class="sky-skill-actions">` +
        `<button type="button" class="mini-action sky-pin-btn${sk.pinned ? " is-pinned" : ""}" data-act="pin" data-sid="${Number(sk.id)}" data-pinned="${sk.pinned ? "1" : "0"}">${sk.pinned ? "★ Sabitli" : "☆ Sabitle"}</button>` +
        `<button type="button" class="mini-action" data-act="ok" data-sid="${Number(sk.id)}" title="İşe yaradı (güveni artır)">✓</button>` +
        `<button type="button" class="mini-action" data-act="fail" data-sid="${Number(sk.id)}" title="Başarısız oldu">✗</button>` +
        `<button type="button" class="mini-action skydive-stop-btn" data-act="del" data-sid="${Number(sk.id)}">Sil</button>` +
        `</div></div></div>`
      );
    }).join("");

    host.querySelectorAll("button[data-act]").forEach((btn) => {
      btn.onclick = async () => {
        const sid = Number(btn.dataset.sid);
        const act = btn.dataset.act;
        try {
          if (act === "pin") {
            await postJson("/api/skydive/skills/pin", { id: sid, pinned: btn.dataset.pinned !== "1" });
          } else if (act === "ok") {
            await postJson("/api/skydive/skills/feedback", { id: sid, succeeded: true });
          } else if (act === "fail") {
            await postJson("/api/skydive/skills/feedback", { id: sid, succeeded: false });
          } else if (act === "del") {
            await fetch(`/api/skydive/skills/${sid}`, { method: "DELETE" });
          }
          loadSkySkillsModal();
        } catch (err) {
          appendNotice("error", err.message);
        }
      };
    });
  } catch (err) {
    if (host) host.innerHTML = `<div class="empty-state">Beceriler yüklenemedi: ${escHtml(err.message)}</div>`;
  }
}

function openSkySkillsModal() {
  if ($("skydiveSettingsPopover")) $("skydiveSettingsPopover").hidden = true;
  if ($("skydiveSkillsModal")) $("skydiveSkillsModal").hidden = false;
  loadSkySkillsModal();
}

function wireSkydiveUI() {
  if ($("btnSkydivePause")) {
    $("btnSkydivePause").onclick = () => postJson("/api/skydive/pause", {}).catch(() => {});
  }
  if ($("btnSkydiveStop")) {
    $("btnSkydiveStop").onclick = () => postJson("/api/skydive/stop", {}).catch(() => {});
  }
  if ($("skydiveSettingsBtn")) {
    $("skydiveSettingsBtn").onclick = (e) => {
      e.stopPropagation();
      closeComposerPopovers("skydiveSettingsPopover");
      const pop = $("skydiveSettingsPopover");
      if (!pop) return;
      const willOpen = pop.hidden;
      pop.hidden = !willOpen;
      if (willOpen) loadSkydiveStatus();
    };
  }
  if ($("skydiveSettingsPopover")) {
    $("skydiveSettingsPopover").onclick = (e) => e.stopPropagation();
  }
  const saveSky = async (patch) => {
    try {
      const res = await postJson("/api/skydive/config", patch);
      if (res?.config) {
        if (state.serverState) state.serverState.skydive_config = res.config;
        syncSkydiveSettingsUI(res.config, null);
      }
    } catch (err) {
      appendNotice("error", err.message);
    }
  };
  if ($("skyAutoHideCheck")) $("skyAutoHideCheck").onchange = (e) => saveSky({ auto_hide_window: e.target.checked });
  if ($("skyShowAnnCheck")) $("skyShowAnnCheck").onchange = (e) => saveSky({ show_annotations: e.target.checked });
  if ($("skyConfirmSensCheck")) $("skyConfirmSensCheck").onchange = (e) => saveSky({ confirm_sensitive: e.target.checked });
  if ($("skyOverrideRange")) {
    $("skyOverrideRange").oninput = (e) => {
      if ($("skyOverrideBadge")) $("skyOverrideBadge").textContent = `${Number(e.target.value || 35)} px`;
    };
    $("skyOverrideRange").onchange = (e) => saveSky({ mouse_override_px: Number(e.target.value || 35) });
  }
  if ($("skyMonitorSelect")) $("skyMonitorSelect").onchange = (e) => saveSky({ default_monitor: Number(e.target.value || 1) });
  if ($("skyBlockedSaveBtn")) {
    $("skyBlockedSaveBtn").onclick = () => {
      const raw = $("skyBlockedInput")?.value || "";
      const list = raw.split(",").map((x) => x.trim().toLowerCase()).filter(Boolean);
      saveSky({ blocked_apps: list });
    };
  }
  if ($("skyOpenSkillsBtn")) $("skyOpenSkillsBtn").onclick = openSkySkillsModal;
  if ($("closeSkySkillsModal")) $("closeSkySkillsModal").onclick = () => { if ($("skydiveSkillsModal")) $("skydiveSkillsModal").hidden = true; };
  if ($("skydiveSkillsModal")) {
    $("skydiveSkillsModal").onclick = (e) => {
      if (e.target === $("skydiveSkillsModal")) $("skydiveSkillsModal").hidden = true;
    };
  }
  if ($("skySkillSearchInput")) {
    let _skyDeb = null;
    $("skySkillSearchInput").oninput = () => {
      clearTimeout(_skyDeb);
      _skyDeb = setTimeout(loadSkySkillsModal, 160);
    };
  }
  if ($("skySkillDomainFilter")) $("skySkillDomainFilter").onchange = loadSkySkillsModal;
  if ($("skyToggleAddFormBtn")) {
    $("skyToggleAddFormBtn").onclick = () => {
      if ($("skySkillAddForm")) $("skySkillAddForm").hidden = !$("skySkillAddForm").hidden;
    };
  }
  if ($("skyCancelAddBtn")) {
    $("skyCancelAddBtn").onclick = () => {
      if ($("skySkillAddForm")) $("skySkillAddForm").hidden = true;
    };
  }
  if ($("skyImportAuditBtn")) {
    $("skyImportAuditBtn").onclick = async () => {
      try {
        const res = await postJson("/api/skydive/skills/import-audit", { limit: 200 });
        appendNotice("info", `Audit incelendi (${res.imported || 0} kayıt · ${res.lessons_added || 0} yeni ders eklendi).`);
        loadSkySkillsModal();
      } catch (err) {
        appendNotice("error", err.message);
      }
    };
  }
  if ($("skySaveNewSkillBtn")) {
    $("skySaveNewSkillBtn").onclick = async () => {
      const title = $("skyNewTitle")?.value?.trim() || "";
      const steps = $("skyNewSteps")?.value?.trim() || "";
      if (!title || !steps) {
        appendNotice("error", "Başlık ve en az bir adım gerekli.");
        return;
      }
      try {
        await postJson("/api/skydive/skills", {
          title,
          steps,
          domain: $("skyNewDomain")?.value || "desktop",
          app_hint: $("skyNewAppHint")?.value?.trim() || "",
          pitfalls: $("skyNewPitfalls")?.value?.trim() || "",
        });
        if ($("skyNewTitle")) $("skyNewTitle").value = "";
        if ($("skyNewSteps")) $("skyNewSteps").value = "";
        if ($("skyNewAppHint")) $("skyNewAppHint").value = "";
        if ($("skyNewPitfalls")) $("skyNewPitfalls").value = "";
        if ($("skySkillAddForm")) $("skySkillAddForm").hidden = true;
        loadSkySkillsModal();
      } catch (err) {
        appendNotice("error", err.message);
      }
    };
  }
}

document.addEventListener("DOMContentLoaded", () => {
  window.state = state;
  init();
  if ($("openSettingsMenuBtn")) {
    $("openSettingsMenuBtn").onclick = () => {
      if ($("settingsMenuModal")) $("settingsMenuModal").hidden = false;
    };
  }
  if ($("closeSettingsMenuModal")) {
    $("closeSettingsMenuModal").onclick = () => ($("settingsMenuModal").hidden = true);
  }
  if ($("settingsMenuModal")) {
    $("settingsMenuModal").onclick = (e) => {
      if (e.target === $("settingsMenuModal")) $("settingsMenuModal").hidden = true;
    };
    ["navOpenHub", "navOpenProviders", "navOpenFiles", "navOpenMcp", "navOpenMobile"].forEach((id) => {
      const el = $(id);
      if (el) {
        el.addEventListener("click", () => {
          $("settingsMenuModal").hidden = true;
          if (window.innerWidth <= 980 && $("sidebar") && !$("sidebar").classList.contains("collapsed")) {
            $("sidebar").classList.add("collapsed");
            if ($("expandSidebarBtn")) $("expandSidebarBtn").hidden = false;
            updateDrawerBackdrop();
          }
        }, true);
      }
    });
  }
  // Keep settings trigger pill synced with MCP tool count
  if ($("navMcpCount") && $("settingsBadgeHint")) {
    const syncBadge = () => {
      const cnt = $("navMcpCount").textContent?.trim();
      $("settingsBadgeHint").textContent = cnt && cnt !== "0" ? `${cnt} araç` : "Aç";
    };
    syncBadge();
    new MutationObserver(syncBadge).observe($("navMcpCount"), { childList: true, characterData: true, subtree: true });
  }
  const ensureAndSwitchMode = async (mode) => {
    try {
      if (!window.localaiIde) {
        await import("/static/ide/ide_shell.js?v=20261231_obsidian1");
      }
      await window.localaiIde.toggleMode(mode);
    } catch (err) {
      appendNotice("error", `IDE yüklenemedi: ${err.message}`);
    }
  };
  document.querySelectorAll(".shell-mode-btn").forEach((btn) => {
    btn.onclick = () => ensureAndSwitchMode(btn.dataset.smode);
  });
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey && e.altKey && e.key.toLowerCase() === "i" && !window.localaiIde) {
      e.preventDefault();
      ensureAndSwitchMode("ide");
    }
  });
  const ambStage = $("ambientStage");
  if (ambStage) {
    const syncBgPause = () => ambStage.classList.toggle("bg-paused", document.hidden);
    document.addEventListener("visibilitychange", syncBgPause);
    syncBgPause();
  }
});
