"""Language detection, language switching and yes/no word lists.

Supported reply languages: bn-IN (Bengali), hi-IN (Hindi), en-IN (English).
Detection order: Sarvam STT language code -> client hint -> Unicode script of
the transcript -> previous conversation language -> English.
"""
from __future__ import annotations

import re
import unicodedata

SUPPORTED_LANGUAGES: tuple[str, ...] = ("bn-IN", "hi-IN", "en-IN")

_ALIASES = {
    "bn": "bn-IN", "bn-in": "bn-IN", "bengali": "bn-IN", "bangla": "bn-IN",
    "hi": "hi-IN", "hi-in": "hi-IN", "hindi": "hi-IN",
    "en": "en-IN", "en-in": "en-IN", "english": "en-IN",
}

# Unicode blocks for languages we detect but do not speak.
_OTHER_SCRIPTS = (
    ("ta-IN", 0x0B80, 0x0BFF),   # Tamil
    ("te-IN", 0x0C00, 0x0C7F),   # Telugu
    ("kn-IN", 0x0C80, 0x0CFF),   # Kannada
    ("ml-IN", 0x0D00, 0x0D7F),   # Malayalam
    ("gu-IN", 0x0A80, 0x0AFF),   # Gujarati
    ("pa-IN", 0x0A00, 0x0A7F),   # Gurmukhi
    ("or-IN", 0x0B00, 0x0B7F),   # Odia
)


def normalize_language_code(code: str | None) -> str | None:
    """'bn' / 'bn-IN' / 'Bengali' -> 'bn-IN'. Unknown codes are upper-cased."""
    if not code:
        return None
    raw = str(code).strip()
    if not raw or raw.lower() == "unknown":
        return None
    low = raw.lower().replace("_", "-")
    if low in _ALIASES:
        return _ALIASES[low]
    if len(low) == 2:
        return low + "-IN"
    if "-" in low:
        a, b = low.split("-", 1)
        return f"{a}-{b.upper()}"
    return raw


def _count_range(text: str, lo: int, hi: int) -> int:
    return sum(1 for ch in text if lo <= ord(ch) <= hi)


def detect_language_from_text(text: str | None) -> str | None:
    """Return a language code when the script is unambiguous, else None."""
    if not text:
        return None
    bn = _count_range(text, 0x0980, 0x09FF)
    hi = _count_range(text, 0x0900, 0x097F)
    latin = sum(1 for ch in text if ("a" <= ch.lower() <= "z"))
    if bn or hi:
        return "bn-IN" if bn >= hi else "hi-IN"
    for code, lo, hi_range in _OTHER_SCRIPTS:
        if _count_range(text, lo, hi_range) > 0:
            return code
    if latin > 0:
        return "en-IN"
    return None


def resolve_language(
    *,
    stt_language: str | None,
    text: str | None,
    hint: str | None,
    previous: str | None,
) -> tuple[str, str, bool]:
    """Decide the language of this turn.

    Returns (language_code, source, is_supported).
    """
    stt = normalize_language_code(stt_language)
    hint_n = normalize_language_code(hint)
    script = detect_language_from_text(text)

    if stt:
        if stt not in SUPPORTED_LANGUAGES:
            return stt, "stt", False
        # A clearly different script in the transcript wins (e.g. mixed audio).
        if script in SUPPORTED_LANGUAGES and script != stt and script != "en-IN":
            return script, "script", True
        return stt, "stt", True
    if hint_n:
        if hint_n not in SUPPORTED_LANGUAGES:
            return hint_n, "hint", False
        return hint_n, "hint", True
    if script:
        return script, "script", script in SUPPORTED_LANGUAGES
    if previous in SUPPORTED_LANGUAGES:
        return previous, "previous", True
    return "en-IN", "default", True


_SPACE_RE = re.compile(r"\s+")

_CONFIRM_SINGLE = {
    # Bengali
    "হ্যাঁ", "হ্যা", "হাঁ", "হুম", "আচ্ছা", "করো", "কর", "করেন", "একদম", "অবশ্যই",
    # Hindi
    "हाँ", "हां", "हूँ", "जी", "हो", "करो", "कर", "करें", "बिल्कुल", "ठीक",
    # English / romanised
    "yes", "yeah", "yep", "yup", "ok", "okay", "sure", "confirm", "confirmed",
    "haan", "han", "ha", "ji", "karo", "kardo", "karo", "theek", "thik", "bilkul",
}
_CONFIRM_PHRASES = {
    "ঠিক আছে", "করে দাও", "সংরক্ষণ করো", "হ্যাঁ করো", "জি হ্যাঁ", "ঠিক है", "করে দেবে",
    "जी हाँ", "जी हां", "ठीक है", "कर दो", "सेव कर दो", "हाँ करो", "हां करो",
    "yes please", "go ahead", "do it", "save it", "ok do it", "theek hai", "thik hai",
}
_CANCEL_SINGLE = {
    # Bengali
    "না", "না:", "বাতিল", "থাক", "থাকনা", "নাহ", "নাৎ",
    # Hindi
    "नहीं", "नही", "मत", "रद्द", "कैंसिल", "नका",
    # English / romanised
    "no", "nope", "cancel", "stop", "don't", "dont", "nahi", "nai", "na", "mat", "radd",
}
_CANCEL_PHRASES = {
    "না না", "বাতিল করো", "বাতিল কর", "দরকার নেই", "থাক না", "করতে হবে না", "না করো",
    "रहने दो", "मत करो", "कैंसिल करो", "रद्द करो", "ज़रूरत नहीं", "जरूरत नहीं",
    "cancel it", "cancel please", "no thanks", "no thank you", "not now", "leave it",
    "rehne do", "mat karo", "cancel karo", "cancel kardo",
}


def _normalize_utterance(text: str) -> str:
    """Lowercase, drop punctuation/symbols, keep letters, digits and Indic vowel signs."""
    out: list[str] = []
    for ch in text.strip().lower():
        cat = unicodedata.category(ch)
        if cat[0] in ("P", "S") or cat == "Cf":
            out.append(" ")
        elif cat[0] in ("L", "M", "N") or ch.isspace():
            out.append(ch)
    return _SPACE_RE.sub(" ", "".join(out)).strip()


def _matches(text: str, singles: set[str], phrases: set[str]) -> bool:
    t = _normalize_utterance(text)
    if not t:
        return False
    if t in singles or t in phrases:
        return True
    first = t.split(" ", 1)[0]
    if first in singles:
        return True
    for phrase in phrases:
        if t.startswith(phrase + " "):
            return True
    return False


def is_confirm(text: str | None) -> bool:
    return bool(text) and _matches(text, _CONFIRM_SINGLE, _CONFIRM_PHRASES)  # type: ignore[arg-type]


def is_cancel(text: str | None) -> bool:
    return bool(text) and _matches(text, _CANCEL_SINGLE, _CANCEL_PHRASES)  # type: ignore[arg-type]
