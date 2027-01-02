"""旧式とのビット比較。 / Bitwise comparisons against the original formulas."""

import warnings

import numpy as np
import pytest
from scipy import ndimage

import camera
import stereo
from arrayform import no_masked
from geometry_validation import integral_value


def _original_depth(depth, K, organized=False):
    Z = np.asarray(depth, np.float64)
    if Z.ndim != 2:
        raise ValueError("depth must be a 2-D (H, W) map")
    K = np.asarray(K, np.float64)
    if K.shape != (3, 3):
        raise ValueError("intrinsic matrix K must be 3x3, got %r" % (K.shape,))
    H, W = Z.shape
    fx, fy = K[0, 0], K[1, 1]
    cx, cy, s = K[0, 2], K[1, 2], K[0, 1]
    v, u = np.mgrid[0:H, 0:W].astype(np.float64)
    valid = np.isfinite(Z) & (Z > 0.0)
    y = (v - cy) / fy
    x = (u - cx - s * y) / fx
    grid = np.stack([x * Z, y * Z, Z], axis=-1)
    if organized:
        out = grid.copy()
        out[~valid] = np.nan
        return out
    return grid[valid]


_original_depth.__name__ = "depth_to_points"
_original_depth = no_masked(_original_depth)


def _original_cost_volume(L, R, max_disp, block, method):
    H, W = L.shape
    try:
        k = integral_value(block, "block")
    except ValueError:
        raise ValueError("block must be a positive integer (got %r)" % (block,))
    if k < 1:
        raise ValueError("block must be a positive integer (got %r)" % (block,))
    if k > min(H, W):
        raise ValueError(
            "block must not exceed the image dimensions (got %r for shape %r)" % (k, (H, W))
        )

    def box(a):
        return ndimage.uniform_filter(a, k, mode="nearest")

    D = min(int(max_disp), W - 1)
    vol = np.empty((D + 1, H, W), np.float64)
    if method == "ncc":
        lz = L - box(L)
        el = box(lz * lz)
    for d in range(D + 1):
        Rd = R
        if d:
            Rd = np.empty_like(R)
            Rd[:, d:] = R[:, :-d]
            Rd[:, :d] = R[:, :1]
        if method == "sad":
            vol[d] = box(np.abs(L - Rd))
        elif method == "ssd":
            vol[d] = box((L - Rd) ** 2)
        elif method == "ncc":
            rz = Rd - box(Rd)
            den = np.sqrt(np.maximum(el * box(rz * rz), 1e-12))
            vol[d] = 1.0 - box(lz * rz) / den
        else:
            raise ValueError("method must be sad|ssd|ncc, got %r" % method)
        vol[d, :, :d] = np.inf
    return vol


def _original_disparity(left, right, max_disp, block, method, reference):
    L = np.asarray(left, np.float64)
    R = np.asarray(right, np.float64)
    if L.shape != R.shape or L.ndim != 2:
        raise ValueError("disparity_map: left/right must be equal-shape 2-D arrays")
    valid_l, valid_r = np.isfinite(L), np.isfinite(R)
    bad = ~(valid_l & valid_r)
    if bad.any():
        if not valid_l.any() or not valid_r.any():
            raise ValueError("disparity_map: an image has no finite pixel (all NaN/inf)")
        L = np.where(valid_l, L, L[valid_l].mean())
        R = np.where(valid_r, R, R[valid_r].mean())
    else:
        if not L.size:
            raise ValueError("disparity_map: an image has no finite pixel (empty)")
        valid_l = valid_r = None

    if reference == "right":
        d = _original_cost_volume(R[:, ::-1], L[:, ::-1], max_disp, block, method).argmin(0)
        d = d[:, ::-1]
        other_valid, direction = valid_l, 1
    elif reference == "left":
        d = _original_cost_volume(L, R, max_disp, block, method).argmin(0)
        other_valid, direction = valid_r, -1
    else:
        raise ValueError("reference must be 'left' or 'right', got %r" % reference)
    out = d.astype(np.float64)
    out[bad] = np.nan
    if other_valid is not None:
        cols = np.arange(d.shape[1]) + direction * d
        out[~np.take_along_axis(other_valid, cols, axis=1)] = np.nan
    return out


def _array_state(arr):
    return (arr.shape, arr.dtype, arr.flags.c_contiguous, arr.flags.f_contiguous,
            arr.flags["WRITEABLE"], arr.tobytes())


def _observe(fn, args, warning_filter):
    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter(warning_filter)
        try:
            result = fn(*args)
        except Exception as exc:
            state = (type(exc), str(exc))
        else:
            state = _array_state(result)
    return state, [(w.category, str(w.message)) for w in records]


