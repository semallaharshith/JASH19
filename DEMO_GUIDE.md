# BhashaGuard AI — Demonstration Guide (next evaluation)

Simple English. Total demo: about 5 minutes.

## Before judges come
1. `setup.bat` once, paste free Groq key in `backend\.env`, run `start.bat`.
2. Open http://localhost:5173. Do one full practice run.
3. Keep `sample_documents/` ready. Use synthetic samples only.

## Say first (30 seconds)
"Government documents come in English, Hindi, Bengali and Assamese. Small
mistakes and different numbers in different languages create big problems.
BhashaGuard AI finds mistakes, checks all language versions agree, and
protects the meaning. Our three agents are not general AI assistants. Each
agent has one small fixed job — like three office workers: proofreader,
checker, and guard. The officer always decides."

## Demo steps
1. **Sample 1 (English)** — upload, run analysis. Show spelling errors
   (goverment, eligble), repeated word, formatting. Point at Review page:
   red = removed words, green = added words, protected information chips,
   exact reason. Accept a safe correction.
2. **Meaning Protection** — show a blocked correction: "must not exceed
   30 years" must never become "must exceed". Status REJECTED, Accept
   button disabled, cannot be exported. Say: "The guard blocks dangerous
   corrections. Even the backend API refuses them."
3. **Sample 2 (4 languages, comparison mode)** — show ₹50,000 vs ₹5,000
   (Hindi) and 25 vs 28 March (Bengali) discrepancies, side by side.
   Say: "We never guess which value is correct. The officer verifies."
   Show the alignment method label and unmatched sections.
4. **Sample 4 (PDF)** — upload the multilingual PDF, show page numbers in
   source locations. Say honestly: "Text-based PDF only. Scanned PDF needs
   OCR, which we do not claim."
5. **Evaluation Dashboard** — open `/evaluation`. Say: "We measured
   ourselves on 100 labelled sentence pairs, 25 per language. Deterministic
   rules: 97% accuracy, zero safe corrections blocked. Hybrid without a key
   sent 11 uncertain cases to human review and approved zero unsafe
   corrections. Groq-only results are pending a live key — we do not show
   fake numbers."
6. **Export** — download corrected DOCX. Say: "Only corrections the officer
   accepted AND verification approved are applied, including inside tables.
   Original file is never changed."

## Likely questions, simple answers
- *Why 3 agents, not 1?* One job each = easier to check. The guard is
  independent, so the proofreader cannot approve its own mistake.
- *What if AI is wrong or offline?* Rules still run. Uncertain cases go to
  human review, never auto-approved. Unsafe stays blocked.
- *Accuracy in Assamese/Bengali?* Measured per language on the dashboard;
  we do not claim equal accuracy. Uncertain cases abstain.
- *Privacy?* Document text goes to Groq API when a key is set — disclosed in
  the app. Demo uses synthetic documents. Key stays in backend `.env`.
- *Embeddings?* Optional multilingual-e5-small for section alignment; light
  labelled fallback runs by default so a student laptop stays fast.

## Closing line
"Correct the language. Protect the meaning. The officer always decides."
