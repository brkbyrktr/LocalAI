"""Open VSX & .vsix Extension Manager for LocalAI Studio IDE (themes, snippets, languages)."""

from __future__ import annotations

import io
import json
import re
import shutil
import time
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any

import httpx

from core import paths as core_paths

OPEN_VSX_API = "https://open-vsx.org/api"
ALLOWED_DOWNLOAD_HOSTS = frozenset({"open-vsx.org", "www.open-vsx.org"})
MAX_VSIX_BYTES = 50 * 1024 * 1024
MAX_EXTRACTED_BYTES = 120 * 1024 * 1024
MAX_JSON_BYTES = 4 * 1024 * 1024
MAX_THEME_INCLUDE_DEPTH = 4

_SAFE_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,90}$")
_SAFE_VER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,40}$")
_HEX_RE = re.compile(r"^#?[0-9a-fA-F]{3,8}$")

CURATED_CATEGORIES: tuple[dict[str, str], ...] = (
    {"query": "Tokyo Night theme", "label": "Tokyo Night"},
    {"query": "Catppuccin", "label": "Catppuccin"},
    {"query": "Dracula Official", "label": "Dracula"},
    {"query": "GitHub Theme", "label": "GitHub Themes"},
    {"query": "One Dark Pro", "label": "One Dark Pro"},
    {"query": "Gruvbox", "label": "Gruvbox"},
    {"query": "Nord theme", "label": "Nord"},
    {"query": "Python snippets", "label": "Python Snippets"},
    {"query": "ES7 React snippets", "label": "React / TS Snippets"},
)


def default_extensions_dir() -> Path:
    return core_paths.DATA_DIR / "extensions"


def _registry_file(ext_dir: Path) -> Path:
    return ext_dir / "installed.json"


def _safe_ext_id(namespace: str, name: str) -> str:
    ns = str(namespace or "").strip()
    nm = str(name or "").strip()
    if not _SAFE_SLUG_RE.match(ns) or not _SAFE_SLUG_RE.match(nm):
        raise ValueError(f"Geçersiz eklenti kimliği: {namespace}.{name}")
    return f"{ns}.{nm}".lower()