def _check(old, new, *args, warning_filter="always"):
    arrays = [arg for arg in args if isinstance(arg, np.ndarray)]
    before = [_array_state(arg) for arg in arrays]
    expected, old_warnings = _observe(old, args, warning_filter)
    assert [_array_state(arg) for arg in arrays] == before
    actual, new_warnings = _observe(new, args, warning_filter)
    assert [_array_state(arg) for arg in arrays] == before
    assert new_warnings == old_warnings
    assert actual[:5] == expected[:5]
    if len(expected) == 6:
        assert actual[-1] == expected[-1], "Output bytes differ"


_K = np.array([[2.0, 0.25, 1.0], [0.0, 3.0, 1.0], [0.0, 0.0, 1.0]])
_METHODS = ("sad", "ssd", "ncc")
_REFERENCES = ("left", "right")
_EXTREMES = np.array([
    -1e300, 1e300, -1e-300, 1e-300, -0.0, 0.0, np.inf, -np.inf, np.nan,
])
_NANS = np.array([0x7FF80000000000A1, 0xFFF8000000000012, 0x7FF0000000000034],
                 dtype=np.uint64).view(np.float64)


def test_depth_special_inputs():
    spread = np.resize(np.r_[_EXTREMES, _NANS, 2.0], (7, 9))
    spread.flags["WRITEABLE"] = False
    depths = [
        [[1.0]], np.empty((0, 0)), np.empty((0, 8)), np.empty((8, 0)),
        spread, spread[:1], spread[:, :1], spread.T, spread[::-2, ::-2],
        np.full((3, 3), np.nan), np.full((3, 3), np.inf),
        np.array([[-1, 0], [1, 2]], dtype=np.int64),
        np.ones((3, 5), dtype=np.float32), np.ones((3, 5), dtype=np.float16),
    ]
    calibrations = [
        _K, np.eye(3), np.array([[-1., -0., 0.], [0., -1., 0.], [0., 0., 1.]]),
        np.array([[1e-300, 1e300, 1e300], [0., 1e-300, -1e300], [0., 0., 1.]]),
        np.array([[-0., 0., 0.], [0., 0., -0.], [0., 0., 1.]]),
        np.array([[np.inf, _NANS[0], _NANS[1]], [0., np.nan, 1.], [0., 0., 1.]]),
    ]
    with np.errstate(all="warn"):
        for Z in depths:
            for K in calibrations:
                _check(_original_depth, camera.depth_to_points, Z, K, True)
        for K in calibrations:
            _check(_original_depth, camera.depth_to_points, spread, K, True,
                   warning_filter="default")
    with np.errstate(all="raise"):
        for K in calibrations:
            _check(_original_depth, camera.depth_to_points, spread, K, True)
    for Z, K, organized in [
        (spread, _K, False), (spread, _K, np.bool_(True)),
        (np.ones(2), _K, True), (spread, np.ones((3, 2)), True),
        (np.ma.array([[1.0]], mask=True), _K, True),
        (spread, _K, np.array([True, False])),
    ]:
        _check(_original_depth, camera.depth_to_points, Z, K, organized)


def test_stereo_special_inputs(monkeypatch):
    spread = np.resize(np.r_[_EXTREMES, _NANS, 2.0], (66, 67))
    spread.flags["WRITEABLE"] = False
    rng = np.random.default_rng(21)
    normal = rng.random(spread.shape)
    pairs = [
        (np.ones((1, 1)), np.ones((1, 1)), 9, 1),
        (np.arange(71.)[None, :], np.ones((1, 71)), 99, 1),
        (np.ones((71, 1)), np.ones((71, 1)), 99, 1),
        (np.empty((0, 3)), np.empty((0, 3)), 0, 1),
        (np.empty((3, 0)), np.empty((3, 0)), 0, 1),
        (np.full((3, 3), np.nan), np.ones((3, 3)), 1, 1),
        (np.ones((3, 3)), np.full((3, 3), np.inf), 1, 1),
        (spread, np.roll(spread, 3, axis=1), 6, 2),
        (np.roll(spread, -3, axis=1), spread, 6, 1),
        (normal, -normal, 0, 1),
        (normal, normal, -1, 3),
        (normal, normal, -2, 3),
        (normal, normal, 0, 0),
        (normal, normal, 0, 67),
        (normal, normal[:1], 0, 1),
        (normal.T, -normal.T, 2, 4),
        (normal[::-1], normal[:, ::-1], 3, 3),
        (np.repeat(normal, 2, axis=1)[:, ::2], normal, 2, 1),
        (np.full((65, 65), -0.0), np.zeros((65, 65)), 65, 3),
        (np.full((65, 65), 7, dtype=np.int16), normal[:65, :65].astype(np.float16), 4, 3),
        (normal.astype(np.float32), normal.astype(np.float32), 4, 3),
    ]
    with np.errstate(all="warn"):
        for L, R, disp, block in pairs:
            for method in _METHODS:
                for ref in _REFERENCES:
                    _check(_original_disparity, stereo.disparity_map, L, R, disp, block, method, ref)

    for disp, block, method, ref in [
        (2, 1, "SAD", "left"), (2, 1, "sad", "center"),
        (2, 1.5, "sad", "right"), (np.nan, 1, "sad", "left"),
        (np.inf, 1, "sad", "left"), (2.9, 1.0, np.str_("ssd"), "right"),
        (0, 1, None, "left"),
    ]:
        _check(_original_disparity, stereo.disparity_map, normal, normal, disp, block, method, ref)
    for handling in ("warn", "raise"):
        with np.errstate(all=handling):
            _check(_original_disparity, stereo.disparity_map,
                   spread, -spread, 4, 3, "ncc", "right", warning_filter="default")
    monkeypatch.setattr(stereo, "ndimage", None)
    _check(_original_disparity, stereo.disparity_map, normal, normal, 6, 3, "SAD", "left")


