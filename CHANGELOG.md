# Changelog

## 2026-12-22 — Simplified Review page (judge feedback: too complex)

Presentation-only redesign; backend, verification logic and meaning
protection unchanged, every action still calls the real API.

- **Three numbers only**: Total issues · Safe corrections · Meaning risks
  (was an 11-tile stats bar).
- **Four filters**: All issues / Safe corrections / Needs review / Blocked
  (search box and category/status/language dropdowns removed).
- **60/40 layout**: original document left with subtle status-coloured
  highlights (green safe, amber needs review, red blocked); clicking a
  highlight focuses its card, clicking a card scrolls to the document text.
- **Simple cards**: category, original → corrected, one-line explanation,
  Accept / Reject. Blocked cards explain why the meaning would change and
  have no Accept button (backend also refuses with HTTP 409). Severity,
  agent name, error ID, verification metadata, protected information,
  source location and word diff moved behind per-card "View details".
- **Bulk actions**: Accept all safe corrections (verified APPROVED,
  non-conflicting only — overlapping/duplicate corrections excluded),
  Undo last action, Download corrected document.
- Meaning Protection list, report/history/comparison exports and Reset
  moved into a collapsed "Advanced details" section; full technical
  detail remains on the Analysis Report page.
- Verified: frontend build OK, backend 117 passed / 1 skipped, live
  no-key smoke (upload → analyze → results with HUMAN_REVIEW_REQUIRED +
  REJECTED findings, undo, export, unsafe test REJECTED).

## 2026-12-22 — Telugu + dedicated Document Comparison workspace

- **Dedicated comparison page**: sidebar opens `/comparison` upload workspace
  (2–5 cards, remove/replace, per-card detected/manual language, optional
  authoritative reference — never assumed correct, Compare enabled ≥2);
  results side-by-side/scrollable with matched sections, highlighted
  mismatches, severity/explanation, missing/additional, human-review
  recommendations, downloadable report. Backend: per-file `languages`,
  `reference_index` persisted (safe DB migration), `comparison.matched_sections`
  in results, >5/<2 validation.
- **Telugu (`te`) fifth language** across frontend (Noto Sans Telugu,
  dashboard lists 5 languages with actual detected count) and backend
  (U+0C00–U+0C7F detection, Telugu proofreading prompts, digits/amount/date
  normalization, whole-word protected terms). Samples 5–8 added.
- Tests: 117 passed, 1 skipped (37 new Telugu/comparison tests).

## 2026-12-21 — Reliability & measurement upgrade

### Bug fixes (cause → fix)

1. **Valid spelling corrections rejected** (`eligble → eligible`).
   Cause: protected-keyword comparison saw a new "eligible" keyword appear.
   Fix: curated multilingual misspelling dictionary (`backend/utils/spelling.py`)
   normalizes known misspellings before comparison; ambiguous confusables go to
   Groq or human review. Removing "not" is still rejected.
2. **Meaning guard missed meaning changes** (`don't have → have`,
   `before → after`, `or → and`, `₹5 lakh → ₹5 crore`, `5 PM → 8 PM`,
   `3 copies → 5 copies`, `Rural → Urban`).
   Cause: only numbers/dates/negations/eligibility keywords compared, as
   unordered sets. Fix: protected extraction now covers contractions,
   logical operators, conditionals, eligibility categories,
   obligations/permissions, before/after, times, lakh/crore/thousand/million
   scale normalization (₹5 lakh = ₹5,00,000), quantities+units incl. number
   words, min/max, names/locations/identifiers — compared with entity/context
   (amount swaps between schemes are caught), with exact reason strings.
   Indic-digit amounts with টাকা/টকা/रुपये are now extracted (previously missed).
3. **False cross-language discrepancies after an inserted paragraph.**
   Cause: positional paragraph matching. Fix: semantic one-to-one alignment
   (optional multilingual-e5-small embeddings via
   `backend/requirements-embeddings.txt`, lazy-loaded; clearly labelled
   heading+value-anchor+token-overlap fallback when embeddings unavailable —
   never silent positional). Unmatched/missing/additional sections reported
   separately; uncertain pairs go to Groq or manual review.
4. **Hindi/Bengali negation false positives** (न / না inside unrelated words).
   Cause: substring counting for non-ASCII. Fix: Unicode-aware whole-word /
   phrase matching respecting combining marks, all four languages.
5. **Fail-open verification** (Groq failure/omission could yield APPROVED).
   Fix: fail-safe — deterministic-unsafe always REJECTED; Groq
   failure/timeout/invalid JSON/omitted result → HUMAN_REVIEW_REQUIRED;
   without a key only low-risk deterministic classes auto-approve; enforced in
   backend accept/resolve/export APIs (409 for unsafe ordinary-accept), with
   audit trail. Retry can never make an unsafe correction exportable.
6. **Table corrections lost on DOCX export.**
   Cause: export only edited body paragraphs. Fix: stable source-location IDs
   (paragraph / table / row / cell / cell-paragraph / PDF page), exact-location
   editing incl. merged cells, repeated text, multi-run spans; formatting,
   headers/footers and images preserved; only accepted+approved corrections.

### Added
- **Benchmark module** (`benchmarks/`): 100 labelled pairs (25 per language,
  50 safe / 50 unsafe), `evaluate.py` (deterministic / Groq-only / hybrid,
  unsafe = positive class, abstentions counted), real `results.json` +
  `EVALUATION_REPORT.md`. Deterministic: **97% accuracy** (TP 47, TN 50,
  FP 0, FN 3). Hybrid without key: 89 correct + 11 human-review abstentions,
  0 unsafe approved. Groq-only pending a real API key — no fabricated numbers.
- **Evaluation Dashboard** (`/evaluation`) from real benchmark results.
- **Review page**: side-by-side word diff (red removed / green added),
  protected information, exact verification reason, source location,
  manual resolve for uncertain corrections; unsafe cannot be accepted/exported.
- **PDF**: page-wise extraction with page numbers, comparison, clear
  empty/scanned-PDF error (OCR not supported), multilingual PDF sample
  (`sample_documents/sample4_...pdf`).
- **Tests**: 79 passed, 1 skipped (optional live Groq), incl. regression
  tests for all six bugs. Original 14 tests still pass.
- Architecture diagram (`docs/architecture.svg/.png`), demo guide
  (`DEMO_GUIDE.md`).

### Honest limitations
- Embeddings alignment is code-complete but optional/heavy (PyTorch); the
  labelled fallback is what runs by default and in tests.
- Live Groq behaviour still needs verification with a real key.
- Proper-noun protection is a capitalization heuristic; Indic role-reversal
  grammar cases abstain to Groq/human review (the 3 deterministic misses).
