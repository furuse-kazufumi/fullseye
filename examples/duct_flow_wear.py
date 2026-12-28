"""流路の断面の写真から、詰まりと摩耗で流量がどれだけ変わるかを見る。写真は合成。

灰色の写真 → ``threshold_sub_pix`` で壁の線 → ``duct_flow`` で同じ圧力の時の流量。冷却の溝(幅 2 mm、深さ 1 mm)に付いた
深さ 0.15 mm の汚れは断面積を 13 % しか減らさないのに、流量は 33 % 落ちる。面積でなく流量で合否を決められる。
"""
import numpy as np
from scipy import ndimage

import fullseye as fs

UM = 20e-6                                                              # 1 画素 20 um
WATER = {"viscosity_pa_s": 1.0e-3, "density_kg_m3": 998.0, "pressure_gradient_pa_m": 2000.0}    # 長さ 0.1 m で 200 Pa


def photo(deposit_mm=0.0, wear_mm=0.0, seed=0):
    """溝の断面の写真。流体 0.8、金属 0.2。底の汚れは真ん中が厚く、摩耗は角を丸く広げる。"""
    k = 6                                                               # 1 画素を 6 x 6 に分けて平均する
    y, x = (np.mgrid[0:90 * k, 0:140 * k] + 0.5) / k * UM * 1e3         # mm
    x, y = x - 1.4, y - 0.4
    w = wear_mm
    dx, dy = np.abs(x) - (1.0 + w) + 0.1, np.abs(y - 0.5) - (0.5 + w) + 0.1
    fluid = np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) < 0.1        # 角の丸み 0.1 mm
    fluid &= y < 1.0 + w - deposit_mm * (1 - 0.3 * x ** 2)
    grey = 0.2 + 0.6 * fluid.reshape(90, k, 140, k).mean((1, 3))
    return ndimage.gaussian_filter(grey, 0.8) + np.random.default_rng(seed).normal(0, 0.01, (90, 140))


def flow(img):
    wall = fs.apply(img, "threshold_sub_pix", 0.5, 0.5, device="cpu")   # しきい値は 0.2 + 0.5 * 0.5 = 0.45
    return fs.ledger.duct_flow(None, UM, outline=wall, **WATER)


def main():
    rows = []
    for name, change in (("新品", {}), ("汚れ 0.15 mm", {"deposit_mm": 0.15}), ("摩耗 0.05 mm", {"wear_mm": 0.05})):
        img = photo(**change) - 0.05                                    # 流体と金属の真ん中の明るさを 0.45 に合わせる
        r = flow(img)
        fine = fs.ledger.duct_flow(img > 0.45, UM, **WATER)
        rows.append((r["area_m2"], r["flow_rate_m3_s"]))
        print("%-12s 断面 %.3f mm2(%+5.1f %%)、流量 %.1f ml/min(%+5.1f %%)、レイノルズ数 %.0f、画素のままの壁では %.1f ml/min"
              % (name, 1e6 * r["area_m2"], 100 * (r["area_m2"] / rows[0][0] - 1), 6e7 * r["flow_rate_m3_s"],
                 100 * (r["flow_rate_m3_s"] / rows[0][1] - 1), r["reynolds_number"], 6e7 * fine["flow_rate_m3_s"]))
        assert r["laminar"]
    again = [flow(photo(seed=s) - 0.05)["flow_rate_m3_s"] for s in range(1, 6)]
    spread = float(np.ptp(again)) / rows[0][1]
    print("同じ溝を撮り直した時の流量のばらつき %.2f %%(5 枚の幅)" % (100 * spread))
    area, q = (1 - rows[1][k] / rows[0][k] for k in (0, 1))
    assert spread < 0.01 and q > 2 * area > 0

    # 汚れた所が一部だけの管: 抵抗は長さで足す
    clean, dirty = (WATER["pressure_gradient_pa_m"] / rows[k][1] for k in (0, 1))
    whole = 1 / (0.8 + 0.2 * dirty / clean)
    print("長さの 2 割だけが汚れた流路では、流量は %+.1f %%" % (100 * (whole - 1)))


if __name__ == "__main__":
    main()
