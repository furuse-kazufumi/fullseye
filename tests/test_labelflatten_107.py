"""Flattening a label on a cylinder from one photo (R107 E): truth from a rendered label."""
import math

import numpy as np
import pytest

import labelflatten

from labelflatten import (cylinder_flatten, cylinder_flatten_uncalibrated, cylinder_from_edges,
                          cylinder_label_render)

K = np.array([[1500.0, 0, 320], [0, 1500.0, 240], [0, 0, 1]])
R = 30.0


def outline(A, d, K, R, s_values=(-30.0, 0.0, 30.0)):
    """Exact outline edges as (row, col) points: the generators where the line of sight grazes the cylinder."""
    A = np.asarray(A, float)
    d = np.asarray(d, float) / np.linalg.norm(d)
    toc = -A - np.dot(-A, d) * d
    h = np.linalg.norm(toc)
    e1 = toc / h
    e2 = np.cross(d, e1)
    c = R / h
    edges = []
    for sgn in (1, -1):
        pts = []
        for s in s_values:
            P = A + s * d + R * (c * e1 + sgn * math.sqrt(1 - c * c) * e2)
            pts.append((K[1, 1] * P[1] / P[2] + K[1, 2], K[0, 0] * P[0] / P[2] + K[0, 2]))
        edges.append(np.array(pts))
    return edges


def checker(R, lp, height_mm=80.0, sq=2.0):
    H, W = int(height_mm / lp), int(round(2 * math.pi * R / lp))
    yy, xx = np.mgrid[0:H, 0:W]
    return (((yy * lp // sq) + (xx * lp // sq)) % 2).astype(float)


@pytest.mark.parametrize("d", [(0, 1, 0), (0, math.cos(0.3), -math.sin(0.3)), (math.sin(0.2), math.cos(0.2), 0)])
def test_axis_from_exact_edges(d):
    A = np.array([5.0, -3.0, 280.0])
    d = np.asarray(d, float) / np.linalg.norm(d)
    cy = cylinder_from_edges(outline(A, d, K, R), K, R)
    got_d = cy["axis_dir_mm"]
    assert abs(abs(np.dot(got_d, d)) - 1) < 1e-9
    # the returned point lies on the true axis
    w = cy["axis_point_mm"] - A
    assert np.linalg.norm(w - np.dot(w, d) * d) < 1e-6


def test_flat_picture_matches_label():
    A, d, lp = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0]), 0.2
    lab = checker(R, lp)
    img = cylinder_label_render(lab, lp, K, A, d, R, (480, 640))
    cy = cylinder_from_edges(outline(A, d, K, R), K, R)
    res = cylinder_flatten(img, K, cy["axis_point_mm"], cy["axis_dir_mm"], R, mm_per_px=lp,
                           phi_range_deg=(-60, 60), s_range_mm=(-30, 30))
    # the label's column for arc a is (a / R + pi) / (2 pi) * circumference / lp (render starts at -180 deg)
    arc, s = res["arc_mm"], res["s_mm"]
    col = ((arc / R + math.pi) * R) / lp
    row = (s + 40.0) / lp
    tru = lab[np.clip(np.floor(row).astype(int), 0, lab.shape[0] - 1)][:, np.clip(np.floor(col).astype(int), 0,
                                                                                    lab.shape[1] - 1)]
    ok = res["flags"] == 0
    assert ok.mean() > 0.9
    # squares of 2 mm: away from their edges the flat picture equals the label
    far = (np.abs((s[:, None] % 2.0) - 1.0) < 0.6) & (np.abs(((arc[None, :] + math.pi * R) % 2.0) - 1.0) < 0.6)
    assert np.mean(np.abs(res["image"] - tru)[ok & far] < 0.25) > 0.98


def test_flags_far_side_and_oblique():
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0])
    img = np.ones((480, 640))
    res = cylinder_flatten(img, K, A, d, R, mm_per_px=0.5, phi_range_deg=(-180, 180), s_range_mm=(-10, 10))
    phi = np.degrees(res["arc_mm"] / R)
    f = res["flags"][0]
    assert np.all(f[np.abs(phi) > 95] == 3)            # the far side is never seen
    assert np.all(f[np.abs(phi) < 40] == 0)
    assert np.all(f[(np.abs(phi) > 75) & (np.abs(phi) < 85)] >= 1)
    assert np.all(np.isnan(res["image"][res["flags"] == 3]))
    mid = np.argmin(np.abs(res["s_mm"]))
    assert np.all(res["obliquity_deg"][mid][np.abs(phi) < 1] < 1)


def test_lens_distortion_given_with_edge_points():
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0])
    dist = (-0.2, 0.0, 0.0, 0.0)
    # distort the exact outline points the way the lens would
    Kd = K
    edges = []
    for e in outline(A, d, K, R, s_values=np.linspace(-30, 30, 9)):
        y = (e[:, 0] - Kd[1, 2]) / Kd[1, 1]
        x = (e[:, 1] - Kd[0, 2]) / Kd[0, 0]
        r2 = x * x + y * y
        f = 1 + dist[0] * r2
        edges.append(np.column_stack([y * f * Kd[1, 1] + Kd[1, 2], x * f * Kd[0, 0] + Kd[0, 2]]))
    cy = cylinder_from_edges(edges, K, R, dist=dist)
    w = cy["axis_point_mm"] - A
    assert np.linalg.norm(w - np.dot(w, d) * d) < 1e-6
    cy0 = cylinder_from_edges(edges, K, R)
    w0 = cy0["axis_point_mm"] - A
    assert np.linalg.norm(w0 - np.dot(w0, d) * d) > 0.05     # ignoring the lens moves the axis


