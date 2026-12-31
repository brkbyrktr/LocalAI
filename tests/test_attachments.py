from __future__ import annotations

import zipfile
from pathlib import Path

from core import attachments as att


def test_sanitize_and_classify():
    assert att.sanitize_filename("../../evil:file?.pdf") == "evil_file_.pdf"
    assert att.classify_extension("report.PDF") == (".pdf", "pdf")
    assert att.classify_extension("main.py") == (".py", "code")
    assert att.classify_extension("data.xlsx") == (".xlsx", "sheet")
    assert att.classify_extension("notes.docx") == (".docx", "doc")
    assert att.classify_extension("deck.pptx") == (".pptx", "slides")
    assert att.classify_extension("bundle.zip") == (".zip", "archive")


def test_text_office_zip_and_binary_extraction(tmp_path: Path):
    # Turkish cp1254 text file
    txt_fp = tmp_path / "not.txt"
    txt_fp.write_bytes("Merhaba dünya — şğıöü".encode("cp1254"))
    res_txt = att.extract_file_text(txt_fp)
    assert "Merhaba dünya" in res_txt["text"] and "şğıöü" in res_txt["text"]

    # Minimal DOCX
    docx_fp = tmp_path / "doc.docx"
    with zipfile.ZipFile(docx_fp, "w") as zf:
        zf.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>Sozlesme ozeti</w:t></w:r></w:p></w:body></w:document>',
        )
    assert "Sozlesme ozeti" in att.extract_file_text(docx_fp)["text"]

    # Minimal XLSX
    xlsx_fp = tmp_path / "tablo.xlsx"
    with zipfile.ZipFile(xlsx_fp, "w") as zf:
        zf.writestr(
            "xl/sharedStrings.xml",
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<si><t>Urun</t></si><si><t>Fiyat</t></si></sst>',
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetData><row><c t="s"><v>0</v></c><c t="s"><v>1</v></c></row></sheetData></worksheet>',
        )
    assert "Urun | Fiyat" in att.extract_file_text(xlsx_fp)["text"]

    # Minimal PPTX
    pptx_fp = tmp_path / "sunum.pptx"
    with zipfile.ZipFile(pptx_fp, "w") as zf:
        zf.writestr(
            "ppt/slides/slide1.xml",
            '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Slayt Baslik</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>',
        )
    assert "Slayt Baslik" in att.extract_file_text(pptx_fp)["text"]

    # ZIP listing
    z_fp = tmp_path / "arsiv.zip"
    with zipfile.ZipFile(z_fp, "w") as zf:
        zf.writestr("src/app.py", "print(1)")
    assert "src/app.py" in att.extract_file_text(z_fp)["text"]

    # Binary fallback
    bin_fp = tmp_path / "raw.bin"
    bin_fp.write_bytes(b"\x00\x01\x02\xff\x00binary")
    res_bin = att.extract_file_text(bin_fp)
    assert res_bin["text"] == "" and "binary" in res_bin["note"].lower()

    # Budgeted context blocks
    blocks = att.build_file_context_blocks(
        [{"name": "not.txt", "path": str(txt_fp), "size_label": "25 B"}]
    )
    assert "[Ek Dosya 1: not.txt" in blocks and "Merhaba" in blocks


def test_truncation_note(tmp_path: Path):
    big_fp = tmp_path / "big.log"
    big_fp.write_text("A" * 5000 + "ENDMARKER", encoding="utf-8")
    res = att.extract_file_text(big_fp, max_chars=800)
    assert res["truncated"] is True and "kısaltıldı" in res["text"] and "ENDMARKER" in res["text"]
