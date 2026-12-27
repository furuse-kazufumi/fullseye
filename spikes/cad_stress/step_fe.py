"""STEP (read by step_read.py) -> solid mesh -> stress, with the unit right and wrong, and with coarse to fine CAD triangles."""
import numpy as np
from cs_common import M, OUT, solve_linear, HoleSeries

import mesh_props
import meshrepair

NU = 0.0                                                   # the plane solution is then exact through the thickness
exact = float(100 * HoleSeries(5.0, 20.0, 50.0, 1.0, 70e3, 0.3).stress(0.0, 5.0)[0])


def read(name, scale):
    d = np.load(OUT / "step" / name)
    V, F = meshrepair.weld_vertices(d["V"], d["F"], tol=1e-7 * np.ptp(d["V"], axis=0).max())
    return V * scale, F


def run(name, scale, what, force=16000.0, pull=None, edge=3.5, fine=1.0):
    V, F = read(name, scale)
    size = np.ptp(V, axis=0)
    k = size[0] / 100                                       # mesh sizes follow the part, as an automatic choice would
    line = "%-26s %-24s size %-26s volume %.5g mm3" % (name, what, "x".join("%.4g" % s for s in size) + " mm", mesh_props.mesh_volume((V, F)))
    try:
        m = M.soft_solid_mesh((V, F), edge * k, refine=[{"center_mm": (0, 0, size[2] / 2 + V[:, 2].min()), "radius_mm": 6.0 * k, "edge_mm": fine * k}])
        x0, x1 = V[:, 0].min(), V[:, 0].max()
        tol = 1e-6 * size[0]
        N = np.asarray(m["nodes"])
        L, R = N[np.abs(N[:, 0] - x0) < tol], N[np.abs(N[:, 0] - x1) < tol]
        one, two = L[np.abs(L[:, 1]).argmin()], R[np.linalg.norm(R[:, 1:] - [V[:, 1].max(), V[:, 2].min()], axis=1).argmin()]
        at = lambda q: (lambda P: np.linalg.norm(P - q, axis=1) < tol)     # noqa: E731
        sup = [{"where": lambda P: np.abs(P[:, 0] - x0) < tol, "move_mm": (0, None, None)}, {"where": at(one), "move_mm": (None, 0, 0)}, {"where": at(two), "move_mm": (None, None, 0)}]
        r, _ = solve_linear(m, 70e3, NU, sup, [{"where": lambda P: np.abs(P[:, 0] - x1) < tol, **({"force_n": (force, 0, 0)} if pull is None else {"traction_mpa": (pull, 0, 0)})}])
        crown = (np.hypot(N[:, 0], N[:, 1]) < 5.02 * k) & (np.abs(N[:, 0]) < 0.6 * k)
        s = r["stress_mpa"][crown, 0, 0]
        line += " | %5d nodes, sxx at the crown of the hole mean %.4g, range %.4g to %.4g MPa (exact %.4g), largest von Mises %.4g, farthest movement %.3g mm" % (
            len(r["nodes10_mm"]), s.mean(), s.min(), s.max(), exact, r["von_mises_mpa"].max(), np.linalg.norm(r["displacement_mm"], axis=1).max())
    except ValueError as e:
        line += " | refused: " + str(e)
    print(line, flush=True)


for t in ("0.1", "0.01", "0.001"):
    run("plate_mm_%s.npz" % t, 1000.0, "m -> mm")
for u in ("inch", "m"):
    run("plate_%s_0.01.npz" % u, 1000.0, "m -> mm")
run("plate_mm_0.01.npz", 1.0, "WRONG: metres as mm")
run("plate_mm_0.01.npz", 1.0, "WRONG, load in MPa", pull=100.0)
run("plate_lie_0.01.npz", 1000.0, "file says m, meant mm")
run("plate_lie_0.01.npz", 1000.0, "same, load in MPa", pull=100.0)
