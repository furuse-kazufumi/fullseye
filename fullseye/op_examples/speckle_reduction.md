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

やりたいこと: 粒が小さいほど画素平均によるコントラスト低下が強くなる。この例は遮断 0.25 周期/画素で、粒の自己共分散の FWHM は約 2.06 画素。円形瞳の自己共分散を単位画素上の点の組で積分した基準値に、予測と 4 倍細かい格子からのシミュレーションを突き合わせる。
Task: Pixel averaging lowers the contrast more as grains get smaller. Here the cut-off is 0.25 cycles/pixel and the grain autocovariance FWHM is about 2.06 pixels. Check the prediction and the simulation on a 4× finer grid against an integral of the circular-pupil autocovariance over pairs of points in a unit pixel.

```python
import numpy as np
from scipy.integrate import dblquad
from scipy.special import j1
import coherent

cutoff = 0.25
pred = coherent.speckle_reduction(cutoff=cutoff)
I = coherent.speckle_field(shape=(512, 512), cutoff=cutoff, pixel_oversample=4, seed=3)
assert I.shape == (512, 512)
assert np.all(np.isfinite(I) & (I >= 0)) and I.mean() > 0
measured = I.std() / I.mean()
print(round(pred["contrast"], 4), round(measured, 4))   # 0.9063 and about 0.91
# 基準の遮断周波数 0.25 周期/画素での積分 / Integral at the reference 0.25 cycles/pixel.
def covariance_weight(y, x):
    phase = 2 * np.pi * 0.25 * np.hypot(x, y)
    return (1 - x) * (1 - y) * (2 * j1(phase) / phase) ** 2


variance, _ = dblquad(covariance_weight, 0, 1, 0, 1)
expected = np.sqrt(4 * variance)
assert 0 < pred["contrast"] <= 1
assert abs(pred["contrast"] - expected) < 1e-5
assert abs(measured - expected) < 0.02
```

## 関連 / Related

- [speckle_field](speckle_field.md)
- [speckle_statistics](speckle_statistics.md)
- [triangulation_speckle_limit](triangulation_speckle_limit.md)
