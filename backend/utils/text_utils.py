"""Deterministic value extraction + normalization.

Handles Indian digit grouping (50,000 / 5,00,000), Devanagari,
Bengali/Assamese and Telugu (౦-౯) digits, currency words and scale
words (lakh/crore/thousand/million + Hindi/Bengali/Assamese/Telugu
equivalents such as లక్ష/కోటి/రూపాయలు), dates (including Telugu month
names), times, percentages (శాతం), age limits (వయస్సు), quantities
with units (including number words such as two/दो/দুটি/రెండు), and
identifiers.

Every extracted value carries a short left-context anchor (the content
words immediately before it) so verification can detect values being
swapped between two schemes/entities, not just changed in total.
"""
import re
import unicodedata
from datetime import datetime

_DIGIT_MAP = {}
for i in range(10):
    _DIGIT_MAP[chr(0x0966 + i)] = str(i)  # Devanagari digits
    _DIGIT_MAP[chr(0x09E6 + i)] = str(i)  # Bengali digits
    _DIGIT_MAP[chr(0x0C66 + i)] = str(i)  # Telugu digits ౦-౯


def to_ascii_digits(text: str) -> str:
    return "".join(_DIGIT_MAP.get(ch, ch) for ch in text)


def normalize_number(raw: str):
    """'₹50,000' / '৫০,০০০' / '50000.00' -> 50000.0 (or None)."""
    s = to_ascii_digits(raw)
    s = re.sub(r"[^0-9.]", "", s)
    if not s or s == ".":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _fmt_num(v: float) -> str:
    return str(int(v)) if v == int(v) else str(v)


# Unicode-aware word character: letters + combining marks (Devanagari /
# Bengali vowel signs are marks, which Python's \w and \b do NOT cover,
# so ASCII-style boundaries silently break Indic words such as টাকা).
WORD_CHAR = (r"(?:[^\W\d_]|[\u0300-\u036f\u0900-\u0963\u0970-\u097f"
             r"\u0980-\u09e5\u09f0-\u09fe"
             # Telugu block U+0C00-U+0C7F minus its digits U+0C66-U+0C6F
             r"\u0c00-\u0c65\u0c70-\u0c7f\u200c\u200d])")
TOKEN = WORD_CHAR + r"+(?:['\u2019]" + WORD_CHAR + r"+)*"
_TOKEN_RE = re.compile(TOKEN)


def word_pattern(phrase: str) -> re.Pattern:
    """Whole-word/phrase pattern respecting Unicode combining marks.

    Hindi न inside नहीं or Bengali না inside নাগরিক must not match:
    the lookarounds reject a match touching another word character
    (including vowel signs) on either side.
    """
    parts = [re.escape(p) for p in phrase.strip().split()]
    body = r"\s+".join(parts)
    return re.compile(r"(?<!" + WORD_CHAR + r")(?<![0-9_])" + body +
                      r"(?!" + WORD_CHAR + r")(?![0-9_])",
                      re.IGNORECASE | re.UNICODE)


def find_phrase(text: str, phrase: str):
    return list(word_pattern(phrase).finditer(text or ""))


def tokens(text: str):
    return _TOKEN_RE.findall(unicodedata.normalize("NFC", text or ""))


