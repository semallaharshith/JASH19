"""Curated known-misspelling normalization.

Known misspellings are normalized BEFORE protected-information
comparison, so fixing "eligble" -> "eligible" is not mistaken for
adding an eligibility keyword, while removing "not" from
"not eligible" is still caught. Only unambiguous misspellings belong
here; real-word confusables (principal/principle) are listed
separately as ambiguous and never auto-approved.
"""
import re
import unicodedata

from utils.text_utils import WORD_CHAR

MISSPELLINGS = {
    # English (official-notification vocabulary)
    "eligble": "eligible", "eligiblity": "eligibility",
    "eligibilty": "eligibility", "ineligble": "ineligible",
    "goverment": "government", "govt": "government",
    "scholorship": "scholarship", "scholership": "scholarship",
    "recieve": "receive", "recieved": "received",
    "seperate": "separate", "occured": "occurred",
    "adress": "address", "notificaton": "notification",
    "notifcation": "notification", "applcation": "application",
    "applicaton": "application", "applicants": "applicants",
    "documnet": "document", "documnets": "documents",
    "certficate": "certificate", "certifcate": "certificate",
    "mandtory": "mandatory", "manditory": "mandatory",
    "requird": "required", "requiremnt": "requirement",
    "ammount": "amount", "amout": "amount", "deadlne": "deadline",
    "transfered": "transferred", "submitt": "submit",
    "submited": "submitted", "aadhar": "aadhaar",
    "studnets": "students", "studnet": "student",
    "institue": "institute", "univeristy": "university",
    "departement": "department", "ministery": "ministry",
    "verfication": "verification", "verifcation": "verification",
    "incom": "income", "benificiary": "beneficiary",
    "benefeciaries": "beneficiaries", "instalment": "installment",
    "instalments": "installments", "accomodation": "accommodation",
    "availible": "available", "neccessary": "necessary",
    "existant": "existent", "withing": "within",
    "applicaton": "application", "registraton": "registration",
    "candidiate": "candidate", "candiate": "candidate",
    "provisonal": "provisional", "finaly": "finally",
    "immediatly": "immediately", "seperately": "separately",
    "enviroment": "environment", "knowlege": "knowledge",
    "libary": "library", "maintainance": "maintenance",
    "occassion": "occasion", "posession": "possession",
    "publically": "publicly", "refering": "referring",
    "rember": "remember", "succesful": "successful",
    "tommorrow": "tomorrow", "untill": "until",
    "writen": "written", "yesterdy": "yesterday",
    # Hindi common misspellings
    "छात्रवृति": "छात्रवृत्ति", "आवेद्न": "आवेदन",
    "उततीर्ण": "उत्तीर्ण", "परिवारिक": "पारिवारिक",
    "आधर": "आधार", "च्यन": "चयन", "सरकरी": "सरकारी",
    "विद्यलय": "विद्यालय", "परिक्षा": "परीक्षा",
    "अधिकारि": "अधिकारी", "जानकारी": "जानकारी",
    # Bengali common misspellings
    "ব্রিত্তি": "বৃত্তি", "আবেদ্ন": "আবেদন", "উতীর্ণ": "উত্তীর্ণ",
    "পরিবারিক": "পারিবারিক", "আধর": "আধার",
    "নির্বচিত": "নির্বাচিত", "ফরম": "ফর্ম",
    "সরকারি": "সরকারি", "বিদ্যালয়": "বিদ্যালয়",
    # Assamese common misspellings
    "ব্রিত্তি": "বৃত্তি", "উতীৰ্ণ": "উত্তীৰ্ণ",
    "পৰিবাৰিক": "পাৰিবাৰিক", "আধৰ": "আধাৰ",
    "নিবাচিত": "নিৰ্বাচিত", "চৰকাৰি": "চৰকাৰি",
    # Telugu common misspellings (unambiguous only)
    "విద్యార్ధి": "విద్యార్థి", "విద్యార్ధులు": "విద్యార్థులు",
    "విద్యార్ధిని": "విద్యార్థిని", "విద్యార్ధుల": "విద్యార్థుల", "స్కాలర్షిప్": "స్కాలర్‌షిప్",
    "దరఖాస్తుదారులు": "దరఖాస్తుదారులు",
    "అర్హతగల": "అర్హత గల",
}
# Remove identity entries (kept above only as documentation guard).
MISSPELLINGS = {k: v for k, v in MISSPELLINGS.items() if k != v}

# Real-word confusable pairs: swapping one for the other is ambiguous
# (could be a correction or a meaning change) -> Groq / human review.
CONFUSABLE_PAIRS = [
    ("principal", "principle"), ("affect", "effect"),
    ("accept", "except"), ("advice", "advise"),
    ("complement", "compliment"), ("stationary", "stationery"),
    ("their", "there"), ("your", "you're"), ("its", "it's"),
    ("lose", "loose"), ("then", "than"), ("form", "from"),
]
_CONFUSABLE = {}
for _a, _b in CONFUSABLE_PAIRS:
    _CONFUSABLE[_a] = _b
    _CONFUSABLE[_b] = _a

_ALT = "|".join(sorted((re.escape(k) for k in MISSPELLINGS),
                       key=len, reverse=True))
_PATTERN = re.compile(r"(?<!" + WORD_CHAR + r")(?<![0-9_])(" + _ALT +
                      r")(?!" + WORD_CHAR + r")(?![0-9_])",
                      re.IGNORECASE | re.UNICODE)


def _match_case(original: str, replacement: str) -> str:
    if original.isupper() and len(original) > 1:
        return replacement.upper()
    if original[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def normalize_spelling(text: str) -> str:
    """Replace known misspellings (whole word, case-preserving)."""
    text = unicodedata.normalize("NFC", text or "")
    return _PATTERN.sub(
        lambda m: _match_case(m.group(1),
                              MISSPELLINGS[m.group(1).lower()]), text)


def known_spelling_fixes(original: str, proposed: str):
    """Return [(misspelling, correction)] if every difference between
    the two texts is a known-misspelling fix, else None."""
    if normalize_spelling(original) != unicodedata.normalize(
            "NFC", proposed or ""):
        return None
    fixes = [(m.group(1), MISSPELLINGS[m.group(1).lower()])
             for m in _PATTERN.finditer(
                 unicodedata.normalize("NFC", original or ""))]
    return fixes


def confusable_swap(original: str, proposed: str):
    """Return (a, b) if the change swaps a confusable pair, else None."""
    from utils.text_utils import tokens
    before = [t.lower() for t in tokens(original)]
    after = [t.lower() for t in tokens(proposed)]
    if len(before) != len(after):
        return None
    swaps = [(a, b) for a, b in zip(before, after) if a != b]
    if swaps and all(_CONFUSABLE.get(a) == b for a, b in swaps):
        return swaps[0]
    return None
