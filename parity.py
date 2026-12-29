"""Parity evidence by cross-backend differential testing (no HALCON, no compiler).

We cannot run HALCON to prove bit-parity, and this environment has no C toolchain.
But many HALCON operators are implemented in imgevolve by TWO OR MORE independent
backends — scipy vs OpenCV vs scikit-image (e.g. gauss_filter = scipy.gaussian AND
cv2.GaussianBlur; median_image = scipy AND cv2 AND skimage). If genuinely
independent libraries compute the SAME result on holdout inputs, that is real,
falsifiable evidence — but only AT THE OPERATING POINTS TESTED. Agreement here is
evidence of agreement, NOT a proof the operation is faithfully implemented: this
harness never sees HALCON, and it samples a handful of knob settings, not the
whole knob space.

For every HALCON op with >=2 comparable registry implementations, run them all on
holdout images at each KNOBS operating point and measure the max pairwise
disagreement over all of them (the worst point wins, and is named):

  agree   (<= 0.02)  independent backends match at every tested point
  close   (<= 0.10)  minor numeric/library differences (interpolation, borders)
  differ  (>  0.10)  genuinely different algorithm behind the same name — DISCLOSED,
                     not hidden (honest: a shared HALCON name is a nearest-analog,
                     not a guarantee two libs implement it identically)
  incomparable       a backend raised, or the outputs cannot be diffed. Reported as
                     its own band rather than dropped from the tally — an op we
                     could not compare is not an op that agreed.

    py -3.11 parity.py                        # summary + docs/PARITY_CROSSBACKEND.md
    py -3.11 parity.py --list differ          # show the disagreements (honest disclosure)
    py -3.11 parity.py --list incomparable    # show what could not be compared
"""
from __future__ import annotations

import argparse
import json
import os

import numpy as np

import ops
from defs_io import atomic_write

HERE = os.path.dirname(os.path.abspath(__file__))

# Knob operating points. One (a,b) is not enough: measured on this registry, 5 ops
# (threshold, fill_up, dilation/erosion/opening_circle) agree exactly at (0.5,0.4)
# yet disagree by a full 1.0 at a knob corner. Sweep the corners too.
KNOBS = [(0.5, 0.4), (0.0, 0.0), (1.0, 1.0), (0.15, 0.85)]


def _holdout(n=6, sz=64):
    rng = np.random.default_rng(20260812)
    imgs = []
    for i in range(n):
        yy, xx = np.mgrid[0:sz, 0:sz].astype(np.float64)
        base = 0.3 * (xx / sz) + 0.4 * (((yy - sz * 0.4) ** 2 + (xx - sz * 0.5) ** 2) < (sz * 0.2) ** 2)
        base += 0.12 * np.sin(xx / (3 + i)) + 0.05 * rng.standard_normal((sz, sz))
        imgs.append(np.clip(base, 0, 1))
    return imgs


def _run(op, v, a=0.5, b=0.4):
    try:
        out = ops.RT[op.name](np.asarray(v, np.float64).copy(), a, b)
        return out
    except Exception:
        return None                              # caller bands the group 'incomparable'


def _diff(a, b, out_sort):
    if a is None or b is None:
        return None
    if out_sort == "contour":                    # compare contour counts (normalised)
        if isinstance(a, dict) and isinstance(b, dict):
            na, nb = len(a.get("cs", [])), len(b.get("cs", []))
            return abs(na - nb) / max(na, nb, 1)
        return None
    if out_sort == "feature":
        try:
            return abs(float(np.asarray(a).reshape(-1)[0]) - float(np.asarray(b).reshape(-1)[0]))
        except Exception:
            return None
    if not (isinstance(a, np.ndarray) and isinstance(b, np.ndarray)):
        return None
    a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
    if a.shape != b.shape or a.ndim != 2:
        return None
    # Raw max-abs, NOT clipped to [0,1] first: clipping hid real divergence (measured —
    # highpass_image reported 0.5 where the backends actually differ by 1.0). Producing
    # out-of-range values is a disagreement, not a display detail.
    return float(np.max(np.abs(a - b)))


