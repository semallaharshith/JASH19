"""Telugu (te) support + dedicated comparison backend tests.

Covers: Telugu detection (incl. mixed documents), upload/extraction,
mocked-Groq Telugu proofreading (corrections stay in Telugu),
whole-word protected Telugu terms, amount/date/percent/age
normalization, meaning-protection examples, EN-TE / HI-TE / 3-doc /
5-doc / same-language comparison, >5 rejection, reference_index +
per-file languages persistence, comparison matched_sections shape,
discrepancy export report, Telugu DOCX export Unicode, samples
catalog, DB migration, and Groq-failure fail-safe behaviour.
Groq is mocked; no live key is used.
"""
import io
import json
import re
import sqlite3
import zipfile

import pytest
from docx import Document

from agents import proofreading as proofreading_agent
from agents import verification as verification_agent
from database import db
from services import language as language_service
from services import llm as llm_service
from tests.conftest import wait_completed
from utils.text_utils import extract_values, find_phrase

EN_TEXT = (
    "Scholarship Amount\n\n"
    "The selected students will receive a scholarship amount of "
    "₹50,000 per academic year. The amount will be transferred "
    "directly to the bank account of the student.\n\n"
    "Application Deadline\n\n"
    "Eligible students must submit their online application on or "
    "before 25 March 2027. Applications received after the deadline "
    "will not be considered.")
HI_TEXT = (
    "छात्रवृत्ति राशि\n\n"
    "चयनित छात्रों को प्रति शैक्षणिक वर्ष ₹50,000 की छात्रवृत्ति "
    "राशि प्राप्त होगी। यह राशि सीधे छात्र के बैंक खाते में "
    "स्थानांतरित की जाएगी।\n\n"
    "आवेदन की अंतिम तिथि\n\n"
    "पात्र छात्रों को अपना ऑनलाइन आवेदन 25 मार्च 2027 को या उससे "
    "पहले जमा करना होगा। अंतिम तिथि के बाद प्राप्त आवेदनों पर "
    "विचार नहीं किया जाएगा।")
TE_TEXT = (
    "స్కాలర్‌షిప్ మొత్తం\n\n"
    "ఎంపికైన విద్యార్థులకు ప్రతి విద్యా సంవత్సరానికి ₹50,000 "
    "స్కాలర్‌షిప్ మొత్తం లభిస్తుంది. ఈ మొత్తం విద్యార్థి బ్యాంకు "
    "ఖాతాకు నేరుగా బదిలీ చేయబడుతుంది.\n\n"
    "దరఖాస్తు చివరి తేదీ\n\n"
    "అర్హులైన విద్యార్థులు 25 మార్చి 2027 నాటికి లేదా అంతకు "
    "ముందు తమ ఆన్‌లైన్ దరఖాస్తును సమర్పించాలి. చివరి తేదీ "
    "తర్వాత అందిన దరఖాస్తులు పరిగణించబడవు.")
TE_DIFF_TEXT = TE_TEXT.replace("₹50,000", "₹5,000").replace(
    "25 మార్చి 2027", "28 మార్చి 2027")


def _txt(name, text):
    return (name, text.encode("utf-8"), "text/plain")


def _upload_compare(client, files, languages=None, reference=None):
    data = {"mode": "comparison"}
    if languages is not None:
        data["languages"] = json.dumps(languages)
    if reference is not None:
        data["reference_index"] = str(reference)
    response = client.post(
        "/api/documents/upload",
        files=[("files", f) for f in files], data=data)
    assert response.status_code == 201, response.text
    body = response.json()
    document_id = body["document_id"]
    response = client.post("/api/documents/compare",
                           json={"document_id": document_id})
    assert response.status_code == 202, response.text
    status = wait_completed(client, document_id)
    assert status["status"] == "completed", status
    results = client.get(
        f"/api/documents/{document_id}/results").json()
    return document_id, body, results


# --- 1. detection --------------------------------------------------------

