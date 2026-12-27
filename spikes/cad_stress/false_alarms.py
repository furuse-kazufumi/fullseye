"""How often a right calculation is blamed: other patterns and noise, limit from 8 repetitions.  Usage: python false_alarms.py [runs]"""
import sys

import numpy as np

sys.path[:0] = [".", "examples_3d"]
import cad_stress_photo as ex    # noqa: E402

LG = ex.LG
t = np.linspace(0, 2 * np.pi, 73)[:-1]
plate = {"outline_mm": [(-50, -20), (50, -20), (50, 20), (-50, 20)], "holes_mm": [5 * np.column_stack([np.cos(t), np.sin(t)])], "thickness_mm": 4.0}
pin = {"where": {"high_mm": (-50, -20, None)}, "move_mm": (None, 0, None)}
calc = LG.cad_solve_stress(plate, young_mpa=70e3, poisson=0.33, supports=[{"where": {"high_mm": (-50, None, None)}, "move_mm": (0, None, None)}, pin], loads=[{"where": {"low_mm": (50, None, None)}, "force_n": (16000, 0, 0)}])
x, y = np.meshgrid((np.arange(1000) - 499.5) * 0.05, (np.arange(800) - 399.5) * 0.05)
move, seen = ex.real_part(), 0
runs = int(sys.argv[1]) if len(sys.argv) > 1 else 12
for s in range(1, runs + 1):
    a, b = ex.photographs(move, np.random.default_rng(s))
    r = LG.cad_compare_photo(a, b, calc, mm_per_px=0.05, origin_px=ex.ORIGIN, region=np.hypot(x, y) >= 5, seed=s)
    seen += r["difference_seen"]
    print(s, "largest %.2f limit %.2f ratio %.4f +- %.4f" % (r["largest_difference"], r["limit"], r["strain_ratio"], r["strain_ratio_noise"]), flush=True)
print("blamed %d of %d" % (seen, runs))
