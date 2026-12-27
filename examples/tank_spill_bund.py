"""薬液タンクが破れた時、防液堤の中をどう広がるか: 液が堤に届く時刻と、堤の壁で盛り上がる高さ。計算だけで、装置は要らない。

12 m × 8 m の堤の中で、2.6 m 四方・深さ 0.3 m の液(約 2 m3)が一度に放たれる。堤の床は排水側へ 100 分の 1 下がる。計算は床の摩擦と液の
粘りを入れないので、実際より速く、高めに出る(堤の高さを決めるには安全側)。
"""
import numpy as np

import fullseye as fs

CELL = 0.1
SHAPE = (80, 120)


def main():
    rows, cols = np.mgrid[0:SHAPE[0], 0:SHAPE[1]]
    depth = np.zeros(SHAPE)
    depth[27:53, 20:46] = 0.3
    bed = 0.01 * CELL * (SHAPE[1] - 1 - cols)
    r = fs.ledger.shallow_water_2d(depth, CELL, 8.0, bed_m=bed, n_frames=81)
    volume = r["conserved"]["volume_m3"]
    print("液の量 %.3f m3(8 秒後 %.3f m3)" % (volume[0], volume[-1]))
    assert abs(volume[-1] / volume[0] - 1.0) < 1e-9
    walls = {"近い壁(左)": (slice(None), 0), "横の壁": (0, slice(None)), "排水側の壁(右)": (slice(None), -1)}
    first, high = {}, {}
    for name, (row, col) in walls.items():
        at = r["depth_m"][:, row, col].max(axis=1)
        first[name], high[name] = r["times_s"][np.nonzero(at > 0.01)[0][0]], at.max()
        print("  %-10s 液が届く %.1f 秒、いちばん高い所 %.0f mm" % (name, first[name], 1e3 * high[name]))
    level = volume[0] / (SHAPE[0] * SHAPE[1] * CELL ** 2)
    print("静かに溜まった時の平均の深さは %.0f mm。壁では、その %.1f 倍まで上がる" % (1e3 * level, max(high.values()) / level))
    assert first["近い壁(左)"] < first["排水側の壁(右)"] and max(high.values()) > 2 * level


if __name__ == "__main__":
    main()