_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5,
    "june": 6, "july": 7, "august": 8, "september": 9, "october": 10,
    "november": 11, "december": 12, "jan": 1, "feb": 2, "mar": 3,
    "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9,
    "oct": 10, "nov": 11, "dec": 12,
    "जनवरी": 1, "फरवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6,
    "जुलाई": 7, "अगस्त": 8, "सितंबर": 9, "अक्टूबर": 10, "नवंबर": 11,
    "दिसंबर": 12,
    "জানুয়ারি": 1, "ফেব্রুয়ারি": 2, "মার্চ": 3, "এপ্রিল": 4, "মে": 5,
    "জুন": 6, "জুলাই": 7, "আগস্ট": 8, "সেপ্টেম্বর": 9, "অক্টোবর": 10,
    "নভেম্বর": 11, "ডিসেম্বর": 12,
    "জানুৱাৰী": 1, "ফেব্ৰুৱাৰী": 2, "মাৰ্চ": 3, "এপ্ৰিল": 4,
    "জুলাই": 7, "আগষ্ট": 8, "ছেপ্টেম্বৰ": 9, "অক্টোবৰ": 10,
    "নৱেম্বৰ": 11, "ডিচেম্বৰ": 12,
    # Telugu month names (with common -రు/-ర్ spelling variants)
    "జనవరి": 1, "ఫిబ్రవరి": 2, "మార్చి": 3, "ఏప్రిల్": 4, "మే": 5,
    "జూన్": 6, "జులై": 7, "జూలై": 7, "ఆగస్టు": 8, "ఆగష్టు": 8,
    "సెప్టెంబరు": 9, "సెప్టెంబర్": 9, "అక్టోబరు": 10,
    "అక్టోబర్": 10, "నవంబరు": 11, "నవంబర్": 11,
    "డిసెంబరు": 12, "డిసెంబర్": 12,
}
_MONTH_ALT = "|".join(sorted((re.escape(m) for m in _MONTHS),
                             key=len, reverse=True))

_NUM = r"[0-9०-९০-৯౦-౯][0-9०-९০-৯౦-౯,]*(?:\.[0-9०-९০-৯౦-౯]+)?"
# NOTE: no trailing \b after Indic currency words -- টাকা/रुपये end in a
# combining mark, so \b never matches there and the amount is lost.
_CURRENCY = (r"(?:₹|Rs\.?|INR|rupees?|रुपये|रुपया|रु\.?|টাকা|টকা|taka"
             r"|రూపాయలు|రూపాయి|రూపాయ|రూ\.)")
_AMOUNT_LABEL = r"(?:amount|राशि|धनराशि|পরিমাণ|পৰিমাণ|మొత్తం|మొత్తము)"

SCALE_WORDS = {
    "thousand": 1_000, "lakh": 100_000, "lac": 100_000,
    "crore": 10_000_000, "million": 1_000_000, "billion": 1_000_000_000,
    "हजार": 1_000, "लाख": 100_000, "करोड़": 10_000_000,
    "হাজার": 1_000, "লক্ষ": 100_000, "লাখ": 100_000, "কোটি": 10_000_000,
    "হাজাৰ": 1_000,
    # Telugu scale words incl. plural/oblique morphological variants
    "వేయి": 1_000, "వేలు": 1_000,
    "లక్ష": 100_000, "లక్షలు": 100_000, "లక్షల": 100_000,
    "కోటి": 10_000_000, "కోట్లు": 10_000_000, "కోట్ల": 10_000_000,
}
_SCALE_ALT = "|".join(sorted((re.escape(s) for s in SCALE_WORDS),
                             key=len, reverse=True))

NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5,
    "छह": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "এক": 1, "দুই": 2, "দুটি": 2, "দুটো": 2, "তিন": 3, "তিনটি": 3,
    "চার": 4, "চারটি": 4, "পাঁচ": 5, "পাঁচটি": 5, "ছয়": 6, "সাত": 7,
    "আট": 8, "নয়": 9, "দশ": 10,
    "দুটা": 2, "তিনিটা": 3, "চাৰিটা": 4, "পাঁচটা": 5,
    "ఒకటి": 1, "ఒక": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4,
    "ఐదు": 5, "ఆరు": 6, "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9,
    "పది": 10,
}
_NUMWORD_ALT = "|".join(sorted((re.escape(s) for s in NUMBER_WORDS),
                               key=len, reverse=True))