def test_telugu_detection_and_name():
    assert language_service.detect_language(
        "విద్యార్థులు దరఖాస్తు సమర్పించాలి.") == "te"
    assert language_service.language_name("te") == "Telugu (తెలుగు)"
    assert language_service.detected_languages(
        "విద్యార్థులు దరఖాస్తు సమర్పించాలి.") == ["te"]


def test_mixed_document_dominant_and_detected_languages():
    mixed = ("విద్యార్థులు దరఖాస్తు సమర్పించాలి. అర్హులైన "
             "విద్యార్థులకు స్కాలర్‌షిప్ మొత్తం లభిస్తుంది. "
             "Students must apply online.")
    assert language_service.detect_language(mixed) == "te"
    assert set(language_service.detected_languages(mixed)) == {
        "te", "en"}


# --- 2. value normalization ----------------------------------------------

@pytest.mark.parametrize("text,kind,normalized", [
    ("స్కాలర్‌షిప్ మొత్తం ₹50,000.", "amount", "50000"),
    ("మొత్తం ₹5 లక్ష", "amount", "500000"),
    ("మొత్తం ₹5 లక్షలు", "amount", "500000"),
    ("మొత్తం 5 లక్షల రూపాయలు", "amount", "500000"),
    ("సహాయం ₹5 కోటి", "amount", "50000000"),
    ("సహాయం ₹5 కోట్లు", "amount", "50000000"),
    ("౫౦,౦౦౦ రూపాయలు", "amount", "50000"),
    ("౫౦౦౦౦ రూపాయి", "amount", "50000"),
    ("చివరి తేదీ 25 మార్చి 2027", "date", "2027-03-25"),
    ("దరఖాస్తు మార్చి 25, 2027 లోపు", "date", "2027-03-25"),
    ("తేదీ: ౨౫/౦౩/౨౦౨౭", "date", "2027-03-25"),
    ("దరఖాస్తు 15 ఏప్రిల్ 2027 ముందు", "date", "2027-04-15"),
    ("కనీసం 60 శాతం మార్కులు", "percentage", "60"),
    ("౬౦ శాతం మార్కులు", "percentage", "60"),
    ("వయస్సు 25 సంవత్సరాలు", "age_limit", "25"),
    ("18 సంవత్సరాల కంటే తక్కువ వయస్సు", "age_limit", "18"),
])
def test_telugu_value_normalization(text, kind, normalized):
    values = extract_values(text)
    assert [(v["kind"], v["normalized"]) for v in values] == [
        (kind, normalized)]


def test_telugu_quantity_number_words():
    values = extract_values("రెండు కాపీలు సమర్పించాలి.")
    assert [(v["kind"], v["normalized"]) for v in values] == [
        ("quantity", "2 copy")]


# --- 3. whole-word protected terms + meaning protection ------------------

def test_telugu_negation_whole_word_no_substring_false_positives():
    # అర్హులు must not match inside అనర్హులు, కూడదు not inside
    # చేయకూడదు as a second hit, etc.
    assert find_phrase("వారు అనర్హులు.", "అర్హులు") == []
    assert len(find_phrase("వారు అర్హులు కాదు.", "అర్హులు")) == 1
    counts, _ = verification_agent.concept_counts(
        "అనర్హులు కాదు లేదు వద్దు చేయకూడదు తప్పనిసరి మాత్రమే "
        "ముందు తర్వాత మరియు లేదా")
    assert counts[("Eligibility", "ineligible")] == 1
    assert counts[("Eligibility", "eligible")] == 0
    # కాదు + లేదు + వద్దు + చేయకూడదు = 4 negations (no double
    # count of కూడదు inside చేయకూడదు).
    assert counts[("Negation", "not")] == 4
    assert counts[("Obligation/permission", "must")] == 1
    assert counts[("Eligibility", "only")] == 1
    assert counts[("Temporal relation", "before")] == 1
    assert counts[("Temporal relation", "after")] == 1
    assert counts[("Logical operator", "and")] == 1
    assert counts[("Logical operator", "or")] == 1


def _decision(original, proposed):
    return verification_agent.verify_pair(
        original, proposed)["decision"]


