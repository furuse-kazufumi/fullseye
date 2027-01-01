---
op: tb_estimate_oriented_normals
dim: 2d
category: typed
in: points
out: points
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.5  # fullseye lib version this note was generated for
---

# tb_estimate_oriented_normals — 2D `typed` op

- **データ種**: `points` → `points`
- **呼び出し**: `fullseye.apply(img, "tb_estimate_oriented_normals", a=0.5, b=0.5)` (2-D は 1 画像 + 2 スカラつまみ `a,b∈[0,1]` のモデル)
- **GPU**: なし(CPU 参照実装のみ)

![tb_estimate_oriented_normals: input → output](../../_fig/tb_estimate_oriented_normals.png)

*図は合成の入力 128×128 で実際に走らせた出力。左が入力、右が出力。点群は上から見た散布(明るさ = z)、1-D 列は折れ線、体積は z 方向の最大値投影、動画は中央フレーム、複素画像は振幅、絵にならない返り値は値そのもの。*

**つまみ a を振る**(0.1 / 0.5 / 0.9、もう一方は既定):

![tb_estimate_oriented_normals: knob a sweep](../../_fig/tb_estimate_oriented_normals.a.jpg)

*つまみ b は 5 種類の入力で両つまみの 0〜1 を調べ、検査した点で出力の変化は観測されなかった。*

**段階**(前置きの op → この op。左から順):

![tb_estimate_oriented_normals: stages](../../_fig/tb_estimate_oriented_normals.chain.jpg)

**別の画像でも**(合成シーン / 写真 / 硬貨。上段が入力、下段がその出力。つまみは既定):

![tb_estimate_oriented_normals: other inputs](../../_fig/tb_estimate_oriented_normals.inputs.jpg)

## 使い方

PCA 法線推定 + Hoppe 大域向き付けの合成。→ (N,3) の向き付き単位法線。

:func:`estimate_normals`(向き未定)→ :func:`orient_normals`(MST 伝播)を通す。
閉曲面なら全点外向き、平面なら全点同一半球にそろう。得た法線を
``curvature3d.shape_index`` に渡すと凹/凸符号が正しく出る。

局所共分散の固有値比 ``lambda1/lambda2 <= 1e-12``(尺度不変)なら、その点の
法線は定義できないため行を ``NaN`` にする。``~np.isfinite(result).all(1)`` が
どの点かを示す mask で、理由は rank 2 未満(共線または同一点)。未定義が全点、
または既定上限 50% を超えるときだけ ``ValueError``。その場合は重複点・無効点を
除くか、走査線を跨ぐまで ``k`` を上げる。戻り値の形を変えず既存 op 契約を保つため、
この 50% は登録 op の固定既定である。

既知の限界: ``lambda1/lambda2 <= 1e-12`` は数値的に厳密な rank 落ちだけを検出する。
雑音で比がしきい値を超える準共線近傍では、有限でも信頼できない法線を返し得る。
全長 10、走査線間隔 1、雑音 sigma=1e-6〜1e-3 のラインプロファイラ(k=5/20)では
1600/1600 行が有限のまま、真値との角度誤差中央値を 43〜44 度と実測した。

Args:
    points: (N,3) の点群。
    k: PCA 近傍数と kNN グラフ近傍数(共通)。
    seed_dir: 大域基準向き (3,)。None なら重心から外向き。
Returns:
    (N,3) の大域一貫・向き付き単位法線。

2-D 進化レジストリへ橋渡しした 3d の op ``estimate_oriented_normals``。実装は同じで、呼び出し規約だけ ``op(v, a, b)`` に合わせてある。``a`` が ``k``(既定 20)を振る。``b`` は未使用。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## Studio で試す

下のプログラムは実際に走ることを確かめてある(図と同じ入力)。Studio のヘルプではこのブロックがボタンになり、その場で読み込んで実行できる。

```program
img_to_points 0.50 0.50
tb_estimate_oriented_normals 0.50 0.50
```

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

次の例は元の台帳 op `estimate_oriented_normals` を呼ぶもの。この橋渡し op は同じ実装を `fn(v, a, b)` 規約に合わせただけなので、挙動はそのまま当てはまる(呼び出し形だけ違う)。
- [oriented_normals](../../../../examples_3d/oriented_normals.py) — `py -3.11 examples_3d/oriented_normals.py`

## 型が繋がる次の op(`points` を入力に取れる)

[identity](../misc/identity.md) · [tb_points_to_voxel](tb_points_to_voxel.md) · [tb_estimate_point_normals](tb_estimate_point_normals.md) · [tb_iss_keypoints](tb_iss_keypoints.md) · [tb_project_points](tb_project_points.md) · [tb_render_point_depth](tb_render_point_depth.md) · [tb_points_render](tb_points_render.md) · [tb_statistical_outlier_removal](tb_statistical_outlier_removal.md)

## 同カテゴリ(`typed`)

[tb_points_to_voxel](tb_points_to_voxel.md) · [tb_estimate_point_normals](tb_estimate_point_normals.md) · [tb_iss_keypoints](tb_iss_keypoints.md) · [tb_project_points](tb_project_points.md) · [tb_render_point_depth](tb_render_point_depth.md) · [tb_points_render](tb_points_render.md) · [tb_statistical_outlier_removal](tb_statistical_outlier_removal.md) · [tb_radius_outlier_removal](tb_radius_outlier_removal.md)

---
*Provenance: ops.py — 2D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