UNITS = {
    "copy": "copy", "copies": "copy", "page": "page", "pages": "page",
    "document": "document", "documents": "document",
    "photo": "photo", "photos": "photo", "photograph": "photo",
    "photographs": "photo", "seat": "seat", "seats": "seat",
    "day": "day", "days": "day", "week": "week", "weeks": "week",
    "month": "month", "months": "month", "year": "year", "years": "year",
    "hour": "hour", "hours": "hour", "minute": "minute",
    "minutes": "minute", "kg": "kg", "kilogram": "kg",
    "kilograms": "kg", "gram": "g", "grams": "g", "g": "g",
    "km": "km", "kilometre": "km", "kilometer": "km",
    "metre": "m", "meter": "m", "cm": "cm", "mm": "mm",
    "litre": "litre", "liter": "litre", "ml": "ml",
    "प्रतियाँ": "copy", "प्रति": "copy", "पृष्ठ": "page",
    "दिन": "day", "महीने": "month", "महीना": "month", "वर्ष": "year",
    "घंटे": "hour", "किलो": "kg",
    "প্রতিলিপি": "copy", "কপি": "copy", "পৃষ্ঠা": "page",
    "দিন": "day", "মাস": "month", "বছর": "year", "ঘণ্টা": "hour",
    "প্ৰতিলিপি": "copy", "পৃষ্ঠা": "page", "মাহ": "month",
    "বছৰ": "year",
    "కాపీలు": "copy", "కాపీ": "copy", "పేజీలు": "page",
    "రోజులు": "day", "రోజు": "day", "నెలలు": "month",
    "నెల": "month", "సంవత్సరాలు": "year", "సంవత్సరాల": "year",
    "సంవత్సరం": "year", "గంటలు": "hour", "గంట": "hour",
    "వారాలు": "week", "వారం": "week",
}
_UNIT_ALT = "|".join(sorted((re.escape(u) for u in UNITS),
                            key=len, reverse=True))

