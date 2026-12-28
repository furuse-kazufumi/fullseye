# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""事例: コップのラベルを扇形の平らな絵に開いて寸法を測り、奥行きの絵の穴を不確かさつきで埋める(``surface_from_edges``・``cone_flatten``・``depth_complete``)。

    py -3.11 examples_3d/cup_label_and_depth_holes.py

【この例が示すこと】
1. **形の見分け** —— 写真の左右の縁と口の円から、円柱か円すいかを見分け、半角を求める。
2. **寸法** —— 開いた絵の上で、ラベルの 2 つの印の間が、傾いた側面に沿った長さ(mm)になる。写真の画素に 1 つの倍率を掛けただけでは合わない。
3. **穴** —— てかりで抜けた奥行きを埋める。埋めた画素には不確かさと印が付き、測った画素は 1 つも変わらない。

【限り】写真も奥行きも合成。コップの口の半径とカメラの行列は知っているとした。寸法の判定には、測った画素(``flag == 0``)だけを使う。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import examplefig as figs     # noqa: E402
import fullseye as fs          # noqa: E402

LG = fs.ledger
F, H, W = 900.0, 480, 480
K = np.array([[F, 0.0, W / 2], [0.0, F, H / 2], [0.0, 0.0, 1.0]])
RIM_MM, HALF_DEG = 40.0, 8.0                                    # 口の半径と、コップの広がり(半角)
TILT = np.radians(20.0)                                          # 上から少し見下ろす
UP = np.array([0.0, -np.cos(TILT), -np.sin(TILT)])               # 軸: 口の向き(カメラの座標、y は下)
RIM = np.array([0.0, -45.0, 420.0])                              # 口の中心
APEX = RIM - UP * RIM_MM / np.tan(np.radians(HALF_DEG))
SLANT_RIM = RIM_MM / np.sin(np.radians(HALF_DEG))
MARKS = (SLANT_RIM - 20.0, SLANT_RIM - 65.0)                     # 正面の印 2 つ: 側面に沿って 45 mm 離れている


def cup_photo(rng) -> np.ndarray:
    """画素ごとの視線とコップの側面の交点から描いた写真(ぼけ 0.8 画素、雑音 0.01)。"""
    v, u = np.mgrid[0:H, 0:W].astype(float)
    d = np.stack([(u - K[0, 2]) / F, (v - K[1, 2]) / F, np.ones_like(u)], axis=-1)
    c2 = np.cos(np.radians(HALF_DEG)) ** 2
    da, wa, w = d @ UP, -APEX @ UP, -APEX
    a, b, c = da ** 2 - c2 * (d ** 2).sum(-1), da * wa - c2 * (d @ w), wa ** 2 - c2 * (w @ w)
    disc = b ** 2 - a * c
    root = np.sqrt(np.maximum(disc, 0.0))
    img = np.full((H, W), 0.1)
    near = np.full((H, W), np.inf)
    front = -np.array([0.0, 0.0, 1.0]) - (-UP[2]) * UP            # カメラを向く側
    front /= np.linalg.norm(front)
    for t in ((-b - root) / a, (-b + root) / a):
        p = d * t[..., None] - APEX
        slant = np.linalg.norm(p, axis=-1)
        on = (disc >= 0) & (t > 0) & (p @ UP > 0) & (slant < SLANT_RIM) & (slant > SLANT_RIM - 90.0) & (t < near)
        shade = np.full((H, W), 0.8)
        for s in MARKS:
            q = s * (np.cos(np.radians(HALF_DEG)) * UP + np.sin(np.radians(HALF_DEG)) * front)
            shade -= 0.7 * np.exp(-((p - q) ** 2).sum(-1) / (2 * 1.5 ** 2))
        img[on], near[on] = shade[on], t[on]
    return ndimage.gaussian_filter(img, 0.8) + rng.normal(0, 0.01, (H, W))


def side_edges(img) -> list:
    """行ごとに、明るさが半分になる左右の場所(行、列)。口と底の丸みに掛からない行だけを使う。"""
    left, right = [], []
    for r in range(190, 300, 10):
        line = ndimage.gaussian_filter1d(img[r - 2:r + 3].mean(0), 1.0) - 0.45
        i = np.flatnonzero(line > 0)
        i0, i1 = i[0], i[-1]
        left.append((r, i0 - line[i0] / (line[i0] - line[i0 - 1])))
        right.append((r, i1 + line[i1] / (line[i1] - line[i1 + 1])))
    return [np.array(left), np.array(right)]


