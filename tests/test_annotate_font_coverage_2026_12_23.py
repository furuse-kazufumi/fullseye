"""annotate のフォント選び: 最初のフォントに字が無い文字列だけ、字が揃った候補を探す(2026-12-23)。

★なぜ: これまでは FONT_CANDIDATES の最初に開けたフォント 1 つだけで描き、字が無ければ例外だった。
日本語のフォント(IPA・メイリオ)が先にある機械では、簡体字・韓国語・``≤ ≥ ⌀`` を含む文字列が、
それを描けるフォント(文泉驛・DejaVu など)が入っていても描けなかった。

もう一つ: libraqm の無い Pillow(BASIC の組版)ではデーヴァナーガリーなどの字の並びが崩れたまま
「成功」として描かれていた。豆腐と同じく描く前に止める。
"""
import os

import numpy as np
import pytest

import annotate

PIL = pytest.importorskip("PIL")
from PIL import ImageFont  # noqa: E402

_LATIN_ONLY = ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
               r"C:\Windows\Fonts\arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf")
_CJK = annotate.FONT_CANDIDATES + annotate.FONT_FALLBACKS


def _first(paths, probe):
    for p in paths:
        try:
            f = ImageFont.truetype(p, 20)
        except OSError:
            continue
        if not annotate._missing_glyphs(f, probe):
            return p
    return None


def _latin_font():
    for p in _LATIN_ONLY:
        if os.path.exists(p):
            f = ImageFont.truetype(p, 20)
            if annotate._missing_glyphs(f, "日本"):
                return p
    pytest.skip("no Latin-only font to stand in for a first font without CJK")


@pytest.fixture
def latin_first(monkeypatch):
    """最初のフォントを『CJK の無いフォント』にした機械を作る。"""
    lat = _latin_font()
    cjk = _first([p for p in _CJK if p != lat], "日本語")
    if cjk is None:
        pytest.skip("no CJK font installed")
    monkeypatch.setattr(annotate, "FONT_CANDIDATES", (lat,))
    monkeypatch.setattr(annotate, "FONT_FALLBACKS", (cjk,))
    annotate._font.cache_clear()
    annotate._font_for_text.cache_clear()
    yield lat, cjk
    annotate._font.cache_clear()
    annotate._font_for_text.cache_clear()


def test_text_the_first_font_lacks_is_drawn_with_a_fallback(latin_first):
    lat, cjk = latin_first
    img = np.zeros((40, 300, 3))
    out = annotate.text_box(img, "日本語ラベル", (2, 2), font_size=16)
    a = np.asarray(out["image"] if isinstance(out, dict) else out)
    assert a.shape == img.shape
    assert float(np.abs(a - img).sum()) > 0.0
    assert annotate._font_for_text(16, "日本語ラベル").path == cjk


def test_text_the_first_font_covers_keeps_the_first_font(latin_first):
    lat, _ = latin_first
    assert annotate._font_for_text(16, "Ra 0.8 um").path == lat
    m = annotate.measure_text("Ra 0.8 um", font_size=16)
    assert m["font"].path == lat


def test_explicit_font_path_is_not_replaced(latin_first):
    lat, _ = latin_first
    with pytest.raises(ValueError, match="no glyph"):
        annotate.measure_text("日本語", font_size=16, font_path=lat)


def test_no_font_has_the_glyphs_still_raises(latin_first, monkeypatch):
    monkeypatch.setattr(annotate, "FONT_FALLBACKS", ())
    annotate._font_for_text.cache_clear()
    with pytest.raises(ValueError, match="no glyph"):
        annotate.measure_text("日本語", font_size=16)


def test_complex_script_without_raqm_is_refused():
    lat = _latin_font()
    basic = ImageFont.truetype(lat, 20, layout_engine=ImageFont.Layout.BASIC)
    with pytest.raises(ValueError, match="complex shaping"):
        annotate._require_glyphs(basic, "व्यास")
    with pytest.raises(ValueError, match="complex shaping"):
        annotate._require_glyphs(basic, "שלום")


def test_single_letters_and_simple_scripts_are_not_refused():
    lat = _latin_font()
    basic = ImageFont.truetype(lat, 20, layout_engine=ImageFont.Layout.BASIC)
    annotate._require_glyphs(basic, "Größe ± 0.5 °")
    assert annotate._needs_shaping("क") is False
    assert annotate._needs_shaping("व्यास") is True
    assert annotate._needs_shaping("日本語 ≤ 1") is False


def test_the_shaping_error_says_how_to_get_shaping():
    lat = _latin_font()
    basic = ImageFont.truetype(lat, 20, layout_engine=ImageFont.Layout.BASIC)
    with pytest.raises(ValueError) as exc:
        annotate._require_glyphs(basic, "व्यास")
    msg = str(exc.value)
    assert "FriBiDi" in msg and "features.check('raqm')" in msg and "SVG" in msg
