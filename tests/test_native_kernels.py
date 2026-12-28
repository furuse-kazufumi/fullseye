"""Rust versions of single functions: the bits of the Python function, and the way back to it."""
from __future__ import annotations

import re
import sys

import numpy as np
import pytest

import ballistics
import blob2d
import calib_lm
import metrology
import native_filters
import native_gate
import native_kernels
import render3d

CORE = native_gate._load_native()[0] if native_gate._native_candidate() else None
needs_core = pytest.mark.skipif(not hasattr(CORE, "KERNELS"), reason="the native core is not installed")


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("FULLSEYE_KERNELS_BACKEND", raising=False)
    native_filters.clear_native_routes()


def _last():
    row = native_filters.native_routes()[-1]
    return row["op"], row["route"]


# ------------------------------------------------------------------ the triangles

def _buffers(w, h, attributes=True):
    return (np.full((h, w), np.inf), np.zeros((h, w)), np.zeros((h, w, 3)),
            np.full((h, w), -1, np.int64) if attributes else None, np.zeros((h, w, 3)) if attributes else None)


def _raster_both(F, u, v, d, w, h, attributes=True, zbuf=None):
    n = np.random.default_rng(0).standard_normal((len(F), 3))
    want, got = _buffers(w, h, attributes), _buffers(w, h, attributes)
    if zbuf is not None:
        want[0][:], got[0][:] = zbuf, zbuf
    with np.errstate(all="ignore"):
        render3d._raster_all(F, u, v, d, n, w, h, *want[:3], *want[3:], attributes)
    CORE.raster_mesh(F, u, v, d, n, *got)
    for name, a, b in zip(("depth", "silhouette", "normals", "face", "bary"), want, got):
        if a is not None:
            assert a.tobytes() == b.tobytes(), name
    return want


@needs_core
@pytest.mark.filterwarnings("ignore::RuntimeWarning")
def test_raster_random_triangles_have_the_same_bits():
    rng = np.random.default_rng(12)
    drawn = 0
    for case in range(400):
        w, h = (int(x) for x in rng.integers(1, 90, 2))
        nv, nf = int(rng.integers(3, 40)), int(rng.integers(1, 60))
        u, v = rng.uniform(-0.6 * w, 1.6 * w, nv), rng.uniform(-0.6 * h, 1.6 * h, nv)
        d = rng.uniform(0.2, 5.0, nv)
        kind = case % 8
        if kind == 1:                                              # whole coordinates: edges through pixel centres
            u, v = np.round(u), np.round(v)
        elif kind == 2:                                            # equal depth: the first triangle stays
            d = np.full(nv, 1.5)
        elif kind == 3:                                            # behind, at, and just before the camera
            d[rng.integers(0, nv, 5)] = rng.choice([-1.0, 0.0, 1e-9, 2e-9, np.nan, np.inf], 5)
        elif kind == 4:
            u[rng.integers(0, nv, 4)] = rng.choice([np.nan, np.inf, -np.inf, 1e300], 4)
        elif kind == 5:                                            # hardly any area
            v = u * 0.5 + rng.uniform(-1e-9, 1e-9, nv)
        elif kind == 6:                                            # just beside the picture
            u = rng.choice([-1.0, -1e-10, 0.0, w - 1.0, w - 1 + 1e-10, float(w)], nv)
        F = rng.integers(0, nv, (nf, 3))
        if kind == 2:
            F = np.vstack([F, F])
        z = rng.uniform(0.2, 5.0, (h, w)) if kind == 7 else None
        drawn += int((_raster_both(F, u, v, d, w, h, bool(case % 3), z)[1] > 0).any())
    assert drawn > 200


@needs_core
def test_raster_more_pixels_than_one_chunk(monkeypatch):
    rng = np.random.default_rng(4)
    monkeypatch.setattr(render3d, "_RASTER_PAIR_CHUNK", 1000)
    _raster_both(rng.integers(0, 30, (80, 3)), rng.uniform(0, 70, 30), rng.uniform(0, 50, 30),
                 np.round(rng.uniform(1, 3, 30), 1), 70, 50)


@needs_core
def test_raster_is_used_inside_render_mesh_and_recorded(monkeypatch):
    V = np.array([[-1, -1, 0.0], [1, -1, 0], [0, 1, 0]])
    F = np.array([[0, 1, 2]])
    calls = []
    python = render3d._raster_all
    monkeypatch.setattr(render3d, "_raster_all", lambda *a: calls.append(1) or python(*a))
    got = render3d.render_mesh(V, F, width=64, height=48, attributes=True)
    assert _last() == ("kernel:raster_mesh", "native") and not calls
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
    want = render3d.render_mesh(V, F, width=64, height=48, attributes=True)
    assert _last() == ("kernel:raster_mesh", "python") and calls
    assert len(want) > 0
    for k in want:
        assert want[k].tobytes() == got[k].tobytes(), k


@needs_core
def test_a_refused_input_goes_back_to_python(monkeypatch):
    F = np.array([[0, 1, -1]])                                      # counts from the end in numpy
    u, v, d, n = np.array([1.0, 8, 3]), np.array([1.0, 2, 9]), np.ones(3), np.ones((1, 3))
    z, s, nn, _, _ = _buffers(12, 10, False)
    assert native_kernels.try_raster_mesh(F, u, v, d, n, z, s, nn, None, None) is False
    assert _last() == ("kernel:raster_mesh", "python") and np.isinf(z).all() and not s.any()
    strided = np.full((10, 24), np.inf)[:, ::2]                     # a kernel must not draw into a copy
    assert native_kernels.try_raster_mesh(np.array([[0, 1, 2]]), u, v, d, n, strided, s, nn, None, None) is False
    single = np.full((10, 12), np.inf, np.float32)
    assert native_kernels.try_raster_mesh(np.array([[0, 1, 2]]), u, v, d, n, single, s, nn, None, None) is False
    assert not s.any()
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "native")
    with pytest.raises(RuntimeError, match="raster_mesh"):
        native_kernels.try_raster_mesh(F, u, v, d, n, z, s, nn, None, None)


# ------------------------------------------------------------------ the flight of a ball

def _flights(n):
    rng = np.random.default_rng(21)
    for i in range(n):
        bp = ballistics.ball_params(radius=float(rng.uniform(0.005, 0.2)), mass=float(rng.uniform(0.001, 5)),
                                    cd=(0.4, 0.0, float(rng.uniform(0, 1)), "sphere")[i % 4],
                                    cl=(None, 0.0, 0.3)[i % 3], rho=(1.2, 0.0, 1.1)[i % 5 % 3],
                                    spin_decay=(0.0, 0.5)[i % 2])
        if i % 7 == 0:
            bp["cl_scale"] = 0.8
        w = rng.normal(0, 200, 3) * (i % 6 != 0)
        yield bp, rng.normal(0, 2, 3), rng.normal(0, 20, 3) * (i % 11 != 0), w, float(rng.choice([1e-3, 2e-3, 0.02]))


def _both(monkeypatch, call, native="auto"):
    """Result or exception of the native and of the Python way."""
    out = []
    for backend in (native, "python"):
        monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", backend)
        native_filters.clear_native_routes()
        with np.errstate(all="ignore"):
            try:
                out.append(call())
            except (ArithmeticError, ValueError, KeyError) as exc:
                out.append((type(exc), str(exc)))
        out.append(_last()[1] if native_filters.native_routes() else None)
    return out


def _equal(got, want, sphere):
    assert got.keys() == want.keys()
    for k in want:
        assert got[k].dtype == want[k].dtype and got[k].shape == want[k].shape, k
        if sphere:                                                  # powers come from two libraries
            np.testing.assert_allclose(got[k], want[k], rtol=2.3e-10, atol=1e-12, err_msg=k)
        else:
            assert got[k].tobytes() == want[k].tobytes(), k


@needs_core
def test_flights_have_the_bits_of_python(monkeypatch):
    used = 0
    for bp, p, v, w, dt in _flights(160):
        sphere = bp["cd"] == "sphere"
        for call in (lambda: ballistics.flight_ode(p, v, w, bp, 120 * dt, dt),
                     lambda: ballistics.flight_state_at(p, v, w, bp, 90 * dt, 60),
                     lambda: ballistics.flight_state_at(p, v, w, bp, -20 * dt, 20),
                     lambda: ballistics.thrust_ode(p, v, w * 0.01, bp, 120 * dt, dt),
                     lambda: ballistics.thrust_ode(p, v, (0, 0, 0), bp, 120 * dt, dt)):
            got, route, want, _ = _both(monkeypatch, call)
            if isinstance(want, tuple):                             # a stiff case that Python ends with an error
                assert route == "python" and got == want
                continue
            finite = all(np.isfinite(x).all() for x in want.values())
            assert route == ("native" if finite else "python"), native_filters.native_routes()
            used += finite
            _equal(got, want, sphere and finite)
    assert used > 600


@needs_core
def test_flights_that_python_ends_in_its_own_way(monkeypatch):
    base = ballistics.ball_params()
    p, v, w = (0.0, 0, 1), (3.0, 0, 1), (0.0, 50, 0)
    cases = [
        (lambda: ballistics.flight_ode(p, v, w, {**base, "mass": 0.0}, 0.1), "python"),
        (lambda: ballistics.flight_ode(p, v, w, {**base, "radius": 0.0}, 0.1), "python"),
        (lambda: ballistics.flight_ode(p, v, w, {**base, "mass": 1e-12}, 0.1), "python"),      # blows up
        (lambda: ballistics.flight_ode(p, v, w, {k: x for k, x in base.items() if k != "area"}, 0.1), "python"),
        (lambda: ballistics.flight_ode(p, v, w, {k: x for k, x in base.items() if k != "cl"}, 0.1), "python"),
        (lambda: ballistics.flight_ode(p, v, w, {**base, "g": np.nan}, 0.1), "python"),
        (lambda: ballistics.flight_ode(p, v, w, base, -1.0), None),
        (lambda: ballistics.flight_ode(p, v, w, base, 0.0), "python"),                         # no step at all
    ]
    for i, (call, way) in enumerate(cases):
        got, route, want, _ = _both(monkeypatch, call)
        assert route == way, i
        if isinstance(want, tuple):
            assert got == want, i
        else:
            for k in want:
                assert got[k].tobytes() == want[k].tobytes(), (i, k)


@needs_core
def test_a_fit_uses_the_native_flight(monkeypatch):
    bp = ballistics.ball_params()
    f = ballistics.flight_ode((0, 0, 1), (4, 1, 2), (0, 80, 0), bp, 0.4, 2e-3)
    got, route, want, _ = _both(monkeypatch, lambda: ballistics.fit_aero(f["t"][::8], f["p"][::8], (0, 80, 0), bp))
    assert route == "native" and got.keys() == want.keys()
    for k in want:
        np.testing.assert_array_equal(got[k], want[k], err_msg=k)


# ------------------------------------------------------------------ the camera model

def _cameras(n, seed=5):
    rng = np.random.default_rng(seed)
    for i in range(n):
        intr = np.array([800.0, 790, 320, 240, 1.5]) * rng.uniform(0.7, 1.3, 5)
        dist = np.array([0.2, 0.1, 0.004, 0.004, 0.05]) * rng.normal(size=5) * (i % 4 != 0)
        yield intr[:4 + i % 2], dist, rng


