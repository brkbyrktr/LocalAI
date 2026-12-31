"""Universal file attachment saving, safe validation, and text extraction for LocalAI Studio."""

from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

MAX_FILE_BYTES = 20 * 1024 * 1024  # 20 MB per uploaded file
MAX_FILES_PER_TURN = 8
MAX_EXTRACTED_CHARS = 24_000
MAX_TOTAL_INLINE_CHARS = 48_000

SAFE_INLINE_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"})

TEXT_EXTS = frozenset({
    ".txt", ".md", ".markdown", ".rst", ".log", ".csv", ".tsv",
    ".json", ".jsonl", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".env",
    ".py", ".pyi", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx",
    ".html", ".htm", ".css", ".scss", ".sass", ".less", ".svg", ".xml",
    ".sql", ".graphql", ".gql", ".proto",
    ".sh", ".bash", ".zsh", ".bat", ".cmd", ".ps1",
    ".rs", ".go", ".java", ".kt", ".kts", ".scala",
    ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".cs", ".fs",
    ".php", ".rb", ".swift", ".lua", ".r", ".dart", ".vue", ".svelte",
    ".diff", ".patch", ".tex", ".gitignore", ".dockerignore", ".editorconfig",
})

TEXT_FILENAMES = frozenset({
    "dockerfile", "makefile", "rakefile", "gemfile", "procfile", "readme", "license", "changelog",
})

OFFICE_EXTS = frozenset({".docx", ".pptx", ".xlsx", ".odt", ".ods"})

_WIN_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_filename(name: str) -> str:
    base = Path(str(name or "dosya")).name
    base = _WIN_BAD_CHARS.sub("_", base).strip(" .")
    if not base:
        base = "dosya"
    if len(base) > 96:
        stem, suffix = os.path.splitext(base)
        base = stem[: max(12, 96 - len(suffix))] + suffix
    return base


def format_size(num_bytes: int) -> str:
    n = max(0, int(num_bytes))
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


def classify_extension(filename: str) -> tuple[str, str]:
    """Return (ext_lower, kind_category)."""
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        return ext, "pdf"
    if ext in {".docx", ".doc", ".odt", ".rtf"}:
        return ext, "doc"
    if ext in {".xlsx", ".xls", ".ods", ".csv", ".tsv"}:
        return ext, "sheet"
    if ext in {".pptx", ".ppt", ".odp"}:
        return ext, "slides"
    if ext in {".zip", ".tar", ".gz", ".7z", ".rar"}:
        return ext, "archive"
    if ext in {".py", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".rs", ".go", ".java", ".kt", ".c", ".h", ".cpp", ".hpp", ".cs", ".php", ".rb", ".swift", ".sql", ".html", ".htm", ".css", ".scss", ".sh", ".ps1", ".bat", ".vue", ".svelte"}:
        return ext, "code"
    if ext in {".json", ".jsonl", ".yaml", ".yml", ".toml", ".xml", ".ini", ".cfg", ".env"}:
        return ext, "data"
    if ext in {".txt", ".md", ".markdown", ".rst", ".log", ".diff", ".patch"} or Path(filename).name.lower() in TEXT_FILENAMES:
        return ext, "text"
    if ext in SAFE_INLINE_IMAGE_EXTS:
        return ext, "image"
    return ext, "file"


def _decode_text_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1254", "latin-1"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="replace")


def _truncate_text(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    head = int(limit * 0.72)
    tail = max(200, limit - head - 80)
    omitted = len(text) - head - tail
    return (
        f"{text[:head]}\n\n[... {omitted:,} karakter kısaltıldı; tamamı için read_file kullan ...]\n\n{text[-tail:]}",
        True,
    )


def _is_likely_text(raw: bytes) -> bool:
    sample = raw[:4096]
    if not sample:
        return True
    if b"\x00" in sample:
        return False
    return True


def _extract_docx(path: Path) -> str:
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return ""
        root = ET.fromstring(zf.read("word/document.xml"))
    paras: list[str] = []
    for p in root.iter(f"{ns}p"):
        line = "".join(t.text or "" for t in p.iter(f"{ns}t")).strip()
        if line:
            paras.append(line)
    return "\n".join(paras)


def _extract_pptx(path: Path) -> str:
    a_ns = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
    with zipfile.ZipFile(path, "r") as zf:
        slides = sorted(
            (n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
            key=lambda n: int(re.findall(r"\d+", n)[-1]),
        )
        chunks: list[str] = []
        for idx, sname in enumerate(slides[:60], start=1):
            root = ET.fromstring(zf.read(sname))
            texts = [t.text.strip() for t in root.iter(f"{a_ns}t") if t.text and t.text.strip()]
            if texts:
                chunks.append(f"[Slayt {idx}]\n" + "\n".join(texts))
    return "\n\n".join(chunks)


def _extract_xlsx(path: Path) -> str:
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        shared: list[str] = []
        if "xl/sharedStrings.xml" in names:
            sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sroot.findall(f"{ns}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{ns}t")))
        sheet_files = sorted(
            (n for n in names if re.match(r"xl/worksheets/sheet\d+\.xml$", n)),
            key=lambda n: int(re.findall(r"\d+", n)[-1]),
        )
        out: list[str] = []
        for sidx, sf in enumerate(sheet_files[:12], start=1):
            root = ET.fromstring(zf.read(sf))
            rows_txt: list[str] = []
            for row in list(root.iter(f"{ns}row"))[:250]:
                vals: list[str] = []
                for c in row.findall(f"{ns}c"):
                    ctype = c.attrib.get("t", "")
                    if ctype == "inlineStr":
                        val = "".join(t.text or "" for t in c.iter(f"{ns}t"))
                    else:
                        v_el = c.find(f"{ns}v")
                        raw_v = v_el.text if v_el is not None and v_el.text is not None else ""
                        if ctype == "s" and raw_v.isdigit() and int(raw_v) < len(shared):
                            val = shared[int(raw_v)]
                        else:
                            val = raw_v
                    vals.append(val.replace("\n", " ").strip())
                if any(vals):
                    rows_txt.append(" | ".join(vals))
            if rows_txt:
                out.append(f"[Sayfa {sidx}]\n" + "\n".join(rows_txt))
    return "\n\n".join(out)


