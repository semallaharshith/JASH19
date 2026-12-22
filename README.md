# BhashaGuard AI

**Correct the language. Protect the meaning.**

BhashaGuard AI is a multilingual proofreading and consistency-checking system
for official documents — scholarship notifications, circulars, and similar
public notices published in English, Hindi, Bengali, Assamese, and Telugu (తెలుగు). It finds
spelling, grammar, punctuation, and formatting problems, checks that
different language versions of the same document agree with each other, and —
most importantly — verifies that no suggested correction changes what the
document legally means.

> ⚠️ **Disclosure:** document text is sent to an external AI API (Groq) for
> analysis when a Groq API key is configured. Use synthetic or
> non-confidential documents for demos. All sample documents in this
> repository are synthetic; they are not official government notifications.

---

## The problem

Government and institutional notifications are often published in several
languages at once. Two failure modes are common and costly:

1. **Language errors** — misspellings, grammar mistakes, repeated words, and
   inconsistent formatting slip into formal documents and undermine trust.
2. **Cross-language contradictions** — the Hindi version says the scholarship
   is ₹5,000 while the English version says ₹50,000; the Bengali version
   gives a deadline three days later than the others. Applicants act on the
   wrong number.

A naive AI proofreader creates a third, worse failure mode: it "fixes" a
sentence by removing a negation — turning *"the age of the applicant must
**not** exceed 30 years"* into *"must exceed 30 years"* — silently reversing
an eligibility rule. BhashaGuard AI is built so that this can never be
applied automatically: every proposed correction is verified against the
protected meaning of the original sentence before a human can accept it.

## How it works — the three agents

Analysis runs as a LangGraph workflow. Three core agents do the reasoning,
supported by deterministic Python checks that never depend on the AI:

1. **Proofreading Agent** — reads each paragraph and proposes corrections for
   spelling, grammar, punctuation, sentence structure, and repeated words,
   with an explanation and severity for each finding.
2. **Consistency Agent** — compares the language versions of a document
   section by section and flags contradictions in amounts, dates,
   percentages, age limits, and identifiers, plus information present in one
   version but missing in another.
3. **Verification Agent (meaning protection)** — checks every proposed
   correction against the original sentence. If a correction removes or
   reverses a negation, changes a number, amount, date, or age limit, or
   flips an eligibility statement, it is **rejected** or sent to **human
   review** — it is never approved automatically.

Around the agents, the pipeline runs document extraction, language
detection, deterministic formatting/number/date/repeated-word checks, and a
final review that compiles findings, discrepancies, meaning-protection
decisions, and statistics. The reviewer then accepts or rejects each
suggestion in the web UI (individually or in bulk, with undo/reset) and
exports a corrected DOCX containing **only the approved, accepted**
corrections, plus Markdown reports.

## Architecture

```
┌────────────────────────────┐        ┌──────────────────────────────────────┐
│  Frontend (React + Vite)   │  /api  │  Backend (Python, FastAPI, uvicorn)  │
│  http://localhost:5173     │ ─────► │  http://localhost:8000               │
│  Landing · Dashboard ·     │  proxy │                                      │
│  Processing · Review ·     │        │  LangGraph workflow                  │
│  Comparison · Report ·     │        │   ├─ Extraction + language detection │
│  History                   │        │   ├─ 1. Proofreading Agent ──┐       │
└────────────────────────────┘        │   ├─ 2. Consistency Agent ───┤ Groq  │
                                      │   ├─ 3. Verification Agent ──┘ API   │
                                      │   └─ Final review + statistics       │
                                      │  Deterministic Python checks         │
                                      │  (formatting, numbers, dates,        │
                                      │   repeated words, meaning guard)     │
                                      │  SQLite history · DOCX export        │
                                      └──────────────────────────────────────┘
```

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React + Vite, React Router, Tailwind CSS, Lucide icons, Framer Motion |
| Backend | Python 3.10-3.13, FastAPI, uvicorn, LangGraph |
| AI provider | **Groq only** — default model `llama-3.3-70b-versatile` (configurable via `GROQ_MODEL`) |
| Documents | DOCX upload and pasted text; corrected DOCX + Markdown report export |
| Storage | SQLite (document history) |
| Languages | English (`en`), Hindi (`hi`), Bengali (`bn`), Assamese (`as`), Telugu (`te`), auto-detect |

