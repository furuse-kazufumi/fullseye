---
op: show_image
dim: display
category: window
in: image2d
out: image2d
gpu: なし
examples: [show_in_windows]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# show_image — DISPLAY `window` op

- **データ種**: `image2d` → `image2d`
- **呼び出し**: `import fullseye as fs; fs.ledger.show_image(image, title=None, window=None, place=None)` (実装を直接呼ぶなら `import fullseye_view; fullseye_view.show_image(image, title=None, window=None, place=None)`、台帳から引くなら `opsdisplay.get("show_image")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

画像を画面の窓に表示して人に見せ、同じ画像をそのまま返す(結果を見る・PNG を開いて見る)。 / Show a picture in a window (display, view, imshow) and hand it on unchanged.

The person sees the picture at once; the next one replaces it in the same window, see :func:`show`. As a step of a
pipeline it shows the picture at that point. Without a screen (server, CI, test) nothing opens: the picture is handed on and one
line on ``stderr`` says so. Example: ``fullseye.show_image(img)``; files and results of any kind: ``fullseye.show("out.png")``.

Parameters
----------
image : ndarray
    Grey (H, W), RGB (H, W, 3) or RGBA (H, W, 4); 8 bit, 16 bit, bool or float.
title : str, optional
    Text for the title of the window.
window : str, optional
    Name of the window; "main" when left out.
place : str, optional
    left, right, top, bottom, top-left, top-right, bottom-left, bottom-right, center or full.

Returns
-------
ndarray
    The same picture, unchanged.

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [show_in_windows](../../../../examples/show_in_windows.py) — `py -3.11 examples/show_in_windows.py`

## 型が繋がる次の op(`image2d` を入力に取れる)

—

## 同カテゴリ(`window`)

—

---
*Provenance: fullseye_view.py — DISPLAY operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
