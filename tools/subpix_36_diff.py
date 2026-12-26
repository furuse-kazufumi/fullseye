"""Before/after table for R136 SUBPIX-36.

Runs the sub-pixel point ops as they are (the exact 36ths, summed in a fixed
order) and as in 1.3.2 (np.linalg.pinv as this machine's LAPACK rounds it, the
product through BLAS), and counts calls whose point count changed, calls where
a point moved by more than 1e-6 pixel, and the largest move below that. Give
photographs with --image (any file Pillow reads, taken as gray in [0, 1]).

    python tools/subpix_36_diff.py [--image PATH ...]
"""
import argparse
import sys
import warnings

import numpy as np

import backends_subpix as B
import fullseye

OPS = ["sp_local_max_sub_pix", "sp_local_min_sub_pix", "sp_saddle_points_sub_pix", "sp_critical_points_sub_pix"]
KNOBS = [(0.5, 0.5), (0.0, 0.0), (0.33, 0.75), (0.75, 0.33), (1.0, 1.0)]


def _photos(paths):
    from PIL import Image
    return [np.asarray(Image.open(p).convert("L"), np.float64) / 255.0 for p in paths]


def _images(photos=()):
    if photos:
        yield "photos", list(photos)
    rng = np.random.default_rng(5)
    yy, xx = np.mgrid[0:40, 0:40]
    yield "random", [rng.random((48, 40)) for _ in range(30)]
    yield "6 levels", [np.round(rng.random((40, 40)) * 5) / 5 for _ in range(10)]
    yield "smooth", [np.sin(xx / 3.0) * np.cos(yy / 4.0), (xx % 7 + yy % 5) / 12.0]


def _points(op, x, a, b):
    r = fullseye.apply(x, op, a=a, b=b, on_error="raise")
    return np.asarray(r["cs"], np.float64).reshape(-1, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", action="append", default=[])
    args = ap.parse_args()
    warnings.simplefilter("ignore")
    exact = B._apply_minv
    lapack = np.linalg.pinv(B._X)

    def old(S):
        return lapack @ S
    print("matrix entries that differ from the exact 36ths here: %d of %d"
          % (int(np.sum(lapack != B._MINV)), B._MINV.size))
    photos = _photos(args.image) if args.image else ()
    for op in OPS:
        for label, imgs in _images(photos):
            calls = count = moved = 0
            small = 0.0
            for x in imgs:
                for a, b in KNOBS:
                    new = _points(op, x, a, b)
                    B._apply_minv = old
                    try:
                        before = _points(op, x, a, b)
                    finally:
                        B._apply_minv = exact
                    calls += 1
                    if len(new) != len(before):
                        count += 1
                    elif len(new):
                        d = float(np.abs(new - before).max())
                        if d > 1e-6:
                            moved += 1
                        else:
                            small = max(small, d)
            print("%-28s %-9s %3d calls  count changed %3d  moved >1e-6 %3d  else at most %.1g"
                  % (op, label, calls, count, moved, small), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
