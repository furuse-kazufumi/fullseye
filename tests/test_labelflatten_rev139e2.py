"""The second independent review of 1.3.9, part E: photos and outlines from own formulas."""
import math

import numpy as np
import pytest

import labelflatten as lf
from test_labelflatten_rev139e import _around, _rim, cam, frame, pix, tangent


# ---- 1. pixels that are not square -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("fx,fy,d", [(1600.0, 700.0, (0.6, -0.8, 0.05)), (600.0, 1500.0, (-0.75, 0.5, 0.1))])
def test_1_down_or_right_is_told_in_pixels(fx, fy, d):
    """The axis runs right (or down) in the pixels though up (or left) more in space."""
    K, R = np.array([[fx, 0, 450], [0, fy, 450], [0, 0, 1.0]]), 20.0
    A, d, n, _ = frame((2.0, 3.0, 260.0), d)
    assert d[0] + d[1] < 0
    can = lf.cylinder_from_edges(tangent(A, d, R, K, np.linspace(-20, 20, 11)), K, R)
    step = np.diff(pix(np.array([A + R * n, A + 5 * can["axis_dir_mm"] + R * n]), K), axis=0)[0]
    assert step.sum() > 0 and can["axis_dir_mm"] @ d == pytest.approx(1, abs=1e-9)
    apex, half = A - 150 * d, math.radians(5)
    cup = lf.cone_flatten(np.zeros((900, 900)), K, apex, d, 5.0, mm_per_px=0.5, slant_range_mm=(130, 170), phi_range_deg=(-20, 20))
    i = np.unravel_index(np.argmin(np.hypot(cup["rho_mm"] - 150 / math.cos(half), cup["phi_deg"])), cup["rho_mm"].shape)
    way = cup["image_rc"][:, i[0] + 8, i[1]] - cup["image_rc"][:, i[0] - 8, i[1]]
    assert way.sum() > 0                                               # further down the flat picture is further down or right in the photo


# ---- 2. several far picks on a short edge ---------------------------------------------------------------------------------------------

def _short(n, half, rows, off, noise, seed):
    """A short edge (n points over 2 half mm) with far picks *off* px beside its line at the rows given."""
    K, R = cam(1000, 700, 800), 27.0
    A, d = np.array([-4.0, 2.0, 265.0]), np.array([0.0, 1.0, 0.0])
    rng = np.random.default_rng(seed)
    left, right = tangent(A, d, R, K, (np.linspace(-half, half, n), np.linspace(-38, 38, 27)))
    col = np.interp(rows, left[:, 0], left[:, 1])                      # upright in the photo: the column does not change
    left = left + rng.normal(0, noise, left.shape)
    return K, R, lf.cylinder_from_edges([np.vstack([left, np.column_stack([rows, col + off])]), right], K, R), math.hypot(4, 265)


@pytest.mark.parametrize("n,rows,off", [(26, (60, 100, 560, 610), (-2.0, -1.6, 1.8, 2.2)), (30, (70, 95, 120, 590, 620), (3.0, 2.5, 2.4, -2.6, -3.1))])
def test_2_several_far_picks_are_left_out_or_named(n, rows, off):
    K, R, can, true = _short(n, 0.6, rows, off, 0.0, 0)
    assert can["edge_points_used"][0] == (n, n + len(rows)) and can["distance_mm"] == pytest.approx(true, abs=1e-6)
    for seed in range(10):                                             # with noise the line's far end is open: left out, or said
        _, _, can, true = _short(n, 0.6, rows, off, 0.1, seed)
        assert can["edge_points_used"][0][0] <= n or "rests on" in " ".join(can["notes"])


# ---- 6. the rim's pose from a short arc ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("R,C,tilt,span", [(28.0, (5.0, -20.0, 260.0), 0.5, 85.0), (40.0, (-8.0, -30.0, 330.0), 0.42, 95.0)])
def test_6_the_pose_from_a_short_arc_says_how_uncertain_it_is(R, C, tilt, span):
    K, d = cam(1100, 800, 900), np.array([0.0, math.cos(tilt), math.sin(tilt)])
    C, off, sd = np.array(C), [], []
    for seed in range(20):
        rng = np.random.default_rng(seed)
        arc = _rim(C, d, R, K, n=14, span=math.radians(span))
        pose = lf.rim_circle_pose(arc + rng.normal(0, 0.18, arc.shape), K, R, axis_point_mm=C, axis_dir_mm=d)
        off.append(np.linalg.norm(pose["center_mm"] - C) / pose["center_sd_mm"])
        sd.append(pose["center_sd_mm"])
        assert "more of the rim" in " ".join(pose["notes"])
        whole = _rim(C, d, R, K, n=30)
        pose = lf.rim_circle_pose(whole + rng.normal(0, 0.18, whole.shape), K, R, axis_point_mm=C, axis_dir_mm=d)
        assert pose["notes"] == [] and np.linalg.norm(pose["center_mm"] - C) < 4 * pose["center_sd_mm"] < 0.1 * R
    assert np.max(off) < 5 and np.median(sd) > 2


