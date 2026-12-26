"""Before/after table for R136 COND-RANK (tb_mat_cond).

Recomputes the 1.3.2 answer (s_max / s_min unless s_min <= 0) next to the op
and lists the inputs whose answer changed.

    python tools/mat_cond_rank_diff.py
"""
import sys
import warnings

import numpy as np

import fullseye


def _inputs():
    rng = np.random.default_rng(1225)
    yy, xx = np.mgrid[0:64, 0:48]
    for i in range(10):
        yield "random %d" % i, rng.random((64, 48))
    yield "constant 0.3", np.full((64, 48), 0.3)
    yield "constant 1/3", np.full((64, 48), 1.0 / 3.0)
    yield "zeros", np.zeros((64, 48))
    yield "ramp x", xx / 47.0
    yield "ramp x+y", (xx + yy) / 110.0
    yield "product", np.outer(np.linspace(0, 1, 64), np.linspace(0.2, 0.9, 48))
    yield "step", (xx >= 24).astype(float)
    yield "stripes", (xx % 2).astype(float)
    yield "disc", (np.hypot(xx - 23.5, yy - 31.5) < 15).astype(float)
    yield "4 levels", np.round(rng.random((64, 48)) * 3) / 3
    yield "identity 8", np.eye(8)
    yield "Hilbert 10", 1.0 / (np.arange(10)[:, None] + np.arange(10)[None, :] + 1.0)


def main():
    warnings.simplefilter("ignore")
    changed = 0
    total = 0
    for label, x in _inputs():
        s = np.linalg.svd(np.asarray(x, np.float64), compute_uv=False)
        old = float("inf") if s[-1] <= 0.0 else float(s[0] / s[-1])
        new = float(np.asarray(fullseye.apply(x, "tb_mat_cond", a=0.5, b=0.5, on_error="raise")))
        total += 1
        mark = "" if (old == new) else "  <- changed"
        changed += bool(mark)
        print("%-14s 1.3.2 %-12.4g now %-12.4g%s" % (label, old, new, mark))
    print("changed %d of %d" % (changed, total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
