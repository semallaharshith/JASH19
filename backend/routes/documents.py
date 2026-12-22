"""Document endpoints per docs/API_CONTRACT.md.

Comparison mode accepts 2-5 files. Upload accepts optional form
fields: languages (JSON array parallel to files, each
auto|en|hi|bn|as|te) and reference_index (int; -1 or "none" = no
reference chosen). The reference is only a display/grouping anchor;
it is never assumed to be the correct version.
"""
import json
import logging
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response

import config
from database import db
from schemas.models import AcceptRejectRequest, AnalyzeRequest, ResolveRequest, UploadTextRequest
from services import alignment as alignment_service
from services import export as export_service
from services import extraction, language as language_service
from services import llm as llm_service
from workflows.graph import run_analysis

logger = logging.getLogger("bhashaguard.routes")
router = APIRouter(prefix="/api/documents", tags=["documents"])


def _validate_mode_language(mode, language):
    if mode not in ("single", "comparison"):
        raise HTTPException(400, "mode must be 'single' or 'comparison'")
    if language not in config.LANGUAGES:
        raise HTTPException(
            400, "language must be auto|en|hi|bn|as|te")


def _parse_languages(languages, file_count, default_language):
    """Per-file language choices parallel to files[]."""
    if languages is None or str(languages).strip() == "":
        return [default_language] * file_count
    try:
        parsed = json.loads(languages)
    except (ValueError, TypeError):
        raise HTTPException(
            400, "languages must be a JSON array parallel to files, "
                 'e.g. ["en", "te"]')
    if not isinstance(parsed, list) or len(parsed) != file_count:
        raise HTTPException(
            400, "languages must be a JSON array with one entry per "
                 f"file ({file_count} file(s) uploaded)")
    for choice in parsed:
        if choice not in config.LANGUAGES:
            raise HTTPException(
                400, "each entry in languages must be "
                     "auto|en|hi|bn|as|te")
    return parsed


def _parse_reference_index(reference_index, file_count):
    """-1/none/empty = no reference chosen; else a valid file index."""
    if reference_index is None or str(reference_index).strip() in (
            "", "none", "None", "null", "-1"):
        return -1
    try:
        value = int(str(reference_index).strip())
    except ValueError:
        raise HTTPException(
            400, "reference_index must be an integer file index, "
                 "or -1/none for no reference")
    if value == -1:
        return -1
    if not 0 <= value < file_count:
        raise HTTPException(
            400, f"reference_index {value} is out of range for "
                 f"{file_count} file(s)")
    return value


def _store_files(document_id, uploads, languages):
    """uploads: [(filename, bytes, content_type)]; languages is the
    per-file language choice list parallel to uploads (a single
    string is accepted for one file). -> stored records with
    detected_language (auto-detected), detected_languages, language
    (effective) and language_override per file."""
    if isinstance(languages, str):
        languages = [languages] * len(uploads)
    directory = config.upload_dir() / document_id
    directory.mkdir(parents=True, exist_ok=True)
    records = []
    for (filename, data, content_type), choice in zip(uploads,
                                                      languages):
        safe_name = Path(filename).name
        stored_path = directory / safe_name
        stored_path.write_bytes(data)
        try:
            extracted = extraction.extract_file(stored_path, safe_name)
        except Exception as exc:
            shutil.rmtree(directory, ignore_errors=True)
            raise HTTPException(
                400, f"Could not extract text from {safe_name}: {exc}")
        detected = language_service.detect_language(
            extracted["full_text"])
        records.append({
            "filename": safe_name,
            "stored_path": str(stored_path),
            "size": len(data),
            "content_type": content_type or "",
            "detected_language": detected,
            "detected_languages":
                language_service.detected_languages(
                    extracted["full_text"]),
            "language": choice if choice != "auto" else detected,
            "language_override": choice,
            "paragraph_count": extracted["paragraph_count"],
            "word_count": extracted["word_count"],
            "paragraphs": extracted["paragraphs"],
        })
    return records