def test_wrong_radius_scales_lengths():
    """Outside the model's reach: a radius 2 % off moves the axis 2 % further and lengths scale with it."""
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0])
    cy = cylinder_from_edges(outline(A, d, K, R), K, R * 1.02)
    assert abs(cy["distance_mm"] / 260.0 - 1.02) < 1e-6


def test_uncalibrated_far_camera():
    Kf = np.array([[60000.0, 0, 320], [0, 60000.0, 240], [0, 0, 1]])
    A, d, lp = np.array([0.0, 0.0, 10000.0]), np.array([0.0, 1.0, 0.0]), 0.25
    lab = checker(R, lp)
    img = cylinder_label_render(lab, lp, Kf, A, d, R, (480, 640))
    edges = outline(A, d, Kf, R)
    res = cylinder_flatten_uncalibrated(img, edges, radius_mm=R, mm_per_px=lp)
    assert res["scale_known"]
    assert any("orthographic" in t for t in res["notes"])
    # where the flat picture's column comes from: x = R sin(phi) about the centre column
    rc = res["image_rc"]
    phi = res["arc_mm"] / R
    j = np.argmin(np.abs(phi - 0.5))
    i = rc.shape[1] // 2
    assert abs(abs(rc[1, i, j] - 320) - R * math.sin(phi[j]) * 60000 / 10000) < 0.5
    # same side as the calibrated opening: phi grows to the right
    assert rc[1, i, j] > 320
    res2 = cylinder_flatten_uncalibrated(img, edges)
    assert not res2["scale_known"] and any("radius" in t for t in res2["notes"])


def test_uncalibrated_notes_non_parallel_edges():
    edges = [np.array([[0.0, 100.0], [400.0, 110.0]]), np.array([[0.0, 300.0], [400.0, 290.0]])]
    res = cylinder_flatten_uncalibrated(np.zeros((400, 400)), edges, radius_mm=20)
    assert any("parallel" in t for t in res["notes"])


@pytest.mark.parametrize("kw", [dict(K=np.eye(2)), dict(radius_mm=0.0), dict(radius_mm=float("nan"))])
def test_refusals(kw):
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0])
    args = dict(edge_lines=outline(A, d, K, R), K=K, radius_mm=R)
    args.update(kw)
    with pytest.raises(ValueError):
        cylinder_from_edges(args["edge_lines"], args["K"], args["radius_mm"])


def test_refusals_edges_and_flatten():
    e = [(0, 10, 100, 10)]
    with pytest.raises(ValueError):
        cylinder_from_edges(e, K, R)
    with pytest.raises(ValueError):
        cylinder_from_edges([(0, 10, 100, 10), (0, 10, 100, 10)], K, R)
    with pytest.raises(ValueError):
        cylinder_from_edges([(0, 10, 0, 10), (0, 50, 100, 50)], K, R)
    img = np.zeros((480, 640))
    with pytest.raises(ValueError):
        cylinder_flatten(img, K, [0, 0, 260], [0, 1, 0], R, mm_per_px=0.0)
    with pytest.raises(ValueError):
        cylinder_flatten(img, K, [0, 0, 260], [0, 1, 0], R, mm_per_px=0.5, max_obliquity_deg=95)
    with pytest.raises(ValueError):
        cylinder_flatten(img, K, [0, 0, 260], [0, 0, 1], R, mm_per_px=0.5)   # the camera on the axis
    with pytest.raises(ValueError):
        cylinder_flatten(img, K, [0, 0, 260], [0, 1, 0], R, mm_per_px=0.5, phi_range_deg=(10, -10))


# second round: a cone told from a cylinder by a rim, opened flat; photos joined round a turn

def cone_outline(A, d, K, R, tau, rows=np.linspace(-30.0, 30.0, 9)):
    """Exact outline of a cone (radius R + s tau along d from A) as (row, col) points: the generators through
    the apex that the line of sight grazes."""
    A = np.asarray(A, float)
    d = np.asarray(d, float) / np.linalg.norm(d)
    V = A - (R / tau) * d
    toc = -V - np.dot(-V, d) * d
    e1 = toc / np.linalg.norm(toc)
    e2 = np.cross(d, e1)
    h = np.linalg.norm(toc)
    dv = abs(np.dot(-V, d))
    al = math.atan(abs(tau))
    # the generator V + t (cos(al) d' + sin(al) u(phi)) is grazed when the camera lies in its tangent plane
    dd = d if tau > 0 else -d
    sgn = np.sign(np.dot(-V, dd))
    c = math.tan(al) * dv * sgn / h
    edges = []
    for side in (1, -1):
        u = c * e1 + side * math.sqrt(max(1 - c * c, 0)) * e2
        g = math.cos(al) * dd + math.sin(al) * u
        pts = []
        for s in rows:
            t = (np.dot(A - V, dd) + s * np.dot(d, dd)) / math.cos(al)
            P = V + t * g
            pts.append((K[1, 1] * P[1] / P[2] + K[1, 2], K[0, 0] * P[0] / P[2] + K[0, 2]))
        edges.append(np.array(pts))
    return edges


