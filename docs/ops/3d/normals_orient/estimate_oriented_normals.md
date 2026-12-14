---
op: estimate_oriented_normals
dim: 3d
category: normals_orient
in: points
out: normals
gpu: なし
examples: [oriented_normals]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.11  # fullseye lib version this note was generated for
---

# estimate_oriented_normals — 3D `normals_orient` op

- **データ種**: `points` → `normals`
- **呼び出し**: `import fullseye as fs; fs.ledger.estimate_oriented_normals(points, k: 'int' = 20, seed_dir=None) -> 'np.ndarray'` (実装を直接呼ぶなら `import normals_orient; normals_orient.estimate_oriented_normals(points, k: 'int' = 20, seed_dir=None) -> 'np.ndarray'`、台帳から引くなら `ops3d.get("estimate_oriented_normals")`)
- **GPU**: なし(CPU 参照実装のみ)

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

## 背景知識ガイド(この op の手前にある物理・規約)

- [blender_interop](../guides/blender_interop.md) — Blender との併用 — 形を作って fullseye で測る(軸・単位・正解データの罠)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [oriented_normals](../../../../examples_3d/oriented_normals.py) — `py -3.11 examples_3d/oriented_normals.py`

## 型が繋がる次の op(`normals` を入力に取れる)

[icp_point2plane](../refine/icp_point2plane.md) · [compute_fpfh](../feature_register/compute_fpfh.md) · [shot_descriptor](../feature_register/shot_descriptor.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [reflect](../optics/reflect.md) · [refract](../optics/refract.md) · [normal_consistency](../metrics/normal_consistency.md) · [ransac_cylinder](../robust_fit/ransac_cylinder.md)

## 同カテゴリ(`normals_orient`)

[orient_normals](orient_normals.md)

---
*Provenance: normals_orient.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
