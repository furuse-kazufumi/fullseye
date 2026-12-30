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
version: 1.4.2  # fullseye lib version this note was generated for
---

# cad_read_step — 3D `part_stress` op

- **データ種**: `なし` → `table`(引数だけで決まる op —— 画像やデータの入力を取らない)
- **呼び出し**: `import fullseye as fs; fs.ledger.cad_read_step(path, *, tolerance_mm=0.01) -> 'dict'` (実装を直接呼ぶなら `import cadstress; cadstress.cad_read_step(path, *, tolerance_mm=0.01) -> 'dict'`、台帳から引くなら `ops3d.get("cad_read_step")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

STEP ファイルの部品を、mm の三角形の形として読み、宣言された単位と外形の寸法を添えて返す。

Read a part from a STEP file as triangles in mm, with the unit that the file declares and the outer size.

Uses ``cascadio`` when installed (``pip install "fullseye[step]"``), otherwise the built-in ``stepmesh`` reader.
``tolerance_mm`` is a tessellation target. The real distance from the CAD surface to the mesh can exceed it.
With cascadio that distance is unmeasured. Compare ``size_mm`` with the drawing before using the mesh.
オプションの cascadio を優先し、なければ内蔵リーダーを使う。実際の曲面からメッシュまでの距離は目標値を超える場合がある。
cascadio ではその距離を計測しない。使用前に ``size_mm`` を図面と照合する。

Args:
    path: a ``.step`` or ``.stp`` file.
    tolerance_mm: requested tessellation tolerance in mm.

Returns:
    ``vertices_mm (N,3)``, ``faces (M,3)``, ``size_mm`` (x, y, z), ``volume_mm3``, ``centroid_mm``, ``unit_in_file``
    (``None`` when the file names none; mm is then assumed), ``backend``, ``warnings`` and ``source``.
    ``bodies`` counts the separate pieces of the mesh: triangles that share a corner belong to one piece.
    ``part_count`` counts the named parts, the entries in ``parts``. One part can hold several pieces.
    ``solids`` counts the solids that the file places, touching or not, and is ``None`` when the reader cannot tell.
    ``parts`` lists named mesh occurrences with half-open vertex and triangle ranges and
    column-vector transforms from local mm to world mm. ``surfaces`` lists independent construction surfaces.
    Their ranges are ``None`` when the reader cannot isolate their triangles. The mesh includes all returned ranges.
    ``sampled_chord_error_mm`` is only available with stepmesh. ``tolerance_mm`` records the target.
    Volume and centroid combine the individually checked solid parts and are ``None`` for open, inverted or ambiguous geometry.
    ``mass_properties_reason`` explains unavailable volume and centroid.
    Parts that overlap are counted twice: two copies in the same place give twice the volume.
    :func:`cad_solve_stress` takes the table as its shape.
    部品と構築面は別々に名前と範囲を返す。体積と重心は部品別の検証結果から求め、検証できない場合は ``None``。
    ``bodies`` はメッシュの離れた塊の数で、角を共有する三角形は 1 つの塊に数える。
    ``part_count`` は名前のある部品の数(``parts`` の行数)で、1 つの部品に塊が 2 つ以上あることもある。
    ``solids`` はファイルが配置するソリッドの数で、触れていても別に数え、分からない時は ``None``。
    体積と重心を返せない理由も添える。

Raises:
    ValueError: the file is missing or invalid, the reader refuses it, or it holds no usable triangles.

呼び出し例 / call example::

    import cadstress
    part = cadstress.cad_read_step("bracket.step")
    print(part["backend"], part["unit_in_file"], part["size_mm"])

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