def rim_points(A, d, K, Rr, s, n=36):
    A = np.asarray(A, float)
    d = np.asarray(d, float) / np.linalg.norm(d)
    toc = -A - np.dot(-A, d) * d
    e1 = toc / np.linalg.norm(toc)
    e2 = np.cross(d, e1)
    ph = np.linspace(-math.pi, math.pi, n, endpoint=False)
    P = A + s * d + Rr * (np.cos(ph)[:, None] * e1 + np.sin(ph)[:, None] * e2)
    return np.column_stack([K[1, 1] * P[:, 1] / P[:, 2] + K[1, 2], K[0, 0] * P[:, 0] / P[:, 2] + K[0, 2]])


TILT = (0.0, math.cos(0.4), math.sin(0.4))       # seen from above: the top end is nearer, its rim seen whole


@pytest.mark.parametrize("deg", [1.0, -2.0])
def test_cone_told_from_cylinder_and_opened(deg):
    from labelflatten import cone_flatten, surface_from_edges
    A, d = np.array([0.0, 0.0, 260.0]), np.array(TILT)
    tau = math.tan(math.radians(deg))
    edges = cone_outline(A, d, K, R, tau)
    Rr = R - 30 * tau
    r = surface_from_edges(edges, K, Rr, rim_points=rim_points(A, d, K, Rr, -30.0))
    assert r["kind"] == "cone"
    assert abs(r["half_angle_deg"] - deg) < 0.02
    V = A - (R / tau) * d
    assert np.linalg.norm(r["apex_mm"] - V) < 0.02 * np.linalg.norm(V - A)
    fl = cone_flatten(np.zeros((480, 640)), K, r["apex_mm"], r["opening_dir"], abs(r["half_angle_deg"]),
                      mm_per_px=0.5, slant_range_mm=(np.linalg.norm(A - V) - 20, np.linalg.norm(A - V) + 20))
    ok = fl["flags"] == 0
    assert ok.mean() > 0.2
    # distances from the apex on the flat picture equal the surface's (no stretch)
    v, u = fl["image_rc"]
    ray = np.stack([(u - K[0, 2]) / K[0, 0], (v - K[1, 2]) / K[1, 1], np.ones_like(u)], -1)
    # the surface point where the ray meets the true cone: compare its slant distance with rho
    dd = d if tau > 0 else -d
    al = math.atan(abs(tau))
    w0 = -V
    p_, q_ = ray @ dd, np.dot(w0, dd)
    a_ = np.sum(ray * ray, -1) - p_ ** 2 / math.cos(al) ** 2
    b_ = 2 * (ray @ w0 - p_ * q_ / math.cos(al) ** 2)
    c_ = np.dot(w0, w0) - q_ ** 2 / math.cos(al) ** 2
    t = (-b_ - np.sqrt(np.maximum(b_ * b_ - 4 * a_ * c_, 0))) / (2 * a_)
    X = t[..., None] * ray
    rho_t = np.linalg.norm(X - V, axis=-1)
    assert np.percentile(np.abs(rho_t - fl["rho_mm"])[ok], 95) < 0.15


def test_cylinder_with_rim_stays_a_cylinder_and_notes_scale():
    from labelflatten import surface_from_edges
    A, d = np.array([0.0, 0.0, 260.0]), np.array(TILT)
    r = surface_from_edges(outline(A, d, K, R, s_values=np.linspace(-30, 30, 9)), K, R,
                           rim_points=rim_points(A, d, K, R, -30.0))
    assert r["kind"] == "cylinder" and abs(r["half_angle_deg"]) < 0.02
    assert any("radius sets the scale" in t for t in r["notes"])
    r0 = surface_from_edges(outline(A, d, K, R), K, R)
    assert any("cannot be told from a cylinder" in t for t in r0["notes"])


def test_stitch_four_photos_round_a_turn():
    from labelflatten import cylinder_stitch
    A, d, lp = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0]), 0.25
    lab = checker(R, lp)
    flats = []
    turns = (0.0, 90.0, 180.0, 270.0)
    for turn in turns:
        img = cylinder_label_render(lab, lp, K, A, d, R, (480, 640), phi0_label_deg=-180.0 + turn)
        flats.append(cylinder_flatten(img, K, A, d, R, mm_per_px=lp, phi_range_deg=(-90, 90), s_range_mm=(-20, 20)))
    st = cylinder_stitch(flats, turns)
    assert np.all(st["source"] >= 0) and np.all(st["flags"] == 0)
    assert st["overlap_rms"] < 0.15
    # the joined turn equals the label (label column for arc a: (a + pi R) / lp)
    arc = st["arc_mm"]
    col = np.floor((arc + math.pi * R) / lp).astype(int) % lab.shape[1]
    row = np.floor((st["s_mm"] + 40.0) / lp).astype(int)
    tru = lab[row][:, col]
    far = (np.abs((st["s_mm"][:, None] % 2.0) - 1.0) < 0.6) & (np.abs(((arc[None] + math.pi * R) % 2.0) - 1.0) < 0.6)
    assert np.mean(np.abs(st["image"] - tru)[far] < 0.25) > 0.98
    with pytest.raises(ValueError):
        cylinder_stitch(flats[:1], turns[:1])


