"""Language detection by Unicode script ranges.

Assamese and Bengali share the Bengali script; they are distinguished by
characteristic letters (Assamese \u09f0, \u09f1) and function words.
Telugu is the U+0C00-U+0C7F block. Mixed-language documents report the
dominant script as the detected language plus every language with a
meaningful share via detected_languages().
"""
import re

_NAMES = {"en": "English", "hi": "Hindi (हिन्दी)",
          "bn": "Bengali (বাংলা)", "as": "Assamese (অসমীয়া)",
          "te": "Telugu (తెలుగు)"}

_ASSAMESE_WORDS = [
    "আৰু", "নহয়", "কৰা", "হ'ব", "বাবে", "পৰা", "হৈছে", "কৰিব",
    "ছাত্ৰ", "বিদ্যালয়", "চৰকাৰ", "আবেদন", "যোগ্য", "তাৰিখ",
]
_BENGALI_WORDS = [
    "এবং", "নয়", "করা", "জন্য", "থেকে", "হয়েছে", "করতে", "ছাত্র",
    "বিদ্যালয়", "সরকার", "আবেদন", "যোগ্য", "তারিখ", "হবে",
]


def language_name(code: str) -> str:
    return _NAMES.get(code, code)


def _script_counts(text: str) -> dict:
    return {
        "hi": sum(1 for ch in text if "\u0900" <= ch <= "\u097F"),
        "bn": sum(1 for ch in text if "\u0980" <= ch <= "\u09FF"),
        "te": sum(1 for ch in text if "\u0C00" <= ch <= "\u0C7F"),
        "en": sum(1 for ch in text if ch.isascii() and ch.isalpha()),
    }


def _bengali_or_assamese(text: str) -> str:
    score_as = 3 * sum(text.count(ch) for ch in ("ৰ", "ৱ"))
    score_as += sum(len(re.findall(re.escape(w), text))
                    for w in _ASSAMESE_WORDS)
    score_bn = sum(len(re.findall(re.escape(w), text))
                   for w in _BENGALI_WORDS)
    return "as" if score_as > score_bn else "bn"


def detect_language(text: str) -> str:
    """Dominant-script language code (en|hi|bn|as|te)."""
    if not text:
        return "en"
    counts = _script_counts(text)
    best = max(counts, key=counts.get)
    if counts[best] == 0:
        return "en"
    if best == "bn":
        return _bengali_or_assamese(text)
    return best


def detected_languages(text: str) -> list:
    """All languages with a meaningful share of the script characters,
    dominant first. A language qualifies with >= 3 script characters
    and >= 5% of all counted script characters, so a stray English
    word in a Telugu notice does not register, but a genuinely mixed
    Telugu+English document lists both."""
    if not text:
        return ["en"]
    counts = _script_counts(text)
    total = sum(counts.values())
    if total == 0:
        return ["en"]
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])
    result = []
    for code, count in ranked:
        if count >= 3 and count / total >= 0.05:
            result.append(_bengali_or_assamese(text)
                          if code == "bn" else code)
    return result or [detect_language(text)]
