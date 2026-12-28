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


# ---- 10. the opposite sign; 11. what the notes say; 15. saving; 16. one column --------------------------------------------------------------------

@pytest.mark.parametrize("d,n,phi", [((1, 0, 0), 6, 61.5), ((0, 1, 0.1), 7, 53.5)])
def test_10_narrow_overlaps_do_not_hide_the_opposite_sign(d, n, phi):
    """Every second photo shares a few columns too."""
    turns = np.arange(n) * 360.0 / n
    flats = _around(turns, d, phi)
    good, bad = lf.cylinder_stitch(flats, turns), lf.cylinder_stitch(flats, -turns)
    assert sum("only" in (p["why_not"] or "") for p in bad["overlaps"]) >= n
    assert "opposite sign" in " ".join(bad["notes"]) and "opposite sign" not in " ".join(good["notes"])


@pytest.mark.parametrize("turns,tied", [((0.0, 55, 180, 235), "photos 0, 1 and photos 2, 3"), ((0.0, 50, 100, 200, 250), "photos 0, 1, 2 and photos 3, 4")])
def test_11_groups_that_no_overlap_links_are_named_as_groups(turns, tied):
    st = lf.cylinder_stitch(_around(turns, (0, 1, 0), 47.0), turns)
    said = " ".join(st["notes"])
    assert tied + " were checked among themselves" in said and "against none" not in said


def test_11_a_photo_alone_beside_two_groups_is_named():
    turns = (0.0, 40, 120, 160, 250)
    said = " ".join(lf.cylinder_stitch(_around(turns, (0, 1, 0), 36.0), turns)["notes"])
    assert "the turn of photo 4 was checked against none" in said and "photos 0, 1 and photos 2, 3 were" in said


@pytest.mark.parametrize("case", ["bars", "steep"])
def test_15_a_whole_turn_is_saved_as_a_table(case, tmp_path):
    import fullseye
    turns = np.arange(5) * 72.0
    flats = _around(turns, (0, 1, 0), 57.0)
    for f in flats:
        if case == "bars":
            f["image"] = np.where(np.isfinite(f["image"]), f["image"][30:31], np.nan)
        else:
            f["flags"] = np.where(f["flags"] == 0, 1, f["flags"]).astype(np.uint8)     # nothing seen squarely
    st = lf.cylinder_stitch(flats, turns)
    assert np.isfinite(st["image"]).all() and (st["overlap_rms"] is None) == (case == "steep")
    if case == "bars":
        assert len(st["overlaps"]) == 5 and sum(p["shift_px"] is not None and p["shift_px"][0] is None for p in st["overlaps"]) == 5
    path = str(tmp_path / "turn.json")
    fullseye.save_json(st, "table", path)
    back, _ = fullseye.load_json(path)
    assert len(back["overlaps"]) == len(st["overlaps"]) and np.asarray(back["image"]) == pytest.approx(st["image"], abs=1e-12)


@pytest.mark.parametrize("n,wide", [(3, (0.0, 0.1)), (4, (-3.0, -2.9))])
def test_16_strips_one_column_wide_are_joined(n, wide):
    K, photo = cam(900, 300, 300), np.random.default_rng(0).random((300, 300))
    strip = lf.cylinder_flatten(photo, K, (0, 0, 250), (0, 1, 0), 25.0, mm_per_px=0.5, s_range_mm=(-10, 10), phi_range_deg=wide)
    assert strip["image"].shape[1] == 1
    st = lf.cylinder_stitch([strip] * n, np.arange(n) * 360.0 / n)
    assert (st["source"] >= 0).any(0).sum() == n and np.nanmax(st["image"]) <= 1
    del strip["mm_per_px"]
    with pytest.raises(ValueError, match="one column"):
        lf.cylinder_stitch([strip] * n, np.arange(n) * 360.0 / n)


# ---- 12. radial and tangential distortion together -----------------------------------------------------------------------------------------------

def _lens(dist):
    k1, k2, p1, p2 = dist

    def bend(x, y):
        q = x * x + y * y
        c = 1 + k1 * q + k2 * q * q
        return x * c + 2 * p1 * x * y + p2 * (q + 2 * x * x), y * c + p1 * (q + 2 * y * y) + 2 * p2 * x * y
    return bend


@pytest.mark.parametrize("dist,A", [((-0.6, 0.0, 0.0, 0.18), (190.0, 5.0, 225.0)), ((-0.5, -0.02, -0.17, 0.02), (-20.0, -185.0, 215.0))])
def test_12_mixed_distortion_is_undone_up_to_its_own_fold(dist, A):
    """The radial part alone folds at 0.75 to 0.82; with the tangential part the map still grows there."""
    K, d = cam(300, 700, 800), (0.02, 1.0, 0.03) if A[0] > 0 else (1.0, 0.02, 0.03)
    A, d, n, _ = frame(A, d)
    ed = tangent(A, d, 8.0, K, np.linspace(-14, 14, 13), bend=_lens(dist))
    assert np.hypot(*(A[:2] / A[2])) > 0.8
    can = lf.cylinder_from_edges(ed, K, 8.0, dist=dist)
    assert can["distance_mm"] == pytest.approx(np.linalg.norm(A - (A @ d) * d), rel=1e-8)
    flat = lf.cylinder_flatten(np.zeros((700, 800)), K, A, d, 8.0, mm_per_px=0.5, dist=dist, s_range_mm=(-10, 10), phi_range_deg=(-25, 25))
    assert (flat["flags"] != 3).all()
    front = pix(A + 8.0 * n, K, bend=_lens(dist))
    i = np.argmin(np.abs(flat["s_mm"])), np.argmin(np.abs(flat["arc_mm"]))
    assert np.hypot(*(flat["image_rc"][:, i[0], i[1]] - front)) < 0.5


