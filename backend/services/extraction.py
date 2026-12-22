"""Document extraction: DOCX (body + tables, in document order, with
stable source locations), PDF (page-wise), TXT.

Every paragraph carries:
  source_location: {kind: paragraph|table_cell|pdf_page, paragraph_id,
    table_index, row_index, cell_index, cell_paragraph_index,
    page_number, label}
  page_number: int for PDF paragraphs, else None
  meta: internal formatting/location details (not exposed verbatim)
"""
import re
import unicodedata
from pathlib import Path


def _clean(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip()


def _location(kind, paragraph_id, label, table_index=None,
              row_index=None, cell_index=None,
              cell_paragraph_index=None, page_number=None):
    return {
        "kind": kind,
        "paragraph_id": paragraph_id,
        "table_index": table_index,
        "row_index": row_index,
        "cell_index": cell_index,
        "cell_paragraph_index": cell_paragraph_index,
        "page_number": page_number,
        "label": label,
    }


def _paragraph(pid, text, style="Normal", meta=None, source_location=None,
               page_number=None):
    return {
        "paragraph_id": pid,
        "text": text,
        "style": style,
        "meta": meta or {},
        "source_location": source_location or _location(
            "paragraph", pid, f"Paragraph {pid + 1}"),
        "page_number": page_number,
    }


def _para_meta(para):
    font_name = font_size = None
    bold = italic = None
    best_len = -1
    for run in para.runs:
        if len(run.text) > best_len and run.text.strip():
            best_len = len(run.text)
            font_name = run.font.name
            font_size = run.font.size.pt if run.font.size else None
            bold, italic = run.bold, run.italic
    alignment = str(para.alignment) if para.alignment is not None else None
    numbering = False
    p_pr = para._p.find(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}pPr")
    if p_pr is not None and p_pr.find(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            "numPr") is not None:
        numbering = True
    return {
        "font_name": font_name,
        "font_size": font_size,
        "bold": bold,
        "italic": italic,
        "alignment": alignment,
        "line_spacing": para.paragraph_format.line_spacing,
        "space_after": (para.paragraph_format.space_after.pt
                        if para.paragraph_format.space_after else None),
        "numbering": numbering,
    }


def extract_docx(path: Path):
    """Body paragraphs and table-cell paragraphs in document order.

    Merged cells appear once (first grid position wins). Headers,
    footers and nested tables are preserved on export but are not
    extracted as reviewable paragraphs.
    """
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(str(path))
    paragraphs = []
    # doc.paragraphs index for every body paragraph (export mapping).
    body_index = {p._p: i for i, p in enumerate(doc.paragraphs)}
    table_index = -1
    seen_cells = set()
    for child in doc.element.body.iterchildren():
        if child.tag.endswith("}p"):
            para = Paragraph(child, doc)
            text = _clean(para.text)
            if not text:
                continue
            pid = len(paragraphs)
            meta = _para_meta(para)
            meta["docx_paragraph_index"] = body_index.get(child)
            paragraphs.append(_paragraph(
                pid, text,
                para.style.name if para.style else "Normal", meta,
                _location("paragraph", pid, f"Paragraph {pid + 1}")))
        elif child.tag.endswith("}tbl"):
            table_index += 1
            table = Table(child, doc)
            for row_index, row in enumerate(table.rows):
                for cell_index, cell in enumerate(row.cells):
                    if cell._tc in seen_cells:
                        continue  # merged cell: extract once only
                    seen_cells.add(cell._tc)
                    for cell_para_index, para in enumerate(
                            cell.paragraphs):
                        text = _clean(para.text)
                        if not text:
                            continue
                        pid = len(paragraphs)
                        meta = _para_meta(para)
                        meta.update({
                            "table_index": table_index,
                            "row_index": row_index,
                            "cell_index": cell_index,
                            "cell_paragraph_index": cell_para_index,
                        })
                        paragraphs.append(_paragraph(
                            pid, text, "Table Cell", meta,
                            _location(
                                "table_cell", pid,
                                f"Table {table_index + 1}, row "
                                f"{row_index + 1}, cell "
                                f"{cell_index + 1}",
                                table_index=table_index,
                                row_index=row_index,
                                cell_index=cell_index,
                                cell_paragraph_index=cell_para_index)))
    return paragraphs


def _split_paragraphs(text: str):
    blocks = re.split(r"\n\s*\n", text)
    paras = [_clean(b.replace("\n", " ")) for b in blocks]
    paras = [p for p in paras if p]
    if len(paras) <= 1:  # fall back to line splitting
        lines = [_clean(line) for line in text.splitlines()]
        lines = [line for line in lines if line]
        if len(lines) > len(paras):
            paras = lines
    return paras


def extract_pdf(path: Path):
    """Page-wise extraction; each paragraph knows its page number."""
    import fitz  # PyMuPDF

    paragraphs = []
    with fitz.open(str(path)) as doc:
        for page_number, page in enumerate(doc, start=1):
            # Text blocks are the paragraph unit; wrapped lines
            # inside a block are joined so words are not split.
            raw_blocks = [block for block in page.get_text("blocks")
                          if block[4].strip()]
            raw_blocks.sort(key=lambda b: (round(b[1]), b[0]))
            # Merge line-blocks separated by a small vertical gap
            # (wrapped lines) into paragraphs; larger gaps start a
            # new paragraph.
            merged = []
            for block in raw_blocks:
                text = _clean(" ".join(block[4].splitlines()))
                if merged and block[1] - merged[-1][1] < 6:
                    merged[-1][0] += " " + text
                    merged[-1][1] = block[3]
                else:
                    merged.append([text, block[3]])
            texts = [text for text, _ in merged if text]
            for text in texts:
                pid = len(paragraphs)
                paragraphs.append(_paragraph(
                    pid, text, "Normal",
                    {"page_number": page_number},
                    _location("pdf_page", pid, f"Page {page_number}",
                              page_number=page_number),
                    page_number=page_number))
    if not paragraphs:
        raise ValueError(
            "no extractable text found in this PDF; it may be a "
            "scanned/image PDF and OCR is not supported")
    return paragraphs


def extract_txt(path: Path):
    raw = path.read_bytes()
    text = ""
    for encoding in ("utf-8-sig", "utf-8", "utf-16", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    return [_paragraph(i, t)
            for i, t in enumerate(_split_paragraphs(text))]


def extract_text_content(text: str):
    return [_paragraph(i, t)
            for i, t in enumerate(_split_paragraphs(text))]


def extract_file(path: Path, filename: str):
    ext = Path(filename).suffix.lower()
    if ext == ".docx":
        paragraphs = extract_docx(path)
    elif ext == ".pdf":
        paragraphs = extract_pdf(path)
    elif ext == ".txt":
        paragraphs = extract_txt(path)
    else:
        raise ValueError(f"Unsupported file type: {ext}")
    if not paragraphs:
        raise ValueError(
            "no extractable text found in this document")
    full_text = "\n".join(p["text"] for p in paragraphs)
    return {
        "filename": filename,
        "paragraphs": paragraphs,
        "paragraph_count": len(paragraphs),
        "word_count": len(full_text.split()),
        "full_text": full_text,
    }
