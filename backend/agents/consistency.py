"""Consistency Agent.

Deterministic Python checks (always run, no key needed):
- formatting outliers grouped by paragraph style (font family/size,
  alignment, spacing, numbering from DOCX metadata)
- repeated words
- labelled values that disagree inside one document
- cross-document amount/date/time/percentage/age/quantity/identifier
  discrepancies over semantically aligned paragraphs (embeddings if
  installed, else labelled heading+anchor fallback; never positional)
  and missing/additional information
Groq semantic contradiction check is added for multi-document runs
when a key is configured, over the same aligned pairs. Neither
version is ever assumed correct.
"""
import logging
import re
import uuid
from collections import Counter, defaultdict

from agents import verification as verification_agent
from services import alignment as alignment_service
from services import llm as llm_service
from utils.text_utils import extract_values, values_by_kind

logger = logging.getLogger("bhashaguard.consistency")


def _doc_language(document):
    """Effective language (per-file choice) with detected fallback."""
    return (document.get("language")
            or document.get("detected_language", "en"))

_KIND_LABEL = {
    "amount": "Amount", "date": "Date", "time": "Time",
    "percentage": "Percentage", "age_limit": "Age limit",
    "quantity": "Quantity", "identifier": "Identifier",
}
_SEVERITY = {"amount": "critical", "date": "high", "time": "high",
             "percentage": "high", "age_limit": "critical",
             "quantity": "high", "identifier": "high"}


def _finding(document_index, para, original, suggested, error_type,
             explanation, language, severity, start, end, meta=None):
    finding = {
        "error_id": f"con-{uuid.uuid4().hex[:10]}",
        "document_index": document_index,
        "paragraph_id": para["paragraph_id"],
        "original_text": original,
        "suggested_text": suggested,
        "error_type": error_type,
        "explanation": explanation,
        "language": language,
        "severity": severity,
        "start_offset": start,
        "end_offset": end,
        "source_agent": "consistency",
        "verification_status": "NOT_VERIFIED",
        "verification_reason": "",
        "user_status": "pending",
        "source_location": para.get("source_location"),
        "protected_information":
            verification_agent.protected_information(para["text"]),
        "manual_resolution": None,
    }
    if meta:
        finding["_meta"] = meta
    return finding


# --- formatting ---------------------------------------------------------

