"""One textbook problem at one fineness -> one JSON line.  Usage: python verify.py <case> <level 0..2>  (own process: memory and time)."""
import json
import sys
import time

import numpy as np
from cs_common import M, OUT, HoleSeries, peak_mb, readouts, rect_path, solve_linear, tube

import photoelastic

case, lev = sys.argv[1], int(sys.argv[2])
base_mb = peak_mb()


def on(ax, v, tol=1e-6):
    return lambda P: np.abs(P[:, ax] - v) < tol


def sym(*axes):
    return [{"where": on(a, 0.0), "move_mm": [0.0 if i == a else None for i in range(3)]} for a in axes]


t0 = time.perf_counter()
nu = 0.0 if "_nu0" in case else 0.3
kind = case.split("_")[0]
E = 210e3
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 0
thick = "_thick" in case                                      # a thicker plate allows really coarse meshes; at Poisson ratio 0 the answer is the same
if kind in ("inf", "fin"):                                   # hole of 5 mm radius, 100 MPa along x; quarter, half thickness 2 mm
    a, W2, L2 = 5.0, 20.0, (20.0 if kind == "inf" else 50.0)
    h, H = ((4.0, 4.0), (2.0, 3.0), (1.0, 2.5))[lev] if thick else ((2.0, 2.0), (1.0, 1.6), (0.5, 1.2))[lev]
    top = 5.0 if thick else 2.0
    surf = tube(*rect_path(a, W2, L2), 0.0, top)
    mesh = M.soft_solid_mesh(surf, H, refine=[{"center_mm": (0, a, 0), "radius_mm": 1.5, "edge_mm": h}], seed=seed)
    if kind == "inf":                                        # the exact stresses of the endless plate act on the cut edges
        def pull(P, n):
            r = np.hypot(P[:, 0], P[:, 1])
            k = photoelastic.kirsch_plate_stress(a, 100.0, x=np.where(r < a, a, P[:, 0]), y=np.where(r < a, 0, P[:, 1]))
            f = ((P[:, 0] > L2 - 1e-6) | (P[:, 1] > W2 - 1e-6))[:, None]
            return f * np.column_stack([k["sxx"] * n[:, 0] + k["txy"] * n[:, 1], k["txy"] * n[:, 0] + k["syy"] * n[:, 1], 0 * r])
        loads = [{"where": lambda P: (P[:, 0] > L2 - 1e-6) | (P[:, 1] > W2 - 1e-6), "traction_mpa": pull}]
        exact = 300.0
    else:
        loads = [{"where": on(0, L2), "traction_mpa": (100.0, 0, 0)}]
        exact = float(100 * HoleSeries(a, W2, L2, 1.0, E, 0.3).stress(0.0, a)[0])
    sup, point, pick = sym(0, 1, 2), (0, a, top if "_top" in case else 0), lambda s: s[..., 0, 0]
elif kind == "le1":                                          # NAFEMS LE1, lengths in cm instead of m: the stresses do not change
    t = np.linspace(0, np.pi / 2, 97)
    c = lambda p, q: np.column_stack([p * np.cos(t), q * np.sin(t)]) * (np.abs(np.column_stack([np.cos(t), np.sin(t)])) > 1e-12)   # noqa: E731
    h, H = ((4.0, 4.0), (2.0, 3.0), (1.0, 2.5))[lev] if thick else ((1.0, 1.0), (0.6, 0.85), (0.35, 0.8))[lev]
    mesh = M.soft_solid_mesh(tube(c(20, 10), c(32.5, 27.5), 0.0, 5.0 if thick else 1.0), H, refine=[{"center_mm": (20, 0, 0), "radius_mm": 1.5, "edge_mm": h}], seed=seed)

    def pull(P, n):
        f = (P[:, 0] / 32.5) ** 2 + (P[:, 1] / 27.5) ** 2 > 0.9
        return 10.0 * n * (f & (np.abs(n[:, 2]) < 0.5) & (n[:, 0] > -0.5) & (n[:, 1] > -0.5))[:, None]
    loads = [{"where": lambda P: P[:, 0] > -1, "traction_mpa": pull}]
    sup, point, pick, exact = sym(0, 1, 2), (20, 0, 0), lambda s: s[..., 1, 1], 92.7
