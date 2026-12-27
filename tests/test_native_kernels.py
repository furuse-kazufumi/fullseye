"""Rust versions of single functions: the bits of the Python function, and the way back to it."""
from __future__ import annotations

import sys

import numpy as np
import pytest

import ballistics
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


def _both(monkeypatch, call):
    """Result or exception of the native and of the Python way."""
    out = []
    for backend in ("auto", "python"):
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
