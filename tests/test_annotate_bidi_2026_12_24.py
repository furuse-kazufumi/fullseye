"""文字の並び(R101_FONT-1〜3): 組版(libraqm)が無い時に断る行を、UAX#9 の見た目の順で決める。"""
import ctypes
import ctypes.util
import random
import unicodedata

import pytest

import annotate


def test_rtl_letter_with_digits_is_refused():
    # R101_FONT-1: 右から左の字と数字の行は、数字が字の左に回る("12 א")
    for s in ("\u05d0 12", "12 \u05d0", "\u05d0 3.5 mm", "\u0645 12"):
        assert annotate._needs_shaping(s) is True, s


def test_lone_rtl_letters_in_a_left_to_right_line_are_drawn():
    # R101_FONT-2: 見た目の順が論理の順と同じ行は断らない(行ごとに数える)
    for s in ("Point \u05d0, Point \u05d1", "a \u05d0 b \u05d1 c", "\u05d0\n\u05d1", "A\u05d0B", "a (\u05d0) b",
              "\u05d0", "x\u200dy \u05d0"):
        assert annotate._needs_shaping(s) is False, s


def test_rtl_punctuation_and_mirrored_brackets_are_refused():
    # 2 人目の指摘: 右から左の字の後の右から左の句読点("ה׳")。R101_FONT-3: ヘブライの句読点の組
    for s in ("\u05d4\u05f3", "a\u05be\u05c0b", "\u05d0.", "(\u05d0)", "\u05d0 (b)", "\ufdfc 100", "\u05d0\u05f4"):
        assert annotate._needs_shaping(s) is True, s


def test_direction_marks_and_explicit_formatting_are_refused():
    for s in ("a\u200fb", "\u202bab", "\u2067ab\u2069", "\u061c1", "\u05d0\u200eb"):
        assert annotate._needs_shaping(s) is True, s


def test_each_line_has_its_own_direction():
    # 1 行目は右から左、2 行目は左から右。2 行目だけなら描ける
    assert annotate._needs_shaping("\u05d0 12\nab 12") is True
    assert annotate._needs_shaping("\u05d0\nab 12") is False


def test_visual_order_of_known_lines():
    assert annotate._bidi_visual("\u05d0 12") == "12 \u05d0"
    assert annotate._bidi_visual("\ufdfc 100") == "100 \ufdfc"
    assert annotate._bidi_visual("a\u05be\u05c0b") == "a\u05c0\u05beb"
    assert annotate._bidi_visual("\u0661\u0662\u0663 mm") == "\u0661\u0662\u0663 mm"
    assert annotate._bidi_visual("(\u05d0)") is None     # 右から左の中の括弧は鏡写しに描く


def _fribidi():
    name = ctypes.util.find_library("fribidi")
    if not name:
        pytest.skip("libfribidi not found")
    return ctypes.CDLL(name)


def test_decisions_never_draw_a_line_that_fribidi_reorders():
    # 組版の実装(FriBidi)が並べ替える・鏡写しにする行を、断らずに描くことが無い(逆の向きの断りすぎは構わない)
    F = _fribidi()

    def fribidi_draws_as_is(s):
        n = len(s)
        arr = (ctypes.c_uint32 * n)(*map(ord, s))
        bt, br, lv = (ctypes.c_uint32 * n)(), (ctypes.c_uint32 * n)(), (ctypes.c_int8 * n)()
        F.fribidi_get_bidi_types(arr, n, bt)
        F.fribidi_get_bracket_types(arr, n, bt, br)
        pd = ctypes.c_uint32(0x40)       # FRIBIDI_PAR_ON: 行の向きは最初の強い字
        F.fribidi_get_par_embedding_levels_ex(bt, br, n, ctypes.byref(pd), lv)
        vmap = (ctypes.c_int * n)(*range(n))
        F.fribidi_reorder_line(0, bt, n, 0, pd, lv, None, vmap)
        if any(lv[i] % 2 and unicodedata.mirrored(s[i]) for i in range(n)):
            return False
        return annotate._bidi_strip_bn("".join(s[i] for i in vmap)) == annotate._bidi_strip_bn(s)

    pool = ("abcXY \t\u05d0\u05d1\u05d2\u05be\u05c0\u05f3\u0628\u062c\u0645\u0661\u0662\u064e"
            "0123+-.,:/%$#\u0e3f\u00b0()[]{}<>\u300c\u300d\u2329\u232a\u200d\u00ad\u200e\u200f!?&*\u0301\u00a0"
            "\ufdfc\u06f1")
    rng = random.Random(20261224)
    for _ in range(3000):
        s = "".join(rng.choice(pool) for _ in range(rng.randint(1, 14)))
        if not annotate._needs_shaping(s):
            assert fribidi_draws_as_is(s), repr(s)
