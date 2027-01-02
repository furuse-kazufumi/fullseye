---
op: count_obj
dim: 2d
category: features
in: region
out: feature
halcon: count_obj
gpu: 鎖の中だけ(lbl_count_obj)
examples: [gallery2d_features, mcp_task_score, run_tiled_large_image]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# count_obj — 2D `features` op

- ここに統合: [`connect_and_holes`](connect_and_holes.md)（1.4.5 以降）。

- **データ種**: `region` → `feature`
- **呼び出し**: `fullseye.apply(img, "count_obj", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **名前付き選択肢**  `check_connectivity`. 対角の接触で個数が変わる場合に両方の個数を知らせる。
  `fullseye.apply(image, "count_obj", params={...})` · `{"op": "count_obj", "params": {...}}` · `--params`
- **HALCON 相当**: `count_obj`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: 鎖の中だけ(`lbl_count_obj`)。隣の段も GPU のパイプラインでは GPU に載せたまま走る。単独の呼び出しは `device="cuda"` でも CPU(単独では CPU に勝たないと実測した)

![count_obj: input → output](../../_fig/count_obj.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

*つまみ a は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

*つまみ b は 3 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![count_obj: stages](../../_fig/count_obj.chain.jpg)

## 使い方

連結成分の個数を数える(``ndimage.label``、既定 8 連結)。HALCON の
``count_obj``/``connection`` の既定と同じ 8 連結を採用しており、斜めに
接する 2 つの塊は 1 個として数える(4 連結にすると過剰カウントになる例
=セルカウントで実測 342 個 vs 327 個、コード内コメント参照)。HALCON の
``count_obj``（Number of objects in a tuple.）に相当。

``a``, ``b`` は未使用。

既定では連結性の差を調べない。``fullseye.apply(..., check_connectivity=True)`` を指定すると、4 連結と 8 連結の個数が異なる場合に両方を知らせる。 The default counts with 8-connectivity alone. Pass ``check_connectivity=True`` to ``fullseye.apply`` to report both counts when 4- and 8-connectivity disagree.

濃淡変換式と平滑化の境界規則は各処理段の記録に残り、警告は出ない。
Stage records show the grey formula for colour conversion and the border rule for smoothing without a warning.

MCP は両方の個数を記録し、既定では 20 画素未満の成分を除いても差がある場合に知らせる。 MCP records both counts and, by default, warns if they still differ after excluding parts under 20 pixels.

## 詳しい使い方ガイド

- [gallery2d_features ファミリ ガイド](../guides/gallery2d_features.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
threshold 0.50 0.50
count_obj 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [gallery2d_features](../../../../examples/gallery2d_features.py) — `py -3.11 examples/gallery2d_features.py`
- [mcp_task_score](../../../../examples/mcp_task_score.py) — `py -3.11 examples/mcp_task_score.py`
- [run_tiled_large_image](../../../../examples/run_tiled_large_image.py) — `py -3.11 examples/run_tiled_large_image.py`

## 型が繋がる次の op(`feature` を入力に取れる)

[identity](../misc/identity.md) · [feature_to_img](../bridge/feature_to_img.md)

## 同カテゴリ(`features`)

[effective_bit_depth](effective_bit_depth.md) · [blob_count](blob_count.md) · [area_frac](area_frac.md) · [count_contours](count_contours.md) · [total_length](total_length.md) · [vol_count](vol_count.md) · [sk_euler](sk_euler.md) · [sk_entropy_feat](sk_entropy_feat.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