def _upload_response(document_id, mode, records, reference_index=-1):
    return {
        "document_id": document_id,
        "mode": mode,
        "reference_index": reference_index,
        "files": [{
            "filename": r["filename"], "size": r["size"],
            "content_type": r["content_type"],
            "detected_language": r["detected_language"],
            "detected_languages": r.get("detected_languages")
            or [r["detected_language"]],
            "language": r.get("language") or r["detected_language"],
            "paragraph_count": r["paragraph_count"],
            "word_count": r["word_count"],
            "status": "uploaded",
        } for r in records],
        "status": "uploaded",
    }


@router.post("/upload", status_code=201)
async def upload(files: list[UploadFile] = File(...),
                 mode: str = Form("single"),
                 language: str = Form("auto"),
                 languages: str = Form(None),
                 reference_index: str = Form(None)):
    _validate_mode_language(mode, language)
    if not files:
        raise HTTPException(400, "No files uploaded")
    if len(files) > config.MAX_COMPARISON_FILES:
        raise HTTPException(
            400, f"At most {config.MAX_COMPARISON_FILES} files can "
                 "be compared at once; "
                 f"{len(files)} files were uploaded")
    if mode == "comparison" and len(files) < 2:
        raise HTTPException(
            400, "Comparison mode needs at least two files")
    file_languages = _parse_languages(languages, len(files), language)
    reference = _parse_reference_index(reference_index, len(files))
    uploads = []
    for upload_file in files:
        ext = Path(upload_file.filename or "").suffix.lower()
        if ext not in config.ALLOWED_EXTENSIONS:
            raise HTTPException(
                400, f"Unsupported file type '{ext}'. "
                     "Allowed: .docx, .pdf, .txt")
        data = await upload_file.read()
        if len(data) > config.MAX_FILE_SIZE:
            raise HTTPException(413, "File exceeds the 10 MB limit")
        if not data:
            raise HTTPException(400, f"File {upload_file.filename} is empty")
        uploads.append((upload_file.filename, data,
                        upload_file.content_type))
    document_id = uuid.uuid4().hex
    records = _store_files(document_id, uploads, file_languages)
    db.create_document(document_id, mode, language, records,
                       reference_index=reference)
    logger.info("Uploaded document_id=%s files=%d mode=%s",
                document_id, len(records), mode)
    return _upload_response(document_id, mode, records, reference)


@router.post("/upload-text", status_code=201)
def upload_text(request: UploadTextRequest):
    _validate_mode_language(request.mode, request.language)
    if not request.text.strip():
        raise HTTPException(400, "Text must not be empty")
    if request.mode == "comparison":
        raise HTTPException(
            400, "Comparison mode needs at least two files; "
                 "paste-text supports single mode")
    filename = Path(request.filename or "pasted-text.txt").name
    if not filename.lower().endswith(".txt"):
        filename += ".txt"
    data = request.text.encode("utf-8")
    if len(data) > config.MAX_FILE_SIZE:
        raise HTTPException(413, "Text exceeds the 10 MB limit")
    document_id = uuid.uuid4().hex
    records = _store_files(document_id,
                           [(filename, data, "text/plain")],
                           [request.language])
    db.create_document(document_id, request.mode, request.language,
                       records)
    return _upload_response(document_id, request.mode, records)


def _get_or_404(document_id):
    document = db.get_document(document_id)
    if document is None:
        raise HTTPException(404, "Document not found")
    return document


def _start_analysis(document_id):
    thread = threading.Thread(target=run_analysis, args=(document_id,),
                              daemon=True)
    thread.start()
    return {"document_id": document_id, "status": "processing"}


@router.post("/analyze", status_code=202)
def analyze(request: AnalyzeRequest):
    document = _get_or_404(request.document_id)
    if document["status"] == "processing":
        return {"document_id": request.document_id,
                "status": "processing"}
    db.update_document(request.document_id, status="processing")
    return _start_analysis(request.document_id)


