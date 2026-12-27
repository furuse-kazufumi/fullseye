"""Sort the parts in a picture into kinds by themselves, by shape and colour, and paint each kind in its own colour.

    python examples/group_parts.py                    # prints the kinds and compares them with what was drawn
    python examples/group_parts.py --out parts.png    # also saves picture and answer side by side
    python examples/group_parts.py --show             # also shows them in a window
"""
from __future__ import annotations

import argparse

import numpy as np

import fullseye as fs

KINDS = ("washer", "steel pin", "brass pin", "nut")
H, W, CELL = 480, 720, 80


def tray(seed=3):
    """A picture of 54 parts (one of them scrap) on a dark tray, lit unevenly, and which kind each one is."""
    rng = np.random.default_rng(seed)
    r, c = np.mgrid[:H, :W].astype(float)
    img = np.zeros((H, W, 3)) + (0.10, 0.12, 0.15)
    parts = []
    cells = [(i, j) for i in range(H // CELL) for j in range(W // CELL)]
    for n, (i, j) in enumerate(cells):
        y, x = (np.array([i, j]) + 0.5) * CELL + rng.uniform(-7, 7, 2)
        kind = -1 if n == 31 else int(rng.integers(4))          # one scrap piece that is like nothing else
        a = rng.uniform(0, np.pi)
        u, v = (c - x) * np.cos(a) - (r - y) * np.sin(a), (c - x) * np.sin(a) + (r - y) * np.cos(a)
        size, d = rng.uniform(0.95, 1.05), np.hypot(u, v)
        if kind == 0:
            shape, color = (d < 21 * size) & (d > 11 * size), (0.70, 0.72, 0.76)
        elif kind in (1, 2):
            shape, color = (abs(u) < 27 * size) & (abs(v) < 5.5 * size), ((0.70, 0.72, 0.76), (0.85, 0.62, 0.22))[kind - 1]
        elif kind == 3:
            six = np.max([abs(u * np.cos(t) + v * np.sin(t)) for t in (0, np.pi / 3, 2 * np.pi / 3)], 0)
            shape, color = (six < 17 * size) & (d > 7 * size), (0.85, 0.62, 0.22)
        else:
            shape, color = (abs(u) < 30) & (abs(v) < 30) & ~((u > -14) & (v > -14)), (0.75, 0.16, 0.14)
        img[shape] = color
        parts.append((y, x, kind))
    light = 1.0 - 0.25 * np.hypot((r - H / 2) / H, (c - W / 2) / W)
    img = np.clip(img * light[..., None] + rng.normal(0, 0.015, img.shape), 0, 1)
    return img, parts


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", help="save picture and answer side by side as PNG")
    p.add_argument("--show", action="store_true", help="show them in a window")
    args = p.parse_args(argv)
    img, parts = tray()

    # 1. One row per part: its shape, and its colour as a share of the brightness (so that uneven light does not matter).
    regions = fs.ledger.blob_label(img.max(2) > 0.35)
    table = fs.ledger.blob_features(regions)
    rows, cols = np.nonzero(regions)
    count = np.bincount(regions[rows, cols])[table["label"]]
    mean = np.stack([np.bincount(regions[rows, cols], img[rows, cols, j])[table["label"]] / count for j in range(3)], 1)
    table["yellow"] = 1 - mean[:, 2] / mean[:, 0]
    names = ["area", "eccentricity", "yellow"]

    # 2. Groups. Nobody says how many: crowds of like parts are found, and the odd one stays out.
    kinds = fs.group_density(table, names=names, min_rows=4)
    print("%d parts, %d kinds; compared after dividing by %s" % (
        table["n"], kinds["count"], ", ".join("%s %.3g" % s for s in kinds["scales"].items())))
    g = kinds["groups"]
    for k in range(kinds["count"]):
        print("  kind %d: %2d parts, area %4.0f px, eccentricity %.2f, yellow %.2f" % (
            (g["label"][k], g["size"][k]) + tuple(g["mean_" + n][k] for n in names)))
    for i, why in zip(kinds["outside"], kinds["reasons"]):
        print("  part at row %.0f, column %.0f is in no kind: %s" % (table["row"][i], table["col"][i], why))

    # 3. The same with a number: ask how many, then k-means on the parts that are like others.
    like = {n: table[n][kinds["label"] > 0] for n in names}
    many = fs.group_count(like)
    print("how many?", many["reason"])
    again = fs.group_kmeans(like, many["k"])

    # 4. Compare with what was drawn, and paint every kind in one colour.
    drawn = np.array([parts[int(np.argmin([(y - r) ** 2 + (x - c) ** 2 for y, x, _ in parts]))][2]
                      for r, c in zip(table["row"], table["col"])])
    for name, found, truth in (("group_density", kinds["label"], drawn + 1), ("group_kmeans", again["label"], drawn[drawn >= 0] + 1)):
        assert len({*zip(found.tolist(), truth.tolist())}) == len(set(truth.tolist())) == len(set(found.tolist())), name
    answer = fs.group_labelimage(regions, kinds, ids=table["label"])
    colors = np.array([[1, 1, 1], [0.34, 0.71, 0.91], [0.90, 0.62, 0.0], [0.0, 0.62, 0.45], [0.80, 0.47, 0.65]])
    painted = np.where((regions > 0)[..., None], colors[answer], img * 0.6)
    both = np.concatenate([img, np.ones((H, 8, 3)), painted], 1)
    if args.out:
        fs.write_image(args.out, both)
        print("saved", args.out)
    if args.show:
        print(fs.show(both, title="parts, and their kinds"))
    print("PASS: all %d parts are with their own kind (%s), and the scrap piece is in none" % (table["n"], ", ".join(KINDS)))


if __name__ == "__main__":
    main()