_PATTERNS = [
    ("date", re.compile(
        rf"(?<![0-9०-९০-৯౦-౯])(?P<d>[0-9०-९০-৯౦-౯]{{1,2}})[/.\-]"
        rf"(?P<m>[0-9०-९০-৯౦-౯]{{1,2}})[/.\-](?P<y>[0-9०-९০-৯౦-౯]{{4}})"
        rf"(?![0-9०-९০-৯౦-౯])")),
    ("date", re.compile(
        rf"(?<![0-9०-९০-৯౦-౯])(?P<y>[0-9०-९০-৯౦-౯]{{4}})-"
        rf"(?P<m>[0-9०-९০-৯౦-౯]{{1,2}})-(?P<d>[0-9०-९০-৯౦-౯]{{1,2}})"
        rf"(?![0-9०-९০-৯౦-౯])")),
    ("date", re.compile(
        rf"(?<![0-9०-९০-৯౦-౯])(?P<d>[0-9०-९০-৯౦-౯]{{1,2}})(?:st|nd|rd|th)?"
        rf"\s+(?P<mon>{_MONTH_ALT})(?!" + WORD_CHAR + rf")\s*,?\s+"
        rf"(?P<y>[0-9०-९০-৯౦-౯]{{4}})", re.IGNORECASE)),
    ("date", re.compile(
        rf"(?<!" + WORD_CHAR + rf")(?P<mon>{_MONTH_ALT})"
        rf"(?!" + WORD_CHAR + rf")\s+(?P<d>[0-9०-९০-৯౦-౯]{{1,2}})"
        rf"(?:st|nd|rd|th)?\s*,?\s+(?P<y>[0-9०-९০-৯౦-౯]{{4}})",
        re.IGNORECASE)),
    ("quantity", re.compile(
        rf"(?<![0-9०-९০-৯౦-౯])(?P<v>{_NUM})(?:টি|টা|টো)?\s*(?P<unit>{_UNIT_ALT})"
        rf"(?!" + WORD_CHAR + r")", re.IGNORECASE)),
    ("quantity", re.compile(
        rf"(?<!" + WORD_CHAR + rf")(?P<word>{_NUMWORD_ALT})"
        rf"(?!" + WORD_CHAR + rf")\s+(?P<unit>{_UNIT_ALT})"
        rf"(?!" + WORD_CHAR + r")", re.IGNORECASE)),
    ("time", re.compile(
        rf"(?<![0-9०-९০-৯౦-౯])(?P<h>[0-9०-९০-৯౦-౯]{{1,2}})"
        rf"(?::(?P<min>[0-9०-९০-৯౦-౯]{{2}}))?\s*(?P<ampm>a\.?m\.?|p\.?m\.?)"
        rf"(?![A-Za-z])", re.IGNORECASE)),
    ("time", re.compile(
        rf"(?<![0-9०-९০-৯:])(?P<h>[0-9०-९০-৯౦-౯]{{1,2}}):"
        rf"(?P<min>[0-9०-९০-৯౦-౯]{{2}})(?::[0-9०-९০-৯౦-౯]{{2}})?"
        rf"(?![0-9०-९০-৯౦-౯:])")),
    ("quantity", re.compile(
        rf"(?<![0-9०-९০-৯౦-౯])(?P<v>{_NUM})(?:টি|টা|টো)?\s*(?P<unit>{_UNIT_ALT})"
        rf"(?!" + WORD_CHAR + r")", re.IGNORECASE)),
    ("quantity", re.compile(
        rf"(?<!" + WORD_CHAR + rf")(?P<word>{_NUMWORD_ALT})"
        rf"(?!" + WORD_CHAR + rf")\s+(?P<unit>{_UNIT_ALT})"
        rf"(?!" + WORD_CHAR + r")", re.IGNORECASE)),
    ("time", re.compile(
        rf"(?<![0-9०-९০-৯౦-౯])(?P<h>[0-9०-९০-৯౦-౯]{{1,2}})\s*"
        rf"(?:o'clock|बजे|টায়|টা|বজাত|বজা)(?!" + WORD_CHAR + r")",
        re.IGNORECASE)),
    ("amount", re.compile(
        rf"{_CURRENCY}\s*(?P<v>{_NUM})\s*(?P<scale>{_SCALE_ALT})"
        rf"(?!" + WORD_CHAR + r")", re.IGNORECASE)),
    ("amount", re.compile(
        rf"(?<![0-9०-९০-৯౦-౯])(?P<v>{_NUM})\s*(?P<scale>{_SCALE_ALT})"
        rf"(?!" + WORD_CHAR + rf")(?:\s*{_CURRENCY})?", re.IGNORECASE)),
    ("amount", re.compile(rf"{_CURRENCY}\s*(?P<v>{_NUM})", re.IGNORECASE)),
    ("amount", re.compile(
        rf"(?<![0-9०-९০-৯౦-౯])(?P<v>{_NUM})\s*{_CURRENCY}"
        rf"(?!" + WORD_CHAR + r")", re.IGNORECASE)),
    ("amount", re.compile(
        rf"{_AMOUNT_LABEL}(?!" + WORD_CHAR + rf")\D{{0,25}}?(?P<v>{_NUM})",
        re.IGNORECASE)),
    ("amount", re.compile(
        r"(?<![0-9०-९০-৯౦-౯])(?P<v>[0-9०-९০-৯౦-౯]{1,3}"
        r"(?:,[0-9०-९০-৯౦-౯]{2})+,[0-9०-९০-৯౦-౯]{3})(?![0-9०-९০-৯౦-౯])")),
    ("percentage", re.compile(
        rf"(?<![0-9०-९০-৯౦-౯])(?P<v>{_NUM})\s*"
        rf"(?:%|percent|प्रतिशत|শতাংশ|শতকৰা|శాతం|శాతానికి|శాతంతో)"
        rf"(?!" + WORD_CHAR + r")",
        re.IGNORECASE)),
    ("age_limit", re.compile(
        rf"(?:age|आयु|বয়স|বয়সসীমা|उम्र|వయస్సు|వయసు)(?!" + WORD_CHAR +
        rf")\D{{0,25}}?(?P<v>[0-9०-९০-৯౦-౯]{{1,3}})", re.IGNORECASE)),
    ("age_limit", re.compile(
        rf"(?<![0-9०-९০-৯౦-౯])(?P<v>[0-9०-९০-৯౦-౯]{{1,3}})\s*"
        rf"(?:years?\s+old|वर्ष|বছৰ|বছর|సంవత్సరాలు|సంవత్సరాల|"
        rf"సంవత్సరం)(?!" + WORD_CHAR + r")",
        re.IGNORECASE)),
    ("identifier", re.compile(
        r"\b(?P<v>[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")),
    ("identifier", re.compile(
        r"\b(?P<v>[A-Z]{2,}[-/][0-9]{3,}(?:[-/][A-Z0-9]+)?)\b")),
    ("identifier", re.compile(
        r"\b(?P<v>[A-Z]{2,}[0-9]{4,}[A-Z0-9]*)\b")),
    ("identifier", re.compile(
        r"\b(?:order|application|registration|reference|ref|id|no\.?|"
        r"number|क्रमांक|নম্বৰ|নম্বর|সংখ্যা|సంఖ్య|నంబరు|నంబర్)"
        r"\s*(?:no\.?|number)?\s*[:#]?\s*(?P<v>[A-Za-z0-9][A-Za-z0-9/-]{3,})",
        re.IGNORECASE)),
]