def _near(got, want, size=0.0):
    """2.3e-10 of the value, or of the numbers that it is the difference of."""
    assert got.dtype == want.dtype and got.shape == want.shape
    np.testing.assert_allclose(got, want, rtol=2.3e-10, atol=2.3e-10 * size)


@needs_core
def test_projection_and_its_derivatives(monkeypatch):
    for intr, dist, rng in _cameras(24):
        X = np.column_stack([rng.uniform(-0.6, 0.6, (40, 2)), rng.uniform(1, 3, 40)])[:rng.integers(1, 41)]
        for points in (X, X[::-1], np.asfortranarray(X)):
            got, route, want, _ = _both(monkeypatch, lambda p=points: calib_lm._proj(p, intr, dist))
            assert route == "native"
            for g, w in zip(got, want, strict=True):
                _near(g, w, np.abs(w).max())
            only, _, _, _ = _both(monkeypatch, lambda p=points: calib_lm._proj(p, intr, dist, jac=False))
            np.testing.assert_array_equal(only, got[0])


@needs_core
def test_distortion_removal(monkeypatch):
    for intr, dist, rng in _cameras(24):
        xd, yd = rng.uniform(-0.5, 0.5, (2, 9, 14))
        for a, b in ((xd, yd), (xd[::2, ::-1], yd[::2, ::-1]), (xd.T, yd.T), (xd[0], yd[0])):
            got, route, want, _ = _both(monkeypatch, lambda p=a, q=b: calib_lm._undistort_norm(p, q, dist, iters=50))
            assert route == "native"
            _near(got[0], want[0], 1.0)
            _near(got[1], want[1], 1.0)


@needs_core
def test_camera_inputs_that_python_keeps(monkeypatch):
    lens = np.array([0.1, 0, 0, 0, 0])
    x = np.linspace(-0.4, 0.4, 6)
    bad = x.copy()
    bad[2] = np.nan
    calls = [lambda: calib_lm._undistort_norm(bad, x, lens), lambda: calib_lm._undistort_norm(x * 1e200, x, lens),
             lambda: calib_lm._undistort_norm(x.astype(np.float32), x, lens),
             lambda: calib_lm._undistort_norm(x[:1], x, lens)]
    calls += [lambda z=z: calib_lm._proj(np.array([[0.1, 0.2, z]]), (800.0, 800, 0, 0), lens, jac=False)
              for z in (0.0, np.nan)]
    for i, call in enumerate(calls):
        got, route, want, _ = _both(monkeypatch, call)
        assert route == "python", i
        np.testing.assert_array_equal(np.asarray(got), np.asarray(want), err_msg=str(i))


@needs_core
@pytest.mark.parametrize("cameras", [1, 2])
@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("free", [(), (0, 1), (0, 1, 2, 3, 4), (4, 0)])
def test_residuals_of_a_calibration(monkeypatch, cameras, fixed, free):
    rng = np.random.default_rng(8)
    obj = calib_lm.checkerboard_points((5, 4), 0.03)[:, :2]
    poses = [(calib_lm._exp(rng.normal(0, 0.3, 3)), np.array([0.01, 0.02, 0.6]) + rng.normal(0, 0.02, 3))
             for _ in range(4)]
    cams = [[np.array([800.0, 810, 320, 240]), rng.normal(0, 0.02, 5)] for _ in range(cameras)]
    rel = (calib_lm._exp(rng.normal(0, 0.1, 3)), np.array([-0.1, 0.0, 0.01])) if cameras == 2 else None
    views = [[rng.uniform(100, 500, (len(obj), 2)) for _ in poses] for _ in cams]
    problem = calib_lm._Problem(obj, views, cams, poses, rel, free, fixed)
    got, route, want, _ = _both(monkeypatch, problem.residual_jac, "native")
    assert route == "native"
    _near(got[0], want[0], 500.0)
    _near(got[1], want[1], np.abs(want[1]).max())
    only, _, _, _ = _both(monkeypatch, lambda: problem.residual_jac(want_jac=False), "native")
    np.testing.assert_array_equal(only, got[0])
    poses[1] = (poses[1][0], -poses[1][1])                          # a board behind the camera
    got, _, want, _ = _both(monkeypatch, problem.residual_jac, "native")
    assert got == want and got[0] is ValueError


@needs_core
@pytest.mark.parametrize("cameras", [1, 2])
@pytest.mark.parametrize("tilt", [0.3, 0.05])
def test_a_calibration_agrees_within_the_rule_for_fits(monkeypatch, cameras, tilt):
    from fit_agreement import compare_fits, spread_of_runs
    obj = calib_lm.checkerboard_points((7, 5), 0.03)[:, :2]
    K, lens = (800.0, 805.0, 320.0, 240.0), (-0.1, 0.02, 0.001, 0.0, 0.0)

    def fit(noise):
        rng, r = np.random.default_rng(3), np.random.default_rng(100 + noise)
        left, right = [], []
        for _ in range(6):
            place = np.column_stack([obj, np.zeros(len(obj))]) @ calib_lm._exp(rng.normal(0, tilt, 3)).T + [-0.09, -0.06, 0.5]
            for shift, views in ((0.0, left), (-0.06, right)):
                views.append(calib_lm._proj(place + [shift, 0, 0], K, lens, jac=False) + r.normal(0, 0.1, (len(obj), 2)))
        if cameras == 1:
            found = calib_lm.camera_calibration_lm(obj, left, image_shape=(480, 640))
            answer = [np.r_[found["fx"], found["fy"], found["cx"], found["cy"]], found["dist"]]
        else:
            found = calib_lm.stereo_calibration_lm(obj, left, right, image_shape=(480, 640))
            answer = [np.r_[found["K1"][[0, 1, 0, 1], [0, 1, 2, 2]], found["K2"][[0, 1, 0, 1], [0, 1, 2, 2]]],
                      np.r_[found["dist1"], found["dist2"], np.ravel(found["R"]), np.ravel(found["T"])]]
        return np.concatenate(answer), np.r_[np.full(len(answer[0]), 800.0), np.ones(len(answer[1]))], found["reproj_rms"] ** 2
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
    want, size, cost = fit(0)
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "native")
    native_filters.clear_native_routes()
    got, _, cost_got = fit(0)
    assert {"op": "kernel:calibration_residuals", "route": "native"}.items() <= native_filters.native_routes()[-1].items()
    spread = spread_of_runs([fit(k)[0] for k in range(1, 13)])
    verdict = compare_fits(want, got, spread, size=size, cost_reference=cost, cost_other=cost_got, cost_floor=0.0)
    assert verdict["same"], verdict


@needs_core
def test_a_torus_uses_the_core_only_when_asked(monkeypatch):
    import fit_primitives_ext
    a, b = np.random.default_rng(1).uniform(0, 2 * np.pi, (2, 200))
    ring = 9 + 2 * np.cos(b)
    points = np.c_[ring * np.cos(a), ring * np.sin(a), 2 * np.sin(b)] + np.random.default_rng(2).normal(0, 0.01, (200, 3))
    found = {}
    for backend, routes in (("auto", {"python"}), ("python", {"python"}), ("native", {"native"})):
        monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", backend)
        native_filters.clear_native_routes()
        found[backend] = fit_primitives_ext.fit_torus(points)
        assert {x["route"] for x in native_filters.native_routes()} == routes
    for k in ("R", "r", "axis", "center"):
        np.testing.assert_array_equal(found["auto"][k], found["python"][k])
        np.testing.assert_allclose(found["native"][k], found["python"][k], rtol=1e-6, atol=1e-6)
    native_filters.clear_native_routes()
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "auto")
    fit_primitives_ext.fit_cone(np.c_[ring * np.cos(a), ring * np.sin(a), 3 * ring])
    assert {x["route"] for x in native_filters.native_routes()} == {"native"}


@needs_core
def test_a_calibration_that_the_data_hardly_determine_is_left_to_python(monkeypatch):
    obj = calib_lm.checkerboard_points((9, 7), 20.0)[:, :2]

    def fit(tilt):
        rng = np.random.default_rng(3)
        views = []
        for _ in range(8):
            place = (np.column_stack([obj - obj.mean(0), np.zeros(len(obj))]) @ calib_lm._exp(rng.uniform(-tilt, tilt, 3)).T
                     + np.r_[rng.uniform(-30, 30, 2), rng.uniform(380, 520)])
            views.append(calib_lm._proj(place, (900.0, 905.0, 320.0, 240.0), (-0.2, 0.05, 0, 0, 0), jac=False, native=False)
                         + rng.normal(0, 0.05, (len(obj), 2)))
        return calib_lm.camera_calibration_lm(obj, views, image_shape=(480, 640))
    got, route, want, _ = _both(monkeypatch, lambda: fit(0.5))
    assert route == "native" and got["fx"] == pytest.approx(want["fx"], rel=1e-7)
    ran = []
    solve = calib_lm._lm
    monkeypatch.setattr(calib_lm, "_lm", lambda prob, n: (ran.append(prob.native), solve(prob, n))[1])
    got, _, want, _ = _both(monkeypatch, lambda: fit(0.03))
    assert ran == [True, True, False, False, True, True]           # native, again in Python; then Python by the setting
    if isinstance(want, tuple):
        assert got == want
    else:
        for k in ("K", "dist", "residuals", "covariance"):
            np.testing.assert_array_equal(got[k], want[k], err_msg=k)


@needs_core
def test_a_histogram_counts_as_numpy(monkeypatch):
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "auto")
    rng = np.random.default_rng(5)
    seen = set()

    def check(values, bins, low, high, route=None):
        native_filters.clear_native_routes()
        try:
            want = np.histogram(values, bins, (low, high))
        except ValueError as error:
            with pytest.raises(ValueError, match=re.escape(str(error))):
                native_kernels.histogram(values, bins, low, high)
            return
        got = native_kernels.histogram(values, bins, low, high)
        assert len(got) == len(want) == 2
        for a, b in zip(got, want):
            assert a.dtype == b.dtype and a.tobytes() == b.tobytes()
        seen.add(_last()[1] if native_filters.native_routes() else "python")
        if route:
            assert _last()[1] == route

    for bins in (1, 2, 7, 10, 64, 255, 256, 1000, 4096):
        for low, high in ((0.0, 1.0), (0.1, 0.9), (-3.0, 1e-3), (1e5, 1e5 + 1), (0.0, 255.0), (-1e300, 1e300), (0.3, 0.3)):
            edges = np.histogram_bin_edges(np.zeros(0), bins, (low, high))
            on = np.concatenate([edges, np.nextafter(edges, np.inf), np.nextafter(edges, -np.inf)])      # the borders and their neighbours
            check(np.concatenate([on, rng.uniform(low, high, 501), [np.nan, np.inf, -np.inf, -0.0]]), bins, low, high,
                  "native" if (low, high) in ((0.0, 1.0), (0.1, 0.9)) else None)
    picture = rng.random((37, 53))
    for values in (picture, picture[::2, ::3], picture[::-1], picture.T, np.asfortranarray(picture), picture.astype(np.float32),
                   np.round(picture * 255) / 255, (picture * 255).astype(np.uint8), (picture * 65535).astype(np.uint16),
                   picture > 0.5, np.zeros(0), np.zeros((0, 4)), np.full(40, np.nan), np.full(40, 1.0), 0.5):
        for low, high in ((0.0, 1.0), (0.0, 255.0)):
            check(values, 256, low, high)
    check(picture, 0, 0.0, 1.0)
    check(picture, 9, 1.0, 0.0)
    check(picture, 9, 0.0, np.nan)
    check(picture, 9, 1.0, 1.0 + 1e-12, "python")                     # bars too narrow to be told apart safely
    assert seen == {"native", "python"}


