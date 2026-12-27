"""apply_bead_inspection_model: the conditions under which a defect goes unseen are named in ``notes``; a dark bead
and the width can be checked (R094 item 1). The gaps and shifts that it used to miss: test_bead_inspection_gaps_094."""
import numpy as np
import pytest

import final_genuine as F

H, W = 120, 200
RR, CC = np.mgrid[0:H, 0:W].astype(float)
LINE = [(60.0, 20.0), (60.0, 180.0)]


def _render(width, gap=None, narrow=None, bright=0.9, ground=0.1, shade=0.0):
    a, b = np.array(LINE[0]), np.array(LINE[1])
    t = np.clip((CC - a[1]) / (b[1] - a[1]), 0, 1)
    d = np.hypot(RR - a[0], CC - (a[1] + t * (b[1] - a[1])))
    s = t * (b[1] - a[1])
    half = np.full((H, W), width / 2)
    if narrow is not None:
        half = np.where((s >= narrow[0]) & (s <= narrow[1]), narrow[2] / 2, half)
    cover = np.clip(half - d + 0.5, 0, 1)
    if gap is not None:
        cover = np.where((s >= gap[0]) & (s <= gap[1]), 0.0, cover)
    return ground + (bright - ground) * cover + shade * CC / W


DENSE = np.column_stack([np.full(161, 60.0), np.arange(20.0, 181.0)])


def test_uneven_light_and_a_dark_bead_are_named():
    pytest.importorskip("scipy.ndimage")
    m = F.create_bead_inspection_model(DENSE, 6.0, 0.3)
    r = F.apply_bead_inspection_model(m, _render(6.0, gap=(120, 132), shade=0.3))
    assert r["ok"] and any("ground near the path" in n for n in r["notes"])        # the gap reads as bead: said so
    r = F.apply_bead_inspection_model(m, _render(6.0, gap=(80, 92), bright=0.1, ground=0.9))
    assert not r["ok"] and any("100 % of the ground" in n for n in r["notes"])
    r = F.apply_bead_inspection_model(m, _render(6.0, gap=(80, 92), bright=0.1, ground=0.9), polarity="dark")
    assert not r["ok"] and {d["type"] for d in r["defects"]} == {"missing"}
    assert not any("ground near the path" in n for n in r["notes"])
    r = F.apply_bead_inspection_model(m, _render(6.0))
    assert r["ok"] and r["checked"] == ["missing", "offset"] and any("width is not measured" in n for n in r["notes"])


def test_width_tol_reports_narrow_and_wide_beads():
    pytest.importorskip("scipy.ndimage")
    m = F.create_bead_inspection_model(DENSE, 6.0, 0.3)
    good = F.apply_bead_inspection_model(m, _render(6.0), thresh=0.5, width_tol=1.0)
    assert good["ok"] and good["checked"] == ["missing", "offset", "narrow", "wide"]
    thin = F.apply_bead_inspection_model(m, _render(6.0, narrow=(60, 100, 2.0)), thresh=0.5, width_tol=1.0)
    widths = [d["width_px"] for d in thin["defects"]]
    assert {d["type"] for d in thin["defects"]} == {"narrow"} and len(widths) == 41
    assert np.allclose(widths, 2.0, atol=0.01)
    fat = F.apply_bead_inspection_model(m, _render(18.0), thresh=0.5, width_tol=1.0)
    assert {d["type"] for d in fat["defects"]} == {"wide"}
    with pytest.raises(ValueError, match="polarity"):
        F.apply_bead_inspection_model(m, _render(6.0), polarity="up")
    with pytest.raises(ValueError, match="width_tol"):
        F.apply_bead_inspection_model(m, _render(6.0), width_tol=-1)