def _strip_jsonc(raw: str) -> str:
    """Strip // and /* */ comments plus trailing commas while preserving quoted strings."""
    out: list[str] = []
    i = 0
    n = len(raw)
    in_str = False
    esc = False
    while i < n:
        ch = raw[i]
        nxt = raw[i + 1] if i + 1 < n else ""
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and raw[i] not in ("\n", "\r"):
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (raw[i] == "*" and raw[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    no_comments = "".join(out)
    # Remove trailing commas before } or ] outside strings
    res: list[str] = []
    i = 0
    n = len(no_comments)
    in_str = False
    esc = False
    while i < n:
        ch = no_comments[i]
        if in_str:
            res.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            res.append(ch)
            i += 1
            continue
        if ch == ",":
            j = i + 1
            while j < n and no_comments[j] in (" ", "\t", "\r", "\n"):
                j += 1
            if j < n and no_comments[j] in ("}", "]"):
                i += 1
                continue
        res.append(ch)
        i += 1
    return "".join(res)


def parse_jsonc(raw: str) -> Any:
    return json.loads(_strip_jsonc(raw.lstrip("\ufeff")))


def _norm_hex_color(val: Any) -> str:
    if not isinstance(val, str):
        return ""
    s = val.strip()
    if not _HEX_RE.match(s):
        return ""
    return s if s.startswith("#") else f"#{s}"


def _norm_rule_hex(val: Any) -> str:
    c = _norm_hex_color(val)
    return c.lstrip("#") if c else ""


def _resolve_ext_path(ext_root: Path, rel: str) -> Path | None:
    if not rel:
        return None
    root_res = ext_root.resolve()
    cand = (root_res / rel.lstrip("/\\")).resolve()
    if not cand.is_relative_to(root_res) or not cand.is_file():
        return None
    if cand.stat().st_size > MAX_JSON_BYTES:
        return None
    return cand


def _load_theme_json_merged(path: Path, ext_root: Path, depth: int = 0) -> dict[str, Any]:
    if depth > MAX_THEME_INCLUDE_DEPTH:
        return {}
    try:
        data = parse_jsonc(path.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    inc_rel = str(data.get("include") or "").strip()
    if inc_rel:
        inc_path = _resolve_ext_path(path.parent, inc_rel) or _resolve_ext_path(ext_root, inc_rel)
        if inc_path is not None:
            base = _load_theme_json_merged(inc_path, ext_root, depth + 1)
            merged_colors = dict(base.get("colors") or {})
            merged_colors.update(data.get("colors") or {})
            merged_tokens = list(base.get("tokenColors") or []) + list(data.get("tokenColors") or [])
            out = dict(base)
            out.update(data)
            out["colors"] = merged_colors
            out["tokenColors"] = merged_tokens
            return out
    return data


def _ui_theme_to_monaco_base(ui_theme: str) -> str:
    low = str(ui_theme or "vs-dark").strip().lower()
    if low == "vs" or low == "light":
        return "vs"
    if "hc-light" in low:
        return "hc-light"
    if "hc" in low:
        return "hc-black"
    return "vs-dark"


def _slug_theme_id(ext_id: str, label: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", f"{ext_id}-{label}").strip("-").lower()
    return f"ext:{slug[:72]}"


def convert_vscode_theme_to_monaco(
    theme_data: dict[str, Any],
    *,
    ext_id: str,
    label: str,
    ui_theme: str = "vs-dark",
) -> dict[str, Any]:
    """Convert a VS Code JSON color theme into a Monaco editor defineTheme payload."""
    base = _ui_theme_to_monaco_base(ui_theme)
    colors_out: dict[str, str] = {}
    raw_colors = theme_data.get("colors")
    if isinstance(raw_colors, dict):
        for k, v in raw_colors.items():
            hx = _norm_hex_color(v)
            if isinstance(k, str) and hx:
                # Monaco accepts editor.*, minimap.*, scrollbar.*, diffEditor.*, etc.
                colors_out[k] = hx

    rules_out: list[dict[str, str]] = []
    raw_tokens = theme_data.get("tokenColors")
    if isinstance(raw_tokens, list):
        for item in raw_tokens:
            if not isinstance(item, dict):
                continue
            settings = item.get("settings")
            if not isinstance(settings, dict):
                continue
            fg = _norm_rule_hex(settings.get("foreground"))
            bg = _norm_rule_hex(settings.get("background"))
            fstyle = str(settings.get("fontStyle") or "").strip()
            if not fg and not bg and not fstyle:
                continue
            scope = item.get("scope")
            if scope is None:
                continue
            scopes = [scope] if isinstance(scope, str) else (scope if isinstance(scope, list) else [])
            for raw_sc in scopes:
                if not isinstance(raw_sc, str):
                    continue
                for part in raw_sc.split(","):
                    tok = part.strip()
                    if not tok:
                        continue
                    rule: dict[str, str] = {"token": tok}
                    if fg:
                        rule["foreground"] = fg
                    if bg:
                        rule["background"] = bg
                    if fstyle:
                        rule["fontStyle"] = fstyle
                    rules_out.append(rule)
                    if len(rules_out) >= 400:
                        break
                if len(rules_out) >= 400:
                    break
            if len(rules_out) >= 400:
                break

    return {
        "id": _slug_theme_id(ext_id, label),
        "ext_id": ext_id,
        "label": label,
        "base": base,
        "inherit": True,
        "rules": rules_out,
        "colors": colors_out,
    }


def _extract_snippets(ext_root: Path, contrib_snippets: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in contrib_snippets:
        if not isinstance(item, dict):
            continue
        lang = str(item.get("language") or "").strip().lower()
        rel = str(item.get("path") or "").strip()
        fp = _resolve_ext_path(ext_root, rel)
        if not lang or fp is None:
            continue
        try:
            data = parse_jsonc(fp.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        entries: list[dict[str, Any]] = []
        for title, spec in data.items():
            if not isinstance(spec, dict):
                continue
            raw_pref = spec.get("prefix")
            prefixes = [raw_pref] if isinstance(raw_pref, str) else (raw_pref if isinstance(raw_pref, list) else [])
            raw_body = spec.get("body")
            body = raw_body if isinstance(raw_body, str) else ("\n".join(str(x) for x in raw_body) if isinstance(raw_body, list) else "")
            if not prefixes or not body:
                continue
            desc = str(spec.get("description") or title or "")[:240]
            for pf in prefixes[:5]:
                pfs = str(pf or "").strip()
                if pfs:
                    entries.append({"prefix": pfs, "label": str(title or pfs)[:80], "body": body[:4000], "description": desc})
                    if len(entries) >= 300:
                        break
            if len(entries) >= 300:
                break
        if entries:
            out.append({"language": lang, "entries": entries})
    return out


def _extract_languages(contrib_langs: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in contrib_langs:
        if not isinstance(item, dict):
            continue
        lid = str(item.get("id") or "").strip().lower()
        if not lid:
            continue
        exts = [str(x).strip() for x in (item.get("extensions") or []) if isinstance(x, str) and x.strip().startswith(".")]
        aliases = [str(x).strip() for x in (item.get("aliases") or []) if isinstance(x, str) and x.strip()]
        filenames = [str(x).strip() for x in (item.get("filenames") or []) if isinstance(x, str) and x.strip()]
        out.append({"id": lid, "aliases": aliases[:6], "extensions": exts[:24], "filenames": filenames[:12]})
    return out


def _extract_vsix_safely(vsix_bytes: bytes, dest_dir: Path) -> Path:
    if len(vsix_bytes) > MAX_VSIX_BYTES:
        raise ValueError(f".vsix dosyası çok büyük (maks {MAX_VSIX_BYTES // (1024 * 1024)} MB).")
    if dest_dir.exists():
        shutil.rmtree(dest_dir, ignore_errors=True)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_root = dest_dir.resolve()
    total_written = 0
    try:
        with zipfile.ZipFile(io.BytesIO(vsix_bytes)) as zf:
            for info in zf.infolist():
                name = info.filename.replace("\\", "/")
                if not name or name.endswith("/"):
                    continue
                if name.startswith("/") or ".." in name.split("/"):
                    raise ValueError(f"Güvensiz arşiv yolu engellendi: {name}")
                # Skip symlinks (Unix mode 0120000)
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    continue
                total_written += max(0, info.file_size)
                if total_written > MAX_EXTRACTED_BYTES:
                    raise ValueError("Eklenti açılmış boyutu güvenlik sınırını aşıyor.")
                target = (dest_root / name).resolve()
                if not target.is_relative_to(dest_root):
                    raise ValueError(f"Zip Slip yolu engellendi: {name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    except zipfile.BadZipFile as exc:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise ValueError("Geçersiz .vsix (ZIP) dosyası.") from exc
    except Exception:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise

    ext_root = dest_root / "extension"
    if (ext_root / "package.json").is_file():
        return ext_root
    if (dest_root / "package.json").is_file():
        return dest_root
    shutil.rmtree(dest_dir, ignore_errors=True)
    raise ValueError(".vsix içinde extension/package.json bulunamadı.")


def _load_registry(ext_dir: Path) -> list[dict[str, Any]]:
    rf = _registry_file(ext_dir)
    if not rf.is_file():
        return []
    try:
        raw = json.loads(rf.read_text(encoding="utf-8"))
        return [x for x in raw if isinstance(x, dict) and x.get("id")] if isinstance(raw, list) else []
    except Exception:
        return []


def _save_registry(ext_dir: Path, items: list[dict[str, Any]]) -> None:
    ext_dir.mkdir(parents=True, exist_ok=True)
    core_paths.atomic_write_json(_registry_file(ext_dir), items)


def install_from_vsix_bytes(
    vsix_bytes: bytes,
    *,
    source: str = "vsix",
    icon_url: str = "",
    extensions_dir: Path | None = None,
) -> dict[str, Any]:
    ext_dir = extensions_dir or default_extensions_dir()
    ext_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = ext_dir / f"_tmp_{int(time.time() * 1000)}"
    ext_root = _extract_vsix_safely(vsix_bytes, tmp_dir)
    try:
        pkg = parse_jsonc((ext_root / "package.json").read_text(encoding="utf-8", errors="replace"))
        if not isinstance(pkg, dict):
            raise ValueError("package.json geçerli bir JSON nesnesi değil.")
        publisher = str(pkg.get("publisher") or "local").strip()
        name = str(pkg.get("name") or "").strip()
        if not name:
            raise ValueError("package.json içinde 'name' alanı eksik.")
        ext_id = _safe_ext_id(publisher, name)
        version = str(pkg.get("version") or "0.0.0").strip()[:40]
        display_name = str(pkg.get("displayName") or name).strip()
        if display_name.startswith("%") and display_name.endswith("%"):
            display_name = name
        description = str(pkg.get("description") or "").strip()
        if description.startswith("%") and description.endswith("%"):
            description = ""

        # Move extracted package into permanent folder
        final_dir = (ext_dir / ext_id).resolve()
        if not final_dir.is_relative_to(ext_dir.resolve()):
            raise ValueError("Geçersiz eklenti klasör yolu.")
        if final_dir.exists():
            shutil.rmtree(final_dir, ignore_errors=True)
        shutil.move(str(tmp_dir), str(final_dir))
        perm_root = (final_dir / "extension") if (final_dir / "extension" / "package.json").is_file() else final_dir

        contribs = pkg.get("contributes") if isinstance(pkg.get("contributes"), dict) else {}
        themes_out: list[dict[str, Any]] = []
        for th in contribs.get("themes") or []:
            if not isinstance(th, dict):
                continue
            rel = str(th.get("path") or "").strip()
            tp = _resolve_ext_path(perm_root, rel)
            if tp is None:
                continue
            lbl = str(th.get("label") or th.get("id") or Path(rel).stem).strip()
            td = _load_theme_json_merged(tp, perm_root)
            if td:
                themes_out.append(convert_vscode_theme_to_monaco(td, ext_id=ext_id, label=lbl, ui_theme=str(th.get("uiTheme") or "vs-dark")))

        snippets_out = _extract_snippets(perm_root, contribs.get("snippets") or [])
        langs_out = _extract_languages(contribs.get("languages") or [])
        requires_js_host = bool(pkg.get("main") or pkg.get("browser"))

        record: dict[str, Any] = {
            "id": ext_id,
            "namespace": publisher,
            "name": name,
            "display_name": display_name,
            "version": version,
            "description": description[:360],
            "icon_url": icon_url if icon_url.startswith(("https://", "http://")) else "",
            "categories": [str(c) for c in (pkg.get("categories") or []) if isinstance(c, str)][:6],
            "source": source,
            "enabled": True,
            "installed_at": int(time.time()),
            "requires_js_host": requires_js_host,
            "themes": themes_out,
            "snippets": snippets_out,
            "languages": langs_out,
            "summary": {
                "themes": len(themes_out),
                "snippets": sum(len(s["entries"]) for s in snippets_out),
                "languages": len(langs_out),
            },
        }
        # Persist parsed bundle inside extension dir to keep installed.json lean & fast
        core_paths.atomic_write_json(final_dir / "monaco_bundle.json", {
            "themes": themes_out,
            "snippets": snippets_out,
            "languages": langs_out,
        })
        slim_rec = {k: v for k, v in record.items() if k not in ("themes", "snippets", "languages")}
        reg = [x for x in _load_registry(ext_dir) if x.get("id") != ext_id]
        reg.insert(0, slim_rec)
        _save_registry(ext_dir, reg)
        return {"ok": True, "extension": slim_rec, "contributions": get_active_contributions(ext_dir)}
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise


def search_marketplace(
    query: str = "",
    *,
    size: int = 20,
    offset: int = 0,
    category: str = "",
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "size": max(1, min(40, int(size or 20))),
        "offset": max(0, int(offset or 0)),
        "sortBy": "downloadCount" if not query.strip() else "relevance",
    }
    if query.strip():
        params["query"] = query.strip()
    if category.strip():
        params["category"] = category.strip()
    try:
        with httpx.Client(timeout=12.0, follow_redirects=True) as hc:
            r = hc.get(f"{OPEN_VSX_API}/-/search", params=params)
            if r.status_code != 200:
                return {"ok": False, "error": f"Open VSX HTTP {r.status_code}", "extensions": []}
            data = r.json()
    except Exception as exc:
        return {"ok": False, "error": f"Open VSX bağlantısı kurulamadı: {exc}", "extensions": []}

    installed_map = {x["id"]: x for x in list_installed()}
    items: list[dict[str, Any]] = []
    for raw in data.get("extensions") or []:
        if not isinstance(raw, dict):
            continue
        ns = str(raw.get("namespace") or "").strip()
        nm = str(raw.get("name") or "").strip()
        if not ns or not nm:
            continue
        eid = f"{ns}.{nm}".lower()
        files = raw.get("files") if isinstance(raw.get("files"), dict) else {}
        inst = installed_map.get(eid)
        items.append({
            "id": eid,
            "namespace": ns,
            "name": nm,
            "display_name": str(raw.get("displayName") or nm),
            "version": str(raw.get("version") or ""),
            "description": str(raw.get("description") or "")[:300],
            "download_count": int(raw.get("downloadCount") or 0),
            "verified": bool(raw.get("verified", False)),
            "deprecated": bool(raw.get("deprecated", False)),
            "icon_url": str(files.get("icon") or ""),
            "has_download": bool(files.get("download")),
            "installed": inst is not None,
            "installed_version": inst.get("version", "") if inst else "",
            "enabled": bool(inst.get("enabled", False)) if inst else False,
            "url": str(raw.get("url") or f"https://open-vsx.org/extension/{ns}/{nm}"),
        })
    return {
        "ok": True,
        "total": int(data.get("totalSize") or len(items)),
        "extensions": items,
        "curated": list(CURATED_CATEGORIES),
    }


def _validate_download_url(url: str) -> str:
    parsed = urllib.parse.urlparse(str(url or "").strip())
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in ALLOWED_DOWNLOAD_HOSTS:
        raise ValueError(f"İzin verilmeyen indirme adresi: {parsed.hostname or url}")
    return str(url).strip()


def install_from_openvsx(
    namespace: str,
    name: str,
    *,
    version: str = "",
    extensions_dir: Path | None = None,
) -> dict[str, Any]:
    _safe_ext_id(namespace, name)
    ver_clean = str(version or "").strip()
    if ver_clean and not _SAFE_VER_RE.match(ver_clean):
        raise ValueError(f"Geçersiz sürüm: {ver_clean}")
    meta_url = f"{OPEN_VSX_API}/{urllib.parse.quote(namespace)}/{urllib.parse.quote(name)}"
    if ver_clean:
        meta_url = f"{meta_url}/{urllib.parse.quote(ver_clean)}"
    with httpx.Client(timeout=30.0, follow_redirects=True) as hc:
        mr = hc.get(meta_url)
        if mr.status_code != 200:
            raise ValueError(f"Eklenti metadata alınamadı (HTTP {mr.status_code}).")
        meta = mr.json()
        files = meta.get("files") if isinstance(meta.get("files"), dict) else {}
        dl_url = _validate_download_url(str(files.get("download") or ""))
        icon_url = str(files.get("icon") or "")
        dr = hc.get(dl_url)
        if dr.status_code != 200:
            raise ValueError(f".vsix indirilemedi (HTTP {dr.status_code}).")
        raw_bytes = dr.content
    return install_from_vsix_bytes(raw_bytes, source="openvsx", icon_url=icon_url, extensions_dir=extensions_dir)


def list_installed(extensions_dir: Path | None = None) -> list[dict[str, Any]]:
    ext_dir = extensions_dir or default_extensions_dir()
    return _load_registry(ext_dir)


def set_extension_enabled(ext_id: str, enabled: bool, extensions_dir: Path | None = None) -> dict[str, Any]:
    ext_dir = extensions_dir or default_extensions_dir()
    items = _load_registry(ext_dir)
    found = False
    for it in items:
        if it.get("id") == ext_id.lower():
            it["enabled"] = bool(enabled)
            found = True
            break
    if not found:
        return {"ok": False, "error": f"Eklenti bulunamadı: {ext_id}"}
    _save_registry(ext_dir, items)
    return {"ok": True, "extensions": items, "contributions": get_active_contributions(ext_dir)}


def uninstall_extension(ext_id: str, extensions_dir: Path | None = None) -> dict[str, Any]:
    ext_dir = extensions_dir or default_extensions_dir()
    eid = str(ext_id or "").strip().lower()
    if not re.match(r"^[a-z0-9._-]{2,190}$", eid):
        return {"ok": False, "error": "Geçersiz eklenti kimliği."}
    items = _load_registry(ext_dir)
    kept = [x for x in items if x.get("id") != eid]
    if len(kept) == len(items):
        return {"ok": False, "error": f"Eklenti bulunamadı: {eid}"}
    target = (ext_dir / eid).resolve()
    if target.is_relative_to(ext_dir.resolve()) and target.is_dir():
        shutil.rmtree(target, ignore_errors=True)
    _save_registry(ext_dir, kept)
    return {"ok": True, "extensions": kept, "contributions": get_active_contributions(ext_dir)}


def get_active_contributions(extensions_dir: Path | None = None) -> dict[str, Any]:
    ext_dir = extensions_dir or default_extensions_dir()
    themes: list[dict[str, Any]] = []
    snippets: list[dict[str, Any]] = []
    languages: list[dict[str, Any]] = []
    for it in _load_registry(ext_dir):
        if not it.get("enabled", True):
            continue
        eid = str(it.get("id") or "")
        bundle_path = (ext_dir / eid / "monaco_bundle.json").resolve()
        if not bundle_path.is_relative_to(ext_dir.resolve()) or not bundle_path.is_file():
            continue
        try:
            b = json.loads(bundle_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(b.get("themes"), list):
            themes.extend(b["themes"])
        if isinstance(b.get("snippets"), list):
            snippets.extend(b["snippets"])
        if isinstance(b.get("languages"), list):
            languages.extend(b["languages"])
    return {"themes": themes, "snippets": snippets, "languages": languages}
