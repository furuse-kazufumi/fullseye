# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""事例: 柔らかい球を 2 本の指でつまむ —— つぶれ・握る力・落とさない最小の力(新規 op ``soft_grip`` ほか)。

    py -3.11 examples_3d/soft_ball_grip.py

【この例が示すこと】
1. **閉じた式の真値** —— 縮まないゴムの立方体を 2 割つぶす力が、neo-Hookean の一軸の式と一致する。
2. **つまむ** —— 直径 30 mm の球の面を四面体で埋め、平行な 2 本の指で 3 mm つぶしてから重さを預ける。
   指の押す力・接触の広さ・沈みを読む。
3. **落とさない最小の力** —— 重さ /(2 × 摩擦)。逆に、同じ 3 mm のつぶれでも、
   指が滑りやすく(摩擦が小さく)なって最小の力が押す力を超えると落ちる。境の 1.25 倍と 0.8 倍の摩擦で確かめる。

【材料】Smooth-On Ecoflex 00-30 の公開値(100 % 伸びで 10 psi、比重 1.07)を neo-Hookean に当てたもの。
【限り】網が粗い(例を速くするため)ので、圧力の分布は目安。めり込みと力のずれは結果に入っている。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import examplefig as figs     # noqa: E402
import fullseye as fs          # noqa: E402

LG = fs.ledger
RADIUS = 15.0
SOURCE = "Smooth-On Ecoflex 00-30 data sheet: 10 psi at 100 %, 1.07 g/cc; neo-Hookean fit"


def ball_surface(n=12):
    """立方体の面を球へふくらませた、閉じた三角形の面。"""
    v, f = LG.soft_box_mesh((2, 2, 2), (n, n, n))["surface"]
    used, f = np.unique(f, return_inverse=True)
    v = np.tan((v[used] - 1.0) * np.pi / 4)
    return RADIUS * v / np.linalg.norm(v, axis=1, keepdims=True), f.reshape(-1, 3)


def picture(state, gap):
    """真横から見た輪郭の絵: 球の外側の三角形を奥から塗り、指を灰色で置く。"""
    v, f = state["surface"]
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    s, img = 12.0, np.full((480, 640, 3), 0.1)
    yy, xx = np.mgrid[0:480, 0:640]
    x, z = (xx - 319.5) / s, (239.5 - yy) / s
    img[np.abs(x) > gap] = 0.45
    for k in np.argsort(-v[f].mean(axis=1)[:, 1]):              # 視線は +y。手前(y が小さい)を後に塗る
        if n[k, 1] >= 0:
            continue
        a, b, c = v[f[k]][:, [0, 2]]
        d = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(d) < 1e-12:
            continue
        u = ((x - a[0]) * (c[1] - a[1]) - (z - a[1]) * (c[0] - a[0])) / d
        w = ((b[0] - a[0]) * (z - a[1]) - (b[1] - a[1]) * (x - a[0])) / d
        img[(u >= 0) & (w >= 0) & (u + w <= 1)] = np.array([0.55, 0.85, 0.75]) * (0.35 + 0.65 * max(0.0, float(n[k] @ [-0.4, -0.75, 0.53])))
    return img


def main():
    checks = []
    # ---- 1. 一軸の閉じた式 ---- #
    cube = LG.soft_box_mesh((10, 10, 10), (2, 2, 2))
    rubber = LG.soft_material("neo_hookean", young_mpa=3.0, poisson=0.5, source="example value")
    top = {"where": {"low_mm": (None, None, 10)}, "move_mm": (None, None, -2)}
    slide = [{"where": {"high_mm": tuple(0 if i == k else None for i in range(3))}, "move_mm": tuple(0 if i == k else None for i in range(3))}
             for k in range(3)]
    r = LG.soft_equilibrium(cube, rubber, slide + [top])
    truth = 100.0 * 1.0 * (0.8 - 1 / 0.8 ** 2)                   # 面積 x せん断の弾性率 x (l - 1/l^2)
    print("1. 立方体を 2 割つぶす力 %.6f N(式 %.6f N)、力のずれ %.1e N" % (r["reactions_n"][3, 2], truth, r["force_imbalance_n"]))
    checks.append(abs(r["reactions_n"][3, 2] / truth - 1) < 1e-6)

    # ---- 2. 球をつまむ ---- #
    ball = LG.soft_solid_mesh(ball_surface(), 7.0, refine=[{"center_mm": (x, 0, 0), "radius_mm": 6, "edge_mm": 2.8} for x in (-RADIUS, RADIUS)])
    silicone = LG.soft_material("neo_hookean", young_mpa=3 * 10 * 0.00689476 / 1.75, poisson=0.5, density_kg_m3=1070, source=SOURCE)
    g = LG.soft_grip(ball, silicone, squeeze_mm=3.0, friction=0.5, steps=3, max_stress_jump=0.6)
    con = g["state"]["contacts"]
    print("2. 球 %d 点: 3 mm つぶすと %.2f N、接触 %.0f mm2、沈み %.3f mm、めり込み %.3f mm、最小の体積比 %.3f"
          % (len(ball["nodes"]), g["grip_force_n"], con[0]["area_mm2"], g["sag_mm"], max(c["penetration_mm"] for c in con),
             g["state"]["volume_ratio"][0]))
    checks.append(g["holds"] and g["state"]["volume_ratio"][0] > 0 and max(c["penetration_mm"] for c in con) < 0.15)

    # ---- 3. 落とさない最小の力 ---- #
    edge = g["weight_n"] / (2 * g["grip_force_n"])              # この押す力でちょうど持てる摩擦
    more, less = (LG.soft_grip(ball, silicone, squeeze_mm=3.0, friction=k * edge, steps=3, max_stress_jump=0.6) for k in (1.25, 0.8))
    print("3. 重さ %.3f N → 摩擦 0.5 なら最小の力 %.3f N(つぶれ %.2f mm)。3 mm のつぶれで持てる摩擦の境 %.3f: 1.25 倍 = %s / 0.8 倍 = %s"
          % (g["weight_n"], g["min_force_n"], g["min_squeeze_mm"], edge, "持てる" if more["holds"] else "落ちる", "持てる" if less["holds"] else "落ちる"))
    checks.append(more["holds"] and not less["holds"])

    c = g["squeeze_curve"]
    figs.save_table("squeeze", ["つぶれ mm", "指の力 N", "接触 mm2"],
                    [["%.2f" % a, "%.3f" % b, "%.1f" % d] for a, b, d in zip(c["squeeze_mm"], c["force_n"], c["area_mm2"])],
                    title="soft_grip — つぶれと力", caption="直径 30 mm のシリコーンの球を平行な 2 本の指でつまむ。力は指 1 本分。")
    if figs.enabled():
        figs.save("gripped", picture(g["state"], RADIUS - 1.5), "3 mm つぶした球を横から見た形(灰色 = 指)。")
    ok = all(bool(c) for c in checks)
    print("PASS" if ok else "FAIL", "(%d / %d)" % (sum(bool(c) for c in checks), len(checks)))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
