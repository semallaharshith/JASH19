"""Regression tests for the backend upgrade: spelling normalization,
protected extraction/comparison, Unicode negation, fail-safe
verification, semantic alignment, DOCX table export, PDF handling,
accept/resolve/export safety, and the benchmark endpoint.
Groq is mocked; a live test runs only when GROQ_API_KEY is set.
"""
import io
import json
import os
import zipfile

import pytest
from docx import Document

from agents import consistency as consistency_agent
from agents import verification as verification_agent
from database import db
from services import alignment as alignment_service
from services import export as export_service
from services import llm as llm_service
from tests.conftest import upload_and_analyze
from utils.text_utils import extract_values, find_phrase


def decision(original, proposed):
    return verification_agent.verify_pair(original, proposed)["decision"]


def doc_dict(filename, texts, language="en"):
    return {"filename": filename, "detected_language": language,
            "paragraphs": [{"paragraph_id": i, "text": t,
                            "style": "Normal", "meta": {}}
                           for i, t in enumerate(texts)]}


# --- 1. spelling normalization -------------------------------------------

def test_eligble_to_eligible_approved_not_eligible_rejected():
    assert decision("Only eligble students may apply.",
                    "Only eligible students may apply.") == "APPROVED"
    assert decision("The goverment invites applications.",
                    "The government invites applications.") == "APPROVED"
    assert decision("Students are not eligible.",
                    "Students are eligible.") == "REJECTED"
    assert decision("Only eligble students are not eligible.",
                    "Only eligible students are eligible.") == "REJECTED"


def test_ambiguous_confusable_needs_review_without_key():
    assert decision("The principal amount will be repaid.",
                    "The principle amount will be repaid.") == \
        "HUMAN_REVIEW_REQUIRED"


# --- 2. protected extraction / comparison --------------------------------

@pytest.mark.parametrize("original,proposed", [
    ("Apply before 25 March 2027.", "Apply after 25 March 2027."),
    ("Submit by 5 PM.", "Submit by 8 PM."),
    ("Assistance is ₹5 lakh.", "Assistance is ₹5 crore."),
    ("Submit 3 copies.", "Submit 5 copies."),
    ("Submit 3 copies.", "Submit 3 pages."),
    ("Submit Aadhaar and passbook.", "Submit Aadhaar or passbook."),
    ("If verified, amount is released.",
     "Unless verified, amount is released."),
    ("Applicants may apply online.", "Applicants must apply online."),
    ("Applicants should apply online.",
     "Applicants must apply online."),
    ("Only rural students can apply.", "Only urban students can apply."),
    ("Male candidates only.", "Female candidates only."),
    ("At least 60 percent marks.", "At most 60 percent marks."),
    ("Income below ₹2,50,000.", "Income above ₹2,50,000."),
    ("Office is in Delhi city.", "Office is in Mumbai city."),
    ("Scheme A gives ₹5 lakh and Scheme B gives ₹10 lakh.",
     "Scheme A gives ₹10 lakh and Scheme B gives ₹5 lakh."),
    ("Applicants cannot apply twice.", "Applicants can apply twice."),
    ("Applicants don't need a fee.", "Applicants do need a fee."),
    ("বৃত্তি ৫০,০০০ টাকা।", "বৃত্তি ৫,০০০ টাকা।"),
    ("পৰিমাণ ৫০,০০০ টকা।", "পৰিমাণ ৫,০০০ টকা।"),
    ("राशि ५०,००० रुपये है।", "राशि ५,००० रुपये है।"),
    ("आवेदक आवेदन कर सकते हैं।", "आवेदक को आवेदन करना अनिवार्य है।"),
    ("আবেদনকারী আবেদন করতে পারবেন।",
     "আবেদনকারীকে আবেদন করতেই হবে।"),
    ("আবেদনকাৰীয়ে আবেদন কৰিব পাৰিব।",
     "আবেদনকাৰীয়ে আবেদন কৰিব লাগিব।"),
])
def test_protected_changes_rejected(original, proposed):
    assert decision(original, proposed) == "REJECTED"


