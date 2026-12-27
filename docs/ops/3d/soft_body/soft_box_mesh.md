---
op: soft_box_mesh
dim: 3d
category: soft_body
in: 
out: table
gpu: なし
examples: [soft_ball_grip]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.7  # fullseye lib version this note was generated for
---

# soft_box_mesh — 3D `soft_body` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.soft_box_mesh(size_mm, divisions) -> 'dict'` (実装を直接呼ぶなら `import softmesh; softmesh.soft_box_mesh(size_mm, divisions) -> 'dict'`、台帳から引くなら `ops3d.get("soft_box_mesh")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

直方体の四面体の網を規則正しく作る(柔らかい物の計算の網)。

A box from the origin to ``size_mm`` as a regular tetrahedral mesh (6 per brick, all diagonals the same way).

Args:
    size_mm: ``(x, y, z)`` lengths.
    divisions: ``(nx, ny, nz)`` bricks.

Returns:
    ``{"nodes", "tets", "surface", "quality"}`` as :func:`soft_solid_mesh`.

Raises:
    ValueError: a length not above 0, a division below 1.

呼び出し例 / call example::

    import softmesh
    m = softmesh.soft_box_mesh((20, 10, 10), (4, 2, 2))
    assert len(m["tets"]) == 6 * 4 * 2 * 2 and abs(m["quality"]["volume_mm3"] - 2000) < 1e-9

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [soft_ball_grip](../../../../examples_3d/soft_ball_grip.py) — `py -3.11 examples_3d/soft_ball_grip.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [soft_equilibrium](soft_equilibrium.md) · [soft_grip](soft_grip.md) · [cable_shape](cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md) · [cad_compare_photo](../part_stress/cad_compare_photo.md)

## 同カテゴリ(`soft_body`)

[soft_solid_mesh](soft_solid_mesh.md) · [soft_material](soft_material.md) · [soft_equilibrium](soft_equilibrium.md) · [soft_grip](soft_grip.md) · [cable_properties](cable_properties.md) · [cable_shape](cable_shape.md) · [cable_stiffness_from_shape](cable_stiffness_from_shape.md)

---
*Provenance: softmesh.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
