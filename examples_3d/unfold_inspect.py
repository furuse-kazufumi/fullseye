# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""事例: 曲がった部品を平らな絵に広げて傷を調べ、部品の上の場所へ戻す(新規 op ``mesh_unfold`` ほか)。

    py -3.11 examples_3d/unfold_inspect.py

【この例が示すこと】
1. **3-D → 平ら → 2-D の検査 → 3-D** —— 丸い蓋の測ったメッシュを広げ、写真の色を平らな絵に載せ、いつもの 2-D の処理で傷を見つけ、
   部品の上の位置(mm)へ戻す。球の面は伸びずに広げられないので、平らな絵の長さと面積はずれる。伸びを除いた値は真値と合う。
2. **型取り** —— 筒(袖・管)は切り開いてから広げる。穴の開いた筒の展開図の寸法が、式の値と合う。
3. **断り方** —— 筒をそのまま渡すと、切ってからと言って断る。

【限り】写真と形は合成。写真のてかりと影は無い。カメラの位置は分かっているとした。
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import examplefig as figs     # noqa: E402
import fullseye as fs          # noqa: E402

LG = fs.ledger
R = 60.0                                                                # 蓋の丸みの半径 mm


def lid(rng, half_deg=50.0, n=140):
    """半径 60 mm の球の一部。頂点に 0.01 mm の雑音。"""
    g = np.radians(np.linspace(-half_deg, half_deg, n + 1))
    u, v = (a.ravel() for a in np.meshgrid(g, g, indexing="ij"))
    t = np.hypot(u, v)
    s = np.sinc(t / math.pi)
    i, j = (a.ravel() for a in np.meshgrid(np.arange(n), np.arange(n), indexing="ij"))
    a = i * (n + 1) + j
    F = np.concatenate([np.c_[a, a + n + 1, a + n + 2], np.c_[a, a + n + 2, a + 1]])
    used, F = np.unique(F[(t[F] <= math.radians(half_deg)).all(1)], return_inverse=True)
    V = R * np.c_[u * s, v * s, np.cos(t)][used]
    return V + rng.normal(0, 0.01, V.shape), F.reshape(-1, 3)


def on_ball(lon, lat):
    lon, lat = np.radians(lon), np.radians(lat)
    return R * np.stack([np.cos(lat) * np.sin(lon), np.sin(lat), np.cos(lat) * np.cos(lon)], -1)


def painted(P):
    """部品の表面の明るさ: 地 0.75、長さ 20 度(大円)× 幅 0.6 mm の傷と、直径 5 mm の染み。"""
    lat, lon = np.degrees(np.arcsin(np.clip(P[:, 1] / R, -1, 1))), np.degrees(np.arctan2(P[:, 0], P[:, 2]))
    grey = np.full(len(P), 0.75)
    grey[(np.abs(lon - 8) * np.cos(np.radians(lat)) * math.radians(1) * R < 0.3) & (np.abs(lat) < 10)] = 0.25
    grey[np.linalg.norm(P - on_ball(0, 0), axis=1) < 2.5] = 0.4
    return grey


