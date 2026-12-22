# BhashaGuard AI — Shared API Contract (all builders follow exactly)

Base: backend http://localhost:8000, frontend Vite proxies /api -> :8000.
Groq ONLY for LLM (llama-3.3-70b-versatile default, env-configurable). No other LLM providers anywhere.

## Endpoints
- GET /api/health -> {status:"ok", groq_configured:bool, groq_model:str, ai_available:bool, message:str}
- POST /api/documents/upload (multipart: files[] multiple, mode: "single"|"comparison", language: "auto"|"en"|"hi"|"bn"|"as"|"te") -> 201 {document_id, mode, files:[{filename,size,content_type,detected_language,paragraph_count,word_count}], status:"uploaded"}
  Also paste text: POST /api/documents/upload-text {text, filename?, mode, language} -> same shape. (Extra endpoint allowed.)
- POST /api/documents/analyze {document_id} -> 202 {document_id, status:"processing"} (runs LangGraph in background thread; for comparison mode same endpoint runs comparison too)
- POST /api/documents/compare {document_id} -> 202 same (alias triggering analysis in comparison mode; if single doc, returns 400 detail)
- GET /api/documents/{id}/status -> {document_id, status: uploaded|processing|completed|failed, error?:str, agents:[{name:"extraction"|"language_detection"|"proofreading"|"consistency"|"verification"|"final_review", label, status: pending|running|completed|failed|skipped, findings_count:int, execution_time_ms:int|null, message:str}], processing_time_ms:int|null, ai_available:bool}
- GET /api/documents/{id}/results -> {
    document_id, mode, status, ai_available, ai_message,
    documents:[{filename, detected_language, paragraphs:[{paragraph_id:int, text, style}]}],
    findings:[Finding], discrepancies:[Discrepancy], meaning_protection:[MeaningItem],
    stats:{total_words,total_paragraphs,detected_languages:[],total_findings,spelling_errors,grammar_errors,formatting_issues,cross_language_discrepancies,unsafe_corrections_blocked,accepted_corrections,pending_corrections,rejected_corrections,processing_time_ms}
  }
- Finding: {error_id:str, document_index:int, paragraph_id:int, original_text, suggested_text, error_type: spelling|grammar|punctuation|sentence_structure|repeated_word|formatting|numerical_consistency|cross_language|meaning_risk, explanation, language, severity: low|medium|high|critical, start_offset:int, end_offset:int, source_agent: proofreading|consistency|verification, verification_status: APPROVED|REJECTED|HUMAN_REVIEW_REQUIRED|NOT_VERIFIED, verification_reason:str, user_status: pending|accepted|rejected}
- Discrepancy: {discrepancy_id, kind: amount|date|percentage|age_limit|identifier|missing_information|contradiction, severity, explanation, values:[{document_index, filename, language, value, passage, paragraph_id}]}
- MeaningItem: {error_id, original_sentence, proposed_correction, decision: APPROVED|REJECTED|HUMAN_REVIEW_REQUIRED, reason, protected_information:[str]}
- POST /api/documents/{id}/accept {error_id} or {error_ids:[...]} (bulk) -> {updated:int, stats}
- POST /api/documents/{id}/reject {error_id} or {error_ids:[...]} -> {updated:int, stats}
- POST /api/documents/{id}/undo {} -> {undone:bool, stats} ; POST /api/documents/{id}/reset {} -> {stats}
- GET /api/documents/{id}/export?format=docx|report|history|discrepancy -> file download (docx corrected approved-only; report/history/discrepancy as .md or .docx — report=DOCX or MD, choose MD text; history JSON/MD; discrepancy MD). Frontend links directly.
- GET /api/documents/{id}/report -> JSON {document_id, stats, findings, discrepancies, meaning_protection, generated_at}
- GET /api/documents/history -> {documents:[{document_id, filenames:[], uploaded_at, languages:[], findings_count, status, mode}]}
- DELETE /api/documents/{id} -> {deleted:true}
- POST /api/verification/test-unsafe {original_sentence, proposed_correction} -> {decision, reason, protected_information, ai_available} (labelled demo test of real verification logic; deterministic checks always run, Groq added if key present)
- GET /api/samples -> {samples:[{id, title, description, files:[filename]}]} ; GET /api/samples/{sample_id}/download/{filename} -> file. (Sample docs served from sample_documents/)
Errors: {detail: str} with proper HTTP codes.

## No-key behaviour
Without GROQ_API_KEY: health ai_available=false; analysis still runs deterministic consistency (formatting/regex numbers/dates/repeated words) + verification python checks; proofreading/cross-language semantic marked skipped with clear message; findings only from deterministic logic; NEVER hardcoded/fake AI results.

## Frontend routes (react-router or state-based pages, either ok)
Landing (/), Dashboard (/dashboard), Processing (/processing/:id), Review editor (/review/:id), Comparison (/comparison/:id), Report (/report/:id), History (/history), Settings (simple, in dashboard sidebar).
Design: premium light, navy #0F172A, teal #0D9488/#14B8A6, bg #F8FAFC, border #E2E8F0, secondary text #64748B, Inter/Plus Jakarta + Noto Sans Devanagari/Bengali via Google Fonts. Lucide icons. Framer Motion subtle.
Disclosure banner: document text sent to external AI API (Groq) for analysis; use synthetic/non-confidential docs for demo.


## 2026-12-22 additions
- Upload multipart optional `languages` (JSON array parallel to files[]; auto/en/hi/bn/as/te) and `reference_index` (int, -1/none). Comparison mode requires 2–5 files; >5 rejected.
- Upload response files[] add `detected_languages`, effective `language`, `status`; top-level `reference_index`.
- Results add top-level `reference_index`, documents[] language fields, and `comparison{reference_index,anchor_document_index,method,matched_sections[{section_id,status,similarity,alignment_status,missing_document_indexes,entries[]}]}`.
- Health adds `supported_languages` incl. `{code:"te",name:"Telugu (తెలుగు)"}`. Samples carry `mode` + per-file `languages`.
- Frontend route `/comparison` is the upload workspace; `/comparison/:id` results.
