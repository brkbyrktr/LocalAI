"""Zero-VRAM SQLite FTS5 procedural Skill Memory (Skydive Skills) for desktop and coding agents."""

from __future__ import annotations

import json
import math
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from core import desktop_safety as ds, paths as core_paths, skydive_audit as sa

SKILLS_DB_FILE = core_paths.DATA_DIR / "skydive_skills.db"

_DB_LOCK = threading.RLock()
_INITIALIZED_DBS: set[str] = set()

_TR_FOLD = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
_STOP_WORDS = frozenset({
    "bir", "ve", "ile", "için", "icin", "de", "da", "mi", "mı", "mu", "mü",
    "bu", "şu", "su", "o", "en", "çok", "cok", "bana", "beni", "benim", "lütfen", "lutfen",
    "yap", "et", "bul", "ac", "aç", "the", "a", "an", "to", "in", "on", "of", "for", "and",
})
_SECRET_KEY_RE = re.compile(r"(?:pass|pwd|secret|token|api[_-]?key|auth|cookie|credential|sifre)", re.IGNORECASE)
_SECRET_VAL_RE = re.compile(r"(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|AIza[A-Za-z0-9_-]{20,}|Bearer\s+\S+)", re.IGNORECASE)
_APP_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("youtube", re.compile(r"\byoutube|youtubeda|youtube'da|\byt\b", re.IGNORECASE)),
    ("chrome", re.compile(r"\bchrome|chromeda|chrome'da|tarayıcı|tarayici|browser", re.IGNORECASE)),
    ("edge", re.compile(r"\bedge|msedge", re.IGNORECASE)),
    ("spotify", re.compile(r"\bspotify|spotifyda|spotify'da", re.IGNORECASE)),
    ("discord", re.compile(r"\bdiscord|discordda|discord'da", re.IGNORECASE)),
    ("whatsapp", re.compile(r"\bwhatsapp|whatsappta|whatsapp'ta", re.IGNORECASE)),
    ("notepad", re.compile(r"\bnotepad|not\s*defter", re.IGNORECASE)),
    ("calculator", re.compile(r"\bcalc|hesap\s*makine", re.IGNORECASE)),
    ("explorer", re.compile(r"\bexplorer|dosya\s*gezgin|indirilenler|masaüstü|masaustu", re.IGNORECASE)),
    ("powershell", re.compile(r"\bpowershell|pwsh|terminal|cmd\b", re.IGNORECASE)),
    ("vscode", re.compile(r"\bvscode|vs\s*code|visual\s*studio\s*code", re.IGNORECASE)),
    ("settings", re.compile(r"\bwi-?fi|bluetooth|parlaklık|parlaklik|ses\s*ayar|windows\s*ayar", re.IGNORECASE)),
)
_NOISE_TOOLS = frozenset({"skill_recall", "skill_save", "skill_lesson", "update_plan", "sequentialthinking"})

