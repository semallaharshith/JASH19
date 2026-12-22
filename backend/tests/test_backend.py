import io
import json
import re
import zipfile

from docx import Document

from agents import consistency as consistency_agent
from agents import verification as verification_agent
from services import llm as llm_service
from tests.conftest import upload_and_analyze, wait_completed


def make_docx(paragraphs):
    doc = Document()
    for text in paragraphs:
        doc.add_paragraph(text)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def doc_dict(filename, texts, language="en", metas=None):
    return {
        "filename": filename,
        "detected_language": language,
        "paragraphs": [{
            "paragraph_id": i, "text": text, "style": "Normal",
            "meta": (metas[i] if metas else {}),
        } for i, text in enumerate(texts)],
    }


# --- health / no-key ----------------------------------------------------

def test_health_no_key(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["groq_configured"] is False
    assert body["ai_available"] is False
    assert body["groq_model"] == "llama-3.3-70b-versatile"


def test_no_key_analysis_deterministic_only(client):
    text = ("The the scholarship amount is ₹50,000 for eligible "
            "students.\n\nApplications close on 15 January 2027.")
    _, status, results = upload_and_analyze(
        client, [("notice.txt", text.encode(), "text/plain")])
    assert results["ai_available"] is False
    assert "skipped" in results["ai_message"]
    agents = {a["name"]: a for a in status["agents"]}
    assert agents["proofreading"]["status"] == "skipped"
    assert agents["consistency"]["status"] == "completed"
    repeated = [f for f in results["findings"]
                if f["error_type"] == "repeated_word"]
    assert repeated and repeated[0]["suggested_text"] == "The"
    # No fabricated AI findings.
    assert all(f["source_agent"] != "proofreading"
               for f in results["findings"])


# --- upload / extraction --------------------------------------------------

def test_upload_docx_and_txt_extraction(client):
    docx_bytes = make_docx([
        "Scholarship Notification",
        "Eligible students may apply before 15 January 2027."])
    response = client.post(
        "/api/documents/upload",
        files=[("files", ("notice.docx", docx_bytes,
                          "application/vnd.openxmlformats-officedocument"
                          ".wordprocessingml.document")),
               ("files", ("notes.txt", b"First para.\n\nSecond para.",
                          "text/plain"))],
        data={"mode": "comparison", "language": "auto"})
    assert response.status_code == 201, response.text
    files = response.json()["files"]
    assert files[0]["paragraph_count"] == 2
    assert files[0]["detected_language"] == "en"
    assert files[1]["paragraph_count"] == 2


def test_upload_rejects_bad_type_and_compare_single(client):
    response = client.post(
        "/api/documents/upload",
        files=[("files", ("evil.exe", b"MZ", "application/octet-stream"))],
        data={"mode": "single", "language": "auto"})
    assert response.status_code == 400
    response = client.post("/api/documents/upload-text", json={
        "text": "Hello world. This is a test notice.", "mode": "single",
        "language": "en"})
    assert response.status_code == 201
    document_id = response.json()["document_id"]
    response = client.post("/api/documents/compare",
                           json={"document_id": document_id})
    assert response.status_code == 400


def test_language_detection_scripts(client):
    hindi = "छात्रवृत्ति के लिए पात्र छात्र आवेदन कर सकते हैं। राशि ₹५०,००० है।"
    response = client.post("/api/documents/upload-text", json={
        "text": hindi, "mode": "single", "language": "auto"})
    assert response.json()["files"][0]["detected_language"] == "hi"
    assamese = "ছাত্ৰসকলে বৃত্তিৰ বাবে আবেদন কৰিব পাৰে আৰু ধনৰ পৰিমাণ ৫০,০০০ টকা।"
    response = client.post("/api/documents/upload-text", json={
        "text": assamese, "mode": "single", "language": "auto"})
    assert response.json()["files"][0]["detected_language"] == "as"


# --- deterministic consistency -------------------------------------------

def test_consistency_amount_and_date_mismatch():
    english = doc_dict("en.txt", [
        "The scholarship amount is ₹50,000 for eligible students.",
        "The last date to apply is 15 January 2027."])
    hindi = doc_dict("hi.txt", [
        "छात्रवृत्ति राशि ₹5,000 है।",
        "आवेदन की अंतिम तिथि 20 January 2027 है।"], language="hi")
    findings, discrepancies, _ = consistency_agent.run_consistency(
        [english, hindi])
    kinds = {d["kind"] for d in discrepancies}
    assert "amount" in kinds
    assert "date" in kinds
    amount = next(d for d in discrepancies if d["kind"] == "amount")
    values = {v["value"] for v in amount["values"]}
    assert any("50,000" in v for v in values)
    assert any("5,000" in v for v in values)
    assert findings  # mirrored as review findings


def test_consistency_indian_numbering_equal():
    a = doc_dict("a.txt", ["The amount is ₹50,000 only."])
    b = doc_dict("b.txt", ["The amount is 50000 rupees only."])
    _, discrepancies, _ = consistency_agent.run_consistency([a, b])
    assert not [d for d in discrepancies if d["kind"] == "amount"]


def test_consistency_formatting_outlier():
    metas = [{"font_name": "Arial", "font_size": 11.0}] * 3 + \
            [{"font_name": "Times New Roman", "font_size": 11.0}]
    document = doc_dict("a.docx", ["Para one.", "Para two.", "Para three.",
                                   "Para four."], metas=metas)
    findings, _, _ = consistency_agent.run_consistency([document])
    formatting = [f for f in findings if f["error_type"] == "formatting"]
    assert len(formatting) == 1
    assert formatting[0]["paragraph_id"] == 3


# --- verification ---------------------------------------------------------

def test_verification_blocks_negation_flip_and_number_change():
    result = verification_agent.verify_pair(
        "Students above 18 years are not eligible for this scholarship.",
        "Students above 18 years are eligible for this scholarship.")
    assert result["decision"] == "REJECTED"
    assert result["protected_information"]

    result = verification_agent.verify_pair(
        "The scholarship amount is ₹50,000.",
        "The scholarship amount is ₹5,000.")
    assert result["decision"] == "REJECTED"

    result = verification_agent.verify_pair(
        "The scholarship amount is ₹50,000 for eligible students.",
        "The scholarship amount is ₹50,000 for eligible students.")
    assert result["decision"] == "APPROVED"


def test_test_unsafe_endpoint(client):
    response = client.post("/api/verification/test-unsafe", json={
        "original_sentence": "Applicants must not exceed 25 years of age.",
        "proposed_correction": "Applicants must exceed 25 years of age."})
    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "REJECTED"
    assert body["ai_available"] is False
    assert body["protected_information"]


# --- accept / export / undo / history / delete ----------------------------

def test_accept_export_only_accepted(client):
    text = ("The the scholarship is open.\n\n"
            "Students students must apply online.")
    document_id, _, results = upload_and_analyze(
        client, [("notice.txt", text.encode(), "text/plain")])
    repeated = [f for f in results["findings"]
                if f["error_type"] == "repeated_word"]
    assert len(repeated) == 2
    first = next(f for f in repeated if f["paragraph_id"] == 0)
    response = client.post(f"/api/documents/{document_id}/accept",
                           json={"error_id": first["error_id"]})
    assert response.json()["updated"] == 1
    assert response.json()["stats"]["accepted_corrections"] == 1

    export = client.get(f"/api/documents/{document_id}/export",
                        params={"format": "docx"})
    assert export.status_code == 200
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    assert "The scholarship is open." in xml
    assert "The the" not in xml
    assert "Students students must apply online." in xml  # not accepted

    # Undo restores pending.
    response = client.post(f"/api/documents/{document_id}/undo", json={})
    assert response.json()["undone"] is True
    assert response.json()["stats"]["accepted_corrections"] == 0

    report = client.get(f"/api/documents/{document_id}/report").json()
    assert report["document_id"] == document_id
    assert "generated_at" in report
    md = client.get(f"/api/documents/{document_id}/export",
                    params={"format": "report"})
    assert b"BhashaGuard" in md.content


def test_history_and_delete(client):
    document_id, _, _ = upload_and_analyze(
        client, [("history.txt", b"A short notice for history.",
                  "text/plain")])
    history = client.get("/api/documents/history").json()["documents"]
    assert any(d["document_id"] == document_id for d in history)
    response = client.delete(f"/api/documents/{document_id}")
    assert response.json() == {"deleted": True}
    assert client.get(
        f"/api/documents/{document_id}/status").status_code == 404


def test_samples_endpoint(client):
    body = client.get("/api/samples").json()
    assert "samples" in body
    for sample in body["samples"]:
        assert sample["files"]
        download = client.get(
            f"/api/samples/{sample['id']}/download/{sample['files'][0]}")
        assert download.status_code == 200
        break


# --- mocked Groq: proofreading + retry-once routing -----------------------

class FakeLLM:
    """First proofreading pass proposes an unsafe correction (removes a
    negation); the retry pass proposes a safe one."""

    def __init__(self):
        self.calls = []

    def invoke(self, messages):
        system, human = messages[0][1], messages[1][1]
        self.calls.append(human)
        if "meaning-protection verifier" in system:
            ids = re.findall(r"error_id=(\S+)", human)
            payload = {"results": [{
                "error_id": error_id, "decision": "APPROVED",
                "reason": "Meaning preserved."} for error_id in ids]}
        elif "compare multilingual" in system:
            payload = {"contradictions": []}
        elif "RETRY" in human:
            payload = {"corrections": [{
                "paragraph_id": 0, "original_text": "the the",
                "suggested_text": "the", "error_type": "repeated_word",
                "explanation": "Repeated word.", "language": "en",
                "severity": "medium", "start_offset": 0,
                "end_offset": 0}]}
        else:
            payload = {"corrections": [{
                "paragraph_id": 0, "original_text": "not eligible",
                "suggested_text": "eligible", "error_type": "grammar",
                "explanation": "Unsafe simplification.", "language": "en",
                "severity": "high", "start_offset": 0, "end_offset": 0}]}

        class Response:
            content = json.dumps(payload)
        return Response()


def test_retry_once_routing_with_mocked_groq(client, monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(llm_service, "get_llm", lambda: fake)
    monkeypatch.setattr(llm_service, "ai_available", lambda: True)
    text = ("Students are not eligible for the the scholarship "
            "of ₹50,000.")
    document_id, status, results = upload_and_analyze(
        client, [("notice.txt", text.encode(), "text/plain")])
    proofreading_calls = [c for c in fake.calls
                          if "document_data" in c and "RETRY" not in c
                          and "error_id=" not in c]
    retry_calls = [c for c in fake.calls if "RETRY" in c]
    assert proofreading_calls and len(retry_calls) == 1  # exactly once
    proof = [f for f in results["findings"]
             if f["source_agent"] == "proofreading"]
    assert proof and all(f["verification_status"] == "APPROVED"
                         for f in proof)
    assert not [f for f in results["findings"]
                if f["verification_status"] == "REJECTED"]
    assert results["stats"]["unsafe_corrections_blocked"] == 0
