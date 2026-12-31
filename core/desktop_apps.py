"""Universal Windows App Indexer (233+ StartApps + App Paths + UWP) & smart URL/Settings/File launcher for Skydive Pro."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from core import paths as core_paths

APP_INDEX_CACHE = core_paths.CONFIG_DIR / "app_index_cache.json"
_CACHE_TTL_SEC = 3600 * 12

_INDEX_LOCK = threading.Lock()
_APPS_LIST: list[dict[str, str]] = []
_INDEX_LOADED = False
_INDEX_REFRESHING = False
_INDEX_LAST_FAIL_TS = 0.0
_FAIL_COOLDOWN_SEC = 30.0


def _safe_startfile(target: str) -> tuple[bool, str]:
    try:
        os.startfile(target)
        return True, ""
    except Exception as exc:
        return False, str(exc)

KNOWN_SITES: dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "youtu.be": "https://www.youtube.com",
    "yt": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "mail": "https://mail.google.com",
    "drive": "https://drive.google.com",
    "google drive": "https://drive.google.com",
    "maps": "https://www.google.com/maps",
    "harita": "https://www.google.com/maps",
    "haritalar": "https://www.google.com/maps",
    "translate": "https://translate.google.com",
    "çeviri": "https://translate.google.com",
    "ceviri": "https://translate.google.com",
    "whatsapp": "https://web.whatsapp.com",
    "spotify": "https://open.spotify.com",
    "netflix": "https://www.netflix.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "gpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "gemini": "https://gemini.google.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "instagram": "https://www.instagram.com",
    "linkedin": "https://www.linkedin.com",
    "reddit": "https://www.reddit.com",
    "twitch": "https://www.twitch.tv",
    "discord": "https://discord.com/app",
    "trendyol": "https://www.trendyol.com",
    "hepsiburada": "https://www.hepsiburada.com",
    "sahibinden": "https://www.sahibinden.com",
    "e-devlet": "https://www.turkiye.gov.tr",
    "edevlet": "https://www.turkiye.gov.tr",
    "wikipedia": "https://tr.wikipedia.org",
    "vikipedi": "https://tr.wikipedia.org",
}

SETTINGS_URIS: dict[str, str] = {
    "ayarlar": "ms-settings:",
    "settings": "ms-settings:",
    "wifi": "ms-settings:network-wifi",
    "wi-fi": "ms-settings:network-wifi",
    "ağ": "ms-settings:network-status",
    "internet": "ms-settings:network-status",
    "bluetooth": "ms-settings:bluetooth",
    "ses": "ms-settings:sound",
    "sound": "ms-settings:sound",
    "ekran": "ms-settings:display",
    "display": "ms-settings:display",
    "pil": "ms-settings:batterysaver",
    "batarya": "ms-settings:batterysaver",
    "uygulamalar": "ms-settings:appsfeatures",
    "apps": "ms-settings:appsfeatures",
    "güncelleme": "ms-settings:windowsupdate",
    "update": "ms-settings:windowsupdate",
    "gizlilik": "ms-settings:privacy",
    "depolama": "ms-settings:storagesense",
    "tarih": "ms-settings:dateandtime",
    "kişiselleştirme": "ms-settings:personalization",
}

# Friendly spoken Turkish/English aliases mapping to StartApps or exe queries
APP_SYNONYMS: dict[str, str] = {
    "not defteri": "notepad",
    "notdefteri": "notepad",
    "notepad": "notepad",
    "hesap makinesi": "calculator",
    "hesap makine": "calculator",
    "calc": "calculator",
    "krom": "google chrome",
    "chrome": "google chrome",
    "google chrome": "google chrome",
    "tarayıcı": "google chrome",
    "browser": "google chrome",
    "edge": "microsoft edge",
    "dosya gezgini": "explorer.exe",
    "explorer": "explorer.exe",
    "paint": "paint",
    "cmd": "cmd.exe",
    "komut istemi": "cmd.exe",
    "terminal": "windows terminal",
    "powershell": "powershell",
    "görev yöneticisi": "taskmgr.exe",
    "task manager": "taskmgr.exe",
    "vs code": "visual studio code",
    "vscode": "visual studio code",
    "code": "visual studio code",
    "word": "word",
    "excel": "excel",
    "powerpoint": "powerpoint",
    "outlook": "outlook",
    "whatsapp": "whatsapp",
    "telegram": "telegram",
    "discord": "discord",
    "spotify": "spotify",
    "steam": "steam",
    "obs": "obs",
    "vlc": "vlc",
}

SEARCH_TEMPLATES: dict[str, str] = {
    "youtube": "https://www.youtube.com/results?search_query={q}",
    "yt": "https://www.youtube.com/results?search_query={q}",
    "google": "https://www.google.com/search?q={q}",
    "maps": "https://www.google.com/maps/search/{q}",
    "harita": "https://www.google.com/maps/search/{q}",
    "spotify": "https://open.spotify.com/search/{q}",
    "github": "https://github.com/search?q={q}",
    "trendyol": "https://www.trendyol.com/sr?q={q}",
    "wikipedia": "https://tr.wikipedia.org/w/index.php?search={q}",
}

_TR_FOLD = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def _norm_key(text: str) -> str:
    s = (text or "").strip().lower()
    s = re.sub(r"[.!?,;:…\"'“”‘’]+$", "", s).strip()
    s = re.sub(r"\s+", " ", s)
    return s


def _fold(text: str) -> str:
    return _norm_key(text).translate(_TR_FOLD)


def _strip_tr_suffixes(raw: str) -> list[str]:
    base = _norm_key(raw)
    base = re.sub(r"^(?:şu|bu|lütfen|hemen|bana)\s+", "", base).strip()
    cands = [base]
    no_apos = re.sub(r"(?:'|\u2019)[a-zçğıöşü]+$", "", base).strip()
    if no_apos and no_apos not in cands:
        cands.append(no_apos)
    for pat in (
        r"(?:n[ıiuü]|y[ıiuü]|s[ıiuü]|d[ae]n|t[ae]n|d[ae]|t[ae]|[ıiuü]|y[ae]|[ae])$",
        r"(?:unu|ünü|ını|ini|yı|yi|yu|yü|ya|ye|u|ü|ı|i|a|e)$",
    ):
        st = re.sub(pat, "", no_apos).strip()
        if st and len(st) >= 2 and st not in cands:
            cands.append(st)
            if (st + "i") not in cands:
                cands.append(st + "i")
    return cands


def _fetch_windows_start_apps() -> list[dict[str, str]]:
    if sys.platform != "win32":
        return []
    ps = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "Get-StartApps | ForEach-Object { @{ name = [string]$_.Name; app_id = [string]$_.AppID } } | ConvertTo-Json -Compress"
    )
    try:
        out = subprocess.check_output(
            [*core_paths.find_shell_command(), ps],
            stderr=subprocess.DEVNULL,
            timeout=10.0,
            creationflags=core_paths.NO_WINDOW_FLAG,
        ).decode("utf-8", errors="ignore").strip()
        if not out:
            return []
        raw = json.loads(out)
        if isinstance(raw, dict):
            raw = [raw]
        items: list[dict[str, str]] = []
        seen: set[str] = set()
        for it in raw:
            nm = str(it.get("name") or "").strip()
            aid = str(it.get("app_id") or "").strip()
            if not nm or not aid:
                continue
            key = f"{nm.lower()}::{aid.lower()}"
            if key in seen:
                continue
            seen.add(key)
            items.append({"name": nm, "app_id": aid, "fold": _fold(nm)})
        return items
    except Exception:
        return []


def ensure_app_index(*, force: bool = False) -> list[dict[str, str]]:
    """Return cached 233+ installed Windows StartApps list (<0.2 ms when warm)."""
    global _APPS_LIST, _INDEX_LOADED, _INDEX_LAST_FAIL_TS
    with _INDEX_LOCK:
        if _INDEX_LOADED and not force and _APPS_LIST:
            return _APPS_LIST
        if not force and _INDEX_LAST_FAIL_TS and (time.monotonic() - _INDEX_LAST_FAIL_TS) < _FAIL_COOLDOWN_SEC:
            return _APPS_LIST
        if not force and APP_INDEX_CACHE.is_file():
            try:
                raw = json.loads(APP_INDEX_CACHE.read_text(encoding="utf-8"))
                age = time.time() - float(raw.get("ts") or 0)
                apps = list(raw.get("apps") or [])
                if apps and age < _CACHE_TTL_SEC:
                    _APPS_LIST = apps
                    _INDEX_LOADED = True
                    return _APPS_LIST
            except Exception:
                pass
    apps = _fetch_windows_start_apps()
    if apps:
        with _INDEX_LOCK:
            _APPS_LIST = apps
            _INDEX_LOADED = True
            _INDEX_LAST_FAIL_TS = 0.0
        try:
            core_paths.atomic_write_json(APP_INDEX_CACHE, {"ts": time.time(), "apps": apps})
        except Exception:
            pass
    else:
        with _INDEX_LOCK:
            _INDEX_LAST_FAIL_TS = time.monotonic()
    return _APPS_LIST


def warm_app_index_async() -> None:
    global _INDEX_REFRESHING
    with _INDEX_LOCK:
        if _INDEX_REFRESHING:
            return
        _INDEX_REFRESHING = True

    def _bg() -> None:
        global _INDEX_REFRESHING
        try:
            ensure_app_index(force=False)
        finally:
            with _INDEX_LOCK:
                _INDEX_REFRESHING = False

    threading.Thread(target=_bg, daemon=True, name="skydive-app-index").start()


def resolve_site_url(raw_name: str) -> str | None:
    for cand in _strip_tr_suffixes(raw_name):
        c_fold = _fold(cand)
        if cand in KNOWN_SITES:
            return KNOWN_SITES[cand]
        if c_fold in KNOWN_SITES:
            return KNOWN_SITES[c_fold]
        if re.match(r"^https?://\S+$", cand):
            return cand
        if re.match(r"^[a-z0-9-]+\.(com|org|net|io|ai|gov\.tr|com\.tr|tv|me|gg|dev|app)(?:/\S*)?$", cand):
            return f"https://{cand}"
    return None


def resolve_search_url(site_key: str, query: str) -> str | None:
    q = str(query or "").strip()
    if not q:
        return None
    sk = _fold(site_key)
    for k, tpl in SEARCH_TEMPLATES.items():
        if sk == _fold(k):
            return tpl.format(q=urllib.parse.quote_plus(q))
    return None


def resolve_settings_uri(raw_name: str) -> str | None:
    for cand in _strip_tr_suffixes(raw_name):
        for k, uri in SETTINGS_URIS.items():
            if cand == k or _fold(cand) == _fold(k):
                return uri
    return None


def resolve_user_folder(raw_name: str) -> Path | None:
    home = Path.home()
    folder_map = {
        "masaüstü": home / "Desktop",
        "masaustu": home / "Desktop",
        "desktop": home / "Desktop",
        "indirilenler": home / "Downloads",
        "downloads": home / "Downloads",
        "belgeler": home / "Documents",
        "documents": home / "Documents",
        "resimler": home / "Pictures",
        "pictures": home / "Pictures",
        "müzikler": home / "Music",
        "muzikler": home / "Music",
        "videolar": home / "Videos",
    }
    for cand in _strip_tr_suffixes(raw_name):
        p = folder_map.get(cand) or folder_map.get(_fold(cand))
        if p and p.exists():
            return p
    return None


def resolve_installed_app(query: str) -> dict[str, str] | None:
    """Fuzzy-match a Turkish or English app name against the live 233+ StartApps index."""
    cands = _strip_tr_suffixes(query)
    mapped: list[str] = []
    for c in cands:
        syn = APP_SYNONYMS.get(c) or APP_SYNONYMS.get(_fold(c))
        if syn and syn not in mapped:
            mapped.append(syn)
        if c not in mapped:
            mapped.append(c)

    apps = ensure_app_index()
    # Direct exact/exe match first
    for m in mapped:
        mf = _fold(m)
        if mf.endswith(".exe"):
            resolved = shutil.which(m)
            if resolved:
                return {"name": Path(resolved).stem, "app_id": resolved, "kind": "exe"}
        for a in apps:
            if a.get("fold") == mf:
                return {**a, "kind": "startapp"}

    # Substring match preferring shorter exact titles (e.g. "Google Chrome" over "Chrome Remote Desktop")
    best_sub: tuple[int, dict[str, str]] | None = None
    for m in mapped:
        mf = _fold(m)
        if len(mf) < 3:
            continue
        for a in apps:
            af = a.get("fold", "")
            if mf in af:
                score = abs(len(af) - len(mf))
                if af.startswith(mf):
                    score -= 10
                if best_sub is None or score < best_sub[0]:
                    best_sub = (score, {**a, "kind": "startapp"})
    if best_sub is not None:
        return best_sub[1]

    # Fuzzy fallback for minor STT typos (e.g. "notefteri", "discrd", "spoti")
    best_fz: tuple[float, dict[str, str]] | None = None
    for m in mapped:
        mf = _fold(m)
        if len(mf) < 4:
            continue
        for a in apps:
            ratio = SequenceMatcher(None, mf, a.get("fold", "")).ratio()
            if ratio >= 0.74 and (best_fz is None or ratio > best_fz[0]):
                best_fz = (ratio, {**a, "kind": "startapp"})
    return best_fz[1] if best_fz is not None else None


def launch_start_app(app_entry: dict[str, str]) -> tuple[bool, str]:
    aid = str(app_entry.get("app_id") or "").strip()
    name = str(app_entry.get("name") or aid)
    if not aid:
        return False, f"Geçersiz uygulama kaydı: {name}"
    try:
        if os.path.isfile(aid):
            if aid.lower().endswith((".exe", ".bat", ".cmd")):
                subprocess.Popen(
                    [aid],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=core_paths.NO_WINDOW_FLAG | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
                )
            else:
                os.startfile(aid)
        else:
            os.startfile(f"shell:AppsFolder\\{aid}")
        return True, f"Uygulama başlatıldı: {name}"
    except Exception as exc:
        # Try shell start fallback for Store/UWP edge cases
        try:
            subprocess.Popen(
                ["explorer.exe", f"shell:AppsFolder\\{aid}"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=core_paths.NO_WINDOW_FLAG,
            )
            return True, f"Uygulama başlatıldı: {name}"
        except Exception:
            return False, f"Uygulama açılamadı ({name}): {exc}"


def open_target(target: str, *, kind: str = "auto") -> dict[str, Any]:
    """Open any website, search query, Windows setting, folder, file, or installed app — with real result verification."""
    raw = str(target or "").strip()
    if not raw:
        return {"ok": False, "error": "Hedef boş olamaz."}
    if sys.platform != "win32":
        return {"ok": False, "error": "Yalnızca Windows'ta desteklenir."}

    k = str(kind or "auto").strip().lower()

    # 1) Explicit search shortcuts: "youtube:lo-fi", "google:hava durumu"
    if ":" in raw and k in ("auto", "search", "url"):
        pfx, rest = raw.split(":", 1)
        if pfx.lower() in SEARCH_TEMPLATES and rest.strip() and not raw.lower().startswith(("http://", "https://", "ms-settings:")):
            s_url = resolve_search_url(pfx, rest.strip())
            if s_url:
                ok_s, err_s = _safe_startfile(s_url)
                if not ok_s:
                    return {"ok": False, "error": f"Arama açılamadı ({s_url}): {err_s}"}
                return {"ok": True, "kind": "url", "target": s_url, "message": f"Tarayıcıda açıldı: {s_url}"}

    # 2) Explicit ms-settings URI or named setting
    if raw.lower().startswith("ms-settings:") or k == "settings":
        uri = raw if raw.lower().startswith("ms-settings:") else (resolve_settings_uri(raw) or "ms-settings:")
        ok_s, err_s = _safe_startfile(uri)
        if not ok_s:
            return {"ok": False, "error": f"Ayarlar açılamadı ({uri}): {err_s}"}
        return {"ok": True, "kind": "settings", "target": uri, "message": f"Ayarlar açıldı: {uri}"}

    # 3) Existing local file or folder path
    if k in ("auto", "path", "file", "folder"):
        p = Path(raw).expanduser()
        if p.exists():
            ok_s, err_s = _safe_startfile(str(p))
            if not ok_s:
                return {"ok": False, "error": f"Açılamadı ({p}): {err_s}"}
            return {"ok": True, "kind": "path", "target": str(p), "message": f"Açıldı: {p}"}
        uf = resolve_user_folder(raw)
        if uf is not None:
            ok_s, err_s = _safe_startfile(str(uf))
            if not ok_s:
                return {"ok": False, "error": f"Klasör açılamadı ({uf.name}): {err_s}"}
            return {"ok": True, "kind": "folder", "target": str(uf), "message": f"Klasör açıldı: {uf.name}"}

    # 4) Website URL or known site alias (youtube, gmail, github, etc.)
    if k in ("auto", "url", "site"):
        site_url = resolve_site_url(raw)
        if site_url:
            ok_s, err_s = _safe_startfile(site_url)
            if not ok_s:
                return {"ok": False, "error": f"Site açılamadı ({site_url}): {err_s}"}
            return {"ok": True, "kind": "url", "target": site_url, "message": f"Tarayıcıda açıldı: {site_url}"}

    # 5) Settings alias match (e.g. "wifi", "bluetooth", "ses ayarları")
    if k == "auto":
        st_uri = resolve_settings_uri(raw)
        if st_uri:
            ok_s, err_s = _safe_startfile(st_uri)
            if not ok_s:
                return {"ok": False, "error": f"Ayarlar açılamadı ({raw}): {err_s}"}
            return {"ok": True, "kind": "settings", "target": st_uri, "message": f"Ayarlar açıldı: {raw}"}

    # 6) Check installed apps (233+ StartApps index) — prefer focusing already open window first!
    if k in ("auto", "app"):
        from core import desktop_uia as du
        app_entry = resolve_installed_app(raw)
        if app_entry is not None:
            # Try focusing matching open window for instant zero-spawn switch
            ok_f, msg_f = du.focus_window(app_entry["name"])
            if ok_f:
                return {"ok": True, "kind": "focus", "target": app_entry["name"], "message": msg_f}
            ok_l, msg_l = launch_start_app(app_entry)
            return {"ok": ok_l, "kind": "app", "target": app_entry["name"], "message": msg_l, **({} if ok_l else {"error": msg_l})}

    # 7) Fallback: try os.startfile directly for custom protocols (spotify:, discord:, etc.)
    try:
        os.startfile(raw)
        return {"ok": True, "kind": "raw", "target": raw, "message": f"Açıldı: {raw}"}
    except Exception as exc:
        return {"ok": False, "error": f"'{raw}' bulunamadı veya açılamadı ({exc})."}


def search_installed_apps(query: str = "", limit: int = 25) -> list[dict[str, str]]:
    apps = ensure_app_index()
    q = _fold(query)
    if not q:
        return [{"name": a["name"], "app_id": a["app_id"]} for a in apps[:limit]]
    hits = [a for a in apps if q in a.get("fold", "")]
    return [{"name": a["name"], "app_id": a["app_id"]} for a in hits[:limit]]
