# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""形の認識の試験が使う、真値つきの合成画像(試験の部品。集めるのは test_shapefeat / test_shapedraw)。

Synthetic scenes with a known truth. 1 画素を 8×8 に割り、図形の内側に入った割合で明るさを決める(面積の割合)。
認識の側のコードは 1 行も使わない —— 同じ式で描いて同じ式で読むと、両方が同じ間違いをしても通るため。
"""
import math

import numpy as np

SS = 8


class Scene:
    """画素中心 = 整数の座標に、後から描いた形が上に乗る。 / Later shapes cover earlier ones."""

    def __init__(self, height, width, background):
        self.shape = (height, width)
        g = (np.arange(SS) + 0.5) / SS - 0.5
        self.y = (np.arange(height)[:, None] + g).ravel()
        self.x = (np.arange(width)[:, None] + g).ravel()
        self.a = np.full((height * SS, width * SS), background, np.float32)

    def paint(self, inside, value, box):
        """``box`` = (x0, y0, x1, y1) の中だけで ``inside(X, Y)`` を調べて塗る。"""
        i0, i1 = np.searchsorted(self.x, [box[0] - 1, box[2] + 1])
        j0, j1 = np.searchsorted(self.y, [box[1] - 1, box[3] + 1])
        self.a[j0:j1, i0:i1][inside(self.x[None, i0:i1], self.y[j0:j1, None])] = value
        return self

    def circle(self, cx, cy, r, value):
        return self.paint(lambda x, y: (x - cx) ** 2 + (y - cy) ** 2 <= r * r, value, (cx - r, cy - r, cx + r, cy + r))

    def ellipse(self, cx, cy, ra, rb, deg, value):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        return self.paint(lambda x, y: (((x - cx) * c + (y - cy) * s) / ra) ** 2
                          + (((y - cy) * c - (x - cx) * s) / rb) ** 2 <= 1.0, value,
                          (cx - ra, cy - ra, cx + ra, cy + ra))

    def box(self, cx, cy, l1, l2, deg, corner, value):
        """半分の長さ l1 × l2、画面で時計回りに deg、角の丸み corner(corner = l2 で長穴)。"""
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))

        def inside(x, y):
            u = np.abs((x - cx) * c + (y - cy) * s) - (l1 - corner)
            v = np.abs((y - cy) * c - (x - cx) * s) - (l2 - corner)
            return np.hypot(np.maximum(u, 0), np.maximum(v, 0)) + np.minimum(np.maximum(u, v), 0) <= corner

        r = math.hypot(l1, l2)
        return self.paint(inside, value, (cx - r, cy - r, cx + r, cy + r))

    def polygon(self, vertices, value):
        p = np.asarray(vertices, float)

        def inside(x, y):
            hit = np.zeros(np.broadcast(x, y).shape, bool)
            for (x0, y0), (x1, y1) in zip(p, np.roll(p, -1, axis=0)):
                if y0 != y1:
                    hit ^= ((y0 > y) != (y1 > y)) & (x < x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            return hit

        return self.paint(inside, value, (*p.min(axis=0), *p.max(axis=0)))

    def image(self, blur=0.0, noise=0.0, seed=0):
        h, w = self.shape
        a = self.a.reshape(h, SS, w, SS).mean(axis=(1, 3)).astype(np.float64)
        if blur > 0:
            r = int(4 * blur + 1)
            k = np.exp(-0.5 * (np.arange(-r, r + 1) / blur) ** 2)
            k /= k.sum()
            for axis in (0, 1):
                a = np.apply_along_axis(lambda q: np.convolve(np.pad(q, r, "edge"), k, "valid"), axis, a)
        if noise > 0:
            a = a + np.random.default_rng(seed).normal(0.0, noise, a.shape)
        return a


#: 部品 1 つの真値。値は (型, cx, cy, 量)。r・l1・l2・ra・rb は画素(半径と、半分の長さ)。
PART = (
    ("rounded_rectangle", 200, 150, dict(l1=170, l2=115, corner_r=14)),
    ("circle", 80, 80, dict(r=16)), ("circle", 320, 80, dict(r=16)),
    ("circle", 80, 220, dict(r=16)), ("circle", 320, 220, dict(r=16)),
    ("circle", 200, 150, dict(r=30)), ("slot", 200, 75, dict(l1=35, l2=9)),
    ("rectangle", 130, 150, dict(l1=22, l2=14)), ("ellipse", 275, 150, dict(ra=26, rb=14)),
    ("circle", 200, 225, dict(r=6)),
)


def part_scene(deg=0.0, low=0.2, high=0.8):
    """:data:`PART` を画面で時計回りに ``deg`` 回して描く。返り値は (Scene, 真値の列)。"""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    scene = Scene(420, 460, low)
    truth = []
    for kind, x, y, q in PART:
        cx, cy = 230 + (x - 200) * c - (y - 150) * s, 210 + (x - 200) * s + (y - 150) * c
        value = high if kind == "rounded_rectangle" else low
        if kind == "circle":
            scene.circle(cx, cy, q["r"], value)
        elif kind == "ellipse":
            scene.ellipse(cx, cy, q["ra"], q["rb"], deg, value)
        else:
            corner = {"rectangle": 0.0, "slot": q["l2"]}.get(kind, q.get("corner_r"))
            scene.box(cx, cy, q["l1"], q["l2"], deg, corner, value)
        truth.append((kind, cx, cy, q))
    return scene, truth


def match(table, truth, reach=3.0):
    """真値ごとに、同じ型で中心が ``reach`` 画素以内の行を探す(無ければ None)。"""
    rows = []
    for kind, cx, cy, q in truth:
        near = [s for s in table["shapes"] if s["type"] == kind and math.hypot(s["cx"] - cx, s["cy"] - cy) < reach
                and all(abs(s[k] - v) < max(3.0, 0.2 * v) for k, v in q.items())]
        rows.append(near[0] if near else None)
    return rows


def worst(rows, truth):
    """見つかった行の、中心のずれと半分の寸法(角の丸みは除く)のずれの最大 [px]。"""
    pairs = [(r, t) for r, t in zip(rows, truth) if r is not None]
    centre = max(math.hypot(r["cx"] - t[1], r["cy"] - t[2]) for r, t in pairs)
    size = max(abs(r[k] - v) for r, t in pairs for k, v in t[3].items() if k != "corner_r")
    return centre, size


def flange_scene():
    """円板 + 中心の穴 + 円周に 6 個の穴(ピッチ円の半径 125)。"""
    s = Scene(420, 460, 0.9).circle(230, 210, 180, 0.35).circle(230, 210, 60, 0.9)
    for k in range(6):
        s.circle(230 + 125 * math.cos(k * math.pi / 3 + 0.3), 210 + 125 * math.sin(k * math.pi / 3 + 0.3), 14, 0.9)
    return s


def bar_scene(shift=0.0, radius=12.0):
    """帯に 5 個の穴(ピッチ 110)と 2 本の長穴。``shift`` は 3 個目の穴を右へずらす量、``radius`` はその半径。"""
    s = Scene(260, 640, 0.1).box(320, 130, 290, 80, 0, 10, 0.7)
    for k in range(5):
        s.circle(100 + 110 * k + (shift if k == 2 else 0.0), 100, radius if k == 2 else 12, 0.1)
    return s.box(200, 165, 40, 10, 0, 10, 0.1).box(440, 165, 40, 10, 0, 10, 0.1)


def odd_scene():
    """名前の付かない形: D 形・三角形・L 形・三日月・波打つ円。"""
    s = Scene(300, 500, 0.1)
    s.paint(lambda x, y: ((x - 80) ** 2 + (y - 80) ** 2 <= 2500) & (x < 100), 0.9, (30, 30, 130, 130))
    s.polygon([(270, 120), (350, 110), (300, 40)], 0.9)
    s.polygon([(50, 170), (200, 170), (200, 280), (150, 280), (150, 230), (50, 230)], 0.9)
    s.paint(lambda x, y: ((x - 300) ** 2 + (y - 220) ** 2 <= 2500) & ((x - 330) ** 2 + (y - 200) ** 2 > 625), 0.9,
            (250, 170, 350, 270))
    s.paint(lambda x, y: np.hypot(x - 430, y - 220) <= 45 + 6 * np.cos(5 * np.arctan2(y - 220, x - 430)), 0.6,
            (375, 165, 485, 275))
    return s


def cut_scene():
    """画像の縁で切れた板と円、斜めの長方形、小さい穴。"""
    return (Scene(300, 500, 0.1).box(150, 150, 200, 60, 10, 0, 0.9).circle(480, 20, 60, 0.7)
            .circle(100, 140, 20, 0.1).box(480, 250, 60, 30, 20, 0, 0.9))
