"""Proofreading Agent: Groq structured-JSON corrections, validated with
Pydantic; offsets verified/corrected against the paragraph text and
unlocatable corrections dropped. Skipped (labelled) without an API key.
"""
import logging
import uuid

from pydantic import ValidationError

from agents import verification as verification_agent
import config
from schemas.models import Finding, ProofreadingItem
from services import language as language_service
from services import llm as llm_service

logger = logging.getLogger("bhashaguard.proofreading")

_ERROR_TYPES = {"spelling", "grammar", "punctuation", "sentence_structure",
                "repeated_word"}
_SEVERITIES = {"low", "medium", "high", "critical"}
_BATCH_CHAR_BUDGET = 3500
_BATCH_MAX_PARAGRAPHS = 10

_SYSTEM = (
    "You are a meticulous multilingual proofreader for official "
    "documents in English, Hindi, Bengali, Assamese and Telugu "
    "(తెలుగు). Find spelling, grammar, punctuation, "
    "sentence-structure and repeated-word errors. NEVER change "
    "numbers, dates, amounts, identifiers, names, negation words, or "
    "eligibility conditions. Suggested text must preserve the exact "
    "meaning and must stay in the SAME language and script as the "
    "original paragraph: never translate a correction into another "
    "language. Respond with JSON only, no commentary."
)

_TELUGU_GUIDANCE = (
    "This document is in Telugu (తెలుగు). Proofread the Telugu text "
    "itself: Telugu spelling (including వత్తులు, దీర్ఘాలు and "
    "సున్నా/అనుస్వారం usage), Telugu grammar (విభక్తి ప్రత్యయాలు, "
    "క్రియా రూపాలు, లింగ/వచన సమన్వయం), repeated words, punctuation, "
    "sentence structure, and consistent official terminology (the "
    "same term must be spelled the same way throughout). Every "
    "suggested_text MUST be written in Telugu script, correcting the "
    "Telugu wording in place; do NOT translate the sentence into "
    "English or any other language, and do not transliterate it. "
    "Never remove or alter protected Telugu words such as కాదు, "
    "లేదు, వద్దు, చేయకూడదు, అర్హులు, అనర్హులు, తప్పనిసరి, "
    "మాత్రమే, ముందు, తర్వాత, మరియు, లేదా, and never change "
    "amounts (రూపాయలు/లక్ష/కోటి), dates (తేదీ), ages (వయస్సు) "
    "or percentages (శాతం). Set \"language\" to \"te\" for Telugu "
    "corrections."
)


def _chunks(paragraphs):
    batch, size = [], 0
    for para in paragraphs:
        if not para["text"].strip():
            continue
        if batch and (size + len(para["text"]) > _BATCH_CHAR_BUDGET
                      or len(batch) >= _BATCH_MAX_PARAGRAPHS):
            yield batch
            batch, size = [], 0
        batch.append(para)
        size += len(para["text"])
    if batch:
        yield batch


def _prompt(document, batch, feedback):
    lines = [llm_service.UNTRUSTED_DATA_GUARD, ""]
    if feedback:
        lines.append(
            "RETRY: the following earlier corrections were REJECTED by "
            "the verification agent because they risked changing the "
            "meaning. Produce safer revised corrections for the same "
            "paragraphs, or omit a correction entirely if no safe fix "
            "exists. Rejection feedback:")
        for item in feedback:
            lines.append(
                f"- paragraph_id={item['paragraph_id']} "
                f"original={item['original_text']!r} "
                f"rejected_suggestion={item['suggested_text']!r} "
                f"reason={item.get('verification_reason', '')}")
        lines.append("")
    effective = (document.get("language")
                 or document.get("detected_language", "en"))
    if effective == "te" or "te" in (
            document.get("detected_languages") or []):
        lines.append(_TELUGU_GUIDANCE)
        lines.append("")
    lines.append(
        f"Document language: {effective} "
        f"({language_service.language_name(effective)}). "
        "Corrections must remain in the language of each paragraph; "
        "never translate them. "
        "Proofread each paragraph. Return JSON: "
        '{"corrections": [{"paragraph_id": int, "original_text": str '
        "(exact substring of the paragraph), \"suggested_text\": str, "
        '"error_type": "spelling|grammar|punctuation|'
        'sentence_structure|repeated_word", "explanation": str, '
        '"language": str, "severity": "low|medium|high|critical", '
        '"start_offset": int, "end_offset": int}]}. '
        "Offsets are character offsets of original_text inside its "
        "paragraph. If there are no errors, return an empty list.")
    lines.append("<document_data>")
    for para in batch:
        lines.append(f"[paragraph_id={para['paragraph_id']}] {para['text']}")
    lines.append("</document_data>")
    return "\n".join(lines)


