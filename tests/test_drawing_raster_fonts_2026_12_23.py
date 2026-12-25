"""optdraw.drawing_raster の文字のフォント: 既定の字に無い文字は字が揃ったフォントで描く(2026-12-23)。

★なぜ: drawing_raster は DejaVu Sans Mono だけで文字を描いていたので、題名などに日本語・中国語・韓国語・
ヒンディー語を渡すと、警告だけで豆腐の図が出ていた(DXF は ASCII 外の字を断る)。英字・記号だけの図は
今と同じフォント・同じ画素のまま、字の無い文字だけを別のフォントで描く。どのフォントにも揃わない文字と組版の要る
文字(ヒンディー語・ヘブライ語・タイ語など)は、1.3.3 と同じく既定の字で描き、無い字は matplotlib が警告する。

フォントの選び方(_raster_font_for)は matplotlib 無しで試す。matplotlib で実際に描く試験は、それが
入っている環境だけで走る。
"""
import os
import warnings

import numpy as np
import pytest

import annotate
import optdraw as OD
import raytrace as RT

ImageFont = pytest.importorskip("PIL.ImageFont")

_DEBIAN_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def _mono():
    """drawing_raster が既定に使う DejaVu Sans Mono のファイル(matplotlib に同梱の物、無ければ Debian の物)。"""
    try:
        from matplotlib import font_manager
        return font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans Mono"),
                                     fallback_to_default=False)
    except (ImportError, ValueError):
        pass
    if not os.path.exists(_DEBIAN_MONO):
        pytest.skip("DejaVu Sans Mono not found (no matplotlib, not at the Debian path)")
    return _DEBIAN_MONO


def _cjk_font():
    for p in annotate.FONT_CANDIDATES + annotate.FONT_FALLBACKS:
        try:
            f = ImageFont.truetype(p, 20)
        except OSError:
            continue
        if not annotate._missing_glyphs(f, "日本語"):
            return p
    pytest.skip("no CJK font installed")


def test_ascii_text_keeps_the_default_font():
    assert OD._raster_font_for("LENS ELEMENT 1", _mono()) is None
    assert OD._raster_font_for("R 22.014  ±0.050", _mono()) is None


def test_symbols_the_default_font_has_keep_it():
    assert OD._raster_font_for("⌀12.0  ±0.05  10°  μm", _mono()) is None


def test_cjk_text_gets_a_font_that_has_every_glyph():
    cjk = _cjk_font()
    path = OD._raster_font_for("クック三枚玉 前群", _mono())
    assert path is not None and path != _mono()
    f = ImageFont.truetype(path, 20)
    assert not annotate._missing_glyphs(f, "クック三枚玉 前群")
    assert cjk is not None


def test_text_no_font_has_keeps_the_default_font(monkeypatch):
    monkeypatch.setattr(annotate, "FONT_CANDIDATES", (_mono(),))
    monkeypatch.setattr(annotate, "FONT_FALLBACKS", ())
    assert OD._raster_font_for("日本語の題名", _mono()) is None       # 1.3.3 と同じ: 描いて matplotlib が警告する


def test_text_that_needs_shaping_keeps_the_default_font():
    assert OD._raster_font_for("व्यास", _mono()) is None
    assert OD._raster_font_for("ä", _mono()) is None


def test_ascii_drawing_is_the_same_bytes_as_with_the_default_font_only(monkeypatch):
    pytest.importorskip("matplotlib")
    d = OD.lens_section_drawing(RT.example_system("singlet"))
    new = OD.drawing_raster(d, dpi=60)
    monkeypatch.setattr(OD, "_raster_font_for", lambda text, default_path: None)
    old = OD.drawing_raster(d, dpi=60)
    assert new.dtype == np.uint8 and np.array_equal(new, old)


def test_a_japanese_title_is_drawn_without_missing_glyphs():
    pytest.importorskip("matplotlib")
    _cjk_font()
    d = OD.lens_section_drawing(RT.example_system("singlet"), title="単レンズの断面図")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        img = OD.drawing_raster(d, dpi=60)
    missing = [str(w.message) for w in caught if "missing from" in str(w.message).lower()]
    assert not missing, missing
    assert img.ndim == 3 and img.shape[2] == 3