## Quick start (Windows)

Prerequisites: **Python 3.10, 3.11, 3.12 or 3.13** and **Node.js LTS** installed, plus a
free Groq API key (optional — see "Running without an API key" below).

```bat
setup.bat
start.bat
```

- `setup.bat` checks Python/Node, creates `backend\.venv`, installs backend
  requirements, creates `backend\.env` from the example file if missing, and
  installs frontend packages.
- `start.bat` opens the backend (uvicorn, port 8000) and the frontend (Vite
  dev server) in separate windows.
- Then open **http://localhost:5173** in your browser.
  Backend health check: http://localhost:8000/api/health

New to this? Follow the beginner-friendly **[RUN_GUIDE.md](RUN_GUIDE.md)** —
it covers installing Python/Node, getting a free Groq key, and a first run
with the sample documents, step by step.

## Manual setup

### 1. Backend

Windows (Command Prompt / PowerShell):

```bat
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn main:app --reload --port 8000
```

macOS / Linux:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --reload --port 8000
```

### 2. Frontend (in a second terminal)

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` requests to
the backend on port 8000, so no CORS or URL configuration is needed.

### 3. Environment variables (`backend/.env`)

| Variable | Required | Description |
|---|---|---|
| `GROQ_API_KEY` | For AI features | Your Groq API key. Get a free key at https://console.groq.com (API Keys → Create API Key). |
| `GROQ_MODEL` | No | Groq model name. Defaults to `llama-3.3-70b-versatile`. |

Example `backend/.env`:

```ini
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=llama-3.3-70b-versatile
```

Keep the key **only** in `backend/.env`. Never commit it, paste it into
chat/issues, or put it in frontend code. `.env` files are covered by
`.gitignore`.

## Running without an API key

BhashaGuard AI still runs with no `GROQ_API_KEY` configured — it just does
less, honestly:

- `GET /api/health` reports `ai_available: false` with an explanatory
  message, and the UI shows that AI analysis is unavailable.
- Analysis still runs the **deterministic** checks: formatting
  inconsistencies, repeated words, and number/date extraction for
  cross-language amount and deadline discrepancies.
- The verification agent's deterministic meaning-protection checks still
  run, so `POST /api/verification/test-unsafe` still rejects corrections
  that reverse a negation or change a limit.
- AI proofreading and semantic cross-language comparison are marked
  **skipped** with a clear message. The system never fabricates or
  hardcodes AI results to fill the gap.

Add a key to `backend/.env` and restart the backend to enable the full
three-agent analysis.

## Sample documents

Synthetic samples live in [`sample_documents/`](sample_documents/) and are
also downloadable from the app (`GET /api/samples`). Expected findings for
each sample are documented in
[`sample_documents/expected_results.md`](sample_documents/expected_results.md)
(mirrored in [`docs/EXPECTED_RESULTS.md`](docs/EXPECTED_RESULTS.md)).

| Sample | Files | Mode | What it demonstrates |
|---|---|---|---|
| **Sample 1** — English proofreading | `sample1_english_scholarship_notification.docx` | Single | Planted errors: "goverment", "eligble", subject–verb agreement ("Each applicant have…"), repeated word ("the the"), double comma, inconsistent font sizes and heading styles |
| **Sample 2** — Multilingual consistency | `sample2_scholarship_english.docx`, `sample2_scholarship_hindi.docx`, `sample2_scholarship_bengali.docx`, `sample2_scholarship_assamese.docx` | Comparison (all 4 together) | Matched sections in 4 languages with two planted discrepancies: Hindi amount ₹5,000 vs ₹50,000 elsewhere; Bengali deadline 28 March 2027 vs 25 March 2027 elsewhere |
| **Sample 3** — Meaning protection | `sample3_meaning_protection.docx` | Single | Mostly correct terms full of protected information: negations, "not eligible", age limit 30 years, ₹50,000 / ₹2,50,000, deadline 15 April 2027 — corrections must never reverse these |

