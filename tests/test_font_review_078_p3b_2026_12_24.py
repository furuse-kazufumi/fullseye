"""_clean_text: the breaks, the strip of invisible direction marks and its right-to-left guard, line by line
(review 078, R123_FONT-4)."""
import pytest

import annotate as A


@pytest.mark.parametrize("ch", ["\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029", "\r"])
def test_every_paragraph_and_line_separator_is_a_new_line(ch):
    assert A._clean_text("ab%scd" % ch) == "ab\ncd"


@pytest.mark.parametrize("mark", ["\u200e", "\u202a", "\u202c", "\u202d", "\u2066", "\u2068", "\u2069"])
def test_invisible_marks_are_stripped_from_a_left_to_right_line(mark):
    assert A._clean_text("ab%scd" % mark) == "abcd"


@pytest.mark.parametrize("line", ["ab\u202ecd\u202c",          # RLO
                                  "ab\u202bcd\u202c",          # RLE
                                  "ab\u2067cd\u2069",          # RLI
                                  "ab\u200fcd\u200e",          # RLM
                                  "ab\u061ccd\u200e",          # ALM
                                  "\u05d0\u05d1\u200e12",      # Hebrew letters
                                  "\u0627\u0644\u200e12"])     # Arabic letters
def test_a_line_with_right_to_left_text_or_marks_is_left_alone(line):
    assert A._clean_text(line) == line


def test_each_line_is_judged_on_its_own():
    assert A._clean_text("ab\u200ecd\n\u05d0\u200e1\nef\u2068g\u2069") == "abcd\n\u05d0\u200e1\nefg"
