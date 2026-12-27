"""A bead whose edge is hidden (border of the image, unreadable pixels) has no measured width and must not pass on it."""
import numpy as np
import pytest

from final_genuine import apply_bead_inspection_model, create_bead_inspection_model


def _photo(top, bottom, rows=80):
    """A bright bead on dark ground, rows top..bottom, columns 20..139."""
    y, x = np.ogrid[:rows, :160]
    return np.where((y >= top) & (y <= bottom) & (x >= 20) & (x <= 139), 0.88, 0.12)


def _inspect(im, row, **options):
    model = create_bead_inspection_model([[row, 20], [row, 139]], width=6, tol=0.3)
    return apply_bead_inspection_model(model, im, thresh=0.5, **options)


TURN = {"top": lambda a, r: (a, r), "bottom": lambda a, r: (a[::-1], a.shape[0] - 1 - r)}


@pytest.mark.parametrize("side", TURN)
def test_a_double_width_bead_cut_to_the_right_width_is_not_ok(side):
    im, row = TURN[side](_photo(6, 17)[12:], 2.5)              # 6 of the 12 pixels are in view
    r = _inspect(im, row, width_tol=0.75)
    assert r["verdict"] == "unsure" and not r["ok"] and len(r["unsure"]) == 120 == r["num_unmeasured"]
    assert any("width cannot be measured at 120 of 120" in n for n in r["notes"])


@pytest.mark.parametrize("side", TURN)
def test_what_is_in_view_and_too_wide_already_is_wide(side):
    im, row = TURN[side](_photo(6, 25)[12:], 2.5)              # 14 of the 20 pixels are in view
    r = _inspect(im, row, width_tol=0.75)
    assert r["verdict"] == "defect" and {d["type"] for d in r["defects"]} == {"wide"}


def test_a_good_bead_partly_out_of_view_is_not_called_narrow():
    r = _inspect(_photo(6, 11)[8:], 0.5, width_tol=0.75)
    assert r["verdict"] == "unsure" and not r["defects"]


def test_unreadable_pixels_beside_the_bead_hide_its_width():
    im = _photo(32, 43)
    im[:35] = np.nan
    r = _inspect(im, 38.0, width_tol=0.75)
    assert r["verdict"] in ("unsure", "defect")
    im = _photo(35, 46)
    im[41:] = np.inf                                           # 6 of 12 rows readable
    assert _inspect(im, 37.5, width_tol=0.75)["verdict"] == "unsure"


@pytest.mark.parametrize("options", [{}, {"width_tol": 0.75}])
def test_unreadable_pixels_on_the_path_are_unsure(options):
    im = _photo(35, 40)
    im[30:46, 60:70] = np.nan
    r = _inspect(im, 37.5, **options)
    assert r["verdict"] == "unsure" and r["num_unmeasured"] >= 10
    assert any("unreadable" in n for n in r["notes"])


def test_beads_in_full_view_pass_as_before():
    for im, row in ((_photo(35, 40), 37.5), (_photo(1, 6), 3.5), (_photo(35, 40, rows=42), 37.5)):
        r = _inspect(im, row, width_tol=0.75)                  # one row of ground is enough to see the edge
        assert r["ok"] and r["num_unmeasured"] == 0 and r["notes"] == []
    assert _inspect(_photo(35, 46), 40.5, width_tol=0.75)["num_defects"] == 120
    assert _inspect(_photo(0, 5), 2.5)["ok"]                   # the width is not asked for (and the notes say so)
