---
layout: default
title: "スペックル写真対から表面応力の変化を求める / Surface stress change from a speckle photo pair"
lang: ja
---

# 自分の写真から応力地図を作る / Make a stress map from your photos

同じ画素寸法の基準・荷重写真と、材料だけを白にしたマスク PNG を用意する。穴・背景・遮蔽は黒。輪郭が動く場合は荷重写真にもマスクを描く。面内の定規で `mm_per_px` を求め、材料定数と窓を自分の撮影に合わせる。

Use equally sized reference and loaded photographs. Colour files are read as grayscale. Make a black-and-white mask for the reference photo with the material in white and holes, background and occlusions in black. Draw a second mask in the loaded photo if the outline moves. Measure the scale with a ruler in the specimen plane and set the material constants and windows for your test.

```python
import numpy as np
import fullseye as fs

mm_per_px = 0.05                    # 実測値に変更 / Set from your ruler
young_pa, poisson, yield_pa = 70e9, 0.33, 350e6  # アルミの例 / Example aluminium
mode = "plane_stress"               # 薄板 / Thin sheet
flow_px, strain_px = 21, 41
a, b = (fs.read_image(p) for p in ("reference.png", "loaded.png"))
region = fs.read_image("reference-mask.png", sort="region")
target = region  # 輪郭が動く場合 / If the outline moves:
# target = fs.read_image("loaded-mask.png", sort="region")

d = fs.dic_displacement(a, b, flow_px, region=region, next_region=target)
e = fs.strain_from_displacement(d["u"], d["v"], strain_px, "green", region=region)
s = fs.stress_from_strain(*e, young_pa, poisson, mode, yield_pa)
maps = {k + "_mpa": np.where(s["valid"], s[k] / 1e6, np.nan)
        for k in ("sx", "sy", "txy", "von_mises")}
notes = d["notes"] + s["notes"]
if np.any(d["valid"] & ~np.isfinite(e[0])):
    notes += ("Some displacement points lack strain-window support. Check strip width.",)
print("Windows (mm):", flow_px * mm_per_px, strain_px * mm_per_px)
print("Uniform biaxial stress (MPa):", s["uniform_biaxial_mpa"])
print(*notes, sep="\n")
np.savez_compressed("stress-map.npz", **maps, valid=s["valid"], yield_exceeded=s["yield_exceeded"],
                    mm_per_px=mm_per_px, uniform_biaxial_mpa=s["uniform_biaxial_mpa"],
                    young_pa=young_pa, poisson=poisson, yield_pa=yield_pa, mode=mode,
                    flow_window_px=flow_px, strain_window_px=strain_px,
                    remaining_px=d["remaining_px"], residual=d["residual"], notes=notes)
```

変位 `u` は列・`v` は行の正方向で、単位は px。両方向で同じ倍率ならひずみは無次元なので、`mm_per_px` は窓幅と地図の座標に使う。変位窓には複数の斑点が入るようにし、ひずみ窓は見たい変化を平均で消さない幅にする。窓の直径の円が近くに収まらない細い帯は欠測になる。隣り合う部材はマスクで切り離す。部材の位置関係が入れ替わる場合は、対応するマスクを一組ずつ処理する。

`u` is positive toward increasing columns and `v` toward increasing rows. With a common scale in both axes, strain is dimensionless and the pixel pitch sets the map coordinates and physical window widths. Use an odd displacement window spanning several speckles and an odd strain window small enough to resolve the gradients you need. A strip that cannot accommodate a nearby disk of the window diameter returns missing values. Leave a black gap between separate parts. If parts exchange positions, run the recipe for each paired set of masks.

比較できない点は NaN。残り変位 `remaining_px` と輝度残差 `residual` を見て、重なり・模様・照明を確認する。撮影中は露光、焦点、照明を固定する。大きな面外運動や繰り返し模様は誤対応の原因になる。降伏超過は別のマスクに記録する。測れるのは写真間の表面応力変化で、既存の残留応力や厚さ方向の分布は求まらない。

Missing estimates appear as NaN. Inspect `remaining_px` and the RMS intensity `residual` for mask, texture and lighting problems. Lock exposure, focus and lighting. Out-of-plane motion and repeated patterns can produce mismatches. The export flags yield separately and shows elastic stress change where valid. Surface stress change between exposures gives no measurement of pre-existing residual stress or stress through the thickness.

## 倍率の変化 / Magnification

`uniform_biaxial_mpa` は有効点での `(sx + sy) / 2` の中央値。応力地図にもその成分を残す。同じ一様な伸びはカメラ倍率、熱膨張、等二軸荷重から生じる。テレセントリックレンズで倍率変化を抑える。同じ面に温度も管理した無荷重の基準帯を写して倍率を測るか、第二カメラで奥行きの変化を測る。温度差を測った場合は `delta_temperature_k` と `thermal_expansion_per_k` を材料計算に渡せる。

`uniform_biaxial_mpa` is the median of `(sx + sy) / 2` over valid pixels. The maps retain that component. Camera magnification, thermal expansion and equal biaxial load can produce the same apparent stretch. Use a telecentric lens, include a temperature-controlled unloaded reference strip at the same depth to measure scale, or use a second camera to measure out-of-plane motion. With measured temperature changes, pass `delta_temperature_k` and `thermal_expansion_per_k` to the stress calculation.

## 無荷重写真で再現性を調べる / Check repeatability with no-load photos

荷重を変えずに別々の写真を撮り、本測定と同じ程度に部品を動かす。撮影条件・マスク・窓をそろえて同じ処理をする。無荷重の応力結果 `s0` から有効な成分だけ渡す。複数組なら各成分を先頭軸に積む。

Take independent photos without load and move the part as you would during the loaded measurements. Use the same imaging conditions, mask procedure and windows. Pass the valid components from the no-load result `s0` in Pa. For several pairs, stack each component along the first axis. Choose `interior_mask` inside the specimen and away from edges.

```python
width = fs.stress_uncertainty(
    *(np.where(s0["valid"], s0[k], np.nan) for k in ("sx", "sy", "txy")),
    region=interior_mask,
)
print(width["half_width_mpa"], width["valid_fraction"], width["notes"])
```

半幅は成分別の経験値。穴の縁などの急勾配では、無荷重写真が同じでも荷重時の窓平均による偏りを含まない。校正領域の欠測が多い場合は半幅も NaN。

The component half-widths describe empirical repeatability. Near edges and sharp strain gradients, averaging over the window introduces bias under load that no-load photos cannot capture. If calibration has too many missing pixels, the half-width is NaN.

## 合成写真での検証 / Synthetic verification

チェックアウトを `PYTHONPATH` に入れて実行する。Kirsch 解を真値とし、ぼけ・低コントラスト・雑音・荷重・剛体運動を変えた場合に、無荷重写真から求めた半幅の被覆率を表示する。

Set `PYTHONPATH` to the checkout. The example compares with Kirsch's solution and prints held-out coverage separately for the interior and near the hole edge. It tests changed blur, contrast, noise, load and rigid motion using matched no-load calibration photos for each condition.

公称 95% の半幅に対し、合成写真での成分別被覆率は穴から 31 px より外の内部で 90.2–96.5%、穴の縁から 0–10 px では 25.6–74.4% だった。

With nominal 95% half-widths, measured component coverage was 90.2–96.5% in the interior more than 31 px from the hole and 25.6–74.4% in the first 10 px from the rim. Missing estimates counted as misses.

```console
python examples/poc_dic_stress.py --verify
```
