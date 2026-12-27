---
layout: default
title: "スペックル写真対から表面応力の変化を求める / Surface stress change from a speckle photo pair"
lang: ja
---

# 自分の写真から応力地図を作る / Make a stress map from your photos

同じ画素寸法の基準・荷重写真と、材料だけを白にしたマスク PNG を用意する。穴・背景・遮蔽は黒。輪郭が動く場合は荷重写真にもマスクを描く。面内の定規で `mm_per_px` を求め、材料定数と窓を自分の撮影に合わせる。

Use equally sized reference and loaded photographs. The recipe reads colour channels so the displacement calculation can check for clipping before converting to luminance. Make a black-and-white mask for the reference photo with the material in white and holes, background and occlusions in black. Draw a second mask in the loaded photo if the outline moves. Measure the scale with a ruler in the specimen plane and set the material constants and windows for your test.

```python
import numpy as np
import fullseye as fs

mm_per_px = 0.05                    # 実測値に変更 / Set from your ruler
young_pa, poisson, yield_pa = 70e9, 0.33, 350e6  # アルミの例 / Example aluminium
mode = "plane_stress"               # 薄板 / Thin sheet
flow_px, strain_px = 21, 41
a, b = (fs.read_image(p, sort="color") for p in ("reference.png", "loaded.png"))
region = fs.read_image("reference-mask.png", sort="region")
target = region  # 輪郭が動く場合 / If the outline moves:
# target = fs.read_image("loaded-mask.png", sort="region")

d = fs.dic_displacement(a, b, flow_px, region=region, next_region=target)
e = fs.strain_from_displacement(d["u"], d["v"], strain_px, "green", region=region)
s = fs.stress_from_strain(*e, young_pa, poisson, mode, yield_pa,
                          region=region, strain_window=strain_px)
maps = {k + "_mpa": np.where(s["valid"], s[k] / 1e6, np.nan)
        for k in ("sx", "sy", "txy", "von_mises")}
notes = d["notes"] + s["notes"]
if np.any(d["valid"] & ~np.isfinite(e[0])):
    notes += ("Some displacement points lack strain-window support. Check strip width.",)
print("Windows (mm):", flow_px * mm_per_px, strain_px * mm_per_px)
print("Uniform biaxial stress (MPa):", s["uniform_biaxial_mpa"])
print(*notes, sep="\n")
np.savez_compressed("stress-map.npz", **maps, valid=s["valid"], yield_exceeded=s["yield_exceeded"],
                    near_edge=s["near_edge"], lighting_failed=d["lighting_failed"],
                    mm_per_px=mm_per_px, uniform_biaxial_mpa=s["uniform_biaxial_mpa"],
                    young_pa=young_pa, poisson=poisson, yield_pa=yield_pa, mode=mode,
                    flow_window_px=flow_px, strain_window_px=strain_px,
                    remaining_px=d["remaining_px"], residual=d["residual"], notes=notes)
```

変位 `u` は列・`v` は行の正方向で、単位は px。両方向で同じ倍率ならひずみは無次元なので、`mm_per_px` は窓幅と地図の座標に使う。変位窓には複数の斑点が入るようにし、ひずみ窓は見たい変化を平均で消さない幅にする。窓の直径の円が近くに収まらない細い帯は欠測になる。隣り合う部材はマスクで切り離す。部材の位置関係が入れ替わる場合は、対応するマスクを一組ずつ処理する。

`u` is positive toward increasing columns and `v` toward increasing rows. With a common scale in both axes, strain is dimensionless and the pixel pitch sets the map coordinates and physical window widths. Use an odd displacement window spanning several speckles and an odd strain window small enough to resolve the gradients you need. A strip that cannot accommodate a nearby disk of the window diameter returns missing values. Leave a black gap between separate parts. If parts exchange positions, run the recipe for each paired set of masks.

領域を指定すると、変位窓ごとの平均輝度とコントラストを既定で合わせる。領域を省略する従来の経路は照明補正なし。補正後の輝度残差を `residual` に記録し、照明が合わない窓は `lighting_failed` に印を付け、変位・応力は NaN にする。露光、焦点、照明を固定して撮影する。大きな面外運動や繰り返し模様は誤対応の原因になる。降伏超過は別のマスクに記録する。測れるのは写真間の表面応力変化で、既存の残留応力や厚さ方向の分布は求まらない。

With a region, the default matches mean brightness and contrast in each displacement window. Region-free calls use the original brightness calculation. `residual` is the RMS brightness difference after matching in this recipe. Incompatible lighting, for example newly clipped pixels or a changed tone curve, can set `lighting_failed` and leave NaN in the displacement and stress maps. Inspect `remaining_px` for unconverged motion. Lock exposure, focus and lighting. Out-of-plane motion and repeated patterns can produce mismatches. The export flags yield separately and shows elastic surface stress change between exposures. Pre-existing residual stress and through-thickness stress distributions are outside the method’s scope.

`near_edge` は画像端・穴・マスク境界からひずみ窓の半幅以内を示す。図の灰色帯に対応する。一様な引張でも縁では窓に入る標本が少なくなり、誤差の幅が変わる。応力が有効な点でも、灰色帯の内側には公称被覆率を適用しない。

