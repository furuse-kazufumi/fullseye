"""R087, 11 findings, item 06: sk_sauvola's b widens the window past 15 px; the default stays the same to the last bit."""
from types import SimpleNamespace

import numpy as np
import pytest

import backends


def _recording_filters(calls):
    def threshold_sauvola(v, window_size, r):
        calls.append((window_size, r))
        return np.full(np.shape(v), 0.5)
    return SimpleNamespace(threshold_sauvola=threshold_sauvola)


@pytest.mark.parametrize("a", [0.0, 0.1, 0.5, 0.99, 1.0])
@pytest.mark.parametrize("b", [0.0, 0.3, 0.5])
def test_at_or_below_the_default_b_the_window_is_that_of_a(a, b):
    calls = []
    backends._sk_sauvola(_recording_filters(calls), np.zeros((20, 20)), a, b)
    assert calls == [(2 * int(a * 6) + 3, 0.5)]


@pytest.mark.parametrize("a, b, window", [(1.0, 0.6, 33), (1.0, 0.75, 61), (1.0, 1.0, 105), (0.0, 1.0, 21),
                                          (0.5, 0.55, 15), (1.0, 2.0, 105)])
def test_above_the_default_b_widens_the_window_to_an_odd_size(a, b, window):
    calls = []
    backends._sk_sauvola(_recording_filters(calls), np.zeros((200, 200)), a, b)
    assert calls == [(window, 0.5)] and window % 2 == 1


def test_a_widened_window_larger_than_the_image_is_refused_with_the_sizes():
    with pytest.raises(ValueError, match=r"105 px .* larger than the image \(60 x 80\)"):
        backends._sk_sauvola(_recording_filters([]), np.zeros((60, 80)), 1.0, 1.0)
    calls = []
    backends._sk_sauvola(_recording_filters(calls), np.zeros((8, 8)), 1.0, 0.5)   # the default is not refused
    assert calls == [(15, 0.5)]


def test_with_scikit_image_the_default_is_unchanged_and_a_wide_window_keeps_thick_strokes():
    filters = pytest.importorskip("skimage.filters")
    rng = np.random.default_rng(0)
    ink = np.zeros((120, 160), bool)
    ink[30:48, 20:140] = True                                  # an 18 px stroke
    page = np.clip((0.45 + 0.5 * np.arange(160) / 160)[None, :] * np.where(ink, 0.45, 1.0)
                   + rng.normal(0, 0.03, ink.shape), 0, 1)
    old = (page > filters.threshold_sauvola(page, window_size=15, r=0.5)).astype(np.float64)
    assert np.array_equal(backends._sk_sauvola(filters, page, 1.0, 0.5), old)
    found_15 = (backends._sk_sauvola(filters, page, 1.0, 0.5) < 0.5)[ink].mean()
    found_61 = (backends._sk_sauvola(filters, page, 1.0, 0.75) < 0.5)[ink].mean()
    assert found_61 > 0.95 > found_15
