"""文字を測る・描く時の区切りと向きの書式文字(独立レビューの FONT-1・-2・-3・-5)。"""
import numpy as np
import pytest

import annotate


@pytest.fixture
def basic(monkeypatch):
    # libraqm の無い機械と同じに(字形はあるものとする)
    monkeypatch.setattr(annotate, "_layout_is_basic", lambda font: True)
    monkeypatch.setattr(annotate, "_missing_glyphs", lambda font, text: [])


@pytest.mark.parametrize("text,lines", [("ab\r\ncd", ["ab", "cd"]), ("ab\rcd", ["ab", "cd"]),
                                        ("ab\u2029cd", ["ab", "cd"]), ("ab\u2028cd", ["ab", "cd"]),
                                        ("ab\x85cd", ["ab", "cd"]), ("a\r\n\r\nb", ["a", "", "b"])])
def test_every_line_break_is_a_line_break(basic, text, lines):
    # FONT-3: CR などの LF 以外の区切りが、行の中の字(箱)として測られ描かれた
    m = annotate.measure_text(text)
    assert m["lines"] == lines
    assert m["width"] == annotate.measure_text("ab")["width"] or lines[0] != "ab"


def test_a_direction_mark_before_crlf_is_taken(basic):
    # FONT-1: 'a\u200e\r\nb' を断っていた(1.3.1 は 2 行)
    assert annotate.measure_text("a\u200e\r\nb")["lines"] == ["a", "b"]


@pytest.mark.parametrize("text", ["a\u202ab\u202c", "a\u200eb", "a\u2066b\u2069", "a\u202db\u202c"])
def test_direction_controls_have_no_width_in_a_left_to_right_line(basic, text):
    # FONT-2: 受け取るようになった方向の制御文字が、幅のある箱として描かれた
    m = annotate.measure_text(text)
    assert m["lines"] == ["ab"]
    assert m["width"] == annotate.measure_text("ab")["width"]


def test_direction_controls_are_not_drawn(basic):
    img = np.zeros((40, 120, 3))
    a = annotate.text_box(img, "a\u202ab\u202c", (5, 5))
    b = annotate.text_box(img, "ab", (5, 5))
    assert np.array_equal(a, b)


def test_a_right_to_left_line_keeps_its_controls():
    assert annotate._clean_text("\u05d0\u200fb") == "\u05d0\u200fb"


def test_a_wrapped_label_is_judged_by_its_paragraph_direction(basic):
    # FONT-5: 右から左の字が 1 字ずつ混ざる左から右のラベルが、折り返す幅で断られたり描かれたりした
    text = "Point \u05d0, Point \u05d1, Point \u05d2"
    for w in range(20, 400, 3):
        m = annotate.measure_text(text, max_width=w, font_size=14, min_font_size=14)
        assert "".join(m["lines"]) == text