@pytest.mark.parametrize("method", _METHODS)
def test_stereo_selects_first_nan_cost(method):
    if method == "ncc":
        L = 8e153 * np.array([[0, 0, 0, -2, -2, -1, 2, 2],
                             [2, 1, -1, -1, 0, -1, 2, -2],
                             [0, 1, 1, -2, 0, -1, 2, -1]])
        R = 8e153 * np.array([[1, 2, 2, -2, -2, -2, -1, -2],
                             [2, 2, 0, -1, -1, 0, 1, -1],
                             [2, -2, 0, 0, 0, 1, -2, 0]])
    else:
        scale = 1e308 if method == "sad" else 1e300
        L = scale * np.tile([1., 0., 1., -1., -1., 1., 0., -1.], (3, 1))
        R = scale * np.tile([1., 0., 1., -1., -1., 0., -1., 1.], (3, 1))
    L, R = np.tile(L, (1, 180)), np.tile(R, (1, 180))
    with np.errstate(all="ignore"):
        vol = _original_cost_volume(L, R, 5, 3, method)
        nan_costs = np.isnan(vol)
        first_nan = np.argmax(nan_costs, axis=0)
        informative = np.isfinite(vol[0]) & (nan_costs.sum(axis=0) >= 2)
        assert informative.any()
        out = stereo.disparity_map(L, R, 5, 3, method)
        np.testing.assert_array_equal(out[informative], first_nan[informative])


def test_depth_random_inputs():
    rng = np.random.default_rng(146)
    with np.errstate(all="warn"):
        for i in range(1200):
            Z = rng.normal(size=tuple(rng.integers(1, 24, size=2)))
            K = _K.copy()
            K[:2] *= rng.choice([-1., 1.], (2, 3)) * rng.uniform(0.1, 30.0, (2, 3))
            if i % 4 == 0:
                Z.flat[::5] = rng.choice(np.r_[_EXTREMES, _NANS], Z.flat[::5].size)
                K[0, 1], K[1, 1] = rng.choice(_EXTREMES, 2)
            else:
                with np.errstate(under="ignore"):
                    Z = Z.astype((np.int16, np.float16, np.float32, np.float64)[i % 4])
            if i % 3 == 0:
                Z = Z.T[::-1, ::2]
            if i % 5 == 0:
                Z.flags["WRITEABLE"] = False
            _check(_original_depth, camera.depth_to_points, Z, K, True)


def test_stereo_random_inputs():
    rng = np.random.default_rng(164)
    with np.errstate(all="warn"):
        for i in range(1200):
            # 多数の小画像と、逐次比較を通る画像を混ぜる。
            # Mix small images and images that exercise the streaming comparison.
            H, W = rng.integers(65, 75, size=2) if i % 3 == 0 else rng.integers(1, 18, size=2)
            L, R = rng.normal(size=(2, H, W))
            if i % 5 == 0:
                L.flat[::7] = rng.choice(np.r_[_EXTREMES, _NANS], L.flat[::7].size)
                R.flat[::9] = rng.choice(_EXTREMES, R.flat[::9].size)
            else:
                dt = (np.int16, np.float16, np.float32, np.float64)[i % 4]
                with np.errstate(under="ignore"):
                    L, R = L.astype(dt), R.astype(dt)
            if i % 4 == 0:
                L, R = L[::-1], R[:, ::-1]
            if i % 7 == 0:
                R.flags["WRITEABLE"] = False
            method = _METHODS[(i // 3) % 3]
            ref = _REFERENCES[(i // 9) % 2]
            _check(_original_disparity, stereo.disparity_map, L, R,
                   int(rng.integers(1, min(W + 1, 9))), int(rng.integers(1, min(H, W, 7) + 1)),
                   method, ref)
