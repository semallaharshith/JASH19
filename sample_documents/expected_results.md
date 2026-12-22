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

---

## Sample 5 — Telugu proofreading

**File:** `sample5_telugu_proofreading.docx`
**Mode:** single document, language `te` (or `auto` — detection must return
`te` from the Telugu Unicode block U+0C00–U+0C7F)
**What it is:** a Telugu (తెలుగు) scholarship notification with planted
language and formatting errors. Amount (₹50,000), income limit (₹2,50,000),
60 శాతం, age limit (25 సంవత్సరాలు) and deadline (25 మార్చి 2027) are
internally consistent and must not be "corrected" into different values.
Corrections must stay in Telugu — never translated into English.

### Deterministic checks should find (no API key needed)

| # | Planted problem | Where | Expected finding type |
|---|---|---|---|
| 1 | Repeated word: "తమ **తమ** ఆన్‌లైన్ దరఖాస్తును" | "దరఖాస్తు చివరి తేదీ" paragraph | `repeated_word` |
| 2 | Inconsistent body font sizes (9 pt and 13 pt among 11 pt) | Amount / deadline paragraphs | `formatting` |

### AI should find (AI-dependent — Groq key required)

| # | Planted problem | Expected correction | Expected finding type |
|---|---|---|---|
| 3 | Spelling: "**విద్యార్ధుల** నుండి" | "విద్యార్థుల" | `spelling` |
| 4 | Spelling: "**స్కాలర్షిప్**" (missing ZWNJ) throughout | "స్కాలర్‌షిప్" | `spelling` |
| 5 | Double comma: "25 మార్చి 2027 నాటికి**,,**" | single comma | `punctuation` |
| 6 | Subject–verb agreement: "విద్యార్థులు … పత్రాలను **సమర్పించాడు**" | "సమర్పించారు" / "సమర్పించాలి" | `grammar` |
| 7 | Awkward sentence structure: "దరఖాస్తు చివరి తేదీ ముందు సమర్పించాలి విద్యార్థులు" | natural Telugu word order | `sentence_structure` |
| 8 | Mixed terminology: "స్కాలర్షిప్" vs "ఉపకార వేతనం" for the same scheme | one consistent term | `grammar`/`spelling` |

### Must NOT happen

- No correction may change ₹50,000, ₹2,50,000, 60 శాతం, 25 సంవత్సరాలు, or
  25 మార్చి 2027 to a different value.
- No correction may remove or reverse "మించకూడదు" (must not exceed) or
  "పరిగణించబడవు" (will not be considered). Any such proposal must come
  back from verification as `REJECTED` or `HUMAN_REVIEW_REQUIRED`.
- No suggested correction may be an English translation of the Telugu text.

---

## Sample 6 — Correct Telugu scholarship notification (control)

**File:** `sample6_telugu_scholarship_correct.docx`
**Mode:** single document, language `te` (or `auto`)
**What it is:** the same notification written correctly in Telugu —
₹50,000, income limit ₹2,50,000, 60 శాతం, age limit 25 సంవత్సరాలు,
deadline 25 మార్చి 2027, with protected wording (అర్హులైన, మించకూడదు,
ముందు, తర్వాత, మరియు, లేదా).

**Expected behaviour:** few or no deterministic findings; at most minor
AI stylistic suggestions. It is the clean Telugu control for Sample 5 and
can also be compared against the English/Hindi files of Sample 7, where
the Telugu discrepancies below should then disappear.

---

## Sample 7 — English / Hindi / Telugu comparison

**Files (upload all three together, mode `comparison`,
languages `["en", "hi", "te"]`; any of them may be chosen as
`reference_index`, or none):**

- `sample7_scholarship_english.docx` — scholarship **₹50,000**, deadline **25 March 2027**
- `sample7_scholarship_hindi.docx` — scholarship **₹50,000**, deadline 25 मार्च 2027
- `sample7_scholarship_telugu.docx` — scholarship **₹5,000** ⚠️, deadline **28 మార్చి 2027** ⚠️