@needs_core
def test_the_grey_histograms_use_the_core(monkeypatch):
    import image_gray
    picture = np.random.default_rng(6).random((40, 50))
    for call in (lambda: image_gray.gray_histo(picture, picture > 0.3), lambda: image_gray.gray_histo_range(picture, None, 0.2, 0.7, 31)):
        got, route, want, _ = _both(monkeypatch, call)
        assert route == "native"
        for k in want:
            np.testing.assert_array_equal(got[k], want[k], err_msg=k)


# ------------------------------------------------------------------ the shape of regions

def _same_features(got, want):
    assert got.keys() == want.keys() and got["n"] == want["n"]
    for k in blob2d.FEATURE_KEYS:
        assert got[k].dtype == want[k].dtype and got[k].shape == want[k].shape, k
        if got[k].dtype == np.float64:
            np.testing.assert_allclose(got[k], want[k], rtol=2.3e-10, atol=0, err_msg=k)
        else:
            np.testing.assert_array_equal(got[k], want[k], err_msg=k)


def _label_images():
    rng = np.random.default_rng(12)
    y, x = np.mgrid[:60, :70]
    ring = ((y - 30) ** 2 + (x - 30) ** 2 < 800) & ((y - 30) ** 2 + (x - 30) ** 2 >= 300)
    nested = ring | ((y - 30) ** 2 + (x - 30) ** 2 < 60)
    yield "ring", ring * 1
    yield "ring with an island, one label", nested * 4
    yield "holes that touch over a corner", np.array([[1] * 5, [1, 0, 1, 1, 1], [1, 1, 0, 1, 1], [1] * 5])
    yield "open at a corner", np.array([[0, 1, 1], [1, 0, 1], [1, 1, 1]])
    yield "touches every border", np.ones((9, 13), int)
    yield "one pixel", np.array([[1]])
    yield "one pixel of label 3", np.array([[3]])
    yield "no region", np.zeros((5, 6), int)
    yield "gaps in the numbers", np.array([[2, 0, 9], [2, 0, 9], [0, 0, 9]])
    yield "one far number", np.array([[0, 5_000_000], [7, 7]])
    yield "line with gaps", np.array([[1, 0, 1, 0, 0, 1, 2, 2]])
    yield "slanted line", np.eye(12, dtype=int)
    yield "large", (((y[:, :1] * 0 + np.arange(400)[None, :]) + np.arange(300).reshape(5, 60).T.sum(1)[:, None]) % 90 < 50) * 1
    yield "large disc", np.pad(np.hypot(*np.mgrid[-90:91, -90:91]) < 90, 3) * 1
    for i in range(80):
        shape = rng.integers(1, (7, 40)[i % 2], 2)
        yield "random %d" % i, rng.integers(0, 6, shape) if i % 3 else blob2d.blob_label(rng.random(shape) > 0.4)


@needs_core
def test_features_of_label_images(monkeypatch):
    for name, labels in _label_images():
        for form in (labels.astype(np.int32), np.asfortranarray(labels.astype(np.int64)), labels.astype(np.uint32)[::-1, ::-1]):
            got, route, want, _ = _both(monkeypatch, lambda a=form: blob2d.blob_features(a, spacing=0.7))
            assert route == ("native" if labels.any() else None), name
            _same_features(got, want)


@needs_core
def test_features_of_chosen_and_of_overlapping_regions(monkeypatch):
    rng = np.random.default_rng(2)
    labels = np.array([[2, 0, 9, 9], [2, 0, 9, 5_000_000], [5, 5, 0, 0]])
    for form in (labels, np.minimum(labels, 11)):
        for only in ([9], [5, int(form.max())], [], 2):
            got, _, want, _ = _both(monkeypatch, lambda a=form, o=only: blob2d.blob_features(a, only=o))
            _same_features(got, want)
    masks = [rng.random((20, 30)) > t for t in (0.2, 0.5, 0.9, 2.0, 0.7)]          # the fourth is empty
    for regions in (masks, np.array(masks)):
        for only in (None, [5, 1]):
            got, route, want, _ = _both(monkeypatch, lambda a=regions, o=only: blob2d.blob_features(a, only=o))
            assert route == "native"
            _same_features(got, want)


@needs_core
@pytest.mark.parametrize("feature", ["circularity", "touches_border", "holes", "major"])
def test_choice_by_a_feature(monkeypatch, feature):
    for _, labels in _label_images():
        got, _, want, _ = _both(monkeypatch, lambda a=labels: blob2d.blob_select(a, feature, 0.5))
        np.testing.assert_array_equal(got, want)


@needs_core
def test_a_million_regions_of_one_pixel(monkeypatch):
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "native")
    labels = np.zeros((2000, 2000), np.int32)
    labels[::2, ::2] = np.arange(1, 1_000_001).reshape(1000, 1000)
    f = blob2d.blob_features(labels)
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
    one = blob2d.blob_features(np.pad(np.ones((1, 1), np.int32), 1))
    assert f["n"] == 1_000_000
    np.testing.assert_array_equal(f["label"], np.arange(1, 1_000_001))
    rows, cols = np.divmod(np.arange(1_000_000), 1000)
    np.testing.assert_array_equal(f["row"], 2.0 * rows)
    np.testing.assert_array_equal(f["bbox_c1"], 2 * cols + 1)
    np.testing.assert_array_equal(f["touches_border"], (rows == 0) | (cols == 0))
    for k in ("area", "holes", "perimeter", "major", "minor", "angle", "solidity", "extent", "circularity"):
        assert np.ptp(f[k]) == 0 and f[k][0] == pytest.approx(one[k][0], rel=2.3e-10), k


@needs_core
def test_runs_that_the_kernel_refuses(monkeypatch):
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "auto")
    good = ([0, 0, 2], [1, 1, 0], [0, 4, 2], [3, 5, 6])
    for kinds in ([np.int64] * 4, [np.int64] + [np.int32] * 3, [np.int32, np.int64, np.int32, np.int32]):
        whole, _ = native_kernels.try_run_shapes(*(np.array(a, k) for a, k in zip(good, kinds, strict=True)), (4, 6))
        assert whole[:, 0].tolist() == [0, 2] and whole[:, 5].tolist() == [4, 4]
    for bad in (([0, 0, 2], [1, 1, 0], [0, 3, 2], [3, 5, 6]), ([2, 0, 0], *good[1:]), ([0, 0, 2], [1, 1, 4], *good[2:]),
                (*good[:3], [3, 5, 7]), (*good[:3], [0, 5, 6]), ([-1, 0, 2], *good[1:]), (*good[:3], [3, 5])):
        assert native_kernels.try_run_shapes(*bad, (4, 6)) is None, bad


# ------------------------------------------------------------------ edges on lines, pictures as bytes

@needs_core
def test_edges_of_a_metrology_model(monkeypatch):
    rng = np.random.default_rng(6)
    y, x = np.mgrid[:120, :150]
    disc = (np.hypot(y - 60.0, x - 70.0) < 30) * 0.7 + 0.1
    pictures = [disc, np.round(disc * 255) / 255, disc + rng.normal(0, 0.05, disc.shape), np.asfortranarray(disc),
                np.zeros_like(disc), rng.random((3, 4)), x / 149.0, (x // 5 % 2).astype(float)]
    for picture in pictures:
        for half, sigma in ((6.0, 1.0), (4.2, 0.0), (12, 2.5), (1, 0.05), (3, 8.0)):
            model = metrology.create_metrology_model()
            metrology.add_metrology_object_circle_measure(model, 60, 70, 30, n=24)
            metrology.add_metrology_object_line_measure(model, 0, 10, 0, 140, n=9)               # leaves the picture
            metrology.add_metrology_object_rectangle2_measure(model, 60, 70, 0.3, 28, 22, n=16)
            call = lambda p=picture, m=model, h=half, s=sigma: metrology.apply_metrology_model(  # noqa: E731
                m, p, measure_length=h, sigma=s, threshold=0.02)
            got, route, want, _ = _both(monkeypatch, call)
            assert route == "native"
            for g, w in zip(got, want, strict=True):
                assert g.keys() == w.keys()
                np.testing.assert_array_equal(g["edge_points"], w["edge_points"])                # the same bits
                np.testing.assert_array_equal(g["amplitudes"], w["amplitudes"])


@needs_core
def test_metrology_inputs_that_python_keeps(monkeypatch):
    model = metrology.create_metrology_model()
    metrology.add_metrology_object_circle_measure(model, 10, 10, 5)
    bad = np.zeros((20, 20))
    bad[10, 14:] = np.nan
    good = (np.mgrid[:20, :20][1] > 9) * 1.0
    for picture, half, sigma in ((bad, 6.0, 1.0), (good, np.nan, 1.0), (good, 0.0, 1.0), (good, 6.0, np.nan), (good, -2.0, 1.0)):
        got, _, want, _ = _both(monkeypatch, lambda p=picture, h=half, s=sigma: metrology.apply_metrology_model(
            model, p, measure_length=h, sigma=s))
        if isinstance(want, tuple):
            assert got == want
        else:
            np.testing.assert_array_equal(got[0]["edge_points"], want[0]["edge_points"])


@needs_core
def test_pictures_as_bytes(monkeypatch):
    pytest.importorskip("PySide6")
    from fullseye_view_widget import eight_bit
    rng = np.random.default_rng(1)
    special = [np.nan, np.inf, -np.inf, 0.0, -0.0, 1e300, -1e300, 0.5, 2.5, 254.5]
    for kind in (np.uint8, np.int8, np.uint16, np.int16, np.int32, np.uint32, np.int64, np.float32, np.float64, np.uint64, np.float16, bool):
        for shape in ((70, 90), (40, 41, 3), (40, 41, 4), (3, 5)):
            a = rng.normal(100, 90, shape)
            if np.dtype(kind).kind == "f":
                with np.errstate(over="ignore"):
                    a.reshape(-1)[:len(special)] = special
                    a = a.astype(kind)
            else:
                a = np.abs(a).astype(kind) if np.dtype(kind).kind in "ub" else a.astype(np.int64).astype(kind)
            for low, high in ((0.0, 1.0), (0.0, 255.0), (-20.0, 180.3), (7.0, 7.0), (50.0, 3.0), (0.0, 1e-35), (0, 510)):
                for form in (a, a[::-1], np.asfortranarray(a)):
                    meta = {"low": low, "high": high}
                    got, route, want, _ = _both(monkeypatch, lambda p=form, m=meta: eight_bit(p, m))
                    assert got.dtype == want.dtype and np.array_equal(got, want), (kind, shape, low, high)
    big = rng.normal(0.5, 0.4, (300, 300))
    assert _both(monkeypatch, lambda: eight_bit(big, {"low": 0, "high": 1}))[1] == "native"


@needs_core
def test_label_pictures_as_colours(monkeypatch):
    pytest.importorskip("PySide6")
    from fullseye_view_widget import eight_bit
    rng = np.random.default_rng(1)
    for kind in (np.uint8, np.uint16, np.int32, np.int64, np.uint32, np.uint64, np.int8):
        info = np.iinfo(kind)
        a = rng.integers(0, 5000, (80, 90)).astype(kind)
        a[0, :6] = [0, 1, info.max, info.min, 3, 2]
        for form in (a, a[:, ::-1]):
            got, route, want, _ = _both(monkeypatch, lambda p=form: eight_bit(p, {"labels": True}))
            assert got.dtype == want.dtype and np.array_equal(got, want), kind
            assert route == ("python" if kind in (np.uint64, np.int8) else "native")


@needs_core
def test_arrays_that_lie_column_after_column_are_refused():
    """rust-numpy gives the values of such an array as well, but in the other order."""
    import fullseye_native as core
    a = np.asfortranarray(np.arange(12, dtype=np.int32).reshape(3, 4))
    with pytest.raises(ValueError, match="row after row"):
        core.label_shapes(a, 11, None)
    lens, points = (0.0,) * 5, np.ones((3, 3))
    with pytest.raises(ValueError, match="row after row"):
        core.project_points((1.0,) * 5, lens, points * [1, 2, 3], np.empty((3, 2), order="F"), None)
    with pytest.raises(ValueError, match="row after row"):
        core.project_points((1.0,) * 5, lens, np.asfortranarray(points), np.empty((3, 2)), None)


# ------------------------------------------------------------------ without the core

def test_without_a_core_python_runs_and_the_reason_is_recorded(monkeypatch):
    monkeypatch.setattr(native_gate, "_native_result", (None, "no core in this test"))
    V, F = np.array([[-1, -1, 0.0], [1, -1, 0], [0, 1, 0]]), np.array([[0, 1, 2]])
    assert render3d.render_mesh(V, F, width=32, height=32)["silhouette"].any()
    row = native_filters.native_routes()[-1]
    assert (row["op"], row["route"], row["reason"]) == ("kernel:raster_mesh", "python", "no core in this test")
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "native")
    with pytest.raises(RuntimeError, match="no core in this test"):
        render3d.render_mesh(V, F, width=32, height=32)


def test_an_unknown_backend_name_is_refused(monkeypatch):
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "rust")
    with pytest.raises(ValueError, match="FULLSEYE_KERNELS_BACKEND"):
        render3d.render_mesh(np.eye(3), np.array([[0, 1, 2]]), width=8, height=8)