@router.post("/compare", status_code=202)
def compare(request: AnalyzeRequest):
    document = _get_or_404(request.document_id)
    if len(document["files"]) < 2:
        raise HTTPException(
            400, "Comparison needs at least two documents")
    if len(document["files"]) > config.MAX_COMPARISON_FILES:
        raise HTTPException(
            400, f"Comparison supports at most "
                 f"{config.MAX_COMPARISON_FILES} documents")
    if document["status"] == "processing":
        return {"document_id": request.document_id,
                "status": "processing"}
    db.update_document(request.document_id, status="processing",
                       mode="comparison")
    return _start_analysis(request.document_id)


@router.get("/history")
def history():
    documents = []
    for document in db.list_documents():
        findings = db.get_findings(document["document_id"])
        documents.append({
            "document_id": document["document_id"],
            "filenames": [f["filename"] for f in document["files"]],
            "uploaded_at": document["created_at"],
            "languages": sorted({
                f.get("language") or f.get("detected_language", "en")
                for f in document["files"]}),
            "detected_languages": sorted({
                code for f in document["files"]
                for code in (f.get("detected_languages")
                             or [f.get("detected_language", "en")])}),
            "reference_index": document.get("reference_index", -1),
            "findings_count": len(findings),
            "status": document["status"],
            "mode": document["mode"],
        })
    return {"documents": documents}


@router.get("/{document_id}/status")
def status(document_id: str):
    document = _get_or_404(document_id)
    return {
        "document_id": document_id,
        "status": document["status"],
        "error": document.get("error"),
        "agents": db.get_agent_status(document_id),
        "processing_time_ms": document.get("processing_time_ms"),
        "ai_available": llm_service.ai_available(),
    }


def _public_findings(document_id):
    findings = []
    for finding in db.get_findings(document_id):
        public = {k: v for k, v in finding.items()
                  if not k.startswith("_")}
        public.setdefault("source_location", None)
        public.setdefault("protected_information", [])
        public.setdefault("manual_resolution", None)
        findings.append(public)
    return findings


def _comparison_payload(document):
    alignment = document.get("alignment") or {}
    return alignment_service.build_comparison(
        document["files"], alignment,
        reference_index=document.get("reference_index", -1))


def _public_discrepancies(document):
    discrepancies = []
    for disc in document.get("discrepancies") or []:
        disc = dict(disc)
        disc.setdefault("severity", "high")
        disc.setdefault("explanation", "")
        values = []
        for value in disc.get("values") or []:
            value = dict(value)
            for field, default in (("document_index", 0),
                                   ("filename", ""),
                                   ("language", "en"),
                                   ("value", ""), ("passage", ""),
                                   ("paragraph_id", 0)):
                value.setdefault(field, default)
            values.append(value)
        disc["values"] = values
        discrepancies.append(disc)
    return discrepancies


@router.get("/{document_id}/results")
def results(document_id: str):
    document = _get_or_404(document_id)
    findings = _public_findings(document_id)
    return {
        "document_id": document_id,
        "mode": document["mode"],
        "status": document["status"],
        "reference_index": document.get("reference_index", -1),
        "ai_available": llm_service.ai_available(),
        "ai_message": document.get("ai_message") or (
            "" if llm_service.ai_available() else
            "No GROQ_API_KEY configured: AI agents are skipped; "
            "deterministic checks still run."),
        "documents": [{
            "filename": record["filename"],
            "language": record.get("language")
            or record.get("detected_language", "en"),
            "detected_language": record.get("detected_language", "en"),
            "detected_languages": record.get("detected_languages")
            or [record.get("detected_language", "en")],
            "paragraph_count": record.get("paragraph_count", 0),
            "word_count": record.get("word_count", 0),
            "paragraphs": [{
                "paragraph_id": p["paragraph_id"],
                "text": p["text"],
                "style": p.get("style", "Normal"),
                "source_location": p.get("source_location"),
                "page_number": p.get("page_number"),
            } for p in record.get("paragraphs") or []],
        } for record in document["files"]],
        "findings": findings,
        "discrepancies": _public_discrepancies(document),
        "meaning_protection": document.get("meaning_protection") or [],
        "alignment": document.get("alignment") or {
            "method": "pending" if document["status"] != "completed"
                      else "not_applicable_single_document",
            "reference_document_index": 0,
            "pairs": [], "unmatched": []},
        "comparison": _comparison_payload(document),
        "stats": export_service.compute_stats(document, findings),
    }