BUILTIN_SKILLS: tuple[dict[str, Any], ...] = (
    {
        "slug": "youtube-top-and-search",
        "title": "YouTube arama, sıralama ve tam liste toplama",
        "domain": "browser",
        "app_hint": "youtube",
        "trigger_query": "youtubeda en çok izlenen 10 videoyu bul / en eski video / youtube ara",
        "steps": [
            "desktop_open(target='youtube:<arama>') ile doğrudan gerçek bilgisayarda YouTube aramasını aç.",
            "desktop_observe(include_image=false) ile UIA/OCR üzerinden sonuç başlıklarını oku.",
            "Kanalın en eski/popüler videosu gerekiyorsa kanal sekmesinden 'Videolar' / 'Videos' → 'En eski' / 'Popüler' seçeneğine element_id ile tıkla.",
            "İstenen sayı (ör. 10 video) tek ekranda yoksa desktop_scroll(amount=-6) + desktop_observe ile eksiksiz tamamla.",
        ],
        "pitfalls": "Yalnızca web_search özetiyle yetinme; 3 sonuçta durma. Kullanıcı N öğe istediyse tamamını topla.",
        "tags": "youtube video arama siralama populer en eski liste izlenen",
    },
    {
        "slug": "windows-app-launch-focus",
        "title": "Windows uygulama açma, odaklama ve pencere düzeni",
        "domain": "desktop",
        "app_hint": "windows",
        "trigger_query": "uygulama aç / pencereyi sola yasla / chrome getir / not defteri başlat",
        "steps": [
            "Uygulama/site/ayar/klasör için ASLA Başlat menüsünü körlemesine tıklama; doğrudan desktop_open(target=...) kullan.",
            "Zaten açık pencereyi yönetmek için desktop_window(action='focus|minimize|maximize|snap_left|snap_right', target=...) çağır.",
            "Pencere başlığı belirsizse önce desktop_window(action='list') çalıştır.",
        ],
        "pitfalls": "URL veya uygulama adını desktop_type ile boşluğa yazma; her zaman desktop_open kullan.",
        "tags": "uygulama ac odakla pencere snap_left snap_right minimize maximize focus startapps",
    },
    {
        "slug": "uia-ocr-perception",
        "title": "UIA-First + WinRT OCR hibrit ekran algılama",
        "domain": "desktop",
        "app_hint": "windows",
        "trigger_query": "ekranı oku / butonu bul / ekrandaki yazıya tıkla / gözlemle",
        "steps": [
            "İlk adımda desktop_observe(include_image=false) çağır (~20ms UIA + yetersizse otomatik WinRT Türkçe OCR, 0 VRAM).",
            "Dönen [id] numarasıyla desktop_click(element_id=...) veya desktop_type(element_id=..., text=...) çalıştır.",
            "Yalnızca görsel belirsizlik varsa include_image=true ile SoM görselini aç.",
        ],
        "pitfalls": "Her adımda gereksiz yere include_image=true gönderme; hem yavaşlatır hem token sınırını doldurur.",
        "tags": "ekran oku gozlem uia ocr element_id tikla som",
    },
    {
        "slug": "turkish-text-entry",
        "title": "Türkçe Unicode metin yazma ve alan temizleme",
        "domain": "desktop",
        "app_hint": "notepad",
        "trigger_query": "metin yaz / türkçe yazı yaz / arama kutusuna yaz / eski yazıyı silip yaz",
        "steps": [
            "Hedef alanın element_id değerini desktop_observe ile doğrula.",
            "desktop_type(element_id=..., text='...', clear_first=true, press_enter=true) ile tek adımda odakla, temizle, yaz ve gönder.",
            "80 karakter üzeri metinlerde motor otomatik pano yapıştırma kullanır.",
        ],
        "pitfalls": "Şifre alanlarına ([PW]) veya şifre yöneticilerine onay almadan yazmaya çalışma.",
        "tags": "yaz metin turkce unicode input clear_first press_enter notepad",
    },
    {
        "slug": "browser-tab-navigation",
        "title": "Tarayıcı sekme, adres çubuğu ve zoom kısayolları",
        "domain": "browser",
        "app_hint": "chrome",
        "trigger_query": "yeni sekme / sekmeyi kapat / sayfada ara / yakınlaştır / uzaklaştır",
        "steps": [
            "Yeni sekme: ctrl+t | Sekmeyi kapat: ctrl+w | Son kapanan sekme: ctrl+shift+t.",
            "Adres çubuğuna git: ctrl+l | Sayfa içi arama: ctrl+f | Yenile: f5.",
            "Zoom: ctrl++ (yakınlaştır), ctrl+- (uzaklaştır), ctrl+0 (sıfırla).",
        ],
        "pitfalls": "Tarayıcıda fareyle sekme çarpısı aramak yerine kısayol kullan; çok daha hızlı ve güvenilir.",
        "tags": "chrome edge tarayici sekme tab kisayol hotkey zoom ctrl+t ctrl+w ctrl+f",
    },
    {
        "slug": "powershell-diagnostics-safe",
        "title": "Güvenli PowerShell sistem sorguları ve Microsoft Learn doğrulaması",
        "domain": "system",
        "app_hint": "powershell",
        "trigger_query": "powershell komutu / sistem bilgisi / ağ ip / disk durumu / süreç listesi",
        "steps": [
            "Temel CPU/RAM/GPU/pil/disk için önce desktop_system(action='info') kullan.",
            "Özel PowerShell sorgularında salt-okunur komut + güvenli pipe tercih et (Get-Process | Select-Object -First 10 Name,CPU).",
            "Komut sözdiziminden emin değilsen mcp__microsoft_learn__microsoft_docs_search ile resmi Microsoft dokümanını doğrula.",
        ],
        "pitfalls": "Uydurma PowerShell parametresi kullanma; dosya silme/yönlendirme/alias komutları kullanıcı onayı gerektirir.",
        "tags": "powershell cmdlet diagnostics get-process get-netipaddress microsoft learn docs",
    },
    {
        "slug": "system-audio-display-files",
        "title": "Ses, parlaklık, pano, dosya ve süreç yönetimi",
        "domain": "system",
        "app_hint": "settings",
        "trigger_query": "sesi yüzde 50 yap / parlaklık kıs / dosya bul / pano oku / süreç kapat",
        "steps": [
            "Ses düzeyi: desktop_system(action='volume_set', value=50) veya volume_mute/volume_up/volume_down (Windows COM hassas ayar).",
            "Parlaklık: desktop_system(action='brightness', value=70).",
            "Dosya arama: desktop_system(action='find_files', target='rapor'). Pano: clipboard_get / clipboard_set.",
        ],
        "pitfalls": "volume_set için klavye kısayolunu 50 kez döngüye sokma; desktop_system doğrudan COM ile sessiz ayarlar.",
        "tags": "ses volume mute parlaklik brightness pano clipboard dosya surec kill",
    },
    {
        "slug": "desktop-batch-workflow",
        "title": "Çok adımlı masaüstü işlemlerini tek turda hızlandırma",
        "domain": "desktop",
        "app_hint": "windows",
        "trigger_query": "uygulama aç sonra yaz / sıralı işlem / hızlı otomasyon / batch",
        "steps": [
            "Bilinen ardışık adımları (ör. open → wait_change → type → hotkey) tek desktop_batch çağrısında birleştir (maks 12 eylem).",
            "Pencere açılışını beklerken sabit sleep yerine wait_change kullan.",
        ],
        "pitfalls": "12'den fazla eylem tek batch içinde kesilir; uzun akışları 2 batch'e böl ve arada desktop_observe ile doğrula.",
        "tags": "batch cok adimli hizli wait_change otomasyon zincir",
    },
    {
        "slug": "coding-edit-verify",
        "title": "Güvenli kod düzenleme ve doğrulama döngüsü",
        "domain": "coding",
        "app_hint": "vscode",
        "trigger_query": "kod düzenle / bug düzelt / dosya değiştir / test et",
        "steps": [
            "Önce search_text / read_file ile ilgili satırları oku; tahminle düzenleme yapma.",
            "Küçük ve cerrahi değişiklikler için edit_file kullan; aynı dosyada çoklu değişikliği tek Edits çağrısında birleştir.",
            "Değişiklikten sonra python -m py_compile / python -m pytest / node --check ile gerçek doğrulama yap.",
        ],
        "pitfalls": "Tek satırlık dosya/git/test komutları için run_command (PowerShell) kullan; run_python aracını yalnızca gerçekten Python mantığı gerekiyorsa tercih et, run_command içine çok satırlı python -c gömme ve proje klasöründe gereksiz dosya bırakma; test etmeden 'bitti' deme.",
        "tags": "coding edit_file pytest py_compile node check dogrulama refactoring",
    },
    {
        "slug": "debug-root-cause-loop",
        "title": "Kök neden odaklı hata ayıklama ve öğrenme kaydı",
        "domain": "coding",
        "app_hint": "windows",
        "trigger_query": "hata alıyorum / çalışmıyor / crash / exception / debug",
        "steps": [
            "Hata mesajını ve stack trace'i tam oku; tahmin yerine gerçek satırı incele.",
            "Gerekirse microsoft-learn veya web_fetch ile resmi API/parametre bilgisini doğrula.",
            "Düzeltmeden sonra regresyon testi ekle ve öğrenilen dersi skill_lesson ile kaydet.",
        ],
        "pitfalls": "Aynı başarısız komutu değişiklik yapmadan tekrar çalıştırma; hatayı susturmak yerine kök nedeni çöz.",
        "tags": "debug hata root cause kok neden exception lesson regresyon",
    },
)


