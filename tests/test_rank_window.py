"""Median family bit and error parity / 中央値族のビット列とエラーの一致。"""

import sys
import warnings

import numpy as np
import pytest
from scipy import ndimage

import fast
import fullseye
import rank_window
from filters_arith import rank_image


_NAMES = (
    "median", "median_image", "median_separate", "median_weighted", "eliminate_min_max",
    "median_rect", "percentile", "rank_image", "rank_rect", "trimmed_mean", "sk_median_disk",
)


def _case(rng, index):
    if index % 8 < 3:
        shape = tuple(rng.integers(64, 74, size=2))
    else:
        shape = tuple(rng.integers(1, 22, size=2))
    if index % 17 == 0:
        shape = (1, shape[1])
    elif index % 19 == 0:
        shape = (*shape, 3)
    elif index % 41 == 0:
        shape = (0, shape[1])
    dtype = (np.float64, np.float32, np.uint8, np.uint16, np.bool_)[index % 5]
    if np.issubdtype(dtype, np.floating):
        variant = index % 7
        if variant < 2:
            x = rng.choice(np.array([0, -0.0, .25, .5, .75, 1], dtype=dtype), size=shape)
        else:
            x = rng.random(shape).astype(dtype)
        if x.size and variant in (2, 3, 4, 5):
            x.flat[int(rng.integers(x.size))] = (
                np.nan, np.inf, -np.inf, np.finfo(dtype).smallest_subnormal
            )[variant - 2]
    elif dtype == np.bool_:
        x = rng.random(shape) < .4
    else:
        x = rng.integers(0, int(np.iinfo(dtype).max) + 1, shape, dtype=dtype)
    if index % 11 == 0:
        return x[::2, ::-1].swapaxes(0, 1)
    if index % 13 == 0:
        return x.swapaxes(0, 1)
    return x


def _outcome(call):
    fullseye.clear_fallbacks(reset_warnings=True)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value = call()
        except (TypeError, ValueError, RuntimeError, OverflowError) as error:
            result = (type(error), str(error))
        else:
            result = (value.dtype.str, value.shape, value.tobytes())
    return result, [(w.category, str(w.message)) for w in caught]


@pytest.mark.parametrize("start", range(0, 2400, 300))
def test_random_public_reference_parity(monkeypatch, start):
    """Compare images, diagnostics and exceptions with OpenCV absent / OpenCV なしで旧経路と比較する。"""
    monkeypatch.setattr(fast, "_HAS_CV2", False)
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "python")
    rng = np.random.default_rng(27357 + start)
    names = tuple(name for name in _NAMES if fullseye.find_op(name) is not None)
    for index in range(start, start + 300):
        image = _case(rng, index)
        name = names[index % len(names)]
        a = float(rng.random())
        b = (0.5, 0.6, 0.8, 1.0)[index % 4] if name == "median" else float(rng.random())
        policy = ("warn", "raise", "fallback")[index % 3]
        kwargs = dict(device="cpu", fast=False, on_error=policy)

        def call():
            if index % 3 == 1:
                return fullseye.run_pipeline(image, [(name, a, b)], **kwargs)
            return fullseye.apply(image, name, a, b, allow_nonfinite=index % 2 == 0, **kwargs)

        with monkeypatch.context() as reference:
            reference.setattr(rank_window, "select", lambda *args, **kwargs: None)
            expected = _outcome(call)
        if _outcome(call) != expected:
            pytest.fail(f"Reference mismatch for case {index} ({name}, {image.shape}, {image.dtype}, {a}, {b})")