def analyze():
    # group comparable registry ops (same halcon name, same in/out data kind, image or region in)
    groups = {}
    for op in ops.REGISTRY:
        h = (op.halcon or "").strip()
        if not h or op.in_kind not in ("image", "region"):
            continue
        groups.setdefault((h, op.in_kind, op.out_kind), []).append(op)
    multi = {k: v for k, v in groups.items() if len(v) >= 2}

    imgs = _holdout()
    rows = []
    for (h, isort, osort), impls in sorted(multi.items()):
        worst, worst_knob = 0.0, None
        comparable = True
        for ka, kb in KNOBS:                     # worst case over the operating points
            for v in imgs:
                base = v if isort == "image" else (v > 0.5).astype(np.float64)
                outs = [_run(op, base, ka, kb) for op in impls]
                for i in range(len(outs)):
                    for j in range(i + 1, len(outs)):
                        d = _diff(outs[i], outs[j], osort)
                        if d is None:
                            comparable = False
                        elif worst_knob is None or d > worst:
                            worst, worst_knob = d, (ka, kb)
        row = {"halcon": h, "in": isort, "out": osort, "n_impl": len(impls),
               "impls": [op.name for op in impls], "knobs_tested": len(KNOBS)}
        if comparable:
            row.update({"max_disagreement": round(worst, 5),
                        "worst_knob": list(worst_knob) if worst_knob else None,
                        "band": "agree" if worst <= 0.02 else ("close" if worst <= 0.10 else "differ")})
        else:
            # Fail-closed: this group used to be dropped silently, so the headline
            # counted only ops we could compare while claiming to count ops tested.
            row.update({"max_disagreement": None, "worst_knob": None, "band": "incomparable"})
        rows.append(row)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--list", default="", help="agree|close|differ|incomparable — print that band")
    ap.add_argument("--out", default="", help="output directory; wheel defaults to the current directory")
    a = ap.parse_args()
    rows = analyze()
    bands = {"agree": 0, "close": 0, "differ": 0, "incomparable": 0}
    for r in rows:
        bands[r["band"]] += 1
    n = len(rows)
    n_cmp = n - bands["incomparable"]             # ops we could actually compare
    pts = ", ".join("(%.2f, %.2f)" % k for k in KNOBS)

    md = [
        "# Cross-backend parity — independent implementations agree at the tested points",
        "",
        "For HALCON operators imgevolve implements with >=2 INDEPENDENT backends",
        "(scipy / OpenCV / scikit-image), we run them on 6 holdout images at %d knob" % len(KNOBS),
        "operating points — %s — and measure the worst pairwise" % pts,
        "disagreement over all of them (raw max-abs, not clipped to [0,1]).",
        "",
        "| band | meaning | count |",
        "|---|---|---|",
        "| agree (<=0.02) | independent backends match at every tested point | %d |" % bands["agree"],
        "| close (<=0.10) | minor numeric/library differences | %d |" % bands["close"],
        "| differ (>0.10) | different algorithm behind a shared name — disclosed | %d |" % bands["differ"],
        "| incomparable | a backend raised or outputs cannot be diffed — not evidence | %d |"
        % bands["incomparable"],
        "",
        "**%d HALCON ops with >=2 backends; %d comparable (%d agree, %d close, %d differ), "
        "%d incomparable (honest).**"
        % (n, n_cmp, bands["agree"], bands["close"], bands["differ"], bands["incomparable"]),
        "",
        "## Detail",
        "| halcon | sort | #impl | backends | max disagreement | worst (a,b) | band |",
        "|---|---|---|---|---|---|---|",
    ]
    order = {"incomparable": 3, "differ": 2, "close": 1, "agree": 0}
    for r in sorted(rows, key=lambda r: (-order[r["band"]], r["halcon"])):
        dis = "n/a" if r["max_disagreement"] is None else "%.4f" % r["max_disagreement"]
        knob = "n/a" if not r["worst_knob"] else "%.2f/%.2f" % tuple(r["worst_knob"])
        md.append("| `%s` | %s->%s | %d | %s | %s | %s | %s |"
                  % (r["halcon"], r["in"], r["out"], r["n_impl"],
                     ", ".join(r["impls"]), dis, knob, r["band"]))
    md += ["", "## Honest reading",
           "- 'agree' means the backends agreed **at the %d operating points sampled**, on" % len(KNOBS),
           "  these 6 holdout images. It is evidence of agreement, not a proof the operation",
           "  is faithfully implemented: the knob space is not exhausted. Sampling one point",
           "  was not enough — 5 ops agreed exactly at (0.50, 0.40) and diverged by 1.0 at a",
           "  corner, which is why the sweep exists.",
           "- A shared `Op.halcon` is a nearest analogue; two libraries need not implement",
           "  it identically. 'differ' rows are disclosed, not hidden — they show where the",
           "  name is shared but the algorithm/parameters differ (e.g. Canny hysteresis,",
           "  adaptive thresholds, corner kernels).",
           "- 'incomparable' rows are counted, not dropped: an op we could not compare is",
           "  not an op that agreed.",
           "- Parity here is cross-backend, not vs HALCON itself (no license/binary).", ""]
    if a.out:
        output_root = os.path.abspath(a.out)
        markdown_path = os.path.join(output_root, "PARITY_CROSSBACKEND.md")
        json_path = os.path.join(output_root, "parity_crossbackend.json")
    elif os.path.isdir(os.path.join(HERE, "docs")) and os.path.isdir(os.path.join(HERE, "data")):
        markdown_path = os.path.join(HERE, "docs", "PARITY_CROSSBACKEND.md")
        json_path = os.path.join(HERE, "data", "parity_crossbackend.json")
    else:
        output_root = os.getcwd()
        markdown_path = os.path.join(output_root, "PARITY_CROSSBACKEND.md")
        json_path = os.path.join(output_root, "parity_crossbackend.json")

    def write_text(path, body):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        def writer(tmp):
            with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(body)
        atomic_write(path, writer, suffix=".md")

    def write_json(path, value):
        body = json.dumps(value, ensure_ascii=False, indent=1) + "\n"
        os.makedirs(os.path.dirname(path), exist_ok=True)
        def writer(tmp):
            with open(tmp, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(body)
        atomic_write(path, writer, suffix=".json")

    write_text(markdown_path, "\n".join(md))
    write_json(json_path, rows)

    print("cross-backend parity: %d HALCON ops with >=2 independent backends, %d knob points"
          % (n, len(KNOBS)))
    print("  agree %d  |  close %d  |  differ %d  |  incomparable %d  -> %s"
          % (bands["agree"], bands["close"], bands["differ"], bands["incomparable"], markdown_path))
    if a.list in bands:
        print("  --- %s ---" % a.list)
        for r in rows:
            if r["band"] == a.list:
                dis = "n/a" if r["max_disagreement"] is None else "%.4f" % r["max_disagreement"]
                print("    %-22s diff=%s  %s" % (r["halcon"], dis, ", ".join(r["impls"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
