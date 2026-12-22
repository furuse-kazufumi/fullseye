# speckle_reduction — スペックルを減らした後のコントラストの予測 / Predicted speckle contrast after reduction

op: `coherent.speckle_reduction` · 例 2 本 / 2 examples

独立なパターン `n_patterns` 枚と偏光 `polarizations` で C = 1/√(N·pol)(Goodman §5)。`cutoff`(周期/画素)を渡すと画素の面積の積分の効果 C_pixel(Goodman §4.6 の定義の積分)も掛ける。`None` は点の標本(C_pixel = 1)。
`n_patterns` independent patterns and `polarizations` give C = 1/sqrt(N·pol) (Goodman §5). With `cutoff` (cycles/pixel) the pixel-area integration factor C_pixel (Goodman §4.6, the defining integral) is applied too; `None` = point sampling (C_pixel = 1).

## 多重化の効果を閉形式で / Diversity reduction against the closed form

やりたいこと: 独立な 6 パターン × 2 偏光で C = 1/√12 になることを確かめる。
Task: 6 independent patterns × 2 polarisations give C = 1/sqrt(12).

```python
import math
import coherent

r = coherent.speckle_reduction(n_patterns=6, polarizations=2)
print(round(r["contrast"], 6))                 # 0.288675
assert abs(r["contrast"] - 1.0 / math.sqrt(12.0)) < 1e-12   # 真値 / ground truth
assert r["contrast_pixel"] == 1.0                            # 点の標本 / point sampling
```

## 画素の積分の効果をスペックルのシミュと比べる / Pixel integration against a speckle simulation

やりたいこと: 粒が画素に比べて小さい(遮断 0.25 周期/画素)と、画素の面積で平均されてコントラストが下がる。予測 `contrast` を、4 倍細かい格子で作って画素ごとに平均した `speckle_field(pixel_oversample=4)` の測った値と比べる。
Task: When grains are small against the pixel (cut-off 0.25 cycles/pixel) the pixel area averages them and lowers the contrast. Compare the predicted `contrast` with the value measured on `speckle_field(pixel_oversample=4)` (drawn 4× finer and averaged per pixel).

```python
import coherent

cutoff = 0.25
pred = coherent.speckle_reduction(cutoff=cutoff)
I = coherent.speckle_field(shape=(512, 512), cutoff=cutoff, pixel_oversample=4, seed=3)
measured = I.std() / I.mean()
print(round(pred["contrast"], 4), round(measured, 4))   # 0.9063 and about 0.91
assert pred["contrast"] < 1.0
assert abs(measured - pred["contrast"]) < 0.02
```

## 関連 / Related

- [speckle_field](speckle_field.md)
- [speckle_statistics](speckle_statistics.md)
- [triangulation_speckle_limit](triangulation_speckle_limit.md)