def test_edge_scatter_gives_position_sd_and_note():
    A = np.array([0.0, 0.0, 280.0])
    d = np.array([0.0, math.cos(0.4), -math.sin(0.4)])
    exact = outline(A, d, K, R, s_values=tuple(np.linspace(-30, 30, 15)))
    cy = cylinder_from_edges(exact, K, R)
    assert cy["position_sd_mm"] < 1e-6
    assert not any("fix the axis only" in t for t in cy["notes"])
    assert any("radius given sets the scale" in t for t in cy["notes"])
    rng = np.random.default_rng(1)
    noisy = [e + rng.normal(0, 1.5, e.shape) * [0, 1] for e in exact]
    cy = cylinder_from_edges(noisy, K, R)
    assert cy["position_sd_mm"] > 0.005 * R
    assert any("fix the axis only" in t for t in cy["notes"])
    # two points per edge: nothing to tell the scatter by
    cy = cylinder_from_edges([e[[0, -1]] for e in exact], K, R)
    assert cy["position_sd_mm"] is None


# PC check (round 183): the flat picture is what one sees from outside, not its mirror image

def _corner_photo(A, d, axis_down, mark_right):
    """A photo with one bright spot on the cylinder: *axis_down* mm down the axis, *mark_right* mm to the right as
    seen by the camera. Written without the module's own frame."""
    toc = -A - np.dot(-A, d) * d
    n = toc / np.linalg.norm(toc)
    right = np.array([1.0, 0, 0]) if abs(d[1]) > abs(d[0]) else np.array([0, -1.0, 0])   # lying: down the axis = right
    P = A + axis_down * d + R * (math.cos(mark_right / R) * n + math.sin(mark_right / R) * right)
    r, c = K[1, 1] * P[1] / P[2] + K[1, 2], K[0, 0] * P[0] / P[2] + K[0, 2]
    v, u = np.mgrid[0:480, 0:640]
    return np.exp(-((v - r) ** 2 + (u - c) ** 2) / 18.0)


@pytest.mark.parametrize("d", [(0.0, 1.0, 0.0), (1.0, 0.0, 0.0)])
def test_flat_picture_is_not_mirrored(d):
    A, d = np.array([0.0, 0.0, 260.0]), np.array(d)
    img = _corner_photo(A, d, 10.0, 15.0)
    edges = outline(A, d, K, R)
    cy = cylinder_from_edges(edges, K, R)
    for fl in (cylinder_flatten(img, K, cy["axis_point_mm"], cy["axis_dir_mm"], R, mm_per_px=0.5, s_range_mm=(-25, 25)),
               cylinder_flatten_uncalibrated(img, edges, radius_mm=R, mm_per_px=0.5)):
        i, j = np.unravel_index(np.nanargmax(fl["image"]), fl["image"].shape)
        assert fl["s_mm"][i] == pytest.approx(10.0, abs=2.0)
        assert fl["arc_mm"][j] == pytest.approx(15.0, abs=2.0)


@pytest.mark.parametrize("tip", [1e-3, -1e-3])
def test_lying_cylinder_is_not_turned_round_by_noise(tip):
    A, d = np.array([0.0, 0.0, 260.0]), np.array([math.cos(tip), math.sin(tip), 0.0])
    assert cylinder_from_edges(outline(A, d, K, R), K, R)["axis_dir_mm"][0] > 0.99


@pytest.mark.parametrize("down", [1.0, -1.0])
def test_opened_cone_is_upright_and_not_mirrored(down):
    from labelflatten import cone_flatten
    A, al = np.array([0.0, 0.0, 260.0]), math.radians(8.0)
    a = np.array([0.0, down, 0.0])
    V = A - R / math.tan(al) * a
    slant = math.hypot(R / math.tan(al), R)
    # 10 mm down the photo and to the right on the surface, by hand
    h = R / math.tan(al) + 10.0 * down
    r_ = h * math.tan(al)
    ph = 0.4
    P = V + h * a + r_ * (math.cos(ph) * np.array([0, 0, -1.0]) + math.sin(ph) * np.array([1.0, 0, 0]))
    r, c = K[1, 1] * P[1] / P[2] + K[1, 2], K[0, 0] * P[0] / P[2] + K[0, 2]
    v, u = np.mgrid[0:480, 0:640]
    fl = cone_flatten(np.exp(-((v - r) ** 2 + (u - c) ** 2) / 18.0), K, V, a, 8.0, mm_per_px=0.5,
                      slant_range_mm=(slant - 25, slant + 25))
    i, j = np.unravel_index(np.nanargmax(fl["image"]), fl["image"].shape)
    assert fl["x_mm"][j] == pytest.approx(h / math.cos(al) * math.sin(ph * math.sin(al)), abs=1.0)
    assert fl["y_mm"][i] == pytest.approx(down * h / math.cos(al) * math.cos(ph * math.sin(al)), abs=1.0)
    assert fl["phi_deg"][i, j] == pytest.approx(math.degrees(ph), abs=2.0)


