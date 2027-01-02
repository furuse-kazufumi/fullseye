---
op: rectify_deformable_shape_match
dim: matchreg
category: featmatch
in: table × image2d × table
out: table
gpu: なし
examples: [shape_match_deform_inspect]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.4.6  # fullseye lib version this note was generated for
---

# rectify_deformable_shape_match — MATCHREG `featmatch` op

- **データ種**: `table × image2d × table` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.rectify_deformable_shape_match(model, image, match, *, scene_valid=None)` (実装を直接呼ぶなら `import shapematch; shapematch.rectify_deformable_shape_match(model, image, match, *, scene_valid=None)`、台帳から引くなら `opsmatchreg.get("rectify_deformable_shape_match")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

変形照合を教示画像の座標に戻し、画素の可視性と格子の支持を示す。

Sample a deformable match in template coordinates and return visibility and field support masks.

Parameters
----------
model : dict
    The shape model used for the match, with its original template and origin.
    照合に使用した、元のテンプレートと原点を持つモデル。
image : array-like
    The scene image used for the match, finite 2-D grayscale in [0, 1].
    照合に使用した、有限な [0, 1] の二次元濃淡画像。
match : dict
    The result of ``find_deformable_shape_model`` or one entry in its ``matches``.
    照合結果の表、または ``matches`` の候補一件。保存した表も可。
scene_valid : array-like of bool or None
    True for scene pixels available to sample. Supply this mask for known occluders.
    参照可能な入力画素が真。既知の遮蔽物はここで除く。

Returns
-------
dict
    ``image`` is the bilinearly sampled scene, in the template's shape and scale.
    ``unseen`` marks positions outside the scene or using an invalid scene pixel
    with nonzero weight. These positions have value zero in ``image``. ``unsupported``
    marks locations whose bilinear field estimate uses an unsupported node or
    clamps a nonzero field outside its grid. A zero field uses the pose outside the grid.
    ``valid`` is true where both masks are false. For a miss the image is zero,
    both masks are true, and ``valid`` is false everywhere.
    ``image`` は教示画像と同じ形・濃淡尺度で双線形補間した入力像。``unseen`` は画面外か無効な入力画素が
    補間に寄与した場所で真、その画素値は零。``unsupported`` は支持されない節点が寄与したか、
    格子外で非零の場を端の値に固定した場所で真。零変位の場合は格子外でも姿勢を使う。
    ``valid`` は両マスクが偽の場所。未検出時は画像が零、両マスクが真、``valid`` はすべて偽。

Raises
------
ValueError
    Invalid model, image, match, or mask. / モデル、画像、照合結果、マスクに不正な入力。

Notes
-----
The masks describe sampling and node support. Interior occlusion requires scene
visibility information. Tangential motion between edges can rely on regularization
even where the mask permits sampling. See the match's ``field_confirmed`` for the
whole-field check and ``shape_departures`` for evidence of local deviations.
マスクは標本の可視性と節点の支持を表す。内部の遮蔽には入力の可視情報が必要。
有効画素でも縁の間の接線変位は正則化に依存しうる。場全体は ``field_confirmed``、
局所のずれは ``shape_departures`` を参照する。

## 詳しい使い方ガイド

- [matching_registration ファミリ ガイド](../guides/matching_registration.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [shape_match_deform_inspect](../../../../examples/shape_match_deform_inspect.py) — `py -3.11 examples/shape_match_deform_inspect.py`

## 型が繋がる次の op(`table` を入力に取れる)

[features_match](features_match.md) · [ransac_homography](ransac_homography.md) · [ransac_fundamental](ransac_fundamental.md) · [find_deformable_shape_model](find_deformable_shape_model.md) · [registration_to_flow2d](../intensityreg/registration_to_flow2d.md)

## 同カテゴリ(`featmatch`)

[features_sift](features_sift.md) · [features_orb](features_orb.md) · [features_match](features_match.md) · [ransac_homography](ransac_homography.md) · [ransac_fundamental](ransac_fundamental.md) · [features_accuracy_table](features_accuracy_table.md) · [find_deformable_shape_model](find_deformable_shape_model.md)

---
*Provenance: shapematch.py — MATCHREG operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