def _fold(text: str) -> str:
    return ds.tr_lower(text).translate(_TR_FOLD)


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", _fold(text)).strip("-")
    return s[:64] or f"skill-{int(time.time())}"


def _tokens(text: str) -> list[str]:
    raw = re.findall(r"[a-z0-9_]+", _fold(text))
    out: list[str] = []
    seen: set[str] = set()
    for tok in raw:
        if len(tok) < 2 or tok in _STOP_WORDS:
            continue
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
        # Light Turkish suffix trimming for better agglutinative matching (e.g. "youtubeda" -> "youtube")
        for suf in ("larda", "lerde", "ndan", "nden", "inda", "inde", "unda", "unde", "dan", "den", "tan", "ten", "da", "de", "ta", "te", "yi", "yu", "ya", "ye", "ni", "nu", "na", "ne", "i", "u", "a", "e"):
            if len(tok) > len(suf) + 2 and tok.endswith(suf):
                stem = tok[: -len(suf)]
                if stem not in seen and stem not in _STOP_WORDS and len(stem) >= 3:
                    seen.add(stem)
                    out.append(stem)
                break
    return out[:24]


def detect_app_hint(text: str) -> str:
    low = ds.tr_lower(text)
    for app, pat in _APP_PATTERNS:
        if pat.search(low):
            return app
    return ""


def _sanitize_value(key: str, val: Any) -> Any:
    if _SECRET_KEY_RE.search(str(key or "")):
        return "***"
    if isinstance(val, str):
        if _SECRET_VAL_RE.search(val):
            return "***"
        return val[:120]
    if isinstance(val, dict):
        return {str(k): _sanitize_value(str(k), v) for k, v in list(val.items())[:10]}
    if isinstance(val, list):
        return [_sanitize_value(key, v) for v in val[:8]]
    return val


