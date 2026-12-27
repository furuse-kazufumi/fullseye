# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""shape_recognition_redraw — 画像から形を読み、表だけから同じ図・寸法の注記・図面を作る(1 枚の部品を一巡)。
Read the shapes of one part image into a table, then make the same picture, the annotations and the drawing from it.

    py -3.11 examples/shape_recognition_redraw.py

【この例が示すこと / What it shows】
``detect_shapes(img)`` の返す表 1 つで、次の全部ができる。
  1. 形と寸法を読む(1 画素 = 0.1 mm を渡した時だけ mm になる)
  2. 表だけから同じ画像を描き直し(``shapes_image``)、元の画像と引き算して確かめる
  3. 表を 1 KB の文字にする(``shapes_text``。小さな LLM に渡す形)
  4. 画像の上に、重ならない位置へ名前と寸法を書く(``annotate_shapes``)
  5. 寸法入りの図面を起こす(``shapes_drawing`` → ``drawing_svg`` / ``drawing_dxf``)

【グラウンドトゥルース(すべて assert)】
板 58 × 16 mm(角の丸み 1 mm)、⌀2.4 mm の穴 5 個(ピッチ 11 mm)、長穴 8 × 2 mm が 2 本。画像は面積の割合で
描いてから、ぼけ(σ 0.7 画素)と雑音(段の 1/60)を足した物。寸法は 0.01 mm、ピッチは 0.005 mm 以内で戻り、
描き直した画像は、ぼけも雑音も無い元の画像と、どの画素でも段の 15 % 以内で合う。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import examplefig as figs     # noqa: E402
from fullseye import ledger as op   # noqa: E402

MM = 0.1                      # 1 画素の実寸 / mm per pixel


def _plate(height=260, width=640, ss=8):
    """面積の割合で描いた帯板(明るさ 0.7、下地と穴は 0.1)。 / Area-coverage picture of the part."""
    g = (np.arange(ss) + 0.5) / ss - 0.5
    y = (np.arange(height)[:, None] + g).ravel()[:, None]
    x = (np.arange(width)[:, None] + g).ravel()[None, :]

    def box(cx, cy, l1, l2, r):
        u, v = np.abs(x - cx) - (l1 - r), np.abs(y - cy) - (l2 - r)
        return np.hypot(np.maximum(u, 0), np.maximum(v, 0)) + np.minimum(np.maximum(u, v), 0) <= r

    solid = box(320, 130, 290, 80, 10)
    for k in range(5):
        solid &= (x - (100 + 110 * k)) ** 2 + (y - 100) ** 2 > 12 ** 2
    for cx in (200, 440):
        solid &= ~box(cx, 165, 40, 10, 10)
    return 0.1 + 0.6 * solid.reshape(height, ss, width, ss).mean(axis=(1, 3))


def _camera(im, blur=0.7, noise=0.01):
    """ぼけと雑音を足す。 / Blur and noise."""
    k = np.exp(-0.5 * (np.arange(-4, 5) / blur) ** 2)
    k /= k.sum()
    for axis in (0, 1):
        im = np.apply_along_axis(lambda q: np.convolve(np.pad(q, 4, "edge"), k, "valid"), axis, im)
    return np.clip(im + np.random.default_rng(0).normal(0, noise, im.shape), 0, 1)


def run():
    clean = _plate()
    # ★EXTEND: 自分の画像(2-D の配列)に差し替える。縮尺が分からなければ units_per_pixel を渡さない
    img = _camera(clean)

    table = op.detect_shapes(img, units_per_pixel=MM)
    print("1) 形 / shapes:")
    for s in table["shapes"]:
        print("   %-3s %-18s %s %s" % (s["id"], s["type"], s["size"], table["unit"]))
    size = {s["id"]: s["size"] for s in table["shapes"]}
    kinds = [s["type"] for s in table["shapes"]]
    assert (kinds.count("circle"), kinds.count("slot"), kinds.count("rounded_rectangle"), len(kinds)) == (5, 2, 1, 8)
    assert abs(size["R1"]["length"] - 58) < 0.01 and abs(size["R1"]["width"] - 16) < 0.01
    assert all(abs(size["C%d" % k]["diameter"] - 2.4) < 0.01 for k in range(1, 6))
    row = next(r for r in table["relations"] if r["type"] == "equal_spacing")
    print("   等間隔 / equal spacing: %s, pitch %.4f mm" % (" ".join(row["members"]), row["pitch"]))
    assert row["members"] == ["C1", "C2", "C3", "C4", "C5"] and abs(row["pitch"] - 11) < 0.005

    again = op.shapes_image(table)
    worst = float(np.abs(again - clean).max())
    print("2) 描き直した画像と元の画像の差 / redrawn vs original: worst %.3f, mean %.5f (step 0.6)"
          % (worst, np.abs(again - clean).mean()))
    assert worst < 0.15 * 0.6

    text = op.shapes_text(table)
    print("3) 文字 / text (%d characters):\n%s" % (len(text), text))
    assert "= equal_spacing C1 C2 C3 C4 C5" in text and len(text) < 1300

    layout = op.annotate_shapes_layout(table)
    noted = op.annotate_shapes(img, table)
    boxes = [q["box"] for q in layout["labels"] + layout["dimensions"]]
    hits = sum(a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]
               for i, a in enumerate(boxes) for b in boxes[i + 1:])
    print("4) 注記 / annotations: %d texts, %d overlaps" % (len(boxes), hits))
    assert hits == 0 and layout["unplaced"] == [] and noted.shape == img.shape + (3,)

    drawing = op.shapes_drawing(table, title="PLATE FROM IMAGE")
    svg, dxf = op.drawing_svg(drawing), op.drawing_dxf(drawing)
    read = [e for e in op.dxf_entities(dxf)["entities"] if e["type"] == "circle"]
    print("5) 図面 / drawing: SVG %d bytes, DXF %d bytes, circles read back from the DXF: %d" % (len(svg), len(dxf), len(read)))
    assert sorted(round(e["center"][0]) for e in read) == [7, 18, 29, 40, 51]          # 左下の角からの X [mm]
    return noted, again


def main():
    noted, again = run()
    if figs.enabled():
        figs.save("shape_recognition_annotated", noted, "表から書いた名前と寸法 / names and sizes written from the table")
        figs.save("shape_recognition_redrawn", again, "表だけから描き直した画像 / redrawn from the table alone", gray=True)
    print("\nPASS: 画像 → 表 → 同じ画像・文字・注記・図面 / one table gave the picture, the text, the notes and the drawing")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
