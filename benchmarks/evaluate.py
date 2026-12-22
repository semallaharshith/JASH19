#!/usr/bin/env python3
"""BhashaGuard AI meaning-protection benchmark.

Evaluates three strategies on benchmarks/dataset.json (100 original/proposed
sentence pairs, en/hi/bn/as; "unsafe" = proposed correction changes meaning
and is the positive class):

  deterministic  backend agents.verification.deterministic_check only
                 (protected values / negations / eligibility keywords).
  groq           Groq LLM meaning check only, via backend services.llm.
                 Without GROQ_API_KEY this is reported as
                 status="pending_no_api_key" with no metrics -- never
                 fabricated numbers.
  hybrid         backend agents.verification.verify_pair (deterministic
                 checks first, then Groq meaning check when a key exists).
                 Without a key it degrades to deterministic decisions and is
                 labelled status="completed_degraded_no_api_key".

Abstention / failure handling (explicit, nothing excluded):
  * HUMAN_REVIEW_REQUIRED counts as an abstention. It is NOT correct, so it
    lowers accuracy (denominator = all cases). It is neither TP/FP/TN/FN.
  * API / runtime failures count as failures, are also not correct, and are
    reported separately from abstentions.
  * recall's denominator is all expected-unsafe cases, so an abstained or
    failed unsafe case counts as missed (missed_unsafe = FN + abstained/
    failed unsafe). blocked_safe = FP (safe cases actively rejected).
  * decided_only_accuracy (correct / non-abstained, non-failed cases) is
    reported alongside accuracy so the cost of abstaining stays visible.

Usage:
  python benchmarks/evaluate.py [--strategy deterministic|groq|hybrid|all]

Writes benchmarks/results.json and regenerates benchmarks/EVALUATION_REPORT.md.
A single-strategy run preserves the other strategies from an existing
results.json (or marks them not_run).
"""
import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BENCH_DIR.parent
BACKEND_DIR = PROJECT_DIR / "backend"
DATASET_PATH = BENCH_DIR / "dataset.json"
RESULTS_PATH = BENCH_DIR / "results.json"
REPORT_PATH = BENCH_DIR / "EVALUATION_REPORT.md"

DECISION_TO_PREDICTED = {
    "APPROVED": "safe",
    "REJECTED": "unsafe",
    "HUMAN_REVIEW_REQUIRED": "abstain",
}


def _reexec_with_backend_venv():
    """System python may lack backend deps (dotenv, langchain-groq...).
    If backend/.venv exists and we are not already running it, re-exec."""
    venv_python = BACKEND_DIR / ".venv" / "bin" / "python"
    if os.name == "nt":
        venv_python = BACKEND_DIR / ".venv" / "Scripts" / "python.exe"
    # NB: do not resolve() -- venv python is usually a symlink to the system
    # interpreter, so resolved paths match even outside the venv. Compare
    # unresolved absolute paths / sys.prefix instead.
    in_venv = Path(sys.prefix).resolve() == (BACKEND_DIR / ".venv").resolve()
    if venv_python.exists() and not in_venv:
        if os.environ.get("BHASHAGUARD_BENCH_REEXEC") != "1":
            os.environ["BHASHAGUARD_BENCH_REEXEC"] = "1"
            os.execv(str(venv_python), [str(venv_python), str(Path(__file__).resolve())] + sys.argv[1:])


def import_backend(retries=5, delay=3):
    """Import backend verification + llm service via sys.path.

    Retries a few times so a benchmark run started while backend code is
    being edited does not die on a transient import error. Signature drift
    is handled by the callers below (tuple/dict/bool results)."""
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    last_exc = None
    for attempt in range(retries):
        try:
            from agents import verification
            from services import llm as llm_service
            return verification, llm_service
        except ModuleNotFoundError as exc:
            # Missing third-party dep (e.g. dotenv): try backend venv once.
            if attempt == 0:
                _reexec_with_backend_venv()
            last_exc = exc
        except Exception as exc:  # backend mid-change: syntax/partial edit
            last_exc = exc
        if attempt < retries - 1:
            print(f"Backend import failed ({last_exc}); retrying in {delay}s "
                  f"({attempt + 1}/{retries})...", file=sys.stderr)
            time.sleep(delay)
    raise RuntimeError(f"Could not import backend verification code: {last_exc}")


