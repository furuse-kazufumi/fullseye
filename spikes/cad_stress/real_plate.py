"""Measured displacement of a steel plate with a hole (Zenodo 11257192, CC BY 4.0, Troeger, Hartmann, Anton, Wessels) against the calculation.
The measured movement of the two ends is the boundary condition; everything between is compared.  The force is not in the data set."""
import json

import numpy as np
from cs_common import M, OUT, rect_path, solve_linear, tube
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree

d = np.genfromtxt("E:/fs_work/data_public/zenodo_11257192/20231116_displacements_raw.csv", delimiter=",", skip_header=1)
P, U = d[:, :2] - [40, 10], d[:, 2:]
tree = cKDTree(P)
j = tree.query(P, k=13)[1][:, 1:]
off = np.linalg.norm(U - np.median(U[j], axis=1), axis=1)
good = off < 6 * np.median(off)
print("points %d, set aside as stray %d, spacing %.2f mm" % (len(P), (~good).sum(), np.median(tree.query(P, k=2)[0][:, 1])))
P, U = P[good], U[good]


def end(sign, c):
    """Smooth movement of one end: quadratic in y, linear in x, through the points of the last 4 mm."""
    k = sign * P[:, 0] > 36
    B = lambda x, y: np.column_stack([np.ones(len(x)), y, y * y, x - sign * 40])            # noqa: E731
    co = np.linalg.lstsq(B(*P[k].T), U[k, c], rcond=None)[0]
    print("end %+d component %d: scatter %.2f um" % (sign, c, 1e3 * np.std(U[k, c] - B(*P[k].T) @ co)))
    return lambda x, y: B(x, y) @ co


ends = {s: (end(s, 0), end(s, 1)) for s in (-1, 1)}
a, b = rect_path(4.0, 10.025, 40.0, full=True)
mesh = M.soft_solid_mesh(tube(a, b, 0.0, 3.05, closed=True), 2.4, refine=[{"center_mm": (0, 0, 1.5), "radius_mm": 5.5, "edge_mm": 1.1}])
N = np.asarray(mesh["nodes"])
low = N[(N[:, 2] < 1e-6)]
Q = low[[np.linalg.norm(low - p, axis=1).argmin() for p in ((-40, -10, 0), (40, -10, 0), (-40, 10, 0))]]
sup = [{"where": (lambda X, s=s: np.abs(X[:, 0] - 40 * s) < 1e-6), "move_mm": (lambda X, s=s: np.column_stack([ends[s][0](X[:, 0], X[:, 1]), ends[s][1](X[:, 0], X[:, 1]), np.full(len(X), np.nan)]))} for s in (-1, 1)]
sup.append({"where": lambda X: (np.linalg.norm(X[:, None] - Q[None], axis=2) < 1e-6).any(1), "move_mm": (None, None, 0)})


def strain(U_, radius=2.0):
    """Plane fit of the displacement within ``radius`` around every point: the same for photo and calculation."""
    out = np.full((len(P), 3), np.nan)
    t = cKDTree(P)
    for i, k in enumerate(t.query_ball_point(P, radius)):
        if len(k) >= 12:
            A = np.column_stack([np.ones(len(k)), P[k] - P[i]])
            g = np.linalg.lstsq(A, U_[k], rcond=None)[0][1:]
            out[i] = g[0, 0], g[1, 1], 0.5 * (g[0, 1] + g[1, 0])
    return out


em = strain(U)
res = {}
r0 = np.hypot(*P.T)
for nu in (0.26, 0.30):
    r, _ = solve_linear(mesh, 210e3, nu, sup, [])
    X, D = r["nodes10_rest_mm"], r["nodes10_mm"] - r["nodes10_rest_mm"]
    top = np.abs(X[:, 2] - 3.05) < 1e-6
    f = LinearNDInterpolator(X[top, :2], D[top, :2])
    uc = f(P)
    ok = np.isfinite(uc).all(1) & (r0 > 4 + 2.0) & (np.abs(P[:, 0]) < 34) & (np.abs(P[:, 1]) < 8.5)
    ec = np.full_like(em, np.nan)
    fin = np.isfinite(uc).all(1)
    ec = strain(np.where(fin[:, None], uc, 0.0))
    q = ok & np.isfinite(em).all(1)
    du, de = (U - uc)[q], (em - ec)[q]
    F = float(r["reactions_n"][1, 0])
    print("nu %.2f: %d nodes; displacement difference rms %.2f / %.2f um of a range %.1f / %.1f um; strain difference rms %s, mean %s (1e-6); mean strain photo %s calc %s; end force for E 210000: %.0f N = %.1f MPa; largest von Mises %.1f"
          % (nu, len(X), *(1e3 * np.sqrt((du ** 2).mean(0))), *(1e3 * np.ptp(U[q], axis=0)), (1e6 * de.std(0)).round(), (1e6 * de.mean(0)).round(), (1e6 * em[q].mean(0)).round(), (1e6 * ec[q].mean(0)).round(), F, F / (20.05 * 3.05), r["von_mises_mpa"].max()))
    near = (r0 > 6) & (r0 < 8) & (np.abs(P[:, 0]) < 1.5) & np.isfinite(em).all(1)
    far = (np.abs(P[:, 0]) > 20) & q
    print("   beside the hole (2 to 4 mm from its edge): exx photo %.0f +- %.0f, calc %.0f; far away photo %.0f, calc %.0f" % (1e6 * em[near, 0].mean(), 1e6 * em[near, 0].std() / np.sqrt(near.sum()), 1e6 * ec[near, 0].mean(), 1e6 * em[far, 0].mean(), 1e6 * ec[far, 0].mean()))
    res[str(nu)] = dict(du=(1e3 * np.sqrt((du ** 2).mean(0))).tolist(), de=(1e6 * de.std(0)).tolist())
(OUT / "real_plate.json").write_text(json.dumps(res))
