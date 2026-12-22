"""Exports: corrected DOCX, Markdown report / history / discrepancy.

Export safety: a correction is applied ONLY when the user accepted it
AND it is verification-APPROVED or was manually resolved (accept)
through the resolve endpoint. REJECTED and unresolved
HUMAN_REVIEW_REQUIRED corrections are never applied.

For a single DOCX input the original file is edited as a copy
(styles, alignment, headers/footers and images preserved; the stored
original is never touched). Corrections are applied at their exact
source_location -- body paragraph, or table/row/cell/cell-paragraph
-- so repeated identical text elsewhere is untouched. Overlapping
corrections: the first (by offset) is applied, the rest are skipped
and reported in the export log.
"""
import io
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

from services import alignment as alignment_service

logger = logging.getLogger("bhashaguard.export")


def compute_stats(document, findings):
    files = document.get("files") or []
    return {
        "total_words": sum(f.get("word_count", 0) for f in files),
        "total_paragraphs": sum(f.get("paragraph_count", 0)
                                for f in files),
        "detected_languages": sorted({
            code for f in files
            for code in (f.get("detected_languages")
                         or [f.get("detected_language", "en")])}),
        "languages": sorted({
            f.get("language") or f.get("detected_language", "en")
            for f in files}),
        "total_findings": len(findings),
        "spelling_errors": sum(1 for f in findings
                               if f["error_type"] == "spelling"),
        "grammar_errors": sum(1 for f in findings
                              if f["error_type"] in
                              ("grammar", "sentence_structure",
                               "punctuation", "repeated_word")),
        "formatting_issues": sum(1 for f in findings
                                 if f["error_type"] == "formatting"),
        "cross_language_discrepancies": len(
            document.get("discrepancies") or []),
        "unsafe_corrections_blocked": sum(
            1 for f in findings
            if f["verification_status"] == "REJECTED"),
        "accepted_corrections": sum(1 for f in findings
                                    if f["user_status"] == "accepted"),
        "pending_corrections": sum(1 for f in findings
                                   if f["user_status"] == "pending"),
        "rejected_corrections": sum(1 for f in findings
                                    if f["user_status"] == "rejected"),
        "processing_time_ms": document.get("processing_time_ms"),
    }


def is_exportable(finding) -> bool:
    """User-accepted AND (APPROVED or manually resolved accept)."""
    if finding.get("user_status") != "accepted":
        return False
    if finding.get("verification_status") == "APPROVED":
        return True
    resolution = finding.get("manual_resolution") or {}
    return (finding.get("verification_status")
            == "HUMAN_REVIEW_REQUIRED"
            and resolution.get("decision") == "accept")


def _exportable(findings, document_index=None):
    return [f for f in findings
            if is_exportable(f)
            and (document_index is None
                 or f["document_index"] == document_index)]


def plan_corrections(findings):
    """Split exportable findings into (applied, skipped).

    Text corrections that overlap an earlier correction in the same
    paragraph are skipped and reported; formatting corrections do
    not conflict with text spans.
    """
    applied, skipped = [], []
    occupied = {}
    ordered = sorted(
        _exportable(findings),
        key=lambda f: (f["document_index"], f["paragraph_id"],
                       f["start_offset"], f["end_offset"]))
    for finding in ordered:
        if finding["error_type"] == "formatting" or \
                finding["original_text"] == finding["suggested_text"]:
            applied.append(finding)
            continue
        key = (finding["document_index"], finding["paragraph_id"])
        start, end = finding["start_offset"], finding["end_offset"]
        conflict = next(
            (other for other in occupied.get(key, [])
             if start < other[1] and end > other[0]), None)
        if conflict:
            skipped.append({
                "error_id": finding["error_id"],
                "reason": "Overlaps correction "
                          f"{conflict[2]} in the same paragraph; "
                          "skipped to avoid corrupting the text.",
            })
            continue
        occupied.setdefault(key, []).append(
            (start, end, finding["error_id"]))
        applied.append(finding)
    return applied, skipped


def export_log(document, findings):
    applied, skipped = plan_corrections(findings)
    blocked = [{
        "error_id": f["error_id"],
        "reason": f"Not exportable: verification "
                  f"{f['verification_status']}, user "
                  f"{f['user_status']}"
                  + (", manually resolved "
                     f"{f['manual_resolution'].get('decision')}"
                     if f.get("manual_resolution") else "") + ".",
    } for f in findings
        if f["user_status"] == "accepted" and not is_exportable(f)]
    return {"applied": [f["error_id"] for f in applied],
            "skipped": skipped + blocked}


