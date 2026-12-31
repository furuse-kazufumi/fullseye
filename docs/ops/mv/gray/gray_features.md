---
op: gray_features
dim: mv
category: gray
in: image2d
out: table
halcon: gray_features
gpu: なし
examples: []
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.3  # fullseye lib version this note was generated for
---

# gray_features — MV `gray` op

- **データ種**: `image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.gray_features(image, region=None, *, full_scale=None)` (実装を直接呼ぶなら `import image_gray; image_gray.gray_features(image, region=None, *, full_scale=None)`、台帳から引くなら `opsmv.get("gray_features")`)
- **名前付き選択肢**  `full_scale`. 格納画素値の上限を指定する。部品ごとの平均と合計は object_table で測る。
  `fullseye.apply(image, "gray_features", params={...})` · `{"op": "gray_features", "params": {...}}` · `--params`
- **HALCON 相当**: `gray_features`(意味・パラメータは HALCON リファレンスが参考になる)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

領域のグレー特徴(mean/deviation/min/max/median/area)(gray_features)。

面積は画素数。空の領域では全て 0 を返す。
Area is the pixel count. An empty region returns zeros.
指定上限または整数型の最大値に達した画素が領域の 2% 以上なら、平均の飽和を知らせる。
At 2% or more at the upper rail, warn that the mean may be clipped. See
:func:`area_center_gray` for the synthetic bias behind this threshold.
Set ``full_scale`` in stored sample units for a sensor with a smaller range. Values
above it also trigger a warning. Floating-point arrays without stored integer
sample information need an explicit full scale.
部品ごとの表には ``object_table(..., features="gray")`` を使う。
For multiple labeled parts, use ``object_table(..., features="gray")``.

Examples
--------
>>> result = gray_features([[0, 2], [4, 6]], [[False, True], [True, False]])
>>> assert result["mean"] == 3.0 and result["area"] == 2.0

## 詳しい使い方ガイド

- [machine_vision_classics ファミリ ガイド](../guides/machine_vision_classics.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- (まだありません)

## 型が繋がる次の op(`table` を入力に取れる)

[map_image](../resample/map_image.md) · [rectify_to_world_plane](../resample/rectify_to_world_plane.md) · [change_radial_distortion_image](../resample/change_radial_distortion_image.md) · [find_ncc_models](../detect/find_ncc_models.md) · [run_bg_esti](../tracking/run_bg_esti.md) · [give_bg_esti](../tracking/give_bg_esti.md) · [update_bg_esti](../tracking/update_bg_esti.md) · [classify_class_gmm](../classify/classify_class_gmm.md)

## 同カテゴリ(`gray`)

[atan2_image](atan2_image.md) · [area_center_gray](area_center_gray.md) · [gray_histo](gray_histo.md) · [gray_projections](gray_projections.md) · [get_grayval_contour_xld](get_grayval_contour_xld.md)

---
*Provenance: image_gray.py — MV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