def test_12_nothing_comes_back_from_beyond_the_fold():
    """Random points on the near side return to themselves; none returns from the far side of the fold."""
    dist = lf._dist((-0.6, 0.0, 0.03, 0.18), "x")
    x, y = np.random.default_rng(0).uniform(-3, 3, (2, 20000))
    near = lf._unfolded(x, y, dist)
    assert 200 < near.sum() < 10000
    bx, by = _lens((-0.6, 0.0, 0.03, 0.18))(x, y)
    ux, uy = lf._unbend(bx[near], by[near], dist)
    ok = np.isfinite(ux)
    assert ok.mean() > 0.99 and np.max(np.hypot(ux - x[near], uy - y[near])[ok]) < 1e-3


# ---- 3. whole turns --------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lo,hi", [(0, 360), (100, 260)])
def test_3_a_range_whose_middle_is_half_a_turn_opens_the_same_picture(lo, hi):
    photo = np.random.default_rng(3).random((600, 600))
    f = [lf.cone_flatten(photo, cam(800, 600, 600), (0, 5, 160), (0, 0.3, 1), 50.0, mm_per_px=0.8, slant_range_mm=(20, 50),
                         phi_range_deg=(lo + t, hi + t)) for t in (0, 360, -360, 720)]
    assert (f[0]["flags"] != 3).sum() > 500
    assert [int((g["flags"] != f[0]["flags"]).sum()) for g in f] == [0] * 4
    assert max(float(np.nanmax(np.abs(g["image"] - f[0]["image"]))) for g in f) < 1e-9


@pytest.mark.parametrize("lo", [201.2, -77.7])
def test_3_a_whole_turn_may_carry_a_rounding_error(lo):
    K, photo = cam(800, 400, 400), np.ones((400, 400))
    hi = lo + 360.0 if lo + 360.0 - lo > 360 else np.nextafter(lo + 360.0, 1e9)
    assert hi - lo > 360
    can = lf.cylinder_flatten(photo, K, (0, 0, 250), (0, 1, 0), 25.0, mm_per_px=0.5, s_range_mm=(-10, 10), phi_range_deg=(lo, hi))
    cup = lf.cone_flatten(photo, K, (0, -90, 250), (0, 1, 0), 12.0, mm_per_px=0.5, slant_range_mm=(80, 110), phi_range_deg=(lo, hi))
    assert (can["flags"] == 0).any() and (cup["flags"] == 0).any()
    with pytest.raises(ValueError, match="at most 360"):
        lf.cylinder_flatten(photo, K, (0, 0, 250), (0, 1, 0), 25.0, mm_per_px=0.5, s_range_mm=(-10, 10), phi_range_deg=(lo, lo + 360.01))


# ---- 4. a rim just inside what is allowed ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("view,oval", [(0.40, 3.99), (0.46, 3.995), (0.7, 3.99), (0.45, 1.996)])
def test_4_a_rim_just_inside_what_is_allowed_is_no_cone(view, oval):
    K, d = cam(1100, 900, 900), np.array([0.0, math.cos(view), math.sin(view)])
    A, limit = np.array([0.0, 0.0, 275.0]), round(oval)
    ed, kinds = tangent(A, d, 33.0, K, np.linspace(-25, 38, 14)), []
    for way in np.radians(np.arange(0, 180, 11.25)):
        part = lf.surface_from_edges(ed, K, 33.0, rim_points=_rim(A - 26 * d, d, 33.0, K, oval=1 + oval / 100, way=way), max_rim_oval_pct=limit)
        kinds.append(part["kind"])
    assert len(kinds) == 16 and "cone" not in kinds
    cup = lf.surface_from_edges(tangent(A, d, 33.0, K, np.linspace(1, 50, 14), tau=math.tan(math.radians(2))), K, 33.0,
                                rim_points=_rim(A, d, 33.0, K), max_rim_oval_pct=limit)
    assert cup["kind"] == "cone"


