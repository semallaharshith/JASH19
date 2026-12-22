"""Verification Agent (meaning protection), fail-safe by design.

Deterministic protected checks always run on spelling-normalized text:
values (amounts/dates/times/quantities/identifiers, context-anchored),
negations, logical operators, conditionals, temporal relations,
obligations/permissions, eligibility + categories, limits, quantifiers
and proper nouns -- in English, Hindi, Bengali, Assamese and Telugu, with
Unicode whole-word matching (combining marks respected).

Decision rules (never weaken):
- deterministic-confirmed unsafe            -> REJECTED (always)
- ambiguous (confusable swap, word-order)   -> Groq, else HUMAN_REVIEW
- deterministic pass + low-risk class       -> APPROVED
  (known-spelling / punctuation / repeated-word / equivalent-value
  formatting / no change)
- deterministic pass, anything else         -> Groq must confirm;
  Groq unavailable/timeout/invalid JSON/omitted id/no key
                                            -> HUMAN_REVIEW_REQUIRED
"""
import logging
import re
import unicodedata
import uuid
from collections import Counter

from services import llm as llm_service
from utils.spelling import confusable_swap, known_spelling_fixes, \
    normalize_spelling
from utils.text_utils import WORD_CHAR, extract_values, tokens, \
    word_pattern

logger = logging.getLogger("bhashaguard.verification")