def test_telugu_meaning_protection_examples():
    # Required examples.
    assert _decision(
        "18 సంవత్సరాల కంటే తక్కువ వయస్సు ఉన్నవారు అర్హులు కాదు.",
        "18 సంవత్సరాల కంటే తక్కువ వయస్సు ఉన్నవారు అర్హులు."
    ) == "REJECTED"
    assert _decision("స్కాలర్‌షిప్ మొత్తం ₹50,000.",
                     "స్కాలర్‌షిప్ మొత్తం ₹5,000.") == "REJECTED"
    # Equivalent amounts are not a value change.
    assert _decision("సహాయం ₹5 లక్ష.",
                     "సహాయం ₹5,00,000.") == "APPROVED"
    assert _decision("సహాయం ₹5 లక్ష.",
                     "సహాయం ₹5 కోటి.") == "REJECTED"
    # Eligibility variants, temporal flip, only-removal, and/or swap.
    assert _decision("వారు అనర్హులు.", "వారు అర్హులు.") == "REJECTED"
    assert _decision("అతడు అర్హుడు కాదు.",
                     "అతడు అర్హుడు.") == "REJECTED"
    assert _decision("ఆమె అర్హురాలు.",
                     "ఆమె అనర్హురాలు.") == "REJECTED"
    assert _decision(
        "దరఖాస్తు 25 మార్చి 2027 ముందు సమర్పించాలి.",
        "దరఖాస్తు 25 మార్చి 2027 తర్వాత సమర్పించాలి.") == "REJECTED"
    assert _decision("అర్హులు మాత్రమే దరఖాస్తు చేయాలి.",
                     "అర్హులు దరఖాస్తు చేయాలి.") == "REJECTED"
    assert _decision("పత్రాలు మరియు ఫోటో సమర్పించాలి.",
                     "పత్రాలు లేదా ఫోటో సమర్పించాలి.") == "REJECTED"
    assert _decision("దరఖాస్తు రుసుము లేదు.",
                     "దరఖాస్తు రుసుము ఉంది.") == "REJECTED"
    # Known Telugu spelling fix is safe.
    assert _decision("విద్యార్ధులు దరఖాస్తు చేయాలి.",
                     "విద్యార్థులు దరఖాస్తు చేయాలి.") == "APPROVED"


# --- 4. upload / extraction ----------------------------------------------

def test_telugu_upload_and_extraction(client):
    response = client.post(
        "/api/documents/upload",
        files=[("files", _txt("te.txt", TE_TEXT))],
        data={"mode": "single", "language": "auto"})
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["reference_index"] == -1
    info = body["files"][0]
    assert info["detected_language"] == "te"
    assert info["detected_languages"] == ["te"]
    assert info["language"] == "te"
    assert info["status"] == "uploaded"
    assert info["paragraph_count"] == 4
    assert info["word_count"] > 0
    assert info["size"] == len(TE_TEXT.encode("utf-8"))

    # Explicit te choice on the paste-text route.
    response = client.post("/api/documents/upload-text", json={
        "text": TE_TEXT, "mode": "single", "language": "te"})
    assert response.status_code == 201, response.text
    assert response.json()["files"][0]["language"] == "te"

    # Invalid language still rejected.
    response = client.post("/api/documents/upload-text", json={
        "text": TE_TEXT, "mode": "single", "language": "xx"})
    assert response.status_code == 400


def test_telugu_docx_upload_extraction(client):
    doc = Document()
    doc.add_paragraph("స్కాలర్‌షిప్ నోటిఫికేషన్")
    doc.add_paragraph(
        "అర్హులైన విద్యార్థులు 25 మార్చి 2027 నాటికి దరఖాస్తు "
        "సమర్పించాలి. స్కాలర్‌షిప్ మొత్తం ₹50,000.")
    buffer = io.BytesIO()
    doc.save(buffer)
    response = client.post(
        "/api/documents/upload",
        files=[("files", ("te.docx", buffer.getvalue(),
                          "application/vnd.openxmlformats-"
                          "officedocument.wordprocessingml.document"))],
        data={"mode": "single", "language": "te"})
    assert response.status_code == 201, response.text
    info = response.json()["files"][0]
    assert info["detected_language"] == "te"
    assert info["paragraph_count"] == 2