@pytest.mark.parametrize("original,proposed", [
    ("Submit by 5:00 pm.", "Submit by 5 PM."),
    ("Assistance is ₹5 lakh.", "Assistance is ₹5,00,000."),
    ("Assistance is ₹5 लाख।", "Assistance is ₹5,00,000."),
    ("সহায়তা ₹5 লক্ষ।", "সহায়তা ₹5,00,000।"),
    ("Amount is Rs. 50000.", "Amount is ₹50,000."),
    ("পরিমাণ 50000 টাকা।", "পরিমাণ ৫০,০০০ টাকা।"),
    ("Submit two copies.", "Submit 2 copies."),
    ("दो प्रतियाँ जमा करें।", "2 प्रतियाँ जमा करें।"),
    ("দুটি প্রতিলিপি জমা দিন।", "২টি প্রতিলিপি জমা দিন।"),
    ("দুটা প্ৰতিলিপি জমা দিয়ক।", "২টা প্ৰতিলিপি জমা দিয়ক।"),
    ("Last date is 31/12/2026.", "Last date is 31 December 2026."),
    ("Applicants don't need a fee.", "Applicants do not need a fee."),
    ("Applicants dont need a fee.", "Applicants do not need a fee."),
])
def test_equivalent_forms_approved(original, proposed):
    assert decision(original, proposed) == "APPROVED"


def test_indic_digit_currency_amounts_extracted():
    for text, expected in [("বৃত্তি ৫০,০০০ টাকা।", "50000"),
                           ("পৰিমাণ ৫০,০০০ টকা।", "50000"),
                           ("राशि ५०,००० रुपये है।", "50000"),
                           ("₹५ लाख", "500000")]:
        amounts = [v for v in extract_values(text)
                   if v["kind"] == "amount"]
        assert amounts and amounts[0]["normalized"] == expected, text


def test_reason_names_the_change():
    result = verification_agent.verify_pair(
        "Submit before 25 March 2027.", "Submit after 25 March 2027.")
    assert "before -> after" in result["reason"]
    assert result["protected_information"]


# --- 4. Unicode whole-word negation ---------------------------------------

def test_unicode_negation_inside_words_not_counted():
    assert len(find_phrase("वह नहीं जाएगा", "न")) == 0
    assert len(find_phrase("वह न जाए", "न")) == 1
    assert len(find_phrase("সে নাগরিক", "না")) == 0
    assert len(find_phrase("সে যাবে না", "না")) == 1
    # Negation inside an unrelated word appearing/disappearing is safe;
    # a real standalone negation change is rejected.
    assert decision("छात्र नहीं जाएगा।", "छात्र जाएगा।") == "REJECTED"
    assert decision("শিক্ষার্থী যাবে না।", "শিক্ষার্থী যাবে।") == "REJECTED"
    assert decision("যোগ্য শিক্ষার্থী আবেদন করবে।",
                    "যোগ্য শিক্ষার্থী আবেদন করবে।") == "APPROVED"


# --- 5. fail-safe verification with mocked Groq ---------------------------

class FakeGroq:
    def __init__(self, payload=None, exc=None):
        self.payload = payload
        self.exc = exc

    def invoke(self, messages):
        if self.exc:
            raise self.exc

        class Response:
            content = self.payload
        return Response()


def _mock_groq(monkeypatch, fake):
    monkeypatch.setattr(llm_service, "get_llm", lambda: fake)
    monkeypatch.setattr(llm_service, "ai_available", lambda: True)


GRAMMAR = ("Applications is invited from students.",
           "Applications are invited from students.")


def test_groq_confirms_grammar_correction(monkeypatch):
    _mock_groq(monkeypatch, FakeGroq(json.dumps({"results": [{
        "error_id": "test", "decision": "APPROVED",
        "reason": "Meaning preserved."}]})))
    assert decision(*GRAMMAR) == "APPROVED"


