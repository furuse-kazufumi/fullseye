# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""shapedraw — 形の表(shapetable)だけから図を描く: 画像・文字・寸法つきの注記・図面。 / Draw from a shape table alone.

:func:`shapefeat.detect_shapes` の返す表には、線分の両端・円弧の中心と半径と始終の角度まで入っている。ここは
その表を読んで描く側で、**元の画像を見ない**(注記だけは下絵として受け取る)。表を手で直しても、別の道具や
LLM が書いた表でも、同じ規則で描く。

内容 / Contents:
  `shapes_image`            表 → 画像(塗り、または線画)。認識が合っているかを元の画像と引き算で確かめられる
  `shapes_text`             表 → 短い文字(1 行 1 形)。小さな LLM に渡す形
  `annotate_shapes_layout`  表 → 注記の配置(文字の枠・引き出し線・寸法線の座標)
  `annotate_shapes`         画像 + 表 → 名前と寸法を、互いに重ならない位置に描いた画像
  `shapes_drawing`          表 → 図面(:mod:`optdraw` の図の dict)。``drawing_svg`` / ``drawing_dxf`` で書き出す

表の最小の行 / the least a row needs(ほかの欄は無くてもよい):
  ``{"type": "circle", "cx", "cy", "r"}``、ellipse は ``cx cy ra rb angle_deg``、rectangle・slot は
  ``cx cy l1 l2 angle_deg``(半分の長さ)、rounded_rectangle は ``corner_r`` も、polygon は ``vertices``、
  line は ``p0 p1``、arc は ``cx cy r start_deg end_deg clockwise``、profile(閉)と path(開)は ``segments``。
