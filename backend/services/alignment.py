"""Semantic paragraph alignment for comparison mode.

Primary: multilingual-e5-small embeddings via sentence-transformers
(optional dependency, backend/requirements-embeddings.txt, lazy
import/load; never in base requirements).
Fallback (embeddings disabled/unavailable/load failure): conservative
heading + protected-value-anchor + token-overlap alignment, clearly
labelled in the method field. Positional matching is never used
silently -- position is not a signal at all.

One-to-one greedy matching. Pairs at/above the match threshold are
matched; pairs in the uncertain band are reported as uncertain (the
consistency agent asks Groq, else raises a manual-review
discrepancy); the rest are unmatched (missing/additional paragraphs
reported separately, so one inserted paragraph cannot cascade).
No version is assumed correct; the reference document (the user's
chosen reference_index, else document 0) is only the pairing anchor
for display -- it is never treated as the correct version.
"""
import logging
import math
import os
import re

from services import llm as llm_service
from utils.text_utils import extract_values, to_ascii_digits, tokens

logger = logging.getLogger("bhashaguard.alignment")

_MODEL = None
_MODEL_FAILED = False


def _env_float(name, default):
    try:
        return float(os.getenv(name, "") or default)
    except ValueError:
        return default


def embeddings_enabled() -> bool:
    return (os.getenv("EMBEDDINGS_ENABLED", "auto").strip().lower()
            not in ("0", "false", "no", "off"))


def embedding_model_name() -> str:
    return (os.getenv("EMBEDDING_MODEL")
            or "intfloat/multilingual-e5-small").strip()


def _load_model():
    """Lazy-load the embedding model; None if unavailable."""
    global _MODEL, _MODEL_FAILED
    if _MODEL is not None or _MODEL_FAILED:
        return _MODEL
    if not embeddings_enabled():
        _MODEL_FAILED = True
        return None
    try:
        from sentence_transformers import SentenceTransformer
        _MODEL = SentenceTransformer(embedding_model_name())
        logger.info("Loaded embedding model %s", embedding_model_name())
    except Exception as exc:
        logger.warning("Embeddings unavailable (%s); using labelled "
                       "fallback alignment", exc)
        _MODEL_FAILED = True
        _MODEL = None
    return _MODEL


def _cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * \
        math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def _embedding_scores(ref_paras, other_paras):
    model = _load_model()
    if model is None:
        return None
    try:
        # e5 models expect a "query: " prefix for symmetric matching.
        ref_vecs = model.encode(
            ["query: " + p["text"] for p in ref_paras],
            normalize_embeddings=True)
        other_vecs = model.encode(
            ["query: " + p["text"] for p in other_paras],
            normalize_embeddings=True)
    except Exception as exc:
        logger.warning("Embedding encode failed (%s); fallback", exc)
        return None
    return [[_cosine([float(x) for x in rv], [float(y) for y in ov])
             for ov in other_vecs] for rv in ref_vecs]


def _anchors(para):
    values = extract_values(para["text"])
    return ({(v["kind"], v["normalized"]) for v in values},
            {v["kind"] for v in values})


def _latin_tokens(text):
    return {t.lower() for t in tokens(text)
            if t.isascii() and len(t) > 2}


def _digit_sequences(text):
    return set(re.findall(r"[0-9]+", to_ascii_digits(text)))


def _concept_profile(text):
    # Import here to avoid a module cycle at load time.
    from agents.verification import concept_counts
    counts, _ = concept_counts(text)
    return {canonical for _, canonical in counts}