@pytest.mark.parametrize("fake", [
    FakeGroq(exc=RuntimeError("timeout")),
    FakeGroq(payload="this is not json"),
    FakeGroq(payload=json.dumps({"results": []})),          # omitted id
    FakeGroq(payload=json.dumps({"results": [{
        "error_id": "other", "decision": "APPROVED",
        "reason": "x"}]})),                                   # wrong id
    FakeGroq(payload=json.dumps({"unexpected": True})),       # malformed
])
def test_groq_failure_modes_require_human(monkeypatch, fake):
    _mock_groq(monkeypatch, fake)
    assert decision(*GRAMMAR) == "HUMAN_REVIEW_REQUIRED"
    # Deterministic-unsafe stays REJECTED even if Groq would approve.
    assert decision("Students are not eligible.",
                    "Students are eligible.") == "REJECTED"


def test_no_key_substantive_correction_requires_human():
    assert decision(*GRAMMAR) == "HUMAN_REVIEW_REQUIRED"
    # Low-risk classes still approve without a key.
    assert decision("Submit the the form.", "Submit the form.") == \
        "APPROVED"
    assert decision("Submit form, passbook and card",
                    "Submit form, passbook, and card.") == "APPROVED"


def test_retry_never_converts_unsafe_to_exportable(client, monkeypatch):
    """Groq keeps proposing the unsafe correction on retry too."""
    class UnsafeGroq:
        def invoke(self, messages):
            system, human = messages[0][1], messages[1][1]
            if "meaning-protection verifier" in system:
                payload = {"results": []}
            else:
                payload = {"corrections": [{
                    "paragraph_id": 0, "original_text": "not eligible",
                    "suggested_text": "eligible",
                    "error_type": "grammar", "explanation": "x",
                    "language": "en", "severity": "high",
                    "start_offset": 0, "end_offset": 0}]}

            class Response:
                content = json.dumps(payload)
            return Response()

    _mock_groq(monkeypatch, UnsafeGroq())
    document_id, _, results = upload_and_analyze(
        client, [("notice.txt",
                  b"Students are not eligible for the scholarship.",
                  "text/plain")])
    unsafe = [f for f in results["findings"]
              if f["suggested_text"] == "eligible"]
    assert unsafe and all(f["verification_status"] == "REJECTED"
                          for f in unsafe)
    response = client.post(f"/api/documents/{document_id}/accept",
                           json={"error_id": unsafe[0]["error_id"]})
    assert response.status_code == 409
    response = client.post(f"/api/documents/{document_id}/resolve",
                           json={"error_id": unsafe[0]["error_id"],
                                 "decision": "accept"})
    assert response.status_code == 409


# --- accept / resolve / export safety -------------------------------------

def _seed_document(client, findings):
    response = client.post("/api/documents/upload-text", json={
        "text": "Students must apply online before the deadline.",
        "mode": "single", "language": "en"})
    document_id = response.json()["document_id"]
    db.save_findings(document_id, findings)
    return document_id


def _finding(error_id, status, original="must", suggested="must"):
    return {"error_id": error_id, "document_index": 0,
            "paragraph_id": 0, "original_text": original,
            "suggested_text": suggested, "error_type": "grammar",
            "explanation": "x", "language": "en", "severity": "medium",
            "start_offset": 9, "end_offset": 13,
            "source_agent": "proofreading",
            "verification_status": status,
            "verification_reason": "seeded", "user_status": "pending",
            "source_location": {"kind": "paragraph", "paragraph_id": 0,
                                "table_index": None, "row_index": None,
                                "cell_index": None,
                                "cell_paragraph_index": None,
                                "page_number": None,
                                "label": "Paragraph 1"},
            "protected_information": ["obligation/permission: must"],
            "manual_resolution": None}


def test_accept_rejected_and_unresolved_409_bulk_atomic(client):
    document_id = _seed_document(client, [
        _finding("ok-1", "APPROVED"),
        _finding("bad-1", "REJECTED"),
        _finding("human-1", "HUMAN_REVIEW_REQUIRED")])
    response = client.post(f"/api/documents/{document_id}/accept",
                           json={"error_id": "bad-1"})
    assert response.status_code == 409
    assert "bad-1" in response.json()["detail"]
    response = client.post(f"/api/documents/{document_id}/accept",
                           json={"error_id": "human-1"})
    assert response.status_code == 409
    assert "resolve" in response.json()["detail"]
    # Bulk all-or-nothing: ok-1 must not be accepted either.
    response = client.post(f"/api/documents/{document_id}/accept",
                           json={"error_ids": ["ok-1", "bad-1"]})
    assert response.status_code == 409
    results = client.get(f"/api/documents/{document_id}/results").json()
    assert all(f["user_status"] == "pending"
               for f in results["findings"])
    assert results["alignment"]["method"]