"""
from __future__ import annotations

import math

import numpy as np

import shapefeat as SF
from backend_safe import require_int_param, require_positive_finite

__all__ = ["shapes_image", "shapes_text", "annotate_shapes_layout", "annotate_shapes", "shapes_drawing"]

_NEED = SF.NEED
_MAX_SIDE = 20000
#: 描く画像の画素の数の上限(灰色の float64 で 320 MB、色で 960 MB)。表だけから作るので、呼ぶ側の表で大きさが決まる
_MAX_PIXELS = 40_000_000
#: 配置(annotate_shapes_layout)の台帳の画素の上限。台帳は 1 画素 5 バイト(線の印と int32 の積分画像)なので、
#: 絵を作る上限より広い(SHAPE-03: 4096 × 16384 のラインスキャンの配置を断っていた)。
_MAX_LAYOUT_PIXELS = 100_000_000
#: 表の行の数・1 行の点と区間の数・座標と寸法の大きさの上限(表 1 つで何十 GB を要求できないように)
_MAX_ROWS = 10_000
_MAX_POINTS = 100_000
_MAX_COORD = 4.0 * _MAX_SIDE


# --------------------------------------------------------------------------- #
# 表を読む / reading a table
# --------------------------------------------------------------------------- #
def _numbers(v, what, op, n=None):
    a = np.asarray(v, dtype=object)
    try:
        a = a.astype(np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError("%s: %s must be numbers, got %r" % (op, what, v)) from exc
    if (n is not None and a.shape != (n,)) or not np.all(np.isfinite(a)):
        raise ValueError("%s: %s must be %sfinite numbers, got %r" % (op, what, "" if n is None else "%d " % n, v))
    return a


def _rows(table, op):
    """表の行を確かめ、足りない id・中心・寸法を補った写しを返す(表は変えない)。"""
    SF._check_table(table, op, need_id=False)
    if len(table["shapes"]) > _MAX_ROWS:
        raise ValueError("%s: the table has %d rows; at most %d" % (op, len(table["shapes"]), _MAX_ROWS))
    out, used, count = [], {s.get("id") for s in table["shapes"] if isinstance(s, dict)}, {}
    for k, s in enumerate(table["shapes"]):
        t = s.get("type") if isinstance(s, dict) else None
        if t not in _NEED:
            raise ValueError("%s: row %d has unknown type %r (known: %s)" % (op, k, t, ", ".join(sorted(_NEED))))
        name = "row %d (%s)" % (k, s.get("id", t))
        miss = [f for f in _NEED[t] if f not in s]
        if miss:
            raise ValueError("%s: %s lacks %s" % (op, name, ", ".join(miss)))
        s = dict(s)
        for f in ("cx", "cy", "r", "ra", "rb", "l1", "l2", "corner_r", "angle_deg", "start_deg", "end_deg"):
            if f in s and s[f] is not None:
                _numbers([s[f]], "%s.%s" % (name, f), op, 1)
        for f in ("r", "ra", "rb", "l1", "l2"):
            if f in _NEED[t] and not s[f] > 0:
                raise ValueError("%s: %s.%s must be positive, got %r" % (op, name, f, s[f]))
        if t == "rounded_rectangle" and not 0 <= s["corner_r"] <= min(s["l1"], s["l2"]) + 1e-9:
            raise ValueError("%s: %s.corner_r must be within 0 .. min(l1, l2), got %r" % (op, name, s["corner_r"]))
        if t == "slot" and s["l1"] < s["l2"]:
            raise ValueError("%s: %s needs l1 >= l2 (l2 is the radius of the ends)" % (op, name))
        if t == "polygon" and (len(s["vertices"]) < 3 or _numbers(s["vertices"], name + ".vertices", op).shape[1:] != (2,)):
            raise ValueError("%s: %s.vertices must be at least 3 (x, y) points" % (op, name))
        if t == "line":
            for f in ("p0", "p1"):
                _numbers(s[f], "%s.%s" % (name, f), op, 2)
        if t == "arc":
            _check_seg(dict(s, type="arc"), name, op)
        if t in ("profile", "path"):
            if not isinstance(s["segments"], list) or not s["segments"]:
                raise ValueError("%s: %s.segments must be a non-empty list" % (op, name))
            for i, g in enumerate(s["segments"]):
                _check_seg(g, "%s.segments[%d]" % (name, i), op)
        try:
            _check_extent(s, name, op)
        except (TypeError, IndexError, AttributeError) as e:
            raise ValueError("%s: %s has a value that is not a number or a point (%s)" % (op, name, e)) from None
        if not s.get("id"):
            p = SF.PREFIX[t]
            while True:
                count[p] = count.get(p, 0) + 1
                s["id"] = "%s%d" % (p, count[p])
                if s["id"] not in used:
                    break
            used.add(s["id"])
        s = SF._fresh_geometry(s)                          # 手で直した行の中心・弧の両端も、今の形の値から
        B = SF._boundary(s, 1.0)
        if s.get("cx") is None or s.get("cy") is None:
            c = SF._centroid(B[:-1])[0] if t in SF.CLOSED else 0.5 * (B.min(0) + B.max(0))
            s["cx"], s["cy"] = float(c[0]), float(c[1])
        s["_B"] = B
        out.append(s)
    ids = [s["id"] for s in out]
    if len(set(ids)) != len(ids):
        raise ValueError("%s: the ids of the table are not unique" % op)
    return out


def _check_extent(s, name, op):
    """座標・寸法・点の数が上限の中か(線の点は 1 px ごとに作るので、半径 1e9 の円で何十 GB になった)。"""
    vals, npts = [], 0
    for f in ("cx", "cy", "r", "ra", "rb", "l1", "l2"):
        if s.get(f) is not None:
            vals.append(float(s[f]))
    for f in ("p0", "p1"):
        if s.get(f) is not None:
            vals += [float(v) for v in s[f]]
    if s.get("vertices") is not None:
        npts += len(s["vertices"])
        vals += [float(v) for p in s["vertices"] for v in p]
    segs = s.get("segments") if isinstance(s.get("segments"), list) else []
    if len(segs) > _MAX_POINTS:
        raise ValueError("%s: %s has %d segments; at most %d" % (op, name, len(segs), _MAX_POINTS))
    for g in segs:
        for f in ("cx", "cy", "r"):
            if g.get(f) is not None:
                vals.append(float(g[f]))
        for f in ("p0", "p1"):
            if g.get(f) is not None:
                vals += [float(v) for v in g[f]]
        if g.get("points") is not None:
            npts += len(g["points"])
            vals += [float(v) for p in g["points"] for v in p]
    if npts > _MAX_POINTS:
        raise ValueError("%s: %s has %d points; at most %d" % (op, name, npts, _MAX_POINTS))
    if vals and max(abs(v) for v in vals) > _MAX_COORD:
        raise ValueError("%s: %s has a coordinate or size beyond %g px" % (op, name, _MAX_COORD))


def _check_seg(g, name, op):
    t = g.get("type") if isinstance(g, dict) else None
    if t == "polyline":
        P = _numbers(g.get("points"), name + ".points", op)
        if P.ndim != 2 or P.shape[1] != 2 or len(P) < 2:
            raise ValueError("%s: %s.points must be at least 2 (x, y) points" % (op, name))
    elif t == "line":
        for f in ("p0", "p1"):
            _numbers(g.get(f), "%s.%s" % (name, f), op, 2)
    elif t == "arc":
        _numbers([g.get("cx"), g.get("cy"), g.get("r")], name + " cx, cy, r", op, 3)
        if not g["r"] > 0:
            raise ValueError("%s: %s.r must be positive, got %r" % (op, name, g["r"]))
        for p, d in (("p0", "start_deg"), ("p1", "end_deg")):
            if g.get(p) is None and g.get(d) is None:
                raise ValueError("%s: %s needs %s or %s" % (op, name, p, d))
            _numbers(g[p] if g.get(p) is not None else [g[d]], "%s end" % name, op)
    else:
        raise ValueError("%s: %s has unknown segment type %r (line / arc / polyline)" % (op, name, t))


def _canvas(table, rows, op, max_pixels=_MAX_PIXELS):
    """絵・台帳の大きさ (H, W)。*max_pixels* は画素の数の上限(``None`` は絵も台帳も作らない op: 辺の上限だけ)。"""
    cap = float("inf") if max_pixels is None else max_pixels
    s = table.get("image_shape")
    if s is None:
        if not rows:
            raise ValueError("%s: an empty table without image_shape has no size" % op)
        hi = np.max([r["_B"].max(0) for r in rows], 0)
        H, W = int(math.ceil(hi[1])) + 11, int(math.ceil(hi[0])) + 11
        if H > _MAX_SIDE or W > _MAX_SIDE or H * W > cap:
            raise ValueError("%s: the shapes reach %d x %d px; without image_shape the picture may be at most %d px "
                             "on a side%s" % (op, W, H, _MAX_SIDE,
                                              "" if max_pixels is None else " and %d pixels" % max_pixels))
        return max(H, 1), max(W, 1)
    s = _numbers(s, "image_shape", op, 2)
    if np.any(s < 1) or np.any(s > _MAX_SIDE) or np.any(s != np.floor(s)) or float(s[0]) * float(s[1]) > cap:
        raise ValueError("%s: image_shape must be two integers within 1 .. %d%s, got %r"
                         % (op, _MAX_SIDE, "" if max_pixels is None else ", at most %d pixels" % max_pixels,
                            table.get("image_shape")))
    return int(s[0]), int(s[1])


def _of(rows, table):
    """関係のうち、今の行でも成り立つ物(値は今の行から)。成り立たない関係は使わない
    (:func:`shapefeat.shapes_relations` で付け直す)。寸法の単位を直す前・余白をずらす前の *rows* と *table* を渡す。"""
    upp = float(table.get("units_per_pixel") or 1.0)
    tol = float(table.get("relation_tol_px") or 0.5)
    stale = set()
    for s in rows:
        old = s.get("size") or {}
        g = SF._geometry_size(s, upp)
        for k, v in g.items():
            if isinstance(old.get(k), (int, float)) and abs(float(old[k]) - v) > 1e-3 * upp + 1e-12:
                stale.add(s["id"])
        if s.get("type") == "polygon" and s.get("regular") and "extent_x" in g and "side" not in g:
            stale.add(s["id"])                     # 頂点を直して正多角形でなくなった行(R121_SHAPE-04)
    by = {s["id"]: s for s in rows if s["id"] not in stale}
    out = []
    for r in table.get("relations") or []:
        if isinstance(r, dict) and all(str(m).split(".")[0] in by for m in r.get("members", [])):
            r = _holds(r, by, rows, upp, tol)
            if r is not None:
                out.append(r)
    return out


def _holds(r, by, rows, upp, tol):
    """関係 *r* が今の行で成り立てば、値を今の行に合わせた *r*、成り立たなければ None。知らない型はそのまま返す。

    寸法を変えずに動かした形・回した形は ``size`` を比べても見つからないので、位置と向きをここで確かめる。"""
    t, ids, slack = r.get("type"), [str(m) for m in r.get("members", [])], 2e-3

    def new(**now):
        """今の値。1e-3 px(角度は 1e-3 度)より近い値は、表の値のまま。"""
        out = dict(r)
        for k, (v, unit) in now.items():
            if not isinstance(r.get(k), (int, float)) or abs(float(r[k]) - v) > 1e-3 * unit:
                out[k] = SF._fu(v, upp) if unit != 1.0 else SF._f(v)
        return out
    if t == "equal_size":
        m = [by[i] for i in ids]
        if not m or len({s["type"] for s in m}) > 1:
            return None
        g = [SF._geometry_size(s, upp) for s in m]
        keys = SF._MAIN.get(m[0]["type"]) or [k for k in g[0] if all(k in q for q in g)]
        if any(np.ptp([q[k] for q in g]) > (tol + slack) * upp for k in keys):
            return None
        out = dict(r)
        for name, f in (("value", np.mean), ("spread", np.ptp)):
            if isinstance(r.get(name), dict):
                now = {k: float(f([q[k] for q in g])) for k in keys}
                out[name] = {k: SF._fu(now[k], upp) if k in now and not (isinstance(v, (int, float)) and abs(
                    float(v) - now[k]) <= 1e-3 * upp) else v for k, v in r[name].items()}
        return out
    if t in ("concentric", "same_center", "equal_spacing", "grid", "circular_pattern"):
        P = np.array([[by[i]["cx"], by[i]["cy"]] for i in ids], float).reshape(-1, 2)
        if len(P) < 2:
            return None
        if t in ("concentric", "same_center"):
            c = P.mean(0)
            if np.max(np.hypot(*(P - c).T)) > tol + slack:
                return None
            return new(cx=(c[0], 1.0), cy=(c[1], 1.0))
        if t == "equal_spacing":
            v = (P[-1] - P[0]) / (len(P) - 1)
            if np.max(np.hypot(*(P - P[0] - np.outer(np.arange(len(P)), v)).T)) > 2 * tol + slack or not np.any(v):
                return None
            return new(pitch=(float(np.hypot(*v)) * upp, upp),
                       angle_deg=(SF._fold(math.degrees(math.atan2(v[1], v[0]))), 1.0))
        if t == "grid":
            g = SF._grid(P, tol + slack)
            if g is None or sorted((g["nx"], g["ny"])) != sorted((r.get("nx"), r.get("ny"))):
                return None
            out = new(pitch_x=(g["pitch_x"] * upp, upp), pitch_y=(g["pitch_y"] * upp, upp),
                      angle_deg=(g["angle_deg"], 1.0))
            return dict(out, nx=g["nx"], ny=g["ny"], members=[r["members"][k] for k in g["order"]])
        c = np.array([float(r["cx"]), float(r["cy"])])
        hub = any(math.hypot(s["cx"] - c[0], s["cy"] - c[1]) <= slack for s in rows)   # 円周の中心にほかの形がある
        k = (SF._ring(P, c, tol + slack) if hub else None) or SF._ring(P, None, tol + slack)
        if k is None:
            return None
        return new(cx=(k["cx"], 1.0), cy=(k["cy"], 1.0), pitch_diameter=(2 * k["R"] * upp, upp))
    if t in ("parallel", "perpendicular"):
        d = []
        for i in ids:
            a, _, n = i.partition(".")
            s = by[a]
            if "l1" in s and not n:
                d.append((float(s.get("angle_deg") or 0.0), 2 * s["l1"], s["type"] != "slot" and s["l1"] - s["l2"] < 1.0))
                continue
            seg = SF._shape_segments(s)
            k = int(n) - 1 if n.isdigit() else 0
            if not 0 <= k < len(seg) or seg[k]["type"] != "line":
                return None
            e = np.subtract(seg[k]["p1"], seg[k]["p0"])
            d.append((math.degrees(math.atan2(e[1], e[0])), float(np.hypot(*e)), False))
        if len(d) < 2:
            return None
        a0, L0, sq0 = max(d, key=lambda q: q[1])
        quarter, worst = 90.0 if t == "perpendicular" else 0.0, 0.0
        for a, L, sq in d if t == "parallel" else [min(d, key=lambda q: q[1])]:
            e = abs(SF._ang_diff(a, a0) - quarter)
            e = min(e, abs(SF._ang_diff(a + 90.0, a0) - quarter)) if sq or sq0 else e
            if e > min(2.0, math.degrees(2.0 * tol / max(min(L, L0), 1e-9))) + 0.01:
                return None
            worst = max(worst, e)
        if t == "perpendicular" or "angle_deg" not in r:
            return r
        near = min(SF._ang_diff(a0 + q, float(r["angle_deg"])) for q in ((0.0, 90.0) if sq0 else (0.0,)))
        return r if near <= worst + 1e-3 else dict(r, angle_deg=SF._f(a0))
    if t == "mirror_symmetry" and isinstance(r.get("axes"), list):
        m = [by[i] for i in ids if by[i]["type"] in SF.CLOSED]
        axes = SF._mirror(m, [SF._boundary(s) for s in m], tol + slack)
        if not axes:
            return None
        same = all(any(SF._ang_diff(a["angle_deg"], b["angle_deg"]) < 0.01 and math.hypot(
            a["cx"] - b["cx"], a["cy"] - b["cy"]) < 2 * slack for b in axes) for a in r["axes"])
        return r if same else dict(r, n_axes=len(axes), axes=axes[:4])
    return r


# --------------------------------------------------------------------------- #
# 1. 画像 / image
# --------------------------------------------------------------------------- #
def _cover(P, H, W):
    """閉じた折れ線の内側の、画素ごとの面積の割合(厳密。画素 i は [i − 0.5, i + 0.5))。

    各辺を画素の境で切り、画素の中の台形の面積を符号つきで足す。自分と交わる折れ線では、回った数の平均の絶対値を
    1 で止めた値。"""
    acc = np.zeros((H, W + 2))
    P = np.asarray(P, float) + 0.5
    a, d = P[:-1], np.diff(P, axis=0)
    keep = (d[:, 1] != 0) & (np.maximum(P[:-1, 1], P[1:, 1]) > 0) & (np.minimum(P[:-1, 1], P[1:, 1]) < H)
    a, d = a[keep], d[keep]
    first, count = [], []
    for ax, n in ((0, W), (1, H)):                                     # 辺がまたぐ画素の境(画像の中だけ)
        lo, hi = np.minimum(a[:, ax], a[:, ax] + d[:, ax]), np.maximum(a[:, ax], a[:, ax] + d[:, ax])
        lo, hi = np.clip(np.floor(lo) + 1, 0, n + 1), np.clip(np.ceil(hi) - 1, -1, n)
        first.append(lo.astype(np.int64))
        count.append(np.maximum(hi - lo + 1, 0).astype(np.int64))
    cost = np.cumsum(count[0] + count[1] + 2)
    i = 0
    while i < len(a):                                                  # 切った辺 200 万本ずつ
        j = max(i + 1, int(np.searchsorted(cost, (cost[i - 1] if i else 0) + 2_000_000, "right")))
        m = np.arange(j - i)
        edge, at = [m, m], [np.zeros(j - i), np.ones(j - i)]
        for ax in (0, 1):
            c = count[ax][i:j]
            e = np.repeat(m, c)
            line = first[ax][i:j][e] + np.arange(len(e)) - np.repeat(np.cumsum(c) - c, c)
            edge.append(e)
            at.append(np.clip((line - a[i:j][e, ax]) / d[i:j][e, ax], 0.0, 1.0) if len(e) else np.zeros(0))
        e, s = np.concatenate(edge), np.concatenate(at)
        o = np.lexsort((s, e))
        e, s = e[o], s[o]
        go = np.flatnonzero((e[1:] == e[:-1]) & (s[1:] > s[:-1]))
        e, s0, s1 = e[go], s[go], s[go + 1]
        mid = 0.5 * (s0 + s1)
        x, y = a[i:j][e, 0] + mid * d[i:j][e, 0], a[i:j][e, 1] + mid * d[i:j][e, 1]
        ok = (y > 0) & (y < H)
        x, row, h = np.clip(x[ok], 0.0, float(W)), y[ok].astype(np.int64), ((s1 - s0) * d[i:j][e, 1])[ok]
        col = np.minimum(x.astype(np.int64), W)
        f = x - col
        np.add.at(acc, (row, col), h * (1.0 - f))
        np.add.at(acc, (row, col + 1), h * f)
        i = j
    c = np.abs(np.cumsum(acc, 1)[:, :W])
    c[c < 1e-11] = 0.0                                                 # 足し合わせの丸め屑
    c[c > 1.0 - 1e-11] = 1.0
    return c


def _fine(s):
    """塗りつぶす形の折れ線。円弧から弦までのずれが 1e-3 px 以下(1 px の弦では、半径 4 の円の面積が 1 % 小さい)。"""
    r = [s["r"]] if s["type"] == "circle" else [s["rb"] ** 2 / s["ra"]] if s["type"] == "ellipse" else \
        [g["r"] for g in SF._shape_segments(s) if g["type"] == "arc"]
    return SF._boundary(s, min(1.0, max(0.05, math.sqrt(8e-3 * min(r))))) if r else s["_B"]


def _all_inside(P, B, slack=0.05):
    """輪郭 *B* の全体が閉じた折れ線 *P* の中か。*P* の線から *slack* px 以内の点は中とみなす(内側で接する穴)。"""
    if np.any(B.min(0) < P.min(0) - slack) or np.any(B.max(0) > P.max(0) + slack):
        return False
    L = np.append(0.0, np.cumsum(np.hypot(*np.diff(B, axis=0).T)))
    k = np.linspace(0.0, L[-1], int(min(L[-1], 20000)) + 2)           # 多角形の行の点は頂点だけなので 1 px ごとに
    Q = np.column_stack([np.interp(k, L, B[:, 0]), np.interp(k, L, B[:, 1])])
    a, b = P[:-1], P[1:]
    for i in range(0, len(Q), 128):
        q = Q[i:i + 128]
        x, y = q[:, :1], q[:, 1:]
        with np.errstate(divide="ignore", invalid="ignore"):
            cut = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
        out = np.count_nonzero(((a[:, 1] > y) != (b[:, 1] > y)) & (x < cut), 1) % 2 == 0
        if np.any(out) and np.max(SF._dist_to_path(q[out], a, b)) > slack:
            return False
    return True


def _reach(s, dirs):
    """形の、向き *dirs*(単位ベクトルの列)ごとにいちばん遠い点 [px](円・楕円・円弧は式で)。"""
    out = []
    for d in dirs:
        if s["type"] == "circle":
            out.append([s["cx"] + s["r"] * d[0], s["cy"] + s["r"] * d[1]])
        elif s["type"] == "ellipse":
            e, f = _axes_of(s)
            u, v = s["ra"] * float(e @ d), s["rb"] * float(f @ d)
            n = max(math.hypot(u, v), 1e-300)
            out.append((np.array([s["cx"], s["cy"]]) + s["ra"] * u / n * e + s["rb"] * v / n * f).tolist())
        else:
            p = []
            for g in SF._shape_segments(s):
                p += [list(q) for q in (g["points"] if g["type"] == "polyline" else ())]
                if g["type"] != "polyline":
                    g = SF._full_arc(g) if g["type"] == "arc" else g
                    p += [list(g["p0"]), list(g["p1"])]
                if g["type"] == "arc":
                    turn = math.degrees(math.atan2(d[1], d[0])) - g["start_deg"]
                    if (turn if g.get("clockwise", True) else -turn) % 360.0 <= SF._sweep(g):
                        p.append([g["cx"] + g["r"] * d[0], g["cy"] + g["r"] * d[1]])
            out.append(max(p, key=lambda q: q[0] * d[0] + q[1] * d[1]))
    return np.array(out, float)


def _stroke(H, W, paths, width):
    """折れ線の列を太さ *width* で描いた被覆率。"""
    m = np.zeros((H, W))
    r = 0.5 * width + 0.5
    for P in paths:
        for a, b in zip(P[:-1], P[1:]):
            xa, xb = int(max(0, math.floor(min(a[0], b[0]) - r))), int(min(W - 1, math.ceil(max(a[0], b[0]) + r)))
            ya, yb = int(max(0, math.floor(min(a[1], b[1]) - r))), int(min(H - 1, math.ceil(max(a[1], b[1]) + r)))
            if xa > xb or ya > yb:
                continue
            X, Y = np.arange(xa, xb + 1)[None, :] - a[0], np.arange(ya, yb + 1)[:, None] - a[1]
            d = np.asarray(b, float) - a
            t = np.clip((X * d[0] + Y * d[1]) / max(float(d @ d), 1e-12), 0.0, 1.0)
            v = np.clip(r - np.hypot(X - t * d[0], Y - t * d[1]), 0.0, 1.0)
            w = m[ya:yb + 1, xa:xb + 1]
            np.maximum(w, v, out=w)
    return m


def _dashes(P, on, off):
    """折れ線を破線の断片に切る。"""
    L = np.append(0.0, np.cumsum(np.hypot(*np.diff(P, axis=0).T)))
    out = []
    s = 0.0
    while s < L[-1]:
        t = np.append(np.append(s, L[(L > s) & (L < s + on)]), min(s + on, L[-1]))
        out.append(np.column_stack([np.interp(t, L, P[:, 0]), np.interp(t, L, P[:, 1])]))
        next_s = s + (on + off)
        # 停滞を拒否する / Refuse a dash period that cannot advance.
        if next_s <= s:
            raise ValueError("dash pattern cannot advance along the path")
        s = next_s
    return out


def _border_region(B, H, W, right):
    """両端が画像の縁に着く線の片側(進む向きの右手 or 左手)を、縁に沿って閉じた折れ線にする。着かなければ None。"""
    P = B if right else B[::-1]
    x1, y1 = W - 0.5, H - 0.5
    per = 2.0 * (W + H)

    def hit(p):                                                       # 縁までの足と、左上から時計回りの道のり
        d = [p[1] + 0.5, x1 - p[0], y1 - p[1], p[0] + 0.5]
        k = int(np.argmin(d))
        if d[k] > 12.0:
            return None
        q = [(p[0], -0.5), (x1, p[1]), (p[0], y1), (-0.5, p[1])][k]
        s = [q[0] + 0.5, W + q[1] + 0.5, W + H + (x1 - q[0]), 2 * W + H + (y1 - q[1])][k]
        return q, s
    a, b = hit(P[0]), hit(P[-1])
    if a is None or b is None:
        return None
    corners = [(W, (x1, -0.5)), (W + H, (x1, y1)), (2 * W + H, (-0.5, y1)), (per, (-0.5, -0.5))]
    walk = [c for off in (0.0, per) for s, c in corners if b[1] < s + off < (a[1] if a[1] > b[1] else a[1] + per)]
    return np.array([list(p) for p in P] + [b[0]] + walk + [a[0], P[0]], float)


def shapes_image(table, style="fill", line_width=1.5):
    """形の表から図を画像(image2d)に描き直す。元の画像は要らない。

    Redraw the picture from a shape table alone. ``style="fill"`` は、表の ``fill``(中の明るさ)と
    ``background`` で大きい形から順に塗る —— 元の画像との差が、そのまま認識のずれと見落としになる。
    ``style="outline"`` は白地(1.0)に黒(0.0)の線画。

    Parameters
    ----------
    table : :func:`shapefeat.detect_shapes` の表、または同じ欄を持つ dict(最小の行はモジュールの説明)。
    style : ``"fill"`` か ``"outline"``。
    line_width : 線の太さ [px](outline の全部と、fill で塗れない開いた線)。

    Returns
    -------
    (H, W) か、``fill`` が 3 つ組なら (H, W, 3) の float。明るさは元の画像の単位のまま。画素の縁は面積の割合で
    塗る(ぼけは足さない)。``image_shape`` が無ければ、形が入る大きさ + 10 画素。

    線で描いた形と線(``stroke`` のある行、:func:`shapefeat.detect_shapes` の ``line_drawing``)は、中を ``fill`` で
    塗ってから ``stroke`` の明るさで *line_width* の線を描く。
    開いた線は面にならない。両端が画像の縁に着く線(画面からはみ出した部品)は縁で閉じて、``right`` / ``left``
    (進む向きの右手・左手の明るさ)のうち今の下地と違う方を塗る。それ以外の開いた線は細い線で描く。
    ``fill`` の無い行は、外側から数えて奇数番目を ``1``、偶数番目を ``0`` で塗る。数えるのは、その形の輪郭全体を
    囲む形だけ(一部が重なる形は数えない)。

    Raises: ValueError(表でない、行の欄が足りない・有限でない、style が違う、上限を超える: 1 辺 20000 px・
    4000 万画素、行 1 万、1 行の点・区間 10 万、座標と寸法 80000 px)。
    """
    op = "shapes_image"
    if style not in ("fill", "outline"):
        raise ValueError("%s: style must be 'fill' or 'outline', got %r" % (op, style))
    lw = require_positive_finite(line_width, "line_width", op)
    rows = _rows(table, op)
    H, W = _canvas(table, rows, op)
    if style == "outline":
        return 1.0 - _stroke(H, W, [s["_B"] for s in rows], lw)
    bg = table.get("background")
    vals = [v for s in rows for v in (s.get("fill"), s.get("right"), s.get("left"), s.get("stroke")) if v is not None]
    color = any(np.ndim(v) for v in vals + [bg])
    out = np.zeros((H, W, 3) if color else (H, W))
    out[...] = 0.0 if bg is None else _numbers(bg, "background", op)

    def paint(cov, v):
        v = _numbers(v, "fill", op)
        c = cov[..., None] if color else cov
        out[...] = out * (1.0 - c) + c * v

    left = []
    for s in sorted([s for s in rows if s["type"] not in SF.CLOSED], key=lambda s: -float(np.sum(np.hypot(*np.diff(s["_B"], axis=0).T)))):
        if s.get("stroke") is not None:                   # 線で描いた線(線の明るさで描く)
            left.append(s)
            continue
        B = s["_B"]
        if len(B) == 2:
            B = np.array([B[0], 0.5 * (B[0] + B[1]), B[1]])
        k = len(B) // 2
        t = B[min(k + 1, len(B) - 1)] - B[max(k - 1, 0)]
        n = np.array([-t[1], t[0]]) / max(float(np.hypot(*t)), 1e-9)
        todo = []
        for name, sg in (("right", 1.0), ("left", -1.0)):
            q = np.rint(B[k] + 3.0 * sg * n).astype(int)
            here = out[int(np.clip(q[1], 0, H - 1)), int(np.clip(q[0], 0, W - 1))]
            region = None if s.get(name) is None else _border_region(B, H, W, sg > 0)
            if region is not None:
                todo.append((float(np.max(np.abs(np.asarray(s[name], float) - here))), name, region))
        if todo:
            d, name, region = max(todo, key=lambda t: t[0])
            if d > 0:
                paint(_cover(region, H, W), s[name])
        else:
            left.append(s)
    depth = {}
    for s in sorted([s for s in rows if s["type"] in SF.CLOSED], key=lambda s: -abs(SF._centroid(s["_B"][:-1])[1])):
        fill = s.get("fill")
        if fill is None:
            depth[s["id"]] = sum(_all_inside(t["_B"], s["_B"]) for t in rows
                                 if t["id"] in depth and t is not s)
            fill = 1.0 if depth[s["id"]] % 2 == 0 else 0.0
        paint(_cover(_fine(s), H, W), fill)
        if s.get("stroke") is not None:                   # 線で描いた形: 中を塗ってから線を描く
            paint(_stroke(H, W, [s["_B"]], lw), s["stroke"])
        depth.setdefault(s["id"], 0)
    for s in left:
        if s.get("stroke") is not None:
            paint(_stroke(H, W, [s["_B"]], lw), s["stroke"])
            continue
        v = [s[k] for k in ("right", "left") if s.get(k) is not None]
        paint(_stroke(H, W, [s["_B"]], lw), np.mean(np.array(v, float), 0) if v else 1.0)
    return out


# --------------------------------------------------------------------------- #
# 2. 文字 / text
# --------------------------------------------------------------------------- #
def _digits(table, digits, op):
    """寸法の小数の桁。None なら 1 画素の 1/10 が見える桁。"""
    if digits is None:
        u = float(table.get("units_per_pixel") or 1.0)
        return int(min(6, max(0, round(-math.log10(0.1 * u)))))
    return require_int_param(digits, "digits", op, minimum=0)


def _size(s, table, name):
    """寸法。形の値(``r``・``l1`` …)から出せる物はそこから(手で直した行の古い ``size`` を使わない)、
    出せない物は表の ``size``、無ければ線の点から。"""
    g = SF._geometry_size(s, float(table.get("units_per_pixel") or 1.0))
    if name in g:
        return float(g[name])
    v = (s.get("size") or {}).get(name)
    if v is not None:
        return float(v)
    u = float(table.get("units_per_pixel") or 1.0)
    B = s["_B"]
    f = {"diameter": lambda: 2 * s["r"], "radius": lambda: s["r"], "major": lambda: 2 * s["ra"],
         "minor": lambda: 2 * s["rb"], "length": lambda: 2 * s["l1"] if "l1" in s else float(np.hypot(*(B[-1] - B[0]))),
         "width": lambda: 2 * s["l2"], "corner_radius": lambda: s["corner_r"],
         "extent_x": lambda: float(np.ptp(B[:, 0])), "extent_y": lambda: float(np.ptp(B[:, 1])),
         "center_distance": lambda: 2 * (s["l1"] - s["l2"])}
    return f[name]() * u if name in f else None


def shapes_text(table, digits=2):
    """形の表を短い文字(text)にする —— 1 行に 1 つの形、最後に関係。小さな LLM に渡すための形。

    One line per shape, then the relations; the coordinates needed to redraw the figure are all kept. 位置は
    画素、``size`` 相当の寸法は表の単位で、先頭の行に座標の約束と縮尺を書く。確かさや残差は、``low`` の行の
    理由だけを ``?`` の後に残し、ほかは省く。

    書き方 / grammar::

        C1 circle c=110.35,72.99 r=15.00 in=R1 fill=0.15
        R1 rounded_rectangle c=300.00,200.00 half=250.00,150.00 angle=5.00 corner=12.00 fill=0.8
        R2 rectangle c=139.50,99.50 half=99.50,59.50 angle=0.00 fill=1 stroke=0
        P1 polygon 200.00,100.00 260.00,100.00 230.00,150.00
        F1 profile M 100.00,34.17 L 100.00,125.83 A r=50.00 c=80.00,80.00 cw 100.00,34.17 Z
        = grid C1 C2 C3 C4 nx=2 ny=2 pitch_x=400.00 pitch_y=220.00

    ``stroke`` は線で描いた形・線の線の明るさ(位置と寸法は線の中心)。``M`` は始点、``L`` は直線の終点、``A`` は円弧(半径・中心・cw = 画面で時計回り / ccw・終点)、``P`` は折れ線の
    点、``Z`` は閉じる。*digits* は小数の桁(明るさは有効 3 桁)。

    Raises: ValueError(表でない、行の欄が足りない、digits が負)。
    """
    op = "shapes_text"
    nd = require_int_param(digits, "digits", op, minimum=0)
    rows = _rows(table, op)
    H, W = _canvas(table, rows, op, max_pixels=None)                  # 絵を作らないので画素の数の上限は無い

    def n(v):
        t = "%.*f" % (nd, float(v))
        return t[1:] if t.startswith("-") and float(t) == 0.0 else t

    def xy(p):
        return n(p[0]) + "," + n(p[1])

    def lev(v):
        return "/".join("%.3g" % x for x in np.atleast_1d(np.asarray(v, float)))
    u = table.get("units_per_pixel")
    unit = table.get("unit") or "px"
    out = ["image %dx%d px, origin = centre of the top-left pixel, x right, y down, angles clockwise in degrees"
           % (W, H),
           "coordinates in px; relations in %s%s" % (unit, "" if u is None else " (1 px = %.6g %s)" % (u, unit))]
    if table.get("background") is not None:
        out[1] += "; background %s" % lev(table["background"])
    for s in rows:
        t = s["type"]
        w = [s["id"], t]
        if t == "circle":
            w += ["c=" + xy((s["cx"], s["cy"])), "r=" + n(s["r"])]
        elif t == "ellipse":
            w += ["c=" + xy((s["cx"], s["cy"])), "half=%s,%s" % (n(s["ra"]), n(s["rb"])),
                  "angle=" + n(s.get("angle_deg", 0.0))]
        elif t in ("rectangle", "rounded_rectangle", "slot"):
            w += ["c=" + xy((s["cx"], s["cy"])), "half=%s,%s" % (n(s["l1"]), n(s["l2"])),
                  "angle=" + n(s.get("angle_deg", 0.0))]
            if t == "rounded_rectangle":
                w.append("corner=" + n(s["corner_r"]))
        elif t == "polygon":
            w += [xy(p) for p in s["vertices"]]
        else:
            seg = SF._shape_segments(s)
            for k, g in enumerate(seg):
                g = SF._full_arc(g) if g["type"] == "arc" else g
                if k == 0:
                    w.append("M " + xy(g["points"][0] if g["type"] == "polyline" else g["p0"]))
                if g["type"] == "line":
                    w.append("L " + xy(g["p1"]))
                elif g["type"] == "arc":
                    w.append("A r=%s c=%s %s %s" % (n(g["r"]), xy((g["cx"], g["cy"])),
                                                    "cw" if g.get("clockwise", True) else "ccw", xy(g["p1"])))
                else:
                    w.append("P " + " ".join(xy(p) for p in g["points"][1:]))
            if t == "profile":
                w.append("Z")
        if s.get("within"):
            w.append("in=" + str(s["within"]))
        for k in ("fill", "right", "left", "stroke"):
            if s.get(k) is not None:
                w.append("%s=%s" % (k, lev(s[k])))
        if s.get("reasons"):
            w.append("?" + ",".join(str(r) for r in s["reasons"]))
        out.append(" ".join(w))
    for r in _of(rows, table):
        w = ["=", str(r["type"])] + [str(m) for m in r["members"]]
        for k, v in r.items():
            if k in ("type", "members", "shape", "count", "spread", "max_dev_px", "max_dev_deg", "cx", "cy", "n_axes"):
                continue
            if isinstance(v, dict):
                w += ["%s=%s" % (a, n(b)) for a, b in v.items()]
            elif k == "axes":
                w += ["axis=%s@%s" % (n(a["angle_deg"]), xy((a["cx"], a["cy"]))) for a in v]
            elif isinstance(v, (int, float)) and not isinstance(v, bool):
                w.append("%s=%s" % (k, v if isinstance(v, int) else n(v)))
        out.append(" ".join(w))
    if table.get("missed"):
        out.append("! edges not in the list, boxes x0,y0,x1,y1: "
                   + " ".join(",".join("%.0f" % v for v in b) for b in table["missed"]))
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- #
# 3. 注記の配置 / where the annotations go
# --------------------------------------------------------------------------- #
def _fmt(v, nd):
    t = "%.*f" % (nd, v)
    return t[1:] if t.startswith("-") and float(t) == 0.0 else t


def _callout(s, table, nd, dia="Ø", times=1):
    """形 1 つの寸法の書き方(名前は付けない)。"""
    t = s["type"]

    def f(*names):
        return "x".join(_fmt(_size(s, table, k), nd) for k in names)
    if t == "circle":
        out = dia + f("diameter")
    elif t == "arc":
        out = "R" + f("radius")
    elif t == "ellipse":
        out = f("major", "minor")
    elif t in ("rectangle", "slot"):
        out = f("length", "width")
    elif t == "rounded_rectangle":
        out = f("length", "width") + " R" + f("corner_radius")
    elif t == "line":
        out = f("length")
    elif t == "polygon" and "across_flats" in SF._geometry_size(s, float(table.get("units_per_pixel") or 1.0)):
        # 今の頂点が正多角形で、辺の数が偶数の時だけ(R121_SHAPE-04: 手で直した表を直接描くと、正多角形でなくなった
        # 頂点の平均から出した対辺を書いていた)
        out = "%d sides, across flats %s" % (len(s["vertices"]), f("across_flats"))
    else:
        out = f("extent_x", "extent_y")
    return ("%dx " % times if times > 1 else "") + out


def _axes_of(s):
    a = math.radians(s.get("angle_deg", 0.0) or 0.0)
    return np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])


def _linear_dims(rows, rel, table):
    """寸法線にする長さの表: (名前, 端 p0, 端 p1, 値, 前置き)。外形の縦横と、並びのピッチ。"""
    by = {s["id"]: s for s in rows}
    u = float(table.get("units_per_pixel") or 1.0)
    out = []
    for s in rows:
        if s["type"] not in SF.CLOSED or s.get("within") or s["type"] in ("circle", "ellipse"):
            continue
        c = np.array([s["cx"], s["cy"]])
        if "l1" in s:
            e, f = _axes_of(s)
            out.append((s["id"] + ".length", c - s["l1"] * e + s["l2"] * f, c + s["l1"] * e + s["l2"] * f,
                        _size(s, table, "length"), "", s["l2"]))
            out.append((s["id"] + ".width", c + s["l1"] * e - s["l2"] * f, c + s["l1"] * e + s["l2"] * f,
                        _size(s, table, "width"), "", s["l1"]))
        else:
            lo, hi = s["_B"].min(0), s["_B"].max(0)
            out.append((s["id"] + ".extent_x", np.array([lo[0], hi[1]]), hi, _size(s, table, "extent_x"), "",
                        0.5 * (hi[1] - lo[1])))
            out.append((s["id"] + ".extent_y", np.array([hi[0], lo[1]]), hi, _size(s, table, "extent_y"), "",
                        0.5 * (hi[0] - lo[0])))
    for r in rel:
        m = [by[i] for i in r["members"] if i in by]
        P = [np.array([s["cx"], s["cy"]]) for s in m]
        if r["type"] == "grid" and len(m) == r["nx"] * r["ny"]:
            ends = [("x", P[0], P[r["nx"] - 1], r["nx"] - 1), ("y", P[0], P[-r["nx"]], r["ny"] - 1)]
        elif r["type"] == "equal_spacing" and len(m) == r["count"]:
            ends = [("", P[0], P[-1], r["count"] - 1)]
        else:
            continue
        for ax, a, b, k in ends:
            d = float(np.hypot(*(b - a))) * u
            out.append(("%s.pitch%s" % ("-".join(r["members"][:1]), "_" + ax if ax else ""), a, b, d / k,
                        "%dx " % k if k > 1 else "", 0.0))
    return out


class _Board:
    """置いた物の台帳: 線の画素(積分画像つき)・文字の枠・引き出し線。"""

    def __init__(self, H, W):
        self.H, self.W = H, W
        self.occ = np.zeros((H, W), np.uint8)
        self.boxes, self.leaders = [], []
        self.shapes = []                                               # 閉じた形 (id, 輪郭)
        self.sat = None

    def ink(self, P, wide=False):
        L = np.append(0.0, np.cumsum(np.hypot(*np.diff(P, axis=0).T)))
        t = np.linspace(0.0, L[-1], int(L[-1]) + 2)
        x, y = np.rint(np.interp(t, L, P[:, 0])).astype(int), np.rint(np.interp(t, L, P[:, 1])).astype(int)
        m = (x >= 0) & (y >= 0) & (x < self.W) & (y < self.H)
        self.occ[y[m], x[m]] = 1
        self.sat = None

    def count(self, x, y, w, h):
        """枠の中の線の画素の数(枠は配列でよい)。"""
        if self.sat is None:
            self.sat = np.zeros((self.H + 1, self.W + 1), np.int32)     # 画素の数 <= 1e8 < 2^31
            self.sat[1:, 1:] = np.cumsum(np.cumsum(self.occ, 0, dtype=np.int32), 1, dtype=np.int32)
        x0, y0 = np.clip(x, 0, self.W), np.clip(y, 0, self.H)
        x1, y1 = np.clip(x + w, 0, self.W), np.clip(y + h, 0, self.H)
        return self.sat[y1, x1] - self.sat[y0, x1] - self.sat[y1, x0] + self.sat[y0, x0]

    def fits(self, x, y, w, h, pad=3):
        ok = (x >= 0) & (y >= 0) & (x + w <= self.W) & (y + h <= self.H)
        for bx, by, bw, bh in self.boxes:
            ok &= np.logical_not((x < bx + bw + pad) & (bx < x + w + pad) & (y < by + bh + pad) & (by < y + h + pad))
        for a, b in self.leaders:
            ok &= np.logical_not(_seg_hits_box(a, b, x - pad, y - pad, w + 2 * pad, h + 2 * pad))
        return ok

    def free(self, a, b, tol=1.0):
        """線分 a–b が、置いた文字の枠にもほかの引き出し線にも当たらないか。"""
        for bx, by, bw, bh in self.boxes:
            if bool(_seg_hits_box(a, b, bx - 2, by - 2, bw + 4, bh + 4)):
                return False
        return not any(_cross(a, b, c, d) for c, d in self.leaders)

    def crossed(self, a, b, skip):
        n = int(np.hypot(*(b - a))) + 1
        t = np.linspace(0.0, 1.0, n + 1)[:, None]
        q = np.rint(a + t * (b - a)).astype(int)
        q = q[np.hypot(*(q - b).T) > skip]
        m = (q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] < self.W) & (q[:, 1] < self.H)
        return int(np.sum(self.occ[q[m, 1], q[m, 0]]))


def _through(shapes, a, b, skip):
    """線分 a–b が中を通り抜ける閉じた形 [(id, 輪郭)] の数(id が *skip* の物は数えない)。別の穴を指す線に見えるのを避ける。"""
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    n = 0
    for i, P in shapes:
        if i in skip or np.any(P.max(0) < lo) or np.any(P.min(0) > hi):
            continue
        c, d, v = P[:-1], P[1:], b - a
        sc, sd = v[0] * (c[:, 1] - a[1]) - v[1] * (c[:, 0] - a[0]), v[0] * (d[:, 1] - a[1]) - v[1] * (d[:, 0] - a[0])
        w = d - c
        sa = w[:, 0] * (a[1] - c[:, 1]) - w[:, 1] * (a[0] - c[:, 0])
        sb = w[:, 0] * (b[1] - c[:, 1]) - w[:, 1] * (b[0] - c[:, 0])
        n += bool(np.any((sc * sd < 0) & (sa * sb < 0)))
    return n


def _seg_hits_box(a, b, x, y, w, h):
    """線分が枠に触れるか(Liang–Barsky、枠は配列でよい)。"""
    d = np.asarray(b, float) - a
    t0 = np.zeros(np.shape(x))
    t1 = np.ones(np.shape(x))
    ok = np.ones(np.shape(x), bool)
    for p, lo, hi in ((d[0], x - a[0], x + w - a[0]), (d[1], y - a[1], y + h - a[1])):
        if abs(p) < 1e-12:
            ok &= (np.asarray(lo) <= 0) & (np.asarray(hi) >= 0)
        else:
            u, v = np.asarray(lo) / p, np.asarray(hi) / p
            t0, t1 = np.maximum(t0, np.minimum(u, v)), np.minimum(t1, np.maximum(u, v))
    return ok & (t0 <= t1)


def _cross(a, b, c, d):
    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


_ANGLES = np.radians(np.arange(0, 360, 15) - 45.0)
_REACH = (6.0, 12.0, 20.0, 32.0, 48.0, 70.0, 100.0, 140.0, 190.0, 260.0)


def _place_label(board, s, w, h, skip):
    """形 *s* の文字の枠(w × h)と引き出し線を選ぶ。*skip* は s とそれを囲む形の id。置けなければ None。
    返り値: (費用, x, y, 線の始点, 線の終点 or None)。"""
    B = s["_B"]
    c = np.array([s["cx"], s["cy"]], float)
    best = None
    closed = s["type"] in SF.CLOSED
    X, Y, T, D = [], [], [], []
    for a in _ANGLES:
        u = np.array([math.cos(a), math.sin(a)])
        k = int(np.argmax((B - c) @ u - 2.0 * np.abs((B - c) @ np.array([-u[1], u[0]]))))
        p = B[k]
        half = abs(u[0]) * w / 2 + abs(u[1]) * h / 2
        for d in _REACH:
            for sg in ((1.0, -1.0) if closed and d <= 32.0 else (1.0,)):   # 大きい形は内側にも置ける
                q = p + sg * (d + half) * u
                X.append(q[0] - w / 2); Y.append(q[1] - h / 2); T.append(p); D.append(d)
    if closed and SF._inside(B, c[0], c[1]):
        X.append(c[0] - w / 2); Y.append(c[1] - h / 2); T.append(c); D.append(0.0)
    X, Y = np.rint(np.array(X)).astype(int), np.rint(np.array(Y)).astype(int)
    ok = board.fits(X, Y, w, h)
    n = board.count(X - 1, Y - 1, w + 2, h + 2)
    cost = 6.0 * n + 0.35 * np.array(D)
    for k in np.argsort(cost, kind="stable"):
        if not ok[k]:
            continue
        if best is not None and cost[k] >= best[0]:
            break
        t = T[k]
        e = np.array([min(max(t[0], X[k]), X[k] + w), min(max(t[1], Y[k]), Y[k] + h)], float)
        line = bool(np.hypot(*(t - e)) > 9.0)
        if line and not board.free(e, t):
            continue
        v = cost[k] + (3.0 + 4.0 * board.crossed(e, t, 3.0) + 80.0 * _through(board.shapes, e, t, skip) if line else 0.0)
        if best is None or v < best[0]:
            best = (v, int(X[k]), int(Y[k]), e, t if line else None)
    return best


def _around(s, within):
    """s と、s を囲む形の id。 / The shape and everything it lies in."""
    skip, up = {s["id"]}, s.get("within")
    while up in within and up not in skip:
        skip.add(up)
        up = within[up]
    return skip


def _place_all(board, jobs, order):
    """文字を *order* の順に置いてみる(台帳は元に戻す)。返り値: (番号ごとの位置, 費用の合計)。"""
    keep = board.occ.copy(), list(board.boxes), list(board.leaders)
    got, total = [None] * len(jobs), 0.0
    for k in order:
        s, _, w, h, skip = jobs[k]
        r = got[k] = _place_label(board, s, w, h, skip)
        if r is None:
            total += 1e4
            continue
        total += r[0]
        board.boxes.append((r[1], r[2], w, h))
        if r[4] is not None:
            board.leaders.append((r[3], r[4]))
            board.ink(np.array([r[3], r[4]]))
    board.occ, board.boxes, board.leaders = keep
    board.sat = None
    return got, total


def _place_dim(board, p0, p1, w, h, half):
    """寸法線の位置を選ぶ。返り値: (x, y, q0, q1, offset) か None。"""
    d = p1 - p0
    L = float(np.hypot(*d))
    if L < 1e-6:
        return None
    u = d / L
    n = np.array([-u[1], u[0]])
    best = None
    need = abs(n[0]) * w / 2 + abs(n[1]) * h / 2
    for off in (16.0, 26.0, 38.0, 54.0, 74.0, 100.0, 130.0):
        for sg in (1.0, -1.0):
            for far in ((0.0, 2.0 * half) if half > 0 else (0.0,)):          # 反対側の辺からも引ける
                base = off * sg if far == 0.0 else None
                if far:
                    # n の向きで図形の反対側の辺へ移す / measure from the opposite side
                    base = -(far + off) if sg > 0 else far + off
                q0, q1 = p0 + base * n, p1 + base * n
                m = 0.5 * (q0 + q1)
                for side in (1.0, -1.0):
                    for slide in (0.0, 0.25, -0.25):
                        c = m + slide * L * u + side * (need + 4.0) * n
                        x, y = int(round(c[0] - w / 2)), int(round(c[1] - h / 2))
                        if (min(q0[0], q1[0]) < 2 or min(q0[1], q1[1]) < 2 or max(q0[0], q1[0]) > board.W - 3
                                or max(q0[1], q1[1]) > board.H - 3 or not bool(board.fits(x, y, w, h))):
                            continue
                        if not board.free(q0, q1):
                            continue
                        v = (6.0 * float(board.count(x - 1, y - 1, w + 2, h + 2)) + 1.5 * board.crossed(q0, q1, 0.0)
                             + 0.3 * abs(off) + 10.0 * abs(slide) + (3.0 if far else 0.0))
                        if best is None or v < best[0]:
                            best = (v, x, y, q0, q1, base)
    return None if best is None else best[1:]


def annotate_shapes_layout(table, names=True, digits=None, font_size=12, font_path=None, margin=0):
    """形の表から、名前と寸法の**置き場所だけ**を決める(table)。描くのは :func:`annotate_shapes`。

    Decide where every name, size, leader and dimension line goes; nothing is drawn. 文字の枠は互いに重ならず、
    引き出し線は文字と他の引き出し線を横切らない。形の線は、避けられる限り避ける。

    何を書くか: 同じ寸法の組は代表の 1 つに ``4x Ø30.0`` と書き、残りは名前だけにする。いちばん外側の長方形・
    輪郭は縦横を寸法線で、格子と等間隔の並びはピッチを寸法線で書く。確かさが ``low`` の形は名前に ``?`` を付ける。

    Parameters
    ----------
    names : False なら名前(C1 …)を書かず、寸法だけにする。
    digits : 寸法の小数の桁。None なら 1 画素の 1/10 が見える桁。
    font_size, font_path : 文字(:func:`annotate.measure_text` と同じ)。
    margin : 画像の外側に足す余白 [px]。部品が画面いっぱいで置き場が無い時に増やす。

    Returns
    -------
    dict: ``image_shape``(余白を含む)、``margin``、``labels``(``id``・``text``・``box`` = [x, y, 幅, 高さ]・
    ``leader`` = [始点, 終点] か None)、``dimensions``(``id``・``text``・``value``・``box``・``p0``・``p1``・
    ``line``)、``rings``(円周に並ぶ組のピッチ円)、``unplaced``(置けなかった物の ``id`` と ``text``)、``font_size``。
    座標は余白を足した後の画像の画素。

    Raises: ValueError(表でない、行の欄が足りない、margin が負、文字の部品が無い)。
    """
    import annotate as AN
    op = "annotate_shapes_layout"
    rows = _rows(table, op)
    mg = require_int_param(margin, "margin", op, minimum=0)
    fs = require_int_param(font_size, "font_size", op, minimum=6)
    nd = _digits(table, digits, op)
    H, W = _canvas(table, rows, op, max_pixels=_MAX_LAYOUT_PIXELS)
    H, W = H + 2 * mg, W + 2 * mg
    if float(H) * float(W) > _MAX_LAYOUT_PIXELS:
        # R121_SHAPE-06: 上限は余白を足した台帳に掛ける(以前は足す前に見て、margin=3000 で 2.5 GiB を確保できた)
        raise ValueError("%s: the layout with margin=%d is %d x %d px, more than %d pixels; give a smaller margin"
                         % (op, mg, W, H, _MAX_LAYOUT_PIXELS))
    rel = _of(rows, table)
    for s in rows:                                                    # 余白の分だけ全体をずらす
        s["cx"], s["cy"], s["_B"] = s["cx"] + mg, s["cy"] + mg, s["_B"] + mg
    board = _Board(H, W)
    for s in rows:
        board.ink(s["_B"])
        if s["type"] in SF.CLOSED:
            board.shapes.append((s["id"], np.asarray(s["_B"], float)))
        if s["type"] in SF.CLOSED and SF._half_extent(s) < 30.0:       # 小さい穴は文字で隠さない
            for k in (0.25, 0.5, 0.75):
                board.ink(np.array([s["cx"], s["cy"]]) + k * (s["_B"] - [s["cx"], s["cy"]]))

    def measure(text):
        m = AN.measure_text(text, font_size=fs, font_path=font_path, min_font_size=min(9, fs))
        return int(m["width"]) + 6, int(m["height"]) + 6
    out = {"image_shape": [H, W], "margin": mg, "unit": table.get("unit") or "px", "labels": [], "dimensions": [],
           "rings": [], "unplaced": [], "font_size": fs}
    for r in rel:
        if r["type"] == "circular_pattern":
            u = float(table.get("units_per_pixel") or 1.0)
            ring = {"type": "circle", "cx": r["cx"] + mg, "cy": r["cy"] + mg, "r": 0.5 * r["pitch_diameter"] / u,
                    "id": "PCD(%s)" % r["members"][0]}
            ring["_B"] = SF._boundary(ring, 1.0)
            text = "%dx %s° on Ø%s" % (r["count"], _fmt(r["step_deg"], 1), _fmt(r["pitch_diameter"], nd))
            out["rings"].append({"id": ring["id"], "cx": ring["cx"], "cy": ring["cy"], "r": ring["r"], "text": text})
            board.ink(ring["_B"])
            rows = rows + [dict(ring, _text=text)]
    todo = _linear_dims([s for s in rows if "_text" not in s], rel, table)
    told = {t[0].split(".")[0] for t in todo if ".pitch" not in t[0]}
    for name, p0, p1, value, pre, half in sorted(todo, key=lambda t: -float(np.hypot(*(t[2] - t[1])))):
        text = pre + _fmt(value, nd)
        w, h = measure(text)
        r = _place_dim(board, np.asarray(p0, float), np.asarray(p1, float), w, h, half)
        if r is None:
            out["unplaced"].append({"id": name, "text": text})
            continue
        x, y, q0, q1, off = r
        board.boxes.append((x, y, w, h))
        board.leaders.append((q0, q1))
        board.ink(np.array([q0, q1]))
        ext = []
        for p, q in ((np.asarray(p0, float), q0), (np.asarray(p1, float), q1)):
            v = (q - p) / max(float(np.hypot(*(q - p))), 1e-9)
            ext.append([(p + 2.0 * v).tolist(), (q + 5.0 * v).tolist()])
            board.ink(np.array(ext[-1]))
        out["dimensions"].append({"id": name, "text": text, "value": float(value), "box": [x, y, w, h],
                                  "p0": [float(v) for v in p0], "p1": [float(v) for v in p1],
                                  "line": [q0.tolist(), q1.tolist()], "extension": ext})
    lead = {}                                                         # 代表 → 個数、代表でない物 → 0
    for r in rel:
        if r["type"] == "equal_size" and r.get("shape") != "arc":
            for k, i in enumerate(r["members"]):
                lead[i] = len(r["members"]) if k == 0 else 0
    jobs = []
    for s in rows:
        if "_text" in s:
            jobs.append((s, s["_text"], True))
            continue
        name = (s["id"] + ("?" if s.get("certainty") == "low" else "")) if names else ""
        n = lead.get(s["id"], 1)
        if s["id"] in told and s["type"] != "rounded_rectangle" or n == 0:
            size = ""
        elif s["id"] in told:
            size = "R" + _fmt(_size(s, table, "corner_radius"), nd)
        else:
            size = _callout(s, table, nd, times=n)
        text = (name + " " + size).strip()
        if text:
            jobs.append((s, text, bool(size)))
    within = {s["id"]: s.get("within") for s in rows}
    jobs = [(s, text) + measure(text) + (_around(s, within),)
            for s, text, _ in sorted(jobs, key=lambda j: (not j[2], SF._half_extent(j[0])))]
    order, best = list(range(len(jobs))), None
    for _ in range(4):                                                # 混んだ所: 悪い位置になった物を先に置き直す
        got, total = _place_all(board, jobs, order)
        if best is None or total < best[1]:
            best = (got, total)
        poor = [k for k in order if got[k] is None or got[k][0] > 60.0]
        if not poor or order[:len(poor)] == poor:
            break
        order = poor + [k for k in order if k not in poor]
    for k, (s, text, w, h, _) in enumerate(jobs):
        r = best[0][k]
        if r is None:
            out["unplaced"].append({"id": s["id"], "text": text})
            continue
        _, x, y, e, t = r
        out["labels"].append({"id": s["id"], "text": text, "box": [x, y, w, h],
                              "leader": None if t is None else [e.tolist(), [float(v) for v in t]]})
    return out


def annotate_shapes(img, table, names=True, digits=None, font_size=12, font_path=None, margin=0, outline=True,
                    color="emphasis", dim_color="reference", scheme="okabe_ito"):
    """画像(image2d)に、形の表の名前と寸法を、互いに重ならない位置へ描く。

    Draw names and dimensions of a shape table over the image, without overlaps. 使い方は 2 行::

        t = detect_shapes(img)
        out = annotate_shapes(img, t)

    置き場所は :func:`annotate_shapes_layout` が決める(何を書くかもそちらの説明)。寸法の単位は表の ``unit`` で、
    縮尺の無い表なら画素。単位は左下に 1 度だけ書く。``outline`` なら認識した形も線で重ねるので、ずれが目で
    分かる: 実線は確かさ ``high``、**破線は ``low``**。返る画像は、灰色の入力でも (H, W, 3) の [0, 1]。

    Parameters
    ----------
    img : (H, W) か (H, W, 3)、[0, 1] の float か整数型。大きさは表の ``image_shape`` と同じ。
    table, names, digits, font_size, font_path, margin : :func:`annotate_shapes_layout` と同じ。
    outline : 認識した形の線を重ねるか。
    color, dim_color, scheme : 認識した形の線と、寸法・引き出し線の色(:mod:`palette` の役割名か RGB)。

    Raises: ValueError(画像と表の大きさが違う、行の欄が足りない、**文字を置く場所が無い** —— その時は文に出る
    ``margin`` を渡すか ``font_size`` を下げる。黙って省くことはしない)。
    """
    import annotate as AN
    op = "annotate_shapes"
    a = np.asarray(img)
    if a.dtype.kind in "ui":
        a = a.astype(np.float64) / np.iinfo(a.dtype).max
    a = AN._prep(a)
    if a.ndim == 3:
        a = a[..., :3] if a.shape[2] >= 3 else np.repeat(a[..., :1], 3, 2)
    else:
        a = np.repeat(a[..., None], 3, 2)
    shape = table.get("image_shape") if isinstance(table, dict) else None
    if shape is None and isinstance(table, dict):
        table = dict(table, image_shape=list(a.shape[:2]))
    elif shape is not None and [int(v) for v in shape] != list(a.shape[:2]):
        raise ValueError("%s: the image is %dx%d but the table was made from %dx%d (H x W)"
                         % (op, a.shape[0], a.shape[1], shape[0], shape[1]))
    lay = annotate_shapes_layout(table, names, digits, font_size, font_path, margin)
    if lay["unplaced"]:
        raise ValueError("%s: no free place for %d annotation(s): %s. Pass margin=%d (now %d) or a smaller font_size"
                         % (op, len(lay["unplaced"]), ", ".join(u["text"] for u in lay["unplaced"][:5]),
                            lay["margin"] + 60, lay["margin"]))
    mg = lay["margin"]
    if mg:
        a = np.pad(a, ((mg, mg), (mg, mg), (0, 0)), constant_values=1.0)
    H, W = a.shape[:2]
    rgb = np.array(AN._rgb(color, scheme))
    # 白い縁を先に引いて、暗い地でも明るい地でも線が読めるようにする / a white halo under every line
    solid, thin = [], []
    rgb2 = np.array(AN._rgb(dim_color, scheme))
    if outline:
        for s in _rows(table, op):
            B = s["_B"] + mg
            solid += _dashes(B, 6.0, 4.0) if s.get("certainty") == "low" else [B]
    for r in lay["rings"]:
        thin += _dashes(SF._boundary(dict(r, type="circle"), 1.0), 9.0, 4.0)
    tips = []
    for d in lay["dimensions"]:
        q0, q1 = (np.array(q) for q in d["line"])
        thin += [np.array(e) for e in d["extension"]] + [np.array([q0, q1])]
        L = float(np.hypot(*(q1 - q0)))
        k = min(8.0, 0.35 * L)
        u = (q1 - q0) / max(L, 1e-9)
        n = np.array([-u[1], u[0]])
        for tip, sg in ((q0, 1.0), (q1, -1.0)):
            b = tip + sg * k * u
            tips.append(np.array([tip, b + 0.35 * k * n, b - 0.35 * k * n, tip]))
    dots = []
    for l in lay["labels"]:
        if l["leader"]:
            thin.append(np.array(l["leader"]))
            dots.append(l["leader"][1])
    core, fine = _stroke(H, W, solid, 1.6), _stroke(H, W, thin, 1.0)
    halo = np.maximum(_stroke(H, W, solid, 3.6), _stroke(H, W, thin, 3.0))
    for t in tips:
        fine = np.maximum(fine, _cover(t, H, W))
    for p in dots:
        fine = np.maximum(fine, _stroke(H, W, [np.array([p, p])], 4.0))
    a = a * (1.0 - 0.55 * halo[..., None]) + 0.55 * halo[..., None]
    for m, c in ((fine, rgb2), (core, rgb)):
        a = a * (1.0 - m[..., None]) + m[..., None] * c
    for l in lay["labels"] + lay["dimensions"]:
        x, y, w, h = l["box"]
        a = AN.text_box(a, l["text"], (x, y), anchor="lt", pad=3, font_size=lay["font_size"],
                        min_font_size=min(9, lay["font_size"]), box_alpha=0.8, font_path=font_path, scheme=scheme)
    note = "unit: " + lay["unit"]
    m = AN.measure_text(note, font_size=lay["font_size"], font_path=font_path, min_font_size=min(9, lay["font_size"]))
    w, h = int(m["width"]) + 6, int(m["height"]) + 6
    for x, y in ((2, H - h - 2), (W - w - 2, H - h - 2), (2, 2), (W - w - 2, 2)):
        if w <= W and h <= H and not any(x < b[0] + b[2] and b[0] < x + w and y < b[1] + b[3] and b[1] < y + h
                                         for b in (q["box"] for q in lay["labels"] + lay["dimensions"])):
            a = AN.text_box(a, note, (x, y), anchor="lt", pad=3, font_size=lay["font_size"],
                            min_font_size=min(9, lay["font_size"]), box_alpha=0.8, font_path=font_path, scheme=scheme)
            break
    return a


# --------------------------------------------------------------------------- #
# 4. 図面 / a dimensioned drawing
# --------------------------------------------------------------------------- #
#: 図面の座標は mm。ほかの単位は mm に直す / everything but px is converted to mm.
_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "um": 1e-3, "µm": 1e-3, "μm": 1e-3, "nm": 1e-6, "in": 25.4, "inch": 25.4}


def _nice_scale(extent, paper):
    """図が *paper* [mm] に収まる最大の 1・2・5 × 10^k の尺度。"""
    k = math.floor(math.log10(paper / extent))
    return max(m * 10.0 ** e for e in (k - 1, k) for m in (1.0, 2.0, 5.0) if m * 10.0 ** e * extent <= paper * (1 + 1e-9))


def shapes_drawing(table, title=None, digits=None, align=True, hole_table=True, scale=None):
    """形の表から、寸法入りの図面(:mod:`optdraw` の図の dict、table)を起こす。

    Turn a shape table into a dimensioned drawing. 書き出しは ``drawing_svg(d)``・``drawing_dxf(d)``・
    ``drawing_raster(d)``。線分・円弧・円は、そのまま DXF の LINE・ARC・CIRCLE になる(楕円と、直線にも円弧にも
    乗らない所は折れ線)。

    書く物: 外形線、円と長穴の中心線(細い一点鎖線)、いちばん外側の形の全長と全幅、格子・等間隔のピッチ、
    ピッチ円、形ごとの引き出し線(``4x ⌀3.00``)、位置の表(id・X・Y・寸法・角度)。確かさが ``low`` の形は
    注記に理由を並べる。

    Parameters
    ----------
    table : :func:`shapefeat.detect_shapes` の表。``units_per_pixel`` があれば座標は mm(ほかの単位は mm に直す)。
        **無ければ座標は画素のままで、表題に NO SCALE と書く** —— mm を推測しない。
    title : 表題(ASCII)。None なら ``SHAPES FROM IMAGE``。
    digits : 寸法の小数の桁。None なら 1 画素の 1/10 が見える桁。
    align : True(既定)なら、いちばん大きい形の辺が水平になるように図を回す(回した角は ``meta`` に残る)。
    hole_table : 位置の表を付けるか。
    scale : 紙の mm / 図の 1 単位。None なら図が 160 mm に収まる 1・2・5 の尺度。

    原点は、いちばん外側の形をすべて囲む箱の左下。X は右、Y は上(画像の y とは逆)。寸法は測った値で、公差・
    はめあい・板厚・材質は画像から分からないので書かない。

    Raises: ValueError(表でない、形が 1 つも無い、単位が mm に直せない、表題に ASCII 以外)。
    """
    import optdraw as OD
    op = "shapes_drawing"
    rows = _rows(table, op)
    if not rows:
        raise ValueError("%s: the table has no shapes to draw" % op)
    upp = table.get("units_per_pixel")
    unit = table.get("unit") or "px"
    rel = _of(rows, table)                                            # 表の単位のまま、手で直した行を見分ける
    rows = [SF._fresh_sizes(s, float(upp or 1.0)) for s in rows]
    if upp is None:
        k, unit = 1.0, "px"
    else:
        upp = require_positive_finite(upp, "units_per_pixel", op)
        if unit not in _MM:
            raise ValueError("%s: unit %r cannot be converted to mm (known: %s)" % (op, unit, ", ".join(sorted(_MM))))
        k = upp * _MM[unit]
        table = dict(table, units_per_pixel=k)
        unit = "mm"
        for s in rows:                                                # 寸法も mm に(面積は 2 乗)
            s["size"] = {a: v if v is None else v * (k / upp) ** (2 if a == "area" else 1) for a, v in s["size"].items()}
    nd = _digits(table, digits, op)
    title = "SHAPES FROM IMAGE" if title is None else str(title)
    if not title.isascii():
        raise ValueError("%s: the title must be ASCII (DXF R12 text), got %r" % (op, title))
    top = [s for s in rows if s["type"] in SF.CLOSED and not s.get("within")] or rows
    big = max(top, key=SF._half_extent)
    turn = 0.0
    if align:
        if big.get("angle_deg") is not None:
            turn = float(big["angle_deg"])
        else:
            L = [(math.hypot(g["p1"][0] - g["p0"][0], g["p1"][1] - g["p0"][1]),
                  math.degrees(math.atan2(g["p1"][1] - g["p0"][1], g["p1"][0] - g["p0"][0])))
                 for g in SF._shape_segments(big) if g["type"] == "line"]
            turn = max(L)[1] if L else 0.0
        if big["type"] not in ("ellipse", "slot", "line"):
            turn = (turn + 45.0) % 90.0 - 45.0                        # 四角は近い方の辺を水平に
        else:
            turn = SF._fold(turn)
    c, z = math.cos(math.radians(turn)), math.sin(math.radians(turn))

    def raw(P):
        P = np.atleast_2d(np.asarray(P, float))
        return k * np.column_stack([P[:, 0] * c + P[:, 1] * z, P[:, 0] * z - P[:, 1] * c])
    ways = ((c, z), (-c, -z), (z, -c), (-z, c))                       # 図の右・左・上・下の、画像での向き
    o = np.min(np.vstack([raw(_reach(s, ways)) for s in top]), 0)

    def at(p):
        return raw(p)[0] - o
    allp = np.vstack([raw(q) - o for s in rows for q in (s["_B"], _reach(s, ways))])
    lo, hi = allp.min(0), allp.max(0)
    ext = float(max(np.max(hi - lo), 1e-9))
    sc = _nice_scale(ext, 160.0) if scale is None else require_positive_finite(scale, "scale", op)
    sh = OD._Sheet(sc)

    def ang(d):                                                       # 画像の角度 → 図の角度(反時計回り)
        return (turn - d) % 360.0

    for s in rows:                                                    # 外形線 / visible outlines
        t = s["type"]
        if t == "circle":
            sh.circle(at((s["cx"], s["cy"])), s["r"] * k, "OUTLINE", tag=s["id"])
            continue
        if t == "ellipse":
            n = max(48, int(math.ceil(math.pi / math.acos(1.0 - min(0.5, 0.02 / s["ra"])))))
            B = SF._boundary(s, 2 * math.pi * s["ra"] / n)
            sh.poly([at(p) for p in B[:-1]], "OUTLINE", closed=True, tag=s["id"])
            continue
        for g in SF._shape_segments(s):
            if g["type"] == "line":
                sh.line(at(g["p0"]), at(g["p1"]), "OUTLINE", tag=s["id"])
            elif g["type"] == "polyline":
                sh.poly([at(p) for p in g["points"]], "OUTLINE", tag=s["id"])
            else:
                g = SF._full_arc(g)
                a0, a1 = ang(g["start_deg"]), ang(g["end_deg"])
                if g.get("clockwise", True):
                    a0, a1 = a1, a0
                sh.arc(at((g["cx"], g["cy"])), g["r"] * k, a0, a1, "OUTLINE", tag=s["id"])
    over = sh.p(2.5)
    for s in rows:                                                    # 中心線 / centre lines
        if s["type"] not in ("circle", "ellipse", "slot"):
            continue
        q = at((s["cx"], s["cy"]))
        a = 0.0 if s["type"] == "circle" else math.radians(ang(s.get("angle_deg", 0.0)))
        r1, r2 = ((s["r"], s["r"]) if s["type"] == "circle" else (s["ra"], s["rb"]) if s["type"] == "ellipse"
                  else (s["l1"], s["l2"]))
        for r, b in ((r1, a), (r2, a + math.pi / 2)):
            v = (r * k + over) * np.array([math.cos(b), math.sin(b)])
            sh.line(q - v, q + v, "AXIS", tag="centre:" + s["id"])
    values = {}
    for r in rel:
        if r["type"] == "circular_pattern":
            by = [s for s in rows if s["id"] in r["members"]]
            R = float(np.mean([math.hypot(s["cx"] - r["cx"], s["cy"] - r["cy"]) for s in by]))
            sh.circle(at((r["cx"], r["cy"])), R * k, "AXIS", tag="pitch_circle")
    # 寸法線: 横は外形が下・ピッチが上、縦は左(右は引き出し線に空ける) / the right side is left to the callouts
    step = sh.p(9.0)
    used = {"x+": 1, "x-": 1, "y": 1}
    dims = _linear_dims(rows, rel, table)
    for name, p0, p1, value, pre, _ in sorted(dims, key=lambda t: float(np.hypot(*(t[2] - t[1])))):
        a, b = at(p0), at(p1)
        d = b - a
        across = abs(d[0]) >= abs(d[1])
        if (d[0] if across else d[1]) < 0:
            a, b, d = b, a, -d
        u = d / max(float(np.hypot(*d)), 1e-12)
        n = np.array([-u[1], u[0]])
        pitch = ".pitch" in name
        # n は横の寸法なら上、縦の寸法なら左を向く
        key, sg = (("x+", 1.0) if pitch else ("x-", -1.0)) if across else ("y", 1.0)
        far = max(float(np.max((allp - a) @ (sg * n))), 0.0)          # 図形の外へ出る距離
        off = far + used[key] * step
        used[key] += 1
        text = pre.strip() + (" " if pre else "") + _fmt(value, nd)
        sh.dim(a, b, sg * off, text, name, value)
        values[name] = float(value)
    # 引き出し線: 図の右に 1 列に並べ、線が交わらないように並べ替える / callouts in one column on the right
    told = {t[0].split(".")[0] for t in dims if ".pitch" not in t[0]}
    lead = {}
    pos = {s["id"]: at((s["cx"], s["cy"])) for s in rows}
    for r in rel:
        if r["type"] == "equal_size" and r.get("shape") != "arc":
            rep = max(r["members"], key=lambda m: (round(pos[m][0] / ext, 3), pos[m][1]))    # 引き出しが短い右端を代表に
            for m in r["members"]:
                lead[m] = len(r["members"]) if m == rep else 0
    calls = []
    for s in rows:
        n = lead.get(s["id"], 1)
        if n == 0 or (s["id"] in told and s["type"] != "rounded_rectangle"):
            continue
        text = ("R" + _fmt(_size(s, table, "corner_radius"), nd)) if s["id"] in told else _callout(s, table, nd, "⌀", n)
        calls.append([s, "%s  %s" % (s["id"], text)])
    for r in rel:
        if r["type"] == "circular_pattern":
            calls.append([dict(r, id="PCD", type="circle", r=0.5 * r["pitch_diameter"] / float(upp or 1.0)),
                          "%dx %s° ON ⌀%s" % (r["count"], _fmt(r["step_deg"], 1),
                                              _fmt(r["pitch_diameter"] * (k / float(upp or 1.0)), nd))])
    th, row = sh.p(OD.TEXT_H), sh.p(OD.TEXT_H) * 1.9
    x0 = hi[0] + sh.p(15.0)
    calls.sort(key=lambda t: -at((t[0]["cx"], t[0]["cy"]))[1])
    ytop = max(hi[1], lo[1] + row * len(calls))
    ys = [ytop - th - row * i for i in range(len(calls))]

    solid = [(s["id"], np.array([at(p) for p in s["_B"]])) for s in rows if s["type"] in SF.CLOSED]
    within = {s["id"]: s.get("within") for s in rows}

    def passes(s, q, p):                                              # 線 q–p が通り抜ける、ほかの形の数
        return _through(solid, np.asarray(q, float), p + 1e-3 * (q - p), _around(s, within)) if "_B" in s else 0

    def tip(s, y, dodge):
        """引き出し線の先: 列に最も近い線の上。*dodge* なら、ほかの形を通り抜けない所を選ぶ。"""
        B = np.array([at(p) for p in (s["_B"] if "_B" in s else SF._boundary(s, 3.0))])
        q = np.array([x0, y])
        d = np.hypot(*(B - q).T)
        m = np.argsort(d)[::max(1, len(B) // 40)][:14] if dodge else [int(np.argmin(d))]
        return B[min(m, key=lambda k: d[k] + (2.0 * ext * (passes(s, q, B[k]) + (k != np.argmin(d) and bool(
            _through([("", B)], q, B[k] + 1e-3 * (q - B[k]), ())))) if dodge else 0.0))]
    best = None
    for dodge in ((False, True) if len(calls) <= 20 else (False,)):
        tips = [[tip(c[0], y, dodge) for y in ys] for c in calls]
        order = list(range(len(calls)))
        for _ in range(len(order) ** 2):
            moved = False
            for i in range(len(order)):
                for j in range(i):
                    if _cross((x0, ys[i]), tips[order[i]][i], (x0, ys[j]), tips[order[j]][j]):
                        order[i], order[j] = order[j], order[i]
                        moved = True
            if not moved:
                break
        bad = sum(passes(calls[c][0], np.array([x0, ys[i]]), tips[c][i]) for i, c in enumerate(order))
        bad += sum(_cross((x0, ys[i]), tips[order[i]][i], (x0, ys[j]), tips[order[j]][j])
                   for i in range(len(order)) for j in range(i))
        if best is None or bad < best[0]:
            best = (bad, order, [tips[c][i] for i, c in enumerate(order)])
    _, order, ends = best
    xr = x0
    for y, i, q in zip(ys, order, ends):
        s, text = calls[i]
        e = np.array([x0 - sh.p(1.5), y + 0.4 * th])
        sh.line(e, q, "DIM", tag="leader:" + s["id"])
        sh.arrow(q, q - e, "DIM")
        sh.text((x0, y), text, tag="callout:" + s["id"])
        xr = max(xr, x0 + OD.CHAR_W * th * len(text))
    if hole_table:
        head = ["ID", "X", "Y", "SIZE", "ANGLE"]
        body = []
        for s in sorted(rows, key=lambda s: SF._idkey(s["id"])):
            q = at((s["cx"], s["cy"]))
            a = _fmt(SF._fold(ang(s["angle_deg"])), 2) if s.get("angle_deg") is not None else "-"
            body.append([s["id"], _fmt(q[0], nd), _fmt(q[1], nd), _callout(s, table, nd, "⌀"), a])
            values[s["id"]] = [float(q[0]), float(q[1])]
        hs = sh.p(OD.TEXT_SMALL)
        w = [(max(len(r[i]) for r in [head] + body) + 2) * OD.CHAR_W * hs for i in range(5)]
        tx, ty, hr = xr + sh.p(8.0), ytop, 1.9 * hs
        for i, r in enumerate([head] + body):
            for j, v in enumerate(r):
                sh.text((tx + sum(w[:j]) + 0.6 * hs, ty - hr * (i + 1) + 0.45 * hs), v, height=hs, tag="table")
        for i in (0, 1, len(body) + 1):
            sh.line((tx, ty - hr * i), (tx + sum(w), ty - hr * i), "THIN", tag="table")
        for j in range(6):
            sh.line((tx + sum(w[:j]), ty), (tx + sum(w[:j]), ty - hr * (len(body) + 1)), "THIN", tag="table")
    if hole_table:
        m = sh.p(4.0)
        sh.line((-m, 0.0), (m, 0.0), "THIN", tag="origin")
        sh.line((0.0, -m), (0.0, m), "THIN", tag="origin")
    lines = [title, "UNITS %s   SCALE %s" % (("mm", OD._scale_label(sc)) if unit == "mm" else
                                              ("px - NO SCALE GIVEN", "%g px : 1 mm OF PAPER" % (1.0 / sc)))]
    if hole_table:
        lines.append("X, Y FROM THE LOWER LEFT CORNER OF THE OUTLINE. SIZES ARE MEASURED FROM THE IMAGE.")
    low = [s for s in rows if s.get("certainty") == "low"]
    lines += ["CHECK %s: %s" % (s["id"], ", ".join(str(r) for r in s.get("reasons", []))) for s in low[:12]]
    if len(low) > 12:
        lines.append("CHECK %d MORE SHAPES WITH LOW CERTAINTY" % (len(low) - 12))
    meta = {"source": "shapetable", "rotated_deg": SF._f(turn), "units_per_pixel": None if upp is None else k,
            "origin_px": [SF._f(v) for v in _back(o, k, c, z)], "conventions": "X right, Y up; %s" % unit}
    d = OD._finish(sh, title, values, meta, lines)
    d["units"] = unit
    return d


def _back(o, k, c, z):
    """図の原点の、画像の中の位置 [px]。"""
    x, y = o[0] / k, o[1] / k
    return x * c + y * z, x * z - y * c