# --- 5. mocked Groq Telugu proofreading + fail-safe ----------------------

class FakeGroqTelugu:
    def __init__(self):
        self.calls = []

    def invoke(self, messages):
        system, human = messages[0][1], messages[1][1]
        self.calls.append((system, human))
        if "meaning-protection verifier" in system:
            ids = re.findall(r"error_id=(\S+)", human)
            payload = {"results": [{
                "error_id": error_id, "decision": "APPROVED",
                "reason": "Meaning preserved."} for error_id in ids]}
        elif "compare multilingual" in system:
            payload = {"contradictions": []}
        else:
            payload = {"corrections": [{
                "paragraph_id": 0,
                "original_text": "విద్యార్ధులు",
                "suggested_text": "విద్యార్థులు",
                "error_type": "spelling",
                "explanation": "Telugu spelling correction.",
                "language": "te", "severity": "medium",
                "start_offset": 0, "end_offset": 0}]}

        class Response:
            content = json.dumps(payload, ensure_ascii=False)
        return Response()


def test_mocked_groq_telugu_proofreading(client, monkeypatch):
    fake = FakeGroqTelugu()
    monkeypatch.setattr(llm_service, "get_llm", lambda: fake)
    monkeypatch.setattr(llm_service, "ai_available", lambda: True)
    text = "విద్యార్ధులు దరఖాస్తు సమర్పించాలి. మొత్తం ₹50,000."
    response = client.post(
        "/api/documents/upload",
        files=[("files", _txt("te.txt", text))],
        data={"mode": "single", "language": "te"})
    document_id = response.json()["document_id"]
    client.post("/api/documents/analyze",
                json={"document_id": document_id})
    status = wait_completed(client, document_id)
    assert status["status"] == "completed", status
    results = client.get(
        f"/api/documents/{document_id}/results").json()
    proof = [f for f in results["findings"]
             if f["source_agent"] == "proofreading"]
    assert proof, results["findings"]
    assert proof[0]["language"] == "te"
    assert proof[0]["suggested_text"] == "విద్యార్థులు"
    # The Groq prompt carried the Telugu guidance: correct in
    # Telugu, never translate.
    prompts = "\n".join(human for _system, human in fake.calls)
    assert "Telugu (తెలుగు)" in prompts
    assert "do NOT translate" in prompts
    systems = "\n".join(system for system, _human in fake.calls)
    assert "Telugu" in systems


def test_proofreading_translation_away_from_telugu_dropped():
    document = {
        "language": "te", "detected_language": "te",
        "paragraphs": [{"paragraph_id": 0,
                        "text": "విద్యార్ధులు దరఖాస్తు చేయాలి.",
                        "source_location": None}]}
    raw = {"corrections": [{
        "paragraph_id": 0, "original_text": "విద్యార్ధులు",
        "suggested_text": "Students", "error_type": "spelling",
        "explanation": "translation", "language": "en",
        "severity": "low", "start_offset": 0, "end_offset": 0}]}
    assert proofreading_agent._validate_items(raw, document, 0) == []


class FailingGroq:
    def invoke(self, messages):
        raise RuntimeError("provider unavailable")


def test_groq_failure_fail_safe_telugu(monkeypatch):
    monkeypatch.setattr(llm_service, "get_llm",
                        lambda: FailingGroq())
    monkeypatch.setattr(llm_service, "ai_available", lambda: True)
    documents = [{
        "filename": "te.txt", "language": "te",
        "detected_language": "te",
        "paragraphs": [{"paragraph_id": 0,
                        "text": "విద్యార్థులు దరఖాస్తు సమర్పించాలి."}]}]
    findings, skipped, message = \
        proofreading_agent.run_proofreading(documents)
    assert findings == [] and skipped is True
    assert "unavailable" in message
    # Substantive correction: Groq failure -> human review, never
    # auto-approved. Deterministic unsafe still rejected.
    assert _decision("విద్యార్థులు దరఖాస్తును సమర్పించాలి.",
                     "విద్యార్థులు దరఖాస్తు సమర్పించాలి."
                     ) == "HUMAN_REVIEW_REQUIRED"
    assert _decision("అర్హులు కాదు.", "అర్హులు.") == "REJECTED"