def _apply_to_paragraph_text(text, corrections):
    """Apply corrections to plain text at exact offsets. If offsets
    do not match and the original text occurs more than once, the
    correction is skipped rather than applied to the wrong instance."""
    for finding in sorted(corrections, key=lambda f: -f["start_offset"]):
        start, end = finding["start_offset"], finding["end_offset"]
        if text[start:end] == finding["original_text"]:
            text = text[:start] + finding["suggested_text"] + text[end:]
        elif text.count(finding["original_text"]) == 1:
            text = text.replace(finding["original_text"],
                                finding["suggested_text"], 1)
        else:
            logger.warning(
                "Export: skipping %s, original text not found at "
                "recorded offset and not unique in paragraph",
                finding["error_id"])
    return text


def _replace_span_in_runs(para, start, end, replacement):
    """Replace para.text[start:end] across runs, preserving the
    formatting of the first affected run; other affected runs keep
    only their text outside the span."""
    runs = para.runs
    if not runs:
        para.add_run(replacement)
        return
    offsets, pos = [], 0
    for run in runs:
        offsets.append((pos, pos + len(run.text)))
        pos += len(run.text)
    for run, (run_start, run_end) in zip(runs, offsets):
        if run_end <= start or run_start >= end:
            continue
        prefix = run.text[:max(0, start - run_start)] \
            if run_start < start else ""
        suffix = run.text[end - run_start:] if run_end > end else ""
        if run_start <= start < run_end or \
                (start == run_start == run_end):
            # First affected run carries the replacement (and keeps
            # its own formatting).
            run.text = prefix + replacement + suffix
        else:
            run.text = prefix + suffix


def _apply_formatting(para, finding):
    meta = finding.get("_meta") or {}
    attr, value = meta.get("format_attr"), meta.get("format_value")
    if attr == "font_name" and value:
        for run in para.runs:
            run.font.name = value
    elif attr == "font_size" and value:
        for run in para.runs:
            run.font.size = Pt(value)
    elif attr == "alignment" and value:
        mapping = {"LEFT (0)": WD_ALIGN_PARAGRAPH.LEFT,
                   "CENTER (1)": WD_ALIGN_PARAGRAPH.CENTER,
                   "RIGHT (2)": WD_ALIGN_PARAGRAPH.RIGHT,
                   "JUSTIFY (3)": WD_ALIGN_PARAGRAPH.JUSTIFY}
        if value in mapping:
            para.alignment = mapping[value]


def _apply_to_docx_paragraph(para, corrections):
    """Apply corrections (descending offset) to one DOCX paragraph."""
    for finding in sorted(corrections,
                          key=lambda f: -f["start_offset"]):
        if finding["error_type"] == "formatting":
            _apply_formatting(para, finding)
            continue
        if finding["original_text"] == finding["suggested_text"]:
            continue
        text = para.text
        start, end = finding["start_offset"], finding["end_offset"]
        if text[start:end] != finding["original_text"]:
            if text.count(finding["original_text"]) == 1:
                start = text.find(finding["original_text"])
                end = start + len(finding["original_text"])
            else:
                logger.warning(
                    "Export: skipping %s, original text not found at "
                    "recorded offset and not unique in paragraph",
                    finding["error_id"])
                continue
        _replace_span_in_runs(para, start, end,
                              finding["suggested_text"])


def _locate_docx_paragraph(doc, record, finding):
    """Exact paragraph object for a finding, via source_location."""
    location = finding.get("source_location") or {}
    if location.get("kind") == "table_cell":
        try:
            table = doc.tables[location["table_index"]]
            cell = table.rows[location["row_index"]] \
                .cells[location["cell_index"]]
            return cell.paragraphs[location["cell_paragraph_index"]]
        except (IndexError, KeyError, TypeError):
            return None
    # Body paragraph: map extracted paragraph_id -> doc.paragraphs
    # index recorded at extraction time.
    for para in record.get("paragraphs") or []:
        if para["paragraph_id"] == finding["paragraph_id"]:
            index = (para.get("meta") or {}).get("docx_paragraph_index")
            if index is not None and index < len(doc.paragraphs):
                return doc.paragraphs[index]
            break
    # Fallback for records extracted before locations existed.
    paragraphs = [p for p in doc.paragraphs if p.text.strip()]
    pid = finding["paragraph_id"]
    return paragraphs[pid] if pid < len(paragraphs) else None


