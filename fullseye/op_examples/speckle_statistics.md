# speckle_statistics — スペックル像の 1 次・2 次の統計(コントラスト・粒の大きさ) / First- and second-order statistics of a speckle image

op: `coherent.speckle_statistics` · 例 2 本 / 2 examples

返り値: `mean`・`std`・`contrast` (= σ/⟨I⟩)・`gamma_order` (= 1/C²)・粒の大きさ `speckle_fwhm_px`(強度の自己共分散の半値全幅、x と y の平均)・指数分布とガンマ分布への KS 検定の p 値(近似)。
Returns `mean`, `std`, `contrast` (= sigma/<I>), `gamma_order` (= 1/C^2), the grain size `speckle_fwhm_px` (FWHM of the intensity autocovariance, mean of x and y) and approximate KS p-values against the exponential and gamma laws.

## 粒の大きさを Airy の閉形式と比べる / Speckle grain size against the Airy closed form

やりたいこと: 円い瞳(遮断 ρc 周期/画素)のスペックルの強度の自己相関 g₂ は 1 + |2 J1(x)/x|²、x = 2π ρc r。背景 1 を引いてゼロラグで規格化した自己共分散の半値全幅を解き、測った `speckle_fwhm_px` と比べる。
Task: For a circular pupil with cut-off rho_c (cycles/pixel) the intensity autocorrelation g₂ is 1 + |2 J1(x)/x|² with x = 2πρc r. Subtract the baseline 1 and normalise at zero lag to obtain the autocovariance shape. Solve its FWHM and compare with the measured `speckle_fwhm_px`.

```python
import math
from scipy.optimize import brentq
from scipy.special import j1
import coherent

cutoff = 0.125
I = coherent.speckle_field(shape=(512, 512), cutoff=cutoff, seed=5)
st = coherent.speckle_statistics(I)

# |2 J1(x)/x|^2 = 1/2 となる x(約 1.6163)から半値全幅 / FWHM from |2 J1(x)/x|^2 = 1/2
x_half = brentq(lambda x: (2.0 * j1(x) / x) ** 2 - 0.5, 0.5, 3.0)
fwhm_closed_px = 2.0 * x_half / (2.0 * math.pi * cutoff)
print(round(st["speckle_fwhm_px"], 3), round(fwhm_closed_px, 3))   # about 4.1 and 4.116
assert abs(st["speckle_fwhm_px"] - fwhm_closed_px) < 0.2
assert abs(st["contrast"] - 1.0) < 0.05
```

## ガンマ分布の乱数でコントラストと次数を検算 / Contrast and order on gamma-distributed numbers

やりたいこと: スペックルを使わず、形状 M = 4 のガンマ分布の乱数(独立な 4 枚の平均と同じ分布)を numpy で作り、`contrast` ≈ 1/√M = 0.5、`gamma_order` ≈ 4 を確かめる。
Task: Without any speckle simulation, draw gamma numbers of shape M = 4 with numpy (the law of 4 averaged patterns) and check `contrast` ≈ 1/sqrt(M) = 0.5 and `gamma_order` ≈ 4.

```python
import numpy as np
import coherent

M = 4.0
rng = np.random.default_rng(0)
I = rng.gamma(shape=M, scale=1.0 / M, size=(400, 400))
st = coherent.speckle_statistics(I)
print(round(st["contrast"], 4), round(st["gamma_order"], 3))     # about 0.5 and 4
assert abs(st["contrast"] - 1.0 / np.sqrt(M)) < 0.01
assert abs(st["gamma_order"] - M) < 0.15
assert abs(st["contrast"] - I.std() / I.mean()) < 1e-12           # 定義どおり / by definition
```

## 関連 / Related

- [speckle_field](speckle_field.md)
- [speckle_reduction](speckle_reduction.md)
