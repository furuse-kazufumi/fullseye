---
op: dic_displacement
dim: piv
category: solid
in: image2d × image2d
out: table
gpu: なし
examples: [poc_dic_stress]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.12  # fullseye lib version this note was generated for
---

# dic_displacement — PIV `solid` op

- **データ種**: `image2d × image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.dic_displacement(prev, nxt, window=21, *, region=None, next_region=None, max_passes=8, motion_tolerance_px=0.08, residual_limit=0.35)` (実装を直接呼ぶなら `import dic; dic.dic_displacement(prev, nxt, window=21, *, region=None, next_region=None, max_passes=8, motion_tolerance_px=0.08, residual_limit=0.35)`、台帳から引くなら `opspiv.get("dic_displacement")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

写真対からひずみ用の変位を求める。剛体を合わせ、全解像度で局所変位を反復する。

Estimate reference-to-target displacement for strain from equal-shape
grayscale images on a common intensity scale. Use odd pixel windows and
matching binary masks (0/1 or 0/255). Supply both masks if the outline moves.
Four-connected parts are paired by mutually nearest mask centroids and
processed independently. Use separate calls with paired masks if parts
can swap positions. Reject unsupported areas too narrow to contain a
nearby window-diameter disk.

Returns image-shaped fields u (columns), v (rows), valid, remaining_px
(last correction magnitude) and residual (local RMS brightness difference
after the smooth warp), plus English notes. Displacement includes rigid
motion and uniform expansion. Use Green–Lagrange strain to account for
finite rigid rotation. Unobservable, unmatched or unconverged displacements
are NaN. Diagnostics are NaN where they cannot be evaluated. A window
needs two-axis texture, a correction within motion_tolerance_px after at
most max_passes, and an RMS at most residual_limit times local reference
contrast (intensity standard deviation).

With a reference region, local brightness and contrast matching is on by
default, RGB is converted to luminance, and residual is measured after light
matching. The boolean lighting_failed field marks windows whose brightness
pattern does not match after that, including changed clipping. Blur, noise,
a large movement or a different part set it too. Such windows return NaN
displacement. A note gives the share when it exceeds 1 % of the part. Without a region the original grayscale path and
raw brightness residual apply.

Invalid shapes, masks or controls raise ValueError. Assumes small, smooth
in-plane deformation and stable focus. Repeated patterns can
match the wrong speckle; residual checks do not resolve camera magnification,
out-of-plane motion or thermal expansion.

変位は列・行の順で画素単位。4 連結領域ごとに剛体を合わせ、滑らかな
変位で元の像を戻して再計測する。回転と一様な伸びを含むので Green ひずみ
を使う。移動する輪郭には両方のマスクを渡す。細すぎる帯、模様不足、未収束
の点は NaN。領域指定時は RGB を輝度に変換し、窓ごとに平均輝度と濃淡を
合わせる。補正後の輝度残差は元画像と同じ単位。その後も明暗が合わない窓は
lighting_failed に印を付ける(ぼけ・雑音・大きな動き・別の部品でも付く)。
部品の 1 % を超えたら割合を notes に書く。領域省略時は従来どおり無補正。
焦点を固定し、カメラ倍率や面外運動は別に調べる。

## 詳しい使い方ガイド

- [piv_displacement ファミリ ガイド](../guides/piv_displacement.md)

## 参考(サンプルデータ・文献)

- [サンプルデータ カタログ(DL URL / ライセンス)](../../SAMPLES.md) — 2-D は skimage.data(BSD/public)+ 合成、3-D は実データ源(Stanford/PDS 等)の DL URL。
- [演算子の来歴・参考文献](../../../REFERENCES.md) — この op 族の元になった研究/手法の出典。
- アルゴリズムの正典(著者・年)と用途は上記**ファミリ使い方ガイド**に記載。

## 実行できる例(この op を実際に呼ぶ検証済みサンプル)

- [poc_dic_stress](../../../../examples/poc_dic_stress.py) — `py -3.11 examples/poc_dic_stress.py`

## 型が繋がる次の op(`table` を入力に取れる)

—

## 同カテゴリ(`solid`)

[strain_from_displacement](strain_from_displacement.md) · [stress_from_strain](stress_from_strain.md) · [stress_uncertainty](stress_uncertainty.md) · [correlation_quality](correlation_quality.md) · [speckle_quality](speckle_quality.md)

---
*Provenance: dic.py — PIV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
