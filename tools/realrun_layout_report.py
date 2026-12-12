#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Summarise a layout comparison run of the standalone benchmark (``tools/realrun_bench``).

    python3 tools/realrun_layout_report.py results.jsonl [--base lab_keys64] [--out FILE]

Prints, per implementation and thread count, the geometric mean of time / time(base) over
the cases where both passed -- overall, per family and per input size -- plus a table of
selected kernels.  Only numpy-free standard library code.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import sys

KERNELS = [
    ("binary/dilate/2d2048_speckle50/box7", "2D 2048 speckle 50% box r=7 dilate"),
    ("binary/erode/2d1024_text/poly7", "2D 1024 text poly r=7 erode"),
    ("binary/dilate/2d1024_part/exact7", "2D 1024 part exact r=7 dilate"),
    ("binary/dilate/3d256_porous/box3", "3D 256 porous box r=3 dilate"),
    ("binary/erode/3d256_ball/poly7", "3D 256 ball poly r=7 erode"),
    ("setop/union/3d256_porous~seed14", "3D 256 porous union"),
    ("setop/intersection/2d2048_speckle50~seed12", "2D 2048 speckle 50% intersection"),
    ("convert/dense_to_runs/2d2048_speckle50", "2D 2048 speckle 50% dense->runs"),
    ("convert/runs_to_dense/3d256_porous", "3D 256 porous runs->dense"),
    ("grey/dilate/g3d128_cov50/box7", "3D 128 grey 50% box r=7 dilate"),
]


def gmean(xs):
    if not xs:
        return None
    return math.exp(sum(math.log(x) for x in xs) / len(xs))


def _short(name):
    if name.startswith("lab_"):
        return name[4:]
    return name


def size_class(case_id):
    inp = case_id.split("/")[2]
    if inp.startswith("2d2048") or inp.startswith("3d256"):
        return "large"
    return "small"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("jsonl")
    ap.add_argument("--base", default="lab_keys64")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    res = {}
    impls = []
    for line in open(a.jsonl):
        r = json.loads(line)
        if r.get("type") != "result":
            continue
        res[(r["case"], r["impl"], r["threads"])] = r
        if (r["impl"], r["threads"]) not in impls:
            impls.append((r["impl"], r["threads"]))
    threads = sorted({t for _, t in impls})
    lines = []
    groups = collections.OrderedDict()
    groups["all"] = lambda c: True
    for fam in ("binary", "setop", "convert", "grey"):
        groups[fam] = (lambda f: lambda c: c.startswith(f + "/"))(fam)
    groups["binary 2D"] = lambda c: c.startswith("binary/") and "/2d" in c
    groups["binary 3D"] = lambda c: c.startswith("binary/") and "/3d" in c
    groups["large inputs"] = lambda c: size_class(c) == "large"
    groups["small inputs"] = lambda c: size_class(c) == "small"
    for t in threads:
        lines.append("geometric mean of time / time(%s), %d thread(s); lower is faster"
                     % (a.base, t))
        names = [n for n, tt in impls if tt == t]
        w = 2 + max([9] + [len(_short(n)) for n in names])
        lines.append("%-12s" % "group" + "".join(_short(n).rjust(w) for n in names))
        for gname, pred in groups.items():
            row = "%-12s" % gname[:12]
            for n in names:
                xs = []
                for (c, i, tt), r in res.items():
                    if i != n or tt != t or not pred(c):
                        continue
                    b = res.get((c, a.base, t))
                    if b and b["ok"] and r["ok"] and b["median_ms"] and r["median_ms"]:
                        xs.append(r["median_ms"] / b["median_ms"])
                g = gmean(xs)
                cell = "-"
                if g is not None:
                    cell = "x%.3f" % g
                row += cell.rjust(w)
            lines.append(row)
        lines.append("")
    lines.append("selected kernels (median ms)")
    head = "%-36s" % "kernel"
    cols = [(n, t) for n, t in impls]
    w = 2 + max([8] + [len("%s@%d" % (_short(n), t)) for n, t in cols])
    head += "".join(("%s@%d" % (_short(n), t)).rjust(w) for n, t in cols)
    lines.append(head)
    for cid, label in KERNELS:
        row = "%-36s" % label[:36]
        for n, t in cols:
            r = res.get((cid, n, t))
            if r is None or r["median_ms"] is None:
                row += "-".rjust(w)
            else:
                cell = "%.2f" % r["median_ms"]
                if not r["ok"]:
                    cell += "!"
                row += cell.rjust(w)
        lines.append(row)
    bad = [(k, r["error"]) for k, r in res.items() if not r["ok"]]
    lines.append("")
    lines.append("failed results: %d" % len(bad))
    for k, e in bad[:20]:
        lines.append("  %s %s@%d: %s" % (k[0], k[1], k[2], e))
    text = "\n".join(lines) + "\n"
    if a.out:
        with open(a.out, "w") as fh:
            fh.write(text)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
