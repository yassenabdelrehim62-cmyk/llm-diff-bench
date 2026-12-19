import pytest

from arabic_normalize import normalize_arabic


def test_removes_diacritics():
    assert normalize_arabic("مُحَمَّدٌ") == "محمد"


def test_removes_superscript_alef_and_quranic_marks():
    assert normalize_arabic("\u0647\u0670\u0630\u064E\u0627") == "هذا"            # superscript alef
    # maddah above (U+0653) and small high rounded zero (U+06DF)
    assert normalize_arabic("\u0642\u064E\u0627\u0644\u064F\u0648\u0653\u0627\u06DF") == "قالوا"
    # end-of-ayah sign U+06DD is inside U+06D6-U+06ED, so it goes too
    assert normalize_arabic("\u0627\u0644\u0631\u062D\u064A\u0645 \u06DD") == "الرحيم"


def test_removes_tatweel():
    assert normalize_arabic("مـــصـــر") == "مصر"


def test_alef_forms():
    assert normalize_arabic("أحمد إبراهيم آمال ٱلله") == "احمد ابراهيم امال الله"


def test_alef_maqsura():
    assert normalize_arabic("مستشفى على") == "مستشفي علي"


def test_ta_marbuta_off_by_default():
    assert normalize_arabic("مدرسة") == "مدرسة"


def test_ta_marbuta_on():
    assert normalize_arabic("مدرسة جميلة", ta_marbuta=True) == "مدرسه جميله"


def test_ta_marbuta_is_keyword_only():
    with pytest.raises(TypeError):
        normalize_arabic("مدرسة", True)


def test_arabic_indic_digits():
    assert normalize_arabic("٢٠٢٦") == "2026"


def test_extended_arabic_indic_digits():
    assert normalize_arabic("۱۲۳۴۵۶۷۸۹۰") == "1234567890"


def test_lam_alef_ligature_then_alef_normalized():
    # ﻷ -> لأ (step 1) -> لا (step 4)
    assert normalize_arabic("\uFEF7") == "لا"
    assert normalize_arabic("\uFEFB") == "لا"


def test_presentation_form_letters():
    # isolated/final/initial/medial forms of ب م ر
    assert normalize_arabic("\uFE8F\uFEE3\uFEAE") == "بمر"


def test_nfkc_not_applied_outside_presentation_forms():
    # full-width Latin and the "fi" ligature must survive untouched
    assert normalize_arabic("ＡＢ ﬁ") == "ＡＢ ﬁ"
    # superscript two is NFKC-decomposable too, but is not Arabic
    assert normalize_arabic("x²") == "x²"


def test_whitespace_collapsed_and_stripped():
    assert normalize_arabic("  مرحبا\t\n  بك\u00a0\u2003يا صديقي  ") == "مرحبا بك يا صديقي"


def test_hamza_carriers_untouched():
    assert normalize_arabic("مؤمن سائل سماء") == "مؤمن سائل سماء"


def test_mixed_text_untouched():
    assert normalize_arabic("Hello, العَالَم! 😀 3ayez") == "Hello, العالم! 😀 3ayez"


def test_empty_string():
    assert normalize_arabic("") == ""
    assert normalize_arabic("   ") == ""


@pytest.mark.parametrize("bad", [None, 123, b"\xd9\x85", ["نص"]])
def test_type_error(bad):
    with pytest.raises(TypeError):
        normalize_arabic(bad)