# (group, canonical label, surface phrases across en/hi/bn/as)
CONCEPTS = [
    # Negations (contractions are expanded before matching)
    ("Negation", "not", ["not", "नहीं", "न", "मत", "না", "নয়", "নই",
                         "নহয়", "নাই", "নহওঁ", "হয়নি", "করেনি",
                         "নোৱাৰে", "নোৱাৰিব",
                         # Telugu negations (whole-word only)
                         "కాదు", "లేదు", "లేరు", "వద్దు", "కూడదు",
                         "చేయకూడదు", "ఇవ్వకూడదు", "రాదు"]),
    ("Negation", "never", ["never", "कभी नहीं", "কখনো না",
                           "কেতিয়াও নহয়", "কেতিয়াও"]),
    ("Negation", "no", ["no", "none", "कोई नहीं"]),
    ("Negation", "without", ["without", "बिना", "ছাড়া", "ব্যতীত",
                             "অবিহনে"]),
    ("Negation", "neither/nor", ["neither", "nor", "न तो"]),
    # Logical operators
    ("Logical operator", "and", ["and", "और", "तथा", "एवं", "এবং",
                                 "ও", "আৰু", "আর", "మరియు"]),
    ("Logical operator", "or", ["or", "या", "अथवा", "অথবা", "বা",
                                "নাইবা", "কিংবা", "లేదా", "లేక"]),
    # Conditionals
    ("Conditional", "only if", ["only if", "केवल यदि", "শুধুমাত্র যদি",
                                "কেৱল যদি"]),
    ("Conditional", "unless", ["unless", "यदि नहीं", "যদি না", "లేకపోతే"]),
    ("Conditional", "even if", ["even if", "होने पर भी", "হলেও",
                                "হ'লেও", "হ’লেও"]),
    ("Conditional", "provided that", ["provided that", "बशर्ते"]),
    ("Conditional", "if", ["if", "यदि", "अगर", "যদি", "అయితే"]),
    # Temporal relations
    ("Temporal relation", "before", ["before", "पहले", "पूर्व", "আগে",
                                    "পূর্বে", "আগতে", "পূৰ্বে",
                                    "ముందు", "ముందే"]),
    ("Temporal relation", "after", ["after", "बाद", "पश्चात", "পরে",
                                   "পিছত", "পাছত", "తర్వాత",
                                   "తరువాత"]),
    ("Temporal relation", "until", ["until", "till", "যতক্ষণ"]),
    ("Temporal relation", "within", ["within", "के भीतर", "के अंदर",
                                     "ভিতৰত"]),
    # Obligations / permissions
    ("Obligation/permission", "must",
     ["must", "shall", "mandatory", "compulsory", "required",
      "obligatory", "अनिवार्य", "आवश्यक", "करना होगा", "देना होगा",
      "जमा करना होगा", "বাধ্যতামূলক", "আবশ্যক", "করতে হবে",
      "দিতে হবে", "দিতে হবেন", "করতে হবেন", "করতেই হবে", "দিতেই হবে", "লাগিব", "লাগে",
      "తప్పనిసరి", "తప్పనిసరిగా", "తప్పక", "చేయాలి",
      "సమర్పించాలి"]),
    ("Obligation/permission", "should",
     ["should", "ought", "चाहिए", "होना चाहिए", "উচিত"]),
    ("Obligation/permission", "may",
     ["may", "can", "could", "सकता", "सकती", "सकते", "सकें",
      "পারে", "পারবে", "পারবেন", "পাৰে", "পাৰিব", "পাৰি",
      "చేయవచ్చు", "ఇవ్వవచ్చు"]),
    ("Obligation/permission", "prohibited",
     ["prohibited", "forbidden", "प्रतिबंधित", "নিষিদ্ধ", "নিষেধ",
      "నిషేధం", "నిషిద్ధం"]),
    # Eligibility core
    ("Eligibility", "eligible",
     ["eligible", "पात्र", "যোগ্য", "అర్హులు", "అర్హుడు",
      "అర్హురాలు", "అర్హులకు", "అర్హులైన", "అర్హత"]),
    ("Eligibility", "ineligible",
     ["ineligible", "अपात्र", "অযোগ্য", "అనర్హులు", "అనర్హుడు",
      "అనర్హురాలు", "అనర్హులకు", "అనర్హత"]),
    ("Eligibility", "only", ["only", "केवल", "मात्र", "শুধুমাত্র",
                             "কেৱল", "কেৱলমাত্ৰ", "మాత్రమే",
                             "కేవలం"]),
    # Limits / direction
    ("Limit", "at least",
     ["at least", "minimum", "not less than", "कम से कम", "न्यूनतम",
      "কমপক্ষে", "কমেও", "সর্বনিম্ন", "অন্তত", "সৰ্বনিম্ন",
      "కనీసం", "కనీస"]),
    ("Limit", "at most",
     ["at most", "maximum", "not exceeding", "no more than",
      "अधिकतम", "সর্বোচ্চ", "সৰ্বাধিক", "గరిష్ఠం", "గరిష్టం",
      "మించకూడదు"]),
    ("Limit", "below",
     ["below", "under", "less than", "से कम", "এর কম", "তকৈ কম",
      "कम", "কম", "కంటే తక్కువ", "తక్కువ"]),
    ("Limit", "above",
     ["above", "over", "more than", "से अधिक", "এর বেশি",
      "তকৈ বেছি", "अधिक", "বেশি", "বেছি", "కంటే ఎక్కువ",
      "ఎక్కువ"]),
    # Quantifiers
    ("Quantifier", "all", ["all", "every", "सभी", "সব", "সকল",
                           "সকলো", "అందరు", "అందరూ"]),
    ("Quantifier", "each", ["each", "प्रत्येक", "প্রতিটি", "প্রতিজন",
                            "প্ৰতিজন", "প্ৰতিটো", "ప్రతి"]),
    ("Quantifier", "any", ["any", "कोई भी", "যেকোনো", "যিকোনো",
                           "ఏదైనా"]),
    # Eligibility categories
    ("Category", "rural", ["rural", "ग्रामीण", "গ্রামাঞ্চল",
                           "গ্রামীণ", "গ্ৰাম্য", "గ్రామీణ"]),
    ("Category", "urban", ["urban", "शहरी", "শহরাঞ্চল", "শহুরে",
                           "চহৰ", "নগৰীয়া", "పట్టణ"]),
    ("Category", "male", ["male", "man", "men", "boy", "boys",
                          "पुरुष", "छात्र", "ছাত্র", "ছাত্ৰ",
                          "ছাত্ৰই"]),
    ("Category", "female", ["female", "woman", "women", "girl",
                            "girls", "महिला", "छात्रा", "ছাত্রী",
                            "ছাত্ৰী", "ছাত্ৰীয়ে", "మహిళలు",
                            "మహిళ", "విద్యార్థినులు"]),
    ("Category", "general category",
     ["general category", "सामान्य वर्ग", "সাধারণ শ্রেণি",
      "সাধাৰণ শ্ৰেণী"]),
    ("Category", "reserved", ["reserved", "आरक्षित", "সংরক্ষিত",
                              "সংৰক্ষিত"]),
    ("Category", "scheduled caste",
     ["scheduled caste", "अनुसूचित जाति"]),
    ("Category", "scheduled tribe",
     ["scheduled tribe", "अनुसूचित जनजाति"]),
    ("Category", "obc", ["obc", "अन्य पिछड़ा वर्ग"]),
    ("Category", "ews", ["ews"]),
    ("Category", "married", ["married", "विवाहित", "বিবাহিত",
                             "వివాహితులు"]),
    ("Category", "unmarried", ["unmarried", "अविवाहित",
                               "অবিবাহিত", "అవివాహితులు"]),
    ("Category", "employed", ["employed", "रोजगाररत"]),
    ("Category", "unemployed", ["unemployed", "बेरोजगार", "বেকার",
                                "নিবনুৱা", "నిరుద్యోగులు"]),
    ("Category", "disabled", ["disabled", "दिव्यांग", "প্রতিবন্ধী",
                              "దివ్యాంగులు", "వికలాంగులు"]),
    ("Category", "widow", ["widow", "विधवा", "বিধবা", "వితంతువు",
                           "వితంతువులు"]),
    ("Category", "minority", ["minority", "अल्पसंख्यक",
                              "সংখ্যালঘু", "మైనారిటీ"]),
]

