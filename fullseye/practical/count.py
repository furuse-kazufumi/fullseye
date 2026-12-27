"""Practical series: count the things in one photo, measure them, sort good from bad, write the report.

    fullseye count photo.jpg
    fullseye count                                                   # a drawn sample with a known answer
    fullseye count photo.jpg --accept "area > 900 and circularity > 0.85" --set min_area=80
    fullseye count photo.jpg --frame 40,30,200,120                   # good = lies in this place

    from fullseye.practical import count
    r = count.run("photo.jpg", accept="circularity > 0.85")
    r["count"], r["good"], r["bad"], r["cut"], r["unjudged"], r["warnings"], r["decided"]

Nothing here is a new algorithm: ``stages()`` is a list of existing ops in the form of the MCP tool ``fullseye_pipeline``, and
``pipeline.json`` in the output folder is that list with the values that were used. An AI that runs it gets the same regions.
The guide is docs/practical/count.md. The studies behind it: examples/poc_cell_counting.py, examples/poc_particle_sizing.py.
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import re
import sys
from pathlib import Path

import numpy as np

import fullseye as fs

NAMES = ("channel", "objects", "smooth", "flatten", "level", "holes", "split", "min_area")     # what --set can fix
CHANNELS = ("grey", "red", "green", "blue")
HOLE_ITEMS = {"holes", "area_holes", "euler_number"}                 # a rule that asks for these has to see the holes
SHARE = 0.5                                                          # of an object that has to lie in the frame


# ---- the steps: existing ops, in the form of fullseye_pipeline ----

def _asks_holes(rule: str) -> bool:
    return bool(HOLE_ITEMS & set(re.findall(r"\w+", rule)))


def stages(v: dict, accept: str = "", spacing: float | None = None, colour: bool = False, frame: bool = False) -> list[dict]:
    """The ops with the decided values ``v``. The last but one says what is counted, the last what is good."""
    out = []

    def add(op, inputs=None, **params):
        first = "have:color" if colour else "have:image"
        out.append({"op": op, "inputs": inputs or ["stage:%d" % len(out) if out else first], **params})
        return "stage:%d" % len(out)

    grey = "have:image"
    if colour:
        grey = add("rgb1_to_gray") if v["channel"] == "grey" else add("access_channel", a=(0.0, 0.5, 1.0)[CHANNELS.index(v["channel"]) - 1])
    add("gaussian", params={"sigma_px": v["smooth"]})
    # the threshold looks for the rarer side: after the flattening only what is brighter than the average is left (the rest is cut at 0)
    side = v["side"] if v["flatten"] else "bright"
    if side == "dark":
        add("invert_image")
    if v["flatten"]:
        add("background_flatten", params={"degree": 2})
        add("scale_image_max")
    add("threshold", a=float(v["level"]))
    if side != v["objects"]:
        add("invert_region")
    seen = "stage:%d" % len(out)                                      # with every hole, down to one pixel
    mask = add("fill_up") if v["holes"] == "fill" else add("sk_remove_holes", a=1.0)
    parts = add("blob_label", [mask])
    if v["split"] > 0:
        depth = add("blob_distance", [mask])
        seeds = add("blob_seeds", [depth], params={"h": v["split"]})
        parts = add("blob_split", [parts, seeds, depth])
    if v.get("open"):                                                 # counted and cut without the holes, measured with them: the objects as seeds
        parts = add("blob_split", [add("blob_label", [seen]), parts, add("blob_distance", [seen])])
    size = {"spacing": spacing} if spacing else {}
    count = "area >= %.12g" % (v["min_area"] * (spacing or 1.0) ** 2)
    add("object_select", [parts], params={"where": count, **size})
    if accept:                                                        # what the edge cuts is no measure for the others: left out first
        items = fs.object_items(ndim=2)
        used = {g for n, g in zip(items["name"], items["group"]) if n in set(re.findall(r"\w+", accept))}
        if used & {"gray", "texture"}:
            size["image"] = {"ref": grey}
        if frame:
            size["pattern"] = {"ref": "have:mask"}
        add("object_select", [parts], params={"where": "%s and not touches_border then %s" % (count, accept), **size})
    return out


def execute(have: dict, steps: list[dict]) -> list:
    """Run the list; every intermediate result is kept, so that one can see where it went wrong."""
    got = dict(have)
    for k, s in enumerate(steps, 1):
        args = [got[name] for name in s["inputs"]]
        p = {name: got[x["ref"]] if isinstance(x, dict) and "ref" in x else x for name, x in s.get("params", {}).items()}
        if s["op"] in fs.op:
            a = (p["sigma_px"] - 0.3) / 2.7 if "sigma_px" in p else s.get("a", 0.5)
            got["stage:%d" % k] = fs.apply(args[0], s["op"], a=a, device="cpu")
        else:
            got["stage:%d" % k] = getattr(fs.ledger, s["op"])(*args, **p)
    return [got["stage:%d" % k] for k in range(1, len(steps) + 1)]


# ---- what a person would otherwise have to guess ----

def _separation(g) -> float:
    """How far apart the two halves of the picture are: the share of the variance that a cut in two explains (Otsu), 0..1."""
    m = fs.apply(g, "otsu") > 0
    p, var = m.mean(), g.var()
    return float(p * (1 - p) * (g[m].mean() - g[~m].mean()) ** 2 / var) if 0 < p < 1 and var > 1e-12 else 0.0


def _rim(mask):
    """The pixels of ``mask`` that have a neighbour outside (the edge of the picture is no outside)."""
    q = np.pad(mask, 1, mode="edge")
    return mask & ~(q[:-2, 1:-1] & q[2:, 1:-1] & q[1:-1, :-2] & q[1:-1, 2:])


def _best_level(s, up, down_is_background: bool) -> tuple[float, float, float, bool]:
    """The threshold whose outline lies on the steepest edges, the levels of the two sides, and whether it was moved to the background.

    An object with bright and dark faces has steep edges inside, too. So when a level nearer to the background takes in much more than
    the seam that any blurred edge gains, that level is the outline of the object, and the first one was the outline of a face.
    """
    low, high = float(np.median(s[~up])), float(np.median(s[up]))
    step, base = high - low, s[~up] if down_is_background else s[up]
    calm = 1.4826 * float(np.median(np.abs(base - np.median(base)))) / step      # the texture of the background, as a share of the step
    dy, dx = np.gradient(s)
    steep, seen = np.hypot(dy, dx), []
    for part in np.linspace(0.08, 0.92, 43):
        if (part if down_is_background else 1 - part) < 4 * calm:
            continue
        t = low + part * step
        front = s > t if down_is_background else s <= t
        front = fs.apply(front.astype(float), "fill_up") > 0
        rim = _rim(front)
        if rim.sum() >= 12:
            seen.append((float(steep[rim].mean()), part, front, int(rim.sum())))
    if not seen:
        return low + 0.5 * step, low, high, False
    best = max(seen, key=lambda x: x[:2])

    def gain(front):                                                  # only what grows on the objects: a glow elsewhere is none of them
        pieces = fs.ledger.blob_label(front)
        return int(np.isin(pieces, np.setdiff1d(pieces[best[2]], [0])).sum()) - int((best[2] & front).sum())
    near = [x for x in seen if (x[1] < min(best[1], 0.4) if down_is_background else x[1] > max(best[1], 0.6))
            and x[0] > 0.35 * best[0] and gain(x[2]) > max(2.0, step / best[0]) * best[3]]    # step / slope = the width of the edge
    if near:
        return low + max(near, key=lambda x: x[:2])[1] * step, low, high, True
    return low + best[1] * step, low, high, False


def _typical(areas) -> float:
    """The size where half of the whole area lies in smaller ones: many specks do not pull it down."""
    a = np.sort(np.asarray(areas, float))
    return float(a[np.searchsorted(np.cumsum(a), 0.5 * a.sum())])


def _areas(labels):
    n = np.bincount(np.asarray(labels).ravel())[1:]
    return n[n > 0]


def decide(have: dict, fixed: dict, one=None) -> tuple[dict, list[dict], dict]:
    """The values for ``stages``: each measured in the picture, with the reason. ``fixed`` overrides."""
    unknown = sorted(set(fixed) - set(NAMES))
    if unknown:
        raise ValueError("unknown setting %s: use %s" % (", ".join(unknown), ", ".join(NAMES)))
    for name, words in (("objects", ("bright", "dark")), ("holes", ("fill", "keep")), ("channel", CHANNELS)):
        if fixed.get(name, words[0]) not in words:
            raise ValueError("%s is one of %s, got %r" % (name, ", ".join(words), fixed[name]))
    v, why, facts = {}, [], {}
    colour = "have:color" in have

    def settle(name, value, ja, en):
        v[name] = fixed.get(name, value)
        why.append({"name": name, "value": v[name], "auto": value, "given": name in fixed, "ja": ja, "en": en})

    if colour:
        rgb = have["have:color"]
        views = {"grey": fs.apply(rgb, "rgb1_to_gray"), **{c: rgb[..., k] for k, c in enumerate(CHANNELS[1:])}}
        parts = {c: _separation(fs.apply(x, "gaussian", a=1.0)) for c, x in views.items()}
        best = max(parts, key=parts.get)
        settle("channel", best if parts[best] > parts["grey"] + 0.05 else "grey",
               "物と背景がよく分かれる色を使う(%s)" % "、".join("%s %.2f" % p for p in parts.items()),
               "the channel that separates object and background (%s)" % ", ".join("%s %.2f" % p for p in parts.items()))
        image = views[v["channel"]]
    else:
        v["channel"], image = "grey", have["have:image"]

    settle("smooth", 1.0, "1 画素の雑音を消す小さなぼかし(σ、画素)", "a small blur that removes single-pixel noise (sigma, px)")
    g = fs.apply(image, "gaussian", a=(v["smooth"] - 0.3) / 2.7)
    first = fs.apply(g, "otsu") > 0
    contrast = abs(float(np.median(g[first])) - float(np.median(g[~first]))) if first.any() and not first.all() else 0.0
    if contrast < 0.02:
        raise ValueError("no object found: the picture is the same brightness everywhere (step %.3f of 1)" % contrast)

    # is the light uneven? asked of the background: the faces of the objects may well differ in brightness
    def drift(side):
        b = [np.median(x[m]) for r_, q in zip(np.array_split(g, 6), np.array_split(side, 6))
             for x, m in zip(np.array_split(r_, 6, 1), np.array_split(q, 6, 1)) if m.mean() > 0.2]
        return float(np.ptp(b) / contrast) if len(b) > 3 else 0.0
    edge = np.ones(image.shape, bool)
    edge[2:-2, 2:-2] = False
    uneven = drift(~first if first[edge].mean() < 0.5 else first)
    def flattened(x):
        return fs.apply(fs.ledger.background_flatten(x, degree=2), "scale_image_max")

    # The flattening cuts off the side that it makes negative. With shadows beside bright objects, the picture of the shadows then looks
    # cleaner than that of the objects. So where the photo itself is clear, its own bright and dark decide the side.
    as_is, sides = _separation(g), {"bright": g, "dark": 1 - g}
    if as_is > 0.75:
        sides.pop("dark" if first[edge].mean() < 0.5 else "bright")
    after = max(_separation(flattened(x)) for x in sides.values())
    settle("flatten", uneven > 0.15 and after > as_is + 0.02,
           "背景の明るさは場所で、物と背景の差の %.0f %% 動く。物と背景の分かれ方は、そのまま %.2f、均すと %.2f(よくなる時だけ均す)" % (100 * uneven, as_is, after),
           "the background drifts by %.0f %% of the step to the objects; the two are apart by %.2f as it is, %.2f flattened (done only if better)" % (100 * uneven, as_is, after))
    v["side"], s = "bright", g
    up = first
    if v["flatten"]:
        tried = {side: flattened(x) for side, x in sides.items()}
        ups = {side: fs.apply(x, "otsu") > 0 for side, x in tried.items()}
        v["side"] = min(ups, key=lambda side: ups[side].mean())
        s, up = tried[v["side"]], ups[v["side"]]
    level, low, high, moved = _best_level(s, up, (up[edge].mean() < 0.5) if "objects" not in fixed else fixed["objects"] == v["side"])
    settle("level", round(float(level), 4), "輪郭が一番はっきりする明るさ(均した後の 0〜1)" + ("。物の中の濃淡でなく外形に合わせて背景寄りに取った" if moved else ""),
           "the level where the outline lies on the steepest edges (0 to 1, after the flattening)" + (
               "; nearer to the background, for the outer shape and not for a face of the objects" if moved else ""))
    above = s > v["level"]
    facts.update(contrast=contrast, unevenness=uneven, low=low, high=high, scaled=s, separation=_separation(s))
    rough = np.abs(g - fs.apply(g, "gaussian", a=1.0))[~above]            # what is left of the noise, in the background
    noise = 1.4826 * float(np.median(rough)) if rough.size else 0.0
    dy, dx = np.gradient(s)
    rim = _rim(above)
    facts["snr"] = contrast / max(noise, 1e-4)
    facts["edge_px"] = float((high - low) / max(np.median(np.hypot(dy, dx)[rim]), 1e-6)) if rim.any() else float("inf")

    share = float(above[edge].mean())                                 # of the rim, on the side above the level
    up_is = v["side"]                                                 # what "above the level" means in the photo
    down_is = "dark" if up_is == "bright" else "bright"
    settle("objects", up_is if share < 0.5 else down_is,
           "画像の縁は背景と考える。縁の %.0f %% が%s側" % (100 * max(share, 1 - share), "暗い" if (share < 0.5) == (up_is == "bright") else "明るい"),
           "the rim of the picture is taken as background: %.0f %% of it is %s" % (100 * max(share, 1 - share), down_is if share < 0.5 else up_is))
    facts["rim_share"] = min(share, 1 - share)
    front = above if v["objects"] == up_is else ~above
    if not front.any() or front.all():
        raise ValueError("no object found at this level: give --set objects=bright or dark, or another --set level")

    filled = fs.apply(front.astype(float), "fill_up") > 0
    inside = fs.ledger.blob_label(filled & ~front)
    gaps = rounds = 0.0
    if inside.max():
        t = fs.ledger.object_table(inside, features="area solidity")
        big = np.asarray(t["area"], float) > 68
        concave = np.nan_to_num(np.asarray(t["solidity"], float), nan=1.0) < 0.85
        ground = np.median(s[~filled]) if (~filled).any() else 0.0      # a gap shows the background, a recess in a part need not
        as_ground = np.array([abs(np.median(s[inside == n]) - ground) < 0.15 * (high - low) for n in t["label"]], bool)
        concave &= as_ground
        gaps, rounds = float(np.asarray(t["area"], float)[big & concave].sum()), float(np.asarray(t["area"], float)[big & ~concave].sum())
    facts.update(gaps=gaps, rounds=rounds)
    settle("holes", "keep" if gaps > rounds and gaps > 0.03 * filled.sum() else "fill",
           "囲まれた所のうち、物どうしの隙間らしい形 %d 画素、物の穴らしい形 %d 画素" % (gaps, rounds),
           "of the enclosed places %d px look like gaps between objects, %d px like holes in an object" % (gaps, rounds))
    mask = filled if v["holes"] == "fill" else fs.apply(front.astype(float), "sk_remove_holes", a=1.0) > 0

    pieces, depth = fs.ledger.blob_label(mask), fs.ledger.blob_distance(mask)
    whole = _areas(pieces)
    typical = _typical(whole)
    peaks = fs.ledger.blob_count_interval(mask)["peaks"]
    tall = np.sort(np.asarray(peaks["height"], float)[np.asarray(peaks["status"]) == 2])
    radius = float(tall[np.searchsorted(np.cumsum(tall ** 2), 0.5 * np.sum(tall ** 2))]) if tall.size else float(depth.max())
    facts["radius"] = radius

    def spread(areas):                                                # how unequal the objects are, dirt left aside
        a = areas[areas > 0.1 * _typical(areas)]
        a = np.log(a)
        if a.size >= 20:                                             # with many, a few clumps or halves do not decide
            return 1.4826 * float(np.median(np.abs(a - np.median(a))))
        return float(np.std(a)) if a.size > 1 else 0.0
    tries = {0.0: spread(whole)}
    for part in (0.1, 0.2, 0.35):
        h = round(max(1.0, part * radius), 2)
        tries.setdefault(h, spread(_areas(fs.ledger.blob_split(pieces, fs.ledger.blob_seeds(depth, h=h), depth))))
    usual, clear = (round(max(1.0, part * radius), 2) for part in (0.1, 0.35))
    best = min(tries, key=tries.get)
    alike = tries[best] < (0.35 if whole.size < 20 else 0.6)                                        # objects of one kind: the cut that makes them equal is right
    value = (usual if tries[usual] <= 1.15 * tries[best] + 0.02 else best) if alike else clear
    if one is not None:                                               # the user showed one object: cut so that the pieces look like it
        x, y, w, h = (int(round(q)) for q in one)
        inside = np.where(mask, pieces, 0)[max(y, 0):max(y + h, 0), max(x, 0):max(x + w, 0)]
        if not inside.any():
            raise ValueError("--one: no object was found in this rectangle (x, y, width, height)")
        most = np.bincount(inside[inside > 0]).argmax()
        typical = shown = float((inside == most).sum())
        radius = float(depth[max(y, 0):max(y + h, 0), max(x, 0):max(x + w, 0)][inside == most].max())
        facts.update(radius=radius, shown=shown)

        def unlike(areas):
            a = areas[areas > 0.2 * shown]
            return float(np.mean(np.abs(np.log(a / shown)))) if a.size else np.inf
        tries = {0.0: unlike(whole)}
        for part in (0.1, 0.2, 0.35):
            h = round(max(1.0, part * radius), 2)
            tries.setdefault(h, unlike(_areas(fs.ledger.blob_split(pieces, fs.ledger.blob_seeds(depth, h=h), depth))))
        value, alike = min(tries, key=tries.get), True
    facts["alike"] = alike
    settle("split", value,
           "くびれがこの深さ(画素)より深ければ割る。0 は割らない。" + ("示された 1 個に一番似る値" if one is not None else "物の大きさが一番そろう値" if alike else "大きさのそろわない物なので、はっきりしたくびれだけ")
           + "(大きさのばらつき %s)" % "、".join("%g: %.2f" % x for x in tries.items()),
           "pieces are cut at necks deeper than this (px), 0 = never; " + ("the value that makes them most like the one shown" if one is not None else "the value that makes the objects most alike" if alike else "objects of unequal size: only clear necks")
           + " (spread of the sizes %s)" % ", ".join("%g: %.2f" % x for x in tries.items()))
    if v["split"] > 0 and one is None:
        typical = _typical(_areas(fs.ledger.blob_split(pieces, fs.ledger.blob_seeds(depth, h=v["split"]), depth)))
    part = 0.1 if one is None else 0.35                               # shown one: scratches and paint on the table are not like it
    settle("min_area", int(round(part * typical)), "ふつうの物の面積(%d 画素)の %d %% より小さい物はごみ" % (typical, 100 * part),
           "below %d %% of the area of a typical object (%d px) it is dirt" % (100 * part, typical))
    return v, why, facts


def _decide_small(have: dict, fixed: dict, one=None):
    """``decide`` on a large photo: measured in a copy of 1.5 megapixels (means of k x k pixels), with the sizes brought back."""
    shape = next(iter(have.values())).shape
    k = int(np.ceil(np.sqrt(shape[0] * shape[1] / 1.5e6))) if shape[0] * shape[1] > 2e6 else 1
    if k == 1:
        return decide(have, fixed, one)
    h, w = shape[0] // k, shape[1] // k
    small = {n: x[:h * k, :w * k].reshape((h, k, w, k) + x.shape[2:]).mean((1, 3)) for n, x in have.items() if n != "have:mask"}
    given = {n: x / {"split": k, "min_area": k * k}.get(n, 1) if n in ("split", "min_area") else x for n, x in fixed.items()}
    v, why, facts = decide(small, given, None if one is None else [q / k for q in one])
    for n, scale in (("split", k), ("min_area", k * k)):
        v[n] = fixed.get(n, round(v[n] * scale, 2))
        for d in why:
            if d["name"] == n:
                d.update(value=v[n], auto=round(d["auto"] * scale, 2), ja=d["ja"] + "(%d 分の 1 に縮めた写しで測り、元の大きさに直した)" % k,
                         en=d["en"] + " (measured in a copy reduced %d times, given in the pixels of the photo)" % k)
    if "smooth" not in fixed:                                         # the same blur as in the copy, up to what the op offers
        v["smooth"] = min(3.0, float(k))
        next(d for d in why if d["name"] == "smooth").update(value=v["smooth"], auto=v["smooth"])
    if v["flatten"] and "level" not in fixed:                         # 0..1 is counted from the brightest pixel, which the copy has not
        def top(pictures, values):
            steps = stages(values, colour="have:color" in pictures)
            n = next(i for i, x in enumerate(steps) if x["op"] == "background_flatten")
            return float(np.max(execute(pictures, steps[:n + 1])[-1]))
        v["level"] = round(v["level"] * top(small, {**v, "smooth": 1.0}) / top(have, v), 4)
        next(d for d in why if d["name"] == "level").update(value=v["level"], auto=v["level"])
    for n in ("radius", "edge_px"):
        facts[n] *= k
    return v, why, facts


def _size_doubt(labels, facts, level) -> np.ndarray:
    """For each object: by how much its area changes (half the range, as a share) when the level moves by 15 % of the step."""
    s, move = facts["scaled"], 0.15 * (facts["high"] - facts["low"])
    n = np.bincount(labels.ravel())
    near = labels.copy()                                              # each object and a seam of 3 pixels around it
    for _ in range(3):
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            near = np.where(near == 0, np.roll(near, step, axis), near)
    rim = near != 0
    band = (s > level - move) != (s > level + move)
    return np.bincount(near[rim & band], minlength=n.size) / np.maximum(n, 1) / 2


def _around(labels, n: int = 3):
    """Each object with a seam of ``n`` pixels, and never into another object."""
    near = labels.copy()
    for _ in range(n):
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            near = np.where(near == 0, np.roll(near, step, axis), near)
    return near


def _dents(image, labels, bright: bool, step: float) -> dict[int, int]:
    """For each object: how many places inside it are enclosed by brighter ones and may be holes, however small and however thin their wall.

    The threshold loses a hole that the blur has made shallow, and one whose thin wall has become darker than the level (it is then a notch).
    Both still are a pit in the brightness. A wide pit whose floor is nearer to the object than to the ground is a mark or a recess.
    """
    from blob2d import _reconstruct_by_dilation
    from scipy import ndimage
    s = fs.apply(image, "gaussian", a=0.7 / 2.7)
    s = s if bright else 1 - s
    noise = 1.4826 * float(np.median(np.abs(s - fs.apply(s, "gaussian", a=0.7 / 2.7))))
    least, faint = max(0.2 * step, 6 * noise), max(0.05 * step, 6 * noise)      # faint: at the edge, where a thin wall is nearly lost
    near, st = _around(labels, 2), np.ones((3, 3), bool)
    free = s[near == 0]
    ground, out = float(np.median(free)) if free.size else 0.0, {}
    for n, place in enumerate(ndimage.find_objects(near), start=1):
        if place is None:
            continue
        own = np.pad(ndimage.binary_fill_holes(near[place] == n), 1)      # the middle of a wide hole belongs to it
        low = -np.where(own, np.pad(s[place], 1), min(ground, float(s[place].min())))      # upside down: pits are peaks
        floor = float(low.min())
        pit = low + -_reconstruct_by_dilation(np.where(own, floor, low), low, st)
        deep = np.pad(ndimage.distance_transform_cdt(ndimage.binary_fill_holes(np.pad(labels[place] == n, 1)), "chessboard")[1:-1, 1:-1], 1) > 2
        found, many = ndimage.label(pit > faint, structure=st)
        body = float(np.median(s[place][labels[place] == n])) if (labels[place] == n).any() else ground + step
        good = 0
        for k in range(1, many + 1):
            here = found == k
            if pit[here].max() <= least and (here & deep).sum() > 0.5 * here.sum():
                continue                                              # a faint place well inside: a shade, no hole
            deepest = float(-low[here].max())
            wide = int((here & (pit > 0.5 * pit[here].max())).sum()) >= 30
            good += not (wide and deepest > 0.5 * (ground + body))
        if good:
            out[n] = good
    return out


def _local_levels(labels, s, bright: bool) -> tuple[np.ndarray, float]:
    """The objects cut at the middle between each one and the ground around it, and how unequal these levels are (share of the step).

    One level for the whole photo lies high on the edge of an object in the shade and low on one in the light: equal objects then get
    unequal areas. ``s`` is the smoothed photo before the flattening, which cuts the ground at 0.
    """
    from scipy import ndimage
    s = s if bright else 1 - s
    near, far = _around(labels, 4), _around(labels, 9)
    out, levels, steps = np.zeros_like(labels), [], []
    for n, place in enumerate(ndimage.find_objects(far), start=1):
        if place is None:
            continue
        own, q = labels[place] == n, s[place]
        ring = (far[place] == n) & (near[place] == 0)
        if not own.any():
            continue
        ground, body = float(np.median(q[ring])) if ring.sum() >= 20 else np.inf, float(np.median(q[own]))
        if body <= ground:                                            # no ground of its own to be seen, or no step: as it was
            out[place][own] = n
            continue
        here = 0.5 * (ground + body)
        levels.append(here)
        steps.append(body - ground)
        seam = _around(np.where(own, 1, 0), 3) > 0
        cut = seam & (near[place] == n) & (q > here)
        cut |= ndimage.binary_fill_holes(cut) & own                     # inside, the first cut decides about holes
        cut &= own | (labels[place] == 0)
        inside = ndimage.binary_erosion(own, iterations=3)
        out[place][cut | inside] = n
        out[place][(labels[place] == 0) & ndimage.binary_fill_holes(own)] = 0
    return out, float(np.ptp(levels) / np.median(steps)) if len(levels) > 1 else 0.0


# ---- the whole job ----

def _left_out(image, labels) -> int:
    """How many places in the background are clearly not background and as large as an object: dim parts that the threshold passed over."""
    taken = labels > 0
    for _ in range(4):                                                # the soft edge of the objects is none of them
        taken = taken | np.roll(taken, 1, 0) | np.roll(taken, -1, 0) | np.roll(taken, 1, 1) | np.roll(taken, -1, 1)
    if taken.mean() > 0.8:
        return 0
    s = fs.apply(image, "gaussian", a=0.7 / 2.7)
    y, x = (q / max(q.max(), 1) for q in np.mgrid[:s.shape[0], :s.shape[1]].astype(float))
    waves, free = np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], -1), ~taken
    for _ in range(4):                                                # the light on the background, without the places looked for
        pick = np.flatnonzero(free)[::max(1, int(free.sum()) // 20000)]
        rest = s - waves @ np.linalg.lstsq(waves.reshape(-1, 6)[pick], s.ravel()[pick], rcond=None)[0]
        calm = 1.4826 * float(np.median(np.abs(rest[free])))
        free = ~taken & (np.abs(rest) < max(4 * calm, 1e-3))
        if free.sum() < 100:
            return 0
    odd = ~taken & (np.abs(rest) > max(6 * calm, 0.02))
    core = odd & np.roll(odd, 1, 0) & np.roll(odd, -1, 0) & np.roll(odd, 1, 1) & np.roll(odd, -1, 1)      # hairs and specks go
    found = fs.ledger.blob_label(core.astype(float))
    if not found.max():
        return 0
    usual, beside = float(np.median(_areas(labels))), taken | np.roll(taken, 2, 0) | np.roll(taken, -2, 0) | np.roll(taken, 2, 1) | np.roll(taken, -2, 1)
    n, touching = np.bincount(found.ravel()), np.bincount(found[beside].ravel(), minlength=found.max() + 1)
    solid = np.nan_to_num(np.asarray(fs.ledger.object_table(found, features="solidity")["solidity"], float))
    ok = (n[1:] > 0.3 * usual) & (n[1:] < 3 * usual) & (touching[1:] == 0)      # a shadow lies against its object
    return int(ok[np.asarray(solid > 0.8)[:ok.size]].sum()) if solid.size == ok.size else int(ok.sum())


def _slits(labels, table, radius) -> list[tuple[int, int]]:
    """Neighbours that lie along a narrow straight gap and make one full shape together: perhaps one object that a line cuts in two."""
    from scipy import ndimage
    reach = int(np.clip(round(0.8 * radius), 2, 12))           # half an object has a small radius
    centre = {int(n): (float(y), float(x)) for n, y, x in zip(table["label"], table["row"], table["col"])}
    size, out, seen = np.bincount(labels.ravel()), [], set()
    places = ndimage.find_objects(labels)
    pieces = fs.ledger.blob_label((labels > 0).astype(float))
    lump = np.zeros(size.size, int)                                   # cut at a neck by us: no gap in the photo
    lump[labels.ravel()] = pieces.ravel()
    for a in centre:
        if places[a - 1] is None:
            continue
        window = tuple(slice(max(0, q.start - reach - 1), q.stop + reach + 1) for q in places[a - 1])
        here = labels[window]
        near = ndimage.distance_transform_edt(here != a) <= reach
        beside = np.bincount(here[near & (here > 0) & (here != a)])
        for b in np.flatnonzero(beside):
            pair = (min(a, int(b)), max(a, int(b)))
            if pair in seen or lump[a] == lump[int(b)] or not 0.6 < size[a] / size[b] < 1.67:
                continue
            seen.add(pair)
            both = tuple(slice(min(p.start, q.start), max(p.stop, q.stop)) for p, q in zip(places[pair[0] - 1], places[pair[1] - 1]))
            q = labels[both]
            together = np.pad((q == pair[0]) | (q == pair[1]), 2 * reach + 2)
            grown = ndimage.distance_transform_edt(~together) <= reach / 2 + 0.5
            closed = (ndimage.distance_transform_edt(grown) > reach / 2 + 0.5) | together
            t = fs.ledger.object_table(closed.astype(int), features="solidity circularity")
            if len(t["label"]) == 1 and float(t["solidity"][0]) > 0.94 and float(t["circularity"][0]) > 0.8:
                out.append(pair)
    return out


def _frame(frame, shape):
    """A mask, a mask file, or (x, y, width, height)."""
    if isinstance(frame, (str, Path)):
        frame = fs.imgio.load(str(frame)) > 0.5
    a = np.asarray(frame)
    if a.shape == (4,):
        x, y, w, h = (int(round(float(q))) for q in a)
        a = np.zeros(shape, bool)
        a[max(y, 0):max(y + h, 0), max(x, 0):max(x + w, 0)] = True
    if a.shape != shape:
        raise ValueError("the frame is x,y,width,height or a mask of the size of the photo %s, got shape %s" % (shape, a.shape))
    if not (a != 0).any():
        raise ValueError("the frame is empty or lies outside of the photo %s" % (shape,))
    return a != 0


def run(source, accept: str | None = None, out=None, show: bool = False, spacing: float | None = None, unit: str = "mm",
        lang: str = "ja", frame=None, one=None, **fixed) -> dict:
    """Count, measure, sort; ``source`` is a file or a picture 0..1, grey or ``(H, W, 3)``. ``fixed``: the settings in ``NAMES``.

    ``accept`` is a condition over the features (``fs.object_items()``). Without it only objects of an unusual size are marked.
    ``one`` (x, y, width, height) is a rectangle around one single object, when all are of one kind: touching ones are then cut so that
    the pieces look like it, and those that do not are named.
    ``frame`` (x, y, width, height, or a mask) asks that at least half of an object lies in it; ``pattern_overlap_share`` and
    ``pattern_overlap`` can also be used in ``accept``. An object that the edge of the picture cuts is counted apart: its size is not
    known, so it is neither good nor bad. When the rule could not compare (fewer than five objects, or all of one size) nothing is called
    good: ``unjudged``.
    """
    if spacing is not None and not (np.isfinite(spacing) and spacing > 0):
        raise ValueError("spacing is the size of a pixel, above 0, got %r" % (spacing,))
    if out:
        writable(Path(out))                                           # said before the work, not after it
    photo = np.asarray(fs.imgio.load(str(source), color=True) if isinstance(source, (str, Path)) else source)
    if photo.dtype.kind in "iub":
        photo = photo / float(np.iinfo(photo.dtype).max if photo.dtype.kind != "b" else 1)
    photo = np.asarray(photo, float)
    if photo.ndim == 3 and photo.shape[2] == 4:
        photo = photo[..., :3]
    if not (photo.ndim == 2 or photo.ndim == 3 and photo.shape[2] == 3) or min(photo.shape[:2]) < 16:
        raise ValueError("a photo (H, W) or (H, W, 3) of at least 16 x 16 pixels is needed, got shape %s" % (photo.shape,))
    if not np.isfinite(photo).all() or photo.min() < 0 or photo.max() > 1:
        raise ValueError("the values of the photo must lie in 0..1 (or be whole numbers of 8 or 16 bit)")
    colour = photo.ndim == 3 and not (photo[..., :1] == photo[..., 1:]).all()
    if photo.ndim == 3 and not colour:
        photo = photo[..., 0]
    have = {"have:color" if colour else "have:image": photo}
    if frame is not None:
        have["have:mask"] = _frame(frame, photo.shape[:2])
    if one is not None and not (len(one) == 4 and np.isfinite(np.asarray(one, float)).all() and min(one[2:]) > 0):
        raise ValueError("one is (x, y, width, height) around one object, got %r" % (one,))
    values, decided, facts = _decide_small(have, fixed, one)
    rule = accept or ("not outlier(area, 5)" if frame is None else "")
    if frame is not None and "pattern_" not in rule:
        rule = ("(%s) and " % rule if rule else "") + "pattern_overlap_share >= %g" % SHARE
    values["open"] = fixed.get("holes") == "keep" or _asks_holes(rule)
    steps = stages(values, rule, spacing, colour, frame is not None)
    results = execute(have, steps)
    labels, chosen = np.asarray(results[-2]["regions"]), results[-1]
    if not labels.any():
        raise ValueError("no object of at least %g pixels found: give a smaller --set min_area" % values["min_area"])
    image = np.asarray(results[0]) if colour else photo

    extra = {"pattern": have["have:mask"]} if frame is not None else {}
    table = fs.ledger.object_table(labels, image=image, spacing=spacing, **extra,
                                   features="basic equiv_diameter circularity major minor mean_gray touches_border" + (" pattern_overlap_share" if extra else ""))
    good, undecided = {int(n) for n in chosen["labels"]}, {int(n) for n in chosen["undecided"]}
    skipped = [str(t) for t in chosen.get("notes", []) if "not judged" in str(t)]
    verdict = {int(n): "cut" if cut else "good" if n in good else "unclear" if n in undecided else "bad"
               for n, cut in zip(table["label"], table["touches_border"])}
    if skipped:                                                       # the rule compared nothing: what passed it was not judged
        verdict = {n: "unjudged" if w == "good" else w for n, w in verdict.items()}
    facts["scaled"] = np.asarray(results[next(i for i, x in enumerate(steps) if x["op"] == "threshold") - 1])
    doubt = _size_doubt(labels, facts, values["level"])
    more = {k: x if not isinstance(x, dict) else have["have:mask"] if x["ref"] == "have:mask" else image
            for k, x in steps[-1].get("params", {}).items()}
    second, holed = {}, []                                            # what the rule says when the objects are measured another way
    if _asks_holes(rule):
        dents = _dents(image, labels, values["objects"] == "bright", facts["contrast"])
        t = fs.ledger.object_table(labels, features="holes")
        clear = {int(n): int(k) for n, k in zip(t["label"], t["holes"])}
        for n, w in verdict.items():
            if w == "good" and dents.get(n, 0) != clear.get(n, 0):
                second[n] = "%d holes at this level, but %d places inside look like one: too small, too near to the edge or too faint to tell" % (clear.get(n, 0), dents.get(n, 0))
    elif "holes" not in fixed:                                        # filled without being asked: does that hide something?
        front = next(k for k, x in enumerate(steps) if x["op"] in ("fill_up", "sk_remove_holes")) - 1
        seen = np.where(np.asarray(results[front]) > 0, labels, 0)
        whole = np.bincount(labels.ravel(), minlength=labels.max() + 1)
        gone = whole - np.bincount(seen.ravel(), minlength=whole.size)
        share = {n: gone[n] / max(whole[n], 1) for n in verdict}
        usual = float(np.median(list(share.values()))) if len(share) > 2 else 0.0
        holed = [n for n in share if share[n] > max(0.01, usual + 0.01) and gone[n] >= 12]
        if any(verdict[n] == "good" for n in holed):
            passed = {int(n) for n in fs.ledger.object_select(seen, **more)["labels"]}
            for n in holed:
                if verdict[n] == "good" and n not in passed:
                    second[n] = "good only with its holes filled (%d px are open); say --set holes=keep or fill, or ask for holes == 0" % gone[n]
    evened, unequal = _local_levels(labels, np.asarray(results[next(k for k, x in enumerate(steps) if x["op"] == "gaussian")]), values["objects"] == "bright")
    facts["light"] = unequal
    if unequal > 0.1 and any(w in ("good", "bad", "unjudged") for w in verdict.values()):
        again = fs.ledger.object_select(evened, **more)
        passed, blank = {int(n) for n in again["labels"]}, any("not judged" in str(t) for t in again.get("notes", []))
        for n, w in verdict.items():
            if accept or frame is not None:
                if w in ("good", "bad") and (n in passed) != (w == "good") and not blank:
                    second.setdefault(n, "%s at one level for the whole photo, %s at the level of its own surroundings: the light is uneven" % (("good", "bad") if w == "good" else ("bad", "good")))
            elif blank and w in ("good", "bad"):                      # all of one size once the light is allowed for: nothing to compare
                verdict[n] = "unjudged"
            elif w == "bad" and n in passed:
                verdict[n] = "good"
            elif w == "good" and n not in passed:
                second.setdefault(n, "an unusual size at the level of its own surroundings: the light is uneven")
        if blank and not accept and frame is None:
            skipped = skipped or [str(t) for t in again["notes"] if "not judged" in str(t)]
    verdict.update(dict.fromkeys(second, "unclear"))

    band = fs.ledger.blob_count_interval(labels > 0)
    values = {k: x for k, x in values.items() if k in NAMES}
    result = {"count": len(verdict), "low": band["lo"], "high": band["hi"], "labels": labels, "table": table, "verdict": verdict,
              "doubt": {int(n): float(doubt[int(n)]) for n in table["label"]},
              "reasons": {**{int(k): t for k, t in chosen["reasons"].items() if verdict.get(int(k)) in ("bad", "unclear")}, **second}, "accept": rule,
              "accept_given": bool(accept) or frame is not None, "values": values, "decided": decided, "facts": facts, "stages": steps,
              "results": results, "image": image, "photo": photo, "frame": have.get("have:mask"), "spacing": spacing,
              "holed": holed, "skipped": skipped, "unit": unit if spacing else "px"}
    result["pieces"] = int(np.max(fs.ledger.blob_label((labels > 0).astype(float))))
    sizes = _areas(next(np.asarray(x) for s, x in zip(reversed(steps), reversed(results)) if s["op"] in ("blob_split", "blob_label")))
    result["area"] = int((labels > 0).sum())
    result["dropped"] = int(((sizes < values["min_area"]) & (sizes > 0.2 * values["min_area"])).sum())
    area = dict(zip((int(n) for n in table["label"]), np.bincount(labels.ravel())[np.asarray(table["label"], int)].astype(float)))
    whole = sorted(a for n, a in area.items() if verdict[n] != "cut")
    usual = whole[(len(whole) - 1) // 2] if len(whole) > 1 else np.inf
    result["multiple"] = [n for n, a in area.items() if verdict[n] != "cut" and a > 1.7 * usual] if one is None and facts["alike"] else []
    result["left_out"] = _left_out(np.asarray(results[0]) if colour else photo, labels)
    result["slits"] = _slits(labels, table, facts["radius"])
    if one is not None:
        x, y, w, h = (int(round(float(q))) for q in one)
        inside = labels[max(y, 0):max(y + h, 0), max(x, 0):max(x + w, 0)]
        shown = float(np.bincount(inside[inside > 0]).max()) if inside.any() else facts["shown"]
        result["unlike"] = [int(n) for n, a in zip(table["label"], np.bincount(labels.ravel())[np.asarray(table["label"], int)])
                            if verdict[int(n)] != "cut" and not 0.6 < a / shown < 1.5]
        part = np.bincount(inside[inside > 0], minlength=2) if inside.any() else np.zeros(2)
        result["in_one"] = int(sum(part[n] > 0.5 * area[n] and part[n] > 0.3 * part.max() for n in range(part.size) if n in area))
    for n in result["multiple"] + result.get("unlike", []):          # said to be several or another thing: not good at the same time
        if verdict[n] in ("good", "unjudged"):
            verdict[n], result["reasons"][n] = "unclear", "area %.0f px, %s" % (area[n], "%.1f times the usual" % (area[n] / usual) if one is None else "not like the one shown")
    result.update({k: sum(x == k for x in verdict.values()) for k in WORDS})
    result["warnings"] = warnings(result)
    if out:
        result["files"] = write(result, Path(out), lang)
    if show:
        view = {"image": image, "where": steps[-1]["params"]["where"]} if frame is None else {"image": image}
        fs.show(labels, "count", kind="features", options={**view, **({"scale": spacing, "unit": unit} if spacing else {})})
    return result


def warnings(r: dict) -> list[dict]:
    """When the answer should not simply be believed. The limits come from the tables in docs/practical/count.md."""
    out, n, f = [], r["count"], r["facts"]

    def warn(code, ja, en):
        out.append({"code": code, "ja": ja, "en": en})
    if f["rim_share"] > 0.25:
        warn("background", "画像の縁に背景と物が混じり、どちらが物か決めにくい。--set objects=bright か dark で指定してください",
             "the rim shows background and objects mixed; say which is the object with --set objects=bright or dark")
    if f["snr"] < 6 or f["separation"] < 0.6:
        warn("contrast", "物と背景がはっきり分かれない(差は雑音の %.1f 倍、分かれ方 %.2f)。背景の色か光を変えて撮り直してください" % (f["snr"], f["separation"]),
             "object and background are not clearly apart (step %.1f times the noise, separation %.2f); change the background or the light" % (f["snr"], f["separation"]))
    if f["edge_px"] > max(6.0, 0.5 * f["radius"]):
        warn("blur", "輪郭がぼけている(幅 %.0f 画素、物の半径 %.0f 画素)。ピントを合わせて撮り直してください" % (f["edge_px"], f["radius"]),
             "the outlines are blurred (%.0f px wide, objects of radius %.0f px); focus and take it again" % (f["edge_px"], f["radius"]))
    if f["radius"] < 5:
        warn("small", "物が小さい(半径 %.1f 画素)。近づいて撮ってください" % f["radius"],
             "the objects are small (radius %.1f px); take the photo from nearer" % f["radius"])
    if not f["alike"]:                                               # said once: here the single warnings do not tell right from wrong
        warn("mixed", "形や大きさのそろわない物なので、数が合っているかをこの道具では確かめられない。重なった物や載った物は 1 個と数える。answer.png を見て数えてください",
             "the objects differ in size or shape, so this tool cannot tell whether the count is right; one that lies on another is not counted. Check answer.png by eye")
    else:
        loose = sorted((k for k, d in r["doubt"].items() if d > 0.1), key=lambda k: -r["doubt"][k])
        if loose:
            names = ", ".join(map(str, loose[:8])) + (" ..." if len(loose) > 8 else "")
            warn("size", "%d 個は輪郭があいまいで、面積が 1 割より大きく動く(番号 %s)。面積は当てにならない。1 個が割れていないか、数も answer.png で確かめてください" % (len(loose), names),
                 "%d objects have a vague outline, their area moves by more than a tenth (numbers %s); do not trust the sizes, and check in answer.png that none was cut apart" % (len(loose), names))
        low, high = min(n, r["low"]), None if r["high"] is None else max(n, r["high"])      # a second way of counting
        if "unlike" in r:                                                 # the one shown says more than the necks
            if r["unlike"]:
                names = ", ".join(map(str, r["unlike"][:8])) + (" ..." if len(r["unlike"]) > 8 else "")
                warn("unlike", "%d 個は、示された 1 個と大きさが違う(番号 %s)。くっついているか、別の物" % (len(r["unlike"]), names),
                     "%d differ in size from the one shown (numbers %s): several together, or another thing" % (len(r["unlike"]), names))
        elif low != high:
            warn("touching", "くびれのあいまいな所があり、数は %s〜%s のどれか。物を離して撮ると決まります" % (low, high or "?"),
                 "some necks are ambiguous: the count is between %s and %s; spread the objects" % (low, high or "?"))
        elif n > 1.5 * r["pieces"] or r["pieces"] < n < 20:               # with few objects the sizes cannot confirm a cut
            warn("crowded", "%d 個のうちに、くびれで割った物がある(塊は %d つ)。くびれのある 1 個なら --set split=0。steps.png を見てください" % (n, r["pieces"]),
                 "some of the %d objects were cut apart at necks (%d pieces); if one object has a waist, --set split=0; look at steps.png" % (n, r["pieces"]))
        if r["multiple"]:
            names = ", ".join(map(str, r["multiple"][:8])) + (" ..." if len(r["multiple"]) > 8 else "")
            warn("multiple", "%d 個は、ふつうの物の 1.7 倍より大きい(番号 %s)。面どうしでくっついた物なら、数はもっと多い。離して撮ってください" % (len(r["multiple"]), names),
                 "%d are more than 1.7 times as large as usual (numbers %s): if they are several joined face to face, the count is too low; spread them" % (len(r["multiple"]), names))
        if min(f["gaps"], f["rounds"]) > 0.03 * r["area"]:
            warn("holes", "物の穴と、物どうしの隙間が混じっている。--set holes=fill か keep を試してください",
                 "holes in objects and gaps between objects are mixed; try --set holes=fill or keep")
        if r["dropped"]:
            warn("dropped", "小さい物を %d 個、ごみとして数えなかった。物なら --set min_area を下げてください" % r["dropped"],
                 "%d small ones were taken for dirt and not counted; if they are objects, lower --set min_area" % r["dropped"])
    if r["holed"]:
        warn("filled", "%d 個は、ほかの物に無い穴か暗い所を、埋めて測った(番号 %s)。穴も見るなら --set holes=keep か、条件に holes == 0 を" % (len(r["holed"]), ", ".join(map(str, r["holed"][:8]))),
             "%d have a hole or dark place that the others have not, and were measured with it filled (numbers %s); to look at holes, --set holes=keep or ask for holes == 0" % (len(r["holed"]), ", ".join(map(str, r["holed"][:8]))))
    if r["left_out"]:
        warn("left_out", "背景と違う、物くらいの大きさの所が %d か所、数に入っていない(暗めの物か影)。物なら --set level で指定するか、光を均してください" % r["left_out"],
             "%d places as large as an object differ from the background but were not counted (dimmer objects, or shadows); if they are objects, set --set level or even out the light" % r["left_out"])
    if r["slits"]:
        warn("slit", "細い隙間で向かい合う組が %d 組ある(番号 %s)。線や傷で 1 個が 2 個に割れたのなら、数は多すぎる" % (len(r["slits"]), ", ".join("%d-%d" % q for q in r["slits"][:6])),
             "%d pairs face each other across a narrow gap (numbers %s): if a line or scratch cuts one object in two, the count is too high" % (len(r["slits"]), ", ".join("%d-%d" % q for q in r["slits"][:6])))
    if r.get("in_one", 1) > 1:
        warn("one", "--one の枠に %d 個入っている。1 個だけを囲むか、1 個が割れていないか見てください" % r["in_one"],
             "the rectangle of --one holds %d objects; draw it around a single one, or see whether that one was cut apart" % r["in_one"])
    if r["skipped"] and r["unjudged"]:
        warn("not_judged", "%d 個は判定していない(5 個に足りないか、面積がほぼ同じで、外れを決められない)。--accept で条件を書いてください" % r["unjudged"],
             "%d were not judged (fewer than five, or sizes so equal that no outlier can be told); write a condition with --accept" % r["unjudged"])
    if r["cut"]:
        warn("cut", "%d 個が画像の端で切れている。数には入れ、合否は付けていない" % r["cut"],
             "%d cut by the edge of the picture: counted, but not judged" % r["cut"])
    return out


# ---- pictures and files ----

COLOURS = {"good": (0.0, 0.62, 0.45), "bad": (0.90, 0.35, 0.0), "cut": (0.55, 0.55, 0.55), "unclear": (0.94, 0.78, 0.1), "unjudged": (0.34, 0.71, 0.91)}
WORDS = {"good": ("合格", "good"), "bad": ("不合格", "bad"), "cut": ("端で切れた", "cut by the edge"), "unclear": ("決められない", "unclear"), "unjudged": ("判定していない", "not judged")}
TITLES = {"photo": ("入力", "input"), "rgb1_to_gray": ("明るさだけにする", "grey"), "access_channel": ("よく分かれる色", "best channel"), "invert_image": ("明暗を反転", "inverted"), "gaussian": ("雑音を消す", "smoothed"),
          "scale_image_max": ("背景を均す", "background flattened"), "fill_up": ("物と背景", "object or background"), "sk_remove_holes": ("物と背景", "object or background"),
          "blob_label": ("つながった塊", "connected pieces"), "blob_split": ("触れ合いを割る", "touching ones cut"),
          "object_select": ("ごみを除く", "dirt removed")}


TINTS = [(0.0, 0.45, 0.7), (0.9, 0.62, 0.0), (0.0, 0.62, 0.45), (0.8, 0.47, 0.65), (0.34, 0.71, 0.91), (0.84, 0.37, 0.0), (0.94, 0.89, 0.26)]


def _rgb(a):
    a = np.clip(np.asarray(a, float), 0, 1)
    return a.copy() if a.ndim == 3 else np.repeat(a[..., None], 3, 2)


def answer_picture(r: dict) -> np.ndarray:
    """The photo with every object outlined in the colour of its verdict, and its number."""
    pic, t = _rgb(r["photo"]), r["table"]
    for word, colour in COLOURS.items():
        mask = np.isin(r["labels"], [n for n, w in r["verdict"].items() if w == word])
        if mask.any():
            line = fs.ledger.blob_boundaries(np.where(mask, r["labels"], 0)) > 0
            pic[np.maximum.reduce([np.roll(line, (i, j), (0, 1)) for i in (0, 1) for j in (0, 1)]) & mask] = colour
    if r["frame"] is not None:
        pic[_rim(r["frame"])] = (0.0, 0.45, 0.9)
    size = max(10, min(18, int(r["facts"]["radius"] * 0.6)))
    for n, y, x in zip(t["label"], t["row"], t["col"]):
        half_w, half_h = 0.4 * size * len(str(int(n))) + 4, 0.9 * size + 4     # the plate stays inside of the picture
        x, y = (min(max(float(q), half), side - half) if side > 2 * half else side / 2
                for q, half, side in ((x, half_w, pic.shape[1]), (y, half_h, pic.shape[0])))
        y0, x0 = max(int(y - 3 * half_h), 0), max(int(x - 3 * half_w), 0)            # drawn on a small piece: the time does not grow with the photo
        piece = (slice(y0, int(y + 3 * half_h) + 1), slice(x0, int(x + 3 * half_w) + 1))
        pic[piece] = fs.annotate.text_box(pic[piece], str(int(n)), (x - x0, y - y0), anchor="cm", font_size=size, pad=2, box_alpha=0.6)
    return pic


def step_picture(r: dict, lang: str = "ja", answer=None) -> np.ndarray:
    """One small picture per step: the first one that looks wrong is the step to correct."""
    shape = r["labels"].shape
    n = max(1, int(np.ceil(np.sqrt(shape[0] * shape[1] / 1.5e6))))     # a panel need not be larger than a screen

    def small(x, mean=True):
        x = np.asarray(x)[:shape[0] // n * n, :shape[1] // n * n]
        if n == 1 or not mean:
            return x[::n, ::n]
        return x.astype(float).reshape((shape[0] // n, n, shape[1] // n, n) + x.shape[2:]).mean((1, 3))
    photo = _rgb(small(r["photo"]))
    k, panels, captions = lang != "ja", [photo], [TITLES["photo"][lang != "ja"]]
    for i, (s, x) in enumerate(zip(r["stages"], r["results"]), 1):
        if s["op"] in TITLES:
            x = x["regions"] if s["op"] == "object_select" else x
            if i == len(r["stages"]):
                panels.append(small(answer_picture(r) if answer is None else answer))
                captions.append("%d %s: %s" % (i, ("合否", "good or bad")[k], s["op"]))
                break
            panels.append(fs.annotate.overlay_labels(photo, small(x, mean=False), alpha=0.6, colors=TINTS) if s["op"] in ("blob_label", "blob_split", "object_select") else _rgb(small(x)))
            captions.append("%d %s: %s" % (i, TITLES[s["op"]][k], s["op"]))
    return fs.annotate.annotate_figure_grid(panels, captions, ncols=3, letters=False)


def rows(r: dict, lang: str = "ja") -> list[dict]:
    """The table as a person reads it: one row per object, the verdict and the reason."""
    k, t, u = lang != "ja", r["table"], r["unit"]
    return [{("番号", "number")[k]: int(n), ("判定", "verdict")[k]: WORDS[r["verdict"][int(n)]][k],
             ("面積", "area")[k] + " [%s²]" % u: round(float(t["area"][i]), 3),
             ("直径", "diameter")[k] + " [%s]" % u: round(float(t["equiv_diameter"][i]), 3),
             ("面積の幅 ±%", "area ±%")[k]: round(100 * r["doubt"][int(n)], 1),
             ("円形度", "circularity")[k]: round(float(t["circularity"][i]), 3), ("明るさ", "brightness")[k]: round(float(t["mean_gray"][i]), 3),
             ("理由", "reason")[k]: str(r["reasons"].get(int(n), ""))} for i, n in enumerate(t["label"])]


FILES = {"answer": "answer.png", "steps": "steps.png", "table": "table.csv", "pipeline": "pipeline.json", "html": "report.html", "xlsx": "report.xlsx"}


def writable(folder: Path, names=None) -> None:
    """Raise when one of the files could not be written (open in Excel, no right), before any of them is touched."""
    folder.mkdir(parents=True, exist_ok=True)
    for name in names or FILES.values():
        path, new = folder / name, not (folder / name).exists()
        try:
            with open(path, "ab"):
                pass
        except OSError as e:
            raise OSError("%s cannot be written (%s): close the program that shows it, or give another --out" % (path, e.strerror or e)) from e
        if new:
            path.unlink()


def pipeline(r: dict) -> dict:
    """What ``pipeline.json`` holds. The step that sorts good from bad is in it only where that step alone gives the answer of ``run``.

    ``run`` looks a second time: at holes too small or too near to the edge, at holes that were filled, at uneven light, at objects that are
    several. The list of ops cannot do that, and would call an object good that ``run`` calls unclear. Then the list ends with the measurement.
    """
    steps, last = r["stages"][:-1], r["stages"][-1]
    passed = {int(n) for n in r["results"][-1]["labels"]}
    same = passed == {n for n, w in r["verdict"].items() if w in ("good", "unjudged")}
    judged = same and not _asks_holes(r["accept"])
    out = {"judged": judged, "accept": r["accept"]}
    if judged:
        out["note"] = ("The last stage sorts good from bad, for this photo only: the values were measured in it. For another photo run fullseye count again. / "
                       "最後の段が合否。この写真だけの値なので、別の写真は fullseye count をもう一度")
        return {**out, "stages": [*steps, last]}
    out["note"] = ("No stage here sorts good from bad: the last one counts and measures, and its labels are all objects, not the good ones. The answer needs the "
                   "second look of fullseye count (holes, uneven light, objects joined): take good, bad and unclear from there. / "
                   "合否の段はありません。最後の段は数えて測るだけで、labels は全部の物です。合否は fullseye count の答えで見てください")
    out["verdict"] = {str(n): w for n, w in r["verdict"].items()}
    names = [n for n in fs.object_items(ndim=2)["name"] if n in set(re.findall(r"\w+", r["accept"])) and not n.startswith("pattern_")]
    more = {k: x for k, x in last["params"].items() if k not in ("where", "pattern")}
    steps[-1] = {**steps[-1], "params": {**steps[-1]["params"], **more, **({"features": names} if names else {})}}
    return {**out, "stages": steps}


def write(r: dict, folder: Path, lang: str = "ja") -> dict:
    """report.html (one file, pictures inside), report.xlsx, table.csv, pipeline.json, answer.png and steps.png."""
    import csv
    writable(folder)
    k, files = lang != "ja", {n: folder / f for n, f in FILES.items() if n != "xlsx"}
    answer, table = answer_picture(r), rows(r, lang)
    fs.imgio.save(str(files["answer"]), answer)
    fs.imgio.save(str(files["steps"]), step_picture(r, lang, answer))
    with open(files["table"], "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, list(table[0]))
        w.writeheader()
        w.writerows(table)
    files["pipeline"].write_text(json.dumps(pipeline(r), ensure_ascii=False, indent=1), "utf-8")
    decided = [{("値の名前", "setting")[k]: d["name"], ("値", "value")[k]: str(d["value"]),
                ("決め方", "how")[k]: ("指定", "given")[k] if d["given"] else ("自動", "automatic")[k], ("理由", "why")[k]: d["en" if k else "ja"]}
               for d in r["decided"]]
    head = {("数", "count")[k]: r["count"], **{WORDS[w][k]: r[w] for w in WORDS if r[w] or w in ("good", "bad")}}
    title = ("数えて分ける", "Count and sort")[k]
    files["html"].write_text(_html(title, head, r, table, decided, files, k), "utf-8")
    try:
        from fullseye.xlsxio import save_xlsx_report
        files["xlsx"] = folder / "report.xlsx"
        save_xlsx_report([(("結果", "result")[k], [head], "table"), (("注意", "warnings")[k], [{"": w["en" if k else "ja"]} for w in r["warnings"]] or [{"": "-"}], "table"),
                          (("絵", "picture")[k], answer, "color"), (("1 個ずつ", "each object")[k], table, "table"),
                          (("決めた値", "settings")[k], decided, "table")], str(files["xlsx"]), title=title, max_rows=10 ** 6)
    except ImportError:
        files.pop("xlsx", None)
        print(("Excel は書いていません: pip install \"fullseye[xlsx]\"", "no Excel file: pip install \"fullseye[xlsx]\"")[k], file=sys.stderr)
    return {n: str(p) for n, p in files.items()}


def _html(title, head, r, table, decided, files, k) -> str:
    def cells(data):
        names = list(data[0])
        return "<table><tr>%s</tr>%s</table>" % ("".join("<th>%s</th>" % html.escape(n) for n in names),
                                                "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % html.escape(str(x)) for x in d.values()) for d in data))

    def picture(name):
        return "<img alt='%s' src='data:image/png;base64,%s'>" % (name, base64.b64encode(files[name].read_bytes()).decode())
    notes = "".join("<li>%s</li>" % html.escape(w["en" if k else "ja"]) for w in r["warnings"])
    rule = r["accept"] + ("" if r["accept_given"] else ("(指定なし: 大きさが他と違う物だけを不合格にした)", " (none given: only an unusual size is bad)")[k])
    return ("<!doctype html><html lang='%s'><meta charset='utf-8'><title>%s</title><style>body{font:15px/1.6 'Yu Gothic UI',sans-serif;max-width:1000px;"
            "margin:2em auto;padding:0 1em;color:#222}img{max-width:100%%}table{border-collapse:collapse;margin:.6em 0}td,th{border-bottom:1px solid #ccc;"
            "padding:.2em .8em;text-align:left}.n{display:inline-block;margin-right:2em}.n b{display:block;font-size:2.2em;line-height:1.2}"
            ".w{background:#fff4d6;padding:.5em 1em .5em 2em}</style><h1>%s</h1><p>%s</p>%s<p>%s: <code>%s</code></p>%s<h2>%s</h2>%s<h2>%s</h2>%s<h2>%s</h2>%s</html>" % (
                ("ja", "en")[k], title, title, "".join("<span class='n'><b>%s</b>%s</span>" % (x, html.escape(n)) for n, x in head.items()),
                "<ul class='w'>%s</ul>" % notes if notes else "", ("合格の条件", "accepted if")[k], html.escape(rule), picture("answer"),
                ("1 個ずつ", "Each object")[k], cells(table), ("自動で決めた値", "Settings")[k], cells(decided),
                ("途中の絵(おかしくなった最初の段を直す)", "Step by step (correct the first one that looks wrong)")[k], picture("steps")))


# ---- the sample, and the command ----

def sample(seed: int = 1) -> tuple[np.ndarray, dict]:
    """Drawn tablets under uneven light: (picture, truth). 24 tablets, 3 of them broken, some touching, one cut by the edge."""
    rng = np.random.default_rng(seed)
    h, w, rad = 480, 640, 27.0
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    centres = [(70 + 95 * i + rng.uniform(-9, 9), 75 + 98 * j + rng.uniform(-9, 9)) for i in range(4) for j in range(6)]
    for a, b in ((0, 1), (8, 14), (16, 17)):                          # these three pairs touch
        d = np.subtract(centres[b], centres[a])
        centres[b] = tuple(np.add(centres[a], d / np.hypot(*d) * 2 * rad * 0.97))
    centres[18] = (centres[18][0], 14.0)                              # cut by the left edge
    pic = 0.30 + 0.16 * xx / w + 0.10 * yy / h                        # light from the lower right
    truth = np.zeros((h, w), int)
    for n, (cy, cx) in enumerate(centres, 1):
        d = np.hypot(yy - cy, xx - cx)
        cover = np.clip(rad - d + 0.5, 0, 1)
        if n in (4, 13, 21):                                          # broken: a piece is missing
            cover = np.minimum(cover, np.clip((xx - cx) * np.cos(n) + (yy - cy) * np.sin(n) + 8, 0, 1))
        shade = 0.80 + 0.10 * xx / w - 0.08 * np.clip(d / rad, 0, 1) ** 4
        pic = pic * (1 - cover) + shade * cover
        truth[(cover > 0.5) & (truth == 0)] = n
    pic = fs.apply(np.clip(pic, 0, 1), "gaussian", a=0.2)
    return np.clip(pic + rng.normal(0, 0.012, pic.shape), 0, 1), {"count": len(centres), "broken": 3, "cut": 1, "labels": truth}


def _value(text: str):
    name, _, x = text.partition("=")
    if name not in NAMES or not x:
        raise argparse.ArgumentTypeError("write NAME=VALUE with one of %s, got %r" % (", ".join(NAMES), text))
    if name in ("objects", "holes", "channel"):
        return name, x
    if name == "flatten":
        if x.lower() not in ("yes", "no", "true", "false"):
            raise argparse.ArgumentTypeError("flatten is yes or no, got %r" % x)
        return name, x.lower() in ("yes", "true")
    try:
        return name, float(x)
    except ValueError:
        raise argparse.ArgumentTypeError("%s needs a number, got %r" % (name, x)) from None


def _box_arg(text: str):
    try:
        box = tuple(float(q) for q in text.split(","))
    except ValueError:
        box = ()
    if len(box) != 4:
        raise argparse.ArgumentTypeError("X,Y,W,H are four numbers, got %r" % text)
    return box


def _frame_arg(text: str):
    try:
        x = [float(q) for q in text.split(",")]
    except ValueError:
        return text                                                   # a file
    if len(x) != 4:
        raise argparse.ArgumentTypeError("the frame is X,Y,W,H or a mask file, got %r" % text)
    return x


def add_arguments(p) -> None:
    p.add_argument("photo", nargs="?", help="left out: a drawn sample with a known answer")
    p.add_argument("--accept", help="condition for a good object, e.g. \"area > 900 and circularity > 0.85\"")
    p.add_argument("--set", action="append", type=_value, default=[], metavar="NAME=VALUE", help="override a setting: %s" % ", ".join(NAMES))
    p.add_argument("--one", type=_box_arg, metavar="X,Y,W,H", help="a rectangle around one single object, when all are of one kind")
    p.add_argument("--frame", type=_frame_arg, metavar="X,Y,W,H", help="good = at least half of it lies in this rectangle, or in the white of this mask file")
    p.add_argument("--spacing", type=float, help="size of a pixel, for sizes in --unit")
    p.add_argument("--unit", default="mm")
    p.add_argument("--out", default="count_out", help="folder for the report (default: count_out)")
    p.add_argument("--show", action="store_true", help="also open the picture and its table in a window")
    p.add_argument("--lang", choices=("ja", "en"), default="ja")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="fullseye count", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_arguments(p)
    return command(p.parse_args(argv))


def command(a) -> int:
    """What ``fullseye count`` does with its arguments."""
    try:
        source = a.photo
        if source is None:
            Path(a.out).mkdir(parents=True, exist_ok=True)
            source = str(Path(a.out) / "sample.png")
            fs.imgio.save(source, sample()[0])
        r = run(source, a.accept, None, a.show, a.spacing, a.unit, a.lang, a.frame, a.one, **dict(a.set))
    except (ValueError, OSError) as e:
        print("count: %s" % e, file=sys.stderr)
        return 2
    k = a.lang != "ja"
    print(("数 %d(%s)", "count %d (%s)")[k] % (r["count"], ("、", ", ")[k].join("%s %d" % (WORDS[w][k], r[w]) for w in WORDS if r[w] or w in ("good", "bad"))))
    for w in r["warnings"]:
        print(("注意: ", "note: ")[k] + w["en" if k else "ja"])
    for d in r["decided"]:
        print("  %s = %s  (%s)" % (d["name"], d["value"], d["en" if k else "ja"]))
    sys.stdout.flush()                                               # the answer stands on the screen, whatever happens to the files
    try:
        files = write(r, Path(a.out), a.lang)
    except OSError as e:
        print(("count: 報告書は書けませんでした。数は上のとおりです。%s", "count: the report was not written, the count above holds. %s")[k] % e, file=sys.stderr)
        return 2
    print(("報告書: ", "report: ")[k] + files["html"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
