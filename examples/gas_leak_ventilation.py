"""換気のある作業室のガス漏れ: 検知器をどこに置けば何秒で鳴るか。計算だけで、装置は要らない。

上から見た 6 m × 4 m の部屋。左から右へ換気の風が抜け、配管から毎秒 0.2 g(高さ 1 m あたり)漏れる。室内の空気の乱れは、広がりの係数
0.01 m2/s で表す(分子の拡散の約千倍。部屋ごとに違うので、実際に使う時は測った値に替える)。
"""
import math

import numpy as np

import fullseye as fs

CELL, LEAK, SPREAD = 0.05, 0.2, 0.01               # 升 [m]、漏れ [g/s、高さ 1 m あたり]、広がりの係数 [m2/s]
SHAPE, PIPE = (80, 120), (40, 20)                  # 部屋(行、列)と漏れる所
ALARM = 0.25                                       # 鳴る濃さ [g/m3]
SENSORS = {"漏れの真上流 0.5 m": (40, 10), "風下 1.5 m": (40, 50), "風下 3 m": (40, 80), "風下 1.5 m・横へ 1 m": (60, 50)}


def leak(wind_m_s, seconds):
    source = np.zeros(SHAPE)
    source[PIPE] = LEAK / CELL ** 2
    return fs.ledger.scalar_transport_2d(np.zeros(SHAPE), (0.0, wind_m_s), SPREAD, CELL, seconds, source=source,
                                         boundary="open", n_frames=int(seconds) + 1)


def main():
    wind = 0.2
    r = leak(wind, 40.0)
    # 風下の濃さを、教科書の式(一様な風の中の線の源)と比べる
    x = 1.5
    formula = LEAK / math.sqrt(4 * math.pi * SPREAD * wind * x)
    got = r["frames"][-1][PIPE[0], PIPE[1] + int(round(x / CELL))]
    print("風下 1.5 m の濃さ %.3f g/m3(式 %.3f)" % (got, formula))
    assert abs(got / formula - 1.0) < 0.05
    # 出た量の帳尻: 漏れた量 = 部屋に残る量 + 換気で出た量
    kept, out = r["mass"][-1], r["mass_out_through_border"]
    print("40 秒で漏れた %.2f g = 残り %.2f g + 換気で出た %.2f g" % (r["mass_from_sources"], kept, out))
    assert abs(r["mass_from_sources"] - kept - out) < 1e-9
    first = {}
    for name, (row, col) in SENSORS.items():
        over = np.nonzero(r["frames"][:, row, col] > ALARM)[0]
        first[name] = float(r["times_s"][over[0]]) if over.size else None
        print("  %-22s %s" % (name, "鳴らない" if first[name] is None else "%.0f 秒で鳴る" % first[name]))
    assert first["風下 1.5 m"] < first["風下 3 m"] and first["漏れの真上流 0.5 m"] is None
    assert first["風下 1.5 m・横へ 1 m"] is None


if __name__ == "__main__":
    main()