# Flatten phrases longest-first so multiword phrases win and their
# component words are masked out (only if != if + only).
_PHRASES = []
for _group, _canonical, _surfaces in CONCEPTS:
    for _surface in _surfaces:
        _PHRASES.append((_group, _canonical, _surface,
                         word_pattern(_surface)))
_PHRASES.sort(key=lambda item: -len(item[2]))

_CONTRACTIONS = {
    "don't": "do not", "dont": "do not", "doesn't": "does not",
    "doesnt": "does not", "didn't": "did not", "can't": "can not",
    "cant": "can not", "cannot": "can not", "couldn't": "could not",
    "won't": "will not", "wont": "will not", "isn't": "is not",
    "isnt": "is not", "aren't": "are not", "wasn't": "was not",
    "weren't": "were not", "shouldn't": "should not",
    "mustn't": "must not", "needn't": "need not",
    "haven't": "have not", "hasn't": "has not",
    "wouldn't": "would not", "n't": "not",
}
_CONTRACTION_RE = re.compile(
    r"(?<!" + WORD_CHAR + r")(" +
    "|".join(sorted((re.escape(k) for k in _CONTRACTIONS),
                    key=len, reverse=True)) +
    r")(?!" + WORD_CHAR + r")", re.IGNORECASE)


def _prepare(text: str) -> str:
    """Spelling-normalize + expand contractions for protected checks."""
    text = normalize_spelling(text or "")
    text = text.replace("\u2019", "'")
    return _CONTRACTION_RE.sub(
        lambda m: _CONTRACTIONS[m.group(1).lower()], text)


def concept_counts(text: str):
    """Counter {(group, canonical): n} + surface forms seen."""
    prepared = _prepare(text)
    counts = Counter()
    surfaces = {}
    masked = list(prepared)
    for group, canonical, surface, pattern in _PHRASES:
        for match in pattern.finditer("".join(masked)):
            counts[(group, canonical)] += 1
            surfaces.setdefault((group, canonical), surface)
            for i in range(match.start(), match.end()):
                masked[i] = " "
    return counts, surfaces


_MONTH_WORDS = {
    "january", "february", "march", "april", "may", "june", "july",
    "august", "september", "october", "november", "december",
    "monday", "tuesday", "wednesday", "thursday", "friday",
    "saturday", "sunday", "am", "pm", "rs", "inr",
}