def _fallback_score(ref, other, ref_heading_ordinal=None,
                    other_heading_ordinal=None):
    """Conservative fallback similarity: protected-value anchors,
    digit anchors, protected-concept profile, latin token overlap,
    heading structure and length. Position in the document is not
    used, except heading ordinal (nth heading <-> nth heading)."""
    ref_values, ref_kinds = _anchors(ref)
    other_values, other_kinds = _anchors(other)

    def jaccard(a, b):
        if not a and not b:
            return 0.0
        return len(a & b) / len(a | b) if (a | b) else 0.0

    score = 0.30 * jaccard(ref_values, other_values)
    score += 0.15 * jaccard(ref_kinds, other_kinds)
    score += 0.15 * jaccard(_digit_sequences(ref["text"]),
                            _digit_sequences(other["text"]))
    score += 0.15 * jaccard(_concept_profile(ref["text"]),
                            _concept_profile(other["text"]))
    score += 0.15 * jaccard(_latin_tokens(ref["text"]),
                            _latin_tokens(other["text"]))
    ref_style = ref.get("style", "Normal")
    other_style = other.get("style", "Normal")
    ref_heading = "heading" in ref_style.lower() or \
        "title" in ref_style.lower()
    other_heading = "heading" in other_style.lower() or \
        "title" in other_style.lower()
    if ref_heading and other_heading:
        score += 0.15
        if ref_heading_ordinal is not None and \
                ref_heading_ordinal == other_heading_ordinal:
            score += 0.10
    elif ref_heading != other_heading:
        score -= 0.10
    elif ref_style == other_style:
        score += 0.05
    lengths = (len(ref["text"]), len(other["text"]))
    if max(lengths):
        score += 0.15 * min(lengths) / max(lengths)
    return max(0.0, min(score, 1.0))


def _heading_ordinals(paras):
    ordinals, counter = {}, 0
    for para in paras:
        style = para.get("style", "Normal").lower()
        if "heading" in style or "title" in style:
            ordinals[para["paragraph_id"]] = counter
            counter += 1
    return ordinals


def _greedy_match(scores, match_threshold, uncertain_threshold):
    """One-to-one greedy matching; returns (matched, uncertain) as
    lists of (ref_index, other_index, score)."""
    candidates = []
    for i, row in enumerate(scores):
        for j, score in enumerate(row):
            if score >= uncertain_threshold:
                candidates.append((score, i, j))
    candidates.sort(reverse=True)
    used_ref, used_other = set(), set()
    matched, uncertain = [], []
    for score, i, j in candidates:
        if i in used_ref or j in used_other:
            continue
        used_ref.add(i)
        used_other.add(j)
        entry = (i, j, round(float(score), 4))
        if score >= match_threshold:
            matched.append(entry)
        else:
            uncertain.append(entry)
    return matched, uncertain, used_ref, used_other


def align_documents(documents, reference_index=0):
    """Align every document against the reference document (pairing
    anchor only; never assumed correct). reference_index < 0 or out
    of range falls back to document 0 as the anchor.

    Returns {method, reference_document_index, pairs, unmatched}
    where pairs carry status matched|uncertain and unmatched entries
    carry kind missing_in_other|additional_in_other.
    """
    if len(documents) < 2:
        return {"method": "not_applicable_single_document",
                "reference_document_index": 0,
                "pairs": [], "unmatched": []}
    ref_index = reference_index if isinstance(reference_index, int) \
        and 0 <= reference_index < len(documents) else 0
    ref_paras = documents[ref_index]["paragraphs"]
    pairs, unmatched = [], []
    method = None
    for doc_index in range(len(documents)):
        if doc_index == ref_index:
            continue
        other_paras = documents[doc_index]["paragraphs"]
        scores = _embedding_scores(ref_paras, other_paras) \
            if ref_paras and other_paras else None
        if scores is not None:
            doc_method = f"embeddings:{embedding_model_name()}"
            match_t = _env_float("ALIGN_THRESHOLD", 0.75)
            uncertain_t = _env_float("ALIGN_UNCERTAIN_THRESHOLD", 0.60)
        else:
            doc_method = ("fallback:heading+value-anchor+token-overlap"
                          " (embeddings unavailable)")
            ref_ordinals = _heading_ordinals(ref_paras)
            other_ordinals = _heading_ordinals(other_paras)
            scores = [[_fallback_score(
                ref, other,
                ref_ordinals.get(ref["paragraph_id"]),
                other_ordinals.get(other["paragraph_id"]))
                for other in other_paras] for ref in ref_paras]
            match_t = _env_float("ALIGN_FALLBACK_THRESHOLD", 0.20)
            uncertain_t = _env_float(
                "ALIGN_FALLBACK_UNCERTAIN_THRESHOLD", 0.12)
        method = doc_method if method is None else method
        matched, uncertain, used_ref, used_other = _greedy_match(
            scores, match_t, uncertain_t)
        for status, entries in (("matched", matched),
                                ("uncertain", uncertain)):
            for i, j, score in sorted(entries):
                pairs.append({
                    "document_index": doc_index,
                    "reference_document_index": ref_index,
                    "reference_paragraph_id":
                        ref_paras[i]["paragraph_id"],
                    "paragraph_id": other_paras[j]["paragraph_id"],
                    "similarity": score,
                    "status": status,
                    "reference_text": ref_paras[i]["text"][:240],
                    "text": other_paras[j]["text"][:240],
                })
        for i, para in enumerate(ref_paras):
            if i not in used_ref:
                unmatched.append({
                    "document_index": ref_index,
                    "other_document_index": doc_index,
                    "paragraph_id": para["paragraph_id"],
                    "kind": "missing_in_other",
                    "text": para["text"][:240],
                })
        for j, para in enumerate(other_paras):
            if j not in used_other:
                unmatched.append({
                    "document_index": doc_index,
                    "other_document_index": ref_index,
                    "paragraph_id": para["paragraph_id"],
                    "kind": "additional_in_other",
                    "text": para["text"][:240],
                })
    return {"method": method or "fallback:heading+value-anchor+"
            "token-overlap (embeddings unavailable)",
            "reference_document_index": ref_index,
            "pairs": pairs, "unmatched": unmatched}


