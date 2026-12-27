# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""事例: 机から垂れる電線の形と、カメラの絵からの曲げの固さ(新規 op ``cable_shape``・``cable_stiffness_from_shape``)。

    py -3.11 examples_3d/cable_stiffness_camera.py

【この例が示すこと】
1. **机の端** —— 机に置いただけの電線は、端から張り出すと端の手前で浮く。浮く長さは張り出しの √2 倍(たわみが小さい時の式)。
   端で固めた時の 1.9 倍下がるので、「机に置いて張り出して測る」固さの測り方は、端を押さえないと 2 倍近く間違う。
2. **実物の測定** —— 鋼の薄い板(長さ 400 mm、厚さ 0.4 mm)の先に重りを付けた 7 段の測定。1 段だけで固さを決め、残りを当てる。
3. **カメラの絵から固さ** —— 電線の絵を描き(ぼけと雑音つき)、``lines_gauss`` の中心線 → mm → 曲げの固さ。
4. **決まらない時は出さない** —— 隠れた重りがある線と、鎖のように垂れて固さが形に出ない線では、値の代わりに理由が返る。

【限り】2 の板は電線ではない。形と固さの両方を公開した実物の電線は見つからず、電線の実物とは比べていない。
【出典】2 の値: T. Belendez ほか(2003)の測定、arXiv 2609.39443 の表 1 による。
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
MASS, STIFF, MM = 10.0, 5000.0, 0.4                              # g/m、N mm2、1 画素の mm
GRIP = {"at_mm": 0, "point_mm": (0, 0, 0), "direction": (1, 0, 0)}


def photo(points, rng):
    """太さ 2 mm の暗い線を明るい地に描き、ぼけと雑音を足す。戻り値 = 絵と、画素 → mm の原点。"""
    x, z = points[:, 0], points[:, 2]
    x0, z0 = x.min() - 12, z.max() + 12
    h, w = int((z0 - z.min() + 12) / MM), int((x.max() - x0 + 12) / MM)
    yy, xx = np.mgrid[0:h, 0:w]
    q = np.stack([x0 + xx * MM, z0 - yy * MM], -1).reshape(-1, 2)
    a, b = np.c_[x, z][:-1], np.c_[x, z][1:]
    d = np.full(len(q), np.inf)
    for p, e in zip(a, b - a):
        u = np.clip(((q - p) @ e) / (e @ e), 0, 1)
        d = np.minimum(d, np.linalg.norm(q - p - u[:, None] * e, axis=1))
    img = 0.85 - 0.65 / (1 + np.exp((d.reshape(h, w) - 1.0) / 0.25))
    return np.clip(img + 0.02 * rng.normal(size=(h, w)), 0, 1), (x0, z0)


def centre_line(img, origin):
    """中心線の一番長い 1 本を mm で返す(左から右へ)。"""
    line = max(fs.apply(img, "lines_gauss", 0.2, 0.8)["cs"], key=len)
    line = line if line[0, 1] < line[-1, 1] else line[::-1]
    return np.c_[origin[0] + line[:, 1] * MM, origin[1] - line[:, 0] * MM][4:]                  # 自由な端(右)は切らない: 1 mm 欠けると固さが約 1 % 低く出る


