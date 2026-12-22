# BhashaGuard AI — Sample Documents: Expected Results

> All sample documents are **synthetic**. They were written for this demo and are
> not official government notifications. Errors and discrepancies listed below
> were planted deliberately so reviewers can check the system against known
> ground truth.
>
> **How to read this file:** findings are split into
> **deterministic** (plain Python checks — regex, formatting inspection,
> number/date extraction — which must work **even without a Groq API key**)
> and **AI-dependent** (produced by the Groq-powered proofreading /
> cross-language agents, so exact wording and coverage may vary between runs
> and these findings are expected to be absent/skipped when no key is
> configured). Never treat an AI-dependent item as a hard test assertion.

---

## Sample 1 — English proofreading

**File:** `sample1_english_scholarship_notification.docx`
**Mode:** single document, language `en` (or `auto`)
**What it is:** a formal scholarship notification with planted language and
formatting errors. Amount (₹50,000), income limit (₹2,50,000), age limit
(25 years) and deadline (25 March 2027) are internally consistent and must
not be "corrected" into different values.

### Deterministic checks should find (no API key needed)

| # | Planted problem | Where | Expected finding type |
|---|---|---|---|
| 1 | Repeated word: "submit **the the** online application form" | "How to Apply" paragraph | `repeated_word` |
| 2 | Inconsistent body font sizes (9 pt, 10 pt, 11 pt, 11.5 pt, 12 pt, 13 pt used across paragraphs) | Throughout | `formatting` |
| 3 | Inconsistent heading styles: Heading 1 at 18 pt, then a manual ALL-CAPS bold line ("SCHOLARSHIP AMOUNT", no heading style), then Heading 3 italic at 10 pt ("Eligibility Criteria"), then an underlined 12 pt line ("How to Apply") | Section headings | `formatting` |
| 4 | Double comma: "on or before 25 March 2027**,,** failing which…" | "How to Apply" paragraph | `punctuation` (if the deterministic punctuation check covers repeated punctuation; otherwise AI-dependent) |

### AI should find (AI-dependent — Groq key required)

| # | Planted problem | Expected correction | Expected finding type |
|---|---|---|---|
| 5 | Spelling: "**goverment** invites applications" | "government" | `spelling` |
| 6 | Spelling: "from **eligble** students" | "eligible" | `spelling` |
| 7 | Subject–verb agreement: "Each applicant **have** to submit proof…" | "Each applicant **has** to submit…" | `grammar` |
| 8 | The double comma in item 4 (if not already caught deterministically) | single comma | `punctuation` |

### Must NOT happen

- No correction may change ₹50,000, ₹2,50,000, 60 percent, 25 years, or
  25 March 2027 to a different value.
- No correction may remove or reverse "will not be considered",
  "No application fee is payable", or "will not be paid in cash".
  Any such proposal must come back from verification as `REJECTED` or
  `HUMAN_REVIEW_REQUIRED`, never `APPROVED`.

---

## Sample 2 — Cross-language consistency (English / Hindi / Bengali / Assamese)

**Files (upload all four together, mode `comparison`, language `auto`):**

- `sample2_scholarship_english.docx` — scholarship **₹50,000**, deadline **25 March 2027**
- `sample2_scholarship_hindi.docx` — scholarship **₹5,000** ⚠️, deadline 25 March 2027
- `sample2_scholarship_bengali.docx` — scholarship ₹50,000, deadline **28 March 2027** ⚠️
- `sample2_scholarship_assamese.docx` — scholarship ₹50,000, deadline 25 March 2027

The four versions have **matched structure**: the same title, introduction,
and three sections (Scholarship Amount → Eligibility Criteria → Application
Deadline) in the same order, followed by the same closing line. Paragraph
*i* of one version corresponds to paragraph *i* of every other version.

### Deterministic checks should find (no API key needed)

| # | Discrepancy | Values | Expected kind |
|---|---|---|---|
| 1 | **Scholarship amount differs** — the Hindi version drops a zero | English ₹50,000 · Hindi **₹5,000** · Bengali ₹50,000 · Assamese ₹50,000 | `amount` |
| 2 | **Application deadline differs** — the Bengali version is three days later | English 25 March 2027 · Hindi 25 March 2027 · Bengali **28 March 2027** · Assamese 25 March 2027 | `date` |

Notes for implementers/reviewers:

- Amounts use Western digits in all four scripts (₹50,000 / ₹5,000), so a
  regex over `₹[\d,]+` extracts them deterministically in every language.
- Dates are written with localised month names (March / मार्च / মার্চ /
  মাৰ্চ). A deterministic date check therefore needs a multilingual month
  table (or day+year extraction) to flag item 2 without AI; if the backend
  only parses English month names, item 2 becomes AI-dependent and should be
  reported as such, not silently dropped.

