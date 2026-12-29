---
op: find_deformable_shape_model
dim: matchreg
category: featmatch
in: table × image2d
out: table
gpu: なし
examples: [shape_match_deform]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# find_deformable_shape_model — MATCHREG `featmatch` op

- **データ種**: `table × image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.find_deformable_shape_model(model, image, *, angles=None, max_displacement=None, max_slope=0.25, min_score=0.5, min_explained=0.55, max_matches=1, grid_pitch=None, smooth_sigma=None)` (実装を直接呼ぶなら `import shapematch; shapematch.find_deformable_shape_model(model, image, *, angles=None, max_displacement=None, max_slope=0.25, min_score=0.5, min_explained=0.55, max_matches=1, grid_pitch=None, smooth_sigma=None)`、台帳から引くなら `opsmatchreg.get("find_deformable_shape_model")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

形状モデルの剛体姿勢に、滑らかで有界の法線変位を加えて照合する。

Find a shape with bounded local edge motion after a rigid match.

Parameters
----------
model : dict
    ``create_shape_model`` result with its template, including saved tables.
    テンプレートつきの形状モデル。保存した表も可。
image : array-like
    Finite 2-D grayscale image in [0, 1]. Fill masked pixels explicitly.
    有限な [0, 1] の濃淡画像。マスクされた画素は明示的な値で埋める。
angles : sequence of float or None
    Rigid search angles in degrees, counterclockwise like ``find_shape_model``.
    ``None`` searches zero only. / 剛体探索角度（反時計回りの度）。既定は 0 度。
max_displacement : float or None
    Displacement cap in pixels. The default is 8% of the longest model-edge
    span. An explicit cap is in [0, 64] pixels. Zero disables fitting.
    変位の上限。既定はモデルの縁の最長幅の 8%。明示値は [0, 64] px。0 で変位推定を無効にする。
max_slope : float
    Limit in [0, 1] on the vector change per pixel between adjacent nodes.
    Zero disables fitting. / 隣接格子点間の変位差の上限 [px/px]。0 で変位推定を無効にする。
min_score, min_explained : float
    Acceptance thresholds in [0, 1], for average edge agreement and the
    fraction of model points with supporting edges. / 一致度と点の支持率の下限。
max_matches : int
    Maximum number of distinct parts to return. The default is one.
    返す部品数の上限。既定は一つ。
grid_pitch, smooth_sigma : float or None
    Target node pitch (at least 1 px) and Gaussian smoothing sigma for
    fitting ([0, 64] px). The defaults are 15% and about 0.5% of the
    longest model-edge span, respectively. The sampling floor for the
    default sigma is 0.65 px.
    格子の目標間隔 (1 px 以上) と変位推定のガウス平滑化 σ ([0, 64] px)。
    既定は最長幅の 15% と約 0.5%。既定の σ は 0.65 px 以上。

Returns
-------
dict
    ``row``, ``col`` and ``pose_angle`` give the rigid pose (including any
    taught origin). ``angle`` is the selected search angle. The pose absorbs
    the best rigid motion of the fitted field, weighted by central edge
    support. When translation alone follows the supported warp within half
    a pixel, the fit keeps the search angle and a zero field. ``grid_rows`` and ``grid_cols``
    are increasing template pixel coordinates. Bilinearly interpolate
    ``displacement[i, j] = (drow, dcol)`` on those axes and add it in scene
    pixels after applying the rigid pose with ``pose_angle``.
    With a taught origin, rotate offsets about that origin before adding the
    reported position. Otherwise, rotate about ``(shape - 1)/2``, subtract
    ``shape//2`` in the rotated template canvas and then add the position.
    ``max_displacement`` is the largest grid-vector norm. The ``score`` is
    the rigid score for a retained rigid pose or the verified edge agreement
    for a fit. ``explained_fraction`` is the share of model edge points with
    support. ``missing_edge_fraction`` is its complement. Missing, weak or
    misaligned edges contribute zero to the fit. A rigid match has a zero field.
    ``supported`` is a boolean array on the displacement grid. A false node
    indicates that its displacement relies on regularization. Interpolating
    through such a node also uses an unsupported estimate.
    ``visible_ends`` flags the ends in increasing template coordinates along
    the longest edge span. ``partly_seen`` is true if the frame clips model
    edges, an end is inferred hidden or fewer than 90% of model points have
    support. Unsupported points can arise from occlusion, absent features or
    weak agreement.
    ``matches`` contains the distinct parts, best score first. The top-level
    pose and field describe the first match. Suppression uses shared
    supporting scene edges. ``ambiguous`` flags a different search angle
    within 0.02 of the score on the same edges. If ``found`` is false, ``matches`` is empty
    and pose, grids, displacement, ``supported``, ``visible_ends``,
    ``missing_edge_fraction`` and maximum are ``None``.
    ``angle`` は探索角。中心付近の支持を重みとして剛体成分を ``row``, ``col``,
    ``pose_angle`` に移し、この姿勢に画像座標の残差変位を加える。半画素以内で平行移動が
    一致する場合は探索角と零変位を返す。剛体候補では元の剛体スコアを返す。
    ``explained_fraction`` は支持されたモデル点の割合、``missing_edge_fraction`` はその補数。
    ``supported`` が偽の格子点は正則化による推定値。
    ``visible_ends`` はモデル長手方向の両端の可視性。画面端での切れ、端の遮蔽推定、支持率 90% 未満の
    いずれかで ``partly_seen`` が真。遮蔽、特徴の欠落、低い一致度はいずれも支持率を下げる。
    ``matches`` は部品ごとに一つでスコア順。先頭が代表姿勢となる。
    同じ画像の縁を説明する別角度とのスコア差が 0.02 以下なら ``ambiguous`` が真。未検出時は候補なし。

Raises
------
ValueError
    Malformed model, image or settings. / 入力または設定が不正。

Notes
-----
Scale is fixed. Parts differing by one small mark can match the same model.
A fit must improve the verification score by 0.03 to replace a verified
rigid pose on the same scene edges. Rigid verification can use the original
image gradients and the smoothed intensity pattern for fine texture.
Fitting requires support at each visible end and major connected edges.
A large enclosed edge component with almost no support is rejected when
the surrounding outline remains visible. A fit at the displacement or slope
limit is refused. The bounds apply to the fitted grid vectors. On retry, the
combined pose and field must explain at least 94% of edge points. Edges
constrain normal motion. Tangential motion in particular depends on regularization.
倍率は固定。小さな印が一つ違う部品も一致しうる。同じ画像の縁では、検証スコアが 0.03 以上
改善する変位推定だけを剛体姿勢に優先する。細かい模様の剛体照合は元の勾配と平滑化した濃淡でも
検証する。可視端と主な連結エッジ成分に支持が必要。外縁に支持があり、囲まれた大きな成分の
支持がほぼない候補は棄却する。上限に達した格子の変位または勾配は棄却する。再試行では姿勢と
変位を合わせた支持率が 94% 以上必要。接線方向の変位は特に正則化に依存する。

Measured on fully visible synthetic parts with default motion bounds. Motion
is the imposed peak displacement as a share of the longest model-edge span.
The angle bank samples 11 angles in 3-degree steps about the true angle.
A dash means that angle setting was untried. / 全体が写った合成画像での既定上限による実測。
変位比は加えた最大変位をモデルの縁の最長幅で割った値。11 角度は真値を中心に 3 度刻み。— は未試行。

| Bend and part / 変形と形状 | Motion / 変位比 | True angle / 真の角 | 11 angles / 11 角度 |
| --- | --- | --- | --- |
| S bend, thin / 薄板の S 字 | 4.00% | 1/1 | — |
| S bend, thin / 薄板の S 字 | 5.79% | 1/1 | 1/1 |
| S bend, thin / 薄板の S 字 | 6.61% | 0/1 | 1/1 |
| S bend, compact / 幅広板の S 字 | 7.36% | 0/1 | 1/1 |
| Dent, drilled / 穴あき板のへこみ | 7.25% | 0/1 | 1/1 |
| Dent, textured / 模様板のへこみ | 4.49% | 0/1 | — |
| Dent, textured / 模様板のへこみ | 7.69% | 0/1 | 0/1 |
| Stretch, textured / 模様板の伸び | 7.69% | 1/1 | — |
| Stretch, compact / 幅広板の伸び | 10.00% | 0/1 | — |

## 詳しい使い方ガイド

- [matching_registration ファミリ ガイド](../guides/matching_registration.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [shape_match_deform](../../../../examples/shape_match_deform.py) — `py -3.11 examples/shape_match_deform.py`

## 型が繋がる次の op(`table` を入力に取れる)

[features_match](features_match.md) · [ransac_homography](ransac_homography.md) · [ransac_fundamental](ransac_fundamental.md) · [registration_to_flow2d](../intensityreg/registration_to_flow2d.md)

## 同カテゴリ(`featmatch`)

[features_sift](features_sift.md) · [features_orb](features_orb.md) · [features_match](features_match.md) · [ransac_homography](ransac_homography.md) · [ransac_fundamental](ransac_fundamental.md) · [features_accuracy_table](features_accuracy_table.md)

---
*Provenance: shapematch.py — MATCHREG operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