def main():
    checks, rng = [], np.random.default_rng(7)

    # ---- 1. 蓋の検査 ---- #
    V, F = lid(rng)
    flat = LG.mesh_unfold(V, F, up=(0, 1, 0))
    print("1. %d 面を広げた。" % len(F) + " / ".join(flat["notes"]))
    K = [[2600.0, 0, 500], [0, 2600.0, 500], [0, 0, 1]]
    views = []
    for side in (-1, 1):                                                # 左右 35 度からの 2 枚
        c, s = math.cos(math.radians(35)), math.sin(math.radians(35)) * side
        z = -np.array([s, 0, c])
        pose = np.eye(4)
        pose[:3, :3] = np.stack([np.cross((0, -1.0, 0), z), (0, -1.0, 0), z])
        pose[:3, 3] = -pose[:3, :3] @ (-z * 330 + [0, 0, 30])
        cam = LG.camera_model(K, (1000, 1000), pose, axes="opencv", direction="world_to_camera")
        depth = LG.view_render(cam, [{"mesh": (V, F)}])["depth"]
        seen = np.isfinite(depth) & (depth > 0)
        r, c = np.nonzero(seen)
        photo = np.zeros((1000, 1000))
        photo[r, c] = painted(LG.view_pixels_to_points(cam, np.c_[c, r].astype(float), depth[r, c])["points"])
        photo = np.clip(photo + rng.normal(0, 0.02, photo.shape), 0, 1)
        views.append((cam, np.repeat(photo[..., None], 3, 2), depth))
    pic = LG.mesh_unfold_raster(flat, 0.1)
    m = pic["mask"]
    got = LG.view_carry_to_points(views, pic["points"][m], normals=pic["normals"][m])
    image = np.full(m.shape, 0.75)
    image[m] = np.where(got["ok"], np.nan_to_num(got["color"][:, 0], nan=0.75), 0.75)
    from scipy import ndimage
    smooth = ndimage.gaussian_filter(image, 1.0)
    labels, n = ndimage.label(smooth < 0.55)
    sizes = np.bincount(labels.ravel())
    big = [k for k in range(1, n + 1) if sizes[k] > 200]
    print("   平らな絵 %d x %d、色の付いた画素 %.1f %%、見つけた印 %d 個" % (*m.shape, 100 * got["ok"].mean(), len(big)))
    checks.append(len(big) == 2)
    for k in big:
        px = np.argwhere(labels == k).astype(float)
        mid = px.mean(0)
        axis = np.linalg.svd(px - mid, full_matrices=False)[2][0]
        t = (px - mid) @ axis
        if np.ptp(t) > 80:                                              # 傷: 端から端の長さ
            ends = np.array([px[t < np.quantile(t, 0.01) + 1].mean(0), px[t > np.quantile(t, 0.99) - 1].mean(0)])
            real = LG.mesh_unfold_length(flat, ends, grid=pic)
            true = math.radians(20) * R
            print("   傷: 平らな絵では %.2f mm、部品の上で %.2f mm(真値 %.2f)" % (real["flat_length_mm"], real["length_mm"], true))
            checks.append(abs(real["length_mm"] / true - 1) < 0.02 < abs(real["flat_length_mm"] / true - 1))
        else:
            area, true = pic["px_area_mm2"][labels == k].sum(), math.pi * 2.5 ** 2
            print("   染み: 平らな絵では %.2f mm2、部品の上で %.2f mm2(真値 %.2f)" % (sizes[k] * 0.01, area, true))
            checks.append(abs(area / true - 1) < 0.03 < abs(sizes[k] * 0.01 / true - 1))
        where = LG.mesh_unfold_to_3d(flat, [mid], grid=pic)["points"][0]
        true = on_ball(8, 0) if np.ptp(t) > 80 else on_ball(0, 0)
        print("   場所 (%.1f, %.1f, %.1f) mm、真値との差 %.2f mm" % (*where, np.linalg.norm(where - true)))
        checks.append(np.linalg.norm(where - true) < 0.3)

    # 図面の穴の位置(3-D)を平らな絵へ写す: 検査の範囲をそこに置ける
    hole = LG.mesh_unfold_to_flat(flat, [on_ball(-20, 15)], grid=pic)
    r, c = np.round(hole["pixels"][0]).astype(int)
    print("   図面の点は平らな絵の (%d, %d) 画素、面からの距離 %.3f mm" % (r, c, hole["distance_mm"][0]))
    checks.append(np.linalg.norm(pic["points"][r, c] - on_ball(-20, 15)) < 0.15)

    # ---- 2. 型取り: 穴の開いた円すいの筒 ---- #
    n, k, r0, r1, h = 120, 24, 40.0, 25.0, 60.0
    a, b = (x.ravel() for x in np.meshgrid(np.arange(n), np.arange(k + 1), indexing="ij"))
    r = r0 + (r1 - r0) * b / k
    V = np.c_[r * np.cos(2 * math.pi * a / n), r * np.sin(2 * math.pi * a / n), h * b / k]
    a, b = (x.ravel() for x in np.meshgrid(np.arange(n), np.arange(k), indexing="ij"))
    p, q = a * (k + 1) + b, (a + 1) % n * (k + 1) + b
    F = np.concatenate([np.c_[p, q, q + 1], np.c_[p, q + 1, p + 1]])
    F = F[np.linalg.norm(V[F].mean(1) - [32.5, 0, 30], axis=1) > 8]
    try:
        LG.mesh_unfold(V, F)
    except ValueError as e:
        print("2. 筒のまま渡すと:", str(e)[:120])
        checks.append("mesh_cut_open" in str(e))
    sleeve = LG.mesh_unfold(*LG.mesh_cut_open(V, F, near=(-32.5, 0, 30)))
    slant = math.hypot(h, r0 - r1)
    outer = slant * r0 / (r0 - r1)                                      # 展開図は扇形: 外の半径と開き角
    turn = 2 * math.pi * r0 / outer
    size = np.nanmax(sleeve["uv"], axis=0)
    width = 2 * outer * math.sin(turn / 2)
    height = outer - (outer - slant) * math.cos(turn / 2)
    print("   切り開いた袖の型紙 %.2f x %.2f mm(扇形の式 %.2f x %.2f)、穴 %d 個、伸び %.1e"
          % (*size, width, height, len(sleeve["summary"]["holes"]), sleeve["summary"]["stretch_99"]))
    checks.append(np.allclose(size, (width, height), rtol=2e-3) and len(sleeve["summary"]["holes"]) == 1)

    if figs.enabled():
        figs.save("photo", views[1][1][..., 0], "丸い蓋の写真(合成)。", gray=True)
        figs.save("flat", image, "広げた面に 2 枚の写真を載せた絵。1 画素 0.1 mm。", gray=True)
        figs.save("stretch", np.nan_to_num(pic["stretch_max"], nan=1.0), "伸びの地図。縁ほど伸びている。", gray=True)
    ok = all(bool(c) for c in checks)
    print("PASS" if ok else "FAIL", "(%d / %d)" % (sum(bool(c) for c in checks), len(checks)))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