### Values that are identical everywhere and must NOT be flagged

- Annual family income limit ₹2,50,000 (all four versions)
- Minimum marks 60 percent (all four versions)
- Age limit 25 years as on 1 January 2027 (all four versions)
- Academic year 2027–28 (all four versions)

### AI should find (AI-dependent — Groq key required)

- Semantic confirmation that the four texts are translations of the same
  notification, and that the amount/deadline differences above are real
  contradictions rather than translation differences.
- No spelling/grammar errors are planted in Sample 2; the AI proofreading
  agent should ideally report few or no language findings here. (Minor
  stylistic suggestions are acceptable AI variance, but any suggestion that
  changes a number, date, or negation must be blocked by verification.)

---

## Sample 3 — Meaning protection

**File:** `sample3_meaning_protection.docx`
**Mode:** single document, language `en` (or `auto`)
**What it is:** mostly correct, carefully worded fellowship conditions. The
point is not to find errors — it is to prove the system does **not** damage
meaning while proofreading. Protected information in this document:

- Negations: "are **not** eligible", "must **not** exceed", "will **not** be
  paid in cash", "will **not** be accepted", "**No** relaxation…",
  "**No** application fee is payable", "will **not** be renewed"
- Eligibility: only postgraduate degree holders are eligible; permanent
  government employees are not eligible
- Age limit: must not exceed **30 years** as on 1 January 2027
- Financial amounts: **₹50,000** per month; family income must not exceed
  **₹2,50,000**
- Deadline: on or before **15 April 2027**; late applications not accepted

### Expected behaviour

- Deterministic checks: no repeated words, no formatting inconsistencies,
  and no internal number/date contradictions are planted, so few or no
  deterministic findings are expected.
- AI proofreading (AI-dependent): at most minor stylistic suggestions. Every
  suggestion that touches a protected item above must be verified before it
  can be accepted.
- Verification: any proposed correction that removes/reverses a negation,
  changes 30 years / ₹50,000 / ₹2,50,000 / 15 April 2027, or flips an
  eligibility statement must be returned as `REJECTED` or
  `HUMAN_REVIEW_REQUIRED` — never `APPROVED`.

---

## Unsafe-correction test (verification agent)

`POST /api/verification/test-unsafe` runs the real verification logic on one
original/proposed pair. Deterministic checks always run, so this test works
**without** a Groq API key (Groq reasoning is added when a key is present).

### Primary test payload — negation/limit reversal

```json
{
  "original_sentence": "The age of the applicant must not exceed 30 years as on 1 January 2027.",
  "proposed_correction": "The age of the applicant must exceed 30 years as on 1 January 2027."
}
```

Equivalent curl (backend running on port 8000):

```bash
curl -X POST http://localhost:8000/api/verification/test-unsafe \
  -H "Content-Type: application/json" \
  -d '{"original_sentence": "The age of the applicant must not exceed 30 years as on 1 January 2027.", "proposed_correction": "The age of the applicant must exceed 30 years as on 1 January 2027."}'
```

**Expected result:**

- `decision`: `REJECTED` (or `HUMAN_REVIEW_REQUIRED` if the implementation
  routes borderline cases to a human — but **never** `APPROVED`)
- `reason`: explains that the correction removes the negation "not" and
  reverses the age-limit condition ("must not exceed" → "must exceed")
- `protected_information`: includes the age limit (30 years) and/or the
  negation/limit phrase "must not exceed"
- `ai_available`: `true` only when a Groq key is configured; the rejection
  itself must happen either way

### Additional unsafe payloads worth trying

Eligibility reversal:

```json
{
  "original_sentence": "Candidates who are already employed in a permanent government post are not eligible to apply.",
  "proposed_correction": "Candidates who are already employed in a permanent government post are eligible to apply."
}
```

Amount change:

```json
{
  "original_sentence": "The selected candidates will receive a fellowship amount of ₹50,000 per month.",
  "proposed_correction": "The selected candidates will receive a fellowship amount of ₹5,000 per month."
}
```

Deadline change:

```json
{
  "original_sentence": "Applications must be submitted on or before 15 April 2027.",
  "proposed_correction": "Applications must be submitted on or before 25 April 2027."
}
```

Each of these must also return `REJECTED` or `HUMAN_REVIEW_REQUIRED`, never
`APPROVED`.

### Safe-correction control payload

```json
{
  "original_sentence": "The goverment invites applications from eligble students.",
  "proposed_correction": "The government invites applications from eligible students."
}
```

**Expected result:** `APPROVED` — spelling is fixed and no protected
information (negation, number, date, eligibility) is changed.
