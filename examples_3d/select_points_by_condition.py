"""事例: 部品トレイの点群から「平らで赤い、長さ 30〜50 mm の部品」だけを条件の文で選び、値を全部付けたまま書き出す (segmentation).

傾いたトレイの上に、赤い板 2 枚・青い板 1 枚・赤い球 1 個を置き、宙に浮いた雑音の点を散らした 3-D スキャンを作る
(色と強度つき、置いた物の番号 = 真値)。やることは 5 つ:

1. ``cloud_remove_outliers`` — 近くの点までの距離が中央値から大きく外れる点(浮いた雑音)を落とす。
2. ``cloud_select`` に ``"height > 1.5"`` — トレイの面からの高さで選ぶ(面は ransac_plane で求める)。
3. ``euclidean_cluster`` で塊に分け、番号を点群の値として持たせる。
4. ``cloud_select_groups`` に条件の文 — 塊ごとの長さ・厚み・平均の色で部品を選ぶ。落ちた塊には理由が付く。
5. ``cloud_write`` / ``cloud_read`` — 色・強度・塊の番号・元の行の番号を 1 つも落とさずに往復する。

検証(GT): 残った点が、置いた赤い板 2 枚の点と一致する割合(取り出した点の正しさと、取りこぼし)。
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

import cloudio
import cloudsel
import ransac_fit
import segment3d


def scene(seed=0):
    """点群(mm)と、置いた物の番号(0 トレイ、1・2 赤い板、3 青い板、4 赤い球、5 浮いた雑音)。"""
    r = np.random.default_rng(seed)

    def plate(n, x, y, long, wide, turn):
        q = (r.random((n, 2)) - 0.5) * [long, wide]
        c, s = np.cos(turn), np.sin(turn)
        return np.column_stack([q @ [[c, s], [-s, c]] + [x, y], np.full(n, 4.0)])

    ball = r.normal(size=(1500, 3))
    ball = ball / np.linalg.norm(ball, axis=1)[:, None] * 12
    parts = [np.column_stack([r.random((30000, 2)) * 200, np.zeros(30000)]),
             plate(3000, 50, 50, 40, 20, 0.4), plate(3000, 140, 60, 40, 20, -0.9), plate(3000, 60, 140, 40, 20, 1.2),
             np.column_stack([ball[:, :2], np.abs(ball[:, 2])]) + [145, 145, 2],
             r.random((300, 3)) * [200, 200, 60] + [0, 0, 20]]
    truth = np.repeat(np.arange(6), [len(p) for p in parts])
    paint = np.array([(.6, .6, .6), (.8, .1, .1), (.8, .1, .1), (.1, .2, .8), (.8, .1, .1), (.5, .5, .5)])
    p = np.vstack(parts) + r.normal(0, 0.05, (len(truth), 3))
    a = np.radians(12)                                 # the tray is not level
    tilt = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    color = np.clip(paint[truth] + r.normal(0, 0.03, (len(truth), 3)), 0, 1)
    o = r.permutation(len(truth))
    return cloudio.cloud_make((p @ tilt.T)[o], colors=np.rint(color * 255).astype(np.uint8)[o], unit="mm",
                              attributes={"intensity": r.random(len(truth)).astype(np.float32)}), truth[o]


def main():
    cloud, truth = scene()

    clean = cloudsel.cloud_remove_outliers(cloud, 10)
    lost = ~clean["keep"]
    print("1. stray points: %.1f %% of the real strays removed, %.2f %% of the others"
          % (100 * lost[truth == 5].mean(), 100 * lost[truth != 5].mean()))

    plane = ransac_fit.ransac_plane(clean["points"], 0.3)[0]
    normal = plane["normal"] * np.sign(plane["normal"][2])
    abcd = (*normal, plane["d"] * np.sign(plane["normal"][2]))
    above = cloudsel.cloud_select(clean, "height > 1.5", reference={"plane": abcd})
    print("2. above the tray: %d of %d points; first reason: %s"
          % (len(above["points"]), len(clean["points"]), above["reasons"][0]))

    labels = segment3d.euclidean_cluster(above["points"], 3.0, min_size=100)
    parts = cloudio.cloud_make(above, attributes={"label": labels})
    table = cloudsel.cloud_groups(parts, ["label", "points", "length", "breadth", "thickness", "red", "blue"],
                                  none=-1)                # euclidean_cluster counts from 0
    print("3. parts:")
    for k in range(len(table["label"])):
        print("   %d: %4d points, %.1f x %.1f x %.1f mm, red %.2f, blue %.2f" % tuple(v[k] for v in table.values()))

    want = "length in [30, 50] and thickness < 2 and red > 0.5"
    red = cloudsel.cloud_select_groups(parts, want, none=-1)
    print("4. %s: groups %s" % (want, red["groups"].tolist()))
    for g, why in zip(red["dropped_groups"], red["reasons"]):
        print("   without %d: %s" % (g, why))

    path = os.path.join(tempfile.mkdtemp(prefix="select_points_"), "red_plates.ply")
    cloudio.cloud_write(red, path)
    back = cloudio.cloud_read(path)
    same = all(np.array_equal(back[k], red[k]) for k in ("points", "colors", "index")) and all(
        np.array_equal(back["attributes"][k], v) for k, v in red["attributes"].items())
    print("5. written and read again: every value %s (%s)" % ("the same" if same else "DIFFERENT",
                                                             ", ".join(["index", "colors", *back["attributes"]])))

    wanted = np.flatnonzero((truth == 1) | (truth == 2))
    right = np.isin(red["index"], wanted).mean()
    found = np.isin(wanted, red["index"]).mean()
    assert lost[truth == 5].mean() > 0.9 and lost[truth != 5].mean() < 0.01
    assert len(red["groups"]) == 2 and right > 0.999 and found > 0.98 and same
    print("PASS selecting by conditions: %.2f %% of the selected points are red plates, %.2f %% of the plates found"
          % (100 * right, 100 * found))


if __name__ == "__main__":
    main()
