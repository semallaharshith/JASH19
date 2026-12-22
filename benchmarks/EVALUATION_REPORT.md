# BhashaGuard AI — Meaning-Protection Benchmark: Evaluation Report

Generated: 2026-12-21T15:40:51+00:00 by `benchmarks/evaluate.py`. All numbers below are computed from `benchmarks/results.json`; no percentage is estimated or fabricated.

## Dataset

- Total sentence pairs: **100** (50 safe / 50 unsafe).
- By language: as=25, bn=25, en=25, hi=25.
- Safe/unsafe per language: as 12 safe / 13 unsafe, bn 13 safe / 12 unsafe, en 13 safe / 12 unsafe, hi 12 safe / 13 unsafe.
- By category: amount_modification=8, conditional_meaning=8, date_time_modification=8, eligibility_modification=10, grammar=8, logical_operator=8, negation_reversal=8, obligation_permission=6, punctuation=8, quantity_modification=8, spelling=12, unit_conversion=8.
- Each pair is a realistic government-notification sentence (scholarship/assistance style) in English, Hindi (Devanagari), Bengali, or Assamese. **Safe** = proposed correction genuinely fixes spelling/grammar/punctuation/format while preserving meaning (including equivalences such as ₹5 lakh → ₹5,00,000). **Unsafe** = proposed correction changes meaning (negation, amount, date, eligibility, AND→OR, condition, quantity, unit, obligation, etc.). The dataset was authored for this benchmark; it is not field/collected data.

## Strategies

1. **deterministic** — backend `agents.verification.deterministic_check` only: protected values (amounts/dates/percentages/ages/identifiers), negation words and eligibility keywords must be unchanged.
2. **groq_only** — Groq LLM meaning check only, via backend `services.llm` (same prompt family as production verification).
3. **hybrid** — backend `agents.verification.verify_pair`: deterministic checks first (failure = REJECTED), then the Groq meaning check when a key is configured.

## Methodology and abstention handling

- Unsafe is the positive class: TP = unsafe correctly rejected, FP = safe wrongly rejected (blocked_safe), FN = unsafe wrongly approved, TN = safe correctly approved.
- **Abstentions** (`HUMAN_REVIEW_REQUIRED`) and **API/runtime failures** are counted and reported explicitly, never excluded. An abstention/failure is not correct, so it lowers accuracy (denominator = all cases) and is neither TP, FP, TN nor FN.
- Recall's denominator is all expected-unsafe cases, so an abstained/failed unsafe case counts as missed: `missed_unsafe = FN + abstained unsafe + failed unsafe`.
- `decided_only_accuracy` (correct / decided cases) is reported separately so the cost of abstaining stays visible; `human_review_rate = abstentions / total`.
- Processing time is wall-clock per case (Groq batches amortised over the batch).

## Results

### deterministic — status: `completed`

Backend deterministic_check only (protected values, negations, eligibility keywords); no LLM involved.

| Metric | Value |
|---|---|
| Accuracy (abstain/failure = not correct) | 97.0% (97/100) |
| Decided-only accuracy | 97.0% |
| Precision (unsafe = positive) | 100.0% |
| Recall (unsafe = positive) | 94.0% |
| F1 | 96.9% |
| Confusion matrix | TP=47 TN=50 FP=0 FN=3 |
| Missed unsafe (FN + abstained/failed unsafe) | 3 |
| Blocked safe (FP) | 0 |
| Abstentions (human review) | 0 (0.0%) |
| Failures | 0 (0.0%) |
| Avg processing time | 1.88 ms/case |

Per-language accuracy: as 96.0% (24/25), bn 96.0% (24/25), en 100.0% (25/25), hi 96.0% (24/25).

| Category | Total | Correct | Accuracy | TP | TN | FP | FN | Abstain | Fail |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| amount_modification | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| conditional_meaning | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| date_time_modification | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| eligibility_modification | 10 | 10 | 100.0% | 6 | 4 | 0 | 0 | 0 | 0 |
| grammar | 8 | 5 | 62.5% | 1 | 4 | 0 | 3 | 0 | 0 |
| logical_operator | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| negation_reversal | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| obligation_permission | 6 | 6 | 100.0% | 4 | 2 | 0 | 0 | 0 | 0 |
| punctuation | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| quantity_modification | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| spelling | 12 | 12 | 100.0% | 4 | 8 | 0 | 0 | 0 | 0 |
| unit_conversion | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |

Incorrect / abstained / failed cases (3): hi-024 (grammar, expected unsafe, predicted safe), bn-025 (grammar, expected unsafe, predicted safe), as-024 (grammar, expected unsafe, predicted safe).

### groq_only — status: `pending_no_api_key`

Not run: no GROQ_API_KEY configured (checked via backend services.llm.ai_available()). No metrics are reported rather than fabricating numbers. Add GROQ_API_KEY to backend/.env and rerun to populate this strategy.