elif kind == "cyl":                                          # thick tube 10/20 mm, 10 MPa inside, ends held: Lame
    t = np.linspace(0, np.pi / 2, 97)
    c = np.column_stack([np.cos(t), np.sin(t)])
    c[np.abs(c) < 1e-12] = 0
    mesh = M.soft_solid_mesh(tube(10 * c, 20 * c, 0.0, 5.0), (4.0, 2.5, 1.5)[lev], seed=seed)

    def press(P, n):
        r = np.hypot(P[:, 0], P[:, 1])
        return -10.0 * n * ((r < 12) & ((n[:, 0] * P[:, 0] + n[:, 1] * P[:, 1]) / r < -0.8))[:, None]
    loads = [{"where": lambda P: P[:, 0] > -1, "traction_mpa": press}]
    sup = sym(0, 1, 2) + [{"where": on(2, 5.0), "move_mm": (None, None, 0.0)}]
    point, pick, exact = (10, 0, 0), lambda s: s[..., 1, 1], 10 * 500 / 300
elif kind == "beam":                                         # 100 x 10 x 10 mm, clamped at x = 0, 100 N down at the end
    mesh = M.soft_solid_mesh(M.soft_box_mesh((100, 10, 10), (10, 1, 1))["surface"], float((6, 4, 2.6)[lev]), seed=seed)
    sup, loads = [{"where": on(0, 0.0), "move_mm": (0, 0, 0)}], [{"where": on(0, 100.0), "force_n": (0, 0, -100.0)}]
    point, pick, exact = (50, 5, 10), lambda s: s[..., 0, 0], 30.0
t_mesh = time.perf_counter() - t0
t0 = time.perf_counter()
r, mat = solve_linear(mesh, E, nu, sup, loads)
t_solve = time.perf_counter() - t0
mem = peak_mb()
out = readouts(mesh, mat, r, np.array(point, float), pick)
if kind == "beam":
    x, y, z = out["at_mm"]
    exact = 100 * (100 - x) * (z - 5) / (1e4 / 12)
    tip = -float(np.mean([v[2] for p, v in zip(mesh["nodes"], r["displacement_mm"]) if p[0] > 100 - 1e-6]))
    I, G = 1e4 / 12, E / 2.6
    out["tip_mm"], out["tip_exact_mm"] = tip, 100 * 1e6 / (3 * E * I) + 100 * 100 / (5 / 6 * G * 100)
out.update(case=case, seed=seed, thick=thick, level=lev, exact=exact, s_mesh=t_mesh, s_solve=t_solve, peak_mb=mem, base_mb=base_mb, volume_error=mesh["quality"]["volume_error"],
           min_angle=mesh["quality"]["min_dihedral_deg"], force_left_n=r["force_imbalance_n"], stable=r["stable"])
OUT.mkdir(exist_ok=True)
with open(OUT / "verify.jsonl", "a", encoding="utf8") as f:
    f.write(json.dumps(out) + "\n")
w = lambda k: "%+.1f%%" % (100 * (out[k] / exact - 1))      # noqa: E731
print(case, lev, seed, "nodes", out["nodes"], "exact %.3f" % exact, "node", w("node_mean"), "corner", w("corner_min"), w("corner_max"), "gauss", w("gauss_near"),
      "patch", w("patch"), "| mesh %.1fs solve %.1fs %.0fMB jump %.3f" % (t_mesh, t_solve, mem, out["stress_jump"]), {k: round(out[k], 5) for k in out if k.startswith("tip")}, flush=True)