def build_corrected_docx_with_log(document, findings):
    """Return (docx_bytes, export_log)."""
    files = document.get("files") or []
    applied, skipped = plan_corrections(findings)
    log = export_log(document, findings)
    single_docx = (len(files) == 1
                   and files[0]["filename"].lower().endswith(".docx")
                   and Path(files[0]["stored_path"]).exists())
    if single_docx:
        # Edit a copy of the original: styles, alignment,
        # headers/footers and images are preserved; the stored
        # upload is never modified.
        doc = Document(files[0]["stored_path"])
        by_paragraph = {}
        for finding in applied:
            if finding["document_index"] != 0:
                continue
            para = _locate_docx_paragraph(doc, files[0], finding)
            if para is None:
                log["skipped"].append({
                    "error_id": finding["error_id"],
                    "reason": "Source location not found in the "
                              "original DOCX; skipped."})
                if finding["error_id"] in log["applied"]:
                    log["applied"].remove(finding["error_id"])
                continue
            by_paragraph.setdefault(para._p, (para, []))[1] \
                .append(finding)
        # Keying by the paragraph element dedupes merged cells: a correction targeting a
        # merged cell is applied exactly once.
        for para, corrections in by_paragraph.values():
            _apply_to_docx_paragraph(para, corrections)
    else:
        # PDF/TXT input or comparison mode: generate a fresh DOCX
        # from extracted paragraphs (original layout cannot be
        # preserved). Table-cell paragraphs keep their text; PDF
        # paragraphs keep page order.
        doc = Document()
        for index, record in enumerate(files):
            if len(files) > 1:
                doc.add_heading(record["filename"], level=1)
            by_para = {}
            for finding in applied:
                if finding["document_index"] == index:
                    by_para.setdefault(finding["paragraph_id"],
                                       []).append(finding)
            for para in record.get("paragraphs") or []:
                text = _apply_to_paragraph_text(
                    para["text"], by_para.get(para["paragraph_id"], []))
                style = para.get("style") or "Normal"
                if style == "Table Cell":
                    style = "Normal"
                try:
                    doc.add_paragraph(text, style=style)
                except KeyError:
                    doc.add_paragraph(text)
    buffer = io.BytesIO()
    doc.save(buffer)
    if log["skipped"]:
        logger.info("Export log skipped: %s", log["skipped"])
    return buffer.getvalue(), log


def build_corrected_docx(document, findings) -> bytes:
    content, _log = build_corrected_docx_with_log(document, findings)
    return content


def _stats_lines(stats):
    return [f"- {key}: {value}" for key, value in stats.items()]


def build_report_md(document, findings) -> str:
    stats = compute_stats(document, findings)
    lines = ["# BhashaGuard AI — Analysis Report", "",
             f"Generated: {datetime.now(timezone.utc).isoformat()}",
             f"Mode: {document['mode']}",
             f"AI available: {document.get('ai_available', False)}",
             f"AI note: {document.get('ai_message', '')}", "",
             "## Files"]
    for record in document.get("files") or []:
        lines.append(
            f"- {record['filename']} "
            f"(language: {record.get('language') or record.get('detected_language', 'en')}, "
            f"detected: {record.get('detected_language', 'en')}, "
            f"{record.get('paragraph_count', 0)} paragraphs, "
            f"{record.get('word_count', 0)} words)")
    lines += ["", "## Statistics"] + _stats_lines(stats)
    alignment = document.get("alignment") or {}
    if alignment:
        lines += ["", "## Paragraph alignment",
                  f"- Method: {alignment.get('method', '')}",
                  f"- Matched/uncertain pairs: "
                  f"{len(alignment.get('pairs') or [])}",
                  f"- Unmatched paragraphs: "
                  f"{len(alignment.get('unmatched') or [])}"]
    lines += ["", "## Findings"]
    for f in findings:
        location = (f.get("source_location") or {}).get("label", "")
        lines.append(
            f"- [{f['error_type']}/{f['severity']}] "
            f"doc {f['document_index']} paragraph {f['paragraph_id']}"
            + (f" ({location})" if location else "")
            + f": {f['original_text']!r} -> {f['suggested_text']!r} "
            f"(verification: {f['verification_status']}, "
            f"user: {f['user_status']}) — {f['explanation']}")
        if f.get("verification_reason"):
            lines.append(f"  - Verification: {f['verification_reason']}")
        if f.get("protected_information"):
            lines.append("  - Protected information: "
                         + "; ".join(f["protected_information"]))
        if f.get("manual_resolution"):
            resolution = f["manual_resolution"]
            lines.append(
                f"  - Manual resolution: {resolution.get('decision')}"
                f" at {resolution.get('resolved_at', '')}"
                + (f" — {resolution['note']}"
                   if resolution.get("note") else ""))
    lines += ["", "## Export log"]
    log = export_log(document, findings)
    lines.append(f"- Applied corrections: {len(log['applied'])}")
    for entry in log["skipped"]:
        lines.append(f"- Skipped {entry['error_id']}: {entry['reason']}")
    lines += ["", "## Cross-language discrepancies"]
    lines.append(build_discrepancy_md(document, header=False))
    lines += ["", "## Meaning protection"]
    for item in document.get("meaning_protection") or []:
        lines.append(f"- {item['error_id']}: {item['decision']} — "
                     f"{item['reason']}")
        if item.get("manual_resolution"):
            resolution = item["manual_resolution"]
            lines.append(
                f"  - Manual resolution: {resolution.get('decision')}"
                + (f" — {resolution['note']}"
                   if resolution.get("note") else ""))
    lines += ["", "Note: for PDF/TXT inputs the corrected DOCX is "
              "generated fresh; original layout is not preserved. For "
              "DOCX input a copy of the original is edited, so "
              "styles, headers/footers and images are preserved and "
              "the uploaded file is untouched."]
    return "\n".join(lines) + "\n"