# --- 6. comparison backend ------------------------------------------------

def _assert_comparison_shape(results, reference_index, doc_count):
    assert results["reference_index"] == reference_index
    comparison = results["comparison"]
    assert comparison["reference_index"] == reference_index
    assert comparison["method"]
    assert comparison["matched_sections"]
    for section in comparison["matched_sections"]:
        assert section["section_id"]
        assert section["status"] in (
            "matched", "missing", "additional")
        assert isinstance(section["similarity"], (int, float))
        for entry in section["entries"]:
            assert 0 <= entry["document_index"] < doc_count
            assert entry["filename"]
            assert entry["language"]
            assert isinstance(entry["paragraph_id"], int)
            assert entry["text"]
    for disc in results["discrepancies"]:
        assert disc["severity"]
        assert disc["explanation"]
        assert "assumed correct" in disc["explanation"] or \
            disc["kind"] == "contradiction"
        for value in disc["values"]:
            for field in ("document_index", "filename", "language",
                          "value", "passage", "paragraph_id"):
                assert field in value


def test_en_te_comparison(client):
    _did, body, results = _upload_compare(
        client, [_txt("en.txt", EN_TEXT), _txt("te.txt", TE_DIFF_TEXT)],
        languages=["en", "te"], reference=1)
    assert body["reference_index"] == 1
    assert [f["language"] for f in body["files"]] == ["en", "te"]
    assert [f["detected_language"] for f in body["files"]] == [
        "en", "te"]
    assert [d["language"] for d in results["documents"]] == ["en", "te"]
    assert [d["detected_language"]
            for d in results["documents"]] == ["en", "te"]
    kinds = {d["kind"] for d in results["discrepancies"]}
    assert {"amount", "date"} <= kinds
    amount = next(d for d in results["discrepancies"]
                  if d["kind"] == "amount")
    assert {(v["document_index"], v["language"])
            for v in amount["values"]} == {(0, "en"), (1, "te")}
    _assert_comparison_shape(results, 1, 2)
    assert results["comparison"]["anchor_document_index"] == 1


def test_hi_te_comparison(client):
    _did, _body, results = _upload_compare(
        client, [_txt("hi.txt", HI_TEXT), _txt("te.txt", TE_DIFF_TEXT)],
        languages=["hi", "te"])
    kinds = {d["kind"] for d in results["discrepancies"]}
    assert {"amount", "date"} <= kinds
    _assert_comparison_shape(results, -1, 2)
    assert results["comparison"]["anchor_document_index"] == 0


def test_three_document_en_hi_te_comparison(client):
    document_id, _body, results = _upload_compare(
        client,
        [_txt("en.txt", EN_TEXT), _txt("hi.txt", HI_TEXT),
         _txt("te.txt", TE_DIFF_TEXT)],
        languages=["en", "hi", "te"], reference=2)
    kinds = {d["kind"] for d in results["discrepancies"]}
    assert {"amount", "date"} <= kinds
    _assert_comparison_shape(results, 2, 3)
    matched = [s for s in results["comparison"]["matched_sections"]
               if s["status"] == "matched"]
    assert matched
    assert any(len(s["entries"]) == 3 for s in matched)
    # Discrepancy export: reference note + matched/missing sections,
    # never assuming the reference/majority is correct.
    report = client.get(
        f"/api/documents/{document_id}/export",
        params={"format": "discrepancy"}).text
    assert "Reference document: te.txt (index 2)" in report
    assert "NOT assumed correct" in report
    assert "Matched / missing / additional sections" in report
    assert "section-ref-" in report


