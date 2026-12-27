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
from clockkit import limit

PIL = pytest.importorskip("PIL")
from PIL import ImageFont  # noqa: E402

def _mpl_font(name):
    try:
        import matplotlib
        return os.path.join(matplotlib.get_data_path(), "fonts", "ttf", name)
    except Exception:
        return name


# 日本語を持たない書体(matplotlib に同梱の物を先に。Windows・macOS・Debian の置き場所も見る)
_LATIN_ONLY = (_mpl_font("DejaVuSans.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
               os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf"),
               "/System/Library/Fonts/Supplemental/Arial.ttf")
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
    # 代わりのフォントは字の箱の高さが違うことがある(Windows で 37 px)ので、絵には余裕を持たせる。
    img = np.zeros((80, 300, 3))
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


def _fonts_with_private_use_glyphs():
    """私用領域(U+E000・U+F8FF)に字形を持つ書体。前の判定はこれらで「全部描ける」と答えていた。"""
    import glob
    out = []
    win = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    pats = ("/usr/share/fonts/**/*.ttf", "/usr/share/fonts/**/*.otf", os.path.join(win, "*.ttf"),
            os.path.join(win, "*.otf"))
    for pat in pats:
        for p in sorted(glob.glob(pat, recursive=True)):
            try:
                f = ImageFont.truetype(p, 24)
            except OSError:
                continue
            try:                                            # 一部の書体は私用領域を描く所で OSError を出す
                a = annotate._mask_signature(f.getmask("\ue000"))
                b = annotate._mask_signature(f.getmask("\uf8ff"))
            except (OSError, ValueError):
                continue
            if a != b:
                cps = annotate._cmap_codepoints(p, 0)
                if cps is not None and 0x65E5 not in cps:
                    out.append(p)
    return out[:3]


def test_a_font_with_private_use_glyphs_is_not_taken_as_covering_cjk():
    fonts = _fonts_with_private_use_glyphs()
    if not fonts:
        pytest.skip("no font with private-use glyphs and without CJK installed")
    assert fonts
    for p in fonts:
        f = ImageFont.truetype(p, 24)
        assert set(annotate._missing_glyphs(f, "日本렌즈镜")) == set("日本렌즈镜"), p


def test_glyph_coverage_comes_from_the_cmap_table():
    lat = _latin_font()
    cps = annotate._cmap_codepoints(lat, 0)
    assert cps is not None and ord("A") in cps and 0x65E5 not in cps
    f = ImageFont.truetype(lat, 20)
    assert annotate._missing_glyphs(f, "A日") == ("日",)
    assert annotate._cmap_codepoints("/no/such/font.ttf", 0) is None


def test_mixed_scripts_take_a_font_that_has_all_of_them_or_raise(latin_first, monkeypatch):
    lat, cjk = latin_first
    text = "Hxg 断面図 光学 렌즈 镜头 Hxg"
    f = annotate._font_for_text(16, text)
    if annotate._missing_glyphs(f, text):
        with pytest.raises(ValueError, match="no glyph"):
            annotate.measure_text(text, font_size=16)
    else:
        assert not annotate._missing_glyphs(ImageFont.truetype(f.path, 16, index=getattr(f, "index", 0)), text)


def test_one_complex_script_letter_among_others_is_not_refused():
    # PC-066 F1(1.3.1 からの退行): 範囲の中の字が 1 つあるだけの文字列は、組版が無くても 1.3.1 と同じに描ける
    # ("\ufdfc 100" はリヤル記号が類 AL なので行が右から左になり、見た目は "100 \ufdfc"。今は断る側)
    for s in ("100 \u0e3f", "Size \u0e01", "\u0e3f\u0e3f 5", "A\u05d0B", "x \ufefb y"):
        assert annotate._needs_shaping(s) is False, s
    # 範囲の中の字が続く所は、並べ替え・連結・印の位置決めが要るので断る
    for s in ("\u0e01\u0e34", "\u0645\u0631\u062d\u0628\u0627", "ab \u05e9\u05dc\u05d5\u05dd", "\ufefb\ufefc"):
        assert annotate._needs_shaping(s) is True, s


def _font_with_cmap(tmp_path, sub, pid=3, eid=10):
    import struct
    cmap = struct.pack(">HHHHI", 0, 1, pid, eid, 12) + sub
    head = struct.pack(">IHHHH", 0x00010000, 1, 16, 0, 0) + struct.pack(">4sIII", b"cmap", 0, 28, len(cmap))
    p = tmp_path / "crafted.ttf"
    p.write_bytes(head + cmap)
    return str(p)


def test_a_huge_cmap_group_is_not_expanded(tmp_path):
    # PC-066 F2: 形式 12 の群 1 つ(0x20..0xFFFFFFFF)で戻らなかった。今は問われた字だけを調べる
    import struct
    import time
    annotate._cmap_codepoints.cache_clear()
    sub = struct.pack(">HHIII", 12, 0, 16 + 12, 0, 1) + struct.pack(">III", 0x20, 0xFFFFFFFF, 3)
    p = _font_with_cmap(tmp_path, sub)
    t0 = time.perf_counter()
    cov = annotate._cmap_codepoints(p, 0)
    assert cov is not None
    assert ord("A") in cov and 0x10FFFF in cov and 0x1F not in cov and 0x110000 not in cov
    assert time.perf_counter() - t0 < limit(1.0)


def test_a_format_4_table_with_many_wide_segments_is_fast(tmp_path):
    import struct
    import time
    annotate._cmap_codepoints.cache_clear()
    seg = 2000
    ends = [0xFFFF] * (seg - 1) + [0xFFFF]
    starts = [0] * seg
    body = (struct.pack(">%dH" % seg, *ends) + b"\0\0" + struct.pack(">%dH" % seg, *starts)
            + struct.pack(">%dh" % seg, *([1] * seg)) + struct.pack(">%dH" % seg, *([0] * seg)))
    sub = struct.pack(">HHHHHHH", 4, 14 + len(body), 0, 2 * seg, 0, 0, 0) + body
    p = _font_with_cmap(tmp_path, sub)
    t0 = time.perf_counter()
    cov = annotate._cmap_codepoints(p, 0)
    assert cov is not None and ord("A") in cov
    assert time.perf_counter() - t0 < limit(1.0)


def test_the_error_names_which_font_has_which_characters(latin_first):
    # PC-066 F3: どのフォントにも全部は無い時、どの字がどのフォントにあるかと「分けて描く」を文面に入れる
    lat, cjk = latin_first
    lacks = next((c for c in "\u2300\u2316\u2a00\u2318\u2325" if ord(c) not in annotate._cmap_codepoints(cjk, 0)
                  and ord(c) in annotate._cmap_codepoints(lat, 0)), None)
    if lacks is None:
        pytest.skip("no symbol that the Latin font has and the CJK font lacks")
    with pytest.raises(ValueError) as ei:
        annotate.measure_text("日本語 %s12" % lacks, font_size=20)
    msg = str(ei.value)
    assert "separate items" in msg and os.path.basename(cjk) in msg and os.path.basename(lat) in msg


def test_digit_runs_and_lone_rtl_letters_follow_the_bidi_rules():
    # PC-068 FONT-2: 数字の並びは整形も並べ替えも要らない(1.3.1 で描けた)
    # ("a\u05be\u05c0b" は右から左の句読点 2 つが入れ替わって見えるので、今は断る側)
    for s in ("\u0661\u0662\u0663 mm", "\u06f1\u06f2\u06f3", "\u0e51\u0e52\u0e53", "\u0967\u0968\u0969"):
        assert annotate._needs_shaping(s) is False, s
    # PC-068 FONT-3: 右から左の字が 2 つ以上ある行は、間に空白・記号・数字があっても並べ替えが要る
    for s in ("\u05d0 \u05d1 \u05d2", "\u0628 \u062c", "\u05d0-\u05d1", "\u05d0 1 \u05d1", "\u0665 \u0645"):
        assert annotate._needs_shaping(s) is True, s
