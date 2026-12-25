"""lens_file_drawing hands back its system and refuses a title that is not a text (review 078, R120_LENSDRAW-10)."""
import os

import pytest

import lensfile as LF
import lensfiledraw as L

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "lensfile")


def test_the_result_carries_the_system_it_was_drawn_from():
    path = os.path.join(DATA, "triplet_const.zmx")
    r = L.lens_file_drawing(path)
    want = LF.lens_file_system(LF.lens_file_read(path))
    assert r["system"]["surfaces"] == want["surfaces"]


@pytest.mark.parametrize("title", [5, 1.5, ["a"], b"x"])
def test_a_title_that_is_not_a_text_is_refused(title):
    with pytest.raises(ValueError, match="title"):
        L.lens_file_drawing(os.path.join(DATA, "triplet_const.zmx"), title=title)