def main():
    checks, rng = [], np.random.default_rng(3)
    wire = LG.cable_properties(source="example value", diameter_mm=2, bend_nmm2=STIFF, mass_g_per_m=MASS)

    # ---- 1. 机の端 ---- #
    over = 60.0
    r = LG.cable_shape(wire, 300, [dict(GRIP, point_mm=(over - 300, 0, 1))], elements=60, other_starts=0,
                       surfaces=[{"shape": "desk", "point_mm": (0, 0, 0), "up": (0, 0, 1), "out": (1, 0, 0)}])
    lift = np.diff(r["contacts"][0]["places_mm"]).max()
    drop = 1.0 - r["points_mm"][-1, 2]
    w = MASS * 9.80665e-6
    print("1. 机の端から %.0f mm: 手前で %.1f mm 浮く(式 %.1f)、先は %.4f mm 下がる(式 %.4f、端で固めると %.4f)"
          % (over, lift, 2 ** 0.5 * over, drop, (2 ** 1.5 / 24 + 1 / 8) * w * over ** 4 / STIFF, w * over ** 4 / 8 / STIFF))
    checks.append(abs(lift - 2 ** 0.5 * over) < 5 and abs(drop / ((2 ** 1.5 / 24 + 1 / 8) * w * over ** 4 / STIFF) - 1) < 0.01)

    # ---- 2. 実物の鋼の板 ---- #
    load, seen = [0, 0.098, 0.196, 0.294, 0.392, 0.490, 0.588], [89, 149, 195, 227, 251, 268, 281]

    def tip(young, f):
        strip = LG.cable_properties(source="Belendez et al. 2003", diameter_mm=0.4, bend_nmm2=young * 25 * 0.4 ** 3 / 12, mass_g_per_m=0.758 / 9.80665e-3,
                                    axial_n=young * 10)
        return -LG.cable_shape(strip, 400, [GRIP], forces=[{"at_mm": 400, "force_n": (0, 0, -f)}], elements=20, other_starts=0)["points_mm"][-1, 2]
    low, high = 1.5e5, 2.5e5
    for _ in range(12):
        mid = 0.5 * (low + high)
        low, high = (mid, high) if tip(mid, load[3]) > seen[3] else (low, mid)
    calc = [tip(mid, f) for f in load]
    print("2. 鋼の板: 0.294 N の 1 段から %.0f GPa。残り 6 段の差 %s mm" % (mid / 1000, " ".join("%+.1f" % (c - s) for c, s in zip(calc, seen))))
    checks.append(max(abs(c / s - 1) for c, s in zip(calc, seen)) < 0.02)

    # ---- 3. カメラの絵から固さ ---- #
    shape = LG.cable_shape(wire, 300, [GRIP], elements=40, other_starts=0)["points_mm"]
    img, origin = photo(shape, rng)
    line = centre_line(img, origin)
    m = LG.cable_stiffness_from_shape(line, mass_g_per_m=MASS, free_end=True, scale_error=0.002, checked_plain=True)
    print("3. 絵 %d x %d、中心線 %d 点 → 曲げの固さ %s ± %s N mm2(入れた値 %.0f)、ずれ %.3f mm"
          % (*img.shape, len(line), "%.0f" % m["bend_nmm2"] if m["bend_nmm2"] else m["why"], "%.0f" % m["bend_error"] if m["bend_nmm2"] else "-", STIFF, m["fit_rms_mm"]))
    checks.append(m["bend_nmm2"] is not None and abs(m["bend_nmm2"] / STIFF - 1) < 0.05)

    # ---- 4. 決まらない時 ---- #
    hidden = LG.cable_shape(wire, 300, [GRIP], forces=[{"at_mm": 150, "force_n": (0, 0, -0.05)}], elements=40, other_starts=0)["points_mm"]
    bad = LG.cable_stiffness_from_shape(hidden[:, [0, 2]] + 0.1 * rng.normal(size=(len(hidden), 2)), mass_g_per_m=MASS, free_end=True)
    s = np.linspace(-200, 300, 101)
    chain = np.c_[150 * np.arcsinh(s / 150), np.hypot(150, s)] + 0.1 * rng.normal(size=(101, 2))
    c = LG.cable_stiffness_from_shape(chain, mass_g_per_m=MASS, checked_plain=True)
    print("4. 隠れた重り → 固さ %s(%s)" % (bad["bend_nmm2"], bad["why"][0][:60]))
    print("   鎖の形 → 固さ %s(上の限り %.1f N mm2)、張力 %.5f ± %.5f N(真値 %.5f)"
          % (c["bend_nmm2"], c["bend_at_most_nmm2"], c["tension_n"], c["tension_error"], 150 * w))
    checks.append(bad["bend_nmm2"] is None and c["bend_nmm2"] is None and abs(c["tension_n"] / (150 * w) - 1) < 0.01)

    figs.save_table("strip", ["先の重り N", "測った下がり mm", "計算 mm"], [["%.3f" % f, "%d" % s, "%.1f" % c] for f, s, c in zip(load, seen, calc)],
                    title="cable_shape — 実物の鋼の板との比べ", caption="固さは 0.294 N の 1 段だけで決めた。測定 = Belendez ほか(2003)。")
    if figs.enabled():
        draw = np.repeat(img[:, :, None], 3, axis=2)
        fit = m["line_mm"]
        for x, z in fit:
            i, j = int(round((origin[1] - z) / MM)), int(round((x - origin[0]) / MM))
            if 0 <= i < img.shape[0] - 1 and 0 <= j < img.shape[1] - 1:
                draw[i:i + 2, j:j + 2] = (1.0, 0.45, 0.1)
        figs.save("fitted", draw, "電線の絵と、当てはめた線(橙)。")
    ok = all(bool(c) for c in checks)
    print("PASS" if ok else "FAIL", "(%d / %d)" % (sum(bool(c) for c in checks), len(checks)))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