def test_the_wrapper_does_not_import_the_core_at_import_time():
    import subprocess
    code = "import sys, native_kernels; print('fullseye_native' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         cwd=str(native_gate.LEDGER_PATH.parents[2]))
    assert out.stdout.strip() == "False"


# ------------------------------------------------------------------ the C interface

def test_the_c_header_is_generated_from_the_source():
    import importlib.util
    path = native_gate.LEDGER_PATH.parents[2] / "tools" / "gen_kernels_header.py"
    spec = importlib.util.spec_from_file_location("gen_kernels_header", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    text = tool.build(tool.SOURCE.read_text(encoding="utf-8"))
    assert tool.HEADER.read_text(encoding="utf-8") == text
    assert "Ok(" not in text and "unsafe" not in text


def test_c_interface_has_the_bits_of_python():
    """Set FULLSEYE_KERNELS_LIB to the built fullseye_kernels_capi library."""
    import ctypes
    import os
    path = os.environ.get("FULLSEYE_KERNELS_LIB")
    if not path:
        pytest.skip("FULLSEYE_KERNELS_LIB is not set")
    call = ctypes.CDLL(path).fsk_raster_mesh
    call.restype = ctypes.c_int32
    long, ptr = ctypes.c_int64, lambda x: None if x is None else x.ctypes.data_as(ctypes.c_void_p)
    rng = np.random.default_rng(8)
    for case in range(60):
        w, h, nv, nf = 37, 29, 20, 25
        F, u, v = rng.integers(0, nv, (nf, 3)), rng.uniform(-9, 45, nv), rng.uniform(-9, 38, nv)
        d, n = np.round(rng.uniform(1, 3, nv), case % 3), rng.standard_normal((nf, 3))
        want, got = _buffers(w, h, case % 2 == 0), _buffers(w, h, case % 2 == 0)
        render3d._raster_all(F, u, v, d, n, w, h, *want, case % 2 == 0)

        def run(faces=F, vertices=nv, width=w, z=got[0]):
            return call(ptr(faces), long(nf), ptr(u), ptr(v), ptr(d), long(vertices), ptr(n), long(width), long(h),
                        ptr(z), ptr(got[1]), ptr(got[2]), ptr(got[3]), ptr(got[4]))
        assert run(faces=None) == -1 and run(z=None) == -1
        assert run(width=-1) == -2 and run(width=2**62) == -2
        assert run(vertices=3) == -3
        assert not got[1].any()                                     # a refused call wrote nothing
        assert run() == 0
        for a, b in zip(want, got):
            assert a is None or a.tobytes() == b.tobytes()


def test_c_flight_has_the_bits_of_python(monkeypatch):
    """Set FULLSEYE_KERNELS_LIB to the built fullseye_kernels_capi library."""
    import ctypes
    import os
    path = os.environ.get("FULLSEYE_KERNELS_LIB")
    if not path:
        pytest.skip("FULLSEYE_KERNELS_LIB is not set")
    call = ctypes.CDLL(path).fsk_ball_flight
    call.restype = ctypes.c_int32
    real, long, ptr = ctypes.c_double, ctypes.c_int64, lambda x: None if x is None else x.ctypes.data_as(ctypes.c_void_p)
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
    n = 40
    for bp, p, v, w, dt in _flights(48):
        if "cl_scale" in bp:
            continue
        sphere = bp["cd"] == "sphere"
        with np.errstate(all="ignore"):
            try:
                want = ballistics.flight_ode(p, v, w, bp, n * dt, dt)
            except ArithmeticError:
                continue
        if not np.isfinite(want["p"]).all():
            continue
        ball = np.array([bp["radius"], bp["mass"], bp["area"], bp["rho"], bp["g"], -1.0 if sphere else bp["cd"],
                         -1.0 if bp["cl"] is None else bp["cl"], 0, 0, 0])
        state, P, V, W = np.r_[p, v, w].astype(float), *(np.full((n + 1, 3), np.nan) for _ in range(3))
        start = state.copy()
        assert call(ptr(ball), real(bp["spin_decay"]), real(dt), long(-1), ptr(state), ptr(P), ptr(V), ptr(W)) == -2
        assert call(ptr(ball), real(bp["spin_decay"]), real(dt), long(n), ptr(state), ptr(P), None, ptr(W)) == -1
        assert np.array_equal(state, start) and np.isnan(P).all()
        assert call(ptr(ball), real(bp["spin_decay"]), real(dt), long(n), ptr(state), ptr(P), ptr(V), ptr(W)) == 0
        _equal({"p": P, "v": V, "omega": W}, {k: want[k] for k in ("p", "v", "omega")}, sphere)
        assert np.array_equal(state, np.r_[P[-1], V[-1], W[-1]])
        ball[1] = 0.0
        moving = bp["rho"] > 0
        assert call(ptr(ball), real(0), real(dt), long(n), ptr(start), None, None, None) == (-4 if moving else 0)


def test_c_camera_gives_the_numbers_of_python(monkeypatch):
    """Set FULLSEYE_KERNELS_LIB to the built fullseye_kernels_capi library."""
    import ctypes
    import os
    path = os.environ.get("FULLSEYE_KERNELS_LIB")
    if not path:
        pytest.skip("FULLSEYE_KERNELS_LIB is not set")
    lib, long = ctypes.CDLL(path), ctypes.c_int64
    ptr = lambda x: None if x is None else x.ctypes.data_as(ctypes.c_void_p)  # noqa: E731
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
    for intr, dist, rng in _cameras(8):
        intr = np.r_[intr, 0.0][:5]
        X = np.column_stack([rng.uniform(-0.5, 0.5, (30, 2)), rng.uniform(1, 3, 30)])
        want = calib_lm._proj(X, intr, dist)
        out = [np.full(w.shape, np.nan) for w in want]
        assert lib.fsk_project_points(ptr(intr), ptr(dist), long(30), ptr(X), *(ptr(o) for o in out)) == 0
        for o, w in zip(out, want, strict=True):
            _near(o, w, np.abs(w).max())
        assert lib.fsk_project_points(ptr(intr), ptr(dist), long(30), ptr(X), ptr(out[0]), None, None, None) == 0
        assert lib.fsk_project_points(ptr(intr), ptr(dist), long(30), ptr(X), ptr(out[0]), ptr(out[1]), None, None) == -1
        assert lib.fsk_project_points(ptr(intr), ptr(dist), long(-3), ptr(X), ptr(out[0]), None, None, None) == -2
        xd, yd = X[:, 0].copy(), X[:, 1].copy()
        x, y = np.empty(30), np.empty(30)
        assert lib.fsk_undistort_points(ptr(dist), long(30), long(30), ptr(xd), ptr(yd), ptr(x), ptr(y)) == 0
        for g, w in zip((x, y), calib_lm._undistort_norm(xd, yd, dist), strict=True):
            _near(g, w, 1.0)
        xd[3] = np.nan
        assert lib.fsk_undistort_points(ptr(dist), long(30), long(30), ptr(xd), ptr(yd), ptr(x), ptr(y)) == -4


def test_c_shapes_of_regions(monkeypatch):
    """Set FULLSEYE_KERNELS_LIB to the built fullseye_kernels_capi library."""
    import ctypes
    import os
    path = os.environ.get("FULLSEYE_KERNELS_LIB")
    if not path:
        pytest.skip("FULLSEYE_KERNELS_LIB is not set")
    lib, long = ctypes.CDLL(path), ctypes.c_int64
    ptr = lambda x: x.ctypes.data_as(ctypes.c_void_p)  # noqa: E731
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
    for name, labels in _label_images():
        if labels.max() > 4 * labels.size:
            continue
        labels = np.ascontiguousarray(labels, np.int32)
        want = blob2d.blob_features(labels)
        n, found = want["n"], np.full(1, -7, np.int64)
        whole, real = np.empty((n + 2, 9), np.int64), np.empty((n + 2, 10))
        size = (long(labels.shape[0]), long(labels.shape[1]))
        assert lib.fsk_label_shapes(ptr(labels), *size, long(n + 2), ptr(whole), ptr(real), ptr(found)) == 0 and found[0] == n, name
        for i, k in ((0, "label"), (1, "bbox_r0"), (4, "bbox_c1"), (6, "holes")):
            np.testing.assert_array_equal(whole[:n, i], want[k], err_msg=name)
        for i, k in ((0, "row"), (5, "perimeter"), (6, "major"), (8, "angle")):
            np.testing.assert_allclose(real[:n, i], want[k], rtol=2.3e-10, err_msg=name)
        if n:                                                       # too little room: the count says how much is needed
            found[0] = -7
            assert lib.fsk_label_shapes(ptr(labels), *size, long(n - 1), ptr(whole), ptr(real), ptr(found)) == -2 and found[0] == n
    runs = [np.array(a, np.int64) for a in ([0, 0, 2], [1, 1, 0], [0, 4, 2], [3, 5, 6])]
    call = lambda k: lib.fsk_run_shapes(long(3), *map(ptr, runs), long(4), long(k), long(2), ptr(whole), ptr(real), ptr(found))  # noqa: E731
    whole, real = np.empty((2, 9), np.int64), np.empty((2, 10))
    assert call(6) == 0 and whole[:, 5].tolist() == [4, 4] and call(5) == -3


@needs_core
def test_c_edges_and_bytes(monkeypatch):
    """The C entries against the Python entries of the same kernels, which are compared with Python above."""
    import ctypes
    import os
    path = os.environ.get("FULLSEYE_KERNELS_LIB")
    if not path:
        pytest.skip("FULLSEYE_KERNELS_LIB is not set")
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "native")
    lib, long, real = ctypes.CDLL(path), ctypes.c_int64, ctypes.c_double
    ptr = lambda x: x.ctypes.data_as(ctypes.c_void_p)  # noqa: E731
    rng = np.random.default_rng(3)
    image = np.hypot(*np.mgrid[-30:30, -40:40]).clip(15, 25) / 25
    angle = rng.uniform(0, 6, 20)
    normals = np.column_stack([np.sin(angle), np.cos(angle)])
    centres = [30, 40] + 20 * normals
    want = native_kernels.try_line_edges(image, centres, normals, 6, 0.0)
    out, none = np.empty((20, 3)), np.empty(0)
    lines = np.column_stack([centres, normals])
    assert lib.fsk_line_edges(ptr(image), long(60), long(80), long(20), ptr(lines), long(6), long(0), ptr(none), ptr(out)) == 0
    assert np.isfinite(want).all()
    np.testing.assert_array_equal(out, want)
    assert lib.fsk_line_edges(ptr(image), long(60), long(80), long(20), ptr(lines), long(1 << 40), long(0), ptr(none), ptr(out)) == -2
    for kind, function in ((np.float32, lib.fsk_stretch_f32), (np.float64, lib.fsk_stretch_f64)):
        values, shown = rng.normal(0.5, 0.5, 5000).astype(kind), np.empty(5000, np.uint8)
        assert function(ptr(values), long(5000), real(0.1), real(0.8), ptr(shown)) == 0
        np.testing.assert_array_equal(shown, native_kernels.try_stretch_bytes(values, 0.1, 0.8))
    labels, table = rng.integers(-2, 90, 5000).astype(np.int32), rng.integers(0, 256, (7, 3)).astype(np.uint8)
    shown = np.empty((5000, 3), np.uint8)
    assert lib.fsk_paint_labels(ptr(labels), long(5000), ptr(table), long(7), ptr(shown)) == 0
    np.testing.assert_array_equal(shown, native_kernels.try_paint_labels(labels, table))
    assert lib.fsk_paint_labels(ptr(labels), long(5000), ptr(table), long(1), ptr(shown)) == -2


