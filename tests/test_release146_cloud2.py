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
    cases = [[k] for k in range(24)] + [[2, 17], [0, 1, 2, 12, 13]] + [np.flatnonzero(rng.random(24) < 0.25) for _ in range(40)]
    cases = [c for c in cases if len(c) and np.bincount(np.asarray(c) // 12, minlength=2).max() < 5]        # most of each shell stays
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
    assert want
    assert set(got) == set(want)
    assert all(np.array_equal(got[k], want[k]) for k in want)
    want = _quiet(balltrack.kalman_ca, gone, 0.1)
    with pytest.warns(RuntimeWarning, match="kalman_ca: 1 of 20 rows"):
        got = balltrack.kalman_ca(half, 0.1)
    assert want
    assert set(got) == set(want)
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


# ---- after the independent review ------------------------------------------------------------------------------------ #
def _ball(n, centre, radius, seed=0):
    v = np.random.default_rng(seed).normal(size=(n, 3))
    v, f = meshrepair.convex_hull(v / np.linalg.norm(v, axis=1)[:, None] * radius + centre)
    a, b, c = np.moveaxis(v[f], 1, 0)
    return v, np.where((np.einsum("ij,ij->i", np.cross(b - a, c - a), a - centre) < 0)[:, None], f[:, ::-1], f)


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("reverse", [False, True])
def test_most_of_a_shell_decides_not_its_place(sign, reverse):
    """A body inside a body, both outwards, was added until 1.4.5, and one turned triangle does not change that / 殻の中の多数で決める。"""
    v, f = _ball(200, [0.1, 0.2, -0.1], 0.4)
    W, G = np.r_[V, v], np.r_[F, f[:, ::sign] + len(V)]                   # 12 and some 400 triangles
    G = G[:, ::-1] if reverse else G
    want = mesh_props.mesh_volume((W, G))
    for turned in ([3], [30], [3, 30, 31], [0, 1, 2, 3]):
        with pytest.warns(UserWarning, match="%d of %d triangles" % (len(turned), len(G))):
            assert mesh_props.mesh_volume((W, _turn(G, turned))) == pytest.approx(want, rel=1e-12)
        with pytest.warns(UserWarning, match="mesh_signed_volume: %d of" % len(turned)):
            assert driveterrain.mesh_signed_volume(W, _turn(G, turned)) == pytest.approx(want, rel=1e-12)


@pytest.mark.parametrize("reverse", [False, True])
def test_a_half_turned_shell_is_settled_by_its_place(reverse):
    v, f = _ball(40, [0.1, 0.2, -0.1], 0.4)
    half = np.arange(len(f) // 2)
    for shift, sign in ((0.0, -1), (9.0, 1)):
        W, G = np.r_[V, v + [shift, 0, 0]], np.r_[F, f[:, ::sign] + len(V)]
        G = G[:, ::-1] if reverse else G
        want = mesh_props.mesh_volume((W, G))
        with pytest.warns(UserWarning, match="%d of" % len(half)):
            assert mesh_props.mesh_volume((W, _turn(G, half + len(F)))) == pytest.approx(want, rel=1e-12)


def test_no_solid_angle_for_shells_with_a_clear_majority(monkeypatch):
    """With 125 pores one turned triangle took 40 s / 空洞の多い網。"""
    monkeypatch.setattr(meshrepair, "_turn_by_place", lambda *a: pytest.fail("not needed here"))
    spots = np.stack(np.meshgrid(*[np.linspace(-0.8, 0.8, 5)] * 3), -1).reshape(-1, 3)
    W = np.r_[V, (V[None] * 0.05 + spots[:, None]).reshape(-1, 3)]
    G = np.r_[F, (F[None, :, ::-1] + len(V) * np.arange(1, 126)[:, None, None]).reshape(-1, 3)]
    want = mesh_props.mesh_volume((W, G))
    with pytest.warns(UserWarning, match="1 of"):
        assert mesh_props.mesh_volume((W, _turn(G, [70]))) == pytest.approx(want, rel=1e-12)


def test_signed_volume_reads_numbers_from_the_end_and_names_shared_edges():
    with pytest.warns(UserWarning, match="mesh_signed_volume: 1 of"):
        assert driveterrain.mesh_signed_volume(V, _turn(F, [3]) - len(V)) == pytest.approx(8.0, rel=REL)
    a = np.array([[0., 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [0, -1, 0], [0, 0, -1]])           # two solids on the edge 0-1
    t = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
    f = np.r_[t, np.array([0, 1, 4, 5])[t]]
    _quiet(driveterrain.mesh_signed_volume, a, f)
    for volume in (driveterrain.mesh_signed_volume, lambda v, g: mesh_props.mesh_volume((v, g))):
        with pytest.warns(UserWarning, match="were not turned, because some edges belong to more than two"):
            volume(a, _turn(f, [1]))


def test_a_zero_of_the_first_sum_alone_is_not_believed(monkeypatch):
    """The second sum is a check of its own / 2 本目の和は独立。"""
    w = mesh_props._corner_weights(len(V)).copy()
    i, j, k = F[5]
    w[i] = (w[j] & np.uint64(2**40 - 1)) | (w[i] & ~np.uint64(2**40 - 1))           # all three alike in the low 40 bits
    w[k] = (w[j] & np.uint64(2**40 - 1)) | (w[k] & ~np.uint64(2**40 - 1))
    monkeypatch.setattr(mesh_props, "_WEIGHTS", w)
    bad = _turn(F, [5])
    assert mesh_props._edges_cancel(bad, len(V)) and not mesh_props._edges_cancel(bad, len(V), 2)
    assert mesh_props._edges_cancel(F, len(V), 2)
    for volume in (driveterrain.mesh_signed_volume, lambda v, g: mesh_props.mesh_volume((v, g))):
        with pytest.warns(UserWarning, match="1 of 12"):
            assert volume(V, bad) == pytest.approx(8.0, rel=REL)


def _count_flat(img, pts, half, sparse):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        flow._warn_flat_points(img, pts, half, sparse)
    return int(str(seen[0].message).split()[1]) if seen else 0


def test_flat_surroundings_are_counted_as_by_looking_at_each_window():
    rng = np.random.default_rng(3)
    for trial in range(200):
        H, W = rng.integers(2, 40, 2)
        img = np.full((H, W), 0.5)
        k = int(rng.integers(0, 4))
        img[rng.integers(0, H, k), rng.integers(0, W, k)] = 1.0
        pts = rng.uniform(-2, 42, (int(rng.choice([1, 5, 400])), 2))
        half = int(rng.integers(1, 9))
        want = 0
        for x, y in pts:
            if 0 <= x <= W - 1 and 0 <= y <= H - 1:
                r, c = int(y), int(x)
                part = img[max(r - half, 0):r + half + 2, max(c - half, 0):c + half + 2]
                want += bool((part == part[0, 0]).all())
        assert _count_flat(img, pts, half, False) == _count_flat(img, pts, half, True) == want


def test_sparse_looks_only_around_the_points(monkeypatch):
    """No sum over the whole picture, which cost up to 190 times the tracking itself / 絵全体は見ない。"""
    monkeypatch.setattr(np, "cumsum", lambda *a, **k: pytest.fail("the whole picture is summed"))
    with pytest.warns(RuntimeWarning, match="1 of 1 points.*mean nothing"):
        flow.track_points(np.zeros((300, 400)), np.zeros((300, 400)), [[200.0, 150.0]], method="sparse", levels=1, window=5)


def test_dense_looks_as_far_as_its_pyramid_and_takes_any_number_of_levels():
    img = np.full((160, 160), 0.5)
    img[:, 105:] = np.random.default_rng(0).random((160, 55))
    _quiet(flow.track_points, img, img, [[80.0, 80.0]])                               # 25 pixels away: seen at the coarsest level
    with pytest.warns(RuntimeWarning, match="1 of 1 points.*not reliable"):
        flow.track_points(img, img, [[60.0, 80.0]])
    _quiet(flow.track_points, img, img, [[80.0, 80.0]], levels=70)


def test_step_shells_with_a_turned_triangle_are_still_refused():
    """The new notice of mesh_volume opens no way past the check of STEP shells / STEP の向き検査は緩まない。"""
    import stepmesh
    owners = np.arange(len(F))
    stepmesh._check_shell_edges(V, F, owners, False)
    for partial in (False, True):
        with pytest.raises(stepmesh.StepError, match="inconsistently wound"):
            stepmesh._check_shell_edges(V, _turn(F, [3]), owners, partial)


# ---- a box of volume 8, turned and moved: no wrong number without a word ------------------------------------------------ #
def _rotation(a, b, c):
    def about(t, i, j):
        m = np.eye(3)
        m[i, i] = m[j, j] = np.cos(t)
        m[i, j], m[j, i] = -np.sin(t), np.sin(t)
        return m
    return about(a, 0, 1) @ about(b, 1, 2) @ about(c, 2, 0)


_PLACED = [V, V + [3.3, -2.1, 1.4], V @ _rotation(0.4, 1.1, -0.7).T + [3.3, -2.1, 1.4], V @ _rotation(2.0, 0.3, 0.9).T - [40.0, 7.0, 0.6]]
_VOLUMES = {"mesh_mass_properties": lambda v, f: meshrepair.inertia_tensor(v, f)["volume"],
            "mesh_volume": lambda v, f: mesh_props.mesh_volume((v, f)), "mesh_signed_volume": driveterrain.mesh_signed_volume}


def _ask(op, v, f):
    """(number or None when refused, was there a word) / 値と、知らせの有無。"""
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            got = _VOLUMES[op](v, f)
        except ValueError:
            return None, True
    assert all(op in str(w.message) for w in seen)
    return got, bool(seen)


@pytest.mark.parametrize("op", _VOLUMES)
@pytest.mark.parametrize("place", range(4))
def test_each_of_the_twelve_turned_triangles_of_a_box(op, place):
    """Until 1.4.5 mesh_mass_properties gave 5.33 without a word for six of them (2, 3, 6, 7, 10, 11) in the centred box,
    the other two 6.67 for all twelve."""
    for k in range(12):
        got, told = _ask(op, _PLACED[place], _turn(F, [k]))
        assert told and got == pytest.approx(8.0, rel=REL), k


@pytest.mark.parametrize("op", _VOLUMES)
def test_no_wrong_volume_without_a_word_in_500_random_windings(op):
    """Each triangle turned with a chance of 35 %. The sign is that of most triangles, outwards when 5 to 7 of 12 are turned."""
    rng = np.random.default_rng(146)
    for trial in range(500):
        turned = np.flatnonzero(rng.random(12) < 0.35)
        got, told = _ask(op, _PLACED[trial % 4], _turn(F, turned))
        want = -8.0 if len(turned) > 7 and op != "mesh_mass_properties" else 8.0
        assert got == pytest.approx(want, rel=REL), (trial, turned)
        assert told == (len(turned) % 12 != 0), (trial, turned)


@pytest.mark.parametrize("op", _VOLUMES)
@pytest.mark.parametrize("sign", [1, -1])
def test_each_turned_triangle_of_nested_bodies_and_of_many_pores(op, sign):
    """Box in box, as a body (+1) and as a cavity (-1), and a box with 27 inner boxes: one triangle after the other."""
    spots = np.stack(np.meshgrid(*[[-0.6, 0.05, 0.6]] * 3), -1).reshape(-1, 3)
    for scale, where in ((0.4, [[0.1, 0.2, -0.1]]), (0.2, spots)):
        n = len(where)
        W = np.r_[V, (V[None] * scale + np.array(where)[:, None]).reshape(-1, 3)] @ _rotation(0.4, 1.1, -0.7).T + [3.3, -2.1, 1.4]
        G = np.r_[F, (F[None, :, ::sign] + 8 * np.arange(1, n + 1)[:, None, None]).reshape(-1, 3)]
        want = 8.0 + sign * n * 8.0 * scale**3
        assert _ask(op, W, G) == (pytest.approx(want, rel=REL), False)
        for k in range(len(G)):
            got, told = _ask(op, W, _turn(G, [k]))
            assert told and got == pytest.approx(want, rel=REL), k


# ---- shells turned by about half: the place decides -------------------------------------------------------------------- #
_BALL = _ball(60, np.zeros(3), 1.0)


def _nest(*shells):
    """(centre, radius, +1 body / -1 cavity) of each ball -> a mesh, turned and moved, and the triangles of each shell."""
    v, f = _BALL
    W = np.concatenate([v * r + c for c, r, _ in shells]) @ _rotation(0.4, 1.1, -0.7).T + [3.3, -2.1, 1.4]
    G = np.concatenate([f[:, ::s] + n * len(v) for n, (_, _, s) in enumerate(shells)])
    return W, G, np.arange(len(G)).reshape(len(shells), -1)


_O, _C, _B, _D = ((0., 0, 0), 4.0, 1), ((.3, .2, -.1), 3.0, -1), ((.4, .1, .2), 2.0, 1), ((.4, .2, .2), 1.0, -1)
_X, _Y = ((9., 1, 0), 2.5, 1), ((9.1, 1, .1), 1.2, -1)
_NESTS = {"cavity": (_O, _C), "three levels": (_O, _C, _B), "four levels": (_O, _C, _B, _D), "second body": (_O, _C, _X),
          "second body with cavity": (_O, _C, _B, _X, _Y), "two cavities": (_O, ((1.9, 0, 0), 1.2, -1), ((-1.6, 0, 0), 1.3, -1)),
          "cavity touching the wall": (_O, ((0., 0, 0), 3.999999, -1))}


@pytest.mark.parametrize("op", _VOLUMES)
@pytest.mark.parametrize("name", _NESTS)
@pytest.mark.parametrize("part", [0.41, 0.50, 0.59])
@pytest.mark.parametrize("reverse", [False, True])
def test_any_one_shell_turned_by_half_leaves_the_solid(op, name, part, reverse):
    """Until the second review a clean cavity in a half turned outer shell was taken for the body: -9 instead of 7."""
    W, G, shells = _nest(*_NESTS[name])
    G = G[:, ::-1] if reverse else G
    want = _quiet(_VOLUMES[op], W, G)
    rng = np.random.default_rng(3)
    for shell in shells:
        turned = rng.permutation(shell)[:round(part * len(shell))]
        with pytest.warns(UserWarning, match=op + ": %d of .* 1 of %d shells .* their place decided.* are a guess" % (len(turned), len(shells))) as seen:
            assert _VOLUMES[op](W, _turn(G, turned)) == pytest.approx(want, rel=1e-9)
        assert reverse or "do not settle" not in str(seen[0].message)


@pytest.mark.parametrize("name", _NESTS)
def test_all_shells_turned_by_half_leave_the_solid(name):
    W, G, shells = _nest(*_NESTS[name])
    want = mesh_props.mesh_volume((W, G))
    rng = np.random.default_rng(4)
    for _ in range(5):
        turned = np.concatenate([rng.permutation(s)[:len(s) // 2] for s in shells])
        with pytest.warns(UserWarning, match="%d of %d shells" % (len(shells), len(shells))):
            assert mesh_props.mesh_volume((W, _turn(G, turned))) == pytest.approx(want, rel=1e-9)


def test_125_pores_all_shells_turned_by_half():
    spots = np.stack(np.meshgrid(*[np.linspace(-1.8, 1.8, 5)] * 3), -1).reshape(-1, 3)
    W, G, shells = _nest(_O, *((c, 0.2, -1) for c in spots))
    turned = np.concatenate([np.random.default_rng(5).permutation(s)[:len(s) // 2] for s in shells])
    with pytest.warns(UserWarning, match="126 of 126 shells"):
        assert mesh_props.mesh_volume((W, _turn(G, turned))) == pytest.approx(mesh_props.mesh_volume((W, G)), rel=1e-9)


def test_a_place_that_settles_nothing_is_called_a_guess():
    """A clean body in a half turned one: a body in a body, or the cavity of a mesh that is inside out?"""
    W, G, shells = _nest(_O, _B)
    with pytest.warns(UserWarning, match="are a guess from the places, check them. Here the places do not settle it"):
        mesh_props.mesh_volume((W, _turn(G, shells[0][::2])))


def test_signed_volume_refuses_flat_vertices_by_name():
    for count in (1, 200):
        with pytest.raises(ValueError):
            driveterrain.mesh_signed_volume(np.zeros((4, 2)), np.tile([[0, 1, 2], [0, 2, 3]], (count, 1)))
    with pytest.raises(IndexError):
        driveterrain.mesh_signed_volume(V, [[0, 1, 99]])


def test_a_half_turned_shell_that_lies_on_another():
    """A cavity that touches the wall, and a body that fills a cavity exactly: the faces coincide, so the place is asked just inside."""
    R, far = _rotation(0.4, 1.1, -0.7).T, [3.3, -2.1, 1.4]
    cases = [([V, V * 0.5 + [0.5 * i, 0.5 * j, 0.5 * k]], [1, -1]) for i, j, k in ((1, 0, 0), (-1, 1, 0), (1, 1, 1))]
    cases.append(([V * 2, V, V], [1, -1, 1]))
    for parts, signs in cases:
        W = np.concatenate(parts) @ R + far
        G = np.concatenate([F[:, ::s] + 8 * n for n, s in enumerate(signs)])
        want = mesh_props.mesh_volume((W, G))
        last = 12 * (len(parts) - 1)
        for seed in range(10):
            turned = last + np.random.default_rng(seed).permutation(12)[:6]
            with pytest.warns(UserWarning, match="their place decided") as seen:
                assert mesh_props.mesh_volume((W, _turn(G, turned))) == pytest.approx(want, rel=1e-9)
            assert "do not settle" not in str(seen[0].message)


def _plate(cuts, size, thick):
    """A plate of 12 * 4**cuts triangles, centred / 板。"""
    v, f = V, F
    for _ in range(cuts):
        corners = v[f]
        mid = (corners + np.roll(corners, -1, axis=1)) / 2
        a, b, c, ab, bc, ca = *np.moveaxis(corners, 1, 0), *np.moveaxis(mid, 1, 0)
        soup = np.stack([a, ab, ca, ab, b, bc, ca, bc, c, ab, bc, ca], axis=1).reshape(-1, 3)
        v, f = np.unique(soup, axis=0, return_inverse=True)
        f = f.reshape(-1, 3)
    return v * np.array([size, size, thick]) / 2, f


@pytest.mark.parametrize("cuts", [0, 3])
@pytest.mark.parametrize("thick", [1.0, 0.1, 0.01, 0.001])
def test_a_cavity_in_a_thin_plate(cuts, thick):
    """The point just inside went through a thin plate, and the volume was wrong in sign and size / 薄い板の中の空洞。"""
    (v, f), (u, g) = _plate(cuts, 100.0, thick), _plate(cuts, 50.0, thick / 2)
    W = np.r_[v, u + [3.0, 2.0, thick / 10]] @ _rotation(0.4, 1.1, -0.7).T + [3.3, -2.1, 1.4]
    G = np.r_[f, g[:, ::-1] + len(v)]
    assert len(f) == 12 * 4**cuts
    want = mesh_props.mesh_volume((W, G))
    assert want == pytest.approx(8750 * thick, rel=1e-6)
    for shells in ((0,), (1,), (0, 1)):
        for seed in range(4):
            rng = np.random.default_rng(seed)
            turned = np.concatenate([s * len(f) + rng.permutation(len(f))[:len(f) // 2] for s in shells])
            with pytest.warns(UserWarning, match="are a guess from the places") as seen:
                assert mesh_props.mesh_volume((W, _turn(G, turned))) == pytest.approx(want, rel=1e-6)
            assert "do not settle" not in str(seen[0].message)


def test_a_shell_thinner_than_the_rounding_is_called_open_and_one_shell_needs_no_place(monkeypatch):
    v, f = _plate(0, 100.0, 1e-13)
    u, g = _plate(0, 50.0, 5e-14)
    W, G = np.r_[v, u], np.r_[f, g[:, ::-1] + 8]
    with pytest.warns(UserWarning, match="do not settle"):
        mesh_props.mesh_volume((W, _turn(G, [0, 3, 4, 7, 9, 10])))
    monkeypatch.setattr(meshrepair, "_room_behind", lambda *a: pytest.fail("one shell has no place"))
    with pytest.warns(UserWarning, match="are a guess"):
        assert mesh_props.mesh_volume((V, _turn(F, [0, 3, 4, 7, 9, 10]))) == pytest.approx(8.0, rel=REL)
