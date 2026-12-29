---
op: cad_read_step
dim: 3d
category: part_stress
in: 
out: table
gpu: なし
examples: [cad_stress_photo]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.0  # fullseye lib version this note was generated for
---

# cad_read_step — 3D `part_stress` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.cad_read_step(path, *, tolerance_mm=0.01) -> 'dict'` (実装を直接呼ぶなら `import cadstress; cadstress.cad_read_step(path, *, tolerance_mm=0.01) -> 'dict'`、台帳から引くなら `ops3d.get("cad_read_step")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

STEP ファイルの部品を、mm の三角形の形として読み、宣言された単位と外形の寸法を添えて返す。

Read a part from a STEP file as triangles in mm, with the unit that the file declares and the outer size.

Needs the optional package ``cascadio`` (``pip install cascadio``).  Curved faces become flat triangles that stay within ``tolerance_mm``.
★Compare ``size_mm`` with the drawing.  A file whose unit is wrong gives a part that is 1000 times too large or too small, and the stress under
a load in MPa then still looks right; only the size and the displacement show the mistake.

Args:
    path: a ``.step`` or ``.stp`` file.  A file with several bodies is read as one shape.
    tolerance_mm: largest distance between a curved face and its triangles.

Returns:
    ``vertices_mm (N,3)``, ``faces (M,3)``, ``size_mm`` (x, y, z), ``volume_mm3``, ``centroid_mm``, ``unit_in_file`` (``None`` when the file
    names none; mm is then assumed), ``bodies`` (separate pieces), ``parts`` (all part names), ``warnings`` and ``source``.
    Volume and centroid combine the individually checked parts and are both ``None`` if any part fails; ``warnings`` then names the part.
    Parts that overlap are counted twice: two copies in the same place give twice the volume.
    :func:`cad_solve_stress` takes the table as its shape.

Raises:
    ImportError: ``cascadio`` is not installed; the message says how to install it.
    ValueError: the file is missing or not a STEP file, it cannot be converted, or it holds no surface.

呼び出し例 / call example::

    import cadstress
    part = cadstress.cad_read_step("bracket.step")
    print(part["unit_in_file"], part["size_mm"])           # compare with the drawing before anything else

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [cad_stress_photo](../../../../examples_3d/cad_stress_photo.py) — `py -3.11 examples_3d/cad_stress_photo.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](../curvilinear/cylinder_stitch.md) · [soft_equilibrium](../soft_body/soft_equilibrium.md) · [soft_grip](../soft_body/soft_grip.md) · [cable_shape](../soft_body/cable_shape.md) · [cad_solve_stress](cad_solve_stress.md)

## 同カテゴリ(`part_stress`)

[cad_solve_stress](cad_solve_stress.md) · [cad_compare_photo](cad_compare_photo.md)

---
*Provenance: cadstress.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
