"""The findings of the independent review of 1.3.9, part E: every photo and outline here is made from own formulas."""
import math

import numpy as np
import pytest

import labelflatten as lf


def frame(A, d):
    """Unit axis, the way to the camera across it, and the right-hand side for an axis that runs down."""
    A, d = np.asarray(A, float), np.asarray(d, float) / np.linalg.norm(d)
    n = -(A - (A @ d) * d)
    n = n / np.linalg.norm(n)
    return A, d, n, np.cross(n, d)


def pix(P, K, bend=lambda x, y: (x, y)):
    x, y = bend(P[..., 0] / P[..., 2], P[..., 1] / P[..., 2])
    return np.stack([K[1, 1] * y + K[1, 2], K[0, 0] * x + K[0, 2]], -1)


def tangent(A, d, R, K, s, tau=0.0, **kw):
    """The two outlines of the surface with radius R + s tau, at the lengths s (one array, or one for each side)."""
    A, d, n, r = frame(A, d)
    out = []
    for sg, ss in zip((-1, 1), s if isinstance(s, tuple) else (s, s)):
        ss = np.asarray(ss, float)
        # normal . (surface point) = 0 with the normal n cos + r sin - tau d; the radius cancels but for the apex
        apex = A - (R / tau) * d if tau else A
        h = -(apex - (apex @ d) * d) @ n
        c = (R / h) if not tau else -tau * (apex @ d) / h
        ph = sg * math.acos(c)
        out.append(pix(A + ss[:, None] * d + (R + ss * tau)[:, None] * (math.cos(ph) * n + math.sin(ph) * r), K, **kw))
    return out


def cam(f, h, w):
    return np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1.0]])


# ---- 12. the axis point nearest the camera may lie behind it --------------------------------------------------------------------

@pytest.mark.parametrize("A,d,R", [((10.0, 90.0, 150.0), (0.0, -0.2, -0.95), 14.0), ((-120.0, 20.0, 170.0), (0.35, 0.1, -0.9), 12.0)])
def test_12_a_part_whose_nearest_axis_point_is_behind_the_camera(A, d, R):
    K = cam(500, 900, 1100)
    A, d, *_ = frame(A, d)
    near = A - (A @ d) * d
    assert near[2] < 0
    can = lf.cylinder_from_edges(tangent(A, d, R, K, np.linspace(-20, 20, 12)), K, R)
    assert can["axis_point_mm"] == pytest.approx(near, abs=1e-6) and abs(can["axis_dir_mm"] @ d) == pytest.approx(1, abs=1e-9)
    s0 = float((A - can["axis_point_mm"]) @ can["axis_dir_mm"])
    flat = lf.cylinder_flatten(np.zeros((900, 1100)), K, can["axis_point_mm"], can["axis_dir_mm"], R, mm_per_px=0.5,
                               s_range_mm=(s0 - 15, s0 + 15), phi_range_deg=(-20, 20))
    assert (flat["flags"] < 3).all()


# ---- 13. edges that cross --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("left,right", [(((100, 300), (700, 520)), ((90, 500), (710, 280))), (((300, 100), (420, 800)), ((420, 120), (290, 790)))])
def test_13_edges_that_cross_are_refused(left, right):
    K = cam(1000, 800, 900)
    ed = [np.linspace(*map(np.array, e), 10) for e in (left, right)]
    with pytest.raises(ValueError, match="cross"):
        lf.cylinder_from_edges(ed, K, 25.0)
    # the same slopes, further apart: the lines would meet outside the points, as a cup's do
    assert lf.cylinder_from_edges([ed[0] + (0, -300) if left[0][0] == 100 else ed[0] + (-150, 0), ed[1]], K, 25.0)["distance_mm"] > 0


