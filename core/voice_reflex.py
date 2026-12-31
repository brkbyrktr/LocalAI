"""Zero-LLM Reflex Fast-Path Router executing sites, searches, 233+ apps, folders, settings, and OS shortcuts in <50 ms."""

from __future__ import annotations

import datetime
import re
from typing import Any

from core import desktop_apps as da, desktop_safety as ds, desktop_uia as du, skydive_engine as se

_TR_DAYS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
_TR_MONTHS = (
    "", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
)

_COMPLEX_HINTS = (
    " ve ", "sonra ", "yazıp", "yaz ", "tıkla", "tıklayıp", "oluştur",
    "incele", "özetle", "açıkl", "nasıl", "neden", "çünkü", "için ",
    "ekle", "değiştir", "düzenle", "sil ", "kapatıp", "açıp", "gönder",
)

_CLEAN_PUNCT = re.compile(r"[.!?,;:…\"'“”‘’]+$")


def _norm(text: str) -> str:
    s = (text or "").strip().lower()
    s = _CLEAN_PUNCT.sub("", s).strip()
    s = re.sub(r"\s+", " ", s)
    return s


_MEDIA_KEYS = frozenset({"volumemute", "volumeup", "volumedown", "playpause", "nexttrack", "prevtrack"})


def _run_hotkey(combo: str, spoken_ack: str, label: str, ack_key: str) -> dict[str, Any]:
    if combo not in _MEDIA_KEYS:
        if se.SKYDIVE.safety.stopped:
            return {"handled": True, "reply": "Skydive durdurulduğu için kısayol çalıştırılmadı.", "ack_key": "", "action": "stopped"}
        wtitle = du.get_foreground_info().get("title", "")
        if ds.is_blocked_window(wtitle):
            return {"handled": True, "reply": "Gizlilik koruması nedeniyle bu pencerede kısayol engellendi.", "ack_key": "", "action": "blocked"}
    msg = se.SKYDIVE.controller.hotkey(combo)
    return {"handled": True, "reply": spoken_ack, "ack_key": ack_key, "action": msg}


