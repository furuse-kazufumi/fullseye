"""文字の並びの判定の直し(2026-12-24): 折り返した行・曲線に沿う文字の行ごとの判定、段落の区切り、括弧の表、
左から右だけの行の向きの印、回文。libfribidi が無くても走る。"""
import numpy as np
import pytest

import annotate


@pytest.fixture
def basic(monkeypatch):
    # libraqm の無い機械と同じに。字形は、最初のフォントには無く代わりのフォントにあるものとする(渡されたフォントか
    # 最初のフォントに字があれば、1.3.3 と同じく断らずに描く)
    monkeypatch.setattr(annotate, "_layout_is_basic", lambda font: True)
    monkeypatch.setattr(annotate, "_missing_glyphs", lambda font, text: [])
    monkeypatch.setattr(annotate, "_first_font_has", lambda text, font_path=None: False)


def test_a_wrapped_line_is_judged_on_its_own(basic, monkeypatch):
    # F-1: 折り返した行は行ごとに確かめる。行の向きは段落の向きのまま(UAX#9 P2 は段落ごと、FONT-5):
    # 左から右の段落 'ab א cd' の 2 行目 'א cd' は見た目も 'א cd' なので描く。右から左の段落の行は断る
    assert annotate._needs_shaping("ab \u05d0 cd") is False
    monkeypatch.setattr(annotate, "_wrap", lambda text, font, w: ["ab", "\u05d0 cd"])
    assert annotate.measure_text("ab \u05d0 cd", max_width=1000, font_size=14)["lines"] == ["ab", "\u05d0 cd"]
    monkeypatch.setattr(annotate, "_wrap", lambda text, font, w: ["\u05d0", "ab cd"])
    with pytest.raises(ValueError, match="complex shaping"):
        annotate.measure_text("\u05d0 ab cd", max_width=1000, font_size=14)


def test_text_along_a_path_is_judged_line_by_line(basic):
    # F-8: 改行を除いた 'abא cd' でなく、行ごとに('א cd' は右から左の行)
    img = np.zeros((120, 200, 3))
    path = [(10, 60), (190, 60)]
    with pytest.raises(ValueError, match="complex shaping"):
        annotate.annotate_text_path(img, "ab\n\u05d0 cd", path)


def test_other_paragraph_separators_stay_in_the_line():
    # F-2: 描画は \n でしか分けないので、CR・U+2029・NEL・FS をはさむ右から左の 2 字は 1 行
    for sep in ("\r", "\u2029", "\u0085", "\u001c"):
        assert annotate._needs_shaping("\u05d0" + sep + "\u05d1") is True, repr(sep)
    assert annotate._needs_shaping("a\rb") is False


def test_brackets_pair_by_the_unicode_table():
    # F-3: 表に無い Ps・Pe(縦書きの表示形)は組にならない。⦍⦎ は表のとおり ⦍⦐・⦏⦎ と組になる
    assert annotate._bidi_close("\ufe17") is None
    assert annotate._bidi_close("\u298d") == "\u2990" and annotate._bidi_close("\u298f") == "\u298e"
    assert annotate._bidi_close("\u2329") == "\u3009" and annotate._bidi_closing("\u232a") == "\u3009"
    for s in ("\ufe17x\u05e9\ufe18\u05ea", "q \u298d\u05e9\u298e \u05ea"):
        assert annotate._needs_shaping(s) is True, s


def test_marks_in_a_left_to_right_line_are_drawn():
    # F-4: 右から左の字の無い行の LRM・LRE・PDF などは見た目を変えない
    for s in ("File\u200e name", "2026-12-24\u200e", "a\u202ab\u202c", "x\u2066y\u2069"):
        assert annotate._needs_shaping(s) is False, s
    for s in ("a\u200fb", "\u05d0\u200eb", "abc\u202edef", "a\u200e\rb"):
        assert annotate._needs_shaping(s) is True, s


def test_a_right_to_left_palindrome_is_refused():
    # 見た目の文字列が論理の文字列と同じでも、並べ替えが起きる行は描かない
    for s in ("\u05d0 12 \u05d0", "\u05d0\u05d0", "\u05d0\u0301\u05d0"):
        assert annotate._needs_shaping(s) is True, s


def test_the_message_names_the_line(basic):
    with pytest.raises(ValueError, match="'\u05d0 cd'"):
        annotate.measure_text("ab\n\u05d0 cd", font_size=14)


def test_text_along_a_path_is_refused_even_with_libraqm(basic, monkeypatch):
    # 元から: libraqm があると断らず、字を 1 つずつ論理の順に置いていた。位置だけの layout は 1.3.3 と同じく断らない
    monkeypatch.setattr(annotate, "_layout_is_basic", lambda font: False)
    img = np.zeros((60, 320, 3))
    with pytest.raises(ValueError, match="one character at a time"):
        annotate.annotate_text_path(img, "\u05d0\u05d1", [(0, 30), (300, 30)])
    with pytest.raises(ValueError, match="one character at a time"):
        annotate.annotate_text_path(img, "\u0915\u093f", [(0, 30), (300, 30)])
    assert annotate.annotate_text_path_layout("ab", [(0, 0), (300, 0)])["chars"]
