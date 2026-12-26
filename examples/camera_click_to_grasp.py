# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""camera_click_to_grasp — 画像の部品をクリック → 立体の位置と向き → カメラの画像に重ねて確かめる。

    py -3.11 examples/camera_click_to_grasp.py [出力.png]

ロボットの上の深度カメラ(広角、樽型のゆがみつき)が台の上の部品を見ている。人が画像の 1 画素をクリックする。

1. その画素の部品の番号を読み、同じ番号の画素の深さから、上の面の位置と向きを出す(``view_region_to_points``)。
2. その位置と 3 本の軸を同じカメラで画像へ写し直して描く(``view_points_to_pixels``)。軸が部品に乗っていれば正しい。
3. 同じ所をもう一度クリックすると、奥の部品へ移る(``view_ray_hits``)。

位置と向きは雑音つきの深さ画像だけから出し、場面を作った時の真値と比べる。真値は計算には使わない。長さは m。
"""
from __future__ import annotations

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import camview as cv  # noqa: E402
import render3d  # noqa: E402

NOISE = 0.001                                                    # 深さの雑音の標準偏差 [m]


def turn(deg):
    a = np.radians(deg)
    return np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1.0]])


def scene():
    """台(番号 1)と部品 3 つ。部品の番号は 10, 20, 30。"""
    return [
        {"id": 1, "name": "table", "plane": {"point": [0, 0, 0], "normal": [0, 0, 1]}, "color": (0.75, 0.74, 0.70)},
        {"id": 10, "name": "block", "box": {"center": [0.05, 0.02, 0.03], "size": [0.16, 0.07, 0.06], "R": turn(35)},
         "color": (0.90, 0.52, 0.20)},
        {"id": 20, "name": "can", "cylinder": {"center": [-0.14, -0.06, 0.05], "axis": [0, 0, 1], "radius": 0.035, "height": 0.10},
         "color": (0.30, 0.55, 0.85)},
        {"id": 30, "name": "tall block", "box": {"center": [-0.02, 0.14, 0.06], "size": [0.10, 0.05, 0.12], "R": turn(35)},
         "color": (0.35, 0.70, 0.40)},
    ]


def clicked_part(cam, depth, label, uv):
    """クリックした画素 -> 部品の番号と、クリックした面の位置・向き。使うのは深さ画像と番号の画像だけ。"""
    c, r = uv
    number = int(label[r, c])
    at = cv.view_pixels_to_points(cam, [uv], depth)["points"][0]
    rc = np.argwhere(label == number)
    xyz = cv.view_pixels_to_points(cam, rc[:, ::-1], depth)["points"]
    # 同じ部品のうち、クリックした点と同じ高さの画素 = 上の面。幅を広く取ると側面の上端も混ざって位置がカメラの側へずれるので、
    # 近い画素の中央値で高さを決めてから、雑音の 1 倍まで絞る(上の面の画素は上下に同じだけ落ちるので偏らない)
    same = np.zeros(label.shape, bool)
    height = np.median(xyz[np.abs(xyz[:, 2] - at[2]) < 5 * NOISE, 2])
    top = np.abs(xyz[:, 2] - height) < NOISE
    same[tuple(rc[top].T)] = True
    return number, cv.view_region_to_points(cam, depth, mask=same)["frame"]


def draw_line(img, cam, a, b, colour, thick=1):
    """世界の線分を画像へ。ゆがみで曲がるので、細かく分けて写す。"""
    p = cv.view_points_to_pixels(cam, a + np.linspace(0, 1, 400)[:, None] * (np.asarray(b) - a))
    q = np.rint(p["uv"][p["in_image"]]).astype(int)
    for dx in range(-thick, thick + 1):
        for dy in range(-thick, thick + 1):
            s = np.clip(q + [dx, dy], 0, [cam.width - 1, cam.height - 1])
            img[s[:, 1], s[:, 0]] = colour


def main(out=None):
    cam = cv.camera_model([[560, 0, 319.5], [0, 560, 239.5], [0, 0, 1]], (640, 480),
                          render3d.look_at((0.30, -0.34, 0.30), (0, 0.05, 0.03)), axes="opengl", direction="world_to_camera",
                          dist=[-0.28, 0.08, 0.0005, -0.0008, 0], unit="m")
    parts = scene()
    view = cv.view_render(cam, parts, light=(0.4, -0.6, 1.2))
    depth = view["depth"] + np.random.default_rng(0).normal(0, NOISE, cam.shape)       # 深度カメラの雑音

    true_centre, true_long = np.array([0.05, 0.02, 0.06]), turn(35)[:, 0]               # block の上の面
    click = np.rint(cv.view_points_to_pixels(cam, true_centre + [0.02, 0.01, 0])["uv"][0]).astype(int)
    number, f = clicked_part(cam, depth, view["object_id"], click)
    shift = float(np.linalg.norm(f["center"] - true_centre)) * 1000
    angle = float(np.degrees(np.arccos(min(1.0, abs(f["axes"][0] @ true_long)))))
    tilt = float(np.degrees(np.arccos(min(1.0, f["axes"][2][2]))))
    print("click (column, row) = (%d, %d) -> part %d" % (*click, number))
    print("top face centre [m]  : %s   off by %.2f mm" % (np.round(f["center"], 4), shift))
    print("long side direction  : %s   off by %.2f deg, normal off by %.2f deg" % (np.round(f["axes"][0], 3), angle, tilt))
    print("size of the face [mm]: %.0f x %.0f (made as 160 x 70)" % tuple(f["extent"] * 1000))

    back = cv.view_points_to_pixels(cam, np.stack([f["center"], true_centre]))["uv"]
    print("drawn back on the picture: %.2f px from the true centre" % np.hypot(*(back[0] - back[1])))

    # 同じ所をもう一度クリック: 視線の先にある物を手前から順に
    behind = np.rint(cv.view_points_to_pixels(cam, [0.045, 0.03, 0.06])["uv"][0]).astype(int)
    h = cv.view_ray_hits(cam, [behind], parts)
    order = h["object_id"][h["first_of_object"]].tolist()
    print("clicking (%d, %d) again and again: %s" % (*behind, " -> ".join(str(i) for i in order)))

    img = view["color"].copy()
    for axis, colour, length in zip(f["axes"], ((1, 0, 0), (0, 0.8, 0), (0, 0.2, 1)), (0.08, 0.05, 0.08)):
        draw_line(img, cam, f["center"], f["center"] + length * axis, colour)
    if out:
        from PIL import Image
        Image.fromarray(np.rint(img * 255).astype(np.uint8)).save(out)
        print("saved", out)
    assert number == 10 and shift < 2 and angle < 1 and tilt < 0.5 and order[:2] == [10, 30]
    return {"shift_mm": shift, "angle_deg": angle, "tilt_deg": tilt, "order": order, "image": img}


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