def sanitize_tool_args(tool_name: str, args: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(args, dict):
        return {}
    clean = {str(k): _sanitize_value(str(k), v) for k, v in list(args.items())[:12]}
    # Mask typed text when targeting a password element or when text looks secret-like
    if tool_name == "desktop_type" and "text" in clean:
        raw_t = str(clean["text"])
        if len(raw_t) > 60 or _SECRET_VAL_RE.search(raw_t):
            clean["text"] = f"<{len(raw_t)} krk>"
        elif re.search(r"sifre|şifre|parola|password|token", raw_t, re.IGNORECASE):
            clean["text"] = "***"
    return clean


def _normalize_steps(steps: list[Any] | str) -> list[str]:
    if isinstance(steps, str):
        lines = [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", ln).strip() for ln in steps.splitlines()]
        return [ln[:240] for ln in lines if ln][:12]
    out: list[str] = []
    for item in (steps or [])[:12]:
        if isinstance(item, str):
            s = item.strip()
            if s:
                out.append(s[:240])
        elif isinstance(item, dict):
            tool = str(item.get("tool") or "").strip()
            note = str(item.get("note") or item.get("desc") or "").strip()
            if tool and note:
                out.append(f"{tool}: {note}"[:240])
            elif tool:
                out.append(tool[:240])
            elif note:
                out.append(note[:240])
    return out


def _compute_confidence(success_count: int, fail_count: int, pinned: bool, last_used_at: float, now: float) -> float:
    bayes = (max(0, success_count) + 2.0) / (max(0, success_count) + max(0, fail_count) + 3.0)
    age_days = max(0.0, (now - float(last_used_at or now)) / 86400.0)
    decay = 1.0 if pinned else (0.72 + 0.28 * math.exp(-age_days / 45.0))
    pin_bonus = 0.08 if pinned else 0.0
    return round(max(0.05, min(1.0, bayes * decay + pin_bonus)), 3)


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    fp = Path(db_path or SKILLS_DB_FILE)
    fp.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(fp), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def _sync_fts_row(conn: sqlite3.Connection, row_id: int) -> None:
    conn.execute("DELETE FROM skills_fts WHERE rowid = ?", (row_id,))
    r = conn.execute(
        "SELECT title, app_hint, trigger_query, pitfalls, tags, steps_json FROM skills WHERE id = ?",
        (row_id,),
    ).fetchone()
    if r is None:
        return
    try:
        steps_txt = " ".join(_normalize_steps(json.loads(r["steps_json"] or "[]")))
    except Exception:
        steps_txt = str(r["steps_json"] or "")
    combined_title = f"{r['title']} {_fold(r['title'])}"
    combined_trigger = f"{r['trigger_query']} {_fold(r['trigger_query'])}"
    combined_pitfalls = f"{r['pitfalls']} {_fold(r['pitfalls'])}"
    combined_tags = f"{r['tags']} {_fold(r['tags'])}"
    conn.execute(
        "INSERT INTO skills_fts (rowid, title, app_hint, trigger_query, pitfalls, tags, steps_text) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (row_id, combined_title, _fold(r["app_hint"]), combined_trigger, combined_pitfalls, combined_tags, _fold(steps_txt)),
    )


def ensure_db(db_path: Path | None = None) -> Path:
    fp = Path(db_path or SKILLS_DB_FILE)
    key = str(fp.resolve())
    with _DB_LOCK:
        if key in _INITIALIZED_DBS and fp.is_file():
            return fp
        conn = _connect(fp)
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS skills (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    slug TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    domain TEXT NOT NULL DEFAULT 'desktop',
                    app_hint TEXT NOT NULL DEFAULT '',
                    trigger_query TEXT NOT NULL DEFAULT '',
                    steps_json TEXT NOT NULL DEFAULT '[]',
                    pitfalls TEXT NOT NULL DEFAULT '',
                    tags TEXT NOT NULL DEFAULT '',
                    success_count INTEGER NOT NULL DEFAULT 0,
                    fail_count INTEGER NOT NULL DEFAULT 0,
                    pinned INTEGER NOT NULL DEFAULT 0,
                    source TEXT NOT NULL DEFAULT 'user',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    last_used_at REAL NOT NULL
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS skills_fts USING fts5(
                    title, app_hint, trigger_query, pitfalls, tags, steps_text,
                    tokenize='unicode61'
                );
                CREATE TABLE IF NOT EXISTS skill_episodes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query TEXT NOT NULL,
                    domain TEXT NOT NULL DEFAULT 'desktop',
                    app_hint TEXT NOT NULL DEFAULT '',
                    tools_json TEXT NOT NULL DEFAULT '[]',
                    succeeded INTEGER NOT NULL DEFAULT 1,
                    error_summary TEXT NOT NULL DEFAULT '',
                    duration_ms REAL NOT NULL DEFAULT 0.0,
                    created_at REAL NOT NULL
                );
                """
            )
            now = time.time()
            for sk in BUILTIN_SKILLS:
                ex = conn.execute("SELECT id FROM skills WHERE slug = ?", (sk["slug"],)).fetchone()
                if ex is None:
                    cur = conn.execute(
                        """
                        INSERT INTO skills (slug, title, domain, app_hint, trigger_query, steps_json, pitfalls, tags, success_count, fail_count, pinned, source, created_at, updated_at, last_used_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 1, 'builtin', ?, ?, ?)
                        """,
                        (
                            sk["slug"],
                            sk["title"],
                            sk["domain"],
                            sk["app_hint"],
                            sk["trigger_query"],
                            json.dumps(sk["steps"], ensure_ascii=False),
                            sk["pitfalls"],
                            sk["tags"],
                            2,
                            now,
                            now,
                            now,
                        ),
                    )
                    _sync_fts_row(conn, int(cur.lastrowid))
            conn.commit()
            _INITIALIZED_DBS.add(key)
        finally:
            conn.close()
    return fp


def _row_to_dict(row: sqlite3.Row, now: float | None = None) -> dict[str, Any]:
    ts = now if now is not None else time.time()
    try:
        steps = json.loads(row["steps_json"] or "[]")
        if not isinstance(steps, list):
            steps = _normalize_steps(str(steps))
    except Exception:
        steps = _normalize_steps(str(row["steps_json"] or ""))
    sc = int(row["success_count"] or 0)
    fc = int(row["fail_count"] or 0)
    pinned = bool(row["pinned"])
    last_used = float(row["last_used_at"] or row["updated_at"] or ts)
    return {
        "id": int(row["id"]),
        "slug": str(row["slug"]),
        "title": str(row["title"]),
        "domain": str(row["domain"]),
        "app_hint": str(row["app_hint"]),
        "trigger_query": str(row["trigger_query"]),
        "steps": steps,
        "pitfalls": str(row["pitfalls"]),
        "tags": str(row["tags"]),
        "success_count": sc,
        "fail_count": fc,
        "pinned": pinned,
        "source": str(row["source"]),
        "confidence": _compute_confidence(sc, fc, pinned, last_used, ts),
        "created_at": float(row["created_at"]),
        "updated_at": float(row["updated_at"]),
        "last_used_at": last_used,
    }


def save_skill(
    title: str,
    steps: list[Any] | str,
    *,
    domain: str = "desktop",
    app_hint: str = "",
    trigger_query: str = "",
    pitfalls: str = "",
    tags: str = "",
    source: str = "user",
    pinned: bool | None = None,
    slug: str = "",
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Create or update a procedural skill cleanly, refreshing its FTS5 index."""
    clean_title = str(title or "").strip()[:140]
    if not clean_title:
        raise ValueError("Beceri başlığı boş olamaz.")
    norm_steps = _normalize_steps(steps)
    if not norm_steps:
        raise ValueError("En az 1 beceri adımı gereklidir.")
    eff_domain = str(domain or "desktop").strip().lower()
    if eff_domain not in ("desktop", "browser", "system", "coding", "general"):
        eff_domain = "desktop"
    eff_slug = _slugify(slug or clean_title)
    eff_app = str(app_hint or detect_app_hint(f"{clean_title} {trigger_query}")).strip().lower()[:40]
    eff_trigger = str(trigger_query or clean_title).strip()[:240]
    eff_pitfalls = str(pitfalls or "").strip()[:800]
    eff_tags = str(tags or " ".join(_tokens(f"{clean_title} {eff_app} {eff_trigger}"))).strip()[:240]
    now = time.time()

    fp = ensure_db(db_path)
    with _DB_LOCK:
        conn = _connect(fp)
        try:
            ex = conn.execute("SELECT * FROM skills WHERE slug = ?", (eff_slug,)).fetchone()
            if ex is not None:
                merged_pitfalls = eff_pitfalls
                old_p = str(ex["pitfalls"] or "").strip()
                if old_p and eff_pitfalls and eff_pitfalls not in old_p:
                    merged_pitfalls = f"{old_p}\n{eff_pitfalls}"[:1000]
                elif old_p and not eff_pitfalls:
                    merged_pitfalls = old_p
                keep_pin = int(ex["pinned"]) if pinned is None else (1 if pinned else 0)
                keep_source = str(ex["source"]) if str(ex["source"]) == "builtin" and source == "auto" else source
                conn.execute(
                    """
                    UPDATE skills SET
                        title = ?, domain = ?, app_hint = ?, trigger_query = ?,
                        steps_json = ?, pitfalls = ?, tags = ?,
                        pinned = ?, source = ?, success_count = success_count + 1,
                        updated_at = ?, last_used_at = ?
                    WHERE id = ?
                    """,
                    (
                        clean_title, eff_domain, eff_app or ex["app_hint"], eff_trigger,
                        json.dumps(norm_steps, ensure_ascii=False), merged_pitfalls, eff_tags or ex["tags"],
                        keep_pin, keep_source, now, now, int(ex["id"]),
                    ),
                )
                rid = int(ex["id"])
            else:
                cur = conn.execute(
                    """
                    INSERT INTO skills (slug, title, domain, app_hint, trigger_query, steps_json, pitfalls, tags, success_count, fail_count, pinned, source, created_at, updated_at, last_used_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 0, ?, ?, ?, ?, ?)
                    """,
                    (
                        eff_slug, clean_title, eff_domain, eff_app, eff_trigger,
                        json.dumps(norm_steps, ensure_ascii=False), eff_pitfalls, eff_tags,
                        1 if pinned else 0, source, now, now, now,
                    ),
                )
                rid = int(cur.lastrowid)
            _sync_fts_row(conn, rid)
            conn.commit()
            row = conn.execute("SELECT * FROM skills WHERE id = ?", (rid,)).fetchone()
            assert row is not None
            return _row_to_dict(row, now)
        finally:
            conn.close()


def recall_skills(
    query: str,
    *,
    domain: str | None = None,
    limit: int = 4,
    min_score: float = 0.35,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Hybrid Turkish-aware recall combining FTS5 BM25, app_hint match, token overlap, Bayesian confidence & decay."""
    toks = _tokens(query)
    if not toks:
        return []
    app_q = detect_app_hint(query)
    dom = str(domain or "").strip().lower()
    now = time.time()
    fp = ensure_db(db_path)

    scored: dict[int, tuple[float, dict[str, Any]]] = {}
    with _DB_LOCK:
        conn = _connect(fp)
        try:
            # 1) Fast FTS5 BM25 lookup
            fts_q = " OR ".join(f'"{t}"*' for t in toks[:10])
            try:
                rows = conn.execute(
                    """
                    SELECT s.*, bm25(skills_fts, 3.0, 2.5, 2.0, 1.4, 1.8, 1.0) AS rank
                    FROM skills_fts
                    JOIN skills s ON s.id = skills_fts.rowid
                    WHERE skills_fts MATCH ?
                    ORDER BY rank ASC
                    LIMIT 20
                    """,
                    (fts_q,),
                ).fetchall()
            except sqlite3.OperationalError:
                rows = []

            # 2) Fallback full scan when table is small so partial/agglutinative matches never miss
            if not rows:
                rows = conn.execute("SELECT *, 0.0 AS rank FROM skills LIMIT 120").fetchall()

            tok_set = set(toks)
            for r in rows:
                d = _row_to_dict(r, now)
                if dom and dom not in ("all", "general"):
                    if dom == "desktop" and d["domain"] not in ("desktop", "browser", "system", "general"):
                        continue
                    elif dom != "desktop" and d["domain"] != dom:
                        continue
                hay_toks = set(_tokens(f"{d['title']} {d['app_hint']} {d['trigger_query']} {d['tags']} {d['pitfalls']}"))
                overlap = len(tok_set & hay_toks)
                app_bonus = 0.55 if (app_q and d["app_hint"] == app_q) else 0.0
                if overlap == 0 and app_bonus == 0.0:
                    continue
                fts_score = min(0.8, max(0.0, -float(r["rank"]) * 0.14)) if r["rank"] else 0.0
                tok_ratio = overlap / max(1, min(len(tok_set), 5))
                total = (tok_ratio * 0.9) + fts_score + app_bonus + (d["confidence"] * 0.38)
                if total >= min_score:
                    prev = scored.get(d["id"])
                    if prev is None or total > prev[0]:
                        d["match_score"] = round(total, 3)
                        scored[d["id"]] = (total, d)
        finally:
            conn.close()

    ranked = sorted(scored.values(), key=lambda x: x[0], reverse=True)
    return [item[1] for item in ranked[: max(1, min(10, int(limit or 4)))]]


def format_skills_context(skills: list[dict[str, Any]], *, max_chars: int = 1600) -> str:
    """Format recalled skills concisely for progressive prompt injection."""
    if not skills:
        return ""
    lines = ["## Öğrenilmiş İlgili Beceriler (Skydive Skills — önce bunları uygula)"]
    used = len(lines[0])
    for sk in skills:
        steps_str = " → ".join(str(s)[:110] for s in (sk.get("steps") or [])[:4])
        pit = f"\n  Dikkat/Ders: {sk['pitfalls'][:220]}" if sk.get("pitfalls") else ""
        block = f"- [Skill #{sk['id']} · %{round(sk['confidence'] * 100)}] **{sk['title']}**\n  Adımlar: {steps_str}{pit}"
        if used + len(block) + 2 > max_chars:
            break
        lines.append(block)
        used += len(block) + 2
    return "\n".join(lines) if len(lines) > 1 else ""


def record_lesson(
    topic: str,
    mistake: str,
    correction: str,
    *,
    domain: str = "desktop",
    app_hint: str = "",
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Correction-first procedural memory: attach a mistake->fix lesson to matching skill or create a new one."""
    m_txt = str(mistake or "").strip()[:300]
    c_txt = str(correction or "").strip()[:400]
    if not c_txt:
        raise ValueError("Düzeltme (correction) boş olamaz.")
    lesson_line = f"Hata: {m_txt} → Düzeltme: {c_txt}" if m_txt else f"Ders: {c_txt}"
    hits = recall_skills(topic, domain=domain, limit=1, min_score=0.55, db_path=db_path)
    if hits:
        sk = hits[0]
        old_p = str(sk.get("pitfalls") or "").strip()
        if lesson_line in old_p:
            return sk
        merged = f"{old_p}\n{lesson_line}".strip()[:1200] if old_p else lesson_line
        fp = ensure_db(db_path)
        now = time.time()
        with _DB_LOCK:
            conn = _connect(fp)
            try:
                conn.execute(
                    "UPDATE skills SET pitfalls = ?, updated_at = ?, last_used_at = ? WHERE id = ?",
                    (merged, now, now, int(sk["id"])),
                )
                _sync_fts_row(conn, int(sk["id"]))
                conn.commit()
                row = conn.execute("SELECT * FROM skills WHERE id = ?", (int(sk["id"]),)).fetchone()
                assert row is not None
                return _row_to_dict(row, now)
            finally:
                conn.close()
    return save_skill(
        title=f"{topic[:80]}",
        steps=[c_txt],
        domain=domain,
        app_hint=app_hint or detect_app_hint(topic),
        trigger_query=topic,
        pitfalls=lesson_line,
        source="agent",
        db_path=db_path,
    )


def record_feedback(skill_id: int, succeeded: bool, *, note: str = "", db_path: Path | None = None) -> dict[str, Any] | None:
    fp = ensure_db(db_path)
    now = time.time()
    col = "success_count" if succeeded else "fail_count"
    with _DB_LOCK:
        conn = _connect(fp)
        try:
            row = conn.execute("SELECT * FROM skills WHERE id = ?", (int(skill_id),)).fetchone()
            if row is None:
                return None
            pit = str(row["pitfalls"] or "").strip()
            clean_note = str(note or "").strip()[:260]
            if clean_note and clean_note not in pit:
                prefix = "Ders: " if succeeded else "Uyarı: "
                pit = f"{pit}\n{prefix}{clean_note}".strip()[:1200] if pit else f"{prefix}{clean_note}"
            conn.execute(
                f"UPDATE skills SET {col} = {col} + 1, pitfalls = ?, updated_at = ?, last_used_at = ? WHERE id = ?",
                (pit, now, now, int(skill_id)),
            )
            _sync_fts_row(conn, int(skill_id))
            conn.commit()
            updated = conn.execute("SELECT * FROM skills WHERE id = ?", (int(skill_id),)).fetchone()
            return _row_to_dict(updated, now) if updated else None
        finally:
            conn.close()


def _condense_trace_steps(trace: list[dict[str, Any]]) -> list[str]:
    steps: list[str] = []
    for item in trace:
        tn = str(item.get("name") or "").strip()
        if not tn or tn in _NOISE_TOOLS:
            continue
        args = sanitize_tool_args(tn, item.get("args") or {})
        arg_preview = ""
        for k in ("target", "action", "keys", "command", "kind", "path", "query"):
            if k in args and args[k]:
                arg_preview = f"{k}={args[k]}"
                break
        status = " [HATA]" if item.get("is_error") else ""
        label = f"{tn}({arg_preview}){status}" if arg_preview else f"{tn}{status}"
        if not steps or steps[-1] != label:
            steps.append(label[:200])
        if len(steps) >= 8:
            break
    return steps


def learn_from_episode(
    user_query: str,
    tool_trace: list[dict[str, Any]],
    *,
    domain: str = "desktop",
    succeeded: bool = True,
    error_summary: str = "",
    duration_ms: float = 0.0,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Persist a completed task trajectory, reinforce matching skills, and distill new reusable auto-skills."""
    q = str(user_query or "").strip()[:300]
    meaningful = [t for t in (tool_trace or []) if str(t.get("name") or "") not in _NOISE_TOOLS]
    if not q or not meaningful:
        return None
    app_hint = detect_app_hint(q + " " + " ".join(str((t.get("args") or {}).get("target") or "") for t in meaningful))
    now = time.time()
    fp = ensure_db(db_path)

    compact_tools = [
        {"name": str(t.get("name") or ""), "args": sanitize_tool_args(str(t.get("name") or ""), t.get("args")), "err": bool(t.get("is_error"))}
        for t in meaningful[:16]
    ]
    with _DB_LOCK:
        conn = _connect(fp)
        try:
            conn.execute(
                """
                INSERT INTO skill_episodes (query, domain, app_hint, tools_json, succeeded, error_summary, duration_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (q, domain, app_hint, json.dumps(compact_tools, ensure_ascii=False), 1 if succeeded else 0, str(error_summary or "")[:300], round(float(duration_ms or 0.0), 1), now),
            )
            # Keep last 500 episodes to keep DB tiny
            conn.execute("DELETE FROM skill_episodes WHERE id NOT IN (SELECT id FROM skill_episodes ORDER BY id DESC LIMIT 500)")
            conn.commit()
        finally:
            conn.close()

    # Collect error->recovery lessons automatically when a tool failed earlier in a successful turn
    recovered_errors = [
        f"{t.get('name')}: {str(t.get('error') or '')[:90]}"
        for t in meaningful
        if t.get("is_error")
    ]
    pitfall_note = ""
    if succeeded and recovered_errors:
        pitfall_note = f"Karşılaşılan/aşılan hata: {'; '.join(recovered_errors[:2])}"
    elif not succeeded and error_summary:
        pitfall_note = f"Başarısız deneme: {error_summary[:200]}"

    matches = recall_skills(q, domain=domain, limit=1, min_score=0.72, db_path=db_path)
    if matches:
        return record_feedback(matches[0]["id"], succeeded=succeeded, note=pitfall_note, db_path=db_path)

    # Distill a brand-new auto-skill only when the task succeeded with >=2 real tool steps
    has_ok_steps = [t for t in meaningful if not t.get("is_error")]
    if succeeded and len(has_ok_steps) >= 2:
        steps = _condense_trace_steps(meaningful)
        if len(steps) >= 2:
            title = q[:72]
            return save_skill(
                title=title,
                steps=steps,
                domain=domain,
                app_hint=app_hint,
                trigger_query=q,
                pitfalls=pitfall_note,
                source="auto",
                db_path=db_path,
            )
    return None


def import_from_audit(limit: int = 200, *, db_path: Path | None = None) -> dict[str, Any]:
    """Mine recent logs/skydive_audit.jsonl entries to reinforce app/tool failure awareness."""
    entries = sa.read_recent(limit=limit)
    if not entries:
        return {"imported": 0, "warnings": 0}
    warns: dict[str, int] = {}
    ok_count = 0
    for e in entries:
        tool = str(e.get("tool") or "")
        outcome = str(e.get("outcome") or "ok")
        if outcome == "ok":
            ok_count += 1
        elif outcome in ("error", "blocked", "denied") and tool:
            key = f"{tool} ({outcome})"
            warns[key] = warns.get(key, 0) + 1
    created = 0
    for key, cnt in sorted(warns.items(), key=lambda x: x[1], reverse=True)[:5]:
        if cnt >= 2:
            tool_nm = key.split(" ", 1)[0]
            record_lesson(
                topic=f"Skydive {tool_nm} hata önleme",
                mistake=f"{key} {cnt} kez tekrarlandı",
                correction=f"{tool_nm} çağırmadan önce desktop_observe/güvenlik koşullarını doğrula.",
                domain="desktop",
                db_path=db_path,
            )
            created += 1
    return {"imported": len(entries), "ok_entries": ok_count, "lessons_added": created}


def list_skills(*, domain: str = "", query: str = "", limit: int = 60, db_path: Path | None = None) -> list[dict[str, Any]]:
    if query.strip():
        return recall_skills(query, domain=(domain or None), limit=min(40, limit), min_score=0.25, db_path=db_path)
    fp = ensure_db(db_path)
    now = time.time()
    with _DB_LOCK:
        conn = _connect(fp)
        try:
            if domain and domain != "all":
                rows = conn.execute(
                    "SELECT * FROM skills WHERE domain = ? ORDER BY pinned DESC, last_used_at DESC LIMIT ?",
                    (domain.strip().lower(), max(1, min(200, int(limit or 60)))),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM skills ORDER BY pinned DESC, last_used_at DESC LIMIT ?",
                    (max(1, min(200, int(limit or 60))),),
                ).fetchall()
            items = [_row_to_dict(r, now) for r in rows]
        finally:
            conn.close()
    items.sort(key=lambda x: (1 if x["pinned"] else 0, x["confidence"], x["success_count"]), reverse=True)
    return items


def set_pinned(skill_id: int, pinned: bool, *, db_path: Path | None = None) -> dict[str, Any] | None:
    fp = ensure_db(db_path)
    now = time.time()
    with _DB_LOCK:
        conn = _connect(fp)
        try:
            cur = conn.execute("UPDATE skills SET pinned = ?, updated_at = ? WHERE id = ?", (1 if pinned else 0, now, int(skill_id)))
            if cur.rowcount == 0:
                return None
            conn.commit()
            row = conn.execute("SELECT * FROM skills WHERE id = ?", (int(skill_id),)).fetchone()
            return _row_to_dict(row, now) if row else None
        finally:
            conn.close()


def delete_skill(skill_id: int, *, db_path: Path | None = None) -> bool:
    fp = ensure_db(db_path)
    with _DB_LOCK:
        conn = _connect(fp)
        try:
            cur = conn.execute("DELETE FROM skills WHERE id = ?", (int(skill_id),))
            conn.execute("DELETE FROM skills_fts WHERE rowid = ?", (int(skill_id),))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()


def stats(*, db_path: Path | None = None) -> dict[str, Any]:
    fp = ensure_db(db_path)
    with _DB_LOCK:
        conn = _connect(fp)
        try:
            total = int(conn.execute("SELECT COUNT(*) FROM skills").fetchone()[0])
            builtin = int(conn.execute("SELECT COUNT(*) FROM skills WHERE source = 'builtin'").fetchone()[0])
            auto = int(conn.execute("SELECT COUNT(*) FROM skills WHERE source = 'auto'").fetchone()[0])
            user = int(conn.execute("SELECT COUNT(*) FROM skills WHERE source IN ('user', 'agent')").fetchone()[0])
            pinned = int(conn.execute("SELECT COUNT(*) FROM skills WHERE pinned = 1").fetchone()[0])
            episodes = int(conn.execute("SELECT COUNT(*) FROM skill_episodes").fetchone()[0])
            top_apps = [
                {"app": str(r[0]), "count": int(r[1])}
                for r in conn.execute("SELECT app_hint, COUNT(*) AS c FROM skills WHERE app_hint != '' GROUP BY app_hint ORDER BY c DESC LIMIT 6").fetchall()
            ]
            return {
                "total": total,
                "builtin": builtin,
                "auto": auto,
                "user": user,
                "pinned": pinned,
                "episodes": episodes,
                "top_apps": top_apps,
            }
        finally:
            conn.close()
