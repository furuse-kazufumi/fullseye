# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""1.4.6: mixed windings are settled and announced, half missing Kalman rows are announced, calibration returns K.

1.4.6: 向きの混ざった網は揃えてから測り、知らせる。Kalman の一部だけの欠測を知らせる。較正は K も返す。
"""
import itertools
import warnings

import numpy as np
import pytest

import balltrack
import calib
import driveterrain
import flow
import mathestimation
import measure
import mesh_props
import meshrepair

V = np.array(list(itertools.product((-1.0, 1.0), repeat=3)))
F = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1],
              [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
REL = 2.3e-10


def _turn(faces, which):
    out = faces.copy()
    out[which] = out[which][:, ::-1]
    return out


def _two(shift, scale, inner):
    return np.r_[V, V * scale + shift], np.r_[F, inner + 8]


def _quiet(call, *args, **kw):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        return call(*args, **kw)


def _close(got, want, size=1.0):
    assert got["volume"] == pytest.approx(want["volume"], rel=REL) and got["mass"] == pytest.approx(want["mass"], rel=REL)
    np.testing.assert_allclose(got["com"], want["com"], rtol=0, atol=1e-9 * size)
    np.testing.assert_allclose(got["inertia"], want["inertia"], rtol=0, atol=1e-9 * abs(want["inertia"]).max())


# ---- mesh_mass_properties ---------------------------------------------------------------------------------------- #
def test_every_single_turned_face_and_random_windings_give_the_solid():
    want = _quiet(meshrepair.inertia_tensor, V, F, density=3.0)
    assert want["volume"] == pytest.approx(8.0, rel=REL)
    rng = np.random.default_rng(0)
    cases = [np.arange(12) == k for k in range(12)] + [rng.random(12) < 0.5 for _ in range(200)]
    for turned in cases:
        if turned.all() or not turned.any():
            continue
        with pytest.warns(UserWarning, match="mesh_mass_properties: .* of 12 triangles"):
            _close(meshrepair.inertia_tensor(V, _turn(F, turned), density=3.0), want)


def test_the_message_counts_the_turned_triangles():
    with pytest.warns(UserWarning, match="1 of 12 triangles"):
        meshrepair.inertia_tensor(V, _turn(F, [4]))
    with pytest.warns(UserWarning, match="1 of 12 triangles"):
        meshrepair.inertia_tensor(V, _turn(F[:, ::-1], [4]))


@pytest.mark.parametrize("faces", [F, F[:, ::-1]])
def test_one_winding_is_silent(faces):
    assert _quiet(meshrepair.inertia_tensor, V, faces)["volume"] == pytest.approx(8.0, rel=REL)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("shift, want", [((0.0, 0.0, 0.0), 7.0), ((5.0, 0.0, 0.0), 9.0)])
def test_a_cavity_stays_a_cavity_and_a_second_body_stays_a_body(shift, want, reverse):
    """A turned face in either shell, or in both, changes neither the cavity nor the separate body / 空洞は空洞のまま。"""
    W, G = _two(np.array(shift), 0.5, F[:, ::-1] if want == 7.0 else F)
    G = G[:, ::-1] if reverse else G
    ref = _quiet(meshrepair.inertia_tensor, W, G)
    assert ref["volume"] == pytest.approx(want, rel=REL)
    rng = np.random.default_rng(1)
    cases = [[k] for k in range(24)] + [[2, 17], [0, 1, 2, 12, 13]] + [np.flatnonzero(rng.random(24) < 0.5) for _ in range(40)]
    for turned in cases:
        with pytest.warns(UserWarning, match="mesh_mass_properties"):
            _close(meshrepair.inertia_tensor(W, _turn(G, turned)), ref, 5.0)


def test_shells_of_one_winding_keep_it():
    """An inner shell that looks outwards is added, as before, also when a third shell has a turned face."""
    W, G = _two(np.zeros(3), 0.5, F)
    assert _quiet(meshrepair.inertia_tensor, W, G)["volume"] == pytest.approx(9.0, rel=REL)
    W3, G3 = np.r_[W, V + [9.0, 0, 0]], np.r_[G, _turn(F, [3]) + 16]
    with pytest.warns(UserWarning):
        assert meshrepair.inertia_tensor(W3, G3)["volume"] == pytest.approx(17.0, rel=REL)


def test_bodies_that_share_one_corner():
    other = np.array([7, 8, 9, 10, 11, 12, 13, 14])
    W = np.r_[V, (V + 2.0)[1:]]
    G = np.r_[F, other[F]]
    assert _quiet(meshrepair.inertia_tensor, W, G)["volume"] == pytest.approx(16.0, rel=REL)
    for k in range(24):
        with pytest.warns(UserWarning):
            assert meshrepair.inertia_tensor(W, _turn(G, [k]))["volume"] == pytest.approx(16.0, rel=REL)


def test_what_cannot_be_settled_is_as_before():
    with pytest.raises(ValueError, match="watertight"):
        meshrepair.inertia_tensor(V, _turn(F, [3])[:-1])                 # open
    with pytest.raises(ValueError, match="watertight"):
        meshrepair.inertia_tensor(V, np.r_[F, F[:1]])                    # an edge of three triangles
    # the projective plane on six corners: closed, but it has no inside / 閉じているが向き付けできない
    P = np.array([[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 5], [0, 5, 1], [1, 2, 4], [2, 3, 5], [3, 4, 1], [4, 5, 2], [5, 1, 3]])
    X = np.random.default_rng(3).normal(size=(6, 3))
    assert meshrepair.is_watertight(X, P)
    with pytest.warns(UserWarning, match="cannot be given one winding"):
        try:
            meshrepair.inertia_tensor(X, P)
        except ValueError as exc:
            assert "non-positive" in str(exc)


# ---- the other volumes of a mesh --------------------------------------------------------------------------------- #
VOLUMES = [lambda v, f: mesh_props.mesh_volume((v, f)), driveterrain.mesh_signed_volume]


@pytest.mark.parametrize("volume", VOLUMES)
def test_signed_volumes_settle_the_winding_too(volume):
    assert _quiet(volume, V, F) == pytest.approx(8.0, rel=REL) and _quiet(volume, V, F[:, ::-1]) == pytest.approx(-8.0, rel=REL)
    for k in range(12):
        with pytest.warns(UserWarning, match="1 of 12 triangles"):
            assert volume(V, _turn(F, [k])) == pytest.approx(8.0, rel=REL)
        with pytest.warns(UserWarning, match="1 of 12 triangles"):       # the sign of the majority stays
            assert volume(V, _turn(F[:, ::-1], [k])) == pytest.approx(-8.0, rel=REL)


def test_loose_triangles_of_an_stl_file():
    for k in range(12):
        with pytest.warns(UserWarning, match="mesh_volume: 1 of 12 triangles"):
            soup = V[_turn(F, [k])].reshape(-1, 3)
            assert mesh_props.mesh_volume((soup, np.arange(36).reshape(-1, 3))) == pytest.approx(8.0, rel=REL)


# ---- Kalman -------------------------------------------------------------------------------------------------------- #
I2 = np.eye(2)


def test_a_half_missing_row_is_announced_and_the_answer_is_kept():
    z = np.cumsum(np.random.default_rng(0).normal(size=(20, 2)), axis=0)
    gone, half = z.copy(), z.copy()
    gone[7], half[7, 0] = np.nan, np.nan
    args = (I2, I2, 0.1 * I2, I2, [0, 0], I2)
    want = _quiet(mathestimation.kalman_smooth, gone, *args)
    with pytest.warns(RuntimeWarning, match="kalman_smooth: 1 of 20 rows .* 2.0.0"):
        got = mathestimation.kalman_smooth(half, *args)
    assert all(np.array_equal(got[k], want[k]) for k in want)
    want = _quiet(balltrack.kalman_ca, gone, 0.1)
    with pytest.warns(RuntimeWarning, match="kalman_ca: 1 of 20 rows"):
        got = balltrack.kalman_ca(half, 0.1)
    assert all(np.array_equal(got[k], want[k], equal_nan=True) for k in want)


@pytest.mark.parametrize("method", ["exact", "cholesky"])
def test_covariances_that_cannot_be_solved_are_named(method):
    G, H = [[1.0, 1.0], [0.0, 1.0]], [[1.0, 0.0]]
    z = np.arange(12.0)[:, None]
    with pytest.raises(np.linalg.LinAlgError, match="kalman_smooth: .*Q"):
        mathestimation.kalman_smooth(z, G, H, np.zeros((2, 2)), [[1.0]], [0, 0], np.zeros((2, 2)), method=method)
    with pytest.raises(np.linalg.LinAlgError, match="kalman_smooth: .*P0"):
        mathestimation.kalman_smooth(z, G, H, 1e-3 * I2, [[1.0]], [0, 0], 1e16 * I2, method=method)
    for Q, P0 in ((1e-9 * I2, 1e-9 * I2), (1e-3 * I2, 1e8 * I2)):        # the remedies of the two texts / 文の直し方で通る
        out = _quiet(mathestimation.kalman_smooth, z, G, H, Q, [[1.0]], [0, 0], P0, method=method)
        assert np.isfinite(out["x_smooth"]).all()


# ---- calibration --------------------------------------------------------------------------------------------------- #
def _views():
    obj = np.array([[i * 0.02, j * 0.02] for i in range(7) for j in range(9)])
    K = np.array([[900.0, 0, 330], [0, 700, 250], [0, 0, 1]])
    rng = np.random.default_rng(1)
    out = []
    for i in range(6):
        from camera import project_points, rodrigues
        uv, _ = project_points(np.c_[obj, np.zeros(len(obj))], K, rodrigues(rng.uniform(-0.5, 0.5, 3)), [-0.06, -0.08, 0.45 + 0.03 * i])
        out.append(uv[:, ::-1])
    return obj, out, K


def test_calibration_returns_the_matrix_it_describes():
    obj, views, K = _views()
    out = _quiet(calib.camera_calibration, obj, views)
    want = np.array([[out["fx"], out["skew"], out["cx"]], [0, out["fy"], out["cy"]], [0, 0, 1]])
    assert np.array_equal(out["K"], want)
    np.testing.assert_allclose(out["K"], K, atol=1e-5)
    from camera import distort_points                                     # the matrix goes straight into the (x, y) functions
    uv = views[0][:, ::-1]
    np.testing.assert_allclose(distort_points(uv, out["K"], [0, 0, 0, 0]), uv, atol=1e-8)


def test_the_order_of_the_coordinates_is_said_on_both_sides():
    import calib_lm
    import camera
    for fn in (calib.camera_calibration, calib_lm.camera_calibration_lm):
        assert "(row, col)" in fn.__doc__.strip().split("\n\n")[0]
        assert "(x, y)" in fn.__doc__ and "distort_points" in fn.__doc__
    for fn in (camera.project_points, camera.distort_points, camera.undistort_points):
        assert "(x, y)" in fn.__doc__ and "(row, col)" in fn.__doc__ and "camera_calibration" in fn.__doc__


# ---- tracking and profiles ------------------------------------------------------------------------------------------ #
@pytest.mark.parametrize("method", ["dense", "sparse"])
def test_points_without_any_pattern_are_announced(method):
    yy, xx = np.mgrid[:96, :96].astype(float)
    full = 0.5 + 0.2 * np.sin(xx / 4) * np.cos(yy / 5)
    pts = [[20.0, 20.0], [80.0, 80.0]]
    flat = np.full((96, 96), 0.5)
    with pytest.warns(RuntimeWarning, match="track_points: 2 of 2 points"):
        where, ok = flow.track_points(flat, flat, pts, method=method)
    assert ok.all()
    if method == "dense":                                                 # "sparse" gives the corner of its search range
        assert np.array_equal(where, pts)
    _, ok = _quiet(flow.track_points, full, np.roll(full, 2, axis=1), pts, method=method)
    assert ok.all()
    _, ok = _quiet(flow.track_points, full, full, [[200.0, 10.0]], method=method)     # left the frame: ok says it
    assert not ok.any()
    _, ok = _quiet(flow.track_points, np.where(xx < 24, full, 0.5), full, [[20.0, 20.0]], method=method)
    half = np.where(xx < 24, full, 0.5)
    with pytest.warns(RuntimeWarning, match="1 of 2 points"):
        flow.track_points(half, half, pts, method=method, window=7, levels=2)


def test_the_profile_outside_the_picture_is_the_value_of_the_edge():
    img = np.arange(20.0).reshape(4, 5)
    assert np.array_equal(measure.line_profile(img, (1, -3), (1, 7), 11), [5, 5, 5, 5, 6, 7, 8, 9, 9, 9, 9])
    assert "縁の画素の値" in measure.line_profile.__doc__ and "nearest edge pixel" in measure.line_profile.__doc__


def test_three_lobes_below_one_pixel_count_as_zero():
    t = np.linspace(0, 2 * np.pi, 360, endpoint=False)
    for amplitude, lobes in ((0.15, 0), (1.0, 3)):
        r = 50 + amplitude * np.cos(3 * t)
        out = measure.roundness_profile(np.c_[60 + r * np.sin(t), 60 + r * np.cos(t)], form_order=2, source_max_order=3)
        assert out["lobe_count"] == lobes and out["roundness_confirmed"]
    assert "1 px 未満" in measure.roundness_profile.__doc__


# ---- the quick checks behind the volumes ----------------------------------------------------------------------------- #
def _plain_volume(v, f):
    """The sum as it was written until 1.4.5 / 1.4.5 までの書き方。"""
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    at = a[0].copy()
    normals = np.cross(b - a, c - a)
    flat = normals.ravel()
    six = float((a - at).ravel().dot(flat))
    left = np.add.reduce(normals)
    return (six + float(at @ left) if left.dot(left) > 1e-24 * float(flat.dot(flat)) else six) / 6.0


def test_the_volume_in_blocks_has_the_same_bits():
    rng = np.random.default_rng(5)
    for m in (1, 2, 3, 127, 128, 129, 4095, 4096, 4097, 8192, 20001):
        for scale in (1.0, 1e-6, 1e5):
            v = rng.normal(size=(300, 3)) * scale + rng.normal(size=3) * 1e3
            f = rng.integers(0, 300, (m, 3))
            assert mesh_props._closed_volume(v, f) == _plain_volume(v, f)
            assert mesh_props._closed_volume(v, f - 300) == _plain_volume(v, f)          # counted from the end
    with pytest.raises(IndexError):
        mesh_props._closed_volume(v, np.array([[0, 1, 300]]))


def _balanced(f):
    a, b = f.ravel(), np.roll(f, -1, axis=1).ravel()
    return np.array_equal(np.sort(a * 10000 + b), np.sort(b * 10000 + a))


def test_the_checks_without_sorting_agree_with_counting():
    rng = np.random.default_rng(6)
    hull = meshrepair.convex_hull(rng.normal(size=(400, 3)))[1]
    for _ in range(300):
        f = rng.permutation(hull)
        k = int(rng.integers(0, 4))
        f = _turn(f, np.arange(k)) if rng.random() < 0.5 else f[k:]
        f = np.r_[f, f[:1]] if rng.random() < 0.2 else f
        times = np.unique(np.sort(f[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1), axis=0, return_counts=True)[1]
        assert mesh_props._edges_cancel(f, 400) == _balanced(f)
        assert mesh_props._edges_even(f, 400) == bool((times % 2 == 0).all())
        assert meshrepair.is_watertight(np.zeros((400, 3)), f) == bool((times == 2).all())


def test_the_shells_are_wound_as_by_the_walk():
    rng = np.random.default_rng(7)
    for _ in range(60):
        v, f = meshrepair.convex_hull(rng.normal(size=(int(rng.integers(5, 60)), 3)))
        f = rng.permutation(np.r_[f, f[:, ::-1] + len(v)])
        f = _turn(f, rng.random(len(f)) < rng.random())
        v = np.r_[v, v * 0.3]
        got, label = meshrepair._wind_shells(f)
        want = meshrepair.orient_consistent(v, f)[0]
        assert label.max() == 1 and _balanced(got)
        if not np.array_equal(got, want):                                 # the walk may turn the whole mesh outwards
            assert np.array_equal(got[:, [0, 2, 1]], want)