`near_edge` marks points within half the strain window of an image, hole or mask boundary. These points form the grey band in the figure. The strain fit uses fewer samples there, even in uniform tension. Apply the nominal uncertainty coverage only outside the band. The `valid` mask still indicates where a stress estimate is available.

## 倍率の変化 / Magnification

`uniform_biaxial_mpa` は有効点での `(sx + sy) / 2` の中央値。応力地図にもその成分を残す。同じ一様な伸びはカメラ倍率、熱膨張、等二軸荷重から生じる。テレセントリックレンズで倍率変化を抑える。同じ面に温度も管理した無荷重の基準帯を写して倍率を測るか、第二カメラで奥行きの変化を測る。温度差を測った場合は `delta_temperature_k` と `thermal_expansion_per_k` を材料計算に渡せる。

`uniform_biaxial_mpa` is the median of `(sx + sy) / 2` over valid pixels. The maps retain that component. Camera magnification, thermal expansion and equal biaxial load can produce the same apparent stretch. Use a telecentric lens, include a temperature-controlled unloaded reference strip at the same depth to measure scale, or use a second camera to measure out-of-plane motion. With measured temperature changes, pass `delta_temperature_k` and `thermal_expansion_per_k` to the stress calculation.

## 無荷重写真で再現性を調べる / Check repeatability with no-load photos

荷重を変えずに別々の写真を撮り、部品の保持・移動・置き直しを本測定と同じ手順で行う。撮影条件・マスク・窓をそろえて同じ処理をする。無荷重の応力結果 `s0` から有効な成分だけ渡す。複数組なら各成分を先頭軸に積む。

Take the no-load pair with the same handling as the loaded pair, including how you hold, move and reposition the part. Match the imaging conditions, mask procedure and windows. Pass the valid components from the no-load result `s0` in Pa. For several pairs, stack each component along the first axis and use an interior mask common to those pairs and the loaded measurement.

```python
interior_mask = (region != 0) & ~s0["near_edge"] & ~s["near_edge"]
width = fs.stress_uncertainty(
    *(np.where(s0["valid"], s0[k], np.nan) for k in ("sx", "sy", "txy")),
    region=interior_mask,
)
print(width["half_width_mpa"], width["valid_fraction"], width["notes"])
```

半幅は成分別の経験値。荷重時の急勾配を窓で平均する偏りは含まない。校正領域の欠測が多い場合は半幅も NaN。

The component half-widths describe empirical repeatability. Averaging over sharp strain gradients introduces bias under load beyond what these no-load photos capture. If calibration has too many missing pixels, the half-width is NaN.

### 無荷重の実写 / Real unloaded photographs

Peshave ほかの [Zenodo 13375616](https://doi.org/10.5281/zenodo.13375616)（CC BY 4.0）からカメラ 0 の写真を使用した。アルミ材を仮定し、縁から 31 px より内側を集計した。変位窓 21 px、ひずみ窓 41 px では、静止写真対の見かけの von Mises 応力の中央値は 27 MPa、固定を外して約 1 mm 動かした対では 73 MPa だった。静止写真の公称 95% 半幅が動かした写真の面内垂直応力成分を覆った割合は、変位窓 21 px と 41 px で 21–39% だった。無荷重写真対でも本測定と同じ保持・移動を再現して校正する。

Using camera 0 photographs from [Peshave et al., Zenodo 13375616](https://doi.org/10.5281/zenodo.13375616) (CC BY 4.0), we assumed aluminium and measured interior pixels more than 31 px from the edge. With 21 px displacement and 41 px strain windows, the stationary pair gave a median apparent von Mises stress floor of 27 MPa. The pair taken after releasing one clamp and moving the specimen by about 1 mm gave 73 MPa. The nominal 95% half-widths from stationary photographs covered only 21–39% of the moved pair’s in-plane normal stress values (`sx` and `sy` across 21 px and 41 px displacement windows). Capture the unloaded pair with the same handling as the loaded pair. A change in out-of-plane pose can contribute to the apparent stress.

## 合成写真での検証 / Synthetic verification

チェックアウトを `PYTHONPATH` に入れて実行する。Kirsch 解を真値とし、ぼけ・低コントラスト・雑音・荷重・剛体運動を変えた場合に、無荷重写真から求めた半幅の被覆率を表示する。

Set `PYTHONPATH` to the checkout. The example compares with Kirsch's solution and prints held-out coverage separately for the interior and near the hole edge. It tests changed blur, contrast, noise, load and rigid motion using matched no-load calibration photos for each condition.

公称 95% の半幅に対し、合成写真での成分別被覆率は穴から 31 px より外の内部で 90.3–96.4%、穴の縁から 0–10 px では 25.5–77.1% だった。

With nominal 95% half-widths, measured component coverage was 90.3–96.4% in the interior more than 31 px from the hole and 25.5–77.1% in the first 10 px from the rim. Missing estimates counted as misses.

```console
python examples/poc_dic_stress.py --verify
```