# ---- 13. the length in the photo, found by itself ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("tilt,near,way", [(0.12, 35.0, 0), (-0.1, 48.0, 1)])
def test_13_a_part_far_along_its_axis_is_found(tilt, near, way):
    """The axis runs nearly along the line of sight and crosses the middle of the photo more than 6 times *near* away."""
    K, shape, R = cam(900, 420, 520), (420, 520), 9.0
    d, X = np.zeros(3), np.zeros(3)
    d[[way, 2]] = math.sin(tilt), math.cos(tilt)
    X[[way, 2]] = -math.copysign(near, tilt) * math.cos(tilt), abs(near * math.sin(tilt))
    s = near / math.tan(abs(tilt))
    assert abs(X @ d) < 1e-9 and np.hypot(*(X + s * d)[:2]) < 1e-9 and s > 8 * near
    kw = dict(mm_per_px=0.5, phi_range_deg=(-20, 20), max_obliquity_deg=89.0)
    flat = lf.cylinder_flatten(np.ones(shape), K, X, d, R, **kw)
    seen = (flat["flags"] != 3).any(1)
    assert flat["s_mm"][0] < s < flat["s_mm"][-1] and seen.mean() > 0.95 and seen[np.argmin(np.abs(flat["s_mm"] - s))]
    with pytest.raises(ValueError, match="not in the photo"):
        lf.cylinder_flatten(np.ones(shape), K, (0, 900, 200), (1.0, 0.0, 0.0), R, **kw)


# ---- 9. the uncertainty close by and seen steeply ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("R,D,f,h", [(9.0, 128.0, 1100.0, 21.0), (27.0, 160.0, 1150.0, 22.0)])
def test_9_the_uncertainty_of_a_near_steep_view_is_not_far_too_large(R, D, f, h):
    """Against the scatter of all the surface seen within 70 degrees over the edges' length."""
    K, t = cam(f, 900, 900), math.radians(60)
    A, d, n, r = frame((0, 0, D), (0.0, math.cos(t), math.sin(t)))
    ed = tangent(A, d, R, K, np.linspace(-h, h, 40))
    s, ph = (v.ravel() for v in np.meshgrid(np.linspace(-h, h, 9), np.radians(np.linspace(-80, 80, 33))))
    m = np.cos(ph)[:, None] * n + np.sin(ph)[:, None] * r
    P = A + s[:, None] * d + R * m
    ok = -np.sum(P * m, 1) / np.linalg.norm(P, axis=1) > math.cos(math.radians(70))
    ray, s, ph = P[ok] / P[ok, 2:], s[ok], ph[ok]
    rng, moved, given = np.random.default_rng(4), [], []
    for _ in range(100):
        can = lf.cylinder_from_edges([e + rng.normal(0, 1.0, e.shape) for e in ed], K, R)
        X, a, m1, q = frame(can["axis_point_mm"], can["axis_dir_mm"])
        u, w, o = ray @ m1, ray @ q, X @ m1
        k = (u * o - np.sign(u * o) * np.sqrt((u * o) ** 2 - (u * u + w * w) * (o * o - R * R))) / (u * u + w * w)
        now = np.column_stack([(k[:, None] * ray - X) @ a - s, R * (np.arctan2(k * w, k * u - o) - ph)])
        moved.append(now - now.mean(0))
        given.append(can["position_sd_mm"])
    worst = np.sqrt(np.var(moved, axis=0, ddof=1).sum(1)).max()
    # the surface past 70 degrees between the edges' ends counts too, so somewhat more than this scatter is right
    assert 0.45 < worst / math.sqrt(np.mean(np.square(given))) < 1.2


@pytest.mark.parametrize("R,h", [(31.0, 40.0), (26.0, 9.0)])
def test_9_and_not_too_small_between_the_edges_ends_either(R, h):
    """Close by and steep, the front between the edges' ends is seen past 70 degrees; it counts all the same."""
    K, t = cam(1060, 900, 900), math.radians(60)
    A, d, *_ = frame((0, 0, 5 * R - 40), (0.0, math.cos(t), math.sin(t)))
    ed = tangent(A, d, R, K, np.linspace(-h, h, 40))
    q = np.array([(1 - f) * ed[0][i] + f * ed[1][i] for i in (0, 20, -1) for f in np.linspace(0.05, 0.95, 9)])
    ray = np.column_stack([(q[:, 1] - 450) / 1060, (q[:, 0] - 450) / 1060, np.ones(len(q))])

    def where(point, axis):
        X, a, m, r = frame(point, axis)
        u, w, o = ray @ m, ray @ r, X @ m
        k = (u * o - np.sign(u * o) * np.sqrt((u * o) ** 2 - (u * u + w * w) * (o * o - R * R))) / (u * u + w * w)
        return np.column_stack([(k[:, None] * ray - X) @ a, R * np.arctan2(k * w, k * u - o)])
    rng, moved, given = np.random.default_rng(5), [], []
    for _ in range(100):
        can = lf.cylinder_from_edges([e + rng.normal(0, 1.0, e.shape) for e in ed], K, R)
        now = where(can["axis_point_mm"], can["axis_dir_mm"])
        moved.append(now - np.nanmean(now, axis=0))
        given.append(can["position_sd_mm"])
    worst = np.sqrt(np.nanvar(moved, axis=0, ddof=1).sum(1))[np.isfinite(moved).all((0, 2))].max()
    assert 0.6 < worst / math.sqrt(np.mean(np.square(given))) < 1.2