def _pictures():
    rng = np.random.default_rng(41)
    for i, (h, w) in enumerate([(1, 1), (1, 9), (9, 1), (2, 2), (3, 2), (17, 23), (40, 31), (64, 64)] * 3):
        yield (rng.random((h, w)), (rng.random((h, w)) > 0.5) * 1.0, rng.integers(0, 4, (h, w)) / 3.0)[i % 3], rng


def _picture_calls():
    import backends_alife
    import backends_decomp
    import backends_physics as physics
    import ops
    return {
        "heat_flow": lambda x, a, b, rng: physics.ph_heat_flow(x, a, b),
        "mean_curvature": lambda x, a, b, rng: physics.ph_mean_curvature_motion(x, a / 6, b),
        "tv_flow": lambda x, a, b, rng: physics.ph_total_variation_flow(x, a / 4, b),
        "perona_malik": lambda x, a, b, rng: physics.ph_perona_malik(x, a, b),
        "reaction_diffusion": lambda x, a, b, rng: physics.ph_reaction_diffusion(x, a, b),
        "gauss_blur": lambda x, a, b, rng: physics._gauss_blur(x, 0.2 + 3 * a, (1.0, -1.0, 0.0)[int(b * 2.99)]),
        "gray_scott": lambda x, a, b, rng: backends_alife.alife_gray_scott(x, a, b),
        "curvature_flow": lambda x, a, b, rng: backends_alife.alife_curvature_flow(x, a, b),
        "tv_structure": lambda x, a, b, rng: backends_decomp._tv_structure(x, a, 12),
        "persistence": lambda x, a, b, rng: ops._persistence_map(x, a * 0.5, b),
        "merge_moments": lambda x, a, b, rng: np.stack(ops._merge_central_moments(x, x * 0.3, x - 0.5, x * 0.2, 1 + 2 * int(5 * a), int(b >= 0.5))),
    }


@needs_core
@pytest.mark.parametrize("name", ["heat_flow", "mean_curvature", "tv_flow", "perona_malik", "reaction_diffusion", "gauss_blur", "gray_scott",
                                  "curvature_flow", "tv_structure", "persistence", "merge_moments"])
def test_picture_kernels_have_the_bits_of_python(name, monkeypatch):
    call, used = _picture_calls()[name], 0
    real = native_kernels.try_picture

    def spy(kernel, *args, **kw):
        nonlocal used
        done = real(kernel, *args, **kw)
        used += done is not None and kernel == name
        return done
    monkeypatch.setattr(native_kernels, "try_picture", spy)
    for x, rng in _pictures():
        a, b = rng.random(2)
        for picture in (x, np.asfortranarray(x), x[::-1, ::-1], x.astype(np.float32).astype(np.float64)):
            before = picture.copy()
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
            want = call(picture, a, b, rng)
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "native" if min(x.shape) > 1 else "auto")
            got = call(picture, a, b, rng)
            assert got.dtype == want.dtype and got.shape == want.shape
            np.testing.assert_array_equal(got, want)
            np.testing.assert_array_equal(picture, before)
    assert used >= 16                                           # below 64 pixels Python does it


@needs_core
def test_a_picture_with_nan_is_left_to_python(monkeypatch):
    import backends_physics as physics
    x = np.random.default_rng(5).random((20, 20))
    x[3, 4] = np.nan
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "auto")
    assert native_kernels.try_picture("gauss_blur", x, (1.0, 1.0)) is None
    got = physics._gauss_blur(x, 1.0)
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
    np.testing.assert_array_equal(got, physics._gauss_blur(x, 1.0))


@needs_core
def test_picture_kernel_of_the_c_interface(monkeypatch):
    import ctypes
    import os
    path = os.environ.get("FULLSEYE_KERNELS_LIB")
    if not path:
        pytest.skip("FULLSEYE_KERNELS_LIB is not set")
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "native")
    lib, long = ctypes.CDLL(path), ctypes.c_int64
    ptr = lambda x: x.ctypes.data_as(ctypes.c_void_p)  # noqa: E731
    x, settings = np.random.default_rng(6).random((4, 12, 15)), np.array([3.0, 1.0])
    out = np.empty_like(x)
    call = lambda name, width: lib.fsk_picture(name, ptr(x), long(12), long(width), ptr(settings), long(2), ptr(out))  # noqa: E731
    assert call(b"merge_moments", 15) == 0
    np.testing.assert_array_equal(out, native_kernels.try_picture("merge_moments", x, settings))
    assert call(b"no such kernel", 15) < 0 and call(None, 15) < 0 and call(b"merge_moments", -1) < 0


# ------------------------------------------------------------------ point clouds

def _thinners():
    import feat_fpfh
    import pcl_filter
    import pointcloud
    return pointcloud.voxel_downsample, pcl_filter.voxel_grid_downsample, feat_fpfh.voxel_downsample


@needs_core
@pytest.mark.parametrize("which", [0, 1, 2])
def test_thinned_points_have_the_bits_of_python(which, monkeypatch):
    call, rng = _thinners()[which], np.random.default_rng(8)
    clouds = [rng.normal(0, 1, (n, 3)) for n in (1, 2, 50, 3000)]
    clouds += [rng.integers(-3, 4, (500, 3)) * 0.1, np.zeros((40, 3)), -0.0 * np.ones((3, 3)), rng.normal(1e6, 1, (800, 3)),
               rng.normal(0, 1, (300, 3)) * [1e6, 1.0, 1e-6], np.asfortranarray(rng.random((200, 3))), rng.random((400, 3))[::-2],
               rng.normal(0, 1, (300, 3)) * 1e9]          # the last: more than 2**64 cells
    for P in clouds:
        for side in (0.1, 0.3, 7.0):
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
            want = call(P, side)
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "native")
            got = call(P, side)
            assert _last() == ("kernel:thin_points", "native")
            np.testing.assert_array_equal(got, want)
            assert got.flags.c_contiguous and got.flags.writeable


@needs_core
def test_points_too_far_apart_for_the_grid_are_left_to_python(monkeypatch):
    P = np.array([[0.0, 0, 0], [1e18, 0, 0]])
    assert native_kernels.try_thin_points(P, (0, 0, 0), 0.1) is None
    assert native_kernels.try_thin_points(P, (0, 0, 0), np.nan) is None


@needs_core
def test_thinned_points_of_the_c_interface():
    import ctypes
    import os
    path = os.environ.get("FULLSEYE_KERNELS_LIB")
    if not path:
        pytest.skip("FULLSEYE_KERNELS_LIB is not set")
    lib, long, real = ctypes.CDLL(path), ctypes.c_int64, ctypes.c_double
    ptr = lambda x: x.ctypes.data_as(ctypes.c_void_p)  # noqa: E731
    P, origin, count = np.random.default_rng(9).random((500, 3)), np.zeros(3), np.zeros(1, np.int64)
    out = np.empty_like(P)
    assert lib.fsk_thin_points(ptr(P), long(500), ptr(origin), real(0.2), ptr(out), ptr(count)) == 0
    np.testing.assert_array_equal(out[:count[0]], native_kernels.try_thin_points(P, origin, 0.2))
    assert lib.fsk_thin_points(ptr(P), long(500), ptr(origin), real(0.0), ptr(out), ptr(count)) < 0
    assert lib.fsk_thin_points(None, long(500), ptr(origin), real(0.2), ptr(out), ptr(count)) < 0


# ------------------------------------------------------------------ operators of a picture and two settings

_AB = {"backends_imgtools": ["it_crop_part"], "backends_transform2": ["tf_log_polar"],
       "backends_aug": ["aug_vignette", "aug_rolling_shutter", "aug_barrel"],
       "backends_alife": ["alife_cyclic_ca", "alife_reaction_bz", "alife_life_step", "alife_turing", "alife_dla"],
       "backends_alife2": ["alife_langton_ant", "alife_wolfram1d", "alife_lenia", "alife_sandpile"],
       "backends_deform": ["deform_ffd", "deform_mls"]}


@needs_core
@pytest.mark.parametrize("module, name", [(m, n) for m, names in _AB.items() for n in names])
def test_operators_of_two_settings_agree_with_python(module, name, monkeypatch):
    import importlib
    call, used = getattr(importlib.import_module(module), name), 0
    settings = [(0.0, 0.0), (1.0, 1.0), (0.0, 1.0), (1.0, 0.0), (0.5, 0.5), (-0.5, 1.5), (1.5, -0.5)]
    for i, (x, rng) in enumerate(_pictures()):
        for a, b in [settings[i % 7], rng.random(2)]:
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
            want = call(x, a, b)
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "auto")
            native_filters.clear_native_routes()
            got = call(x, a, b)
            used += ("kernel:picture", "native") in [(r["op"], r["route"]) for r in native_filters.native_routes()]
            assert got.dtype == want.dtype and got.shape == want.shape, (x.shape, a, b)
            np.testing.assert_allclose(got, want, rtol=0, atol=2.3e-10, err_msg=str((i, x.shape, a, b)))
    assert used >= 16                                           # below 64 pixels Python does it
    for bad in (np.nan, np.inf):                                 # not finite: the same answer, or the same error
        answers = []
        for backend in ("python", "auto"):
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", backend)
            try:
                answers.append(call(x, bad, 0.5))
            except (ValueError, OverflowError) as error:
                answers.append(str(error))
        assert type(answers[0]) is type(answers[1])
        if isinstance(answers[0], str):
            assert answers[1] == answers[0]
        else:
            np.testing.assert_allclose(answers[1], answers[0], rtol=0, atol=2.3e-10)