@pytest.mark.parametrize("backend", ["numpy", "native"])
def test_window_kernels_match_reference_across_strips_and_tiles(backend):
    """Cover SIMD tails, tile boundaries, both rank cursors and all borders / レーン端、タイル境界、二順位と全境界を照合する。"""
    native = pytest.importorskip("fullseye_native") if backend == "native" else None
    if native is not None and not hasattr(native, "rank_network_f64"):
        pytest.skip("The installed native package predates the rank-window kernels")
    rng = np.random.default_rng(1221)
    rows, cols = 69, 267
    image = rng.standard_normal((cols * 2, rows)).T[:, ::-2]
    image[3:17, 2:14] = np.finfo(image.dtype).smallest_subnormal
    image[18:48, 7:49] = 0
    window_shapes = [(3, 3), (3, 5), (5, 3), (5, 5), (7, 7)]
    if native is not None:
        window_shapes.extend([(7, 9), (9, 9)])
        # The extension still sees logical rows with a Fortran-order halo.
        # Fortran 順の余白でも拡張は論理的な行の順で読む。
        halo = np.asfortranarray(np.pad(image, 1, mode="symmetric"))
        steps, wires = rank_window._native_network((3, 3, 3), (4,))
        (got,) = native.rank_network_f64(halo, image.shape, (3, 3), ((0, 3),) * 3, steps, wires)
        assert got.tobytes() == ndimage.median_filter(image, size=3).tobytes()
    for h, w in window_shapes:
        for mode in ("reflect", "constant", "nearest", "wrap"):
            for spans in (None, rank_window.disk_spans(h // 2)) if h == w else (None,):
                footprint = None if spans is None else np.array(
                    [[lo <= col < hi for col in range(w)] for lo, hi in spans]
                )
                count = h * w if spans is None else int(footprint.sum())
                ranks = (count // 5, min(count * 4 // 5, count - 2))
                result = rank_window.select(
                    image, (h, w), ranks, mode=mode, spans=spans, native=native,
                    native_only=native is not None, allow_native=False,
                )
                assert result is not None
                for rank, got in zip(ranks, result.images, strict=True):
                    expected = ndimage.rank_filter(
                        image, rank, size=(h, w) if spans is None else None,
                        footprint=footprint, mode=mode,
                    )
                    assert got.dtype == expected.dtype
                    assert got.tobytes() == expected.tobytes(), (backend, h, w, mode, spans, rank)


@pytest.mark.parametrize("rank", [None, 2, -2, 25])
def test_direct_rank_image_preserves_scipy_contract(monkeypatch, rank):
    """Cover the direct arithmetic entry as well as the registry / 算術 API の直接呼び出しも照合する。"""
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "python")
    image = np.random.default_rng(1245).random((69, 67))
    with monkeypatch.context() as reference:
        reference.setattr(rank_window, "select", lambda *args, **kwargs: None)
        expected = _outcome(lambda: rank_image(image, 5, rank))
    assert _outcome(lambda: rank_image(image, 5, rank)) == expected


def _reflected_indices(length, size):
    positions = np.arange(length)[:, None] + np.arange(size) - size // 2
    folded = positions % (2 * length)
    return np.minimum(folded, 2 * length - 1 - folded)


@pytest.mark.parametrize("with_cv2", [False, True], ids=["no-cv2", "cv2"])
@pytest.mark.parametrize("with_scipy", [False, True], ids=["no-scipy", "scipy"])
def test_direct_rank_image_tiny_images_against_sort(monkeypatch, with_scipy, with_cv2):
    """Check each signed rank with repeated reflection / 折り返しが重なる境界で正負の全順位を検証する。"""
    if with_cv2:
        pytest.importorskip("cv2")
    else:
        monkeypatch.setitem(sys.modules, "cv2", None)
    if not with_scipy:
        monkeypatch.setitem(sys.modules, "scipy", None)
        monkeypatch.setitem(sys.modules, "scipy.ndimage", None)

    rng = np.random.default_rng(12737)
    for height in range(1, 6):
        for width in range(1, 6):
            image = rng.integers(-12, 13, size=(width, height)).astype(np.float64).T[:, ::-1]
            # Only oversized windows have a SciPy-free path.
            # SciPy なしで処理するのは画像より大きい窓だけ。
            smallest_window = 1 if with_scipy else min(image.shape) + 1
            for size in (n for n in (*range(1, 9), 15, 16, 31) if n >= smallest_window):
                rows = _reflected_indices(height, size)
                cols = _reflected_indices(width, size)
                count = size * size
                windows = image[rows[:, None, :, None], cols[None, :, None, :]]
                ordered = np.sort(windows.reshape(height, width, count), axis=-1)
                for rank in range(-count, count):
                    got = rank_image(image, size, rank)
                    assert np.array_equal(got, ordered[..., rank]), (image.shape, size, rank)
                assert np.array_equal(rank_image(image, size), ordered[..., count // 2])


@pytest.mark.parametrize("rank", [-962, 961])
def test_direct_rank_image_oversized_rank_bounds(rank):
    with pytest.raises(RuntimeError, match="rank not within filter footprint size"):
        rank_image(np.zeros((3, 3)), 31, rank)


@pytest.mark.parametrize("border", ["reflect", "mirror", "nearest", "constant", "wrap"])
@pytest.mark.parametrize("name", ["median", "median_image", "median_rect"])
def test_the_fast_median_keeps_every_border(name, border):
    """Each border choice gives the bits of SciPy. / どの端の扱いでも SciPy と同じビット。"""
    x = np.random.default_rng(7).random((70, 81))
    for a, size in ((0.1, 3), (0.3, 5), (0.6, 7), (0.9, 9)):
        got = fullseye.apply(x, name, a=a, b=a, border=border)
        want = ndimage.median_filter(x, size=size, mode=border)
        np.testing.assert_array_equal(got.view(np.uint64), want.view(np.uint64))