def test_distortion_of_the_calibration_op_is_taken_as_it_is():
    """camera_calibration_lm returns five numbers (k1, k2, p1, p2, k3)."""
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0])
    k5 = np.array([-0.2, 0.05, 1e-3, -2e-3, 0.5])
    edges = []
    for e in outline(A, d, K, R, s_values=np.linspace(-30, 30, 9)):
        x, y = (e[:, 1] - 320) / 1500, (e[:, 0] - 240) / 1500
        r2 = x * x + y * y
        f = 1 + k5[0] * r2 + k5[1] * r2 ** 2 + k5[4] * r2 ** 3
        xd = x * f + 2 * k5[2] * x * y + k5[3] * (r2 + 2 * x * x)
        yd = y * f + k5[2] * (r2 + 2 * y * y) + 2 * k5[3] * x * y
        edges.append(np.column_stack([yd * 1500 + 240, xd * 1500 + 320]))
    cy = cylinder_from_edges(edges, K, R, dist=k5)
    assert np.linalg.norm(np.cross(cy["axis_point_mm"] - A, d)) < 1e-5
    fl = cylinder_flatten(np.ones((480, 640)), K, A, d, R, mm_per_px=0.5, dist=k5, s_range_mm=(-10, 10))
    assert np.mean(fl["flags"] == 0) > 0.5
    for bad in ((0.1, 0.2), (0.1, 0, 0, float("nan")), "k1"):
        with pytest.raises(ValueError, match="dist must be"):
            cylinder_from_edges(edges, K, R, dist=bad)


def test_points_outside_the_view_do_not_fold_back_into_the_photo():
    """A barrel distortion polynomial runs backwards far out; the surface there is not in the photo."""
    Kw = np.array([[300.0, 0, 320], [0, 300.0, 240], [0, 0, 1]])
    A, d = np.array([0.0, 0.0, 100.0]), np.array([0.0, 1.0, 0.0])
    fl = cylinder_flatten(np.ones((480, 640)), Kw, A, d, R, mm_per_px=1.0, phi_range_deg=(-20, 20),
                          s_range_mm=(-200, 200), dist=(-0.35, 0, 0, 0))
    far = np.abs(fl["s_mm"]) > 80                       # beyond 48 degrees off the middle: the photo ends at 43
    assert np.all(fl["flags"][far] == 3)


def test_default_range_covers_the_seen_part_and_goes_into_the_next_op():
    """Seen steeply, the axis point nearest the camera is far outside the photo; the default range must still be the
    part in the photo, and the picture has no NaN, so the readers take it."""
    from barcode1d import Barcode1DError, read_barcode1d
    d = np.array([0.0, math.cos(math.radians(50)), -math.sin(math.radians(50))])
    A = np.array([0.0, 0.0, 260.0])
    near = A - np.dot(A, d) * d                            # what cylinder_from_edges returns
    fl = cylinder_flatten(np.random.default_rng(0).random((480, 640)), K, near, d, R, mm_per_px=0.3)
    assert np.mean(fl["flags"] != 3) > 0.9
    part = fl["image"][20:-20, 60:-60]
    assert np.all(np.isfinite(part))
    full = cylinder_flatten(np.ones((480, 640)), K, near, d, R, mm_per_px=0.3, phi_range_deg=(-90, 90), fill=0.5)
    assert np.all(np.isfinite(full["image"])) and np.any(full["flags"] == 3)
    with pytest.raises(Barcode1DError, match="none of"):          # looked for bars, did not refuse the input
        read_barcode1d(full["image"] + np.linspace(0, 0.1, full["image"].shape[1]))
    with pytest.raises(ValueError, match="not in the photo"):
        cylinder_flatten(np.ones((480, 640)), K, [500.0, 0, 260], [0, 1, 0], R, mm_per_px=0.5)