# ------------------------------------------------------------------ lists of numbers

def _outline(rng, i):
    n = int(rng.integers(2, 40))
    return rng.integers(0, 6, (n, 2)) * 1.0 if i % 3 == 0 else np.cumsum(rng.normal(1.0 if i % 3 == 1 else 0.2, 0.6, (n, 2)), 0)


def _knots(rng, i, degree):
    inner = np.sort(rng.random(int(rng.integers(0, 6)))) if i % 2 else np.repeat(0.5, i % 3)
    return np.r_[np.zeros(degree + 1), inner, np.ones(degree + 1)]


def _flow(rng, i):
    f = rng.normal(0, 1, (2, int(rng.integers(1, 12)), int(rng.integers(1, 12))))
    f[rng.random(f.shape) < 0.1 * (i % 3)] = (np.nan, np.inf, -np.inf, 40.0)[i % 4]
    return np.zeros_like(f) if i % 7 == 0 else f


def _query(rng, i):
    import occupancy
    size = rng.integers(1, 7, 3)
    points = rng.uniform(-2, 3, (30, 3))
    points[0] = (np.nan, 1e300, 0.5)[i % 3]
    return occupancy.query_distance(rng.random(size), ((-1, 2), (0, 1.5), (-1, 1)), size, points, ("trilinear", "nearest")[i % 2])


def _scores(rng, i):
    shape = (300, 260) if i % 20 == 0 else tuple(rng.integers(1, 40, 2))
    m = rng.random(shape) if i % 2 else rng.integers(-1, 5, shape) / 4.0
    if i % 9 == 0:
        m[0, 0] = np.nan
    return m, (0.3, -1.0, 0.9)[i % 3], int(rng.integers(0, 30)), int(rng.integers(0, 6))


def _list_calls():
    import backends_halcon_ext as shapes
    import laneops
    import mvtext
    import numpy_twins
    import ocrclassic
    import perpetual
    import pivops
    import shapematch
    import splinecoef
    turns = [0, np.pi / 4, np.pi / 6, np.pi / 2, 3 * np.pi / 4]
    return {
        "profile_minima": lambda r, i: ocrclassic._profile_minima(r.integers(0, 4, int(r.integers(16, 90)))),
        "polyline_crosses": lambda r, i: laneops._polyline_self_intersects(_outline(r, i)),
        "spline_basis": lambda r, i: mvtext._basis(np.r_[0, 1, r.uniform(-0.1, 1.1, 20)], _knots(r, i, i % 4), i % 4),
        "co_occurrence": lambda r, i: numpy_twins.graycomatrix(r.integers(0, 8, r.integers(1, 20, 2)).astype(np.uint8), [1, 3, 2.5],
                                                               turns, 8 + i % 2, symmetric=i % 2 == 0, normed=i % 3 == 0),
        "splat": lambda r, i: perpetual._splat(9, 11, r.uniform(-1, 10, 50), r.uniform(-1, 12, 50), 0.7 if i % 2 else r.random(50)),
        "piv_outliers": lambda r, i: pivops.piv_outlier_mask(_flow(r, i), 2.0, 0.1 * (i % 2)),
        "grid_query": _query,
        "best_matches": lambda r, i: shapematch._nms_from_map(*_scores(r, i)),
        "skeletonize": lambda r, i: numpy_twins.skeletonize(np.kron(r.random((9, 8)) > 0.4, np.ones((1 + i % 5, 1 + i % 4)))),
        "cubic_coefficients": lambda r, i: splinecoef._cubic_coefficients_reflect(r.random(r.integers(1, 40, 2))),
        "ellipse": lambda r, i: shapes._gen_ellipse(r.random(r.integers(1, 40, 2)), *(r.integers(0, 5, 2) / 4)),
        "rectangle": lambda r, i: shapes._gen_rectangle2(r.random(r.integers(1, 40, 2)), *(r.integers(0, 13, 2) / 12)),
    }


@needs_core
@pytest.mark.parametrize("name", ["profile_minima", "polyline_crosses", "spline_basis", "co_occurrence", "splat", "piv_outliers",
                                  "grid_query", "best_matches", "skeletonize", "cubic_coefficients", "ellipse", "rectangle"])
def test_list_kernels_have_the_bits_of_python(name, monkeypatch):
    call, used = _list_calls()[name], 0
    for i in range(120):
        monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
        want = call(np.random.default_rng(i), i)
        monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "auto")
        native_filters.clear_native_routes()
        got = call(np.random.default_rng(i), i)
        used += "native" in [r["route"] for r in native_filters.native_routes()]
        assert type(got) is type(want), i
        if isinstance(want, np.ndarray):
            assert got.dtype == want.dtype, i
        np.testing.assert_array_equal(got, want, err_msg=str(i))
    assert used > 30


@needs_core
@pytest.mark.parametrize("name, lists, settings, size", [
    ("nothing", [np.ones(20)], (), 3), ("profile_minima", [np.ones(20)], (), 3), ("profile_minima", [], (), 1),
    ("polyline_crosses", [np.ones(21)], (), 1), ("spline_basis", [np.ones(20), np.ones(6)], (3,), 40),
    ("co_occurrence", [np.ones(20), np.ones(2), np.ones(1)], (4, 5, 2, 0, 0), 8), ("splat", [np.ones(20), np.ones(19), np.ones(1)], (3, 3), 9),
    ("piv_outliers", [np.ones(20)], (3, 3, 2, 0.1), 9), ("grid_query", [np.ones(20), np.ones(6), np.ones(3)], (1e9, 1e9, 1e9, 0), 1),
    ("best_matches", [np.ones(20)], (0, 0, 0), 4), ("best_matches", [np.ones(20)], (5, 0, 1.5), 4)])
def test_lists_that_do_not_fit_are_refused(name, lists, settings, size, monkeypatch):
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "auto")
    assert native_kernels.try_lists(name, lists, settings, size) is None
    assert "panic" not in str(native_filters.native_routes()[-1])


@needs_core
def test_lists_of_the_c_interface():
    import ctypes
    import os
    path = os.environ.get("FULLSEYE_KERNELS_LIB")
    if not path:
        pytest.skip("FULLSEYE_KERNELS_LIB is not set")
    call, long = ctypes.CDLL(path).fsk_lists, ctypes.c_int64
    ptr = lambda x: x.ctypes.data_as(ctypes.c_void_p)  # noqa: E731
    ys, xs, weight, size = np.random.default_rng(3).uniform(0, 8, (3, 30)).tolist() + [np.array([9.0, 10.0])]
    lists = [np.array(x) for x in (ys, xs, weight)]
    table, sizes, out = (ctypes.c_void_p * 3)(*[x.ctypes.data for x in lists]), np.full(3, 30), np.empty((9, 10))
    sizes = sizes.astype(np.int64)
    assert call(b"splat", table, ptr(sizes), long(3), ptr(size), long(2), ptr(out), long(90)) == 0
    np.testing.assert_array_equal(out, native_kernels.try_lists("splat", lists, size, (9, 10)))
    for bad in [(b"nothing", table, 3, 90), (b"splat", None, 3, 90), (b"splat", table, 2, 90), (b"splat", table, 3, 89), (None, table, 3, 90)]:
        assert call(bad[0], bad[1], ptr(sizes), long(bad[2]), ptr(size), long(2), ptr(out), long(bad[3])) < 0


def _wide(rng, i):
    """A picture of many shapes, at times with few values or without any change."""
    x = rng.random((int(rng.integers(2, 40)), int(rng.integers(2, 40))))
    return np.round(x * 3) / 3 if i % 3 == 0 else np.full_like(x, 0.5) if i % 17 == 1 else x


def _boxes(rng, ink):
    ends = [np.sort(rng.choice(n + 1, 2, replace=False)) for _ in range(4) for n in ink.shape]
    return [(int(r[0]), int(c[0]), int(r[1]), int(c[1])) for r, c in zip(ends[::2], ends[1::2])]