def groq_confirm_uncertain(uncertain_pairs, documents):
    """Ask Groq whether uncertain pairs are the same section.

    Returns {(document_index, reference_paragraph_id, paragraph_id):
    bool} or None if Groq unavailable/failed/malformed (callers then
    raise manual-review discrepancies)."""
    llm = llm_service.get_llm()
    if llm is None or not uncertain_pairs:
        return None
    lines = [llm_service.UNTRUSTED_DATA_GUARD, "",
             "Each pair below is two paragraphs from different "
             "language versions of one document. Decide whether they "
             "are the same section/paragraph (translations of each "
             "other), even if values differ. Return JSON only: "
             '{"results": [{"pair_index": int, "same_section": '
             'true|false}]}. Include every pair_index exactly once.',
             "<document_data>"]
    for index, pair in enumerate(uncertain_pairs):
        lines.append(f"[pair_index={index}]")
        lines.append(f"version A: {pair['reference_text']}")
        lines.append(f"version B: {pair['text']}")
    lines.append("</document_data>")
    try:
        raw = llm_service.invoke_json(
            llm,
            "You align paragraphs across language versions of "
            "official documents. Be conservative.",
            "\n".join(lines))
    except Exception as exc:
        logger.warning("Alignment confirmation degraded: %s", exc)
        return None
    results = raw.get("results") if isinstance(raw, dict) else raw
    if not isinstance(results, list):
        return None
    confirmed = {}
    for entry in results:
        if not isinstance(entry, dict):
            continue
        index = entry.get("pair_index")
        if isinstance(index, int) and 0 <= index < len(uncertain_pairs):
            pair = uncertain_pairs[index]
            confirmed[(pair["document_index"],
                       pair["reference_paragraph_id"],
                       pair["paragraph_id"])] = bool(
                           entry.get("same_section"))
    return confirmed


def _effective_language(document):
    return (document.get("language")
            or document.get("detected_language", "en"))