def proper_nouns(text: str):
    """Capitalized proper nouns (names/locations) heuristic.

    Sentence-initial single capitalized words are excluded (they may
    just start the sentence); acronyms and mid-sentence capitalized
    words are protected. Spelling is normalized first.
    """
    prepared = normalize_spelling(text or "")
    found = []
    for match in re.finditer(r"[A-Za-z]+(?:['-][A-Za-z]+)*", prepared):
        word = match.group(0)
        if word.lower() in _MONTH_WORDS or len(word) < 2:
            continue
        if word.isupper():  # acronym / identifier-like
            found.append(word)
            continue
        if not word[:1].isupper() or not word[1:2].islower():
            continue
        before = prepared[:match.start()].rstrip()
        if not before or before[-1] in ".!?।\n":
            continue  # sentence-initial: ambiguous
        found.append(word)
    # Scheme/Category/Class/Group/Type + letter-or-number labels.
    for match in re.finditer(
            r"\b(Scheme|Category|Class|Group|Type|Phase|Part)\s+"
            r"([A-Z0-9])\b", prepared):
        found.append(f"{match.group(1)} {match.group(2)}")
    return Counter(found)


def protected_information(text):
    items = [f"{v['kind']}: {v['raw']}" for v in extract_values(text)]
    counts, surfaces = concept_counts(text)
    for (group, canonical) in sorted(counts):
        items.append(f"{group.lower()}: {surfaces[(group, canonical)]}")
    items += [f"name/location: {name}"
              for name in sorted(proper_nouns(text))]
    return items


def _value_reasons(original, proposed):
    reasons = []
    orig = extract_values(_prepare(original))
    prop = extract_values(_prepare(proposed))
    orig_multi = Counter((v["kind"], v["normalized"]) for v in orig)
    prop_multi = Counter((v["kind"], v["normalized"]) for v in prop)
    if orig_multi != prop_multi:
        kinds = sorted({k for k, _ in orig_multi} |
                       {k for k, _ in prop_multi})
        for kind in kinds:
            before = sorted(v for (k, v) in orig_multi.elements()
                            if k == kind)
            after = sorted(v for (k, v) in prop_multi.elements()
                           if k == kind)
            if before == after:
                continue
            if len(before) == len(after):
                for old, new in zip(before, after):
                    if old != new:
                        reasons.append(
                            f"Protected {kind} changed: {old} -> {new}.")
            else:
                removed = sorted((Counter(before) -
                                  Counter(after)).elements())
                added = sorted((Counter(after) -
                                Counter(before)).elements())
                if removed:
                    reasons.append(
                        f"Protected {kind} removed/changed: "
                        + ", ".join(removed) + ".")
                if added:
                    reasons.append(
                        f"Protected {kind} introduced: "
                        + ", ".join(added) + ".")
        return reasons
    # Same values overall: check they were not swapped between
    # entities/contexts (ordered + context-anchored comparison).
    orig_seq = [(v["kind"], v["normalized"]) for v in orig]
    prop_seq = [(v["kind"], v["normalized"]) for v in prop]
    if orig_seq != prop_seq:
        orig_anchored = Counter((v["kind"], v["context"],
                                 v["normalized"]) for v in orig)
        prop_anchored = Counter((v["kind"], v["context"],
                                 v["normalized"]) for v in prop)
        if orig_anchored != prop_anchored:
            detail = []
            for value in orig:
                match = next(
                    (p for p in prop
                     if p["kind"] == value["kind"]
                     and p["context"] == value["context"]
                     and p["normalized"] != value["normalized"]), None)
                if match:
                    detail.append(
                        f"'{value['context']}' {value['normalized']} "
                        f"-> {match['normalized']}")
            reasons.append(
                "Protected values were reassigned between contexts"
                + (": " + "; ".join(detail) if detail else
                   " (order/context changed)") + ".")
    return reasons


def _concept_reasons(original, proposed):
    reasons = []
    before, _ = concept_counts(original)
    after, _ = concept_counts(proposed)
    if before == after:
        return reasons
    groups = sorted({g for g, _ in before} | {g for g, _ in after})
    for group in groups:
        removed = sorted((Counter({c: n for (g, c), n in before.items()
                                   if g == group}) -
                          Counter({c: n for (g, c), n in after.items()
                                   if g == group})).elements())
        added = sorted((Counter({c: n for (g, c), n in after.items()
                                 if g == group}) -
                        Counter({c: n for (g, c), n in before.items()
                                 if g == group})).elements())
        if removed and added and len(removed) == len(added):
            for old, new in zip(removed, added):
                reasons.append(f"{group} changed: {old} -> {new}.")
        else:
            if removed:
                reasons.append(f"{group} removed: "
                               + ", ".join(removed) + ".")
            if added:
                reasons.append(f"{group} added: "
                               + ", ".join(added) + ".")
    return reasons