def _holes(rng, i):
    x = _wide(rng, i)
    if i % 4 == 0:
        x[rng.random(x.shape) < 0.02] = (np.nan, np.inf)[i // 4 % 2]
    return x


def _blur_context(rng, i):
    from types import SimpleNamespace
    m = _wide(rng, i)
    m[rng.random(m.shape) < 0.3] = np.nan
    return rng.uniform(-2, 40, (int(rng.integers(8, 30)), 2)), SimpleNamespace(blurmap=m, blur=1.25)


def _industry_calls():
    import os

    import anomaly_patch
    import backends_measure1d
    import blob2d
    import contours_xld
    import featmatch
    import matching
    import matching3d
    import ocrclassic
    import optscene
    import pointcloud
    import qrsym
    import segcontour
    import shapefeat
    import stereo

    def rows(r, i):
        ink = _wide(r, i)
        return ocrclassic._line_rows(ink, _boxes(r, ink))

    def region(r, i):
        x = _wide(r, i)
        return segcontour._cen_solve(x - 0.5, float(r.uniform(0.01, 0.5)), x, *r.normal(0, 0.1, (2, *x.shape)), int(r.integers(0, 30)))

    def paths(r, i):
        costs = r.random((*r.integers(1, 12, 2), int(r.integers(1, 9)))).round(1 + i % 3)
        four, total = i % 2 == 0, np.zeros_like(costs)
        if os.environ["FULLSEYE_KERNELS_BACKEND"] == "auto":
            done = native_kernels.try_lists("path_costs", [costs], (*costs.shape, 4 if four else 2, 0.1, 0.6), costs.shape)
            if done is not None:
                return done
        for down, right in [(0, 1), (0, -1), (1, 0), (-1, 0)][:4 if four else 2]:
            stereo._aggregate_dir_into(costs, total, down, right, 0.1, 0.6)
        return total

    def peaks(r, i):
        x = _wide(r, i)
        return tuple(featmatch._orientations(x, *(int(r.integers(0, n)) for n in x.shape), float(r.uniform(0.5, 3))))

    def marks(r, i):
        b = np.kron(r.integers(0, 2, (6, 7)), np.ones((3, 3), int))
        one = np.pad(np.pad(np.ones((3, 3), int), 1), 1, constant_values=1)
        for _ in range(3):
            y, x, s = int(r.integers(0, 5)), int(r.integers(0, 7)), 1 + i % 2
            b[y:y + 7 * s, x:x + 7 * s] = np.kron(one, np.ones((s, s), int))[:b.shape[0] - y, :b.shape[1] - x]
        found = qrsym._finder_candidates(b.astype(np.uint8))
        found = found + [(q + 0.5, c, h, v) for q, c, h, v in found] + [(3.0, 30.0 * k, 7.0, 7.0) for k in range(4)]
        return tuple(np.ravel(found)) + tuple(np.ravel(qrsym._cluster(found)))
    def inside(r, i):
        parts = [r.normal(0, 5, (int(r.integers(1, 12)), 2)).round(i % 3) for _ in range(6)]
        closed = [np.r_[p, p[:1] + (1e-9 if i % 4 == 0 else 0.0)] for p in parts[:4]]
        return tuple(contours_xld.test_xld_point({"cs": closed + parts[4:]}, *r.normal(0, 2, 2).round(i % 3)))

    def scores(r, i):
        x = _wide(r, i) + (0, 1e3, 0, 1e6)[i % 4]
        h, w = (int(r.integers(1, n + 1)) for n in x.shape)
        t, out = r.normal(0, 1, (h, w)), np.zeros(x.shape)
        matching._ncc_exact_windows(out, x, t / np.linalg.norm(t), np.argwhere(np.ones((x.shape[0] - h + 1, x.shape[1] - w + 1)))[::3], h, w)
        return out

    def features(r, i):
        p = r.normal(0, 1, (int(r.integers(3, 40)), 3)).round((0, 1, 9)[i % 3])
        v = r.normal(0, 1, p.shape) if i % 2 else np.tile([0.0, 0.0, 1.0], (len(p), 1))
        return pointcloud._spfh(p, v / np.linalg.norm(v, axis=1)[:, None], r.integers(0, len(p), (len(p), 6)), (11, 8, 1)[i % 3])

    def descriptor(r, i):
        x = _wide(r, i)
        return featmatch._sift_descriptor(x, *(int(r.integers(0, n)) for n in x.shape), float(r.uniform(-7, 7)), float(r.uniform(0.5, 4)))

    def patches(r, i):
        x = _wide(r, i) + (0, 1e9)[i % 5 == 0]
        return matching3d._descriptors(x, np.c_[r.integers(0, x.shape[0], 12), r.integers(0, x.shape[1], 12)], 1 + i % 6)

    import backends_xldgeom
    import mathgeometry
    import mvmorph
    import qrsym
    import render3d
    import segcontour
    import tools_geom

    def simplify(r, i):
        points = np.cumsum(r.normal(0, 1, (int(r.integers(3, 120)), 2)), 0)
        points = points.round(i % 3) if i % 2 else points
        if i % 5 == 0:
            points[-1] = points[0]
        return backends_xldgeom._dp(points, float(r.choice([0, 0.5, 1, r.random()])))

    def directed(r, i):
        x = _wide(r, i)
        row, col = r.normal(0, 1, x.shape), r.normal(0, 1, x.shape)
        if i % 2:
            row, col = row.round(), col.round()
        return tools_geom.hough_line_trans_dir(x > 0.5, row, col, int(r.integers(1, 200)))

    def triangles(r, i):
        n = int(r.integers(4, 60))
        points = r.normal(0, 1, (n, 3))
        return points.round(i % 2) if i % 3 else points, r.integers(0, n, (int(r.integers(1, 90)), 3))

    def basis(r, i):
        degree = int(r.integers(1, 5))
        n = degree + 1 + int(r.integers(0, 9))
        inner = np.sort(r.random(n - degree - 1).round(1 + i % 4))
        knots = np.r_[np.zeros(degree + 1), inner, np.ones(degree + 1)]
        return mathgeometry._bspline_basis_local(knots, degree, n, r.random(int(r.integers(8, 50))).round(1 + i % 3))

    def flood(r, i):
        x = _wide(r, i)
        x = x.round(1) if i % 2 else x
        seeds = np.where(r.random(x.shape) > 0.95, r.integers(1, 9, x.shape), 0)
        return blob2d._flood_from_the_top(seeds, x > 0.3, x)

    def parts(r, i):
        x = _wide(r, i)
        return mvmorph._same_value_components((x * 3).astype(np.int64), r.random(x.shape) > 0.2)

    def slope(r, i):
        x = _wide(r, i) - 0.4
        return segcontour._godunov(x, np.sign(r.integers(-1, 2, x.shape)).astype(float))

    def solid(r, i):
        n = int(r.integers(1, 30))
        a, b, c = r.normal(0, 1, (3, n, 3))
        if i % 3 == 0:
            a, b, c = a.round(), b.round(), c.round()
        dims = tuple(int(k) for k in r.integers(1, 9, 3))
        return render3d._interior_mask(a, b, c, np.full(3, -1.0), dims, 0.25 + 0.25 * (i % 2), i % 3)

    return {
        "polyline_distance": lambda r, i: shapefeat._dist_to_polyline(r.normal(0, 5, (20, 2)).round(i % 4), r.normal(0, 5, (int(r.integers(2, 30)), 2)).round(i % 4)),
        "window_scores": scores,
        "profile_edges": lambda r, i: tuple(np.ravel(backends_measure1d._profile_edges(np.repeat(r.integers(0, 3, 30), 1 + i % 5) / 2.0 if i % 4 == 0 else r.random(int(r.integers(2, 70)))))),
        "curve_erode": lambda r, i: segcontour._si(_wide(r, i) > 0.3),
        "curve_dilate": lambda r, i: segcontour._is(_wide(r, i) > 0.7),
        "gradient_descriptor": descriptor,
        "point_features": features,
        "simplify_line": simplify,
        "directed_lines": directed,
        "vertex_normals": lambda r, i: render3d._vertex_normals(*triangles(r, i)),
        "upwind_slope": slope,
        "nurbs_basis": basis,
        "flood_down": flood,
        "code_penalty": lambda r, i: qrsym._penalty((r.random((11 + i % 30,) * 2) > r.uniform(0.1, 0.9)).astype(np.uint8)),
        "equal_parts": parts,
        "solid_cells": solid,
        "patches": patches,
        "mask_borders": lambda r, i: tuple(contours_xld._trace_mask_boundaries(_wide(r, i) > r.uniform(0.1, 0.9))),
        "points_inside": inside,
        "hull": lambda r, i: blob2d._monotone_chain(r.normal(0, 2, (int(r.integers(1, 60)), 2)).round(i % 4)),
        "line_filter": lambda r, i: shapefeat._conv1(_wide(r, i), r.random(2 * int(r.integers(0, 50)) + 1), i % 2),
        "ellipse_feet": lambda r, i: shapefeat._ell_foot(r.uniform(-4, 9, 5), r.normal(0, 8, (20, 2))),
        "polyline_thin": lambda r, i: shapefeat._thin(np.cumsum(r.normal(0, 1, (int(r.integers(8, 60)), 2)), 0).round(i % 4), float(r.uniform(0, 2))),
        "map_median": lambda r, i: shapefeat._points_blur(*_blur_context(r, i)),
        "line_profile": lambda r, i: backends_measure1d._sample(_holes(r, i), r.integers(0, 13) / 12, r.integers(0, 5) / 4, (0.0, 1.0, 2.5)[i % 3]),
        "text_rows": rows,
        "capsules": lambda r, i: ocrclassic._capsule_coverage(np.c_[r.uniform(-9, 9, (4, 4)), r.uniform(0.2, 3, 4)], 1 + i % 4),
        "otsu": lambda r, i: ocrclassic._otsu(_wide(r, i).ravel() * 10.0 ** (i % 5) - i, (256, 7)[i % 2]),
        "lbp_riu2": lambda r, i: anomaly_patch._lbp_riu2(_wide(r, i), int(r.integers(1, 6))),
        "level_set_area": lambda r, i: segcontour._area_from_phi(_wide(r, i) * 6 - 3),
        "convex_region": region,
        "mirror_blur": lambda r, i: optscene._gauss_blur(_wide(r, i) if i % 2 else r.random((20, 21)), float(r.uniform(0.2, 6 if i % 2 == 0 else 0.6))),
        "census": lambda r, i: stereo.census_transform(_wide(r, i), (3, 5, 7)[i % 3]),
        "path_costs": paths,
        "gradient_peaks": peaks,
        "finder_marks": marks,
    }


@needs_core
@pytest.mark.parametrize("name", ["line_filter", "ellipse_feet", "polyline_thin", "map_median", "line_profile", "text_rows", "capsules",
                                  "otsu", "lbp_riu2", "level_set_area", "convex_region", "mirror_blur", "census", "path_costs", "gradient_peaks",
                                  "finder_marks", "mask_borders", "points_inside", "hull", "polyline_distance",
                                  "window_scores", "profile_edges", "curve_erode", "curve_dilate", "gradient_descriptor",
                                  "point_features", "patches", "simplify_line", "directed_lines", "vertex_normals",
                                  "upwind_slope", "nurbs_basis", "flood_down", "code_penalty", "equal_parts", "solid_cells"])
def test_kernels_of_measuring_and_inspection_agree_with_python(name, monkeypatch):
    call, used = _industry_calls()[name], 0

    def flat(answer):
        parts = answer.values() if isinstance(answer, dict) else answer if isinstance(answer, tuple) else (answer,)
        return [None if p is None else np.asarray(p) for p in parts]
    for i in range(150):
        monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
        want = call(np.random.default_rng(i), i)
        monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "auto")
        native_filters.clear_native_routes()
        got = call(np.random.default_rng(i), i)
        used += "native" in [r["route"] for r in native_filters.native_routes()]
        assert type(got) is type(want), i
        want, got = flat(want), flat(got)
        assert len(want) == len(got)
        for w, g in zip(want, got):
            if w is None:
                assert g is None
                continue
            assert w.dtype.kind == g.dtype.kind and w.shape == g.shape, i
            if w.dtype.kind != "f":
                np.testing.assert_array_equal(g, w, err_msg=str(i))
            np.testing.assert_allclose(g, w, rtol=2.3e-10, atol=2.3e-10, err_msg=str(i))
    assert used > 70


@needs_core
def test_the_threshold_uses_the_bins_of_numpy(monkeypatch):
    """Values on the edges of the bins: numpy corrects the bin after its first guess."""
    import ocrclassic
    rng = np.random.default_rng(5)
    for i in range(300):
        lo, step, n = rng.uniform(-3, 3), rng.uniform(0.001, 0.3), int(rng.integers(5, 60))
        values = lo + step * rng.integers(0, n + 1, 90)
        values[:2] = lo, lo + step * n
        answers = []
        for backend in ("python", "native"):
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", backend)
            answers.append(ocrclassic._otsu(values, n))
        assert answers[1] == pytest.approx(answers[0], rel=2.3e-10, abs=1e-12), i


@needs_core
def test_disparities_are_the_same(monkeypatch):
    import stereo
    left = np.random.default_rng(2).random((30, 44))
    left[3, 4] = np.nan
    for paths in (2, 4):
        answers = []
        for backend in ("python", "native"):
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", backend)
            answers.append(stereo.disparity_sgm(left, np.roll(left, -3, 1), 8, paths=paths))
        np.testing.assert_array_equal(answers[1], answers[0])