def _set_status(document_id, request, status_value):
    document = _get_or_404(document_id)
    error_ids = request.error_ids or (
        [request.error_id] if request.error_id else [])
    if not error_ids:
        raise HTTPException(400, "Provide error_id or error_ids")
    updated = db.set_user_status(document_id, error_ids, status_value)
    findings = _public_findings(document_id)
    return {"updated": updated,
            "stats": export_service.compute_stats(document, findings)}


@router.post("/{document_id}/accept")
def accept(document_id: str, request: AcceptRejectRequest):
    """Ordinary accept. Bulk is all-or-nothing: if any target is
    verification-REJECTED (unsafe) or unresolved
    HUMAN_REVIEW_REQUIRED, the whole request fails with 409 and
    nothing is updated."""
    _get_or_404(document_id)
    error_ids = request.error_ids or (
        [request.error_id] if request.error_id else [])
    if not error_ids:
        raise HTTPException(400, "Provide error_id or error_ids")
    findings = {f["error_id"]: f
                for f in db.get_findings(document_id)}
    rejected = [eid for eid in error_ids
                if findings.get(eid, {}).get("verification_status")
                == "REJECTED"]
    if rejected:
        raise HTTPException(
            409, "Unsafe correction(s) blocked by verification "
                 "(REJECTED) cannot be accepted: "
                 + ", ".join(rejected))
    unresolved = [
        eid for eid in error_ids
        if findings.get(eid, {}).get("verification_status")
        == "HUMAN_REVIEW_REQUIRED"
        and (findings[eid].get("manual_resolution") or {}).get(
            "decision") != "accept"]
    if unresolved:
        raise HTTPException(
            409, "Correction(s) need manual resolution first; use "
                 f"POST /api/documents/{document_id}/resolve with "
                 "decision accept|reject for: "
                 + ", ".join(unresolved))
    not_verified = [eid for eid in error_ids
                    if findings.get(eid, {}).get(
                        "verification_status") == "NOT_VERIFIED"]
    if not_verified:
        raise HTTPException(
            409, "Correction(s) have not been verified yet: "
                 + ", ".join(not_verified))
    return _set_status(document_id, request, "accepted")


@router.post("/{document_id}/resolve")
def resolve(document_id: str, request: ResolveRequest):
    """Manual resolution, ONLY for HUMAN_REVIEW_REQUIRED findings.
    REJECTED (unsafe) findings can never be resolved into an
    exportable state."""
    document = _get_or_404(document_id)
    findings = db.get_findings(document_id)
    finding = next((f for f in findings
                    if f["error_id"] == request.error_id), None)
    if finding is None:
        raise HTTPException(404, "Finding not found")
    if finding["verification_status"] != "HUMAN_REVIEW_REQUIRED":
        raise HTTPException(
            409, "Manual resolution is only available for "
                 "HUMAN_REVIEW_REQUIRED findings; this finding is "
                 f"{finding['verification_status']}"
                 + (" (unsafe corrections cannot be resolved or "
                    "exported)." if finding["verification_status"]
                    == "REJECTED" else "."))
    resolution = {
        "decision": request.decision,
        "note": request.note or "",
        "resolved_at": datetime.now(timezone.utc).isoformat(),
    }
    # Push undo state, then persist resolution + user status.
    db.set_user_status(
        document_id, [request.error_id],
        "accepted" if request.decision == "accept" else "rejected")
    finding["user_status"] = ("accepted" if request.decision == "accept"
                              else "rejected")
    finding["manual_resolution"] = resolution
    db.update_finding(document_id, finding)
    # Mirror into meaning protection + audit trail.
    meaning = document.get("meaning_protection") or []
    item = next((m for m in meaning
                 if m["error_id"] == request.error_id), None)
    if item is not None:
        item["manual_resolution"] = resolution
    else:
        meaning.append({
            "error_id": request.error_id,
            "original_sentence": finding["original_text"],
            "proposed_correction": finding["suggested_text"],
            "decision": finding["verification_status"],
            "reason": finding.get("verification_reason", ""),
            "protected_information":
                finding.get("protected_information") or [],
            "manual_resolution": resolution,
        })
    db.update_document(document_id, meaning_protection=meaning)
    db.record_audit(document_id, request.error_id,
                    "manual_resolution", resolution)
    public = _public_findings(document_id)
    return {"error_id": request.error_id,
            "decision": request.decision,
            "user_status": finding["user_status"],
            "manual_resolution": resolution,
            "stats": export_service.compute_stats(document, public)}