def _validate_items(raw, document, document_index):
    if isinstance(raw, dict):
        raw = raw.get("corrections") or raw.get("findings") or []
    if not isinstance(raw, list):
        return []
    by_id = {p["paragraph_id"]: p for p in document["paragraphs"]}
    findings = []
    for entry in raw:
        try:
            item = ProofreadingItem(**entry)
        except (ValidationError, TypeError):
            continue
        para = by_id.get(item.paragraph_id)
        if para is None or not item.original_text.strip():
            continue
        if item.original_text == item.suggested_text:
            continue
        text = para["text"]
        start, end = item.start_offset, item.end_offset
        if text[start:end] != item.original_text:
            found = text.find(item.original_text)
            if found == -1:
                continue  # unlocatable: drop rather than guess
            start, end = found, found + len(item.original_text)
        doc_language = (document.get("language")
                        or document.get("detected_language", "en"))
        item_language = item.language if item.language in (
            config.LANGUAGES - {"auto"}) else doc_language
        if doc_language == "te" and any(
                "\u0c00" <= ch <= "\u0c7f"
                for ch in item.original_text) and not any(
                "\u0c00" <= ch <= "\u0c7f"
                for ch in item.suggested_text):
            continue  # translated away from Telugu: not a correction
        error_type = item.error_type if item.error_type in _ERROR_TYPES \
            else "grammar"
        severity = item.severity if item.severity in _SEVERITIES else "medium"
        finding = Finding(
            error_id=f"prf-{uuid.uuid4().hex[:10]}",
            document_index=document_index,
            paragraph_id=item.paragraph_id,
            original_text=item.original_text,
            suggested_text=item.suggested_text,
            error_type=error_type,
            explanation=item.explanation,
            language=item_language,
            severity=severity,
            start_offset=start,
            end_offset=end,
            source_agent="proofreading",
            source_location=para.get("source_location"),
            protected_information=verification_agent
            .protected_information(text),
        )
        findings.append(finding.model_dump())
    return findings


def run_proofreading(documents, feedback=None):
    """Return (findings, skipped, message)."""
    llm = llm_service.get_llm()
    if llm is None:
        return [], True, ("Skipped: no GROQ_API_KEY configured. "
                          "AI proofreading unavailable; deterministic "
                          "checks still ran.")
    findings = []
    feedback_by_doc = {}
    for item in feedback or []:
        feedback_by_doc.setdefault(item.get("document_index", 0), []).append(item)
    try:
        for index, document in enumerate(documents):
            doc_feedback = feedback_by_doc.get(index)
            if feedback:
                # Retry pass: only paragraphs with rejected corrections.
                wanted = {i["paragraph_id"] for i in (doc_feedback or [])}
                paragraphs = [p for p in document["paragraphs"]
                              if p["paragraph_id"] in wanted]
            else:
                paragraphs = document["paragraphs"]
            for batch in _chunks(paragraphs):
                raw = llm_service.invoke_json(
                    llm, _SYSTEM, _prompt(document, batch, doc_feedback))
                findings.extend(_validate_items(raw, document, index))
    except llm_service.LLMUnavailable as exc:
        logger.warning("Proofreading degraded: %s", exc)
        return findings, True, (
            f"AI proofreading unavailable ({exc}). Deterministic checks "
            "still ran; no AI results were fabricated.")
    label = "Retry proofreading" if feedback else "Proofreading"
    return findings, False, f"{label} complete: {len(findings)} correction(s)."