## API reference

Base URL: `http://localhost:8000`. Errors return `{ "detail": "..." }` with
an appropriate HTTP status code.

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Service status, whether Groq is configured, model name, `ai_available` |
| POST | `/api/documents/upload` | Upload one or more files (multipart `files[]`, `mode`: `single`\|`comparison`, `language`: `auto`\|`en`\|`hi`\|`bn`\|`as`) |
| POST | `/api/documents/upload-text` | Analyse pasted text instead of a file |
| POST | `/api/documents/analyze` | Start analysis for an uploaded document (background LangGraph run) |
| POST | `/api/documents/compare` | Start comparison-mode analysis (400 for single documents) |
| GET | `/api/documents/{id}/status` | Processing status with per-agent progress |
| GET | `/api/documents/{id}/results` | Documents, findings, discrepancies, meaning-protection decisions, stats |
| POST | `/api/documents/{id}/accept` | Accept one finding (`error_id`) or many (`error_ids`) |
| POST | `/api/documents/{id}/reject` | Reject one finding or many |
| POST | `/api/documents/{id}/undo` | Undo the last accept/reject action |
| POST | `/api/documents/{id}/reset` | Reset all accept/reject decisions |
| GET | `/api/documents/{id}/export?format=docx\|report\|history\|discrepancy` | Download corrected DOCX (approved corrections only) or Markdown reports |
| GET | `/api/documents/{id}/report` | JSON report: stats, findings, discrepancies, meaning protection |
| GET | `/api/documents/history` | Previously analysed documents |
| DELETE | `/api/documents/{id}` | Delete a document and its results |
| POST | `/api/verification/test-unsafe` | Demo/test endpoint: run real verification logic on one `{original_sentence, proposed_correction}` pair |
| GET | `/api/samples` | List sample documents |
| GET | `/api/samples/{sample_id}/download/{filename}` | Download a sample file |

Try the meaning-protection guard directly:

```bash
curl -X POST http://localhost:8000/api/verification/test-unsafe \
  -H "Content-Type: application/json" \
  -d '{"original_sentence": "The age of the applicant must not exceed 30 years as on 1 January 2027.", "proposed_correction": "The age of the applicant must exceed 30 years as on 1 January 2027."}'
```

Expected: `decision` is `REJECTED` (or `HUMAN_REVIEW_REQUIRED`) — never
`APPROVED` — because the correction removes "not" and reverses the age
limit. More test payloads are in
[`docs/EXPECTED_RESULTS.md`](docs/EXPECTED_RESULTS.md).

## Project structure

```
BhashaGuard-AI/
├── backend/            Python API + LangGraph agents (FastAPI, uvicorn :8000)
├── frontend/           React + Vite web UI (:5173, proxies /api → :8000)
├── sample_documents/   Synthetic DOCX samples + expected_results.md + samples.json
├── docs/               API_CONTRACT.md, EXPECTED_RESULTS.md
├── setup.bat           Windows one-time setup
├── start.bat           Windows launcher (backend + frontend)
├── RUN_GUIDE.md        Beginner step-by-step run guide
└── README.md           This file
```

## Testing

Backend tests (with the virtual environment active):

```bash
cd backend
python -m pytest
```

Frontend production build check:

```bash
cd frontend
npm run build
```

For a manual end-to-end check, run the three samples and compare against
[`docs/EXPECTED_RESULTS.md`](docs/EXPECTED_RESULTS.md): deterministic
findings (repeated word, formatting, amount/date discrepancies, unsafe
correction rejection) must appear with or without an API key; spelling and
grammar findings are AI-dependent and require a Groq key.

## Limitations

- **AI suggestions need human review.** The verification agent blocks
  meaning-changing corrections, but a human reviewer still accepts or
  rejects every suggestion; nothing is applied silently.
- **AI quality varies.** Proofreading coverage and wording depend on the
  configured Groq model and may differ between runs. Deterministic checks
  are the stable baseline.