def build_comparison(documents, alignment, reference_index=-1):
    """Dedicated comparison-page shape built from the semantic
    alignment (embeddings, or the honestly labelled fallback in
    alignment["method"]).

    {reference_index, anchor_document_index, method,
     matched_sections: [{section_id,
                         status: matched|missing|additional,
                         similarity, alignment_status,
                         missing_document_indexes,
                         entries: [{document_index, filename,
                                    language, paragraph_id, text,
                                    similarity}]}]}

    reference_index is the user's chosen reference (-1 = none
    chosen); anchor_document_index is the document sections were
    actually grouped around (the reference when chosen, else 0).
    The reference/anchor is a display grouping only -- no version,
    and no majority, is ever assumed correct. Uncertain pairs are
    surfaced with alignment_status="uncertain" (status "missing":
    no confirmed counterpart) so a human can review them.
    """
    alignment = alignment or {}
    anchor = alignment.get("reference_document_index", 0)
    if not isinstance(anchor, int) or not 0 <= anchor < len(documents):
        anchor = 0
    if len(documents) < 2:
        return {"reference_index": reference_index,
                "anchor_document_index": anchor,
                "method": alignment.get(
                    "method", "not_applicable_single_document"),
                "matched_sections": []}

    if not alignment.get("pairs") and not alignment.get("unmatched"):
        # Analysis has not produced an alignment yet; do not present
        # every anchor paragraph as "missing".
        return {"reference_index": reference_index,
                "anchor_document_index": anchor,
                "method": alignment.get("method", "pending"),
                "matched_sections": []}

    def para_text(doc_index, paragraph_id, fallback=""):
        for para in documents[doc_index].get("paragraphs") or []:
            if para["paragraph_id"] == paragraph_id:
                return para["text"]
        return fallback

    def entry(doc_index, paragraph_id, text=None, similarity=None):
        return {
            "document_index": doc_index,
            "filename": documents[doc_index].get("filename", ""),
            "language": _effective_language(documents[doc_index]),
            "paragraph_id": paragraph_id,
            "text": para_text(doc_index, paragraph_id, text or ""),
            "similarity": similarity,
        }

    # Group pairs by anchor paragraph.
    groups = {}       # anchor pid -> {doc_index: (pid, similarity, status)}
    uncertain_anchor_pids = set()
    for pair in alignment.get("pairs") or []:
        if pair.get("status") not in ("matched", "uncertain"):
            continue
        group = groups.setdefault(pair["reference_paragraph_id"], {})
        group[pair["document_index"]] = (
            pair["paragraph_id"], pair.get("similarity"),
            pair["status"], pair.get("text", ""))
        if pair["status"] == "uncertain":
            uncertain_anchor_pids.add(pair["reference_paragraph_id"])

    # Unmatched, de-duplicated across the other documents.
    missing_in = {}   # anchor pid -> [doc_index...] lacking it
    additional = {}   # (doc_index, pid) -> fallback text
    for item in alignment.get("unmatched") or []:
        if item["kind"] == "missing_in_other":
            missing_in.setdefault(item["paragraph_id"], []).append(
                item["other_document_index"])
        else:
            additional[(item["document_index"],
                        item["paragraph_id"])] = item.get("text", "")

    sections = []
    anchor_pids = [p["paragraph_id"]
                   for p in documents[anchor].get("paragraphs") or []]
    seen_anchor = set()
    for pid in anchor_pids + sorted(set(groups) | set(missing_in)):
        if pid in seen_anchor:
            continue
        seen_anchor.add(pid)
        group = groups.get(pid, {})
        matched_docs = {d: v for d, v in group.items()
                        if v[2] == "matched"}
        entries = [entry(anchor, pid, similarity=1.0)]
        for doc_index in sorted(group):
            other_pid, similarity, _status, fallback = group[doc_index]
            entries.append(entry(doc_index, other_pid, fallback,
                                 similarity))
        missing_docs = sorted(
            set(missing_in.get(pid, []))
            | {d for d in range(len(documents))
               if d != anchor and d not in matched_docs})
        if matched_docs:
            similarities = [v[1] for v in matched_docs.values()
                            if isinstance(v[1], (int, float))]
            sections.append({
                "section_id": f"section-ref-{pid}",
                "status": "matched",
                "similarity": round(
                    sum(similarities) / len(similarities), 4)
                if similarities else 0.0,
                "alignment_status": "matched",
                "missing_document_indexes": missing_docs,
                "entries": entries,
            })
        elif pid in uncertain_anchor_pids:
            similarities = [v[1] for v in group.values()
                            if isinstance(v[1], (int, float))]
            sections.append({
                "section_id": f"section-ref-{pid}",
                "status": "missing",
                "similarity": round(
                    sum(similarities) / len(similarities), 4)
                if similarities else 0.0,
                "alignment_status": "uncertain",
                "missing_document_indexes": missing_docs,
                "entries": entries,
            })
        elif pid in missing_in or not group:
            # Anchor paragraph with no counterpart anywhere else.
            if len(documents) > 1:
                sections.append({
                    "section_id": f"section-ref-{pid}",
                    "status": "missing",
                    "similarity": 0.0,
                    "alignment_status": "unmatched",
                    "missing_document_indexes": missing_docs,
                    "entries": entries,
                })
    for (doc_index, pid), fallback in sorted(additional.items()):
        sections.append({
            "section_id": f"section-doc{doc_index}-para{pid}",
            "status": "additional",
            "similarity": 0.0,
            "alignment_status": "unmatched",
            "missing_document_indexes": [],
            "entries": [entry(doc_index, pid, fallback, 0.0)],
        })
    return {"reference_index": reference_index,
            "anchor_document_index": anchor,
            "method": alignment.get("method", ""),
            "matched_sections": sections}
