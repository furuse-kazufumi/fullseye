# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""事例: 部品の形から計算した応力を、写真 2 枚の測定と比べる(新規 op ``cad_solve_stress``・``cad_compare_photo``)。

    py -3.11 examples_3d/cad_stress_photo.py

【この例が示すこと】
1. **形・固定・荷重 → 応力** —— 穴のあるアルミの板を左右に引く。穴の縁は幅の平均の約 3.2 倍。網の粗さの目安と反力も一緒に見る。
2. **正しい計算** —— 計算した変位で荷重前の写真を動かし、実物の写真と同じ測定に通すと、違いは雑音の線を超えない。
3. **わざと間違えた固定** —— 左の端を半分だけ固定した計算は、左側に違いが出て見つかる。
4. **確かめられない事** —— 荷重の測定値が無ければ、応力の大きさは確かめられない(理由が返る)。穴の縁から 1 mm(20 画素)以内も比べない。

【限り】写真は合成。「実物」の変位は計算の op とは別の道(穴の縁の条件を厳密に満たす級数)で作る。
STEP ファイルから始める時は、最初に ``cad_read_step`` で読み、単位と外形の寸法を図面と比べる(任意の依存 cascadio)。この例では ``--step 部品.step``。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import examplefig as figs     # noqa: E402
import fullseye as fs          # noqa: E402

LG = fs.ledger
RADIUS, HALF_W, HALF_L, THICK = 5.0, 20.0, 50.0, 4.0              # mm
YOUNG, POISSON, PULL = 70e3, 0.33, 100.0                          # MPa
MM, SHAPE = 0.05, (800, 1000)                                     # 1 画素の mm、写真の大きさ
ORIGIN = ((SHAPE[1] - 1) / 2, (SHAPE[0] - 1) / 2)


def real_part():
    """板の厳密に近い平面の解: 複素数の級数。穴の縁は級数の形だけで力ゼロ、外の縁は最小二乗。変位(mm)を返す関数を返す。"""
    n = np.arange(-39, 40, 2)
    scale = (np.hypot(HALF_W, HALF_L) / RADIUS) ** -np.maximum(np.abs(n) - 1.0, 0)

    def stresses(z):                                              # 項ごとの sx, sy, sxy(穴の半径 = 1)
        p1, p2 = n * z[:, None] ** (n - 1.0), n * (n - 1.0) * z[:, None] ** (n - 2.0)
        s1 = n * z[:, None] ** (-n - 1.0) - p2 / z[:, None] + p1 / z[:, None] ** 2     # psi = -sum c z^-n - phi'/z
        a, b = 2 * p1.real, np.conj(z)[:, None] * p2 + s1
        return (a - b.real) * scale, (a + b.real) * scale, b.imag * scale
    L, W = HALF_L / RADIUS, HALF_W / RADIUS
    t = (np.arange(200) + 0.5) / 200
    side, top = stresses(L + 1j * W * t), stresses(L * t + 1j * W)
    A = np.vstack([side[0], side[2], top[1], top[2]])
    c = np.linalg.lstsq(A, np.r_[np.full(200, PULL), np.zeros(600)], rcond=None)[0] * scale

    def move(x, y):
        z = (x + 1j * y).astype(complex) / RADIUS
        phi, d1, back = np.zeros_like(z), np.zeros_like(z), np.zeros_like(z)
        for k, ck in zip(n, c):
            phi += ck * z ** float(k)
            d1 += ck * k * z ** float(k - 1)
            back -= ck * z ** float(-k)
        w = RADIUS * ((3 - POISSON) / (1 + POISSON) * phi - z * np.conj(d1) - np.conj(back - d1 / z)) * (1 + POISSON) / YOUNG
        return w.real, w.imag
    return move


