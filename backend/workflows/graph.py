"""LangGraph workflow:

extraction -> language_detection -> chunking
  -> proofreading  --\
  -> consistency   ---+-> verification
                         |  rejected linguistic corrections and
                         |  retry_count == 0 and AI available
                         +-> proofreading_retry -> verification (once)
                         +-> final_review
Deterministic-confirmed unsafe corrections stay REJECTED after the
retry (never converted to an exportable state); the retry can only
replace them with a safer correction. No path loops more than once.
"""
import logging
import time
from pathlib import Path

from langgraph.graph import END, StateGraph

from agents import consistency as consistency_agent
from agents import proofreading as proofreading_agent
from agents import verification as verification_agent
from database import db
from services import extraction, language as language_service
from services import llm as llm_service
from workflows.state import AnalysisState

logger = logging.getLogger("bhashaguard.workflow")


def _timed(state, agent, fn):
    """Run a node body, recording real status/timing in the DB."""
    document_id = state.get("document_id")
    db.update_agent_status(document_id, agent, status="running")
    start = time.time()
    try:
        update, findings_count, message, status = fn()
    except Exception as exc:
        db.update_agent_status(
            document_id, agent, status="failed",
            execution_time_ms=int((time.time() - start) * 1000),
            message=f"{type(exc).__name__}: {exc}")
        raise
    db.update_agent_status(
        document_id, agent, status=status, findings_count=findings_count,
        execution_time_ms=int((time.time() - start) * 1000),
        message=message)
    messages = dict(state.get("agent_messages") or {})
    messages[agent] = message
    update["agent_messages"] = messages
    return update


def extraction_node(state: AnalysisState):
    def body():
        documents = []
        for record in state["files"]:
            extracted = extraction.extract_file(
                Path(record["stored_path"]), record["filename"])
            extracted["detected_language"] = record.get(
                "detected_language", "en")
            extracted["detected_languages"] = record.get(
                "detected_languages") or [
                    extracted["detected_language"]]
            extracted["language"] = record.get("language") or \
                extracted["detected_language"]
            extracted["language_override"] = record.get(
                "language_override", "auto")
            extracted["content_type"] = record.get("content_type", "")
            extracted["size"] = record.get("size", 0)
            documents.append(extracted)
        total = sum(d["paragraph_count"] for d in documents)
        return ({"documents": documents}, total,
                f"Extracted {total} paragraph(s) from "
                f"{len(documents)} file(s).", "completed")
    return _timed(state, "extraction", body)


def language_detection_node(state: AnalysisState):
    def body():
        override = state.get("language_override", "auto")
        documents = []
        for document in state["documents"]:
            # detected_language is always the auto-detected dominant
            # script; language is the effective language (per-file
            # choice wins, then the legacy global override, else the
            # detected language).
            document["detected_language"] = \
                language_service.detect_language(document["full_text"])
            document["detected_languages"] = \
                language_service.detected_languages(
                    document["full_text"])
            per_file = document.get("language_override", "auto")
            if per_file != "auto":
                document["language"] = per_file
            elif override != "auto":
                document["language"] = override
            else:
                document["language"] = document["detected_language"]
            documents.append(document)
        names = ", ".join(
            f"{d['filename']}: "
            f"{language_service.language_name(d['language'])}"
            + (f" (detected "
               f"{language_service.language_name(d['detected_language'])})"
               if d["language"] != d["detected_language"] else "")
            for d in documents)
        return ({"documents": documents}, 0,
                f"Detected language(s) — {names}.", "completed")
    return _timed(state, "language_detection", body)


def chunking_node(state: AnalysisState):
    chunks = []
    for index, document in enumerate(state["documents"]):
        batch, size = [], 0
        for para in document["paragraphs"]:
            if batch and size + len(para["text"]) > 3500:
                chunks.append({"document_index": index,
                               "paragraph_ids": batch})
                batch, size = [], 0
            batch.append(para["paragraph_id"])
            size += len(para["text"])
        if batch:
            chunks.append({"document_index": index,
                           "paragraph_ids": batch})
    return {"chunks": chunks, "ai_available": llm_service.ai_available()}