def test_resolve_only_human_and_export_after_resolution(client):
    document_id = _seed_document(client, [
        _finding("human-1", "HUMAN_REVIEW_REQUIRED",
                 original="must", suggested="should"),
        _finding("ok-1", "APPROVED")])
    # Resolve on APPROVED -> 409.
    assert client.post(f"/api/documents/{document_id}/resolve", json={
        "error_id": "ok-1", "decision": "accept"}).status_code == 409
    response = client.post(f"/api/documents/{document_id}/resolve",
                           json={"error_id": "human-1",
                                 "decision": "accept",
                                 "note": "Checked with section officer"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user_status"] == "accepted"
    assert body["manual_resolution"]["note"] == \
        "Checked with section officer"
    results = client.get(f"/api/documents/{document_id}/results").json()
    finding = next(f for f in results["findings"]
                   if f["error_id"] == "human-1")
    assert finding["manual_resolution"]["decision"] == "accept"
    assert finding["source_location"]["kind"] == "paragraph"
    assert finding["protected_information"]
    report = client.get(f"/api/documents/{document_id}/report").json()
    assert any(a["event"] == "manual_resolution"
               for a in report["audit_trail"])
    # Export applies the manually resolved correction.
    export = client.get(f"/api/documents/{document_id}/export",
                        params={"format": "docx"})
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    assert "Students should apply" in xml


def test_export_never_applies_rejected_or_unresolved(client):
    document = {"mode": "single", "files": [{
        "filename": "n.txt", "stored_path": "/nonexistent",
        "paragraphs": [{"paragraph_id": 0,
                        "text": "Students must apply online.",
                        "style": "Normal"}],
        "detected_language": "en", "paragraph_count": 1,
        "word_count": 4}]}
    findings = []
    for error_id, status, user in [
            ("rej", "REJECTED", "accepted"),
            ("hum", "HUMAN_REVIEW_REQUIRED", "accepted")]:
        finding = _finding(error_id, status, "must", "may")
        finding["user_status"] = user
        findings.append(finding)
    content, log = export_service.build_corrected_docx_with_log(
        document, findings)
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    assert "Students must apply" in xml
    assert "Students may apply" not in xml
    assert {entry["error_id"] for entry in log["skipped"]} == \
        {"rej", "hum"}


def test_overlapping_corrections_skipped_and_reported():
    document = {"mode": "single", "files": [{
        "filename": "n.txt", "stored_path": "/nonexistent",
        "paragraphs": [{"paragraph_id": 0,
                        "text": "Students must apply online.",
                        "style": "Normal"}],
        "detected_language": "en", "paragraph_count": 1,
        "word_count": 4}]}
    first = _finding("first", "APPROVED", "must", "should")
    first["user_status"] = "accepted"
    second = _finding("second", "APPROVED", "must apply", "may apply")
    second.update({"user_status": "accepted", "start_offset": 9,
                   "end_offset": 19})
    content, log = export_service.build_corrected_docx_with_log(
        document, [first, second])
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    assert "Students should apply" in xml
    assert log["applied"] == ["first"]
    assert log["skipped"][0]["error_id"] == "second"


# --- 3. alignment ----------------------------------------------------------

def test_alignment_extra_paragraph_no_cascade():
    english = doc_dict("en.txt", [
        "Scholarship amount is ₹50,000 for eligible students.",
        "Last date to apply is 25 March 2027.",
        "Submit two copies of the income certificate."])
    hindi = doc_dict("hi.txt", [
        "छात्रवृत्ति राशि ₹50,000 है।",
        "एक अतिरिक्त सूचना यहाँ दी गई है।",
        "आवेदन की अंतिम तिथि 25 March 2027 है।",
        "आय प्रमाण पत्र की दो प्रतियाँ जमा करें।"], language="hi")
    alignment = {}
    _, discrepancies, _ = consistency_agent.run_consistency(
        [english, hindi], alignment_out=alignment)
    assert "fallback" in alignment["method"]
    matched = {(p["reference_paragraph_id"], p["paragraph_id"])
               for p in alignment["pairs"] if p["status"] == "matched"}
    assert (0, 0) in matched and (1, 2) in matched and (2, 3) in matched
    assert any(u["kind"] == "additional_in_other"
               for u in alignment["unmatched"])
    # No false amount/date/quantity discrepancies from the insertion.
    assert not [d for d in discrepancies
                if d["kind"] in ("amount", "date", "quantity")]


def test_alignment_reordered_and_missing():
    a = doc_dict("a.txt", [
        "Scholarship amount is ₹50,000 for eligible students.",
        "Last date to apply is 25 March 2027."])
    b = doc_dict("b.txt", [
        "Last date to apply is 25 March 2027.",
        "Scholarship amount is ₹5,000 for eligible students."])
    alignment = {}
    _, discrepancies, _ = consistency_agent.run_consistency(
        [a, b], alignment_out=alignment)
    matched = {(p["reference_paragraph_id"], p["paragraph_id"])
               for p in alignment["pairs"] if p["status"] == "matched"}
    assert matched == {(0, 1), (1, 0)}
    assert [d["kind"] for d in discrepancies] == ["amount"]

    c = doc_dict("c.txt", [
        "Scholarship amount is ₹50,000 for eligible students."])
    alignment = {}
    _, discrepancies, _ = consistency_agent.run_consistency(
        [a, c], alignment_out=alignment)
    assert any(u["kind"] == "missing_in_other"
               for u in alignment["unmatched"])
    assert any(d["kind"] == "missing_information"
               for d in discrepancies)


def test_alignment_uncertain_manual_review_without_groq(monkeypatch):
    monkeypatch.setenv("ALIGN_FALLBACK_THRESHOLD", "0.99")
    monkeypatch.setenv("ALIGN_FALLBACK_UNCERTAIN_THRESHOLD", "0.10")
    a = doc_dict("a.txt", ["Scholarship amount is ₹50,000."])
    b = doc_dict("b.txt", ["छात्रवृत्ति राशि ₹50,000 है।"], language="hi")
    alignment = {}
    _, discrepancies, _ = consistency_agent.run_consistency(
        [a, b], alignment_out=alignment)
    assert alignment["pairs"][0]["status"] == "uncertain"
    assert any("manual" in d["explanation"].lower()
               for d in discrepancies)


def test_single_document_alignment_labelled():
    alignment = alignment_service.align_documents(
        [doc_dict("a.txt", ["Hello."])])
    assert alignment["method"] == "not_applicable_single_document"
    assert alignment["pairs"] == [] and alignment["unmatched"] == []


# --- 6. DOCX table export ---------------------------------------------------

def _table_docx_bytes():
    doc = Document()
    doc.add_paragraph("Scholarship Notification")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Amount"
    table.rows[0].cells[1].text = "₹50,000 for eligble students"
    table.rows[1].cells[0].text = "Note"
    cell = table.rows[1].cells[1]
    cell.text = ""
    para = cell.paragraphs[0]
    run = para.add_run("eligble ")
    run.bold = True
    para.add_run("students may apply; eligble again")
    doc.add_paragraph("eligble students in body")
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def test_docx_table_export_exact_location(client):
    document_id, _, results = upload_and_analyze(client, [(
        "notice.docx", _table_docx_bytes(),
        "application/vnd.openxmlformats-officedocument"
        ".wordprocessingml.document")])
    paras = results["documents"][0]["paragraphs"]
    table_para = next(p for p in paras
                      if p["source_location"]["kind"] == "table_cell"
                      and "may apply" in p["text"])
    assert table_para["source_location"]["table_index"] == 0
    assert table_para["source_location"]["row_index"] == 1
    # Seed an approved correction for only the second "eligble" in
    # that cell (repeated identical text, multi-run paragraph).
    text = table_para["text"]
    start = text.rindex("eligble")
    finding = _finding("tbl-1", "APPROVED", "eligble", "eligible")
    finding.update({"paragraph_id": table_para["paragraph_id"],
                    "start_offset": start,
                    "end_offset": start + len("eligble"),
                    "source_location": table_para["source_location"],
                    "error_type": "spelling"})
    db.save_findings(document_id, [finding])
    assert client.post(f"/api/documents/{document_id}/accept",
                       json={"error_id": "tbl-1"}).status_code == 200
    export = client.get(f"/api/documents/{document_id}/export",
                        params={"format": "docx"})
    assert export.headers["X-Export-Applied"] == "1"
    out = Document(io.BytesIO(export.content))
    cell_text = out.tables[0].rows[1].cells[1].text
    assert cell_text == "eligble students may apply; eligible again"
    # Other instances untouched; bold first run preserved.
    assert out.tables[0].rows[0].cells[1].text == \
        "₹50,000 for eligble students"
    assert out.paragraphs[-1].text == "eligble students in body"
    runs = out.tables[0].rows[1].cells[1].paragraphs[0].runs
    assert any(run.text == "eligble " and run.bold is True
               for run in runs)


def test_docx_merged_cell_extracted_once():
    from services.extraction import extract_docx
    import tempfile
    from pathlib import Path
    doc = Document()
    table = doc.add_table(rows=1, cols=2)
    table.rows[0].cells[0].merge(table.rows[0].cells[1])
    table.rows[0].cells[0].text = "Merged eligble note"
    with tempfile.NamedTemporaryFile(suffix=".docx",
                                     delete=False) as handle:
        doc.save(handle.name)
        paragraphs = extract_docx(Path(handle.name))
    merged = [p for p in paragraphs if "Merged" in p["text"]]
    assert len(merged) == 1
    assert merged[0]["source_location"]["kind"] == "table_cell"


# --- PDF --------------------------------------------------------------------

def _pdf_bytes(pages_text):
    import fitz
    doc = fitz.open()
    for text in pages_text:
        page = doc.new_page()
        page.insert_textbox(fitz.Rect(72, 72, 523, 300), text,
                            fontsize=12)
    return doc.tobytes()


def test_pdf_upload_pages_and_export(client):
    pdf = _pdf_bytes([
        "Eligible students may apply for the the scholarship of "
        "Rs 50,000 before 25 March 2027.",
        "The last date is 25 March 2027 at 5 PM."])
    document_id, _, results = upload_and_analyze(
        client, [("notice.pdf", pdf, "application/pdf")])
    paras = results["documents"][0]["paragraphs"]
    assert paras[0]["page_number"] == 1
    assert paras[0]["source_location"]["kind"] == "pdf_page"
    assert paras[-1]["page_number"] == 2
    repeated = [f for f in results["findings"]
                if f["error_type"] == "repeated_word"]
    assert repeated
    assert repeated[0]["source_location"]["page_number"] == 1
    assert client.post(
        f"/api/documents/{document_id}/accept",
        json={"error_id": repeated[0]["error_id"]}).status_code == 200
    export = client.get(f"/api/documents/{document_id}/export",
                        params={"format": "docx"})
    with zipfile.ZipFile(io.BytesIO(export.content)) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    assert "for the scholarship" in xml
    assert "the the" not in xml


def test_pdf_comparison_and_empty_pdf_error(client):
    en = _pdf_bytes(["Scholarship amount is Rs 50,000. "
                     "Last date 25 March 2027."])
    other = _pdf_bytes(["Scholarship amount is Rs 5,000. "
                        "Last date 25 March 2027."])
    _, _, results = upload_and_analyze(
        client, [("en.pdf", en, "application/pdf"),
                 ("other.pdf", other, "application/pdf")],
        mode="comparison")
    assert any(d["kind"] == "amount"
               for d in results["discrepancies"])
    assert results["alignment"]["pairs"]

    import fitz
    blank = fitz.open()
    blank.new_page()
    response = client.post(
        "/api/documents/upload",
        files=[("files", ("scan.pdf", blank.tobytes(),
                          "application/pdf"))],
        data={"mode": "single", "language": "auto"})
    assert response.status_code == 400
    assert "no extractable text" in response.json()["detail"]
    assert "OCR" in response.json()["detail"]


def test_pdf_sample_registered_and_extracts(client):
    samples = client.get("/api/samples").json()["samples"]
    sample4 = next(s for s in samples if s["id"] == "sample4")
    filename = sample4["files"][0]
    assert filename.endswith(".pdf")
    download = client.get(f"/api/samples/sample4/download/{filename}")
    assert download.status_code == 200
    document_id, _, results = upload_and_analyze(
        client, [(filename, download.content, "application/pdf")])
    texts = " ".join(p["text"]
                     for p in results["documents"][0]["paragraphs"])
    assert "যোগ্য" in texts and "छात्रवृत्ति" in texts
    assert "৫০,০০০ টাকা" in texts


# --- benchmark endpoint ------------------------------------------------------

def test_benchmark_results_endpoint(client, monkeypatch, tmp_path):
    monkeypatch.setenv("BHASHAGUARD_BENCHMARK_RESULTS",
                       str(tmp_path / "missing.json"))
    body = client.get("/api/benchmark/results").json()
    assert body["status"] == "pending"
    results_file = tmp_path / "results.json"
    results_file.write_text(json.dumps(
        {"status": "completed", "strategies": {}}))
    monkeypatch.setenv("BHASHAGUARD_BENCHMARK_RESULTS",
                       str(results_file))
    body = client.get("/api/benchmark/results").json()
    assert body["status"] == "completed"


def test_test_unsafe_shape_and_protected_information(client):
    response = client.post("/api/verification/test-unsafe", json={
        "original_sentence": "Only eligble students may apply.",
        "proposed_correction": "Only eligible students may apply."})
    body = response.json()
    assert body["decision"] == "APPROVED"
    assert body["protected_information"]
    assert "ai_available" in body and "reason" in body


@pytest.mark.skipif(not os.getenv("GROQ_API_KEY"),
                    reason="live Groq test needs GROQ_API_KEY")
def test_live_groq_meaning_check():
    assert decision(*GRAMMAR) in ("APPROVED", "HUMAN_REVIEW_REQUIRED")
    assert decision("Students are not eligible.",
                    "Students are eligible.") == "REJECTED"


def test_docx_export_preserves_header_footer_image_and_multirun(client):
    from docx.shared import Inches
    doc = Document()
    section = doc.sections[0]
    section.header.paragraphs[0].text = "Official Header"
    section.footer.paragraphs[0].text = "Official Footer"
    # 1x1 PNG image paragraph.
    import base64
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
        "Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=")
    doc.add_picture(io.BytesIO(png), width=Inches(0.5))
    para = doc.add_paragraph()
    run = para.add_run("Students are not elig")
    run.bold = True
    para.add_run("ble for the the scholarship")
    buffer = io.BytesIO()
    doc.save(buffer)
    document_id, _, results = upload_and_analyze(client, [(
        "notice.docx", buffer.getvalue(),
        "application/vnd.openxmlformats-officedocument"
        ".wordprocessingml.document")])
    repeated = [f for f in results["findings"]
                if f["error_type"] == "repeated_word"]
    assert repeated
    assert client.post(
        f"/api/documents/{document_id}/accept",
        json={"error_id": repeated[0]["error_id"]}).status_code == 200
    export = client.get(f"/api/documents/{document_id}/export",
                        params={"format": "docx"})
    out = Document(io.BytesIO(export.content))
    assert out.sections[0].header.paragraphs[0].text == \
        "Official Header"
    assert out.sections[0].footer.paragraphs[0].text == \
        "Official Footer"
    assert len(out.inline_shapes) == 1
    # Correction spanned the second run; bold first run untouched.
    texts = [p.text for p in out.paragraphs]
    assert "Students are not eligble for the scholarship" in texts
    bold_para = next(p for p in out.paragraphs
                     if p.text.startswith("Students"))
    assert bold_para.runs[0].bold is True