def _proper_noun_reasons(original, proposed):
    before = proper_nouns(original)
    after = proper_nouns(proposed)
    if before == after:
        return []
    removed = sorted((before - after).elements())
    added = sorted((after - before).elements())
    if removed and added and len(removed) == len(added):
        return [f"Name/location changed: {old} -> {new}."
                for old, new in zip(removed, added)]
    parts = []
    if removed:
        parts.append("removed: " + ", ".join(removed))
    if added:
        parts.append("added: " + ", ".join(added))
    return ["Name/location change (" + "; ".join(parts) + ")."]


def deterministic_assessment(original, proposed):
    """{status: pass|reject|uncertain, reasons: [...]}"""
    reasons = []
    reasons += _value_reasons(original, proposed)
    reasons += _concept_reasons(original, proposed)
    reasons += _proper_noun_reasons(original, proposed)
    if reasons:
        return {"status": "reject", "reasons": reasons}
    uncertain = []
    swap = confusable_swap(_prepare(original), _prepare(proposed))
    if swap:
        uncertain.append(
            f"Ambiguous word change '{swap[0]}' -> '{swap[1]}' could "
            "change the meaning; it needs AI or human confirmation.")
    before_tokens = [t.lower() for t in tokens(_prepare(original))]
    after_tokens = [t.lower() for t in tokens(_prepare(proposed))]
    if (before_tokens != after_tokens
            and Counter(before_tokens) == Counter(after_tokens)):
        uncertain.append(
            "Word order changed without any word change; roles/"
            "meaning may have changed and need confirmation.")
    if uncertain:
        return {"status": "uncertain", "reasons": uncertain}
    return {"status": "pass", "reasons": []}


def deterministic_check(original, proposed):
    """(ok, reasons). ok only when the assessment fully passes;
    uncertain counts as not-ok here (benchmark compatibility)."""
    assessment = deterministic_assessment(original, proposed)
    return assessment["status"] == "pass", assessment["reasons"]


def _canonical_form(text):
    """Spelling/value/punctuation-canonical form for equivalence."""
    prepared = _prepare(text)
    values = extract_values(prepared)
    out, last = [], 0
    for value in values:
        out.append(prepared[last:value["start"]])
        out.append(f"<{value['kind']}:{value['normalized']}>")
        last = value["end"]
    out.append(prepared[last:])
    canon = "".join(out).lower()
    canon = re.sub(r"[^\w<>:\u0900-\u0963\u0970-\u097f\u0980-\u09ff"
                   r"\u0c00-\u0c7f]+", " ", canon)
    return re.sub(r"\s+", " ", canon).strip()


def low_risk_class(original, proposed):
    """Explicit low-risk deterministic classes, or None.

    Only called after deterministic checks pass, so no protected
    token changed. Classes: no change, known-spelling fix,
    punctuation-only, repeated-word removal, equivalent-value
    formatting (Rs. 50000 == ₹50,000, two copies == 2 copies).
    """
    orig = unicodedata.normalize("NFC", original or "").strip()
    prop = unicodedata.normalize("NFC", proposed or "").strip()
    if orig == prop:
        return "no change"
    if known_spelling_fixes(orig, prop):
        return "known-spelling correction"
    strip_punct = lambda s: re.sub(
        r"[\s\.,;:!?।'\"()\-–—]+", "", normalize_spelling(s)).lower()
    if strip_punct(orig) == strip_punct(prop):
        return "punctuation-only correction"
    before = [t.lower() for t in tokens(normalize_spelling(orig))]
    after = [t.lower() for t in tokens(normalize_spelling(prop))]
    deduped = [t for i, t in enumerate(before)
               if i == 0 or t != before[i - 1]]
    if deduped == after and len(before) != len(after):
        return "repeated-word removal"
    if _canonical_form(orig) == _canonical_form(prop):
        return "equivalent-value formatting"
    return None