def proofreading_node(state: AnalysisState):
    def body():
        findings, skipped, message = proofreading_agent.run_proofreading(
            state["documents"])
        skipped_agents = ["proofreading"] if skipped else []
        return ({"proofreading_findings": findings,
                 "skipped_agents": skipped_agents},
                len(findings), message,
                "skipped" if skipped else "completed")
    return _timed(state, "proofreading", body)


def consistency_node(state: AnalysisState):
    def body():
        alignment = {}
        findings, discrepancies, message = \
            consistency_agent.run_consistency(
                state["documents"], alignment_out=alignment,
                reference_index=state.get("reference_index", -1))
        return ({"consistency_findings": findings,
                 "discrepancies": discrepancies,
                 "alignment": alignment},
                len(findings) + len(discrepancies), message, "completed")
    return _timed(state, "consistency", body)


def verification_node(state: AnalysisState):
    def body():
        merged = (list(state.get("proofreading_findings") or [])
                  + list(state.get("consistency_findings") or []))
        # Preserve user decisions across the retry re-verification.
        previous = {f["error_id"]: f.get("user_status", "pending")
                    for f in state.get("findings") or []}
        for finding in merged:
            if finding["error_id"] in previous:
                finding["user_status"] = previous[finding["error_id"]]
        findings, meaning, message = verification_agent.run_verification(
            merged, state["documents"],
            retry_count=state.get("retry_count", 0))
        rejected = [f for f in findings
                    if f["verification_status"] == "REJECTED"
                    and f["source_agent"] == "proofreading"]
        return ({"findings": findings, "meaning_protection": meaning,
                 "rejected_feedback": rejected},
                len(meaning), message, "completed")
    return _timed(state, "verification", body)


def proofreading_retry_node(state: AnalysisState):
    """One retry with verification feedback; revised corrections replace
    the rejected ones, unrevised ones become HUMAN_REVIEW_REQUIRED."""
    def body():
        feedback = state.get("rejected_feedback") or []
        revised, skipped, message = proofreading_agent.run_proofreading(
            state["documents"], feedback=feedback)
        rejected_ids = {f["error_id"] for f in feedback}
        kept_proof = [f for f in state.get("proofreading_findings") or []
                      if f["error_id"] not in rejected_ids]
        if skipped or not revised:
            # No safe revision: the unsafe corrections stay REJECTED
            # and can never be ordinary-accepted or exported.
            escalated = []
            for finding in feedback:
                finding = dict(finding)
                finding["verification_status"] = "REJECTED"
                finding["verification_reason"] += (
                    " No safe automatic revision was produced; this "
                    "correction is blocked and cannot be accepted "
                    "or exported.")
                escalated.append(finding)
            findings = [f for f in state.get("findings") or []
                        if f["error_id"] not in rejected_ids] + escalated
            return ({"findings": findings,
                     "proofreading_findings": kept_proof + escalated,
                     "retry_count": 1, "rejected_feedback": []},
                    len(escalated),
                    "Retry produced no safe revision; unsafe "
                    "corrections remain blocked (REJECTED).",
                    "completed")
        return ({"proofreading_findings": kept_proof + revised,
                 "retry_count": 1, "rejected_feedback": []},
                len(revised),
                f"Retry produced {len(revised)} revised correction(s) "
                "using verification feedback.", "completed")
    return _timed(state, "proofreading", body)


def final_review_node(state: AnalysisState):
    def body():
        findings = state.get("findings") or []
        # REJECTED stays REJECTED: unsafe corrections are never
        # converted into a human-resolvable or exportable state.
        if not llm_service.ai_available():
            ai_message = ("No GROQ_API_KEY configured: AI proofreading "
                          "and semantic checks were skipped. Findings "
                          "come only from deterministic checks "
                          "(formatting, repeated words, numerical / "
                          "cross-language value comparison, protected-"
                          "information verification).")
        elif state.get("skipped_agents"):
            ai_message = ("Some AI steps were unavailable and were "
                          "skipped; deterministic findings are shown. "
                          "No AI results were fabricated.")
        else:
            ai_message = ("AI analysis complete. Document text was sent "
                          "to the Groq API for analysis.")
        return ({"findings": findings, "ai_message": ai_message,
                 "ai_available": llm_service.ai_available()},
                len(findings),
                f"Final review complete: {len(findings)} finding(s), "
                f"{len(state.get('discrepancies') or [])} "
                "discrepancy(ies).", "completed")
    return _timed(state, "final_review", body)