@pytest.mark.parametrize("title", ["\u0939\u093f\u0928\u094d\u0926\u0940", "\u05e9\u05dc\u05d5\u05dd",
                                   "\u0e17\u0e35\u0e48\u0e19\u0e35\u0e48"], ids=["hindi", "hebrew", "thai"])
def test_a_title_that_needs_shaping_is_drawn_as_in_1_3_3(title, monkeypatch):
    """1.3.3 はこれらの題名を既定の字で描き、無い字は matplotlib が警告していた。断らない。"""
    pytest.importorskip("matplotlib")
    d = OD.lens_section_drawing(RT.example_system("singlet"), title=title)
    with pytest.warns(UserWarning, match="missing from"):
        img = OD.drawing_raster(d, dpi=60)
    monkeypatch.setattr(OD, "_raster_font_for", lambda text, default_path: None)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert np.array_equal(img, OD.drawing_raster(d, dpi=60))
        blank = OD.drawing_raster(OD.lens_section_drawing(RT.example_system("singlet"), title=" "), dpi=60)
    assert img.shape != blank.shape or not np.array_equal(img, blank)


_MIXED = "Hxg 断面図 光学 렌즈 镜头 Hxg"


def test_mixed_scripts_get_a_font_that_really_has_them_or_the_default():
    path = OD._raster_font_for(_MIXED, _mono())
    if path is None:
        return
    cps = annotate._cmap_codepoints(path, 0)
    assert cps is not None and all(ord(c) in cps for c in _MIXED if not c.isspace())


def _with_texts(d, texts):
    """図に文字を足す(寸法・注記・表題欄と同じ text の要素)。"""
    x0, y0, x1, y1 = d["frame"]
    ents = list(d["entities"])
    for k, (tag, s) in enumerate(texts):
        ents.append({"type": "text", "layer": "TEXT", "at": [x0 + 5.0, y0 + 5.0 + 8.0 * k], "text": s,
                     "height": 5.0, "align": "left", "angle": 0.0, "tag": tag})
    return dict(d, entities=ents)


def test_every_text_entity_goes_through_the_font_choice():
    pytest.importorskip("matplotlib")
    d = _with_texts(OD.lens_section_drawing(RT.example_system("singlet")),
                    [("dim:note", "直径 12.0"), ("titleblock:name", "单透镜"), ("note:1", "렌즈 1")])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            OD.drawing_raster(d, dpi=40)
        except ValueError as exc:
            assert "no installed font has every glyph" in str(exc)
            return
    missing = [str(w.message) for w in caught if "missing from" in str(w.message).lower()]
    assert not missing, missing


def test_a_mixed_text_entity_is_drawn_and_missing_glyphs_are_warned_about():
    pytest.importorskip("matplotlib")
    d = _with_texts(OD.lens_section_drawing(RT.example_system("singlet")), [("note:mixed", _MIXED)])
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        img = OD.drawing_raster(d, dpi=40)
    missing = [w for w in caught if "missing from" in str(w.message).lower()]
    assert img.ndim == 3 and bool(missing) == (OD._raster_font_for(_MIXED, _mono()) is None)


def test_one_thai_or_currency_sign_in_a_title_is_not_refused():
    # PC-066 F1: 1.3.1 で描けた "100 ฿" を組版の要る文字として断らない
    try:
        OD._raster_font_for("100 \u0e3f", _mono())
    except ValueError as exc:
        assert "complex shaping" not in str(exc)


def test_kanji_with_a_symbol_the_cjk_font_lacks_keeps_the_default_font(monkeypatch):
    mono, cjk = _mono(), _cjk_font()
    if cjk is None:
        pytest.skip("no CJK font installed")
    lacks = next((c for c in "\u2300\u2316\u2a00\u2318" if ord(c) not in annotate._cmap_codepoints(cjk, 0)
                  and ord(c) in annotate._cmap_codepoints(mono, 0)), None)
    if lacks is None:
        pytest.skip("no symbol that the monospaced font has and the CJK font lacks")
    monkeypatch.setattr(annotate, "FONT_CANDIDATES", (cjk,))
    monkeypatch.setattr(annotate, "FONT_FALLBACKS", ())
    assert OD._raster_font_for("単レンズ %s12" % lacks, mono) is None