def try_handle(text: str, *, allow_desktop: bool = True) -> dict[str, Any]:
    """Match deterministic short Turkish/English voice commands and execute locally with real verification."""
    s = _norm(text)
    if not s or len(s) > 72:
        return {"handled": False}

    # --- Time & Date (instant zero-tool answers) ---
    if re.match(r"^(?:saat\s+kaç|şu\s+an\s+saat\s+kaç|what\s+time\s+is\s+it)$", s):
        now = datetime.datetime.now()
        return {"handled": True, "reply": f"Saat {now.hour:02d}:{now.minute:02d}.", "ack_key": "", "action": "clock"}
    if re.match(r"^(?:bugün\s+(?:günlerden\s+ne|ayın\s+kaçı|tarih\s+ne))$", s):
        now = datetime.datetime.now()
        return {"handled": True, "reply": f"Bugün {now.day} {_TR_MONTHS[now.month]} {_TR_DAYS[now.weekday()]}.", "ack_key": "", "action": "date"}

    # --- Skydive Safety Controls ---
    if re.match(r"^(?:dur|durdur|iptal|bırak|skydive\s+durdur|stop)$", s):
        if se.SKYDIVE.safety.active:
            se.SKYDIVE.stop("Sesli durdur komutu")
            return {"handled": True, "reply": "Durdurdum.", "ack_key": "durdurdum", "action": "skydive_stop"}
        return {"handled": True, "reply": "Tamam.", "ack_key": "tamam", "action": "noop_stop"}
    if re.match(r"^(?:duraklat|bekle|pause)$", s) and se.SKYDIVE.safety.active:
        se.SKYDIVE.pause("Sesli duraklat")
        return {"handled": True, "reply": "Duraklattım.", "ack_key": "tamam", "action": "skydive_pause"}
    if re.match(r"^(?:devam|devam\s+et|sürdür|resume)$", s) and se.SKYDIVE.safety.paused:
        se.SKYDIVE.resume()
        return {"handled": True, "reply": "Devam ediyorum.", "ack_key": "hemen", "action": "skydive_resume"}

    if not allow_desktop:
        return {"handled": False}

    # --- Web Search Reflexes (allowed even with spaces inside query!) ---
    m_srch = re.match(r"^(youtube|yt|google|spotify|github|trendyol)(?:'?[dt]a|'de|'da)?\s+(.+?)\s+(?:ara|arat|aç|dinlet|göster)$", s)
    if m_srch:
        site_key, q = m_srch.group(1), m_srch.group(2).strip()
        if q:
            res = da.open_target(f"{site_key}:{q}", kind="url")
            if res.get("ok"):
                return {"handled": True, "reply": "Açıyorum.", "ack_key": "aciyorum", "action": res.get("message", "")}

    # Never hijack compound/multi-step requests — let the LLM plan them cleanly
    padded = f" {s} "
    if any(h in padded for h in _COMPLEX_HINTS):
        return {"handled": False}

    # --- Start menu & Desktop ---
    if re.match(r"^(?:başlat\s+menüsünü\s+aç|başlat\s+aç|start\s+menu)$", s):
        return _run_hotkey("win", "Açtım.", "start_menu", "actim")
    if re.match(r"^(?:masaüstünü\s+(?:aç|göster)|masaüstü|desktop)$", s):
        return _run_hotkey("win+d", "Tamam.", "show_desktop", "tamam")
    if re.match(r"^(?:ekran\s+görüntüsü\s+al|screenshot)$", s):
        return _run_hotkey("win+shift+s", "Tamam.", "snip", "tamam")
    if re.match(r"^(?:görev\s+yöneticisini\s+aç|task\s+manager)$", s):
        res = da.open_target("taskmgr.exe", kind="app")
        if res.get("ok"):
            return {"handled": True, "reply": "Açıyorum.", "ack_key": "aciyorum", "action": res.get("message", "")}

    # --- Exact Desktop / Media / Editor Hotkeys ---
    exact_hotkeys: dict[str, tuple[str, str, str]] = {
        "yeni sekme": ("ctrl+t", "Tamam.", "tamam"),
        "yeni sekme aç": ("ctrl+t", "Tamam.", "tamam"),
        "sekmeyi kapat": ("ctrl+w", "Kapattım.", "tamam"),
        "sekme kapat": ("ctrl+w", "Kapattım.", "tamam"),
        "kopyala": ("ctrl+c", "Kopyaladım.", "tamam"),
        "yapıştır": ("ctrl+v", "Yapıştırdım.", "tamam"),
        "geri al": ("ctrl+z", "Geri aldım.", "tamam"),
        "kaydet": ("ctrl+s", "Kaydettim.", "tamam"),
        "tümünü seç": ("ctrl+a", "Tamam.", "tamam"),
        "sesi kapat": ("volumemute", "Tamam.", "tamam"),
        "sesi aç": ("volumemute", "Tamam.", "tamam"),
        "sustur": ("volumemute", "Tamam.", "tamam"),
        "müziği durdur": ("playpause", "Tamam.", "tamam"),
        "müziği başlat": ("playpause", "Tamam.", "tamam"),
        "oynat": ("playpause", "Tamam.", "tamam"),
        "sonraki şarkı": ("nexttrack", "Tamam.", "tamam"),
        "önceki şarkı": ("prevtrack", "Tamam.", "tamam"),
    }
    if s in exact_hotkeys:
        combo, ack_txt, ack_key = exact_hotkeys[s]
        return _run_hotkey(combo, ack_txt, s, ack_key)

    m_vol = re.match(r"^sesi\s+(?:biraz\s+)?(artır|yükselt|kıs|azalt)$", s)
    if m_vol:
        key = "volumeup" if m_vol.group(1) in ("artır", "yükselt") else "volumedown"
        for _ in range(4):
            se.SKYDIVE.controller.hotkey(key)
        return {"handled": True, "reply": "Tamam.", "ack_key": "tamam", "action": f"volume:{key}"}

    # --- Settings Reflexes ("wifi ayarlarını aç", "bluetooth aç") ---
    m_set = re.match(r"^(?:lütfen\s+)?(.+?)\s+ayar(?:ları|larını|ı)?\s+(?:aç|göster)$", s)
    if m_set:
        uri = da.resolve_settings_uri(m_set.group(1))
        if uri:
            res = da.open_target(uri, kind="settings")
            if res.get("ok"):
                return {"handled": True, "reply": "Açıyorum.", "ack_key": "aciyorum", "action": res.get("message", "")}

    # --- Universal App / Website / Folder Launch or Focus (233+ StartApps + KNOWN_SITES!) ---
    m_open = re.match(r"^(?:lütfen\s+|hemen\s+)?(.+?)\s+(?:aç|gir|başlat|çalıştır|getir|odakla|göster)$", s)
    if m_open:
        raw_t = m_open.group(1).strip()
        if raw_t and len(raw_t) <= 38:
            res = da.open_target(raw_t, kind="auto")
            if res.get("ok"):
                return {
                    "handled": True,
                    "reply": "Açıyorum." if res.get("kind") != "focus" else "Açtım.",
                    "ack_key": "aciyorum" if res.get("kind") != "focus" else "actim",
                    "action": str(res.get("message") or raw_t),
                }

    m_switch = re.match(r"^(.+?)(?:'?[ae]|ye|ya)\s+geç$", s)
    if m_switch:
        raw_t = m_switch.group(1).strip()
        if raw_t:
            res = da.open_target(raw_t, kind="auto")
            if res.get("ok"):
                return {"handled": True, "reply": "Açtım.", "ack_key": "actim", "action": str(res.get("message") or raw_t)}

    if re.match(r"^(?:pencereyi\s+küçült|alta\s+al)$", s):
        ok, msg = du.window_command("minimize", "")
        if ok:
            return {"handled": True, "reply": "Tamam.", "ack_key": "tamam", "action": msg}
    if re.match(r"^(?:pencereyi\s+büyüt|tam\s+ekran)$", s):
        ok, msg = du.window_command("maximize", "")
        if ok:
            return {"handled": True, "reply": "Tamam.", "ack_key": "tamam", "action": msg}

    return {"handled": False}
