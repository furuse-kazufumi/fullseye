# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""robot_frames_error — カメラで見つけた部品を、ロボットの台から見た姿勢にし、手先で何 mm ずれるかを言う。

    py -3.11 examples/robot_frames_error.py

手先にカメラを付けた 6 軸の腕(計算で作った場面)。

1. 校正板を 12 の姿勢から見て、カメラと手先の関係を出す(``frame_hand_eye``)。
2. 部品の印の点を 1 枚の画像から見て、部品の姿勢を出す(``frame_from_marks``)。
3. 台 → 手先 → カメラ → 部品 を木にまとめ、部品を台から見た姿勢と、誤差の合計、一番効く姿勢を答える(``frame_lookup``)。
4. 真値と比べ、誤差の見積もりは同じ誤差を 20,000 回ふって確かめる。
5. 腕が動いている間に撮った時は、時刻から手先の姿勢を補間する。記録の外の時刻は断る。

誤差の大きさ(腕 0.05 mm・0.01 度など)は例のための仮の値で、特定の機種の公表値ではない。
"""
from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation

import fullseye as fs


def rigid(angles_deg, xyz_mm):
    T = np.eye(4)
    T[:3, :3] = Rotation.from_euler("xyz", angles_deg, degrees=True).as_matrix()
    T[:3, 3] = xyz_mm
    return T


def shaken(T, sd_mm, sd_deg, rng):
    """姿勢に、軸ごとの標準偏差が sd の誤差を足す。"""
    out = T.copy()
    out[:3, :3] = Rotation.from_rotvec(np.radians(sd_deg) * rng.normal(size=3)).as_matrix() @ T[:3, :3]
    out[:3, 3] += sd_mm * rng.normal(size=3)
    return out


def main():
    rng = np.random.default_rng(4)
    K = np.array([[1800.0, 0, 640], [0, 1800, 480], [0, 0, 1]])
    hand_camera = rigid([1, -2, 90], [40, -15, 60])            # 真値: カメラを手先から
    base_board = rigid([0, 0, 10], [600, 0, 0])                # 真値: 板を台から
    base_part = rigid([0, 0, 35], [620, 80, 20])               # 真値: 部品を台から
    look = rigid([180, 0, 0], [600, 40, 450])                  # 撮る時の手先

    # 1. 手先とカメラの関係
    hands = [look @ rigid(rng.uniform(-25, 25, 3), rng.uniform(-60, 60, 3)) for _ in range(12)]
    cameras = [np.linalg.inv(base_board) @ h @ hand_camera for h in hands]          # カメラを板から
    mm = dict(layout="matrix", unit="mm")
    hand_eye = fs.frame_hand_eye(
        [fs.frame_pose(shaken(h, 0.05, 0.01, rng), of="hand", seen_from="base", **mm) for h in hands],
        [fs.frame_pose(shaken(c, 0.10, 0.02, rng), of="camera", seen_from="board", **mm) for c in cameras],
        camera="camera", mounted_on="hand", unit="mm")
    print("hand-eye calibration: %d pairs, left over %.2f mm and %.3f deg" % (
        len(hands), hand_eye["residual_rms_length"], hand_eye["residual_rms_deg"]))

    # 2. 部品
    marks = np.array([[x, y, z] for x in (-30, 30) for y in (-20, 20) for z in (0, 15)], float)
    camera_part = np.linalg.inv(look @ hand_camera) @ base_part
    uv = fs.project_points(marks, K, camera_part[:3, :3], camera_part[:3, 3])[0]
    found = fs.frame_from_marks(marks, uv + rng.normal(0, 0.1, uv.shape), K, uv_order="column_row", of="part",
                                seen_from="camera", unit="mm", pixel_sd=0.1)

    # 3. 木にまとめる。腕の誤差だけは手で書き(軸ごとの標準偏差)、ほかは測った誤差がついている
    poses = [
        fs.frame_pose(look, of="hand", seen_from="base", sd_axis_length=0.05, sd_axis_deg=0.01, **mm),
        hand_eye,
        found,
    ]
    tree = fs.frame_tree(poses, unit="mm")
    part = fs.frame_lookup(tree, of="part", seen_from="base")
    print("path                :", " -> ".join(part["path"]))
    print("part seen from base : %s mm, turned %.2f deg about z" % (
        np.round(part["matrix"][:3, 3], 2), fs.frame_pose_as(part, "translation_euler", unit="mm", order="xyz",
                                                            angle_unit="deg")[5]))
    print("off from the truth  : %.2f mm" % np.linalg.norm(part["matrix"][:3, 3] - base_part[:3, 3]))
    print("expected error      : %.2f mm, %.3f deg" % (part["sd_total_length"], part["sd_total_deg"]))
    for row in part["by_link"]:
        print("   %-6s from %-6s  : %.2f mm, %.3f deg" % (row["of"], row["seen_from"], row["sd_total_length"], row["sd_total_deg"]))
    print("largest part        : %s seen from %s" % part["main_link_length"])

    # 4. 同じ誤差をふって確かめる
    off = []
    errors = [rng.multivariate_normal(np.zeros(6), p["covariance"], 20_000) for p in poses]
    for k in range(20_000):
        T = np.eye(4)
        for p, e in zip(poses, errors):
            step = p["matrix"].copy()
            step[:3, :3] = Rotation.from_rotvec(e[k, 3:]).as_matrix() @ step[:3, :3]
            step[:3, 3] += e[k, :3]
            T = T @ step
        off.append(T[:3, 3] - part["matrix"][:3, 3])
    measured = float(np.sqrt((np.array(off) ** 2).sum(1).mean()))
    print("20,000 random trials: %.2f mm" % measured)

    # 誤差を言わない姿勢が 1 つあれば、合計は「不明」
    silent = fs.frame_pose(hand_eye["matrix"], of="camera", seen_from="hand", **mm)
    unknown = fs.frame_lookup(fs.frame_tree([poses[0], silent, poses[2]], unit="mm"), of="part", seen_from="base")
    print("one error not given :", unknown["sd_total_length"], "- the rest alone %.2f mm" % unknown["known_sd_total_length"])

    # 5. 動いている腕: 0.1 秒ごとの記録
    record = [fs.frame_pose(look @ rigid([0, 0, 30 * t], [200 * t, 0, 0]), of="hand", seen_from="base", layout="matrix",
                            unit="mm", time=t) for t in (0.0, 0.1, 0.2)]
    moving = fs.frame_tree(record + poses[1:], unit="mm", root="base")
    at = fs.frame_lookup(moving, of="hand", seen_from="base", time=0.13)
    print("hand at 0.13 s      :", np.round(at["matrix"][:3, 3], 2), "mm")
    refused = ""
    try:
        fs.frame_lookup(moving, of="part", seen_from="base", time=0.25)
    except ValueError as exc:
        refused = str(exc)
        print("at 0.25 s           :", refused)
    ok = abs(measured / part["sd_total_length"] - 1) < 0.03 and unknown["sd_total_length"] is None and "outside" in refused
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
