"""Photo measurement against calculation, both through the same measurement.  Needs plate_fe.npz.  Usage: python photo_compare.py [seeds]"""
import json
import sys

import numpy as np
from cs_common import OUT, HoleSeries
from plate_fe import A, E, L2, NU, PULL, PX, W2, H, W, pixel_grid
from scipy import ndimage as ndi

import flow
from dic import strain_from_displacement

NOISE, WIN = 0.01, 41
X, Y = pixel_grid()
R = np.hypot(X, Y)
EDGE = 40


def speckle(seed, ss=2, pad=16):
    n = ndi.gaussian_filter(np.random.default_rng(seed).standard_normal((ss * (H + 2 * pad), ss * (W + 2 * pad))), 1.8 * ss)
    s = 0.5 + 0.45 * np.tanh(2 * n / n.std())
    return ndi.spline_filter(s, 5), ss, pad


def before(disp, x, y, it=8):
    """Where the material seen at pixel (x, y) of the loaded picture was before the load; ``disp`` gives pixels."""
    px, py = x.copy(), y.copy()
    for _ in range(it):
        du, dv = disp(px, py)
        px, py = x - du, y - dv
    return px, py


def true_pair(seed, rigid=(0.37, -0.21)):
    """The two photographs: exact plane-stress displacement of the plate, pattern drawn at twice the resolution, camera noise."""
    C, ss, pad = speckle(seed)
    series = HoleSeries(A, W2, L2, PULL, E, NU)
    def disp(px, py):                                        # noqa: E306
        x, y = (px - (W - 1) / 2) / PX, (py - (H - 1) / 2) / PX
        r = np.maximum(np.hypot(x, y), 1e-9)
        k = np.maximum(0.9 * A / r, 1)
        u, v = grid_u(x * k, y * k)
        return u + rigid[0], v + rigid[1]
    gx, gy = np.linspace(-26, 26, 521), np.linspace(-21, 21, 421)          # 0.1 mm table of the exact field, cubic between
    GX, GY = np.meshgrid(gx, gy)
    GX[(GX ** 2 + GY ** 2) < 1e-12] = 1e-3
    r = np.maximum(np.hypot(GX, GY), 1e-9)
    k = np.maximum(0.8 * A / r, 1)
    tu, tv = series.displacement(GX * k, GY * k)
    cu, cv = ndi.spline_filter(tu * PX, 3), ndi.spline_filter(tv * PX, 3)

    def grid_u(x, y):
        c = [(y + 21) / 0.1, (x + 26) / 0.1]
        return (ndi.map_coordinates(cu, c, order=3, prefilter=False, mode="nearest"), ndi.map_coordinates(cv, c, order=3, prefilter=False, mode="nearest"))
    o = (np.arange(ss) - (ss - 1) / 2) / ss
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    ref, cur = np.zeros((H, W)), np.zeros((H, W))
    for dy in o:
        for dx in o:
            for img, (px, py) in ((ref, (xx + dx, yy + dy)), (cur, before(disp, xx + dx, yy + dy))):
                v = ndi.map_coordinates(C, [(py + pad + 0.5) * ss - 0.5, (px + pad + 0.5) * ss - 0.5], order=5, prefilter=False, mode="mirror")
                solid = np.hypot(px - (W - 1) / 2, py - (H - 1) / 2) >= A * PX
                img += np.where(solid, v, 0.05) / ss ** 2
    g = np.random.default_rng(1000 + seed)
    return ref + NOISE * g.standard_normal((H, W)), cur + NOISE * g.standard_normal((H, W)), ref + NOISE * g.standard_normal((H, W))


def measure(ref, cur):
    u, v = flow.optical_flow_lk(ref, cur, window=21, levels=2, iters=8)
    return u, v, np.array(strain_from_displacement(u, v, WIN, "green"))


def align(u, v, um, vm, ok):
    """Add the small shift and turn that brings (u, v) onto the measured displacement."""
    x, y, n = X[ok] * PX, Y[ok] * PX, ok.sum()
    M = np.vstack([np.column_stack([np.ones(n), np.zeros(n), -y]), np.column_stack([np.zeros(n), np.ones(n), x])])
    a, b, w = np.linalg.lstsq(M, np.r_[(um - u)[ok], (vm - v)[ok]], rcond=None)[0]
    return u + a - w * Y * PX, v + b + w * X * PX


def deformed_photo(ref, u, v):
    """The unloaded photograph moved by a calculated displacement (pixels)."""
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    f = lambda px, py: (ndi.map_coordinates(u, [py, px], order=1, mode="nearest"), ndi.map_coordinates(v, [py, px], order=1, mode="nearest"))   # noqa: E731
    px, py = before(f, xx, yy)
    return ndi.map_coordinates(ref, [py, px], order=5, mode="mirror")


def blocks(d, ok, n=100):
    """Mean of the maps in 100 x 100 pixel squares (5 mm) that are at least half usable."""
    out = []
    for i in range(0, H, n):
        for j in range(0, W, n):
            m = ok[i:i + n, j:j + n]
            out.append(d[:, i:i + n, j:j + n][:, m].mean(1) if m.mean() >= 0.5 else np.full(3, np.nan))
    return np.array(out)


def hooke(e, young=E):
    c = young / (1 - NU ** 2)
    return np.array([c * (e[0] + NU * e[1]), c * (e[1] + NU * e[0]), 2 * young / (2 * (1 + NU)) * e[2]])


