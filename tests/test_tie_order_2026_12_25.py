"""R134 TIE-ORDER: r2_sort_region ranks equal areas the same way on every CPU.

The default argsort left the order of equal keys to the CPU's sort kernel
(AVX2 / AVX-512). A stable sort read backwards ranks equal areas in reverse
raster order of their first pixel.
"""
import numpy as np

import fullseye


def _bars(widths, gap=2):
    """One row of horizontal bars, 1 pixel high, of the given widths."""
    total = gap + sum(w + gap for w in widths)
    img = np.zeros((3, total))
    starts = []
    x = gap
    for w in widths:
        img[1, x:x + w] = 1.0
        starts.append(x)
        x += w + gap
    return img, starts


def test_sort_region_ranks_equal_areas_in_reverse_raster_order():
    # Many repeated areas among other ones: NumPy's SIMD sort kernels reorder
    # equal keys in such arrays, insertion sort and all-equal arrays do not.
    widths = list(np.random.default_rng(1225).integers(1, 5, 70))
    img, starts = _bars(widths)
    n = len(widths)
    # Largest area first; among equal areas the bar further right first.
    expected = sorted(range(n), key=lambda i: (-widths[i], -i))
    for k in range(n):
        out = np.asarray(fullseye.apply(img, "r2_sort_region", a=k / (n - 1), b=0.0,
                                        on_error="raise"))
        cols = np.nonzero(out[1])[0]
        rank = int(round(k / (n - 1) * (n - 1)))
        assert cols.min() == starts[expected[rank]], (k, cols.min())
