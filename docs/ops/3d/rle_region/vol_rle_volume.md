---
op: vol_rle_volume
dim: 3d
category: rle_region
in: rle_region
out: measurement
gpu: なし
examples: [rle_region_efficiency]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.2.10  # fullseye lib version this note was generated for
---

# vol_rle_volume — 3D `rle_region` op

- **データ種**: `rle_region` → `measurement`
- **呼び出し**: `import fullseye as fs; fs.ledger.vol_rle_volume(region) -> 'int'` (実装を直接呼ぶなら `import volregion; volregion.vol_rle_volume(region) -> 'int'`、台帳から引くなら `ops3d.get("vol_rle_volume")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

Voxel count of the region, computed on the runs (no decode).

Measured ~300x faster than summing the dense mask.

計算: 行ごとに重複・隣接 run を union に正規化してから
``sum(ends - starts)``(差は int64 で取るので run 数が多くても溢れない)。
返り値は Python の ``int``(voxel 個数、単位は voxel。物理体積 mm^3 が欲しければ
``spacing`` の積 ``sz*sy*sx`` を自分で掛ける — この op は spacing を受けない)。

入力は ``_require_rle`` で検証してから使う(``VolRLE`` 以外、shape・run 配列の
不整合、範囲外の run は ``ValueError``)。空の region は ``0`` を返す(エラーに
しない)。``vol_rle_decode`` してから ``sum()`` するのと同じ値を、密配列を作らずに
返すのが目的。``vol_rle_components`` の各成分にかければ成分ごとの体積になる。

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [rle_region_efficiency](../../../../examples_3d/rle_region_efficiency.py) — `py -3.11 examples_3d/rle_region_efficiency.py`

## 型が繋がる次の op(`measurement` を入力に取れる)

[vol_gaussian_psf](../restoration/vol_gaussian_psf.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [fresnel_reflectance](../optics/fresnel_reflectance.md) · [snell_angle](../optics/snell_angle.md)

## 同カテゴリ(`rle_region`)

[vol_rle_encode](vol_rle_encode.md) · [vol_rle_decode](vol_rle_decode.md) · [vol_rle_bbox](vol_rle_bbox.md) · [vol_rle_centroid](vol_rle_centroid.md) · [vol_rle_union](vol_rle_union.md) · [vol_rle_intersect](vol_rle_intersect.md) · [vol_rle_difference](vol_rle_difference.md) · [vol_rle_components](vol_rle_components.md)

---
*Provenance: volregion.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