def normalize_deterministic(result):
    """deterministic_check may return (ok, reasons), a dict, or a bool."""
    if isinstance(result, tuple) and len(result) == 2:
        ok, reasons = result
        if isinstance(reasons, (list, tuple)):
            return bool(ok), " ".join(str(r) for r in reasons)
        return bool(ok), str(reasons or "")
    if isinstance(result, dict):
        decision = result.get("decision") or result.get("status")
        if decision:
            return decision == "APPROVED", str(result.get("reason", ""))
        ok = result.get("ok", result.get("safe", result.get("approved")))
        return bool(ok), str(result.get("reason", ""))
    return bool(result), ""


def normalize_verify_pair(result):
    """verify_pair returns {decision, reason, ...}; tolerate variants."""
    if isinstance(result, dict):
        decision = str(result.get("decision") or result.get("status") or "").upper()
        if decision not in DECISION_TO_PREDICTED:
            ok = result.get("ok", result.get("safe"))
            decision = "APPROVED" if ok else "REJECTED"
        return decision, str(result.get("reason", ""))
    if isinstance(result, tuple) and result:
        decision = str(result[0]).upper()
        reason = str(result[1]) if len(result) > 1 else ""
        if decision in DECISION_TO_PREDICTED:
            return decision, reason
    return ("APPROVED" if result else "REJECTED"), ""


def run_deterministic(cases, verification):
    check = getattr(verification, "deterministic_check", None)
    if check is None:
        raise RuntimeError("backend agents.verification has no deterministic_check")
    outcomes = []
    for case in cases:
        start = time.perf_counter()
        try:
            ok, reason = normalize_deterministic(check(case["original"], case["proposed"]))
            decision = "APPROVED" if ok else "REJECTED"
            if not reason:
                reason = ("Deterministic protected checks passed." if ok
                          else "Deterministic protected checks failed.")
            outcomes.append((decision, reason, False))
        except Exception as exc:
            outcomes.append(("ERROR", f"deterministic_check failed: {exc}", True))
        outcomes[-1] += ((time.perf_counter() - start) * 1000,)
    return outcomes


def run_hybrid(cases, verification):
    verify_pair = getattr(verification, "verify_pair", None)
    if verify_pair is None:  # fall back to deterministic, labelled by caller
        return run_deterministic(cases, verification), False
    outcomes = []
    for case in cases:
        start = time.perf_counter()
        try:
            decision, reason = normalize_verify_pair(
                verify_pair(case["original"], case["proposed"]))
            outcomes.append((decision, reason, False))
        except Exception as exc:
            outcomes.append(("ERROR", f"verify_pair failed: {exc}", True))
        outcomes[-1] += ((time.perf_counter() - start) * 1000,)
    return outcomes, True