def rim_points(rng) -> np.ndarray:
    """口の円の上の 36 点(行、列)。楕円の測定の代わりに、式で置いて 0.1 画素の雑音を足した。"""
    e1 = np.array([1.0, 0.0, 0.0])
    e2 = np.cross(UP, e1)
    t = np.linspace(0, 2 * np.pi, 36, endpoint=False)
    p = RIM + RIM_MM * (np.cos(t)[:, None] * e1 + np.sin(t)[:, None] * e2)
    return np.c_[F * p[:, 1] / p[:, 2] + K[1, 2], F * p[:, 0] / p[:, 2] + K[0, 2]] + rng.normal(0, 0.1, (36, 2))


def marks_in(img) -> np.ndarray:
    """暗い印 2 つの重心(行、列)、上から順。"""
    dark = ndimage.binary_opening(np.nan_to_num(img, nan=1.0) < 0.5)
    lab, n = ndimage.label(dark)
    size = ndimage.sum(dark, lab, range(1, n + 1))
    inside = [i + 1 for i in np.argsort(size) if size[i] < 2000][-2:]
    return np.array(sorted(ndimage.center_of_mass(dark, lab, inside)))


def main() -> int:
    rng = np.random.default_rng(3)
    checks = []

    # ---- 1. 形 ---- #
    img = cup_photo(rng)
    found = LG.surface_from_edges(side_edges(img), K, RIM_MM, rim_points=rim_points(rng))
    print("1. 形 %s、半角 %.2f 度 ± %.2f(真値 %.1f)" % (found["kind"], abs(found["half_angle_deg"]), found["half_angle_sd_deg"], HALF_DEG))
    checks.append(found["kind"] == "cone" and abs(abs(found["half_angle_deg"]) - HALF_DEG) < 0.3)

    # ---- 2. 平らに開いて測る ---- #
    top = RIM_MM / np.sin(np.radians(abs(found["half_angle_deg"])))
    flat = LG.cone_flatten(img, K, found["apex_mm"], found["opening_dir"], abs(found["half_angle_deg"]), mm_per_px=0.25,
                           slant_range_mm=(top - 80.0, top - 5.0), phi_range_deg=(-50.0, 50.0))
    m = marks_in(flat["image"])
    length = float(np.hypot(*(m[1] - m[0]))) * 0.25
    p = marks_in(np.where(np.hypot(*np.mgrid[-H // 2:H // 2, -W // 2:W // 2]) < 150, np.where(img < 0.2, 0.0, img), 1.0))
    simple = float(np.hypot(*(p[1] - p[0]))) * RIM[2] / F
    truth = MARKS[0] - MARKS[1]
    print("2. 印の間: 平らな絵で %.2f mm、写真の画素に 1 つの倍率で %.2f mm(真値 %.1f)" % (length, simple, truth))
    checks.append(abs(length - truth) < 0.5 < abs(simple - truth))

    # ---- 3. 奥行きの穴 ---- #
    v, u = np.mgrid[0:120, 0:160].astype(float)
    true = 400.0 + 0.05 * u + 6.0 * np.exp(-((u - 80) ** 2 + (v - 60) ** 2) / (2 * 40.0 ** 2))
    depth = true + rng.normal(0, 0.1, true.shape)
    hole = ((u - 60) / 7) ** 2 + ((v - 50) / 5) ** 2 < 1          # てかりで抜けた所
    depth[hole] = np.nan
    full = LG.depth_complete(depth, noise_mm=0.1)
    done = hole & (full["flag"] == 1)
    err = np.abs(full["depth_mm"] - true)[done]
    print("3. 穴 %d 画素のうち %d 画素を埋めた。誤差の最大 %.3f mm、付いた不確かさの最大 %.3f mm" % (hole.sum(), done.sum(), err.max(), full["uncertainty_mm"][done].max()))
    checks.append(done.sum() == hole.sum() and bool((err <= 4 * full["uncertainty_mm"][done]).all()))
    checks.append(np.array_equal(full["depth_mm"][~hole], depth[~hole]) and bool((full["flag"][~hole] == 0).all()))

    if figs.enabled():
        figs.save("photo", img, "コップの写真(合成)。", gray=True)
        figs.save("flat", flat["image"], "扇形に開いたラベル。1 画素 0.25 mm。", gray=True)
        figs.save("depth", full["depth_mm"], "穴を埋めた奥行き。", gray=True)
    ok = all(bool(c) for c in checks)
    print("PASS" if ok else "FAIL", "(%d / %d)" % (sum(bool(c) for c in checks), len(checks)))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
