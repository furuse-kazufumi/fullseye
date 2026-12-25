"""Before/after table for R135 SPLINE-COEF (exact cubic spline coefficients).

Runs the rotate and zoom ops once as they are in this tree and once with SciPy's
own prefilter (the 1.3.2 path), and prints how far the outputs differ. Needs SciPy.

    python tools/spline_coef_diff.py [--json OUT]
"""
import argparse
import json
import sys
import warnings

import numpy as np
from scipy import ndimage

import fullseye
import splinecoef

OPS = ["rotate_img", "rescale_img", "affine_warp", "rotate_image", "zoom_image_factor",
       "affine_trans_image", "affine_trans_image_size", "zoom_region"]
SIZES = [(1, 2), (3, 3), (4, 9), (16, 16), (64, 48), (512, 384)]
KNOBS = [(0.5, 0.5), (0.0, 0.0), (0.33, 0.75), (0.75, 0.33), (1.0, 1.0), (0.0, 1.0)]


class _OldPath:
    """Puts SciPy's prefilter back for the duration of a call."""

    def __enter__(self):
        self.coef = splinecoef._cubic_coefficients_reflect
        self.rotate, self.affine = ndimage.rotate, ndimage.affine_transform

        def drop_prefilter(fn):
            def call(*args, **kwargs):
                kwargs.pop("prefilter", None)
                return fn(*args, **kwargs)
            return call

        splinecoef._cubic_coefficients_reflect = lambda v, axes=None: np.asarray(v, np.float64)
        ndimage.rotate = drop_prefilter(self.rotate)
        ndimage.affine_transform = drop_prefilter(self.affine)
        return self

    def __exit__(self, *exc):
        splinecoef._cubic_coefficients_reflect = self.coef
        ndimage.rotate, ndimage.affine_transform = self.rotate, self.affine
        return False


def _apply(op, x, a, b):
    return np.asarray(fullseye.apply(x.copy(), op, a=a, b=b, on_error="raise"), np.float64)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    args = ap.parse_args()
    warnings.simplefilter("ignore")
    rng = np.random.default_rng(1225)
    images = {s: rng.random(s) for s in SIZES}
    rows = []
    for op in OPS:
        calls = changed = 0
        worst = 0.0
        for s, x in images.items():
            for a, b in KNOBS:
                new = _apply(op, x, a, b)
                with _OldPath():
                    old = _apply(op, x, a, b)
                calls += 1
                if not np.array_equal(new, old):
                    changed += 1
                    worst = max(worst, float(np.max(np.abs(new - old))))
        rows.append(dict(op=op, calls=calls, changed=changed, max_abs_diff=worst))
        print("%-24s %3d calls  %3d changed  max|diff| %.3g" % (op, calls, changed, worst), flush=True)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