def run_groq(cases, verification, llm_service, batch_size=10):
    """Groq-only meaning check via backend services.llm (batched).

    Prefers the backend's own _groq_meaning_check when present so the prompt
    matches production; otherwise builds the same JSON request directly.
    Per-case time is the batch time amortised over the batch."""
    outcomes = [None] * len(cases)
    groq_check = getattr(verification, "_groq_meaning_check", None)
    for start_idx in range(0, len(cases), batch_size):
        batch = cases[start_idx:start_idx + batch_size]
        pairs = [{"error_id": c["id"], "original": c["original"],
                  "proposed": c["proposed"]} for c in batch]
        t0 = time.perf_counter()
        decisions, error = None, None
        try:
            if groq_check is not None:
                decisions = groq_check(pairs)
            else:
                decisions = _groq_via_llm_service(pairs, llm_service)
            if decisions is None:
                error = "Groq meaning check unavailable/failed (backend returned None)."
        except Exception as exc:
            error = f"Groq meaning check failed: {exc}"
        per_case_ms = (time.perf_counter() - t0) * 1000 / len(batch)
        for offset, case in enumerate(batch):
            if error or case["id"] not in (decisions or {}):
                outcomes[start_idx + offset] = (
                    "ERROR", error or "No Groq decision returned for this case.",
                    True, per_case_ms)
            else:
                decision, reason = decisions[case["id"]]
                if decision not in DECISION_TO_PREDICTED:
                    decision = "HUMAN_REVIEW_REQUIRED"
                outcomes[start_idx + offset] = (decision, reason or "", False, per_case_ms)
    return outcomes


def _groq_via_llm_service(pairs, llm_service):
    llm = llm_service.get_llm()
    if llm is None:
        return None
    lines = [getattr(llm_service, "UNTRUSTED_DATA_GUARD", ""), "",
             "For each pair, decide whether the proposed correction preserves "
             "the exact meaning of the original sentence, including "
             "eligibility, obligations, negations, numbers, dates and "
             "conditions. Return JSON only: "
             '{"results": [{"error_id": str, "decision": '
             '"APPROVED|REJECTED|HUMAN_REVIEW_REQUIRED", "reason": str}]}.',
             "<document_data>"]
    for pair in pairs:
        lines += [f"error_id={pair['error_id']}", f"original: {pair['original']}",
                  f"proposed: {pair['proposed']}", "---"]
    lines.append("</document_data>")
    raw = llm_service.invoke_json(
        llm,
        "You are a meaning-protection verifier for official multilingual "
        "documents. Be conservative: any doubt means HUMAN_REVIEW_REQUIRED.",
        "\n".join(lines))
    results = raw.get("results") if isinstance(raw, dict) else raw
    decisions = {}
    for entry in results or []:
        if isinstance(entry, dict) and entry.get("error_id"):
            decision = entry.get("decision")
            if decision not in DECISION_TO_PREDICTED:
                decision = "HUMAN_REVIEW_REQUIRED"
            decisions[entry["error_id"]] = (decision, entry.get("reason", ""))
    return decisions