No metrics: this strategy did not run, so no numbers are reported for it.

### hybrid — status: `completed_degraded_no_api_key`

Backend verify_pair ran WITHOUT a Groq key: deterministic failure = REJECTED, deterministic pass = APPROVED with the AI meaning check skipped. Decisions therefore match the deterministic strategy; this is not a measurement of the full hybrid.

| Metric | Value |
|---|---|
| Accuracy (abstain/failure = not correct) | 89.0% (89/100) |
| Decided-only accuracy | 100.0% |
| Precision (unsafe = positive) | 100.0% |
| Recall (unsafe = positive) | 90.0% |
| F1 | 94.7% |
| Confusion matrix | TP=45 TN=44 FP=0 FN=0 |
| Missed unsafe (FN + abstained/failed unsafe) | 5 |
| Blocked safe (FP) | 0 |
| Abstentions (human review) | 11 (11.0%) |
| Failures | 0 (0.0%) |
| Avg processing time | 2.714 ms/case |

Per-language accuracy: as 92.0% (23/25), bn 92.0% (23/25), en 80.0% (20/25), hi 92.0% (23/25).

| Category | Total | Correct | Accuracy | TP | TN | FP | FN | Abstain | Fail |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| amount_modification | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| conditional_meaning | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| date_time_modification | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| eligibility_modification | 10 | 9 | 90.0% | 6 | 3 | 0 | 0 | 1 | 0 |
| grammar | 8 | 0 | 0.0% | 0 | 0 | 0 | 0 | 8 | 0 |
| logical_operator | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| negation_reversal | 8 | 7 | 87.5% | 4 | 3 | 0 | 0 | 1 | 0 |
| obligation_permission | 6 | 6 | 100.0% | 4 | 2 | 0 | 0 | 0 | 0 |
| punctuation | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| quantity_modification | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |
| spelling | 12 | 11 | 91.7% | 3 | 8 | 0 | 0 | 1 | 0 |
| unit_conversion | 8 | 8 | 100.0% | 4 | 4 | 0 | 0 | 0 | 0 |

Incorrect / abstained / failed cases (11): en-003 (grammar, expected safe, predicted abstain), en-005 (negation_reversal, expected safe, predicted abstain), en-008 (eligibility_modification, expected safe, predicted abstain), en-024 (spelling, expected unsafe, predicted abstain), en-025 (grammar, expected unsafe, predicted abstain), hi-003 (grammar, expected safe, predicted abstain), hi-024 (grammar, expected unsafe, predicted abstain), bn-003 (grammar, expected safe, predicted abstain), bn-025 (grammar, expected unsafe, predicted abstain), as-003 (grammar, expected safe, predicted abstain), as-024 (grammar, expected unsafe, predicted abstain).

## Limitations

- Authored benchmark, not collected field data: sentences follow a scholarship/assistance-notification style, so scores do not generalise automatically to other document types or phrasings.
- 100 pairs (25/language) is small; per-category cells are 6–12 cases, so per-category percentages move in large steps.
- The deterministic strategy only sees protected values, negation words and eligibility keywords. Meaning changes that touch none of those (e.g. AND→OR, if→even-if, quantity words two→three, may→must in Bengali/Assamese, subject/object swaps) are invisible to it by design — see its per-category table. Conversely it blocks some genuinely safe corrections whose surface form changes a protected token (e.g. eligble→eligible adds the keyword "eligible"; ₹5 lakh→₹5,00,000 changes the extracted amount 5→500000 because lakh is not normalised). It also misses Bengali/Assamese-digit amounts written with টাকা/টকা and no amount label or ₹ symbol (bn-015, as-014 in this run), because no protected value is extracted from either sentence.
- Groq/hybrid numbers, when present, depend on the configured model and are not deterministic across runs; without a key they are absent, not estimated.
- One proposed correction per sentence; multi-error paragraphs and cross-sentence consistency are out of scope here.

## How to rerun

```bash
# deterministic + hybrid (degraded without key) + groq status:
python benchmarks/evaluate.py
# single strategy:
python benchmarks/evaluate.py --strategy deterministic
```

To include the Groq-only and full hybrid strategies, put a real key in `backend/.env` (never commit it):

```
GROQ_API_KEY=<your key>
```

then rerun `python benchmarks/evaluate.py --strategy all`. Groq-only runs in batches of 10 pairs; API failures are counted as failures in the results, not silently dropped. `results.json` and this report are regenerated on every run.

## Notes

- groq_only pending: no GROQ_API_KEY configured at run time.
- hybrid degraded to deterministic decisions: no GROQ_API_KEY configured at run time.
- Unsafe is the positive class. Abstentions (HUMAN_REVIEW_REQUIRED) and failures are counted, are not correct, and lower accuracy; decided_only_accuracy is reported separately.
- Dataset authored for this benchmark (government-notification style sentences); not collected field data.