def test_detail_marks_where_the_photo_is_too_coarse_whatever_the_flat_pixel():
    """1500 px focal length at 230 mm: 6.5 photo px per mm at the front, times cos(obliquity) round the side."""
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0])
    share = []
    for mm in (0.1, 0.4):
        fl = cylinder_flatten(np.ones((480, 640)), K, A, d, R, mm_per_px=mm, detail_mm=0.4, s_range_mm=(-5, 5))
        i = len(fl["s_mm"]) // 2
        first = np.degrees(np.abs(fl["arc_mm"][fl["flags"][i] == 2]).min() / R)
        # by hand: 2 px across 0.4 mm = 5 px/mm = 1500 / z * cos(obliquity)
        th = np.radians(np.arange(0, 70, 0.01))
        z, x = 260 - R * np.cos(th), R * np.sin(th)
        dens = 1500 * (np.cos(th) * z - np.sin(th) * x) / z ** 2
        assert first == pytest.approx(math.degrees(th[np.argmax(dens < 5)]), abs=1.0)
        assert fl["photo_px_per_mm"][i, len(fl["arc_mm"]) // 2] == pytest.approx(1500 / 230, rel=0.01)
        share.append(np.mean(fl["flags"] == 2))
    assert share[0] == pytest.approx(share[1], abs=0.03)
    assert any("flag 2" in t for t in fl["notes"])


def _noisy(edges, rng, sd):
    return [e + np.column_stack([np.zeros(len(e)), rng.normal(0, sd, len(e))]) for e in edges]


def test_a_few_wrong_edge_points_are_left_out_and_said():
    A, d = np.array([0.0, 0.0, 260.0]), np.array(TILT)
    d = d / np.linalg.norm(d)
    rng = np.random.default_rng(4)
    ed = _noisy(outline(A, d, K, R, s_values=np.linspace(-30, 30, 20)), rng, 0.2)
    clean = cylinder_from_edges(ed, K, R)
    ed[0][3, 1] += 15
    ed[0][11, 1] += 9
    ed[1][17, 1] -= 20
    cy = cylinder_from_edges(ed, K, R)
    assert cy["edge_points_used"] == ((18, 20), (19, 20))
    assert np.linalg.norm(np.cross(cy["axis_dir_mm"], clean["axis_dir_mm"])) < 1e-3
    assert cy["position_sd_mm"] < 2 * clean["position_sd_mm"]
    assert any("left out" in t for t in cy["notes"])
    assert not any("left out" in t for t in clean["notes"])


def test_the_order_of_the_edge_points_does_not_matter():
    A, d = np.array([0.0, 0.0, 260.0]), np.array(TILT)
    ed = _noisy(outline(A, d, K, R, s_values=np.linspace(-30, 30, 12)), np.random.default_rng(5), 0.5)
    a = cylinder_from_edges(ed, K, R)
    b = cylinder_from_edges([ed[0][::-1], ed[1][np.random.default_rng(6).permutation(12)]], K, R)
    assert a["position_sd_mm"] == pytest.approx(b["position_sd_mm"], rel=1e-6)
    assert a["s_range_mm"] == pytest.approx(b["s_range_mm"], rel=1e-6)


def test_neighbours_that_err_together_make_the_sd_larger():
    """200 points with a wavy error over about 10 points say no more than about 20 independent ones."""
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0])
    ed = outline(A, d, K, R, s_values=np.linspace(-30, 30, 200))
    sds, errs = [], []
    for seed in range(12):
        rng = np.random.default_rng(seed)
        out = []
        for e in ed:
            z = np.convolve(rng.normal(0, 1, 209), np.ones(10) / math.sqrt(10), "valid")
            out.append(e + np.column_stack([np.zeros(200), z]))
        c = cylinder_from_edges(out, K, R)
        sds.append(c["position_sd_mm"])
        errs.append(np.linalg.norm(np.cross(c["axis_dir_mm"], d)))
    ref = cylinder_from_edges(_noisy(ed, np.random.default_rng(0), 1.0), K, R)["position_sd_mm"]
    assert 2.0 < np.median(sds) / ref < 4.5                 # sqrt(10) = 3.2


def test_what_the_edges_cover_and_what_the_focal_length_does():
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, math.cos(1.0), -math.sin(1.0)])
    cy = cylinder_from_edges(outline(A, d, K, R, s_values=np.linspace(-20, 12, 9)), K, R)
    s0 = float(np.dot(A - cy["axis_point_mm"], d))
    assert cy["s_range_mm"] == pytest.approx((s0 - 20, s0 + 12), abs=1.0)
    assert cy["focal_1pct_mm"] > 0.005 * R and any("focal length" in t for t in cy["notes"])
    assert cylinder_from_edges([e[[0, -1]] for e in outline(A, d, K, R)], K, R)["position_sd_mm"] is None


def test_a_cylinder_with_an_oval_rim_is_not_called_a_cone():
    """3 % longer one way: before, 18 of 20 were called a cone with no word about it."""
    from labelflatten import surface_from_edges
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, math.cos(0.7), math.sin(0.7)])
    n = (-A + np.dot(A, d) * d) / np.linalg.norm(-A + np.dot(A, d) * d)
    right = np.array([1.0, 0, 0])
    ph = np.linspace(-math.pi, math.pi, 40, endpoint=False)
    seen = {}
    for oval in (0.0, 0.03):
        P = A - 30 * d + R * ((1 + oval) * np.cos(ph)[:, None] * n + np.sin(ph)[:, None] * right)
        rp = np.column_stack([1500 * P[:, 1] / P[:, 2] + 240, 1500 * P[:, 0] / P[:, 2] + 320])
        got = []
        for seed in range(12):
            rng = np.random.default_rng(seed)
            ed = _noisy(outline(A, d, K, R, s_values=np.linspace(-30, 30, 15)), rng, 0.15)
            got.append(surface_from_edges(ed, K, R, rim_points=rp + rng.normal(0, 0.15, rp.shape)))
        seen[oval] = got
    assert all(r["kind"] == "unsure" and any("longer one way" in t for t in r["notes"]) or
               r["kind"] == "cylinder" and abs(r["half_angle_deg"]) < 0.1 for r in seen[0.03])
    assert np.median([r["oval_equivalent_pct"] for r in seen[0.03]]) == pytest.approx(3.0, abs=0.4)
    assert sum(r["kind"] == "cylinder" for r in seen[0.0]) >= 11
    # known to be round within 2 %: then it is a cone
    r = surface_from_edges(ed, K, R, rim_points=rp, max_rim_oval_pct=2.0)
    assert r["kind"] == "cone" and any("moves the half angle" in t for t in r["notes"])