_STOPWORDS = {
    "the", "is", "are", "was", "were", "be", "of", "to",
    "for", "in", "on", "at", "by", "and", "or", "will", "shall",
    "amount", "rs", "inr", "rupees", "rupee",
}


def _context_anchor(text: str, start: int) -> str:
    """Last few content words before a value (entity/context anchor)."""
    before = text[max(0, start - 90):start]
    before = re.split(r"[.;\n।]", before)[-1]
    words = [w.lower() for w in tokens(before)]
    words = [w for w in words if w not in _STOPWORDS]
    return " ".join(words[-3:])


def _normalize(kind: str, match) -> str:
    groups = match.groupdict()
    if kind == "date":
        try:
            day = int(to_ascii_digits(groups["d"]))
            year = int(to_ascii_digits(groups["y"]))
            if groups.get("mon"):
                month = _MONTHS[groups["mon"].lower()]
            else:
                month = int(to_ascii_digits(groups["m"]))
            return datetime(year, month, day).date().isoformat()
        except (ValueError, KeyError):
            return match.group(0)
    if kind == "time":
        hour = int(to_ascii_digits(groups["h"]))
        minute = int(to_ascii_digits(groups["min"])) if groups.get("min") else 0
        ampm = (groups.get("ampm") or "").lower().replace(".", "")
        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        return f"{hour:02d}:{minute:02d}"
    if kind in ("amount", "percentage", "age_limit"):
        value = normalize_number(groups["v"])
        if value is None:
            return groups["v"]
        scale = groups.get("scale")
        if scale:
            value *= SCALE_WORDS.get(scale.lower(), 1)
        return _fmt_num(value)
    if kind == "quantity":
        if groups.get("word"):
            value = float(NUMBER_WORDS[groups["word"].lower()])
        else:
            value = normalize_number(groups["v"])
            if value is None:
                return match.group(0)
        unit = UNITS.get(groups["unit"].lower(), groups["unit"].lower())
        return f"{_fmt_num(value)} {unit}"
    return to_ascii_digits(groups["v"]).upper().replace(" ", "")


def extract_values(text: str):
    """Return [{kind, raw, normalized, start, end, context}] sorted,
    non-overlapping. Earlier (more specific) patterns win overlaps."""
    text = unicodedata.normalize("NFC", text or "")
    found = []
    occupied = []
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text):
            if kind == "identifier" and not any(
                    ch.isdigit() for ch in to_ascii_digits(
                        match.group("v"))):
                continue
            if kind == "time":
                hour = int(to_ascii_digits(match.group("h")))
                minute = match.groupdict().get("min")
                if hour > 23 or (minute and int(
                        to_ascii_digits(minute)) > 59):
                    continue
            start, end = match.span()
            if any(start < e and end > s for s, e in occupied):
                continue
            occupied.append((start, end))
            found.append({
                "kind": kind,
                "raw": match.group(0),
                "normalized": _normalize(kind, match),
                "start": start,
                "end": end,
                "context": _context_anchor(text, start),
            })
    # A year-quantity in an age context is an age limit in every
    # language, regardless of word order (age ... 25 years /
    # বয়স 25 বছরের), so cross-language comparison sees one kind.
    if re.search(r"(?i)\bage\b|आयु|उम्र|বয়স|వయస్సు|వయసు", text):
        for value in found:
            if value["kind"] == "quantity" and \
                    value["normalized"].endswith(" year"):
                value["kind"] = "age_limit"
                value["normalized"] = value["normalized"].split()[0]
    return sorted(found, key=lambda v: v["start"])


def values_by_kind(text: str):
    out = {}
    for value in extract_values(text):
        out.setdefault(value["kind"], []).append(value)
    return out
