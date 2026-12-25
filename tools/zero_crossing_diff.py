"""Before/after table for R136 ZC-TIE (zero_crossing).

Compares the op with the 1.3.2 rule (exact signs, exact ties), recomputed here
from the same Laplacian, and counts changed calls and pixels.

    python tools/zero_crossing_diff.py
"""
import sys
import warnings

import numpy as np

import backends_auto as BA
import fullseye

KNOBS = [(0.5, 0.5), (0.0, 0.0), (0.33, 0.75), (0.75, 0.33), (1.0, 1.0)]


def _old_rule(lap):
    s = np.sign(lap)
    al = np.abs(lap)
    zc = np.zeros(lap.shape, bool)
    for axis in (0, 1):
        ch = np.abs(np.diff(s, axis=axis)) > 0
        lo = [slice(None)] * 2
        hi = [slice(None)] * 2
        lo[axis] = slice(None, -1)
        hi[axis] = slice(1, None)
        lo, hi = tuple(lo), tuple(hi)
        zc[lo] |= ch & (al[lo] <= al[hi])
        zc[hi] |= ch & (al[hi] <= al[lo])
    return zc.astype(np.float64)


def _images():
    rng = np.random.default_rng(1225)
    yy, xx = np.mgrid[0:64, 0:64]
    yield "random", [rng.random((48, 40)) for _ in range(10)]
    yield "steps and squares", [(xx >= 32).astype(float), (yy >= 20) * 0.5 + 0.25,
                                ((abs(xx - 31.5) < 12) & (abs(yy - 31.5) < 12)).astype(float),
                                (np.hypot(xx - 31.5, yy - 31.5) < 18).astype(float)]
    yield "6 levels", [np.round(rng.random((40, 40)) * 5) / 5 for _ in range(6)]
    yield "smooth", [0.5 + 0.25 * np.sin(xx / 5.0) * np.cos(yy / 7.0)]
    yield "flat", [np.full((20, 20), v) for v in (0.0, 0.3, 1.0)]


def main():
    warnings.simplefilter("ignore")
    for label, imgs in _images():
        calls = changed = pixels = total = 0
        for x in imgs:
            for a, b in KNOBS:
                new = np.asarray(fullseye.apply(x, "zero_crossing", a=a, b=b, on_error="raise"))
                old = _old_rule(BA._log_dc_free(np.asarray(x, np.float64), 0.5 + 2.0 * a))
                calls += 1
                total += new.size
                d = int(np.sum(new != old))
                changed += d > 0
                pixels += d
        print("%-18s %3d calls  %3d changed  %d of %d pixels" % (label, calls, changed, pixels, total), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
