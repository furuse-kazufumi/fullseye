"""apply_bead_inspection_model: ``verdict`` is ok / defect / unsure, and what cannot be told is never ok."""
import numpy as np
import pytest

import final_genuine as F
from test_inspection_pc094_review_2026_12_27 import CC, RR, W, _arc, _bead, _corner

pytest.importorskip("scipy.ndimage")


def _check(path, image, thresh=0.3, **kw):
    r = F.apply_bead_inspection_model(F.create_bead_inspection_model(path, 6.0, 0.3), image, thresh, **kw)
    assert r["ok"] == (r["verdict"] == "ok")
    assert (r["verdict"] == "defect") == (r["num_defects"] > 0)
    return r


GAP = (1400, 1700)                                                  # about 15 px of the arc


@pytest.mark.parametrize("light", [0.3 * CC / W, 0.5 * CC / W, 0.8 * CC / W, 0.5 * RR / W, np.full(CC.shape, 0.25)],
                         ids=["along 0.3", "along 0.5", "along 0.8", "across 0.5", "ground 0.35"])
@pytest.mark.parametrize("noise", [0.0, 0.05])
def test_uneven_light_a_good_bead_is_ok_and_a_gap_never_is(light, noise):
    P = _arc()
    for seed in range(3 if noise else 1):
        n = np.random.default_rng(seed).normal(0, noise, CC.shape) if noise else 0.0
        good = _check(P[::15], _bead(P) + light + n)["verdict"]
        # ground above thresh everywhere and no noise: no point shows both edges, so nothing to compare with
        assert good == ("unsure" if noise == 0.0 and np.ptp(light) == 0.0 else "ok")
        assert _check(P[::15], _bead(P, gap=GAP) + light + n)["verdict"] != "ok"


def test_unsure_names_the_points_the_reason_and_what_to_do():
    P = _arc()
    r = _check(P[::15], _bead(P, gap=GAP) + 0.5 * CC / W + 0.1)
    assert r["verdict"] == "unsure" and r["defects"] == []
    assert len(r["unsure"]) > 0
    assert all(set(u) == {"row", "column", "reason"} for u in r["unsure"])
    mid = P[(GAP[0] + GAP[1]) // 2]
    assert min(np.hypot(u["row"] - mid[0], u["column"] - mid[1]) for u in r["unsure"]) < 1.0
    assert any("cannot be told apart at %d of" % len(r["unsure"]) in n and "Make the light even" in n for n in r["notes"])


def test_nothing_to_compare_with_is_unsure():
    P = _arc()
    assert _check(P[::15], np.round(255 * _bead(P)).astype(np.uint8))["verdict"] == "unsure"      # thresh for 0..1
    assert _check(P[::15], np.minimum(_bead(P) + 0.8 * CC / W, 1.0))["verdict"] == "unsure"       # clipped by the light
    for noise in (0.0, 0.05, 0.1):                                                             # no bead at all
        im = 0.35 + np.random.default_rng(1).normal(0, noise, CC.shape)
        assert _check(P[::15], im)["verdict"] != "ok"


def test_corners_neighbours_and_crossings_of_a_good_bead_stay_ok():
    P = _corner()
    assert _check(P[::10], _bead(P))["verdict"] == "ok"
    line = np.column_stack([np.full(1200, 60.0), 20 + 0.1 * np.arange(1200)])
    im = _bead(line)
    for shift in (8, 10, 14):                                                                 # a second bead beside it
        assert _check(line[::10], np.maximum(im, np.roll(im, shift, 0)))["verdict"] == "ok"
    t = np.linspace(0, 2 * np.pi, 4000)
    eight = np.column_stack([60 + 40 * np.sin(2 * t), 80 + 60 * np.sin(t)])
    assert _check(eight[::10], _bead(eight))["verdict"] == "ok"
    for image, point in ((im, [60.0, 80.0]), (im.T, [80.0, 60.0])):                             # one point: no direction
        assert _check([point], image)["verdict"] == "ok"


def test_a_dark_bead_in_uneven_light():
    P = _arc()
    good, gap = 1 - _bead(P) - 0.5 * CC / W, 1 - _bead(P, gap=GAP) - 0.5 * CC / W
    assert _check(P[::15], good, 0.7, polarity="dark")["verdict"] == "ok"
    assert _check(P[::15], gap, 0.7, polarity="dark")["verdict"] != "ok"


@pytest.mark.parametrize("step", [0.25, 0.5, 0.8])
@pytest.mark.parametrize("part", ["whole path", "around the gap"])
def test_a_shadow_edge_along_the_path_does_not_hide_a_gap(step, part):
    line = np.column_stack([np.full(1200, 60.3), 20 + 0.1 * np.arange(1200)])
    gap = _bead(line, gap=(500, 620))
    for edge in np.arange(-6.0, 6.5, 1.0):
        shade = step * np.clip((RR - 60.3 - edge) + 0.5, 0, 1)
        if part != "whole path":
            shade = shade * ((CC > 60) & (CC < 92))
        assert not _check(line[::10], gap + shade)["ok"], edge
