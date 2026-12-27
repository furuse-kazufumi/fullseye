"""目に見えない空気の温まりを背景のずれで測る(BOS)と、器の中の液体(抜ける・注ぐ・揺れる)。計算だけで、装置は要らない。"""
import numpy as np

import fullseye as fs


def warm_air():
    """30 度温かい空気を通した模様の画像を作り、そのずれから密度の谷を測り返す。"""
    r, c = np.mgrid[0:128, 0:128] - 64.0
    rho = fs.ledger.bos_density_from_temperature(293.15 + 30.0 * np.exp(-(r ** 2 + c ** 2) / (2 * 18.0 ** 2)))
    dots = np.asarray(fs.ledger.piv_synth_particles((128, 128), density=0.08, diameter_px=2.5, seed=0))
    setup = (6e-4, 0.05, 2.0, 6e-4)                                # 画素の大きさ、層の奥行き、背景までの距離、背景での画素 [m]
    seen = fs.ledger.bos_synth(dots, rho, *setup)
    found = fs.ledger.bos_measure(dots, seen["image"], *setup)["density_change_kg_m3"].min()
    true = rho.min() - rho[0].mean()
    print("ずれは最大 %.2f px、密度の谷 %.4f kg/m3(正解 %.4f)" % (seen["max_shift_px"], found, true))
    assert abs(found / true - 1.0) < 0.1


def vessels():
    """穴から抜ける時間、注いだ量、揺れの周期を液面の時系列から読み返す。"""
    drain = fs.ledger.tank_drain([0.0, 20.0], 0.3, 1e-4, 0.01)
    pour = fs.ledger.pour_from_tilt(np.linspace(0.0, 14.0, 29), 0.3, 0.1, 0.1, 0.06, 5.0)
    period = fs.ledger.slosh_modes(0.1, length_m=0.5)["period_s"][0]
    t = np.arange(500) * 0.02
    level = 0.1 + 0.004 * np.exp(-0.1 * t) * np.cos(2 * np.pi * t / period)
    read = fs.ledger.slosh_period_fit(level + np.random.default_rng(0).normal(0, 2e-4, t.size), 0.02, depth_m=0.1)
    print("空になるまで %.1f 秒、14 秒で注いだ量 %.2f L、揺れの周期 %.3f 秒(読み返し %.3f)"
          % (drain["drain_time_s"], 1e3 * pour["poured_m3"][-1], period, read["period_s"]))
    assert abs(read["period_s"] / period - 1.0) < 0.005 and read["linear"]


def main():
    warm_air()
    vessels()


if __name__ == "__main__":
    main()