def test_a_real_cone_is_not_refused():
    """The rim's own uncertainty counts when the two edges are compared: before, 4 of 20 cones of 3 degrees were
    'unsure' because the edges seemed to disagree."""
    from labelflatten import surface_from_edges
    A, d = np.array([0.0, 0.0, 260.0]), np.array(TILT)
    tau = math.tan(math.radians(3.0))
    Rr, kinds = R - 30 * tau, []
    for seed in range(40):
        rng = np.random.default_rng(seed)
        ed = _noisy(cone_outline(A, d, K, R, tau, rows=np.linspace(-30, 30, 15)), rng, 0.3)
        rp = rim_points(A, d, K, Rr, -30.0)
        kinds.append(surface_from_edges(ed, K, Rr, rim_points=rp + rng.normal(0, 0.3, rp.shape))["kind"])
    assert kinds.count("cone") >= 38 and "cylinder" not in kinds


@pytest.mark.parametrize("deg", [-8.0, -4.0, 6.0])
@pytest.mark.parametrize("tilt", [15.0, 40.0])
def test_a_cup_seen_from_above_is_read_the_right_way_round(deg, tilt):
    """Wide at the top, narrow at the bottom: the edges alone look like a part tipped the other way, and the rim was
    fitted that way too (a cup of -8 degrees read as +3.2)."""
    from labelflatten import surface_from_edges
    t = math.radians(tilt)
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, math.cos(t), math.sin(t)])
    tau = math.tan(math.radians(deg))
    Rr = R - 30 * tau
    rng = np.random.default_rng(1)
    ed = _noisy(cone_outline(A, d, K, R, tau, rows=np.linspace(-25, 30, 15)), rng, 0.1)
    r = surface_from_edges(ed, K, Rr, rim_points=rim_points(A, d, K, Rr, -30.0) + rng.normal(0, 0.1, (36, 2)))
    assert r["kind"] == "cone" and r["half_angle_deg"] == pytest.approx(deg, abs=0.1)


def test_a_slightly_oval_rim_leaves_a_cylinder_a_cylinder():
    """1 % longer along a slanted direction: the two edges differ a little, which is no reason to be unsure, and the
    axis stays the edges'."""
    from labelflatten import surface_from_edges
    A, d = np.array([0.0, 0.0, 260.0]), np.array(TILT)
    n = (-A + np.dot(A, d) * d) / np.linalg.norm(-A + np.dot(A, d) * d)
    ph = np.linspace(-math.pi, math.pi, 40, endpoint=False)
    rr = R * (1 + 0.01 * np.cos(ph - math.pi / 4) ** 2)
    P = A - 30 * d + (rr * np.cos(ph))[:, None] * n + (rr * np.sin(ph))[:, None] * np.array([1.0, 0, 0])
    rp = np.column_stack([1500 * P[:, 1] / P[:, 2] + 240, 1500 * P[:, 0] / P[:, 2] + 320])
    r = surface_from_edges(outline(A, d, K, R, s_values=np.linspace(-30, 30, 15)), K, R, rim_points=rp)
    assert r["kind"] == "cylinder"
    assert np.linalg.norm(np.cross(r["axis_dir_mm"], d)) < 1e-6


def test_a_far_rim_seen_whole_is_not_called_a_cone_for_sure():
    """Glass: all of the far rim shows. The picture is also that of a cone seen into its rim."""
    from labelflatten import surface_from_edges
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, math.cos(0.4), -math.sin(0.4)])
    ed = _noisy(outline(A, d, K, R, s_values=np.linspace(-30, 30, 15)), np.random.default_rng(0), 0.1)
    rp = rim_points(A, d, K, R, -30.0)
    r = surface_from_edges(ed, K, R, rim_points=rp + np.random.default_rng(1).normal(0, 0.1, rp.shape))
    assert r["kind"] == "unsure" and any("glass" in t for t in r["notes"])
    front = rp[np.abs(np.linspace(-180, 180, 36, endpoint=False)) < 85]          # the half that shows on a can
    r = surface_from_edges(ed, K, R, rim_points=front + np.random.default_rng(1).normal(0, 0.1, front.shape))
    assert r["kind"] == "cylinder"


def _turned(lab, lp, turns, shade=1.0):
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, 1.0, 0.0])
    out = []
    for i, turn in enumerate(turns):
        img = cylinder_label_render(lab, lp, K, A, d, R, (480, 640), phi0_label_deg=-180.0 + turn)
        out.append(cylinder_flatten(img * shade ** i, K, A, d, R, mm_per_px=lp, phi_range_deg=(-90, 90),
                                    s_range_mm=(-15, 15)))
    return out