@needs_core
def test_near_points_are_those_of_scipy(monkeypatch):
    from scipy.spatial import cKDTree
    monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "auto")
    native_filters.clear_native_routes()
    for i in range(200):
        rng = np.random.default_rng(i)
        n = int(rng.integers(6, 300))
        p = rng.normal(0, 1, (n, 3)) * (1, 1, (0, 1, 1e-6)[i % 3]) + (0, 1e6)[i % 5 == 0]
        if i % 4 == 0:
            p[:n // 30] = p[n // 2:n // 2 + n // 30]
        if i % 7 == 0:
            p = p.round(i % 3)
        k = int(rng.integers(2, min(n, 30) + 1))
        want, got = cKDTree(p).query(p, k=k), native_kernels.near_points(p, k)
        np.testing.assert_array_equal(got[0], want[0])
        np.testing.assert_array_equal(got[1], want[1], err_msg=str(i))
        np.testing.assert_array_equal(native_kernels.near_points(p, k, numbers=False), want[0])
    routes = [r["route"] for r in native_filters.native_routes()]
    assert "native" in routes
    p[0] = np.nan
    with pytest.raises(ValueError):
        native_kernels.near_points(p, 3)


def _step_picture(rng, i):
    """Steps, blurred steps, noise, few grey values: edges of equal strength are common here."""
    from scipy.ndimage import gaussian_filter
    h, w = int(rng.integers(30, 80)), int(rng.integers(30, 90))
    x = np.zeros((h, w))
    y, z = int(rng.integers(2, h // 2)), int(rng.integers(2, w // 2))
    x[y:y + h // 2 - 1, z:z + w // 2 - 1] = rng.choice([1.0, 0.8, 0.5])
    if i % 4 == 1:
        x = gaussian_filter(x, 0.8)
    if i % 4 == 2:
        x = np.clip(x + 0.02 * rng.standard_normal(x.shape), 0, 1)
    if i % 4 == 3:
        x = np.round(gaussian_filter(rng.random((h, w)), 1.0) * 30) / 30
    return x


@needs_core
def test_equal_edges_are_chosen_as_python_chooses_them(monkeypatch):
    import backends_measure1d as m
    import metrology
    names = ("m1_measure_pos", "m1_measure_pairs", "m1_fuzzy_measure_pos", "m1_measure_thresh")
    for i in range(400):
        rng = np.random.default_rng(i)
        x = _step_picture(rng, i)
        a, b = (float(rng.choice([0, 0.25, 0.5, 0.75, 1, rng.random()])) for _ in range(2))
        h, w = x.shape
        model = metrology.create_metrology_model()
        metrology.add_metrology_object_circle_measure(model, h / 2, w / 2, min(h, w) / 4)
        answers = []
        for backend in ("python", "auto"):
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", backend)
            found = metrology.apply_metrology_model(model, x)[0]
            answers.append([getattr(m, n)(x, a, b) for n in names] + [found["edge_points"], found["amplitudes"]])
        for name, want, got in zip(names + ("points", "amplitudes"), *answers):
            if isinstance(want, dict):
                assert len(want["cs"]) == len(got["cs"]), (name, i, a, b)
                want, got = np.array(want["cs"]), np.array(got["cs"])
            assert np.shape(want) == np.shape(got), (name, i)
            np.testing.assert_allclose(got, want, rtol=2.3e-10, atol=2.3e-10, err_msg="%s %d" % (name, i))


@needs_core
@pytest.mark.parametrize("name", ["dither", "full_rectangle", "rebuild_peaks", "grey_classes", "thin_plate", "unwrap_phase", "shock",
                                  "polyline", "turned_sums", "fill_hole", "circle"])
def test_pictures_with_steps_and_equal_values_give_the_python_answer(monkeypatch, name):
    import arrayform
    import backends_deform
    import backends_filters2
    import backends_inverse
    import backends_regions2
    import backends_segment2
    import backends_transform2
    import blob2d
    import complexops
    import imagedraw
    import ops

    def lines(x, i):
        r = np.random.default_rng(i)
        points = r.uniform(-20, 90, (int(r.integers(8, 40)), 2)).round(i % 3)
        return imagedraw._polyline_mask(x.shape, points, bool(i % 2))

    def plate(x, i):
        r = np.random.default_rng(i)
        points = [r.uniform(0, 9, (int(r.integers(1, 60)), 2)).round(i % 3) for _ in range(2)]
        return backends_deform._tps_eval(points[0], r.normal(0, 1, points[0].shape), r.normal(0, 1, (3, 2)), points[1])

    calls = {"dither": lambda x, i: ops._dither_floyd_steinberg(x, i % 9 / 8, 0.5),
             "full_rectangle": lambda x, i: arrayform.max_all_ones_rect(x > i % 7 / 8),
             "rebuild_peaks": lambda x, i: blob2d._reconstruct_by_dilation(x - (0.1, 0.25)[i % 2], x),
             "grey_classes": lambda x, i: backends_segment2.sg_kmeans_intensity(x, i % 9 / 8, 0.5),
             "shock": lambda x, i: backends_filters2.f2_shock(x, i % 9 / 8, 0.5),
             "polyline": lines,
             "turned_sums": lambda x, i: backends_transform2.tf_radon_sinogram(x, i % 5 / 4, 0.5),
             "fill_hole": lambda x, i: backends_inverse.iv_gradient_inpaint(x, i % 5 / 4, 0.5),
             "circle": lambda x, i: backends_regions2.r2_smallest_circle((x > 0.4) * 1.0, i % 5 / 4, 0.5),
             "thin_plate": plate,
             "unwrap_phase": lambda x, i: complexops.phase_unwrap(np.angle(np.exp(1j * (5 + i % 20) * x)))}
    used = 0
    for i in range(300):
        x = (_step_picture if i % 3 else _wide)(np.random.default_rng(i), i)
        answers = []
        for backend in ("python", "auto"):
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", backend)
            native_filters.clear_native_routes() if hasattr(native_filters, "clear_native_routes") else None
            answers.append(calls[name](x, i))
        used += "native" in [r["route"] for r in native_filters.native_routes()]
        want, got = answers
        if want is None:
            assert got is None
        elif name in ("thin_plate", "unwrap_phase", "turned_sums"):
            np.testing.assert_allclose(got, want, rtol=2.3e-10, atol=2.3e-10, err_msg=str(i))
        else:
            np.testing.assert_array_equal(got, want, err_msg=str(i))
    assert used > 150


@needs_core
def test_symbols_are_drawn_bit_by_bit_as_in_python(monkeypatch):
    import barcode1d
    import qrsym
    import symrender
    rng = np.random.default_rng(3)
    symbols = [qrsym.qr_encode("HELLO 123"), rng.random((14, 20)) > 0.5, barcode1d.encode_barcode1d("ABC123")]
    used = 0
    for i in range(90):
        settings = {"module_px": rng.uniform(1, 6), "rotate_deg": rng.choice([0, 45, 90, rng.uniform(0, 360)]),
                    "tilt_deg": rng.choice([0, 30]), "ink_gain": rng.choice([0, 0.2, -0.2]), "supersample": 1 + i % 5,
                    "offset_px": (0.5 * (i % 2), 0.0), "dot": 0.7 if i % 4 == 0 and i % 3 < 2 else None}
        answers = []
        for backend in ("python", "auto"):
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", backend)
            native_filters.clear_native_routes()
            answers.append(symrender.render_symbol(symbols[i % 3], **settings))
        used += "native" in [r["route"] for r in native_filters.native_routes()]
        np.testing.assert_array_equal(answers[1], answers[0], err_msg=str(i))
    assert used > 80


@needs_core
def test_eight_bit_pictures_use_the_native_line_table(monkeypatch):
    """Whole-number gradients put many pixels between two cells: these alone are counted in Python."""
    import tools_geom
    for i in range(40):
        rng = np.random.default_rng(i)
        shape = tuple(int(k) for k in rng.integers(20, 160, 2))
        row, col = rng.integers(-9, 10, shape).astype(float), rng.integers(-9, 10, shape).astype(float)
        answers = []
        for backend in ("python", "auto"):
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", backend)
            native_filters.clear_native_routes()
            answers.append(tools_geom.hough_line_trans_dir(row > 0, row, col))
        assert native_filters.native_routes()[-1]["route"] == "native"
        np.testing.assert_array_equal(answers[1], answers[0], err_msg=str(i))


@needs_core
def test_huge_phases_are_left_to_python(monkeypatch):
    import complexops
    for size in (1e18, 1e200):
        x = np.random.default_rng(0).normal(0, size, (8, 9))
        answers = []
        for backend in ("python", "auto"):
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", backend)
            try:
                answers.append(complexops.phase_unwrap(x).tobytes())
            except Exception as error:  # noqa: BLE001 - the same error is the answer
                answers.append((type(error), str(error)))
        assert answers[0] == answers[1]


def test_a_core_of_another_version_is_named_once(monkeypatch):
    import types
    import warnings

    import native_gate
    monkeypatch.setattr(native_gate, "_native_result", None)
    monkeypatch.setattr(native_gate, "_native_discoverable", lambda: True)
    monkeypatch.setattr(native_gate, "import_module", lambda name: types.SimpleNamespace(__version__="0.0.1", CONTRACT_VERSION=1))
    with pytest.warns(RuntimeWarning, match="installed but not used.*0.0.1"):
        assert native_gate._load_native()[0] is None
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        native_gate._load_native()
        refused, reason = native_gate._core_in_use()
    assert refused and "0.0.1" in reason


def test_the_doctor_says_why_the_core_is_not_used(monkeypatch):
    import native_gate
    from fullseye import doctor
    for refused in (True, False):
        monkeypatch.setattr(native_gate, "_core_in_use", lambda refused=refused: (refused, "version_mismatch: 0.0.1"))
        row = next(r for r in doctor.collect(include_sdk=False)["findings"] if r["id"] == "native_dll")
        assert ("compiled core not used: version_mismatch: 0.0.1" in row["checked"]) == refused
        assert row["status"] == "warning" or not refused


# ------------------------------------------------------------------ whole numbers of a file to 0..1 (NumPy, one array fewer)
@pytest.mark.parametrize("kind", [np.uint8, np.uint16, np.uint32, np.uint64, np.int8, np.int16, np.int32, np.int64])
def test_whole_numbers_to_unit_range_keep_their_bits(kind):
    import imgio
    info = np.iinfo(kind)
    some = np.random.default_rng(7).integers(info.min, info.max, (31, 22, 3), dtype=kind, endpoint=True)
    some[0, 0], some[0, 1] = info.min, info.max
    low = 0.0 if info.min == 0 else float(info.min)
    for a in (some, some[:, :, 0], some[::-1, ::2], some.T, np.asfortranarray(some), some[:0], some[0, 0, 0], some.astype(some.dtype.newbyteorder())):
        want = np.asarray(a).astype(np.float64)
        want = want / float(info.max) if info.min == 0 else (want - low) / (float(info.max) - low)
        for convert in (imgio.to_float01, imgio._to01_by_depth):
            got = convert(a)
            assert got.dtype == np.float64 and got.shape == want.shape and got.tobytes() == want.tobytes()
            assert got.flags.f_contiguous == want.flags.f_contiguous and got.flags.writeable == want.flags.writeable


@needs_core
@pytest.mark.parametrize("shape", [(1, 21), (5, 25), (47, 61)])
@pytest.mark.parametrize("sign", ["none", "seed", "random"])
def test_flooding_takes_both_zeros_for_one_height(shape, sign, monkeypatch):
    """-0.0 and 0.0 are one height, so the queue goes by age there; on a level map every pixel goes to the nearer seed (Chebyshev), the first at a tie."""
    h, w = shape
    row, col = np.indices(shape)
    start = np.zeros(shape, np.int32)
    mid = (h - 1) // 2
    start[mid, 1], start[mid, w - 2] = 8, 31
    level = np.zeros(shape)
    if sign == "seed":
        level[mid, 1] = -0.0
    elif sign == "random":
        level[np.random.default_rng(h).random(shape) > 0.5] = -0.0
    want = np.where(np.maximum(abs(row - mid), abs(col - 1)) <= np.maximum(abs(row - mid), abs(col - w + 2)), 1, 2)
    for backend in ("python", "auto"):
        monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", backend)
        native_filters.clear_native_routes()
        got = blob2d.blob_split(np.ones(shape, np.int16), start, level)
        assert np.array_equal(got, want), backend
    assert "native" in [r["route"] for r in native_filters.native_routes()]