def _reference_note(document) -> str:
    files = document.get("files") or []
    reference = document.get("reference_index", -1)
    if isinstance(reference, int) and 0 <= reference < len(files):
        return (f"Reference document: {files[reference]['filename']} "
                f"(index {reference}), chosen by the user for "
                "grouping/display only. The reference -- and any "
                "majority of versions -- is NOT assumed correct; a "
                "human must confirm which value is right in every "
                "discrepancy below.")
    return ("No reference document was chosen; sections are grouped "
            "around the first document for display only. No version "
            "-- and no majority -- is assumed correct; a human must "
            "confirm which value is right in every discrepancy below.")


def build_discrepancy_md(document, header=True) -> str:
    lines = ["# Cross-language Discrepancies", ""] if header else []
    files = document.get("files") or []
    if len(files) >= 2:
        lines.append(_reference_note(document))
        lines.append("")
    discrepancies = document.get("discrepancies") or []
    if not discrepancies:
        lines.append("No discrepancies found.")
    for disc in discrepancies:
        lines.append(f"## {disc['kind']} ({disc['severity']})")
        lines.append(disc["explanation"])
        for value in disc["values"]:
            lines.append(f"- {value['filename']} "
                         f"[{value['language']}] paragraph "
                         f"{value['paragraph_id']}: {value['value']} — "
                         f"\"{value['passage']}\"")
        lines.append("")
    if len(files) >= 2:
        comparison = alignment_service.build_comparison(
            files, document.get("alignment") or {},
            reference_index=document.get("reference_index", -1))
        lines.append("## Matched / missing / additional sections")
        lines.append(f"Alignment method: {comparison['method']}")
        lines.append("")
        if not comparison["matched_sections"]:
            lines.append("No aligned sections available yet.")
        for section in comparison["matched_sections"]:
            lines.append(
                f"### {section['section_id']} — {section['status']}"
                f" (similarity {section['similarity']}, "
                f"alignment: {section['alignment_status']})")
            if section["missing_document_indexes"]:
                lines.append(
                    "- No matched counterpart in document index(es): "
                    + ", ".join(str(i) for i in
                                section["missing_document_indexes"]))
            for entry in section["entries"]:
                lines.append(
                    f"- {entry['filename']} [{entry['language']}] "
                    f"paragraph {entry['paragraph_id']}: "
                    f"\"{entry['text']}\"")
            lines.append("")
    return "\n".join(lines) + "\n"


def build_history_md(document, findings) -> str:
    payload = {
        "document_id": document["document_id"],
        "mode": document["mode"],
        "reference_index": document.get("reference_index", -1),
        "comparison": alignment_service.build_comparison(
            document.get("files") or [],
            document.get("alignment") or {},
            reference_index=document.get("reference_index", -1)),
        "status": document["status"],
        "uploaded_at": document.get("created_at"),
        "files": [f["filename"] for f in document.get("files") or []],
        "alignment": document.get("alignment") or {},
        "stats": compute_stats(document, findings),
        "findings": [{k: v for k, v in f.items()
                      if not k.startswith("_")} for f in findings],
        "discrepancies": document.get("discrepancies") or [],
        "meaning_protection": document.get("meaning_protection") or [],
        "export_log": export_log(document, findings),
    }
    return "# BhashaGuard AI — History\n\n```json\n" + \
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n```\n"