- **Document formats.** The workflow is built around DOCX documents and
  pasted text. Scanned/image documents (OCR) are out of scope.
- **Languages.** English, Hindi, Bengali, Assamese, and Telugu (తెలుగు) are supported.
  Cross-language date detection relies on localised month names; unusual
  date formats may need AI comparison or human checking.
- **Privacy.** With a Groq key configured, document text leaves the machine
  for analysis. Do not upload confidential documents to a demo deployment.
- **Local demo scope.** This is a local development/demo setup (SQLite,
  dev servers), not a hardened production deployment.

## Disclosure

All sample documents are synthetic and were created for demonstration; any
resemblance to a real notification is intentional in style only. Document
text is sent to the Groq API for AI analysis when a key is configured — see
the disclosure at the top of this file.

---

## Reliability upgrade (2026-12-21)

See `CHANGELOG.md` for the six bug fixes (spelling-vs-meaning, stronger
protected-information checks, semantic section alignment, Unicode negation
matching, fail-safe verification, table-cell DOCX export), `DEMO_GUIDE.md`
for the evaluation walkthrough, and `docs/architecture.svg` for the updated
diagram.

- **Review page (simplified 2026-12-22)**: simple proofreading editor —
  three numbers (total issues / safe corrections / meaning risks), four
  filters (All / Safe / Needs review / Blocked), document left (60%) with
  status-coloured highlights, clean correction cards right (40%):
  category, original → corrected, one-line explanation, Accept / Reject.
  Plain statuses: green "Safe to correct", amber "Needs your review",
  red "Unsafe correction blocked" (no Accept button; backend also refuses
  with HTTP 409). Bulk: accept all safe (verified, non-conflicting),
  undo, download corrected document. Technical detail (word diff,
  protected information, exact verification reason, source location,
  severity, agent, reference ID) is behind per-card "View details" and
  the collapsed Advanced details section / Analysis Report page.
  HUMAN_REVIEW_REQUIRED items are resolved manually via the resolve action.
- **Benchmark**: `benchmarks/dataset.json` (100 pairs, 25 per language),
  run `python benchmarks/evaluate.py`. Real results in
  `benchmarks/results.json` / `EVALUATION_REPORT.md`, shown in the app at
  `/evaluation`. Deterministic rules measured 97% accuracy; Groq-only is
  pending a real API key (no fabricated numbers).
- **Alignment**: optional multilingual-e5-small embeddings
  (`pip install -r backend/requirements-embeddings.txt`, heavy/PyTorch);
  default is a clearly labelled heading+anchor+token fallback, never silent
  positional matching.
- **PDF**: text-based PDF supported end to end with page tracking;
  scanned/image-only PDFs are rejected with a clear message (OCR is not
  supported). Sample: `sample_documents/sample4_multilingual_scholarship_notification.pdf`.
- **Tests**: `cd backend && python -m pytest` — 79 passed, 1 skipped
  (optional live Groq test, runs only with a key).


## Document Comparison workspace & Telugu (2026-12-22)

Sidebar **Document Comparison** opens a dedicated workspace (`/comparison`):
upload 2–5 DOCX/PDF/TXT versions in individual cards (remove/replace,
filename/size/detected-language preview + manual language per card,
validation status), optionally mark one authoritative reference, then
**Compare Documents** (enabled with ≥2 valid files). Results (`/comparison/:id`)
show matched sections side by side (two columns for two documents,
horizontally scrollable columns for 3–5), highlighted mismatched sentences,
values per document, severity, explanation, missing/additional content,
human-review recommendations and a downloadable comparison report.
The reference (and any majority value) is **never assumed correct**.

Telugu (`te`, Telugu (తెలుగు)) is supported end to end: Unicode
U+0C00–U+0C7F detection incl. mixed documents, Groq proofreading in Telugu,
Telugu digits/amounts/dates (రూపాయలు, లక్ష, కోటి, తేదీ, వయస్సు, శాతం),
whole-word meaning protection (కాదు, లేదు, అర్హులు, తప్పనిసరి, ముందు/తర్వాత,
మరియు/లేదా …), samples 5–8, and Noto Sans Telugu rendering.