def mises(s):
    return np.sqrt(s[0] ** 2 - s[0] * s[1] + s[1] ** 2 + 3 * s[2] ** 2)


def candidates():
    fe = np.load(OUT / "plate_fe.npz")
    c = {k: (fe[k][0] * PX, fe[k][1] * PX) for k in fe.files}
    for p in (1, 2, 3, 5, 10, -10):
        c["E%+d%%" % p] = tuple(a / (1 + p / 100) for a in c["right"])
    return c, fe


def main():
    seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    inner = np.zeros((H, W), bool)
    inner[EDGE:-EDGE, EDGE:-EDGE] = True
    ok = inner & (R * PX >= A * PX + 31)
    cand, fe = candidates()
    # noise of the measurement: pairs of photographs without load
    still, stb = [], []
    for s in range(100, 106):
        a, _, b = true_pair(s)
        e = measure(a, b)[2]
        still.append(e[:, ok].std(1))
        stb.append(blocks(e, ok))
    sig, sigb = np.mean(still, 0), np.nanstd(np.array(stb), axis=(0, 1))
    print("still pair: strain noise per pixel (1e-6)", (sig * 1e6).round(1), " per 5 mm square", (sigb * 1e6).round(2))
    rows = []
    for s in range(seeds):
        ref, cur, _ = true_pair(s)
        um, vm, em = measure(ref, cur)
        ex = fe["right"][2:5]
        if s == 0:
            gt = np.array(HoleSeries(A, W2, L2, PULL, E, NU).stress(np.where(R < A, A, X), np.where(R < A, 0, Y)))
            m = mises(hooke(em)) - mises(gt)
            for lo, hi in ((0, 10), (10, 31), (31, 60), (60, 400)):
                q = inner & (R * PX >= A * PX + lo) & (R * PX < A * PX + hi)
                fv = fe["right"][5]
                print("%3d-%3d px from the hole: photo %+6.1f +- %5.1f MPa, calculation %+5.1f +- %4.1f MPa against the exact plane solution"
                      % (lo, hi, m[q].mean(), m[q].std(), (fv - mises(gt))[q].mean(), (fv - mises(gt))[q].std()))
        for name, (u, v) in cand.items():
            uc, vc = align(u, v, um, vm, ok)
            el = measure(ref, deformed_photo(ref, uc, vc))[2]
            d = em - el
            b = np.abs(blocks(d, ok)) / sigb[None]
            rows.append(dict(seed=s, case=name, share=float((np.abs(d[:, ok]) > 4.2 * sig[:, None]).any(0).mean()), block=float(np.nanmax(b)),
                             comp=int(np.nanargmax(np.nanmax(b, axis=0))), strain_ratio=float((em[0] * el[0])[ok].sum() / (el[0] ** 2)[ok].sum()),
                             gamma=float(2 * d[2][ok].mean()), mises_rms=float(np.sqrt(np.mean((mises(hooke(em)) - mises(hooke(el)))[ok] ** 2))), way="same measurement"))
            if name in ("right", "held90", "held75", "held50"):
                for lo in (0, 31):
                    q = inner & (R * PX >= A * PX + lo)
                    for way, ee in (("same measurement", el), ("plain difference", fe[name][2:5])):
                        dd = em - ee
                        rows.append(dict(seed=s, case=name, way=way, from_px=lo, share=float((np.abs(dd[:, q]) > 4.2 * sig[:, None]).any(0).mean()),
                                         max_mpa=float(np.abs(mises(hooke(em)) - mises(hooke(ee)))[q].max())))
            if s == 0 and name in ("right", "held75", "held50", "tilt1"):
                np.savez_compressed(OUT / ("maps_%s.npz" % name), em=em.astype(np.float32), el=el.astype(np.float32), vm=fe[name][5].astype(np.float32),
                                    cur=cur.astype(np.float32), ok=ok, sig=sig, sigb=sigb, ed=fe[name][2:5].astype(np.float32))
        print("seed", s, flush=True)
    (OUT / "photo_compare.json").write_text(json.dumps(rows), encoding="utf8")
    print("%-14s %28s %22s %14s %14s %10s" % ("case", "share of pixels > 4.2 sigma", "largest square, sigma", "strain ratio", "shear 1e-6", "rms MPa"))
    for name in cand:
        q = [r for r in rows if r["case"] == name and "block" in r]
        print("%-14s %27.2f%% %10.1f (%.1f-%.1f) c%d %12.4f %13.1f %9.1f" % (name, 100 * np.mean([r["share"] for r in q]), np.mean([r["block"] for r in q]), min(r["block"] for r in q),
              max(r["block"] for r in q), q[0]["comp"], np.mean([r["strain_ratio"] for r in q]), 1e6 * np.mean([r["gamma"] for r in q]), np.mean([r["mises_rms"] for r in q])))
    for name in ("right", "held90", "held75", "held50"):
        for lo in (0, 31):
            for way in ("plain difference", "same measurement"):
                q = [r for r in rows if r["case"] == name and r.get("from_px") == lo and r["way"] == way]
                print("%-8s from %2d px  %-17s share %.2f%%  largest %.0f MPa" % (name, lo, way, 100 * np.mean([r["share"] for r in q]), np.mean([r["max_mpa"] for r in q])))


if __name__ == "__main__":
    main()
