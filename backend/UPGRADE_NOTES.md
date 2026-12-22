# Backend upgrade notes (for coordinator / README)

## New API surface (contract additions implemented)
- Finding gains `source_location`
  `{kind: paragraph|table_cell|pdf_page, paragraph_id, table_index,
  row_index, cell_index, cell_paragraph_index, page_number, label}`
  (nulls where not applicable), `protected_information: [str]`, and
  `manual_resolution` (null or `{decision, note, resolved_at}`).
  Existing fields unchanged. Paragraphs in results also carry
  `source_location` and `page_number`.
- `POST /api/documents/{id}/accept`: 409 `{detail}` listing ids if
  any target is verification-REJECTED (unsafe, cannot ordinary-accept)
  or unresolved HUMAN_REVIEW_REQUIRED (detail directs to resolve).
  Bulk accept is all-or-nothing. NOT_VERIFIED also 409.
- `POST /api/documents/{id}/resolve` `{error_id, decision:
  "accept"|"reject", note?}`: manual resolution ONLY for
  HUMAN_REVIEW_REQUIRED (409 otherwise, including REJECTED).
  Records `user_status` + `manual_resolution` on the finding and in
  meaning protection/report, plus an audit-trail entry
  (`audit_trail` in `GET /report`, verification decisions included).
- Export applies only user-accepted AND (APPROVED or manually
  resolved accept) corrections; never REJECTED / unresolved HUMAN.
  DOCX export returns `X-Export-Applied` / `X-Export-Skipped`
  headers; overlapping corrections are skipped and listed in the
  report/history export log.
- `GET /api/benchmark/results`: serves `benchmarks/results.json`
  verbatim if present, else `{status: "pending", message, results:
  null}`. Read-only.
- Results/report gain `alignment: {method, reference_document_index,
  pairs: [{document_index, reference_paragraph_id, paragraph_id,
  similarity, status: matched|uncertain, reference_text, text}],
  unmatched: [{document_index, other_document_index, paragraph_id,
  kind: missing_in_other|additional_in_other, text}]}`.
  Single-document: method `not_applicable_single_document`, empty
  pairs/unmatched. Before analysis completes: method `pending`.
- `POST /api/verification/test-unsafe` shape unchanged
  (`decision, reason, protected_information, ai_available`).

## Behaviour changes worth documenting in README
- Fail-safe verification: deterministic-unsafe = REJECTED always
  (retry cannot convert it); substantive corrections need Groq
  confirmation or manual resolution; only low-risk deterministic
  classes auto-approve (known-spelling, punctuation, repeated-word,
  equivalent-value formatting, no change). Without a Groq key,
  grammar corrections therefore show HUMAN_REVIEW_REQUIRED.
- Known misspellings are normalized before protected comparison
  (`eligble -> eligible` approves; removing `not` still rejects).
- Protected comparison covers negations/contractions, and/or,
  conditionals, before/after, must/may/should, eligibility
  categories, min/max, dates, times, lakh/crore scale, quantities
  with units and number words, names/locations/identifiers, and
  value swaps between contexts. Indic-digit amounts with
  টাকা/টকা/रुपये are extracted.
- Comparison alignment: optional `intfloat/multilingual-e5-small`
  via `backend/requirements-embeddings.txt` (NOT in base
  requirements; lazy load; `EMBEDDINGS_ENABLED`, `EMBEDDING_MODEL`,
  `ALIGN_THRESHOLD`, `ALIGN_UNCERTAIN_THRESHOLD` in `.env.example`).
  Fallback is labelled `fallback:heading+value-anchor+token-overlap
  (embeddings unavailable)` with `ALIGN_FALLBACK_*` thresholds;
  never silent positional. Uncertain pairs go to Groq if a key is
  present, else a manual-review discrepancy.
  `setup.bat` installs embeddings only when
  `BHASHAGUARD_INSTALL_EMBEDDINGS=1`.
- DOCX export edits a copy of the original at the exact source
  location (tables, merged cells once, repeated text targeted
  instance only, multi-run spans keep first-run formatting;
  styles/headers/footers/images preserved; upload untouched).
  Headers/footers and nested tables are preserved but not extracted
  as reviewable paragraphs.
- PDF: page-wise extraction with page numbers; empty/scanned PDF
  uploads fail with "no extractable text ... OCR is not supported".
  New sample4 PDF (EN/HI/BN/AS, 2 pages) registered in samples.json;
  generated with PyMuPDF + embedded Noto fonts, extraction
  round-trips (rendered Indic shaping may look imperfect in some
  viewers).

