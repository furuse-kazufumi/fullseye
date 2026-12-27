"""apply_bead_inspection_model reads the bead's cross-section along the path: short gaps, gaps between sparse path
points and a bead beside the path are found (R094 item 1; the answers changed, see CHANGELOG)."""
import numpy as np
import pytest

import final_genuine as F
from test_bead_inspection_notes_094_2026_12_27 import DENSE, LINE, _render

pytest.importorskip("scipy.ndimage")


@pytest.mark.parametrize("path", [DENSE, np.array(LINE)], ids=["every pixel", "two end points"])
@pytest.mark.parametrize("gap", [1, 2, 4, 12])
def test_every_gap_of_a_pixel_or_more_is_missing_whatever_the_path_spacing(path, gap):
    m = F.create_bead_inspection_model(path, width=6.0, tol=0.3)
    r = F.apply_bead_inspection_model(m, _render(6.0, gap=(80, 80 + gap)))
    cols = [d["column"] for d in r["defects"]]
    assert not r["ok"] and {d["type"] for d in r["defects"]} == {"missing"}
    assert min(cols) >= 99 and max(cols) <= 101 + gap and len(cols) == gap + 1


@pytest.mark.parametrize("path", [DENSE, np.array(LINE)], ids=["every pixel", "two end points"])
def test_a_good_bead_passes(path):
    r = F.apply_bead_inspection_model(F.create_bead_inspection_model(path, 6.0, 0.3), _render(6.0))
    assert r["ok"] and r["num_defects"] == 0


def test_a_bead_beside_the_path_is_an_offset_and_one_off_it_is_missing():
    m = F.create_bead_inspection_model(DENSE + [4.5, 0.0], 6.0, 0.3)     # the path 4.5 px below the centre, 1 px outside
    r = F.apply_bead_inspection_model(m, _render(6.0))
    assert {d["type"] for d in r["defects"]} == {"offset"}
    assert np.allclose([d["offset_px"] for d in r["defects"]], 4.5, atol=0.05)
    m = F.create_bead_inspection_model(DENSE + [2.0, 0.0], 6.0, 0.3)     # still inside the bead
    assert F.apply_bead_inspection_model(m, _render(6.0))["ok"]
    m = F.create_bead_inspection_model(DENSE + [7.0, 0.0], 6.0, 0.3)     # the bead entirely beside the path
    r = F.apply_bead_inspection_model(m, _render(6.0))
    assert {d["type"] for d in r["defects"]} == {"missing"} and r["num_defects"] == 161


def test_a_gap_on_a_ground_lit_above_thresh_is_still_named_not_found():
    m = F.create_bead_inspection_model(DENSE, 6.0, 0.3)
    r = F.apply_bead_inspection_model(m, _render(6.0, gap=(120, 132), shade=0.3))
    assert r["ok"] and any("ground near the path" in n for n in r["notes"])
    r = F.apply_bead_inspection_model(m, _render(6.0, gap=(120, 132), shade=0.3), thresh=0.5)
    assert not r["ok"]                                                     # a threshold above the lit ground finds it