def route_after_verification(state: AnalysisState) -> str:
    rejected = state.get("rejected_feedback") or []
    if (rejected and state.get("retry_count", 0) == 0
            and llm_service.ai_available()):
        return "proofreading_retry"
    return "final_review"


def build_graph():
    graph = StateGraph(AnalysisState)
    graph.add_node("extraction", extraction_node)
    graph.add_node("language_detection", language_detection_node)
    graph.add_node("chunking", chunking_node)
    graph.add_node("proofreading", proofreading_node)
    graph.add_node("consistency", consistency_node)
    graph.add_node("verification", verification_node)
    graph.add_node("proofreading_retry", proofreading_retry_node)
    graph.add_node("final_review", final_review_node)

    graph.set_entry_point("extraction")
    graph.add_edge("extraction", "language_detection")
    graph.add_edge("language_detection", "chunking")
    # Fan-out: proofreading and consistency run in parallel.
    graph.add_edge("chunking", "proofreading")
    graph.add_edge("chunking", "consistency")
    # Fan-in.
    graph.add_edge("proofreading", "verification")
    graph.add_edge("consistency", "verification")
    graph.add_conditional_edges(
        "verification", route_after_verification,
        {"proofreading_retry": "proofreading_retry",
         "final_review": "final_review"})
    graph.add_edge("proofreading_retry", "verification")
    graph.add_edge("final_review", END)
    return graph.compile()


_GRAPH = None


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def run_analysis(document_id: str):
    """Execute the graph for a stored document (background thread)."""
    document = db.get_document(document_id)
    if document is None:
        return
    db.reset_agent_status(document_id)
    db.update_document(document_id, status="processing", error=None,
                       ai_available=llm_service.ai_available())
    start = time.time()
    try:
        result = get_graph().invoke({
            "document_id": document_id,
            "mode": document["mode"],
            "language_override": document["language_override"],
            "reference_index": document.get("reference_index", -1),
            "files": document["files"],
            "retry_count": 0,
            "skipped_agents": [],
            "agent_messages": {},
        })
        # Refresh stored file metadata with detected languages.
        files = document["files"]
        for record, extracted in zip(files, result["documents"]):
            record["detected_language"] = extracted["detected_language"]
            record["detected_languages"] = extracted.get(
                "detected_languages") or [extracted["detected_language"]]
            record["language"] = extracted.get("language") or \
                extracted["detected_language"]
            record["paragraphs"] = extracted["paragraphs"]
            record["paragraph_count"] = extracted["paragraph_count"]
            record["word_count"] = extracted["word_count"]
        db.save_findings(document_id, result.get("findings") or [])
        db.update_document(
            document_id, status="completed", files=files,
            discrepancies=result.get("discrepancies") or [],
            meaning_protection=result.get("meaning_protection") or [],
            alignment=result.get("alignment") or {
                "method": "not_applicable_single_document",
                "reference_document_index": 0,
                "pairs": [], "unmatched": []},
            ai_available=result.get("ai_available", False),
            ai_message=result.get("ai_message", ""),
            processing_time_ms=int((time.time() - start) * 1000))
        logger.info("Analysis completed document_id=%s findings=%d",
                    document_id, len(result.get("findings") or []))
    except Exception as exc:
        logger.exception("Analysis failed document_id=%s", document_id)
        db.update_document(
            document_id, status="failed",
            error=f"{type(exc).__name__}: {exc}",
            processing_time_ms=int((time.time() - start) * 1000))