@pytest.mark.parametrize("contrast", [0.8, 0.05])
def test_a_wrong_turn_is_measured_whatever_the_contrast(contrast):
    from labelflatten import cylinder_stitch
    lp, turns = 0.25, (0.0, 90.0, 180.0, 270.0)
    rng = np.random.default_rng(2)
    H, W = int(80 / lp), int(round(2 * math.pi * R / lp))
    lab = 0.5 + contrast * (np.kron(rng.random((H // 6 + 1, W // 6 + 1)), np.ones((6, 6)))[:H, :W] - 0.5)
    flats = _turned(lab, lp, turns, shade=0.8)
    good = cylinder_stitch(flats, turns)
    assert len(good["overlaps"]) == 4
    assert all(math.hypot(*p["shift_px"]) < 0.8 for p in good["overlaps"])
    assert not any("do not lie" in t for t in good["notes"])
    bad = cylinder_stitch(flats, (0.0, 91.0, 180.0, 270.0))
    named = [t for t in bad["notes"] if "do not lie" in t]
    assert len(named) == 2                                              # photo 1 against 0 and against 2
    p01 = next(p for p in bad["overlaps"] if p["photos"] == (0, 1))
    assert p01["turn_off_deg"] == pytest.approx(1.0, abs=0.1)
    assert abs(p01["shift_mm"][1]) == pytest.approx(math.radians(1) * R, abs=0.05)


def test_turns_that_cannot_be_checked_are_said():
    from labelflatten import cylinder_stitch
    lp, turns = 0.25, (0.0, 90.0, 180.0, 270.0)
    W = int(round(2 * math.pi * R / lp))
    for lab, why in ((np.full((320, W), 0.6), "nothing to compare"), (checker(R, lp), "repeats")):
        st = cylinder_stitch(_turned(lab, lp, turns), turns)
        assert all(p["shift_px"] is None and why in p["why_not"] for p in st["overlaps"])
        assert any("were not checked" in t for t in st["notes"])
    with pytest.raises(ValueError, match="turns_deg"):
        cylinder_stitch(_turned(lab, lp, turns[:2]), (0.0, float("nan")))


def test_bars_tell_the_turn_but_not_the_shift_along_them():
    from labelflatten import cylinder_stitch
    lp, turns = 0.25, (0.0, 90.0, 180.0, 270.0)
    W = int(round(2 * math.pi * R / lp))
    bars = np.repeat(np.random.default_rng(3).integers(0, 2, W // 4 + 1), 4)[:W].astype(float)
    flats = _turned(np.tile(bars, (320, 1)), lp, turns)
    st = cylinder_stitch(flats, (0.0, 92.0, 180.0, 270.0))
    p = st["overlaps"][0]
    assert math.isnan(p["shift_px"][0]) and p["turn_off_deg"] == pytest.approx(2.0, abs=0.15)
    assert any("do not lie" in t for t in st["notes"])
    st = cylinder_stitch(flats, (0.0, 90.0 + 9.0, 180.0, 270.0), search_deg=5.0)
    assert st["overlaps"][0]["shift_px"] is None                        # past the search: not a made-up number


def test_a_range_that_misses_the_photo_is_refused_and_a_partly_missing_one_is_told():
    K = [[1500, 0, 320], [0, 1500, 240], [0, 0, 1]]
    photo = np.random.default_rng(0).random((480, 640))
    with pytest.raises(ValueError, match="s_range_mm"):
        cylinder_flatten(photo, K, (0, 0, 260), (0, 1, 0), 30.0, mm_per_px=0.5, s_range_mm=(80, 120))
    part = cylinder_flatten(photo, K, (0, 0, 260), (0, 1, 0), 30.0, mm_per_px=0.5, s_range_mm=(20, 60))
    assert any("not in the photo" in n and "s_range_mm" in n for n in part["notes"])
    whole = cylinder_flatten(photo, K, (0, 0, 260), (0, 1, 0), 30.0, mm_per_px=0.5, s_range_mm=(-20, 20))
    assert not any("not in the photo" in n for n in whole["notes"])
    with pytest.raises(ValueError, match="slant_range_mm"):
        labelflatten.cone_flatten(photo, K, (0, 250, 260), (0, -1, 0), 7.0, mm_per_px=0.5, slant_range_mm=(20, 60))


def test_limits_of_the_label_ops_change_the_answer():
    """The parameters that the ledger probe cannot see (tools/ledger_gaps.py)."""
    from labelflatten import cylinder_stitch, surface_from_edges
    A, d = np.array([0.0, 0.0, 260.0]), np.array([0.0, math.cos(0.7), math.sin(0.7)])

    def kind(half, **kw):
        tau = math.tan(math.radians(half))
        rng = np.random.default_rng(1)
        ed = _noisy(cone_outline(A, d, K, R, tau, rows=np.linspace(-30, 30, 15)), rng, 0.1)
        rp = rim_points(A, d, K, R - 30 * tau, -30.0)
        return surface_from_edges(ed, K, R - 30 * tau, rim_points=rp + rng.normal(0, 0.1, rp.shape), **kw)["kind"]
    assert kind(3.0) == "cone" and kind(3.0, cone_sd=1e4) != "cone"
    assert kind(0.2) == "unsure" and kind(0.2, max_rim_oval_pct=0.0) == "cone"
    assert kind(0.2, min_half_angle_deg=0.4) == "cylinder"
    lp, turns = 0.25, (0.0, 90.0, 180.0, 270.0)
    H, W = int(80 / lp), int(round(2 * math.pi * R / lp))
    lab = np.kron(np.random.default_rng(2).random((H // 6 + 1, W // 6 + 1)), np.ones((6, 6)))[:H, :W]
    flats = _turned(lab, lp, turns)
    wrong = (0.0, 94.0, 180.0, 270.0)
    assert any("do not lie" in t for t in cylinder_stitch(flats, wrong)["notes"])
    assert not any("do not lie" in t for t in cylinder_stitch(flats, wrong, max_shift_px=20.0)["notes"])
    assert cylinder_stitch(flats, wrong)["overlaps"][0]["shift_px"] is not None
    assert cylinder_stitch(flats, wrong, search_deg=2.0)["overlaps"][0]["shift_px"] is None
