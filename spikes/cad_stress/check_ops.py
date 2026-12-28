"""The four known answers with the operator, at its default edge lengths."""
import sys
import time

import numpy as np

sys.path.insert(0, "tests")
import cadstress as C          # noqa: E402
import test_cadstress as t     # noqa: E402
from cs_common import OUT       # noqa: E402


def show(name, exact, comp, *a, **k):
    t0 = time.time()
    try:
        r = C.cad_solve_stress(*a, **k)
    except ValueError as e:
        print("%-22s refused: %s" % (name, e))
        return
    q = r["read"][0]
    v = q["stress_mpa"][comp, comp]
    print("%-22s %-12s %.3f (%+.2f %%) elements differ %.1f %%, change %+.2f %%, nodes %d / %d, peak %s %s, %.1f s" % (
        name, r["method"], v, 100 * (v / exact - 1), q["disagreement_percent"], q["change_percent"], r["coarse"]["nodes"], len(r["nodes_mm"]), r["peak"]["von_mises_mpa"], r["peak"]["undetermined"], time.time() - t0), flush=True)


al = dict(young_mpa=70e3, poisson=0.33, supports=t.SLIDE, loads=t.PULL, read_at_mm=[(0, 5, 0)])
show("hole", 324.824, 0, t.PLATE, **al)
d = np.load(OUT / "step/plate_mm_0.01.npz")          # triangles as they come from a STEP file
V, F = d["V"] * 1000, d["F"]
z = [{"where": lambda P: (P[:, 2] < 1e-6) & (abs(P[:, 0]) > 49), "move_mm": (None, None, 0)}]
show("hole, solid", 324.824, 0, (V, F), **dict(al, supports=t.SLIDE + z, poisson=0.0), method="solid")
show("hole, solid, refined", 324.824, 0, (V, F), **dict(al, supports=t.SLIDE + z, poisson=0.0), method="solid", refine=[{"center_mm": (0, 0, 2), "radius_mm": 6, "edge_mm": 1.6}])
tube = [{"where": t.INSIDE, "pressure_mpa": 10.0}]
show("cylinder", 50 / 3, 1, {"outline_mm": t.quarter_tube(), "thickness_mm": 1.0}, **t.STEEL, supports=t.SYMMETRY, loads=tube, read_at_mm=[(10, 0, 0)])
bottom = [{"where": t.box(high=(None, None, 0)), "move_mm": (None, None, 0)}]
show("cylinder, solid", 50 / 3, 1, t.extruded(t.quarter_tube(), [], 5.0), **t.STEEL, supports=t.SYMMETRY + bottom, loads=tube, read_at_mm=[(10, 0, 0)])
el = np.vstack([t.ellipse(32.5, 27.5), t.ellipse(20, 10)[::-1]])
outer = [{"where": lambda P: (P[:, 0] / 32.5) ** 2 + (P[:, 1] / 27.5) ** 2 > 0.98, "pressure_mpa": -10.0}]
show("LE1", 92.7, 1, {"outline_mm": el, "thickness_mm": 1.0}, **t.STEEL, supports=t.SYMMETRY, loads=outer, read_at_mm=[(20, 0, 0)])
beam = {"outline_mm": [(0, 0), (100, 0), (100, 10), (0, 10)], "thickness_mm": 10}
hold, down = [{"where": t.box(high=(0, None, None)), "move_mm": (0, 0, 0)}], [{"where": t.box(low=(100, None, None)), "force_n": (0, -100, 0)}]
show("beam", 30.0, 0, beam, **t.STEEL, supports=hold, loads=down, read_at_mm=[(50, 10, 0)])
show("beam, solid", 30.0, 0, t.extruded(beam["outline_mm"], [], 10.0), **t.STEEL, supports=hold, loads=down, read_at_mm=[(50, 10, 0)])
