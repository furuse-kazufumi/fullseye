# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""事例: 缶のラベルを写真から平らに開いて検査する(新規 op ``cylinder_from_edges``・``cylinder_flatten``・``cylinder_stitch``)。

    py -3.11 examples_3d/label_flatten_inspect.py

【この例が示すこと】
1. **縁は自分で見つける** —— 写真を横切る細い帯(``gen_measure_rectangle2``)ごとに ``measure_pos`` で明るさの段を探し、
   一番外の 2 つを左右の縁にする。印刷を縁と間違えた点は ``cylinder_from_edges`` が外す。手で点を打たない。
2. **読み取り** —— 同じ QR コードと文字を、写真のままと、平らにした絵で読む。
3. **傷** —— 置き方の少し違う良品の写真と比べる。写真のままだと丸みで絵がずれ、良品どうしでも大きな差が出る。
4. **1 周** —— 回転台で撮った 5 枚をつなぎ、1 枚だけ角度の記録が 2 度違う時、重なりのずれを画素で測って見つける。

【限り】写真は合成(ぼけと雑音つき、影とてかりは無し)。カメラの行列と半径は知っているとした。半径が 1 % 違うと長さも 1 % 違い、
写真からは分からない。縁の帯は、背景が缶より暗いか明るい所を通すこと。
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
import labelflatten            # noqa: E402  合成の写真を描く所だけ

LG = fs.ledger
R, MM = 33.0, 0.1                                                # 缶の半径 mm、平らな絵の 1 画素の mm
K = [[2600.0, 0.0, 500.0], [0.0, 2600.0, 400.0], [0.0, 0.0, 1.0]]
SHAPE, QR, TEXT = (800, 1000), "https://example.com/a?lot=4821", "LOT4821A"


def printed(text, height):
    img = LG.ocr_render_text(text, char_height_px=height)["image"]
    rows = np.flatnonzero((img < 0.5).any(1))
    return img[rows[0]:rows[-1] + 1]