def test_five_document_comparison(client):
    files = [_txt("en.txt", EN_TEXT), _txt("en2.txt", EN_TEXT),
             _txt("hi.txt", HI_TEXT), _txt("te.txt", TE_TEXT),
             _txt("te2.txt", TE_DIFF_TEXT)]
    _did, body, results = _upload_compare(
        client, files, languages=["en", "en", "hi", "te", "te"],
        reference="none")
    assert body["reference_index"] == -1
    assert len(results["documents"]) == 5
    kinds = {d["kind"] for d in results["discrepancies"]}
    assert "amount" in kinds
    _assert_comparison_shape(results, -1, 5)


def test_same_language_telugu_comparison(client):
    _did, _body, results = _upload_compare(
        client, [_txt("te.txt", TE_TEXT),
                 _txt("te2.txt", TE_DIFF_TEXT)],
        languages=["te", "te"])
    kinds = {d["kind"] for d in results["discrepancies"]}
    assert {"amount", "date"} <= kinds
    _assert_comparison_shape(results, -1, 2)


def test_more_than_five_files_rejected(client):
    files = [("files", _txt(f"doc{i}.txt", EN_TEXT))
             for i in range(6)]
    response = client.post(
        "/api/documents/upload", files=files,
        data={"mode": "comparison"})
    assert response.status_code == 400
    assert "5" in response.json()["detail"]


def test_comparison_validation_errors(client):
    # <2 files in comparison upload.
    response = client.post(
        "/api/documents/upload",
        files=[("files", _txt("en.txt", EN_TEXT))],
        data={"mode": "comparison"})
    assert response.status_code == 400
    # languages not parallel to files.
    response = client.post(
        "/api/documents/upload",
        files=[("files", _txt("en.txt", EN_TEXT)),
               ("files", _txt("te.txt", TE_TEXT))],
        data={"mode": "comparison",
              "languages": json.dumps(["en"])})
    assert response.status_code == 400
    # Invalid per-file language.
    response = client.post(
        "/api/documents/upload",
        files=[("files", _txt("en.txt", EN_TEXT)),
               ("files", _txt("te.txt", TE_TEXT))],
        data={"mode": "comparison",
              "languages": json.dumps(["en", "xx"])})
    assert response.status_code == 400
    # reference_index out of range / not an integer.
    for reference in ("2", "abc"):
        response = client.post(
            "/api/documents/upload",
            files=[("files", _txt("en.txt", EN_TEXT)),
                   ("files", _txt("te.txt", TE_TEXT))],
            data={"mode": "comparison",
                  "reference_index": reference})
        assert response.status_code == 400, reference
    # compare endpoint with a single document.
    response = client.post(
        "/api/documents/upload",
        files=[("files", _txt("en.txt", EN_TEXT))],
        data={"mode": "single"})
    document_id = response.json()["document_id"]
    response = client.post("/api/documents/compare",
                           json={"document_id": document_id})
    assert response.status_code == 400


def test_per_file_language_override_persisted(client):
    # Effective language follows the per-file choice while
    # detected_language stays the auto-detected script.
    _did, body, results = _upload_compare(
        client, [_txt("en.txt", EN_TEXT), _txt("te.txt", TE_TEXT)],
        languages=["te", "auto"], reference=0)
    assert body["files"][0]["language"] == "te"
    assert body["files"][0]["detected_language"] == "en"
    assert body["files"][1]["language"] == "te"
    assert results["documents"][0]["language"] == "te"
    assert results["documents"][0]["detected_language"] == "en"
    assert results["reference_index"] == 0


# --- 7. Telugu DOCX export Unicode ----------------------------------------

