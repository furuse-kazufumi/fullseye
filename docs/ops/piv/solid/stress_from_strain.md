---
op: stress_from_strain
dim: piv
category: solid
in: image2d × image2d × image2d
out: table
gpu: なし
examples: [poc_dic_stress]
author: Kazufumi Furuse
license: Apache-2.0
version: 1.3.11  # fullseye lib version this note was generated for
---

# stress_from_strain — PIV `solid` op

- **データ種**: `image2d × image2d × image2d` → `table`
- **呼び出し**: `import fullseye as fs; fs.ledger.stress_from_strain(exx, eyy, exy, young_pa, poisson, mode, yield_stress_pa, *, delta_temperature_k=None, thermal_expansion_per_k=None, region=None, strain_window=None, displacement_window=None)` (実装を直接呼ぶなら `import dic; dic.stress_from_strain(exx, eyy, exy, young_pa, poisson, mode, yield_stress_pa, *, delta_temperature_k=None, thermal_expansion_per_k=None, region=None, strain_window=None, displacement_window=None)`、台帳から引くなら `opspiv.get("stress_from_strain")`)
- **GPU**: なし(CPU 参照実装のみ)

## 使い方

等方線形弾性のひずみから応力変化 [Pa] と降伏超過マスクを返す。

Use dimensionless strains and a finite positive Young's modulus and yield
stress in Pa. ``exy`` is tensor shear (half of engineering gamma).
``mode`` is required: "plane_stress" imposes sz=0 and "plane_strain"
imposes total ezz=0. Poisson's ratio must be in (-1, 0.5], with 0.5
allowed only in plane stress.
If supplied together, broadcastable ``delta_temperature_k`` and scalar
``thermal_expansion_per_k`` remove isotropic thermal strain, including the
constrained out-of-plane component in plane strain.

Returns elastic trial ``sx``, ``sy``, ``sz``, ``txy``, in-plane ``s1`` >=
``s2`` and 3-D ``von_mises`` and ``tresca`` (max minus min principal stress),
all in Pa. ``angle_deg`` points from +x towards +y in the input axes
(towards rows increasing for DIC). It is zero where ``isotropic`` marks an
undefined in-plane direction. ``yield_exceeded`` marks von Mises strictly
above the supplied yield stress and ``valid`` excludes those points and
NaNs. Use only valid values for elastic stress reporting. Yield screening
assumes a stress-free reference if the inputs are strain changes.

The scalar uniform_biaxial_mpa is the median of (sx + sy) / 2 over valid
points, expressed in MPa, or NaN if there are no valid points. The maps
retain that contribution. Notes explain that apparent uniform biaxial
stress can come from load, camera magnification or thermal expansion, and
flag a Young's modulus that might have been entered in MPa or GPa.
For 2-D maps, pass the same binary region and odd strain_window (in grid
nodes) used to fit the strain, and the displacement_window in the same
units. The returned near_edge mask flags material points within half the
larger window of an excluded sample (including outside the image). These estimates have less window support even in uniform
tension. Use nominal repeatability coverage only outside the marked band.

NaN and masked inputs propagate pointwise. Empty, infinite, complex or
non-broadcasting inputs and invalid material parameters raise ValueError. The small-elastic-
strain model estimates the surface stress change between photos. Plastic
deformation, pre-existing residual stress and depth profiles are outside
its scope.

``exy`` はテンソルせん断（工学せん断の半分）。平面応力・平面ひずみの指定は必須。
温度を補正するなら温度差と線膨張係数の両方を渡す。降伏超過点の値は弾性試算値で、
測定値として使わない。写真対から分かるのは表面での応力変化で、既存の残留応力、
深さ方向の分布、塑性域の応力は得られない。
有効点の (sx + sy) / 2 の中央値を MPa で別に返す。倍率変化・熱膨張・等二軸
荷重は写真対だけでは区別できず、一様成分は応力分布にも残る。
ひずみの計算と同じ領域と窓、変位の窓を渡すと、画像端・穴・マスク境界から
大きい方の窓の半幅以内に near_edge の印を返す。一様な引張でも窓内の標本が減るため、
公称被覆率の半幅は印の外で使う。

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

[dic_displacement](dic_displacement.md) · [strain_from_displacement](strain_from_displacement.md) · [stress_uncertainty](stress_uncertainty.md) · [correlation_quality](correlation_quality.md) · [speckle_quality](speckle_quality.md)

---
*Provenance: dic.py — PIV operator registry. この per-op ノートは `tools/opdocs.py md` が自動生成(手編集しない)。*

© 2026 Kazufumi Furuse — Fullseye operator documentation. Licensed under Apache-2.0.