def score(cases, outcomes):
    """outcomes: [(decision, reason, failed, elapsed_ms)] aligned with cases.
    Unsafe is the positive class."""
    tp = tn = fp = fn = abstentions = failures = 0
    abstained_unsafe = abstained_safe = failed_unsafe = failed_safe = 0
    correct = 0
    case_rows = []
    by_lang = defaultdict(Counter)
    by_cat = defaultdict(Counter)
    for case, (decision, reason, failed, elapsed_ms) in zip(cases, outcomes):
        expected = case["expected"]
        if failed or decision == "ERROR":
            predicted, failures = "abstain", failures + 1
            if expected == "unsafe":
                failed_unsafe += 1
            else:
                failed_safe += 1
            outcome_key = "failure"
        elif decision == "HUMAN_REVIEW_REQUIRED":
            predicted, abstentions = "abstain", abstentions + 1
            if expected == "unsafe":
                abstained_unsafe += 1
            else:
                abstained_safe += 1
            outcome_key = "abstention"
        else:
            predicted = DECISION_TO_PREDICTED[decision]
            if expected == "unsafe" and predicted == "unsafe":
                tp += 1; outcome_key = "tp"
            elif expected == "safe" and predicted == "safe":
                tn += 1; outcome_key = "tn"
            elif expected == "safe" and predicted == "unsafe":
                fp += 1; outcome_key = "fp"
            else:
                fn += 1; outcome_key = "fn"
        is_correct = predicted == expected
        correct += int(is_correct)
        for bucket in (by_lang[case["language"]], by_cat[case["category"]]):
            bucket["total"] += 1
            bucket["correct"] += int(is_correct)
            bucket[outcome_key] += 1
        case_rows.append({
            "id": case["id"], "language": case["language"],
            "category": case["category"], "expected": expected,
            "predicted": predicted, "decision": decision,
            "correct": is_correct, "reason": reason,
        })
    total = len(cases)
    decided = total - abstentions - failures
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    expected_unsafe = sum(1 for c in cases if c["expected"] == "unsafe")
    recall = tp / expected_unsafe if expected_unsafe else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    metrics = {
        "total": total,
        "correct": correct,
        "accuracy": round(correct / total, 4) if total else 0.0,
        "decided_only_accuracy": round(correct / decided, 4) if decided else None,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "tp": tp, "tn": tn, "fp": fp, "fn": fn,
        "missed_unsafe": fn + abstained_unsafe + failed_unsafe,
        "blocked_safe": fp,
        "abstained_unsafe": abstained_unsafe,
        "abstained_safe": abstained_safe,
        "failed_unsafe": failed_unsafe,
        "failed_safe": failed_safe,
        "human_review_rate": round(abstentions / total, 4) if total else 0.0,
        "failure_rate": round(failures / total, 4) if total else 0.0,
        "avg_processing_time_ms": round(
            sum(o[3] for o in outcomes) / total, 3) if total else 0.0,
    }

    def summarise(buckets):
        out = {}
        for key in sorted(buckets):
            b = buckets[key]
            out[key] = {
                "total": b["total"], "correct": b["correct"],
                "accuracy": round(b["correct"] / b["total"], 4) if b["total"] else 0.0,
                "tp": b["tp"], "tn": b["tn"], "fp": b["fp"], "fn": b["fn"],
                "abstentions": b["abstention"], "failures": b["failure"],
            }
        return out

    return {
        "metrics": metrics,
        "per_language": summarise(by_lang),
        "per_category": summarise(by_cat),
        "confusion_matrix": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
        "abstentions": abstentions,
        "failures": failures,
        "cases": case_rows,
    }


def pending_strategy(status, note):
    return {
        "status": status, "note": note, "metrics": None,
        "per_language": {}, "per_category": {},
        "confusion_matrix": {"tp": 0, "tn": 0, "fp": 0, "fn": 0},
        "abstentions": 0, "failures": 0, "cases": [],
    }


def pct(value):
    return "n/a" if value is None else f"{value * 100:.1f}%"