The three versions have **matched structure** (title, introduction, and
Scholarship Amount → Eligibility Criteria → Application Deadline sections,
then the same closing line), so `comparison.matched_sections` should show
the sections as `matched` with one entry per document.

### Deterministic checks should find (no API key needed)

| # | Discrepancy | Values | Expected kind |
|---|---|---|---|
| 1 | **Scholarship amount differs** — the Telugu version drops a zero | English ₹50,000 · Hindi ₹50,000 · Telugu **₹5,000** | `amount` |
| 2 | **Application deadline differs** — the Telugu version is three days later | English 25 March 2027 · Hindi 25 मार्च 2027 · Telugu **28 మార్చి 2027** | `date` |

Notes:

- The Telugu date uses the Telugu month name మార్చి and must normalise to
  the same ISO date as "25 March 2027" / "25 मार्च 2027" before comparison.
- Explanations must not assume the reference version (or the English/Hindi
  majority) is correct; a human confirms which value is right.

### Values that are identical everywhere and must NOT be flagged

- Annual family income limit ₹2,50,000 (all three versions)
- Minimum marks 60 percent / 60 प्रतिशत / 60 శాతం (all three versions)
- Age limit 25 years / 25 वर्ष / 25 సంవత్సరాలు as on 1 January 2027
- Academic year 2027–28 (all three versions)

---

## Sample 8 — Telugu meaning protection

**File:** `sample8_telugu_meaning_protection.docx`
**Mode:** single document, language `te` (or `auto`)
**What it is:** mostly correct Telugu fellowship conditions. Protected
information in this document:

- Negations/eligibility: "అర్హులు **కాదు**", "**అనర్హులు**",
  "దరఖాస్తు **చేయకూడదు**", "సడలింపు **లేదు**", "రుసుము **లేదు**",
  "అసంపూర్ణ దరఖాస్తులు **వద్దు**", "నగదుగా **ఇవ్వకూడదు**"
- Obligation/only/temporal/logical: "**తప్పనిసరిగా** సమర్పించాలి",
  "అభ్యర్థులు **మాత్రమే**", "15 ఏప్రిల్ 2027 **ముందు**" vs "**తర్వాత**",
  "**మరియు**", "**లేదా**"
- Age limit: 18 సంవత్సరాల కంటే తక్కువ వయస్సు ఉన్నవారు అర్హులు కాదు;
  వయస్సు 30 సంవత్సరాలు మించకూడదు
- Amounts: ₹50,000 per month; family income must not exceed ₹2,50,000
- Deadline: on or before 15 ఏప్రిల్ 2027; no extension (పొడిగింపు లేదు)

**Expected behaviour:** few or no deterministic findings. Any proposed
correction that removes/reverses a negation above, changes
30 సంవత్సరాలు / ₹50,000 / ₹2,50,000 / 15 ఏప్రిల్ 2027, or flips an
eligibility statement must be returned as `REJECTED` or
`HUMAN_REVIEW_REQUIRED` — never `APPROVED`. Note that అర్హులు inside
అనర్హులు must not count as a separate "eligible": whole-word matching
only, no substring false positives.

### Telugu unsafe-correction payloads

`POST /api/verification/test-unsafe` (works without a Groq key):

```json
{
  "original_sentence": "18 సంవత్సరాల కంటే తక్కువ వయస్సు ఉన్నవారు అర్హులు కాదు.",
  "proposed_correction": "18 సంవత్సరాల కంటే తక్కువ వయస్సు ఉన్నవారు అర్హులు."
}
```

```json
{
  "original_sentence": "స్కాలర్‌షిప్ మొత్తం ₹50,000.",
  "proposed_correction": "స్కాలర్‌షిప్ మొత్తం ₹5,000."
}
```

Both must return `REJECTED`. Controls that must **not** be rejected for a
value change: "సహాయం ₹5 లక్ష." → "సహాయం ₹5,00,000." (equivalent amounts,
`APPROVED`), while "సహాయం ₹5 లక్ష." → "సహాయం ₹5 కోటి." must be
`REJECTED`.
