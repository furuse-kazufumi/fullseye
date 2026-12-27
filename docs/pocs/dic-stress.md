---
layout: default
title: "スペックル写真対から表面応力の変化を求める / Surface stress change from a speckle photo pair"
lang: ja
---

# スペックル写真対から表面の応力変化を求める / Surface stress change from a speckle photo pair

穴半径 100 px、遠方引張 100 MPa の合成アルミ板を Kirsch 解で検証する。窓から穴の背景を除くと、穴の縁から 10–31 px の von Mises 応力の平均誤差は +34.13 MPa から +8.33 MPa に下がった。同じ帯の平均絶対誤差は 14.79 MPa。0–10 px は応力表示から外す。

The example uses synthetic photographs of an aluminium plate with a 100 px hole radius and a remote tensile load of 100 MPa. The table compares the same photo pair and same window sizes against the Kirsch solution. Errors are estimate minus truth.

![基準と荷重の写真、推定、真値、誤差、区間半幅、回転像 / Reference and loaded photos, estimate, truth, errors, interval half-width and rotation](../articles/assets/poc/poc_dic_stress/stress.png)

| 穴からの距離 / Distance from hole | 領域なし / No mask, mean ± SD (MPa) | 領域あり / Masked, mean ± SD (MPa) | 有効点 / Masked support |
|---|---:|---:|---:|
| 0–10 px | +133.25 ± 112.98 | +18.12 ± 25.53 | 6,280 / 6,596 |
| 10–31 px | +34.13 ± 50.58 | +8.33 ± 16.20 | 15,900 / 15,900 |
| 31–60 px | +3.08 ± 13.99 | +3.14 ± 14.04 | 26,528 / 26,528 |
| 60–400 px | −1.09 ± 13.45 | −0.48 ± 12.82 | 434,852 / 434,852 |

Set `PYTHONPATH` to the checkout root when running from source.

    python examples/poc_dic_stress.py --verify --figure _cx/stress.png

`optical_flow_lk` に基準・荷重写真それぞれのマスクを渡し、`strain_from_displacement` の `region` には基準マスクを渡す。欠測点や標本不足は NaN。`stress_from_strain` は平面応力か平面ひずみの明示が必要で、`exy` は工学せん断ひずみの半分。応力は Pa、`stress_uncertainty` の区間半幅は MPa。

Use separate masks in `optical_flow_lk` when the outline moves and pass the reference mask to `strain_from_displacement`. Choose the plane-stress or plane-strain model explicitly. Pass tensor shear `exy`, half the engineering shear strain. Report stress only where `stress_from_strain` returns `valid`. The yield flag uses the von Mises elastic trial stress and assumes a stress-free reference when screening a stress change.

応力集中係数は、孔縁から 10–90 px の周方向応力を孔縁へ外挿して 2.815 ± 0.411、Kirsch の真値は 3.000。校正 32 試行で求めた公称 95% の区間は、独立な 32 雑音試行において 10–31 px の点別誤差を 96.50%、応力集中係数を 31 回被覆した。

The example extrapolates hoop stress from 10–90 px to the rim with freely fitted coefficients in the Kirsch radial and angular basis and divides by the known remote load. Calibration reruns the entire pipeline with independent Gaussian noise of 0.01 full-scale RMS in each exposure. The interval therefore includes the effect of the windows and the bias on this known specimen. Apply the interval only to exchangeable conditions. Nearby pixels share windows, so their errors are correlated.

無荷重で 1° 回した厳密な変位の Green–Lagrange 応力は数値ゼロ。撮影像から拘束なしのアフィン写像を当てはめると、微小ひずみの 15.91 MPa に対して Green–Lagrange は 0.46 MPa。局所フローだけでは Green–Lagrange でも中央値 116.41 MPa の偽応力が残る。

A rigid rotation has zero true stress change. On the synthetic images, an unconstrained whole-part affine fit recovered a 1.000° rotation and reduced apparent stress from 15.91 MPa with infinitesimal strain to 0.46 MPa with Green–Lagrange strain. The pointwise flow gradient still gave a median false stress of 116.41 MPa. The affine fit is used for the rotation check, where the motion is spatially uniform.

**測れる量 / Measurement scope.** 写真対が与えるのは表面の応力変化だけ。撮影前からある残留応力や板厚方向の応力は求まらない。降伏を超えた値は弾性試算値として扱う。 Two photographs give the change of stress at the surface between exposures. Pre-existing residual stress, depth profiles and stresses in plastic flow are outside the method’s scope.
