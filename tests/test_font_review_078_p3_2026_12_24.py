"""VT and FF break a line, as str.splitlines does (review 078, R123_FONT-3)."""
import pytest

import annotate as A


@pytest.mark.parametrize("ch", ["\x0b", "\x0c"])
def test_vt_and_ff_are_line_breaks(ch):
    text = "ab%scd" % ch
    assert A.measure_text(text)["lines"] == text.splitlines() == ["ab", "cd"]
    assert A._clean_text(text) == "ab\ncd"