def photographs(move, rng):
    """荷重前と荷重中の写真。模様は 2 倍の細かさで描き、平均して画素にする。"""
    pad = 16
    s = ndi.gaussian_filter(rng.standard_normal((2 * (SHAPE[0] + 2 * pad), 2 * (SHAPE[1] + 2 * pad))), 3.6)
    s = ndi.spline_filter(0.5 + 0.45 * np.tanh(2 * s / s.std()), 5)
    gx, gy = np.meshgrid(np.linspace(-26, 26, 521), np.linspace(-21, 21, 421))
    r = np.maximum(np.hypot(gx, gy), 1e-3)
    k = np.maximum(0.8 * RADIUS / r, 1)                           # 穴の中では使わない値
    table = [ndi.spline_filter(t / MM, 3) for t in move(np.where(r > 1e-3, gx, 1e-3) * k, gy * k)]
    yy, xx = np.mgrid[0:SHAPE[0], 0:SHAPE[1]].astype(float)
    out = [np.zeros(SHAPE), np.zeros(SHAPE)]
    for dy in (-0.25, 0.25):
        for dx in (-0.25, 0.25):
            for img, loaded in zip(out, (False, True)):
                px, py = xx + dx, yy + dy
                for _ in range(6 if loaded else 0):
                    at = [((py - ORIGIN[1]) * MM + 21) / 0.1, ((px - ORIGIN[0]) * MM + 26) / 0.1]
                    u, v = (ndi.map_coordinates(t, at, order=3, prefilter=False, mode="nearest") for t in table)
                    px, py = xx + dx - u - 0.37, yy + dy - v + 0.21   # 小さなカメラのずれ
                v = ndi.map_coordinates(s, [(py + pad + 0.5) * 2 - 0.5, (px + pad + 0.5) * 2 - 0.5], order=5, prefilter=False, mode="mirror")
                img += np.where(np.hypot(px - ORIGIN[0], py - ORIGIN[1]) * MM >= RADIUS, v, 0.05) / 4
    return [a + 0.01 * rng.standard_normal(SHAPE) for a in out]


def picture(rows):
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    font = figs._japanese_font_path(fail_closed=False)
    if font:
        from matplotlib import font_manager
        font_manager.fontManager.addfont(str(font))
        plt.rcParams["font.family"] = font_manager.FontProperties(fname=str(font)).get_name()
    plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(2, 3, figsize=(16, 9.4), constrained_layout=True)
    x, y = np.meshgrid((np.arange(SHAPE[1]) - ORIGIN[0]) * MM, (np.arange(SHAPE[0]) - ORIGIN[1]) * MM)
    from scipy.interpolate import LinearNDInterpolator
    for a, (title, calc, r) in zip(ax, rows):
        vm = LinearNDInterpolator(calc["nodes_mm"][:, :2], calc["von_mises_mpa"])(x, y)
        d = r["stress_difference_mpa"]
        for k, (m, t) in enumerate(((np.where(np.hypot(x, y) >= RADIUS, vm, np.nan), "形からの計算 [MPa]\n" + title), (r["stress_photo_mpa"], "写真 2 枚からの測定 [MPa]"),
                                    (d, "違い(測定 - 計算)[MPa]\n" + ("写真で見える違いがある" if r["difference_seen"] else "雑音の線を超える違いは無い")))):
            h = a[k].imshow(m, origin="lower", extent=(x.min(), x.max(), y.min(), y.max()), **(dict(vmin=0, vmax=300) if k < 2 else dict(cmap="RdBu_r", vmin=-50, vmax=50)))
            a[k].set_title(t)
            a[k].set_facecolor("0.85")
            a[k].set_xlabel("mm")
            fig.colorbar(h, ax=a[k], shrink=0.8)
    fig.suptitle("穴のあるアルミの板を左右に 100 MPa で引く(写真は合成)。灰色 = 比べない所(穴と、縁から 1 mm)")
    fig.canvas.draw()
    rgb = np.asarray(fig.canvas.buffer_rgba())[..., :3].copy()
    plt.close(fig)
    return rgb


