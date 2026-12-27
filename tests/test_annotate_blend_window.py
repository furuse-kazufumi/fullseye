"""``annotate._blend`` computes only the window with a non-zero weight; the bits stay those of the whole formula."""
from __future__ import annotations

import numpy as np
import pytest

import annotate

H, W = 190, 270          # more values than annotate._BLEND_SMALL, also for a grey picture
COLORS = {2: [0.3, (0.2, 0.4, 0.9)], 1: [(0.7,)], 3: [(0.2, 0.4, 0.9), (0.5,)], 4: [(0.1, 0.2, 0.3, 1.0), (0.5,)]}


def _weights():
    rng = np.random.default_rng(3)
    zero = np.zeros((H, W))
    yield "none", zero
    for name, r, c in (("pixel", 70, 90), ("first", 0, 0), ("last", H - 1, W - 1), ("side", 60, W - 1)):
        w = zero.copy()
        w[r, c] = 0.6
        yield name, w
    w = zero.copy()
    w[20:40, 30:120] = rng.random((20, 90))
    yield "box", w
    yield "box strided", np.repeat(np.repeat(w, 2, 0), 2, 1)[::2, ::2]
    yield "box reversed", w[::-1, ::-1]
    yield "box fortran", np.asfortranarray(w)
    yield "bool", w > 0.5
    yield "float32", w.astype(np.float32)
    w2 = w.copy()
    w2[5, 5], w2[100, 100], w2[101, 7] = -0.4, 1.7, -0.0
    yield "outside 0..1", w2
    w3 = w.copy()
    w3[90, 3], w3[91, 4] = np.nan, np.inf
    yield "nan inf", w3
    w4 = zero.copy()
    w4[0, 0] = w4[-1, -1] = 1.0
    yield "corners", w4
    yield "full", rng.random((H, W))
    yield "ones", np.ones((H, W))


def test_the_test_pictures_are_large_enough():
    assert H * W >= annotate._BLEND_SMALL


def _pictures(channels):
    rng = np.random.default_rng(5)
    shape = (H, W) if channels == 2 else (H, W, channels)
    x = rng.random(shape)
    yield "float64", x
    y = x.copy()
    y[3, 4], y[30, 40], y[31, 41], y[32, 42], y[140, 200] = np.nan, np.inf, -np.inf, np.nan, -0.0
    yield "non-finite", y
    yield "minus zero", np.full(shape, -0.0)
    yield "float32", x.astype(np.float32)
    yield "float16", x.astype(np.float16)
    yield "uint8", (x * 255).astype(np.uint8)
    yield "int64", (x * 2.0**60).astype(np.int64)
    yield "bool", x > 0.5
    yield "strided", np.repeat(x, 2, axis=1)[:, ::2]
    yield "reversed", x[::-1, ::-1]
    yield "fortran", np.asfortranarray(x)


def _same_bits(got, want):
    assert got.dtype == want.dtype and got.shape == want.shape
    np.testing.assert_array_equal(got, want)
    number = ~np.isnan(want)
    np.testing.assert_array_equal(np.signbit(got)[number], np.signbit(want)[number])


@pytest.mark.filterwarnings("ignore::RuntimeWarning")
@pytest.mark.parametrize("channels", [2, 1, 3, 4])
def test_window_has_the_bits_of_the_whole_formula(channels):
    for pname, a in _pictures(channels):
        for wname, w in _weights():
            for color in COLORS[channels]:
                for alpha in (1.0, 0.72, 0.0, -0.5):
                    a0, w0 = a.copy(), w.copy()
                    got = annotate._blend(a, w, color, alpha)
                    want = annotate._blend_whole(a, w, color, alpha)
                    try:
                        _same_bits(got, want)
                    except AssertionError as exc:
                        raise AssertionError(f"{pname}, {wname}, {color}, {alpha}: {exc}") from exc
                    assert not np.shares_memory(got, a)
                    assert a.tobytes() == a0.tobytes() and w.tobytes() == w0.tobytes()


@pytest.mark.filterwarnings("ignore::RuntimeWarning")
@pytest.mark.parametrize("color", [np.nan, np.inf, -0.5, -0.0])
def test_unusual_colours(color):
    a = np.full((H, W, 3), -0.0)
    a[0, 0] = 0.4
    for _, w in _weights():
        _same_bits(annotate._blend(a, w, (color, 0.2, 0.3)), annotate._blend_whole(a, w, (color, 0.2, 0.3)))
        _same_bits(annotate._blend(a[..., 0], w, color), annotate._blend_whole(a[..., 0], w, color))


def test_small_and_empty_pictures():
    rng = np.random.default_rng(1)
    for shape in ((1, 1), (1, 9), (9, 1), (127, 129), (128, 128), (0, 5), (1, 60000), (60000, 1)):
        w = np.zeros(shape)
        if w.size:
            w[-1, -1] = 0.5
        a = rng.random(shape + (3,))
        _same_bits(annotate._blend(a, w, (0.1, 0.2, 0.3)), annotate._blend_whole(a, w, (0.1, 0.2, 0.3)))


def test_other_shapes_go_through_the_whole_formula():
    a = np.random.default_rng(2).random((H, W, 1))
    w = np.zeros((H, W))
    w[3:9, 3:9] = 1.0
    assert annotate._blend(a, w, (0.1, 0.2, 0.3)).shape == (H, W, 3)       # one channel and three colours
    column = np.full((H, 1), 0.5)
    _same_bits(annotate._blend(a, column, (0.3,)), annotate._blend_whole(a, column, (0.3,)))
    _same_bits(annotate._blend(a[..., 0], np.float64(0.5), 0.3), annotate._blend_whole(a[..., 0], 0.5, 0.3))
    with pytest.raises(ValueError):
        annotate._blend(np.zeros((H, W, 4)), w, (0.1, 0.2, 0.3))


def test_only_the_window_is_computed(monkeypatch):
    """A small mark on a large picture must not run the formula over the whole picture."""
    seen = []
    whole = annotate._blend_whole
    monkeypatch.setattr(annotate, "_blend_whole", lambda a, *k: seen.append(a.shape[:2]) or whole(a, *k))
    w = np.zeros((H, W))
    a = np.zeros((H, W, 3))
    annotate._blend(a, w, (1.0, 1.0, 1.0))
    assert seen == []
    w[7:9, 11:14] = 1.0
    annotate._blend(a, w, (1.0, 1.0, 1.0))
    assert seen == [(2, 3)]
