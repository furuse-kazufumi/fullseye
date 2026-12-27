"""The full plate with a hole (100 x 40 x 4 mm, hole 10 mm, aluminium, 100 MPa pull) with right and deliberately wrong set-ups.
Writes the displacement and strain of the seen face at every camera pixel.  Usage: python plate_fe.py"""
import time

import numpy as np
from cs_common import M, OUT, S, rect_path, solve_linear, tube
from scipy import ndimage as ndi

A, W2, L2, T = 5.0, 20.0, 50.0, 4.0
E, NU, PULL = 70e3, 0.33, 100.0
PX = 20.0                                                  # pixels per mm
H, W = 800, 1000                                           # picture: 40 x 50 mm around the hole


def pixel_grid():
    y, x = np.mgrid[0:H, 0:W].astype(float)
    return (x - (W - 1) / 2) / PX, (y - (H - 1) / 2) / PX


def to_pixels(mesh, mat, r, z_face=T):
    """u, v (mm) and exx, eyy, exy at every pixel from the quadratic triangles of the face; NaN in the hole.  Also nodal von Mises."""
    b = S._Body(mesh, mat)
    X, U = r["nodes10_rest_mm"], r["nodes10_mm"] - r["nodes10_rest_mm"]
    F6 = b.F6[np.all(np.abs(X[b.F6][:, :, 2] - z_face) < 1e-6, axis=1)]
    out = np.full((6, H, W), np.nan)
    vm = np.zeros(len(X))
    vm[:len(r["von_mises_mpa"])] = r["von_mises_mpa"]
    for f in F6:
        P = X[f[:3], :2] * PX + [(W - 1) / 2, (H - 1) / 2]
        x0, y0 = np.maximum(np.ceil(P.min(0) - 1e-9), 0).astype(int)
        x1, y1 = np.floor(P.max(0) + 1e-9).astype(int)
        x1, y1 = min(x1, W - 1), min(y1, H - 1)
        if x1 < x0 or y1 < y0:
            continue
        yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1]
        Ti = np.linalg.inv(np.column_stack([P[1] - P[0], P[2] - P[0]]))
        q = np.stack([xx - P[0, 0], yy - P[0, 1]], -1) @ Ti.T
        L = np.stack([1 - q.sum(-1), q[..., 0], q[..., 1]], -1)
        ok = L.min(-1) >= -1e-9
        if not ok.any():
            continue
        L = L[ok]
        N = np.column_stack([L * (2 * L - 1), 4 * L[:, 0] * L[:, 1], 4 * L[:, 1] * L[:, 2], 4 * L[:, 2] * L[:, 0]])
        dL = np.vstack([-Ti.sum(0), Ti]) * PX                   # d L / d (x, y) in 1/mm
        d = (4 * L - 1)[:, :, None] * dL
        em = [4 * (L[:, i, None] * dL[j] + L[:, j, None] * dL[i]) for i, j in ((0, 1), (1, 2), (2, 0))]
        G = np.concatenate([d, np.stack(em, 1)], 1)
        u = U[f][:, :2]
        g = np.einsum("pak,ai->pik", G, u)
        out[:, yy[ok], xx[ok]] = np.vstack([(N @ u).T, g[:, 0, 0], g[:, 1, 1], 0.5 * (g[:, 0, 1] + g[:, 1, 0]), L @ vm[f[:3]]])
    x, y = pixel_grid()
    hole = np.hypot(x, y) < A
    miss = np.isnan(out[0])
    print("pixels without a triangle outside the hole: %d" % (miss & ~hole).sum())
    idx = ndi.distance_transform_edt(miss, return_distances=False, return_indices=True)
    return out[:, idx[0], idx[1]]


def main():
    a, b = rect_path(A, W2, L2, full=True)
    t0 = time.perf_counter()
    mesh = M.soft_solid_mesh(tube(a, b, 0.0, T, closed=True), 3.5, refine=[{"center_mm": (0, 0, T / 2), "radius_mm": 7.0, "edge_mm": 1.6}])
    print("mesh %.1f s" % (time.perf_counter() - t0), mesh["quality"]["volume_error"], len(mesh["nodes"]))
    left, right = (lambda P: P[:, 0] < -L2 + 1e-6), (lambda P: P[:, 0] > L2 - 1e-6)
    line = lambda P: (P[:, 0] < -L2 + 1e-6) & (np.abs(P[:, 1]) < 1.0)           # noqa: E731
    one = np.array(mesh["nodes"])[line(mesh["nodes"])][0]
    at = lambda P: np.linalg.norm(P - one, axis=1) < 1e-6      # noqa: E731
    two = np.array(mesh["nodes"])[right(mesh["nodes"])]
    two = two[np.linalg.norm(two - [L2, W2, 0], axis=1).argmin()]              # a corner: stops the turn about the pulling direction
    at2 = lambda P: np.linalg.norm(P - two, axis=1) < 1e-6     # noqa: E731
    slide = [{"where": left, "move_mm": (0, None, None)}, {"where": at, "move_mm": (None, 0, 0)}, {"where": at2, "move_mm": (None, None, 0)}]

    def held(share):                                       # only this share of the left end is held in x
        lim = -W2 + 2 * W2 * (1 - share)
        return [{"where": lambda P: (P[:, 0] < -L2 + 1e-6) & (P[:, 1] >= lim - 1e-6), "move_mm": (0, None, None)}, {"where": at, "move_mm": (None, 0, 0)}, {"where": at2, "move_mm": (None, None, 0)}]
    pull = [{"where": right, "traction_mpa": (PULL, 0, 0)}]

    def tilt(deg):
        q = np.radians(deg)
        return [{"where": right, "traction_mpa": (PULL * np.cos(q), PULL * np.sin(q), 0)}]
    cases = {"right": (E, slide, pull), "clamp": (E, [{"where": left, "move_mm": (0, 0, 0)}], pull)}
    for s in (0.95, 0.9, 0.75, 0.5):
        cases["held%02d" % round(100 * s)] = (E, held(s), pull)
    for d in (0.1, 0.25, 0.5, 1, 2, 5):
        cases["tilt%g" % d] = (E, slide, tilt(d))
    base = None
    res = {}
    for name, (e, sup, load) in cases.items():
        t0 = time.perf_counter()
        r, mat = solve_linear(mesh, e, NU, sup, load)
        res[name] = to_pixels(mesh, mat, r).astype(np.float32 if name != "right" else float)
        if name == "right":
            base = r
            mean_pull = float(np.mean([v[0] for p, v in zip(mesh["nodes"], r["displacement_mm"]) if p[0] > L2 - 1e-6]))
        print(name, "%.1f s" % (time.perf_counter() - t0), "nodes", len(r["nodes10_mm"]), "vm max %.1f" % r["von_mises_mpa"].max(), "imbalance", r["force_imbalance_n"], flush=True)
    # the same end movement instead of the same force, with a wrong Young's modulus: the photo cannot see it
    r, mat = solve_linear(mesh, 1.1 * E, NU, slide + [{"where": right, "move_mm": (mean_pull, None, None)}], [])
    res["E+10 moved"] = to_pixels(mesh, mat, r).astype(np.float32)
    print("E+10 moved: vm max %.1f against %.1f" % (r["von_mises_mpa"].max(), base["von_mises_mpa"].max()))
    np.savez(OUT / "plate_fe.npz", **{k.replace(" ", "_"): v for k, v in res.items()})


if __name__ == "__main__":
    main()
