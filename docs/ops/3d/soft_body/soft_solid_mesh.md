---
op: soft_solid_mesh
dim: 3d
category: soft_body
in: mesh
out: table
gpu: なし
examples: [soft_ball_grip]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# soft_solid_mesh — 3D `soft_body` op

- **データ種**: `mesh` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.soft_solid_mesh(mesh, edge_mm, *, feature_angle_deg=30.0, min_dihedral_deg=5.0, max_volume_error=0.03, curved=True, refine=(), max_repair_s=10.0, seed=0) -> 'dict'` (実装を直接呼ぶなら `import softmesh; softmesh.soft_solid_mesh(mesh, edge_mm, *, feature_angle_deg=30.0, min_dihedral_deg=5.0, max_volume_error=0.03, curved=True, refine=(), max_repair_s=10.0, seed=0) -> 'dict'`、台帳から引くなら `ops3d.get("soft_solid_mesh")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

閉じた三角形の面の中を四面体で埋め、質の数字と一緒に返す(柔らかい物の計算の網)。

Fill a closed triangle surface with tetrahedra.

Args:
    mesh: ``(vertices (N,3), faces (M,3))``, mm, closed.
    edge_mm: wanted edge length of the tetrahedra, mm.  Half of it gives about 8 times the tetrahedra.
    feature_angle_deg: surface edges that bend by more than this are kept as sharp lines.
    min_dihedral_deg: the mesh is refused when an angle between two faces of a tetrahedron stays below this.
    max_volume_error: the mesh is refused when its volume differs by more than this fraction from the surface's volume.
    refine: places with shorter edges, ``[{"center_mm": (x, y, z), "radius_mm": r, "edge_mm": e}]``, for example where a contact is expected;
        the edges grow back to ``edge_mm`` outside the radius.
    curved: also return the middles of the outside edges on the true surface; :mod:`softbody` then uses curved elements.
    seed: the points are spread at random; the same seed gives the same mesh.  Up to five spreads are tried; where the solid leaves the surface
        by more than a tenth of the edge length it is made again with shorter edges there.
    max_repair_s: about how long that repair may take.  It is counted in work, not by the clock, so on one computer the same call
        gives the same mesh; on another computer rounding can lead to another mesh.  0 = no
        repair.  Sharp edges of holes are not forced into the mesh, so the repair does not always succeed (12 mm box with a 5 mm void:
        9.39 mm3 in the void become 0.83 at 2.1 mm edges and 2.75 become 1.26 at 1.6 mm; with 17 instead of 10, 0.12 and 0.17.  At 1.1 mm the
        1.69 mm3 stay even with 60: none of 18 further tries closes the skin better).  A body that follows its surface costs no repair.  What is still wrong at the end is in ``quality`` and in a warning.

Returns:
    ``nodes (N,3)``, ``tets (M,4)`` (positive volume), ``surface`` = ``(nodes, triangles)`` outward, and ``quality``: a table with
    ``min_dihedral_deg`` (smallest angle between two faces), ``n_inverted``, ``surface_closed``, ``outside_mm3`` / ``outside_depth_mm`` (material outside the surface, in a hole or a
    groove, and how deep), ``missing_mm3`` (room inside the surface that is not filled), ``follows_surface`` (False comes with a warning), ``volume_mm3``, ``edge_mm``, ``volume_error`` (fraction, signed; of the curved elements with ``curved``), ``surface_volume_mm3``, ``surface_distance_mm`` (largest distance of a
    vertex of the input from the nearest outside node: a coarse mesh leaves out details of that size).

With ``curved``: ``curved_edges (K,2)`` and ``curved_points (K,3)``.

Raises:
    ValueError: the surface is open, turned inconsistently or without volume; ``edge_mm`` is too coarse or too fine for it; the
    quality or the volume misses the limits.  The message says which.

呼び出し例 / call example::

    import numpy as np
    import softmesh
    V = np.array([[x, y, z] for x in (0, 10) for y in (0, 10) for z in (0, 10)], float)
    F = [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
    m = softmesh.soft_solid_mesh((V, np.array(F)), 4.0)          # a 10 mm cube
    assert abs(m["quality"]["volume_mm3"] - 1000) < 1e-6 and m["quality"]["min_dihedral_deg"] > 5

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [soft_ball_grip](../../../../examples_3d/soft_ball_grip.py) — `py -3.11 examples_3d/soft_ball_grip.py`

## 型が繋がる次の op(`table` を入力に取れる)

[ppf_pose_hypotheses](../match_pose/ppf_pose_hypotheses.md) · [pose_nms_symmetry](../match_pose/pose_nms_symmetry.md) · [fuse_to_voxel](../fusion/fuse_to_voxel.md) · [cylinder_stitch](../curvilinear/cylinder_stitch.md) · [soft_equilibrium](soft_equilibrium.md) · [soft_grip](soft_grip.md) · [cable_shape](cable_shape.md) · [cad_solve_stress](../part_stress/cad_solve_stress.md)

## 同カテゴリ(`soft_body`)

[soft_box_mesh](soft_box_mesh.md) · [soft_material](soft_material.md) · [soft_equilibrium](soft_equilibrium.md) · [soft_grip](soft_grip.md) · [cable_properties](cable_properties.md) · [cable_shape](cable_shape.md) · [cable_stiffness_from_shape](cable_stiffness_from_shape.md)

---
*Provenance: softmesh.py — 3D operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