def _formatting_findings(documents):
    findings = []
    for index, document in enumerate(documents):
        groups = defaultdict(list)
        for para in document["paragraphs"]:
            if para.get("meta"):
                groups[para.get("style", "Normal")].append(para)
        for style, paras in groups.items():
            if len(paras) < 3:
                continue
            # Body paragraphs (not bold/italic) exclude titles/footers,
            # whose different size/font is intentional, not an error.
            body = [p for p in paras
                    if not p["meta"].get("bold")
                    and not p["meta"].get("italic")]
            scope = body if len(body) >= 4 else paras
            # Font size: flag clear outliers from the median body size.
            sizes = sorted(p["meta"]["font_size"] for p in scope
                           if p["meta"].get("font_size"))
            if len(sizes) >= 4:
                median = sizes[len(sizes) // 2] if len(sizes) % 2 else \
                    (sizes[len(sizes) // 2 - 1] + sizes[len(sizes) // 2]) / 2
                for para in scope:
                    size = para["meta"].get("font_size")
                    if size and abs(size - median) >= 2:
                        text = para["text"]
                        findings.append(_finding(
                            index, para, text[:80], text[:80], "formatting",
                            f"Inconsistent font size for style '{style}': "
                            f"this paragraph uses {size}pt while the "
                            f"typical '{style}' body size is {median}pt.",
                            _doc_language(document), "low",
                            0, min(len(text), 80),
                            meta={"format_attr": "font_size",
                                  "format_value": median}))
            for attr, label in (("font_name", "font family"),
                                ("alignment", "alignment"),
                                ("line_spacing", "line spacing"),
                                ("numbering", "numbering")):
                check_scope = paras if attr == "alignment" else scope
                values = [p["meta"].get(attr) for p in check_scope
                          if p["meta"].get(attr) is not None]
                if len(values) < 3:
                    continue
                majority, count = Counter(values).most_common(1)[0]
                if count < len(values) * 0.6:
                    continue  # no clear house style; do not flag noise
                for para in check_scope:
                    value = para["meta"].get(attr)
                    if value is None or value == majority:
                        continue
                    text = para["text"]
                    findings.append(_finding(
                        index, para, text[:80], text[:80], "formatting",
                        f"Inconsistent {label} for style '{style}': this "
                        f"paragraph uses {value!r} while most '{style}' "
                        f"paragraphs use {majority!r}.",
                        _doc_language(document), "low",
                        0, min(len(text), 80),
                        meta={"format_attr": attr, "format_value": majority}))
    return findings


# --- repeated words -----------------------------------------------------

# Include Devanagari/Bengali/Telugu blocks so combining marks stay inside the
# token (otherwise e.g. Bengali জন্য যোগ্য false-matches a repeated য).
_TOKEN = r"[\w\u0900-\u097F\u0980-\u09FF\u0C00-\u0C7F]"
_REPEATED = re.compile(
    rf"(?<!{_TOKEN})({_TOKEN}+)(\s+)\1(?!{_TOKEN})",
    re.IGNORECASE | re.UNICODE)


def _repeated_word_findings(documents):
    findings = []
    for index, document in enumerate(documents):
        for para in document["paragraphs"]:
            for match in _REPEATED.finditer(para["text"]):
                findings.append(_finding(
                    index, para, match.group(0), match.group(1),
                    "repeated_word",
                    f"The word '{match.group(1)}' is repeated.",
                    _doc_language(document), "medium",
                    match.start(), match.end()))
    return findings


# --- within-document labelled values ------------------------------------

def _label_before(text, start):
    words = re.findall(
        r"[\w\u0900-\u097F\u0980-\u09FF\u0C00-\u0C7F]+", text[:start])
    return " ".join(words[-3:]).lower()


def _within_document_findings(documents):
    findings = []
    for index, document in enumerate(documents):
        seen = {}
        for para in document["paragraphs"]:
            for value in extract_values(para["text"]):
                if value["kind"] not in ("amount", "date", "percentage",
                                         "age_limit"):
                    continue
                label = _label_before(para["text"], value["start"])
                if len(label.split()) < 2:
                    continue
                key = (value["kind"], label)
                if key in seen and seen[key][0] != value["normalized"]:
                    prev_para, prev_raw = seen[key][1], seen[key][2]
                    findings.append(_finding(
                        index, para, value["raw"], value["raw"],
                        "numerical_consistency",
                        f"{_KIND_LABEL[value['kind']]} inconsistency: "
                        f"'{label}' is stated as {prev_raw} in paragraph "
                        f"{prev_para} but as {value['raw']} here. A human "
                        "must confirm the correct value.",
                        _doc_language(document),
                        _SEVERITY[value["kind"]],
                        value["start"], value["end"]))
                else:
                    seen.setdefault(key, (value["normalized"],
                                          para["paragraph_id"],
                                          value["raw"]))
    return findings


# --- cross-document discrepancies ---------------------------------------

def _passage(para_text, value):
    start = max(0, value["start"] - 60)
    end = min(len(para_text), value["end"] + 60)
    return para_text[start:end].strip()


def _discrepancy(kind, explanation, values):
    return {
        "discrepancy_id": f"disc-{uuid.uuid4().hex[:10]}",
        "kind": kind,
        "severity": _SEVERITY.get(kind, "high"),
        "explanation": explanation,
        "values": values,
    }


def _para_by_id(document, paragraph_id):
    return next((p for p in document["paragraphs"]
                 if p["paragraph_id"] == paragraph_id), None)


def _cross_document(documents, alignment):
    """Value discrepancies over aligned paragraph groups.

    Groups are built from the alignment (the reference document is
    only the pairing anchor; no version and no majority is assumed
    correct). Uncertain pairs
    are confirmed by Groq when available, otherwise they become
    manual-review discrepancies and are excluded from value
    comparison. Unmatched paragraphs are missing/additional
    information, reported once each -- an inserted paragraph does
    not cascade into false value discrepancies.
    """
    discrepancies = []
    if len(documents) < 2:
        return discrepancies
    ref = alignment.get("reference_document_index", 0)
    if not isinstance(ref, int) or not 0 <= ref < len(documents):
        ref = 0
    uncertain = [pair for pair in alignment["pairs"]
                 if pair["status"] == "uncertain"]
    confirmed = {}
    if uncertain:
        confirmed = alignment_service.groq_confirm_uncertain(
            uncertain, documents) or {}
    # Groups: reference paragraph_id -> {document_index: paragraph}
    groups = {}
    for pair in alignment["pairs"]:
        key = (pair["document_index"], pair["reference_paragraph_id"],
               pair["paragraph_id"])
        if pair["status"] == "uncertain":
            if key in confirmed and confirmed[key]:
                pair["status"] = "matched"
                pair["confirmed_by"] = "groq"
            elif key in confirmed:
                pair["status"] = "unmatched"
                alignment["unmatched"].append({
                    "document_index": pair["document_index"],
                    "other_document_index": ref,
                    "paragraph_id": pair["paragraph_id"],
                    "kind": "additional_in_other",
                    "text": pair["text"]})
                alignment["unmatched"].append({
                    "document_index": ref,
                    "other_document_index": pair["document_index"],
                    "paragraph_id": pair["reference_paragraph_id"],
                    "kind": "missing_in_other",
                    "text": pair["reference_text"]})
                continue
            else:
                discrepancies.append(_discrepancy(
                    "missing_information",
                    "Uncertain paragraph alignment needs manual "
                    "review: a paragraph in "
                    f"{documents[ref]['filename']} may or may not "
                    "correspond to a paragraph in "
                    f"{documents[pair['document_index']]['filename']} "
                    f"(similarity {pair['similarity']}). Values were "
                    "not compared for this pair. Neither version is "
                    "assumed correct.",
                    [{"document_index": ref,
                      "filename": documents[ref]["filename"],
                      "language": _doc_language(documents[ref]),
                      "value": pair["reference_text"][:120],
                      "passage": pair["reference_text"],
                      "paragraph_id": pair["reference_paragraph_id"]},
                     {"document_index": pair["document_index"],
                      "filename": documents[
                          pair["document_index"]]["filename"],
                      "language": documents[pair["document_index"]].get(
                          "detected_language", "en"),
                      "value": pair["text"][:120],
                      "passage": pair["text"],
                      "paragraph_id": pair["paragraph_id"]}]))
                continue
        group = groups.setdefault(pair["reference_paragraph_id"], {})
        group[ref] = _para_by_id(documents[ref],
                                 pair["reference_paragraph_id"])
        group[pair["document_index"]] = _para_by_id(
            documents[pair["document_index"]], pair["paragraph_id"])

    seen_signatures = set()
    for reference_id, group in sorted(groups.items()):
        per_doc = [(index, documents[index], para,
                    values_by_kind(para["text"]))
                   for index, para in sorted(group.items())
                   if para is not None]
        if len(per_doc) < 2:
            continue
        kinds = set()
        for _, _, _, by_kind in per_doc:
            kinds.update(by_kind)
        for kind in sorted(kinds):
            entries, normalized_sets, present = [], [], []
            for index, document, para, by_kind in per_doc:
                values = by_kind.get(kind, [])
                normalized_sets.append(
                    tuple(sorted(v["normalized"] for v in values)))
                present.append(index)
                for value in values:
                    entries.append({
                        "document_index": index,
                        "filename": document["filename"],
                        "language": _doc_language(document),
                        "value": value["raw"],
                        "passage": _passage(para["text"], value),
                        "paragraph_id": para["paragraph_id"],
                    })
            if len(set(normalized_sets)) <= 1:
                continue
            signature = (kind, tuple(normalized_sets),
                         tuple(present))
            if signature in seen_signatures:
                continue
            seen_signatures.add(signature)
            stated = "; ".join(
                f"{documents[i]['filename']}: "
                f"{', '.join(s) if s else '(none)'}"
                for i, s in zip(present, normalized_sets))
            discrepancies.append(_discrepancy(
                kind,
                f"{_KIND_LABEL[kind]} mismatch in aligned paragraph "
                f"(reference paragraph {reference_id}): {stated}. "
                "No version -- including the chosen reference and "
                "any majority -- is assumed correct; a human must "
                "confirm which value is right.",
                entries))
    # Missing / additional paragraphs (once each).
    reported = set()
    for entry in alignment["unmatched"]:
        key = (entry["document_index"], entry["other_document_index"],
               entry["paragraph_id"], entry["kind"])
        if key in reported:
            continue
        reported.add(key)
        document = documents[entry["document_index"]]
        other = documents[entry["other_document_index"]]
        if entry["kind"] == "missing_in_other":
            explanation = (
                f"Paragraph present in {document['filename']} has no "
                f"matched counterpart in {other['filename']}; "
                "information may be missing from that version. "
                "Neither version is assumed correct; a human must "
                "confirm.")
        else:
            explanation = (
                f"Additional paragraph in {document['filename']} has "
                f"no matched counterpart in {other['filename']}; a "
                "human must confirm whether it belongs there. "
                "Neither version is assumed correct.")
        discrepancies.append(_discrepancy(
            "missing_information", explanation,
            [{"document_index": entry["document_index"],
              "filename": document["filename"],
              "language": _doc_language(document),
              "value": entry["text"][:120],
              "passage": entry["text"],
              "paragraph_id": entry["paragraph_id"]}]))
    return discrepancies


def _semantic_contradictions(documents, alignment):
    """Groq check on aligned matched pairs; [] without a key."""
    llm = llm_service.get_llm()
    if llm is None or len(documents) < 2:
        return [], False
    ref = alignment.get("reference_document_index", 0)
    if not isinstance(ref, int) or not 0 <= ref < len(documents):
        ref = 0
    groups = {}
    for pair in alignment["pairs"]:
        if pair["status"] != "matched":
            continue
        group = groups.setdefault(pair["reference_paragraph_id"], {})
        group[ref] = _para_by_id(documents[ref],
                                 pair["reference_paragraph_id"])
        group[pair["document_index"]] = _para_by_id(
            documents[pair["document_index"]], pair["paragraph_id"])
    pairs = [(ref_id, group) for ref_id, group in sorted(groups.items())
             if len(group) >= 2][:20]
    if not pairs:
        return [], True
    lines = [llm_service.UNTRUSTED_DATA_GUARD, "",
             "Below are aligned paragraphs from different language "
             "versions of the same document. Report only clear "
             "semantic contradictions (different eligibility, "
             "obligations, conditions or facts). Ignore translation "
             "style. Do not assume any version (including the first "
             "or a majority) is correct. Return JSON only: "
             "{\"contradictions\": "
             "[{\"reference_paragraph_id\": int, \"explanation\": "
             "str, \"severity\": \"low|medium|high|critical\"}]}.",
             "<document_data>"]
    for ref_id, group in pairs:
        lines.append(f"[reference_paragraph_id={ref_id}]")
        for index, para in sorted(group.items()):
            lines.append(
                f"version {index} ({documents[index]['filename']}): "
                f"{para['text']}")
    lines.append("</document_data>")
    try:
        raw = llm_service.invoke_json(
            llm,
            "You compare multilingual versions of official documents "
            "for contradictions. Be precise and conservative.",
            "\n".join(lines))
    except Exception as exc:
        logger.warning("Semantic check degraded: %s", exc)
        return [], False
    entries = raw.get("contradictions") if isinstance(raw, dict) else raw
    discrepancies = []
    valid_ids = {ref_id for ref_id, _ in pairs}
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        ref_id = entry.get("reference_paragraph_id")
        if ref_id not in valid_ids:
            continue
        group = groups[ref_id]
        discrepancies.append(_discrepancy(
            "contradiction",
            entry.get("explanation", "Possible contradiction between "
                                     "language versions."),
            [{"document_index": index,
              "filename": documents[index]["filename"],
              "language": _doc_language(documents[index]),
              "value": para["text"][:120],
              "passage": para["text"][:240],
              "paragraph_id": para["paragraph_id"]}
             for index, para in sorted(group.items())]))
        if entry.get("severity") in ("low", "medium", "high",
                                     "critical"):
            discrepancies[-1]["severity"] = entry["severity"]
    return discrepancies, True


def run_consistency(documents, alignment_out=None,
                    reference_index=-1):
    """Return (findings, discrepancies, message).

    reference_index is the user's chosen comparison reference (-1 =
    none); it only anchors alignment/grouping for display and is
    never assumed to be the correct version."""
    findings = []
    findings.extend(_formatting_findings(documents))
    findings.extend(_repeated_word_findings(documents))
    findings.extend(_within_document_findings(documents))
    alignment = alignment_service.align_documents(
        documents, reference_index=reference_index)
    discrepancies = _cross_document(documents, alignment)
    if alignment_out is not None:
        alignment_out.update(alignment)

    semantic_note = ""
    if len(documents) >= 2:
        semantic, ai_used = _semantic_contradictions(documents, alignment)
        discrepancies.extend(semantic)
        if not llm_service.ai_available():
            semantic_note = (" Cross-language semantic check skipped "
                             "(no GROQ_API_KEY); deterministic value "
                             "comparison still ran.")
        elif not ai_used:
            semantic_note = (" Cross-language semantic check unavailable; "
                             "deterministic value comparison still ran.")

    # Mirror each discrepancy as a review finding (no text change is
    # suggested: neither value is assumed correct).
    for disc in discrepancies:
        if not disc["values"]:
            continue
        first = disc["values"][0]
        document = documents[first["document_index"]]
        para = next((p for p in document["paragraphs"]
                     if p["paragraph_id"] == first["paragraph_id"]), None)
        if para is None:
            continue
        needle = first["value"]
        start = para["text"].find(needle)
        if start == -1:
            start, needle = 0, para["text"][:80]
        findings.append(_finding(
            first["document_index"], para, needle, needle,
            "cross_language" if len(documents) >= 2
            else "numerical_consistency",
            disc["explanation"],
            _doc_language(document),
            disc["severity"], start, start + len(needle)))
    message = (f"Consistency check complete: {len(findings)} finding(s), "
               f"{len(discrepancies)} discrepancy(ies)." + semantic_note)
    return findings, discrepancies, message