def _groq_meaning_check(pairs):
    """pairs: [{error_id, original, proposed}]
    -> {error_id: (decision, reason)} or None if AI unavailable,
    failed, timed out, or returned malformed output. Omitted
    error_ids are simply absent; callers must treat them as
    HUMAN_REVIEW_REQUIRED, never as approval."""
    llm = llm_service.get_llm()
    if llm is None or not pairs:
        return None
    lines = [llm_service.UNTRUSTED_DATA_GUARD, "",
             "For each pair, decide whether the proposed correction "
             "preserves the exact meaning of the original sentence, "
             "including eligibility, obligations, negations, numbers, "
             "dates and conditions. Return JSON only: "
             '{"results": [{"error_id": str, "decision": '
             '"APPROVED|REJECTED|HUMAN_REVIEW_REQUIRED", '
             '"reason": str}]}. Include every error_id exactly once.',
             "<document_data>"]
    for pair in pairs:
        lines.append(f"error_id={pair['error_id']}")
        lines.append(f"original: {pair['original']}")
        lines.append(f"proposed: {pair['proposed']}")
        lines.append("---")
    lines.append("</document_data>")
    try:
        raw = llm_service.invoke_json(
            llm,
            "You are a meaning-protection verifier for official "
            "multilingual documents. Be conservative: any doubt means "
            "HUMAN_REVIEW_REQUIRED.",
            "\n".join(lines))
    except Exception as exc:  # unavailable / timeout / invalid JSON
        logger.warning("Meaning check degraded: %s", exc)
        return None
    results = raw.get("results") if isinstance(raw, dict) else raw
    if not isinstance(results, list):
        logger.warning("Meaning check returned malformed output")
        return None
    decisions = {}
    for entry in results:
        if isinstance(entry, dict) and entry.get("error_id"):
            decision = entry.get("decision")
            if decision not in ("APPROVED", "REJECTED",
                                "HUMAN_REVIEW_REQUIRED"):
                decision = "HUMAN_REVIEW_REQUIRED"
            decisions[entry["error_id"]] = (
                decision, str(entry.get("reason", "")))
    return decisions


def verify_pair(original_sentence, proposed_correction):
    """Real verification logic for one pair (used by test-unsafe)."""
    assessment = deterministic_assessment(original_sentence,
                                          proposed_correction)
    protected = protected_information(original_sentence)
    ai = llm_service.ai_available()
    if assessment["status"] == "reject":
        return {"decision": "REJECTED",
                "reason": " ".join(assessment["reasons"]),
                "protected_information": protected,
                "ai_available": ai}
    if assessment["status"] == "pass":
        low_risk = low_risk_class(original_sentence,
                                  proposed_correction)
        if low_risk:
            return {"decision": "APPROVED",
                    "reason": (f"Deterministic protected checks passed; "
                               f"low-risk {low_risk} with no protected "
                               "information changed."),
                    "protected_information": protected,
                    "ai_available": ai}
    # Uncertain, or a substantive correction: Groq must confirm.
    decisions = _groq_meaning_check([{
        "error_id": "test", "original": original_sentence,
        "proposed": proposed_correction}])
    if decisions and "test" in decisions:
        decision, reason = decisions["test"]
        prefix = (" ".join(assessment["reasons"]) + " "
                  if assessment["reasons"] else "")
        return {"decision": decision,
                "reason": prefix + (reason or
                                    "AI meaning check completed."),
                "protected_information": protected,
                "ai_available": ai}
    reason = " ".join(assessment["reasons"])
    reason = (reason + " " if reason else "") + (
        "Deterministic protected checks passed, but this is not a "
        "low-risk deterministic correction and the AI meaning check "
        + ("failed or returned no decision for it; " if ai else
           "is unavailable (no GROQ_API_KEY); ")
        + "a human must review it before it can be applied.")
    return {"decision": "HUMAN_REVIEW_REQUIRED", "reason": reason,
            "protected_information": protected, "ai_available": ai}


def _apply(paragraph_text, finding):
    start, end = finding["start_offset"], finding["end_offset"]
    if paragraph_text[start:end] == finding["original_text"]:
        return (paragraph_text[:start] + finding["suggested_text"]
                + paragraph_text[end:])
    return paragraph_text.replace(finding["original_text"],
                                  finding["suggested_text"], 1)