## Tests
`backend/tests/test_regressions.py` added. Full suite:
79 passed, 1 skipped (live Groq test, skipif no GROQ_API_KEY),
including the original 14. Benchmark dataset dry-run (no files
written): deterministic 97/100 correct (misses 3 Indic
role-reversal grammar cases that need Groq); hybrid without key
89 correct + 11 HUMAN_REVIEW_REQUIRED abstentions, 0 unsafe
approved, 0 safe rejected. Coordinator to rerun
`benchmarks/evaluate.py` for official numbers.

## Honest limitations
- Embeddings path is code-complete but was not installed/tested in
  this environment (large PyTorch download); fallback alignment is
  what the tests exercise. Thresholds may need tuning on real docs.
- Fallback alignment can leave genuinely corresponding paragraphs
  "uncertain" (e.g. Bengali contact paragraph in sample2) -> manual
  review discrepancy rather than a guessed match.
- Proper-noun protection is a capitalization heuristic; lowercase
  names/locations and Indic-script names are not detected.
- Deterministic checks cannot catch Indic subject/object role
  reversals or every semantic change; those abstain to Groq/human.
- PDF paragraph splitting is block/gap based; complex layouts
  (multi-column, tables in PDF) may merge or split paragraphs.

## Telugu (te) + dedicated comparison backend
- Telugu is a first-class language (`te`, "Telugu (తెలుగు)") across
  config (`LANGUAGES`, `LANGUAGE_NAMES`, `MAX_COMPARISON_FILES=5`),
  schemas (`LanguageCode`/`LanguageChoice`, comparison models),
  validation, detection (Unicode U+0C00–U+0C7F; mixed documents report
  the dominant script plus `detected_languages`), proofreading (Groq
  prompt covers Telugu spelling/grammar/repeated words/punctuation/
  structure/terminology; corrections must stay in Telugu and
  translated suggestions are dropped), consistency (Telugu digits
  ౦–౯, రూపాయలు/రూపాయి, లక్ష/లక్షలు/లక్షల, కోటి/కోట్లు/కోట్ల, తేదీ,
  వయస్సు, శాతం, Telugu month names) and verification (whole-word
  protected terms కాదు/లేదు/వద్దు/చేయకూడదు/అనర్హులు/అర్హులు
  + అర్హుడు/అర్హురాలు variants, తప్పనిసరి, మాత్రమే, ముందు, తర్వాత,
  మరియు, లేదా; no substring false positives, e.g. అర్హులు inside
  అనర్హులు does not count). Still exactly 3 agents, Groq only.
- `POST /api/documents/upload` (multipart): comparison mode takes
  2–5 `files[]` (>5 → 400; `POST /compare` with <2 → 400). Optional
  form fields: `languages` = JSON array parallel to files (each
  auto|en|hi|bn|as|te) and `reference_index` = int, or -1/"none".
  Response: `{document_id, mode, reference_index, status, files:
  [{filename, size, content_type, detected_language,
  detected_languages, language (effective), paragraph_count,
  word_count, status}]}`. `reference_index` is persisted (new
  `documents.reference_index` column, migrated safely, default -1)
  together with each file's effective `language` in the stored file
  metadata. The reference only anchors alignment/grouping for
  display; it (and any majority) is never assumed correct, in
  explanations or reports.
- `GET /api/documents/{id}/results` gains top-level
  `reference_index`, per-document `language` + `detected_language`
  (+ `detected_languages`, counts), and `comparison:
  {reference_index, anchor_document_index, method, matched_sections:
  [{section_id, status: matched|missing|additional, similarity,
  alignment_status, missing_document_indexes, entries:
  [{document_index, filename, language, paragraph_id, text,
  similarity}]}]}` built from the existing semantic alignment
  (`method` honestly labels the heading+anchor fallback when
  embeddings are unavailable; uncertain pairs surface as
  `status:"missing", alignment_status:"uncertain"`). Discrepancy
  values keep document_index/filename/language/value/passage/
  paragraph_id plus severity/explanation. Same-language comparison
  works. The discrepancy export (`format=discrepancy`) includes the
  reference note and matched/missing/additional sections.
- Samples: sample5 Telugu proofreading, sample6 correct Telugu
  scholarship, sample7 EN+HI+TE comparison (planted TE amount/date
  discrepancies), sample8 Telugu meaning protection — listed in
  `sample_documents/samples.json` with `mode` + per-file `languages`
  (also passed through by `GET /api/samples`) and documented in
  `sample_documents/expected_results.md`.
- Tests: `backend/tests/test_telugu_comparison.py` (37 tests).