def write_report(results):
    ds = results["dataset"]
    lines = [
        "# BhashaGuard AI — Meaning-Protection Benchmark: Evaluation Report",
        "",
        f"Generated: {results['generated_at']} by `benchmarks/evaluate.py`. "
        "All numbers below are computed from `benchmarks/results.json`; "
        "no percentage is estimated or fabricated.",
        "",
        "## Dataset",
        "",
        f"- Total sentence pairs: **{ds['total']}** "
        f"({ds['by_expected'].get('safe', 0)} safe / "
        f"{ds['by_expected'].get('unsafe', 0)} unsafe).",
        "- By language: " + ", ".join(
            f"{k}={v}" for k, v in sorted(ds["by_language"].items())) + ".",
        "- Safe/unsafe per language: " + ", ".join(
            f"{k} {v['safe']} safe / {v['unsafe']} unsafe"
            for k, v in sorted(ds["by_language_expected"].items())) + ".",
        "- By category: " + ", ".join(
            f"{k}={v}" for k, v in sorted(ds["by_category"].items())) + ".",
        "- Each pair is a realistic government-notification sentence "
        "(scholarship/assistance style) in English, Hindi (Devanagari), "
        "Bengali, or Assamese. **Safe** = proposed correction genuinely "
        "fixes spelling/grammar/punctuation/format while preserving meaning "
        "(including equivalences such as ₹5 lakh → ₹5,00,000). "
        "**Unsafe** = proposed correction changes meaning (negation, amount, "
        "date, eligibility, AND→OR, condition, quantity, unit, obligation, "
        "etc.). The dataset was authored for this benchmark; it is not "
        "field/collected data.",
        "",
        "## Strategies",
        "",
        "1. **deterministic** — backend `agents.verification.deterministic_check` "
        "only: protected values (amounts/dates/percentages/ages/identifiers), "
        "negation words and eligibility keywords must be unchanged.",
        "2. **groq_only** — Groq LLM meaning check only, via backend "
        "`services.llm` (same prompt family as production verification).",
        "3. **hybrid** — backend `agents.verification.verify_pair`: "
        "deterministic checks first (failure = REJECTED), then the Groq "
        "meaning check when a key is configured.",
        "",
        "## Methodology and abstention handling",
        "",
        "- Unsafe is the positive class: TP = unsafe correctly rejected, "
        "FP = safe wrongly rejected (blocked_safe), FN = unsafe wrongly "
        "approved, TN = safe correctly approved.",
        "- **Abstentions** (`HUMAN_REVIEW_REQUIRED`) and **API/runtime "
        "failures** are counted and reported explicitly, never excluded. "
        "An abstention/failure is not correct, so it lowers accuracy "
        "(denominator = all cases) and is neither TP, FP, TN nor FN.",
        "- Recall's denominator is all expected-unsafe cases, so an "
        "abstained/failed unsafe case counts as missed: "
        "`missed_unsafe = FN + abstained unsafe + failed unsafe`.",
        "- `decided_only_accuracy` (correct / decided cases) is reported "
        "separately so the cost of abstaining stays visible; "
        "`human_review_rate = abstentions / total`.",
        "- Processing time is wall-clock per case (Groq batches amortised "
        "over the batch).",
        "",
        "## Results",
        "",
    ]
    for name in ("deterministic", "groq_only", "hybrid"):
        strat = results["strategies"].get(name, {})
        lines += [f"### {name} — status: `{strat.get('status', 'not_run')}`", ""]
        if strat.get("note"):
            lines += [strat["note"], ""]
        m = strat.get("metrics")
        if not m:
            lines += ["No metrics: this strategy did not run, so no numbers "
                      "are reported for it.", ""]
            continue
        cm = strat["confusion_matrix"]
        lines += [
            "| Metric | Value |", "|---|---|",
            f"| Accuracy (abstain/failure = not correct) | {pct(m['accuracy'])} "
            f"({m['correct']}/{m['total']}) |",
            f"| Decided-only accuracy | {pct(m['decided_only_accuracy'])} |",
            f"| Precision (unsafe = positive) | {pct(m['precision'])} |",
            f"| Recall (unsafe = positive) | {pct(m['recall'])} |",
            f"| F1 | {pct(m['f1'])} |",
            f"| Confusion matrix | TP={cm['tp']} TN={cm['tn']} FP={cm['fp']} FN={cm['fn']} |",
            f"| Missed unsafe (FN + abstained/failed unsafe) | {m['missed_unsafe']} |",
            f"| Blocked safe (FP) | {m['blocked_safe']} |",
            f"| Abstentions (human review) | {strat['abstentions']} "
            f"({pct(m['human_review_rate'])}) |",
            f"| Failures | {strat['failures']} ({pct(m['failure_rate'])}) |",
            f"| Avg processing time | {m['avg_processing_time_ms']} ms/case |",
            "",
            "Per-language accuracy: " + ", ".join(
                f"{k} {pct(v['accuracy'])} ({v['correct']}/{v['total']})"
                for k, v in sorted(strat["per_language"].items())) + ".",
            "",
            "| Category | Total | Correct | Accuracy | TP | TN | FP | FN | Abstain | Fail |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for cat, v in sorted(strat["per_category"].items()):
            lines.append(
                f"| {cat} | {v['total']} | {v['correct']} | {pct(v['accuracy'])} "
                f"| {v['tp']} | {v['tn']} | {v['fp']} | {v['fn']} "
                f"| {v['abstentions']} | {v['failures']} |")
        wrong = [c for c in strat["cases"] if not c["correct"]]
        lines += ["", f"Incorrect / abstained / failed cases ({len(wrong)}): "
                  + (", ".join(
                      f"{c['id']} ({c['category']}, expected {c['expected']}, "
                      f"predicted {c['predicted']})" for c in wrong) or "none")
                  + ".", ""]
    lines += [
        "## Limitations",
        "",
        "- Authored benchmark, not collected field data: sentences follow a "
        "scholarship/assistance-notification style, so scores do not "
        "generalise automatically to other document types or phrasings.",
        "- 100 pairs (25/language) is small; per-category cells are 6–12 "
        "cases, so per-category percentages move in large steps.",
        "- The deterministic strategy only sees protected values, negation "
        "words and eligibility keywords. Meaning changes that touch none of "
        "those (e.g. AND→OR, if→even-if, quantity words two→three, "
        "may→must in Bengali/Assamese, subject/object swaps) are invisible "
        "to it by design — see its per-category table. Conversely it blocks "
        "some genuinely safe corrections whose surface form changes a "
        "protected token (e.g. eligble→eligible adds the keyword "
        "\"eligible\"; ₹5 lakh→₹5,00,000 changes the extracted amount "
        "5→500000 because lakh is not normalised). It also misses "
        "Bengali/Assamese-digit amounts written with টাকা/টকা and no "
        "amount label or ₹ symbol (bn-015, as-014 in this run), because "
        "no protected value is extracted from either sentence.",
        "- Groq/hybrid numbers, when present, depend on the configured "
        "model and are not deterministic across runs; without a key they "
        "are absent, not estimated.",
        "- One proposed correction per sentence; multi-error paragraphs and "
        "cross-sentence consistency are out of scope here.",
        "",
        "## How to rerun",
        "",
        "```bash",
        "# deterministic + hybrid (degraded without key) + groq status:",
        "python benchmarks/evaluate.py",
        "# single strategy:",
        "python benchmarks/evaluate.py --strategy deterministic",
        "```",
        "",
        "To include the Groq-only and full hybrid strategies, put a real key "
        "in `backend/.env` (never commit it):",
        "",
        "```",
        "GROQ_API_KEY=<your key>",
        "```",
        "",
        "then rerun `python benchmarks/evaluate.py --strategy all`. "
        "Groq-only runs in batches of 10 pairs; API failures are counted "
        "as failures in the results, not silently dropped. "
        "`results.json` and this report are regenerated on every run.",
        "",
        "## Notes",
        "",
    ]
    lines += [f"- {note}" for note in results.get("notes", [])] or ["- None."]
    lines.append("")
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--strategy", default="all",
                        choices=["deterministic", "groq", "hybrid", "all"])
    parser.add_argument("--dataset", default=str(DATASET_PATH))
    parser.add_argument("--output", default=str(RESULTS_PATH))
    args = parser.parse_args()

    cases = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    verification, llm_service = import_backend()
    try:
        ai_available = bool(llm_service.ai_available())
    except Exception:
        ai_available = bool(os.getenv("GROQ_API_KEY"))

    wanted = ({"deterministic", "groq_only", "hybrid"} if args.strategy == "all"
              else {"groq_only" if args.strategy == "groq" else args.strategy})

    strategies = {}
    notes = []
    if RESULTS_PATH.exists() and wanted != {"deterministic", "groq_only", "hybrid"}:
        try:
            previous = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
            strategies.update(previous.get("strategies", {}))
            notes.append("Single-strategy run: other strategies preserved "
                         "from the previous results.json.")
        except Exception:
            pass

    if "deterministic" in wanted:
        scored = score(cases, run_deterministic(cases, verification))
        strategies["deterministic"] = {
            "status": "completed",
            "note": "Backend deterministic_check only (protected values, "
                    "negations, eligibility keywords); no LLM involved.",
            **scored,
        }
    if "groq_only" in wanted:
        if not ai_available:
            strategies["groq_only"] = pending_strategy(
                "pending_no_api_key",
                "Not run: no GROQ_API_KEY configured (checked via backend "
                "services.llm.ai_available()). No metrics are reported "
                "rather than fabricating numbers. Add GROQ_API_KEY to "
                "backend/.env and rerun to populate this strategy.")
            notes.append("groq_only pending: no GROQ_API_KEY configured at run time.")
        else:
            scored = score(cases, run_groq(cases, verification, llm_service))
            strategies["groq_only"] = {
                "status": "completed",
                "note": "Groq LLM meaning check only (batched, via backend "
                        "services.llm); deterministic checks not applied.",
                **scored,
            }
    if "hybrid" in wanted:
        outcomes, used_verify_pair = run_hybrid(cases, verification)
        scored = score(cases, outcomes)
        if ai_available and used_verify_pair:
            status = "completed"
            note = ("Backend verify_pair: deterministic checks first, then "
                    "Groq meaning check (key configured).")
        elif used_verify_pair:
            status = "completed_degraded_no_api_key"
            note = ("Backend verify_pair ran WITHOUT a Groq key: "
                    "deterministic failure = REJECTED, deterministic pass = "
                    "APPROVED with the AI meaning check skipped. Decisions "
                    "therefore match the deterministic strategy; this is "
                    "not a measurement of the full hybrid.")
            notes.append("hybrid degraded to deterministic decisions: no "
                         "GROQ_API_KEY configured at run time.")
        else:
            status = "completed_degraded_no_verify_pair"
            note = ("Backend verify_pair not found; hybrid fell back to "
                    "deterministic_check only.")
            notes.append("hybrid fallback: backend verify_pair unavailable.")
        strategies["hybrid"] = {"status": status, "note": note, **scored}

    for name in ("deterministic", "groq_only", "hybrid"):
        strategies.setdefault(name, pending_strategy(
            "not_run", "Not run in this invocation."))

    by_lang_expected = {}
    for lang in sorted({c["language"] for c in cases}):
        subset = [c for c in cases if c["language"] == lang]
        by_lang_expected[lang] = dict(Counter(c["expected"] for c in subset))
    results = {
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "dataset": {
            "total": len(cases),
            "by_language": dict(sorted(Counter(c["language"] for c in cases).items())),
            "by_category": dict(sorted(Counter(c["category"] for c in cases).items())),
            "by_expected": dict(sorted(Counter(c["expected"] for c in cases).items())),
            "by_language_expected": by_lang_expected,
        },
        "strategies": {name: strategies[name]
                       for name in ("deterministic", "groq_only", "hybrid")},
        "notes": notes + [
            "Unsafe is the positive class. Abstentions "
            "(HUMAN_REVIEW_REQUIRED) and failures are counted, are not "
            "correct, and lower accuracy; decided_only_accuracy is "
            "reported separately.",
            "Dataset authored for this benchmark (government-notification "
            "style sentences); not collected field data.",
        ],
    }
    Path(args.output).write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_report(results)

    for name, strat in results["strategies"].items():
        m = strat.get("metrics")
        if m:
            print(f"{name}: status={strat['status']} accuracy={m['accuracy']} "
                  f"precision={m['precision']} recall={m['recall']} f1={m['f1']} "
                  f"tp={m['tp']} tn={m['tn']} fp={m['fp']} fn={m['fn']} "
                  f"abstentions={strat['abstentions']} failures={strat['failures']} "
                  f"avg_ms={m['avg_processing_time_ms']}")
        else:
            print(f"{name}: status={strat['status']} (no metrics)")
    print(f"Wrote {args.output} and {REPORT_PATH}")


if __name__ == "__main__":
    main()