# ---- 15. many edge points ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("n,tilt", [(900, 0.3), (3000, -0.5)])
def test_15_many_edge_points_are_quick_and_give_the_same_uncertainty(n, tilt):
    import time
    K, R = cam(3000, 1600, 1600), 30.0
    A, d = np.array([4.0, 0.0, 250.0]), np.array([0.05, math.cos(tilt), math.sin(tilt)])
    rng = np.random.default_rng(n)
    ed = [e + rng.normal(0, 0.3, e.shape) for e in tangent(A, d, R, K, np.linspace(-35, 35, n))]
    t = time.process_time()
    can = lf.cylinder_from_edges(ed, K, R)
    assert time.process_time() - t < 2.0                              # 0.1 s here; it was 25 s and more
    few = [lf.cylinder_from_edges([e[i::n // 50] for e in ed], K, R)["position_sd_mm"] for i in range(8)]
    assert can["position_sd_mm"] == pytest.approx(np.mean(few) / math.sqrt(n // 50), rel=0.35)


# ---- 2. a short edge with a few points far away ----------------------------------------------------------------------------------

@pytest.mark.parametrize("off", [[(180, 45), (-170, -50)], [(0, 60), (150, -30), (-190, 25)]])
def test_2_far_wrong_points_do_not_take_over_a_short_edge(off):
    K, R = cam(1100, 700, 800), 25.0
    A, d = np.array([3.0, 0.0, 270.0]), np.array([0.0, 1.0, 0.1])
    ed = tangent(A, d, R, K, (np.linspace(-1.5, 1.5, 12), np.linspace(-40, 40, 25)))
    true = lf.cylinder_from_edges(ed, K, R)["distance_mm"]
    bad = np.vstack([ed[0], ed[0].mean(0) + off])
    can = lf.cylinder_from_edges([np.random.default_rng(0).permutation(bad), ed[1]], K, R)
    assert can["edge_points_used"][0] == (12, len(bad)) and can["distance_mm"] == pytest.approx(true, abs=1e-6)


def test_2_good_far_points_stay_and_the_note_says_they_carry_the_direction():
    K, R = cam(1100, 700, 800), 25.0
    A, d = np.array([3.0, 0.0, 270.0]), np.array([0.0, 1.0, 0.1])
    s = np.r_[np.linspace(-1.5, 1.5, 12), -40, 40]
    rng = np.random.default_rng(4)
    ed = [e + rng.normal(0, 0.15, e.shape) for e in tangent(A, d, R, K, (s, np.linspace(-40, 40, 25)))]
    can = lf.cylinder_from_edges(ed, K, R)
    assert can["edge_points_used"][0] == (14, 14) and "rests on 2 of its points" in " ".join(can["notes"])
    even = lf.cylinder_from_edges(tangent(A, d, R, K, np.linspace(-40, 40, 9)), K, R)
    assert "rests on" not in " ".join(even["notes"])


# ---- 1. which end is up ------------------------------------------------------------------------------------------------------

def _spots(A, d, R, K, shape, tau=0.0):
    """A photo with a big spot 9 mm up and a small one 9 mm down the front line, by where they fall."""
    A, d, n, _ = frame(A, d)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    img = np.full(shape, 0.8)
    for s, size in ((-9.0, 2.5), (9.0, 1.2)):
        P = A + s * d + (R + s * tau) * n
        v, u = pix(P, K)
        img[np.hypot(yy - v, xx - u) < 2.2 * size] = 0.1
    return img


def _rows(flat):
    """Rows (0 to 1) of the big and of the small spot in a flat picture."""
    from scipy import ndimage
    lab, n = ndimage.label((flat["image"] < 0.4) & (flat["flags"] < 3))
    area = ndimage.sum_labels(np.ones(lab.shape), lab, range(1, n + 1))
    k = np.argsort(-area)[:2] + 1
    return [c[0] / lab.shape[0] for c in ndimage.center_of_mass(np.ones(lab.shape), lab, k)]


@pytest.mark.parametrize("A,d", [((10.0, 80.0, 240.0), (0.0, -0.1, -0.97)), ((-30.0, -85.0, 260.0), (-0.15, -0.12, 0.96))])
def test_1_an_upright_label_away_from_the_middle_stays_upright(A, d):
    K, shape, R = cam(1300, 1100, 1100), (1100, 1100), 15.0
    A, d, n, _ = frame(A, d)
    run = pix(np.array([A - 5 * d + R * n, A + 5 * d + R * n]), K)
    assert run[1, 0] - run[0, 0] > 5 and d[0] + d[1] < 0           # it runs down in the photo, though not in space
    img = _spots(A, d, R, K, shape)
    can = lf.cylinder_from_edges(tangent(A, d, R, K, np.linspace(-20, 20, 11)), K, R)
    s0 = float((A - can["axis_point_mm"]) @ can["axis_dir_mm"])
    for down, order in ((None, 1), ((-1, 0), -1)):
        can = lf.cylinder_from_edges(tangent(A, d, R, K, np.linspace(-20, 20, 11)), K, R, label_down=down)
        s0 = float((A - can["axis_point_mm"]) @ can["axis_dir_mm"])
        big, small = _rows(lf.cylinder_flatten(img, K, can["axis_point_mm"], can["axis_dir_mm"], R, mm_per_px=0.3,
                                               s_range_mm=(s0 - 16, s0 + 16), phi_range_deg=(-40, 40)))
        assert (small - big) * order > 0.4
    tau = math.tan(math.radians(3))
    img, apex = _spots(A, d, R, K, shape, tau), A - R / tau * d
    slant = tuple((R / tau + s) / math.cos(math.radians(3)) for s in (-16, 16))
    for down, order in ((None, 1), ((-1, 0), -1)):
        big, small = _rows(lf.cone_flatten(img, K, apex, d, 3.0, mm_per_px=0.3, slant_range_mm=slant, phi_range_deg=(-40, 40),
                                           label_down=down))
        assert (small - big) * order > 0.3


def test_1_a_way_across_the_axis_is_refused_and_the_diagonal_is_told():
    K = cam(1500, 900, 900)
    ed = tangent((0, 0, 260), (0, 1, 0), 30, K, np.linspace(-25, 25, 9))
    with pytest.raises(ValueError, match="label_down"):
        lf.cylinder_from_edges(ed, K, 30, label_down=(0, 1))
    slanted = lf.cylinder_from_edges(tangent((0, 0, 260), (1, -0.95, 0), 30, K, np.linspace(-25, 25, 9)), K, 30)
    assert "label_down" in " ".join(slanted["notes"]) and "label_down" not in " ".join(lf.cylinder_from_edges(ed, K, 30)["notes"])


# ---- 5. how finely the photo saw the surface ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("dist", [None, (-0.12, 0.03, 0.002, -0.003, 0.001)])
def test_5_the_fineness_does_not_depend_on_the_flat_pixel(dist):
    K, R = cam(900, 700, 900), 24.0
    A, d, n, r = frame((25.0, -10.0, 170.0), (0.1, 1.0, 0.35))

    def bend(x, y):
        if dist is None:
            return x, y
        k1, k2, p1, p2, k3 = dist
        q = x * x + y * y
        c = 1 + k1 * q + k2 * q ** 2 + k3 * q ** 3
        return x * c + 2 * p1 * x * y + p2 * (q + 2 * x * x), y * c + p1 * (q + 2 * y * y) + 2 * p2 * x * y

    def at(s, phi):
        return pix(A + s * d + R * (math.cos(phi) * n + math.sin(phi) * r), K, bend)
    for phi in (-52.0, 48.0):
        p, h = math.radians(phi), 1e-4
        J = np.column_stack([(at(h, p) - at(-h, p)) / (2 * h), (at(0, p + h / R) - at(0, p - h / R)) / (2 * h)])
        true = np.linalg.svd(J)[1][-1]
        for step in (0.02, 0.5, 3.0):
            lo, hi = (phi - 30, phi) if phi > 0 else (phi, phi + 30)
            f = lf.cylinder_flatten(np.ones((700, 900)), K, A, d, R, mm_per_px=R * math.radians(30) / round(R * math.radians(30) / step),
                                    phi_range_deg=(lo, hi), s_range_mm=(0, 4 * step), dist=dist, detail_mm=2 / true * 0.99)
            c = -1 if phi > 0 else 0
            assert f["arc_mm"][c] == pytest.approx(R * p, abs=1e-6)
            assert f["photo_px_per_mm"][0, c] == pytest.approx(true, rel=1e-6) and f["flags"][0, c] == 2


# ---- 6. the uncertainty beyond a short edge ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("left,tilt", [((-35, -20), 0.0), ((15, 40), 0.4)])
def test_6_the_uncertainty_holds_beyond_a_short_edge(left, tilt):
    """The scatter of positions over 150 noisy runs against the mean of the uncertainties given."""
    K, R = cam(1800, 1000, 1000), 27.0
    A, d, n, r = frame((0, 0, 250.0), (0.0, math.cos(tilt), math.sin(tilt)))
    ed = tangent(A, d, R, K, (np.linspace(*left, 10), np.linspace(-40, 40, 20)))
    s, ph = (v.ravel() for v in np.meshgrid(np.linspace(-40, 40, 9), np.radians(np.linspace(-61, 61, 13))))
    P = A + s[:, None] * d + R * (np.cos(ph)[:, None] * n + np.sin(ph)[:, None] * r)
    view = -P / np.linalg.norm(P, axis=1, keepdims=True)
    ok = np.sum(view * (P - A - s[:, None] * d) / R, 1) > math.cos(math.radians(70))      # what the docstring promises
    s, ph, ray = s[ok], ph[ok], P[ok] / P[ok, 2:]
    rng, moved, given = np.random.default_rng(6), [], []
    for _ in range(150):
        can = lf.cylinder_from_edges([e + rng.normal(0, 0.2, e.shape) for e in ed], K, R)
        X, a, m, q = frame(can["axis_point_mm"], can["axis_dir_mm"])
        u, w, o = ray @ m, ray @ q, X @ m                            # (t u - o)^2 + (t w)^2 = R^2, the nearer t
        t = (u * o - np.sign(u * o) * np.sqrt((u * o) ** 2 - (u * u + w * w) * (o * o - R * R))) / (u * u + w * w)
        now = np.column_stack([(t[:, None] * ray - X) @ a - s, R * (np.arctan2(t * w, t * u - o) - ph)])
        moved.append(now - now.mean(0))
        given.append(can["position_sd_mm"])
    worst = np.sqrt(np.var(moved, axis=0, ddof=1).sum(1)).max()
    assert 0.75 < worst / math.sqrt(np.mean(np.square(given))) < 1.15


# ---- 8. the length that a cone's edges cover -------------------------------------------------------------------------------------------

def _rim(C, d, R, K, n=40, span=2 * math.pi, oval=1.0, way=0.0, start=None):
    """Points along the rim (centre C, across d); oval: the long axis over the short one, the long one turned by *way*."""
    C, d, e, r = frame(C, d)
    ph = np.linspace(-span / 2, span / 2, n, endpoint=span < 6.28)
    x, y = R * math.sqrt(oval) * np.cos(ph), R / math.sqrt(oval) * np.sin(ph)
    c, s = math.cos(way), math.sin(way)
    return pix(C + (x * c - y * s)[:, None] * e + (x * s + y * c)[:, None] * r, K)


@pytest.mark.parametrize("half,lengths", [(12.0, (3.0, 50.0)), (-5.0, (6.0, 64.0))])
def test_8_the_length_along_a_cone(half, lengths):
    K, C, d = cam(1300, 900, 900), np.array([5.0, -28.0, 280.0]), (0.03, math.cos(0.5), math.sin(0.5))
    ed = tangent(C, d, 30.0, K, np.linspace(*lengths, 12), tau=math.tan(math.radians(half)))
    part = lf.surface_from_edges(ed, K, 30.0, rim_points=_rim(C, d, 30.0, K))
    assert part["kind"] == "cone" and part["half_angle_deg"] == pytest.approx(half, abs=1e-5)
    assert part["s_range_mm"] == pytest.approx(lengths, abs=1e-3)


# ---- 3. little of the rim seen; 9. an oval within what is allowed --------------------------------------------------------------------------

@pytest.mark.parametrize("half,span", [(6.0, 80.0), (-5.0, 80.0)])
def test_3_a_cone_with_little_of_its_rim_is_never_called_a_cylinder(half, span):
    K, C, d = cam(1100, 800, 800), np.array([-4.0, -26.0, 265.0]), (0.0, math.cos(0.45), math.sin(0.45))
    ed = tangent(C, d, 32.0, K, np.linspace(3, 55, 14), tau=math.tan(math.radians(half)))
    rim, kinds = _rim(C, d, 32.0, K, n=12, span=math.radians(span)), []
    for seed in range(25):
        rng = np.random.default_rng(seed)
        part = lf.surface_from_edges([e + rng.normal(0, 0.2, e.shape) for e in ed], K, 32.0, rim_points=rim + rng.normal(0, 0.2, rim.shape))
        kinds.append(part["kind"])
        assert part["kind"] != "unsure" or len(part["notes"]) > 2
    assert len(kinds) == 25 and "cylinder" not in kinds


@pytest.mark.parametrize("oval,tilt,given", [(3.95, 0.85, 4.0), (7.8, 0.6, 8.0)])
def test_9_an_oval_within_what_is_allowed_is_no_cone(oval, tilt, given):
    K, d = cam(1200, 900, 900), np.array([0.0, math.cos(tilt), math.sin(tilt)])
    A = np.array([0.0, 0.0, 270.0])
    ed = tangent(A, d, 31.0, K, np.linspace(-26, 30, 12))
    for way in (0.0, 0.5 * math.pi):
        part = lf.surface_from_edges(ed, K, 31.0, rim_points=_rim(A - 27 * d, d, 31.0, K, oval=1 + oval / 100, way=way), max_rim_oval_pct=given)
        assert part["kind"] == "unsure" and part["oval_equivalent_pct"] == pytest.approx(0.94 * oval, rel=0.08)   # the smallest that would do


# ---- 11. strong lens distortion ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("dist,x0", [((0.4, 0.0, 0.0, 0.0, 0.0), 260.0), ((0.3, 0.05, 0.002, -0.001, 0.02), -240.0)])
def test_11_strong_distortion_that_only_grows_is_taken_out(dist, x0):
    k1, k2, p1, p2, k3 = dist

    def bend(x, y):
        q = x * x + y * y
        c = 1 + k1 * q + k2 * q ** 2 + k3 * q ** 3
        return x * c + 2 * p1 * x * y + p2 * (q + 2 * x * x), y * c + p1 * (q + 2 * y * y) + 2 * p2 * x * y
    K, d = cam(500, 1600, 2600), np.array([0.05, 1.0, 0.1])
    A, d, *_ = frame((x0, 5.0, 230.0), d)
    can = lf.cylinder_from_edges(tangent(A, d, 20.0, K, np.linspace(-40, 40, 12), bend=bend), K, 20.0, dist=dist)
    assert can["distance_mm"] == pytest.approx(np.linalg.norm(A - (A @ d) * d), rel=1e-8)


def test_11_points_beyond_the_fold_are_still_refused():
    K = cam(500, 1000, 1000)
    ed = tangent((200, 0, 260), (0, 1, 0), 20.0, K, np.linspace(-40, 40, 9))
    with pytest.raises(ValueError, match="distortion"):
        lf.cylinder_from_edges(ed, K, 20.0, dist=(-0.5, 0, 0, 0))              # nothing bends further out than 0.54


# ---- 10. the same angles written another way ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("lo,hi,turn", [(-30, 30, 360), (-55, 20, -720)])
def test_10_angles_a_whole_turn_on_are_the_same(lo, hi, turn):
    K, rng = cam(900, 500, 600), np.random.default_rng(1)
    photo = rng.random((500, 600))
    kw = dict(mm_per_px=0.7, slant_range_mm=(60, 110))
    a, b = (lf.cone_flatten(photo, K, (0, -60, 280), (0, 1, 0), 35.0, phi_range_deg=(lo + t, hi + t), **kw) for t in (0, turn))
    assert np.array_equal(a["flags"], b["flags"]) and np.nanmax(np.abs(a["image"] - b["image"])) < 1e-8
    assert b["phi_deg"] == pytest.approx(a["phi_deg"] + turn, abs=1e-8)
    pics = [[lf.cylinder_flatten(photo, K, (0, 0, 260), (0, 1, 0), 30.0, mm_per_px=0.7, s_range_mm=(-15, 15),
                                 phi_range_deg=(lo - 25 + t, hi + 25 + t)) for _ in range(4)] for t in (0, turn)]
    a, b = (lf.cylinder_stitch(p, (0, 90, 180, 270)) for p in pics)
    assert (a["source"] >= 0).mean() > 0.95 and (a["source"] == b["source"]).mean() > 0.98


def test_10_a_sector_past_half_a_turn_of_the_flat_picture():
    """A wide cone's picture spans more than 180 degrees: the far end was taken for the near one."""
    K = cam(900, 600, 600)
    f = lf.cone_flatten(np.ones((600, 600)), K, (0, 0, 150), (0, 0.2, 1), 75.0, mm_per_px=1.0, slant_range_mm=(20, 40), phi_range_deg=(20, 330))
    seen = f["phi_deg"][(f["rho_mm"] > 20) & (f["rho_mm"] < 40)]
    assert seen.max() > 320 and seen.min() < 25


# ---- 4. narrow overlaps; 7. the sign of the turn ---------------------------------------------------------------------------------------------

def _around(turns, d, phi, R=28.0, wrong=None, H=26):
    """Flat pictures of a random print on a turning part; own ray casting; the front moves the way arc_mm grows by *turns*."""
    from scipy.ndimage import gaussian_filter, map_coordinates
    lp = 0.4
    W = int(round(2 * math.pi * R / lp))
    lab = gaussian_filter(np.random.default_rng(8).random((150, W)), 1.5, mode="wrap")
    lab = (lab - lab.min()) / np.ptp(lab)
    K, shape = cam(1000, 420, 420), (420, 420)
    A, d, n, r = frame((0, 0, 290.0), d)
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]].astype(float)
    ray = np.stack([(xx - K[0, 2]) / K[0, 0], (yy - K[1, 2]) / K[1, 1], np.ones(shape)], -1)
    u, w, o = ray @ n, ray @ r, float(A @ n)
    disc = (u * o) ** 2 - (u * u + w * w) * (o * o - R * R)
    t = (u * o - np.sqrt(np.maximum(disc, 0))) / (u * u + w * w)
    s, ph = t * (ray @ d) - A @ d, np.arctan2(t * w, t * u - o)
    out = []
    for turn in turns:
        c = (ph - math.radians(turn)) * R / lp
        img = np.where(disc > 0, map_coordinates(lab, [s / lp + 75, c], order=1, mode="grid-wrap"), 0.1)
        out.append(lf.cylinder_flatten(img, K, A, d, R, mm_per_px=lp, phi_range_deg=(-phi, phi), s_range_mm=(-H, H), max_obliquity_deg=85))
    return out


@pytest.mark.parametrize("n,phi", [(3, 61.0), (4, 46.0)])
def test_4_overlaps_too_narrow_to_check_are_said(n, phi):
    turns = np.arange(n) * 360.0 / n
    st = lf.cylinder_stitch(_around(turns + (np.arange(n) == 1) * 1.5, (0, 1, 0), phi), turns)
    assert len(st["overlaps"]) == n
    assert (st["source"] >= 0).all()
    assert all(p["shift_px"] is None and p["match"] is None and "only" in p["why_not"] for p in st["overlaps"])
    said = " ".join(st["notes"])
    assert "not checked between photos 0 and 1" in said and "against none of the others" in said


def test_4_a_photo_alone_is_named_and_narrow_parts_between_checked_photos_are_not():
    turns = np.array([0.0, 60, 120, 180, 240, 300])
    st = lf.cylinder_stitch(_around(turns, (0, 1, 0), 62.0), turns)               # 0 and 2 share 4 degrees, 0 and 1 share 64
    assert sum(p["shift_px"] is None for p in st["overlaps"]) > 0 and "not checked" not in " ".join(st["notes"])
    flats = _around([0.0, 60, 120, 200], (0, 1, 0), 40.5)
    st = lf.cylinder_stitch(flats, [0.0, 60, 120, 200])
    assert "the turn of photo 3 was checked against none" in " ".join(st["notes"])


@pytest.mark.parametrize("d,n", [((1, 0, 0), 5), ((0.95, 0.1, 0.25), 6)])
def test_7_the_front_of_a_lying_part_moves_up_for_a_positive_turn(d, n):
    turns = np.arange(n) * 360.0 / n
    A, a, front, r = frame((0, 0, 290.0), d)
    K = cam(1000, 420, 420)
    before, after = (pix(A + 28 * (math.cos(g) * front + math.sin(g) * r), K) for g in (0, 0.2))
    assert after[0] < before[0] - 10                                                # row: up
    flats = _around(turns, d, 58.0)
    good, bad = lf.cylinder_stitch(flats, turns), lf.cylinder_stitch(flats, -turns)
    assert len(good["overlaps"]) == n
    assert all(p["shift_px"] is not None and math.hypot(*p["shift_px"]) < 0.6 for p in good["overlaps"])
    assert "opposite sign" in " ".join(bad["notes"]) and "opposite sign" not in " ".join(good["notes"])
    assert "**up** in the photo" in lf.cylinder_stitch.__doc__


# ---- 14. photos of whole numbers go straight to the readers --------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind,word", [(np.uint8, "LOT 20-B"), (np.uint16, "https://example.org/7")])
def test_14_an_integer_photo_opened_flat_is_read_directly(kind, word):
    from fullseye import ledger as ops
    K, R, white = cam(1200, 520, 720), 30.0, np.iinfo(kind).max
    A, d, n, r = frame((0, 0, 220.0), (0, 1, 0.1))
    mod = 1.0 - np.asarray(ops.qr_encode(word)["modules"], float)
    yy, xx = np.mgrid[0:520, 0:720].astype(float)
    ray = np.stack([(xx - 360) / 1200, (yy - 260) / 1200, np.ones_like(xx)], -1)
    u, w, o = ray @ n, ray @ r, float(A @ n)
    disc = (u * o) ** 2 - (u * u + w * w) * (o * o - R * R)
    t = (u * o - np.sqrt(np.maximum(disc, 0))) / (u * u + w * w)
    i = np.floor((t * (ray @ d) - A @ d) / 1.1 + len(mod) / 2).astype(int)
    j = np.floor(R * np.arctan2(t * w, t * u - o) / 1.1 + len(mod) / 2).astype(int)
    ok = (disc > 0) & (i >= 0) & (j >= 0) & (i < len(mod)) & (j < len(mod))
    grey = np.where(ok, mod[i.clip(0, len(mod) - 1), j.clip(0, len(mod) - 1)], 1.0)
    photo = np.round(white * (0.1 + 0.8 * grey)).astype(kind)
    kw = dict(mm_per_px=0.16, s_range_mm=(-24, 24), phi_range_deg=(-65, 65))
    flat = lf.cylinder_flatten(photo, K, A, d, R, fill=1.0, max_obliquity_deg=60, **kw)
    assert (flat["flags"] == 3).any() or (flat["flags"] > 0).any()
    assert ops.qr_read(flat["image"])["text"] == word
    same = lf.cylinder_flatten(photo / white, K, A, d, R, fill=1.0, max_obliquity_deg=60, **kw)
    assert flat["image"] == pytest.approx(same["image"], abs=1e-12)
    cup = lf.cone_flatten(photo, K, (0, -100, 220), (0, 1, 0), 15.0, mm_per_px=0.5, slant_range_mm=(70, 120), fill=0.5)
    assert 0 <= cup["image"].min() and cup["image"].max() <= 1
    with pytest.raises(ValueError, match="white is 1.0"):
        lf.cylinder_flatten(photo, K, A, d, R, fill=float(white), **kw)


def test_6_seen_steeply_the_front_beyond_the_contact_lines_counts_too():
    """60 degrees from above the front between the edges' ends lies beyond the length where they touch: its scatter is covered."""
    K, R, t = cam(900, 900, 900), 10.0, math.radians(60)
    A, d, n, r = frame((0, 0, 100.0), (0.0, math.cos(t), -math.sin(t)))
    ed = tangent(A, d, R, K, np.linspace(-12, 12, 14))
    ray = np.array([[(c - 450) / 900, (v - 450) / 900, 1.0] for i in (0, 7, -1) for v, c in
                    (ed[0][i] + f * (ed[1][i] - ed[0][i]) for f in np.linspace(0.05, 0.95, 7))])

    def where(point, axis):
        X, a, m, q = frame(point, axis)
        u, w, o = ray @ m, ray @ q, X @ m
        k = (u * o - np.sign(u * o) * np.sqrt((u * o) ** 2 - (u * u + w * w) * (o * o - R * R))) / (u * u + w * w)
        return np.column_stack([(k[:, None] * ray - X) @ a, R * np.arctan2(k * w, k * u - o)])
    rng, moved, given = np.random.default_rng(2), [], []
    for _ in range(150):
        can = lf.cylinder_from_edges([e + rng.normal(0, 0.1, e.shape) for e in ed], K, R)
        now = where(can["axis_point_mm"], can["axis_dir_mm"])
        moved.append(now - now.mean(0))
        given.append(can["position_sd_mm"])
    worst = np.sqrt(np.var(moved, axis=0, ddof=1).sum(1)).max()
    assert 0.7 < worst / math.sqrt(np.mean(np.square(given))) < 1.15
