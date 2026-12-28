"""Tables from verify.jsonl and photo_compare.json, for the report."""
import json

import numpy as np
from cs_common import OUT

R = [json.loads(x) for x in open(OUT / "verify.jsonl", encoding="utf8")]
W = ("node_mean", "corner_min", "corner_max", "gauss_near", "patch")
print("| case | level | nodes | time s | peak MB | " + " | ".join(W) + " | jump % | local spread % |")
for c in dict.fromkeys(r["case"] for r in R):
    for lv in range(3):
        q = [r for r in R if r["case"] == c and r["level"] == lv]
        if q:
            e = {w: [100 * (r[w] / r["exact"] - 1) for r in q] for w in W}
            print("| %s | %d (%d runs) | %d | %.1f | %.0f | " % (c, lv, len(q), np.mean([r["nodes"] for r in q]), np.mean([r["s_mesh"] + r["s_solve"] for r in q]), max(r["peak_mb"] for r in q))
                  + " | ".join("%+.1f..%+.1f" % (min(v), max(v)) for v in e.values()) + " | %.1f | %.0f..%.0f |" % (100 * np.mean([r["stress_jump"] for r in q]),
                  *(f(100 * (r["corner_max"] - r["corner_min"]) / abs(r["node_mean"]) for r in q) for f in (min, max))) + (" tip %+.2f%%" % (100 * (q[0]["tip_mm"] / q[0]["tip_exact_mm"] - 1)) if "tip_mm" in q[0] else ""))
P = [r for r in json.loads((OUT / "photo_compare.json").read_text()) if "block" in r]
for c in ("right", "E+1%", "tilt0.1", "tilt0.25"):
    q = [r for r in P if r["case"] == c]
    print(c, "strain ratio", np.round([r["strain_ratio"] for r in q], 4), "shear 1e-6", np.round([1e6 * r["gamma"] for r in q], 1))
