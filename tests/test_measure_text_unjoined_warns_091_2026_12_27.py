"""R087, 11 findings, item 08: text that needs shaping, drawn without libraqm from a font that has the letters, warns.

1.3.5 refuses when another font had to be found for the letters. When the given (or first) font holds them, the op keeps
drawing as 1.3.3 did, letter by letter: Arabic is not joined, and its measured width is about 45 % too wide. That case
was silent; it now says so with a RuntimeWarning. Nothing that ran is refused.
"""
import warnings

import pytest

import annotate as A

ARABIC = "\u0646\u062a\u064a\u062c\u0629 \u0627\u0644\u0641\u062d\u0635"


@pytest.fixture
def basic_layout_with_every_glyph(monkeypatch):
    monkeypatch.setattr(A, "_layout_is_basic", lambda font: True)
    monkeypatch.setattr(A, "_first_font_has", lambda text, font_path=None: True)
    monkeypatch.setattr(A, "_missing_glyphs", lambda font, text: [])


def test_arabic_from_a_font_that_has_it_warns_and_is_not_refused(basic_layout_with_every_glyph):
    with pytest.warns(RuntimeWarning, match="not joined or reordered"):
        A._require_glyphs(object(), ARABIC, "made-up.ttf")


@pytest.mark.parametrize("text", ["inspection result", "\u691c\u67fb\u7d50\u679c"])
def test_text_that_needs_no_shaping_stays_silent(basic_layout_with_every_glyph, text):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        A._require_glyphs(object(), text, "made-up.ttf")


def test_another_font_for_the_letters_is_still_refused(monkeypatch):
    monkeypatch.setattr(A, "_layout_is_basic", lambda font: True)
    monkeypatch.setattr(A, "_first_font_has", lambda text, font_path=None: False)
    monkeypatch.setattr(A, "_missing_glyphs", lambda font, text: [])
    with pytest.raises(ValueError, match="needs complex shaping"):
        A._require_glyphs(object(), ARABIC, None)