@router.post("/{document_id}/reject")
def reject(document_id: str, request: AcceptRejectRequest):
    return _set_status(document_id, request, "rejected")


@router.post("/{document_id}/undo")
def undo(document_id: str):
    document = _get_or_404(document_id)
    undone = db.undo_last_action(document_id)
    findings = _public_findings(document_id)
    return {"undone": undone,
            "stats": export_service.compute_stats(document, findings)}


@router.post("/{document_id}/reset")
def reset(document_id: str):
    document = _get_or_404(document_id)
    findings = db.get_findings(document_id)
    changed = [f["error_id"] for f in findings
               if f["user_status"] != "pending"]
    if changed:
        db.set_user_status(document_id, changed, "pending")
    db.clear_manual_resolutions(document_id)
    findings = _public_findings(document_id)
    return {"stats": export_service.compute_stats(document, findings)}


@router.get("/{document_id}/export")
def export(document_id: str, format: str = "docx"):
    document = _get_or_404(document_id)
    findings = db.get_findings(document_id)
    base = Path(document["files"][0]["filename"]).stem \
        if document["files"] else "document"
    if format == "docx":
        content, log = export_service.build_corrected_docx_with_log(
            document, findings)
        return Response(
            content,
            media_type="application/vnd.openxmlformats-officedocument"
                       ".wordprocessingml.document",
            headers={"Content-Disposition":
                     f'attachment; filename="{base}_corrected.docx"',
                     "X-Export-Applied": str(len(log["applied"])),
                     "X-Export-Skipped": str(len(log["skipped"]))})
    builders = {
        "report": (export_service.build_report_md, f"{base}_report.md"),
        "history": (export_service.build_history_md, f"{base}_history.md"),
        "discrepancy": (lambda d, f: export_service.build_discrepancy_md(d),
                        f"{base}_discrepancies.md"),
    }
    if format not in builders:
        raise HTTPException(
            400, "format must be docx|report|history|discrepancy")
    builder, filename = builders[format]
    return Response(
        builder(document, findings).encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition":
                 f'attachment; filename="{filename}"'})


@router.get("/{document_id}/report")
def report(document_id: str):
    document = _get_or_404(document_id)
    findings = _public_findings(document_id)
    return {
        "document_id": document_id,
        "mode": document["mode"],
        "reference_index": document.get("reference_index", -1),
        "stats": export_service.compute_stats(document, findings),
        "findings": findings,
        "discrepancies": _public_discrepancies(document),
        "comparison": _comparison_payload(document),
        "meaning_protection": document.get("meaning_protection") or [],
        "alignment": document.get("alignment") or {
            "method": "not_applicable_single_document",
            "reference_document_index": 0, "pairs": [],
            "unmatched": []},
        "audit_trail": db.get_audit(document_id),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.delete("/{document_id}")
def delete(document_id: str):
    _get_or_404(document_id)
    db.delete_document(document_id)
    shutil.rmtree(config.upload_dir() / document_id, ignore_errors=True)
    return {"deleted": True}