def run_verification(findings, documents, retry_count=0):
    """Verify findings; returns (findings, meaning_items, message).

    Deterministic-confirmed unsafe corrections are REJECTED on every
    pass, including after the proofreading retry -- the retry can
    only replace them with a safer correction, never convert them
    into an exportable state.
    """
    meaning_items = []
    linguistic = []
    for finding in findings:
        finding.setdefault("source_location", None)
        finding.setdefault("protected_information", [])
        finding.setdefault("manual_resolution", None)
        if finding["error_type"] == "formatting":
            finding["verification_status"] = "APPROVED"
            finding["verification_reason"] = (
                "Formatting-only change; document meaning is unaffected.")
        elif finding["error_type"] in ("numerical_consistency",
                                       "cross_language", "meaning_risk"):
            finding["verification_status"] = "HUMAN_REVIEW_REQUIRED"
            finding["verification_reason"] = (
                "A human must confirm which value is correct; the system "
                "does not assume either version is right.")
        else:
            linguistic.append(finding)

    pairs = []
    for finding in linguistic:
        doc = documents[finding["document_index"]] \
            if finding["document_index"] < len(documents) \
            else {"paragraphs": []}
        para = next((p for p in doc["paragraphs"]
                     if p["paragraph_id"] == finding["paragraph_id"]),
                    None)
        original_sentence = para["text"] if para \
            else finding["original_text"]
        proposed_sentence = _apply(original_sentence, finding)
        finding["_original_sentence"] = original_sentence
        finding["_proposed_sentence"] = proposed_sentence
        finding["protected_information"] = protected_information(
            original_sentence)
        if para is not None and not finding.get("source_location"):
            finding["source_location"] = para.get("source_location")
        assessment = deterministic_assessment(original_sentence,
                                              proposed_sentence)
        if assessment["status"] == "reject":
            finding["verification_status"] = "REJECTED"
            finding["verification_reason"] = " ".join(
                assessment["reasons"])
        elif assessment["status"] == "pass" and low_risk_class(
                original_sentence, proposed_sentence):
            finding["verification_status"] = "APPROVED"
            finding["verification_reason"] = (
                "Deterministic protected checks passed; low-risk "
                + low_risk_class(original_sentence, proposed_sentence)
                + " with no protected information changed.")
        else:
            finding["_uncertain_reasons"] = assessment["reasons"]
            pairs.append({"error_id": finding["error_id"],
                          "original": original_sentence,
                          "proposed": proposed_sentence})

    decisions = _groq_meaning_check(pairs)
    for pair in pairs:
        finding = next(f for f in linguistic
                       if f["error_id"] == pair["error_id"])
        uncertain = " ".join(finding.pop("_uncertain_reasons", []))
        if decisions and pair["error_id"] in decisions:
            decision, reason = decisions[pair["error_id"]]
            finding["verification_status"] = decision
            finding["verification_reason"] = (
                (uncertain + " " if uncertain else "")
                + (reason or "AI meaning check completed; protected "
                             "information preserved."))
        else:
            finding["verification_status"] = "HUMAN_REVIEW_REQUIRED"
            finding["verification_reason"] = (
                (uncertain + " " if uncertain else "")
                + "Deterministic protected checks passed, but this is "
                  "not a low-risk deterministic correction and the AI "
                  "meaning check "
                + ("failed or returned no decision for it; "
                   if llm_service.ai_available() else
                   "is unavailable (no GROQ_API_KEY); ")
                + "a human must review it before it can be applied.")

    for finding in linguistic:
        original_sentence = finding.pop("_original_sentence")
        meaning_items.append({
            "error_id": finding["error_id"],
            "original_sentence": original_sentence,
            "proposed_correction": finding.pop("_proposed_sentence"),
            "decision": finding["verification_status"],
            "reason": finding["verification_reason"],
            "protected_information": finding["protected_information"],
            "manual_resolution": finding.get("manual_resolution"),
        })
    blocked = sum(1 for f in findings
                  if f["verification_status"] == "REJECTED")
    message = (f"Verified {len(linguistic)} correction(s); "
               f"{blocked} unsafe correction(s) blocked.")
    if not llm_service.ai_available():
        message += " AI meaning check skipped (no GROQ_API_KEY)."
    return findings, meaning_items, message


def new_error_id(prefix="err"):
    return f"{prefix}-{uuid.uuid4().hex[:10]}"