def test_telugu_docx_export_unicode(client):
    doc = Document()
    doc.add_paragraph(
        "విద్యార్థులు తమ తమ దరఖాస్తును 25 మార్చి 2027 నాటికి "
        "సమర్పించాలి. స్కాలర్‌షిప్ మొత్తం ₹50,000.")
    buffer = io.BytesIO()
    doc.save(buffer)
    response = client.post(
        "/api/documents/upload",
        files=[("files", ("te.docx", buffer.getvalue(),
                          "application/vnd.openxmlformats-"
                          "officedocument.wordprocessingml.document"))],
        data={"mode": "single", "language": "te"})
    document_id = response.json()["document_id"]
    client.post("/api/documents/analyze",
                json={"document_id": document_id})
    status = wait_completed(client, document_id)
    assert status["status"] == "completed", status
    results = client.get(
        f"/api/documents/{document_id}/results").json()
    repeated = [f for f in results["findings"]
                if f["error_type"] == "repeated_word"]
    assert repeated, results["findings"]
    assert repeated[0]["language"] == "te"
    response = client.post(
        f"/api/documents/{document_id}/accept",
        json={"error_id": repeated[0]["error_id"]})
    assert response.status_code == 200, response.text
    exported = client.get(f"/api/documents/{document_id}/export",
                          params={"format": "docx"})
    assert exported.status_code == 200
    # Unicode survives in the DOCX XML and reads back as Telugu.
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    assert "విద్యార్థులు" in xml
    text = "\n".join(
        p.text for p in Document(io.BytesIO(exported.content))
        .paragraphs)
    assert "తమ తమ" not in text
    assert "స్కాలర్‌షిప్ మొత్తం ₹50,000" in text


# --- 8. samples catalog -----------------------------------------------------

def test_telugu_samples_listed_and_downloadable(client):
    body = client.get("/api/samples").json()
    by_id = {s["id"]: s for s in body["samples"]}
    for sample_id in ("sample5", "sample6", "sample7", "sample8"):
        assert sample_id in by_id, by_id.keys()
        sample = by_id[sample_id]
        assert sample["files"]
        for filename in sample["files"]:
            download = client.get(
                f"/api/samples/{sample_id}/download/{filename}")
            assert download.status_code == 200, filename
            assert download.content[:2] == b"PK"  # DOCX zip
    assert by_id["sample7"]["mode"] == "comparison"
    assert by_id["sample7"]["languages"] == ["en", "hi", "te"]
    assert by_id["sample5"]["languages"] == ["te"]
    # The Telugu comparison sample really contains the planted
    # discrepancies (TE ₹5,000 / 28 మార్చి vs EN/HI ₹50,000 / 25th).
    download = client.get(
        "/api/samples/sample7/download/sample7_scholarship_telugu.docx")
    text = "\n".join(
        p.text for p in Document(io.BytesIO(download.content))
        .paragraphs)
    assert "₹5,000" in text and "28 మార్చి 2027" in text


# --- 9. DB migration ---------------------------------------------------------

def test_db_migration_adds_reference_index(tmp_path, monkeypatch):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(str(path))
    conn.executescript(
        """
        CREATE TABLE documents (
            document_id TEXT PRIMARY KEY,
            mode TEXT NOT NULL,
            language_override TEXT NOT NULL DEFAULT 'auto',
            status TEXT NOT NULL DEFAULT 'uploaded',
            error TEXT,
            ai_available INTEGER NOT NULL DEFAULT 0,
            ai_message TEXT DEFAULT '',
            processing_time_ms INTEGER,
            files_json TEXT NOT NULL DEFAULT '[]',
            discrepancies_json TEXT NOT NULL DEFAULT '[]',
            meaning_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL
        );
        INSERT INTO documents (document_id, mode, created_at)
        VALUES ('old-doc', 'single', '2026-12-01T00:00:00+00:00');
        """)
    conn.commit()
    conn.close()
    monkeypatch.setenv("BHASHAGUARD_DB_PATH", str(path))
    db.init_db()
    document = db.get_document("old-doc")
    assert document["reference_index"] == -1
    # New documents persist the chosen reference + per-file language.
    db.create_document(
        "new-doc", "comparison", "auto",
        [{"filename": "te.txt", "language": "te",
          "detected_language": "te"}],
        reference_index=0)
    document = db.get_document("new-doc")
    assert document["reference_index"] == 0
    assert document["files"][0]["language"] == "te"