def make_label(scratch=False):
    """1 周 2πR のラベル(1 画素 0.1 mm)。正面に文字、右寄りに QR、まわりに番号。"""
    lab = np.full((560, int(round(2 * math.pi * R / MM))), 0.9)
    mid = lab.shape[1] // 2

    def put(img, row, col):
        lab[row:row + img.shape[0], col - img.shape[1] // 2:col - img.shape[1] // 2 + img.shape[1]] = img
    put(printed(TEXT, 60), 60, mid)
    put(0.9 - 0.8 * np.kron(LG.qr_encode(QR)["modules"], np.ones((6, 6))), 230, mid + 200)
    for i in range(8):
        put(printed("%02d" % (i * 11 + 13), 50), 480, 120 + i * lab.shape[1] // 8)
    if scratch:
        lab[300:303, mid - 180:mid - 100] = 0.3                  # 0.3 x 8 mm
    return lab


def photo(label, rng, turn=0.0, tilt=20.0, shift=0.0):
    """見下ろし ``tilt`` 度の写真。暗い背景、2 x 2 の平均でぼかし、雑音 0.01。"""
    k2 = np.array(K) * [[2, 1, 2], [1, 2, 2], [1, 1, 1]] + [[0, 0, 0.5], [0, 0, 0.5], [0, 0, 0]]
    t = math.radians(tilt)
    big = labelflatten.cylinder_label_render(label, MM, k2, (shift, 0.0, 260.0), (0.0, math.cos(t), math.sin(t)), R,
                                             (2 * SHAPE[0], 2 * SHAPE[1]), background=0.15, phi0_label_deg=-180.0 + turn)
    img = big.reshape(SHAPE[0], 2, SHAPE[1], 2).mean((1, 3))
    return np.clip(img + rng.normal(0, 0.01, SHAPE), 0, 1)


def find_edges(img, first=150, last=650, count=30):
    """左右の縁の点(行、列)を、既存の測る op で見つける。"""
    left, right = [], []
    for row in np.linspace(first, last, count):
        band = LG.gen_measure_rectangle2(row, (img.shape[1] - 1) / 2, 0.0, (img.shape[1] - 3) / 2, 5, img.shape)
        steps = LG.measure_pos(img, band, sigma=1.5, threshold=0.12)
        if len(steps) >= 2:
            left.append((steps[0]["row"], steps[0]["col"]))
            right.append((steps[-1]["row"], steps[-1]["col"]))
    return [np.array(left), np.array(right)]


def middle(can):
    """缶に刻んだ目印の代わり: 置いた点(0, 0, 260)の、軸に沿った長さ。実物では上の口や印刷の行から決める。"""
    return float(np.dot(np.array((0, 0, 260.0)) - can["axis_point_mm"], can["axis_dir_mm"]))


def flatten(img, half_mm=None, can=None, **more):
    can = can or LG.cylinder_from_edges(find_edges(img), K, R)
    if half_mm:
        more["s_range_mm"] = (middle(can) - half_mm, middle(can) + half_mm)
    return can, LG.cylinder_flatten(img, K, can["axis_point_mm"], can["axis_dir_mm"], R, mm_per_px=MM, fill=0.9, **more)


def read(reader, img, *args):
    try:
        return reader(img, *args)["text"]
    except ValueError:
        return None


def largest_difference(img, good):
    """位置を合わせた後の、3 x 3 の平均の一番大きな差。1 画素までの縁のずれは数えない。"""
    from scipy import ndimage
    a, b = (ndimage.gaussian_filter(v, 1.0) for v in (img, good))
    f = np.fft.irfft2(np.fft.rfft2(a - a.mean()) * np.conj(np.fft.rfft2(b - b.mean())), a.shape)
    move = [int((m + n // 2) % n - n // 2) for m, n in zip(np.unravel_index(f.argmax(), f.shape), f.shape)]
    b = np.roll(b, move, (0, 1))
    d = np.maximum(np.maximum(a - ndimage.maximum_filter(b, 5), ndimage.minimum_filter(b, 5) - a), 0)
    return float(ndimage.uniform_filter(d, 3)[30:-30, 30:-30].max())


def main():
    checks, rng = [], np.random.default_rng(4)
    good = make_label()

    # ---- 1. 縁 → 軸 ---- #
    img = photo(good, rng)
    can, flat = flatten(img, detail_mm=0.3)
    print("1. 縁 %s 点(使ったのは %s)、軸までの距離 %.2f mm(真値 %.2f)、位置の標準偏差 %.2f mm"
          % (len(find_edges(img)[0]), can["edge_points_used"], can["distance_mm"], 260 * math.cos(math.radians(20)), can["position_sd_mm"]))
    share = np.bincount(np.asarray(flat["flags"]).ravel(), minlength=4) / np.size(flat["flags"])
    print("   平らな絵 %d x %d(1 画素 %.1f mm)、印: 良い %.0f %%、写真の細かさが足りない・斜め %.0f %%"
          % (*flat["image"].shape, MM, 100 * share[0], 100 * share[2]))
    checks.append(abs(can["distance_mm"] - 260 * math.cos(math.radians(20))) < 0.3)

    # ---- 2. 読み取り ---- #
    model, a0 = LG.ocr_train(), int(round(-flat["arc_mm"][0] / MM))
    s0 = int(round((middle(can) - flat["s_mm"][0]) / MM))         # ラベルの中ほどの行
    on_flat = {"QR": flat["image"][s0 - 70:s0 + 160, a0 + 85:a0 + 320], "文字": flat["image"][s0 - 235:s0 - 145, a0 - 210:a0 + 210]}
    on_photo = {"QR": img[415:660, 605:790], "文字": img[240:370, 215:785]}
    got = {}
    for name, crops in (("写真のまま", on_photo), ("平らにした絵", on_flat)):
        got[name] = (read(LG.qr_read, crops["QR"]), read(LG.ocr_read_line, crops["文字"], model))
        print("2. %s: QR %s、文字 %s" % (name, got[name][0], got[name][1]))
    checks.append(got["平らにした絵"] == (QR, TEXT))

    # ---- 3. 傷 ---- #
    same = {"phi_range_deg": (-55, 55), "half_mm": 20}
    pictures = [photo(lab, rng, turn=turn, shift=shift) for lab, turn, shift in
                ((good, 0, 0), (good, 4.0, 3.0), (make_label(scratch=True), 4.0, 3.0))]
    flats = [flatten(p, **same)[1]["image"] for p in pictures]
    raw = [largest_difference(p[200:600, 230:770], pictures[0][200:600, 230:770]) for p in pictures[1:]]
    opened = [largest_difference(f, flats[0]) for f in flats[1:]]
    print("3. 良品との一番大きな差(良品 / 傷あり): 写真のまま %.2f / %.2f、平らにした絵 %.2f / %.2f" % (*raw, *opened))
    checks.append(opened[1] > 3 * opened[0])

    # ---- 4. 1 周 ---- #
    turns = [0, 72, 144, 216, 288]
    table = LG.cylinder_from_edges(find_edges(photo(good, rng)), K, R)                # 回転台の軸は動かない: 5 枚とも同じ軸で開く
    around = [flatten(photo(good, rng, turn=t + (2.0 if t == 144 else 0.0)), phi_range_deg=(-60, 60), half_mm=22, can=table)[1] for t in turns]
    whole = LG.cylinder_stitch(around, turns)
    print("4. 重なりのずれ(角度)", " ".join("%s: %+.2f°" % (o["photos"], o["turn_off_deg"]) for o in whole["overlaps"]))
    print("   " + " / ".join(whole["notes"])[:230])
    off = {tuple(sorted(o["photos"])): abs(o["turn_off_deg"]) for o in whole["overlaps"]}
    checks.append(all(abs(v - (2.0 if 2 in k else 0.0)) < 0.2 for k, v in off.items()) and len(off) == 5)

    if figs.enabled():
        figs.save("photo", img, "缶の写真(合成)。", gray=True)
        figs.save("flat", flat["image"], "平らに開いたラベル。1 画素 0.1 mm。", gray=True)
        figs.save("around", whole["image"], "5 枚をつないだ 1 周。", gray=True)
    ok = all(bool(c) for c in checks)
    print("PASS" if ok else "FAIL", "(%d / %d)" % (sum(bool(c) for c in checks), len(checks)))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