# ---- 7. crossing edges with noise ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("row,slope,seed", [(464.0, 0.05, 3), (77.0, -0.07, 2)])
def test_7_fitted_edges_that_cross_near_an_end_are_refused(row, slope, seed):
    """The lines cross a little inside the span; the two end points there are pushed apart so that they do not."""
    K, rows = cam(900, 560, 700), np.linspace(65, 480, 21)
    e = -1 if row > 300 else 0
    noise = np.random.default_rng(seed).normal(0, 0.35, (2, 21))
    cols = np.array([350 + slope * (rows - row), 350 - slope * (rows - row)]) + noise
    cols[:, e] += np.sign(cols[0, 10] - cols[1, 10]) * np.array([1.1, -1.1])
    assert (cols[0, e] - cols[1, e]) * (cols[0, 10] - cols[1, 10]) > 0
    (s0, c0), (s1, c1) = (np.polyfit(rows, c, 1) for c in cols)
    assert rows[0] + 3 < (c1 - c0) / (s0 - s1) < rows[-1] - 3
    with pytest.raises(ValueError, match="cross"):
        lf.cylinder_from_edges([np.column_stack([rows, c]) for c in cols], K, 20.0)
    apart = [np.column_stack([rows, c + s]) for c, s in zip(cols, np.sign(cols[0, 10] - cols[1, 10]) * np.array([4, -4]))]
    assert lf.cylinder_from_edges(apart, K, 20.0)["distance_mm"] > 0       # a cone's edges that would meet just outside: as before


# ---- 5. whole-number labels rendered; 14. the other byte order -------------------------------------------------------------------------------

@pytest.mark.parametrize("kind,back", [(np.uint8, 200.0), (">u2", 51234.0)])
def test_5_a_label_is_rendered_in_its_own_values(kind, back):
    K, lab = cam(800, 200, 240), np.full((60, 80), 77, np.dtype(kind))
    lab[:, 40:] = 130
    args = (0.5, K, (0, 0, 200), (0, 1, 0), 20.0, (200, 240))
    a, b = (lf.cylinder_label_render(v, *args, background=back, phi0_label_deg=-57.0) for v in (lab, lab.astype(float)))
    assert a == pytest.approx(b, abs=1e-9) and a.max() == back and np.sum(np.abs(a - 77) < 1e-6) > 1000


@pytest.mark.parametrize("kind,white", [(">u2", 65535), ("<u2", 65535), ("u1", 255)])
def test_14_either_byte_order_opens_from_0_to_1(kind, white):
    from fullseye import ledger as ops
    K, mod = cam(1200, 520, 720), 1.0 - np.asarray(ops.qr_encode("BATCH-77-Q")["modules"], float)
    lab = np.pad(np.kron(mod, np.ones((8, 8))), 40, constant_values=1.0)
    turned = dict(phi0_label_deg=-math.degrees(lab.shape[1] / 2 * 0.14 / 30))
    photo = lf.cylinder_label_render(lab, 0.14, K, (0, 0, 220), (0, 1, 0), 30.0, (520, 720), background=1.0, **turned)
    photo = np.round(white * (0.1 + 0.8 * photo)).astype(np.dtype(kind))
    kw = dict(mm_per_px=0.16, fill=1.0, s_range_mm=(-24, 24), phi_range_deg=(-50, 50))
    flat = lf.cylinder_flatten(photo, K, (0, 0, 220), (0, 1, 0), 30.0, **kw)["image"]
    assert flat.max() <= 1 and ops.qr_read(flat)["text"] == "BATCH-77-Q"
    with pytest.raises(ValueError, match="white is 1.0"):
        lf.cylinder_flatten(photo, K, (0, 0, 220), (0, 1, 0), 30.0, **dict(kw, fill=float(white)))
