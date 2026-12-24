from decimal import Decimal

from voice_engine.core.language import (
    detect_language_from_text,
    is_cancel,
    is_confirm,
    normalize_language_code,
    resolve_language,
)
from voice_engine.core.money import (
    format_money,
    format_number,
    format_qty,
    indian_group,
    money_str,
    parse_money,
    q2,
    qty_str,
    translate_digits,
)


def test_indian_grouping():
    assert indian_group("1234567") == "12,34,567"
    assert indian_group("100000") == "1,00,000"
    assert indian_group("999") == "999"
    assert indian_group("1000") == "1,000"


def test_money_is_rounded_half_up_to_paise():
    assert money_str("1.005") == "1.01"
    assert money_str("1.004") == "1.00"
    assert money_str(Decimal("500")) == "500.00"
    assert q2("0.1") + q2("0.2") == Decimal("0.30")
    assert parse_money("₹1,250.50") == Decimal("1250.50")
    assert parse_money("abc") is None


def test_qty_string_is_trimmed():
    assert qty_str("2.500") == "2.5"
    assert qty_str("2.000") == "2"
    assert qty_str("0") == "0"


def test_format_number_in_three_languages():
    assert format_number("1234567.89", "en-IN") == "12,34,567.89"
    assert format_number("1234567.89", "bn-IN") == "১২,৩৪,৫৬৭.৮৯"
    assert format_number("1234567.89", "hi-IN") == "१२,३४,५६७.८९"
    assert format_number("500.00", "bn-IN") == "৫০০"
    assert format_number("12.50", "hi-IN") == "१२.५"
    assert format_money("500", "bn-IN") == "৫০০ টাকা"
    assert format_money("500", "hi-IN") == "५०० रुपये"
    assert format_money("500", "en-IN") == "500 rupees"
    assert format_qty("12.500", "bn-IN") == "১২.৫"
    assert translate_digits("2026", "hi-IN") == "२०२६"


def test_language_detection_by_script():
    assert detect_language_from_text("রাহুলের কাছে কত বাকি?") == "bn-IN"
    assert detect_language_from_text("चीनी का स्टॉक कितना बचा है?") == "hi-IN"
    assert detect_language_from_text("Record 250 rupees for electricity.") == "en-IN"
    assert detect_language_from_text("சர்க்கரை ஸ்டாக் எவ்வளவு?") == "ta-IN"
    assert detect_language_from_text("500") is None
    assert detect_language_from_text("") is None


def test_language_normalisation():
    assert normalize_language_code("bn") == "bn-IN"
    assert normalize_language_code("HI-in") == "hi-IN"
    assert normalize_language_code("unknown") is None
    assert normalize_language_code("ta-IN") == "ta-IN"


def test_resolve_language_priority():
    # STT code wins when supported.
    assert resolve_language(stt_language="hi-IN", text="Rahul", hint=None, previous="bn-IN")[:3] == ("hi-IN", "stt", True)
    # Unsupported STT language is reported as unsupported.
    assert resolve_language(stt_language="ta-IN", text="x", hint=None, previous="en-IN")[2] is False
    # A clearly Bengali transcript overrides an English STT label.
    assert resolve_language(stt_language="en-IN", text="রাহুলের কাছে কত বাকি?", hint=None, previous="en-IN")[:3] == ("bn-IN", "script", True)
    # Text input: script decides; numbers-only falls back to the previous language.
    assert resolve_language(stt_language=None, text="चीनी का स्टॉक?", hint=None, previous="bn-IN")[:3] == ("hi-IN", "script", True)
    assert resolve_language(stt_language=None, text="500", hint=None, previous="hi-IN")[:3] == ("hi-IN", "previous", True)
    # Hint is used for romanised input.
    assert resolve_language(stt_language=None, text="chinit stock koto", hint="bn-IN", previous="en-IN")[:3] == ("bn-IN", "hint", True)
    # Nothing known -> English.
    assert resolve_language(stt_language=None, text="123", hint=None, previous=None)[:3] == ("en-IN", "default", True)


def test_confirmation_words_in_three_languages():
    for word in ["হ্যাঁ", "হ্যা", "ঠিক আছে", "হ্যাঁ, সংরক্ষণ করো", "हाँ", "जी हाँ", "ठीक है", "हाँ कर दो", "yes", "Yes please", "ok", "haan", "ji haan", "confirm"]:
        assert is_confirm(word), word
    for word in ["না", "না, বাতিল করো", "থাক", "नहीं", "रहने दो", "no", "No thanks", "cancel", "nahi", "mat karo"]:
        assert is_cancel(word), word
    # Words that must not be read as a decision.
    for word in ["না", "no", "नहीं"]:
        assert not is_confirm(word), word
    for word in ["হ্যাঁ", "yes", "हाँ"]:
        assert not is_cancel(word), word
    assert not is_confirm("আজকের বিক্রি কত?")
    assert not is_cancel("")
    assert not is_confirm(None)