def _extract_odf(path: Path) -> str:
    with zipfile.ZipFile(path, "r") as zf:
        if "content.xml" not in zf.namelist():
            return ""
        root = ET.fromstring(zf.read("content.xml"))
    texts = [el.text.strip() for el in root.iter() if el.text and el.text.strip()]
    return "\n".join(texts)


def _extract_pdf(path: Path) -> tuple[str, str]:
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError:
        return "", "PDF metin çıkarımı için `pypdf` kurulu değil; dosya kaydedildi."
    try:
        reader = PdfReader(str(path))
        pages: list[str] = []
        total_chars = 0
        for idx, page in enumerate(reader.pages[:80], start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                block = f"[Sayfa {idx}]\n{txt}"
                pages.append(block)
                total_chars += len(block)
                if total_chars > MAX_EXTRACTED_CHARS * 2:
                    break
        if not pages:
            return "", "PDF içinde seçilebilir metin bulunamadı (taranmış/görsel PDF olabilir)."
        return "\n\n".join(pages), ""
    except Exception as exc:
        return "", f"PDF okunamadı: {exc}"


def extract_file_text(path: Path, *, max_chars: int = MAX_EXTRACTED_CHARS) -> dict[str, Any]:
    """Extract readable text preview and metadata from any saved attachment safely."""
    ext, kind = classify_extension(path.name)
    text = ""
    note = ""

    try:
        if ext == ".pdf":
            text, note = _extract_pdf(path)
        elif ext == ".docx":
            text = _extract_docx(path)
        elif ext == ".pptx":
            text = _extract_pptx(path)
        elif ext == ".xlsx":
            text = _extract_xlsx(path)
        elif ext in (".odt", ".ods"):
            text = _extract_odf(path)
        elif ext == ".zip":
            with zipfile.ZipFile(path, "r") as zf:
                entries = zf.namelist()[:80]
                more = max(0, len(zf.namelist()) - len(entries))
                text = "ZIP içeriği:\n" + "\n".join(entries) + (f"\n... (+{more} dosya)" if more else "")
        elif ext in TEXT_EXTS or path.name.lower() in TEXT_FILENAMES:
            raw = path.read_bytes()[: 2 * 1024 * 1024]
            text = _decode_text_bytes(raw)
        else:
            raw = path.read_bytes()[: 256 * 1024]
            if _is_likely_text(raw):
                text = _decode_text_bytes(raw)
            else:
                note = "İkili (binary) dosya; içerik doğrudan metne eklenmedi, disk yolu üzerinden araçlarla işlenebilir."
    except Exception as exc:
        note = f"İçerik okunamadı: {exc}"

    truncated = False
    if text:
        text, truncated = _truncate_text(text, max_chars)

    return {
        "ext": ext,
        "kind": kind,
        "text": text,
        "note": note,
        "chars": len(text),
        "truncated": truncated,
    }


def build_file_context_blocks(file_records: list[dict[str, Any]], *, max_total_chars: int = MAX_TOTAL_INLINE_CHARS) -> str:
    """Build structured prompt context for attached files while staying within a safe token budget."""
    if not file_records:
        return ""
    budget = max_total_chars
    blocks: list[str] = []
    for idx, rec in enumerate(file_records, start=1):
        name = str(rec.get("name") or "dosya")
        fpath = str(rec.get("path") or "")
        size_label = str(rec.get("size_label") or "")
        per_file_cap = max(2000, min(MAX_EXTRACTED_CHARS, budget // max(1, len(file_records) - idx + 1)))
        info = extract_file_text(Path(fpath), max_chars=per_file_cap) if fpath and Path(fpath).is_file() else {"text": "", "note": "Dosya bulunamadı.", "truncated": False}
        header = f"[Ek Dosya {idx}: {name} | Boyut: {size_label} | Yol: {fpath}]"
        body = str(info.get("text") or "").strip()
        note = str(info.get("note") or "").strip()
        if body:
            budget = max(0, budget - len(body))
            trunc_note = "\n(Not: Dosya kısaltılarak eklendi; tamamını okumak için `read_file` veya `search_files` kullanabilirsin.)" if info.get("truncated") else ""
            blocks.append(f"{header}\n```\n{body}\n```{trunc_note}")
        elif note:
            blocks.append(f"{header}\n({note})")
        else:
            blocks.append(f"{header}\n(Metin içeriği boş; gerekirse dosya yolu üzerinden araçlarla incele.)")
    return "\n\n".join(blocks)
