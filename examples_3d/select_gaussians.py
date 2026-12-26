"""事例: 3DGS から浮いたゴミを取り除き、条件の文で 1 つの物だけを取り出す。除去の前後を同じカメラで描いて比べる (segmentation).

床・箱・玉・円すいの小さな世界を 3DGS にして(gs_from_world)、写真から作った 3DGS によくある 4 種類のゴミを混ぜる:
大きなもや、長い針、ぽつんと浮いた粒、ほとんど見えない物。どれがゴミかは分かっている。やることは 4 つ:

1. ``gs_write`` / ``gs_read`` — PLY に書いて読む(高次の色も回転も全部の列)。
2. ``gs_remove_floaters`` — まわりのガウスと比べて、大きすぎる・針・孤立・見えない物を落とす。
3. ``gs_render`` — 同じカメラで、ゴミを混ぜる前(真値)・除去前・除去後を描き、PSNR を比べる。
4. ``gs_select`` — ``"red > 0.3 and green < 0.3 and blue < 0.3"`` のような条件で赤い玉だけにする。``gs_take`` は ``gs_to_cloud`` を
   通して点群の選び方(箱の中など)で選んだ物を、ガウスのまま取り出す。

検証(GT): 混ぜたゴミのうち落ちた割合と、元からある物の損失。真値の絵との PSNR が除去で上がること。
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

import cloudsel
import gsplatnp
import gssel
import imgmetrics
import render3d

W, H = 320, 220


def grid(point, nu, nv):
    """``point(u, v)`` を 0..1 の格子で評価したメッシュ。"""
    u, v = np.meshgrid(np.linspace(0, 1, nu), np.linspace(0, 1, nv), indexing="ij")
    k = np.arange(nu * nv).reshape(nu, nv)
    a, b, c, d = (k[i, j].ravel() for i, j in ((slice(-1), slice(-1)), (slice(1, None), slice(-1)),
                                               (slice(1, None), slice(1, None)), (slice(-1), slice(1, None))))
    return np.column_stack([np.broadcast_to(w, u.shape).ravel() for w in point(u, v)]), np.r_[np.c_[a, b, c], np.c_[a, c, d]]


def world():
    """床・青い箱・赤い玉・黄色い円すい。面の色には光を焼き込む。"""
    t = 2 * np.pi
    parts = [(grid(lambda u, v: (3 * u - 1.5, 3 * v - 1.5, 0 * u), 12, 12), (.75, .75, .7)),
             (grid(lambda u, v: (.35 * np.sin(np.pi * u) * np.cos(t * v) + .1, .35 * np.sin(np.pi * u) * np.sin(t * v) - .4,
                                 .35 + .35 * np.cos(np.pi * u)), 24, 48), (.85, .15, .12)),
             (grid(lambda u, v: (.3 * u * np.cos(t * v) + .7, .3 * u * np.sin(t * v) + .4, .8 * (1 - u)), 8, 48),
              (.9, .75, .15))]
    box = np.array([(x, y, z) for x in (-.9, -.3) for y in (-.1, .5) for z in (0, .5)], float)
    sides = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (1, 5, 7), (1, 7, 3)])
    parts.append(((box, sides), (.15, .35, .8)))
    V, F, C, objects, first = [], [], [], [], 0
    sun = np.array([.4, -.6, .7]) / np.linalg.norm([.4, -.6, .7])
    for (v, f), color in parts:
        n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
        checks = .85 + .15 * ((np.floor(v[f].mean(1)[:, 0] * 4) + np.floor(v[f].mean(1)[:, 1] * 4)) % 2) if color[0] == .75 else 1.
        objects.append({"faces": (first, first + len(f))})
        F.append(f + sum(map(len, V)))
        V.append(v)
        C.append(np.array(color) * ((.45 + .55 * np.abs(n @ sun)) * checks)[:, None])
        first += len(f)
    return {"V": np.vstack(V), "F": np.vstack(F), "face_color": np.vstack(C), "face_label": np.zeros(first, int),
            "objects": objects}


def dirt(r):
    """浮いたゴミ: もや 12、針 60、孤立した粒 150、見えない物 400。"""
    kinds = [(12, (.25, .25, .2), .35), (60, (.4, .006, .006), .7), (150, (.012, .012, .012), .95), (400, (.03, .03, .03), .01)]
    n = sum(k[0] for k in kinds)
    q = r.normal(size=(n, 4))
    return {"xyz": r.uniform([-1.2, -1.2, .7], [1.2, 1.2, 1.6], (n, 3)),
            "scale": np.vstack([np.tile(k[1], (k[0], 1)) for k in kinds]) * r.uniform(.8, 1.2, (n, 1)),
            "rot": q / np.linalg.norm(q, axis=1)[:, None], "rgb": r.uniform(.3, .9, (n, 3)),
            "opacity": np.repeat([k[2] for k in kinds], [k[0] for k in kinds])}, np.repeat(np.arange(4), [k[0] for k in kinds])


def picture(gs, yaw=-60.0):
    y = np.radians(yaw)
    pose = render3d.look_at(np.array([3.1 * np.cos(y), 3.1 * np.sin(y), 1.9]), np.array([0, 0, .35]), np.array([0, 0, 1.0]))
    K = render3d.intrinsics_from_fov(38.0, W, H)
    # the default max_radius would cut the haze to squares and make the picture before worse than it is
    return np.clip(gsplatnp.gs_render(gs, pose, K, W, H, max_radius=W, max_pairs=60_000_000)["color"], 0, 1)


def run():
    folder = tempfile.mkdtemp(prefix="select_gaussians_")
    path = os.path.join(folder, "clean.ply")
    gssel.gs_write(gsplatnp.gs_from_world(world(), spacing=.015, max_per_object=40000), path)
    true = gssel.gs_read(path)
    bad, kind = dirt(np.random.default_rng(0))
    n = len(true["xyz"])
    dirty = {k: np.concatenate([true[k], bad[k]]) for k in ("xyz", "scale", "rot", "rgb", "opacity")}
    path = os.path.join(folder, "dirty.ply")
    gssel.gs_write(dirty, path)
    dirty = gssel.gs_read(path)
    clean = gssel.gs_remove_floaters(dirty)
    return true, dirty, clean, n, kind


def main():
    true, dirty, clean, n, kind = run()
    gone = ~clean["keep"]
    print("dropped by rule:", clean["why"])
    for k, name in enumerate(("haze", "needles", "lonely grains", "invisible")):
        print("  %-14s %5.1f %% removed" % (name, 100 * gone[n:][kind == k].mean()))
    print("  %-14s %5.2f %% lost" % ("true ones", 100 * gone[:n].mean()))
    print("  first reason:", clean["reasons"][0])
    gain = []
    for yaw in (-60.0, 30.0):
        a, b, c = (picture(g, yaw) for g in (true, dirty, clean))
        before, after = imgmetrics.psnr(a, b, 1.0), imgmetrics.psnr(a, c, 1.0)
        gain.append(after - before)
        print("camera %4.0f deg: PSNR against the clean picture %.1f dB before, %.1f dB after" % (yaw, before, after))

    red = gssel.gs_select(clean, "red > 0.3 and green < 0.3 and blue < 0.3")
    t = gssel.gs_features(red, ["length", "flatness", "opacity"])
    print("a Gaussian of the red ball: length %.4f, %.0f times as broad as thick, opacity %.2f (medians)"
          % tuple(np.median(t[k]) for k in ("length", "flatness", "opacity")))
    middle, size = (red["xyz"].min(0) + red["xyz"].max(0)) / 2, np.ptp(red["xyz"], axis=0)
    print("the red ball: %d Gaussians, middle (%.2f, %.2f, %.2f), size (%.2f, %.2f, %.2f)" % (len(red["xyz"]), *middle, *size))
    inside = cloudsel.cloud_select_in(gssel.gs_to_cloud(clean), sphere=(.1, -.4, .35, .38))["keep"]
    ball = gssel.gs_take(clean, inside)
    written = os.path.join(tempfile.mkdtemp(prefix="select_gaussians_"), "ball.ply")
    gssel.gs_write(ball, written)
    back = gssel.gs_read(written)
    same = all(np.array_equal(v, back["columns"][k]) for k, v in ball["columns"].items())

    assert gone[n:].mean() > .97 and gone[:n].mean() < .001 and min(gain) > 10 and same
    assert np.abs(middle - [.1, -.4, .35]).max() < .02 and np.abs(size - .7).max() < .03
    print("PASS floaters: %.1f %% removed, %.2f %% of the scene lost, at least %.1f dB gained"
          % (100 * gone[n:].mean(), 100 * gone[:n].mean(), min(gain)))


if __name__ == "__main__":
    main()
