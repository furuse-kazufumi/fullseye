"""Before / after table for the fixed Gaussian weights (gausskern) and the orientation_region fold.

For each op it runs the old path (scipy.ndimage.gaussian_filter, the old orientation formula) and the new one on
the same images, and prints how many images and pixels differ. Run with SciPy installed:

    python tools/gauss_weights_diff.py [n_images]
"""
import sys

import numpy as np

sys.path.insert(0, ".")

import backends_auto as BA  # noqa: E402
import gausskern as GK  # noqa: E402
import ops  # noqa: E402
import fullseye  # noqa: E402


def images(n, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        h, w = (384, 512) if i % 4 == 0 else (int(rng.integers(16, 200)), int(rng.integers(16, 200)))
        kind = i % 5
        if kind == 0:
            v = rng.random((h, w))
        elif kind == 1:                                   # 8-bit levels: ties are likely
            v = np.round(rng.random((h, w)) * 255) / 255
        elif kind == 2:                                   # a few flat patches
            v = np.kron(rng.integers(0, 4, (h // 8 + 1, w // 8 + 1)) / 3.0, np.ones((8, 8)))[:h, :w]
        elif kind == 3:                                   # smooth ramps
            yy, xx = np.mgrid[0:h, 0:w]
            v = (0.5 + 0.5 * np.sin(xx / (3 + i % 7) + yy / (5 + i % 3))).astype(float)
        else:                                             # 8-bit ramps
            yy, xx = np.mgrid[0:h, 0:w]
            v = np.round(255 * (xx + yy) / (h + w)) / 255
        out.append(v)
    return out


def run(n):
    from scipy import ndimage
    params = [(a, b) for a in (0.0, 0.33, 0.5, 0.71, 1.0) for b in (0.0, 0.5, 1.0)]
    print("| op | images changed | pixels changed | pixels compared |")
    print("|---|---|---|---|")
    imgs = images(n)
    for name in ("canny", "adaptive_gauss_thresh", "local_threshold"):
        ch_img = ch_px = tot = 0
        for v in imgs:
            for a, b in params:
                new = ops.RT[name](v, a, b)
                keep = GK._gaussian_filter
                GK._gaussian_filter = lambda x, s, **kw: ndimage.gaussian_filter(x, s, **kw)
                try:
                    old = ops.RT[name](v, a, b)
                finally:
                    GK._gaussian_filter = keep
                d = int(np.count_nonzero(new != old))
                ch_px += d
                ch_img += d > 0
                tot += new.size
        print("| %s | %d of %d | %d | %d |" % (name, ch_img, len(imgs) * len(params), ch_px, tot))
    # orientation_region: the old value against the new one
    rng = np.random.default_rng(1)
    changed, total, kinds = 0, 0, {}
    yy, xx = np.mgrid[0:64, 0:64]
    shapes = []
    for k in range(400):
        t = k % 4
        if t == 0:
            m = np.hypot(yy - 31.5 - rng.integers(-3, 4), xx - 31.5) <= rng.integers(5, 25)
        elif t == 1:
            s = int(rng.integers(5, 25))
            m = (np.abs(yy - 32) <= s) & (np.abs(xx - 32) <= s)
        elif t == 2:
            m = (np.abs(yy - 32) <= rng.integers(2, 8)) & (np.abs(xx - 32) <= rng.integers(10, 28))
        else:
            m = rng.random((64, 64)) < 0.3
        shapes.append((("disc", "square", "wide bar", "random")[t], m))
    new_fold = BA._orientation01

    def _orientation(m):
        # on_error="raise": the op's fail-soft wrapper would hide an error as 0.0 on both sides.
        return float(fullseye.apply(m.astype(float), "orientation_region", a=0.5, b=0.5,
                                    on_error="raise"))

    def old_fold(pr):
        """The 1.3.2 value, on the same component and properties the op uses."""
        return float((pr.orientation + np.pi / 2) / np.pi)

    for kind, m in shapes:
        BA._orientation01 = old_fold
        try:
            old = _orientation(m)
        finally:
            BA._orientation01 = new_fold
        new = _orientation(m)
        total += 1
        if old != new:
            changed += 1
            key = "%s: %.4g -> %.4g" % (kind, old, new)
            kinds[key] = kinds.get(key, 0) + 1
    print()
    print("orientation_region: %d of %d regions change; %s" % (changed, total, kinds))


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else 40)