def read_step(path) -> None:
    """The part of a STEP file: its unit and outer size, to compare with the drawing before anything is calculated."""
    from cadstress import cad_read_step
    part = cad_read_step(path)
    volume = part["volume_mm3"]
    volume_text = "unavailable" if volume is None else f"{volume:.1f} mm³"
    print(f"STEP read by {part['backend']}. Unit {part['unit_in_file']}, size {part['size_mm']} mm, volume {volume_text}, bodies {part['bodies']}")
    for line in part["warnings"]:
        print("Warning:", line)


def main() -> int:
    checks = []
    t = np.linspace(0, 2 * np.pi, 73)[:-1]
    plate = {"outline_mm": [(-HALF_L, -HALF_W), (HALF_L, -HALF_W), (HALF_L, HALF_W), (-HALF_L, HALF_W)],
             "holes_mm": [RADIUS * np.column_stack([np.cos(t), np.sin(t)])], "thickness_mm": THICK}
    pull = [{"where": {"low_mm": (HALF_L, None, None)}, "force_n": (PULL * 2 * HALF_W * THICK, 0, 0)}]
    pin = {"where": {"high_mm": (-HALF_L, -HALF_W, None)}, "move_mm": (None, 0, None)}
    material = {"young_mpa": YOUNG, "poisson": POISSON}
    right = LG.cad_solve_stress(plate, **material, supports=[{"where": {"high_mm": (-HALF_L, None, None)}, "move_mm": (0, None, None)}, pin], loads=pull)
    wrong = LG.cad_solve_stress(plate, **material, supports=[{"where": {"low_mm": (None, 0, None), "high_mm": (-HALF_L, None, None)}, "move_mm": (0, None, None)}, pin], loads=pull)
    p = right["peak"]
    print("1. 計算の種類 %s。最大 %.1f MPa(平面の解 324.8)、要素の食い違い %.1f %%、細かくした時の動き %+.1f %%、反力の合計 %.0f N"
          % (right["method"], p["von_mises_mpa"], p["disagreement_percent"], p["change_percent"], right["reactions_n"].sum(0)[0]))
    checks += [abs(p["von_mises_mpa"] / 324.824 - 1) < 0.01, abs(right["reactions_n"].sum(0)[0] + 16000) < 0.01]

    before, after = photographs(real_part(), np.random.default_rng(0))
    x, y = np.meshgrid((np.arange(SHAPE[1]) - ORIGIN[0]) * MM, (np.arange(SHAPE[0]) - ORIGIN[1]) * MM)
    region = np.hypot(x, y) >= RADIUS
    rows = []
    for k, (title, calc) in enumerate((("固定が正しい", right), ("わざと間違えた計算(左の端を半分だけ固定)", wrong)), 2):
        r = LG.cad_compare_photo(before, after, calc, mm_per_px=MM, origin_px=ORIGIN, region=region, noise_pairs=4)
        print("%d. %s: 最大の違い %.1f(線 %.1f)→ %s、ひずみの比 %.4f ± %.4f" % (k, title, r["largest_difference"], r["limit"], "見える" if r["difference_seen"] else "見えない", r["strain_ratio"], r["strain_ratio_noise"]))
        checks.append(r["difference_seen"] == (calc is wrong))
        rows.append((title, calc, r))
    r = rows[0][2]
    print("4. 応力の大きさを確かめたか: %s(%s)" % (r["stress_size_checked"], r["stress_size_reason"]))
    checks.append(not r["stress_size_checked"])
    if figs.enabled():
        figs.save("compare", picture(rows), "計算 / 写真の測定 / 違い。下段はわざと固定を間違えた計算。")
    ok = all(bool(c) for c in checks)
    print("PASS" if ok else "FAIL", "(%d / %d)" % (sum(bool(c) for c in checks), len(checks)))
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--step":
        read_step(sys.argv[2])
        raise SystemExit(0)
    raise SystemExit(main())
