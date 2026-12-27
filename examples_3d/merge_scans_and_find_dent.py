"""事例: 2 方向のスキャンを 1 つにまとめ、CAD から離れた所(へこみ)を見つけ、どのスキャンの何番目の点かまで戻す (metrology).

60 x 40 x 20 mm の箱を左右から 1 回ずつ測った点群を作る(まわりに台と雑音がある)。上の面には深さ 0.8 mm の
丸いへこみを置く。やることは 5 つ:

1. ``cloud_merge`` — 2 つを 1 つに。どちらから来たかは ``source``、元の番号は ``index`` に残る。
2. ``cloud_select_in`` — 箱のまわりだけを切り出す(台の大部分が落ちる)。
3. ``cloud_select_near`` — CAD のメッシュから 1.5 mm 以内の点だけにする(残った台の縁と雑音が落ちる)。
4. ``cloud_features`` の ``mesh_distance`` — 点ごとに CAD の面までの距離を測り、一番深い所を見る。
5. ``cloud_take`` と ``cloud_points`` — その点だけを、座標を受ける他の関数へ渡す。

検証(GT): へこみの深さ 0.8 mm と中心 (12, -5)。元のスキャンの同じ番号の点と座標が一致すること。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

import cloudio
import cloudsel

SIZE = np.array([60.0, 40.0, 20.0])
DENT, RADIUS, DEPTH = np.array([12.0, -5.0]), 6.0, 0.8


def cad():
    """箱のメッシュ(頂点 8、三角形 12)。底が z = 0。"""
    v = np.array([(x, y, z) for x in (-.5, .5) for y in (-.5, .5) for z in (0, 1)]) * SIZE
    f = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
                  (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
    return v, f


def scan(side, seed):
    """片側(side = -1 左、+1 右)から見えた点: 上の面、その側の側面、台、雑音。"""
    r = np.random.default_rng(seed)
    top = np.column_stack([(r.random((9000, 2)) - .5) * SIZE[:2], np.full(9000, SIZE[2])])
    away = np.linalg.norm(top[:, :2] - DENT, axis=1) / RADIUS
    top[:, 2] -= DEPTH * np.where(away < 1, (1 + np.cos(np.pi * np.minimum(away, 1))) / 2, 0)
    wall = np.column_stack([np.full(3000, side * SIZE[0] / 2), (r.random(3000) - .5) * SIZE[1], r.random(3000) * SIZE[2]])
    table = np.column_stack([(r.random((12000, 2)) - .5) * 200, np.zeros(12000)])
    table = table[(np.abs(table[:, :2]) > SIZE[:2] / 2).any(1)]
    p = np.vstack([top, wall, table]) + r.normal(0, .02, (12000 + len(table), 3))
    p = np.vstack([p, (r.random((200, 3)) - [.5, .5, 0]) * [80, 60, 40]])
    return cloudio.cloud_make(p[r.permutation(len(p))], unit="mm")


def main():
    left, right = scan(-1, 1), scan(1, 2)
    both = cloudio.cloud_merge(left, right)
    print("1. merged: %d + %d points" % (len(left["points"]), len(right["points"])))

    around = cloudsel.cloud_select_in(both, box=(-33, -23, -1, 33, 23, 23))
    print("2. inside the box: %d (%.0f %% dropped)" % (len(around["points"]), 100 * around["dropped_share"]))

    part = cloudsel.cloud_select_near(around, cad(), distance=1.5)
    part = cloudsel.cloud_select(part, "z > 1")          # what is left of the table along the lower edge
    print("3. on the part: %d" % len(part["points"]))

    off = cloudsel.cloud_features(part, "mesh_distance", reference={"mesh": cad()})["mesh_distance"]
    inside = np.linalg.norm(cloudio.cloud_points(part)[:, :2] - DENT, axis=1) < RADIUS
    rough = 1.4826 * np.median(off)                      # the distance of good points is only the noise of the scanner
    dent = cloudio.cloud_take(part, off > 10 * rough)
    dent = cloudsel.cloud_select(dent, "neighbor_distance < 1")      # single stray points are not a dent
    xyz = cloudio.cloud_points(dent)
    centre, depth = (xyz[:, :2].min(0) + xyz[:, :2].max(0)) / 2, np.sort(off[inside])[-20:].mean()
    print("4. dent: %d points, centre (%.1f, %.1f), depth %.2f mm (true: (12, -5), 0.80)" % (len(xyz), *centre, depth))

    source, index = dent["attributes"]["source"], dent["index"]
    same = all(np.array_equal(c["points"][index[source == k]], xyz[source == k]) for k, c in enumerate((left, right)))
    print("5. from the left scan %d, from the right %d; rows of the scans found again: %s"
          % ((source == 0).sum(), (source == 1).sum(), same))

    assert same and np.abs(centre - DENT).max() < 0.5 and abs(depth - DEPTH) < 0.06
    print("PASS dent found: centre off by %.2f mm, depth off by %.3f mm" % (np.abs(centre - DENT).max(), abs(depth - DEPTH)))


if __name__ == "__main__":
    main()
