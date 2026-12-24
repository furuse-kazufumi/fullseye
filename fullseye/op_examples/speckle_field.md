# speckle_field — 粗い面のレーザースペックルの強度像 / Laser speckle intensity from a rough surface

op: `coherent.speckle_field` · 例 3 本 / 3 examples

`cutoff` は円い瞳のコヒーレントの遮断周波数(出力の画素あたりの周期、≤ 0.5)。`roughness_rad=None` は十分に発達したスペックル(位相が一様)。`polarizations`(1 か 2)× `n_patterns` 枚の独立な強度を平均する。平均強度は期待値で 1。
`cutoff` is the coherent cut-off of the circular pupil in cycles per output pixel (≤ 0.5). `roughness_rad=None` = fully developed speckle (uniform phase). `polarizations` (1 or 2) × `n_patterns` independent intensities are averaged. The mean intensity is 1 in expectation.

## 十分に発達したスペックルは指数分布 / Fully developed speckle follows the exponential law

やりたいこと: 1 枚のスペックルのコントラスト σ/⟨I⟩ が 1、平均強度が 1 になることを確かめる。指数分布の確認には平均を超える画素の割合 e⁻¹ ≈ 0.368 を使う(Goodman の 1 次統計)。
Task: One speckle pattern has contrast sigma/<I> = 1 and mean intensity 1 in expectation. Check the exponential law at the mean, where the exceedance fraction is e^-1 ≈ 0.368 (Goodman's first-order statistics).

```python
import math
import numpy as np
import coherent

I = coherent.speckle_field(shape=(512, 512), cutoff=0.125, seed=1)
assert I.shape == (512, 512)
assert np.all(np.isfinite(I) & (I >= 0))
assert abs(I.mean() - 1.0) < 0.03
contrast = I.std() / I.mean()
frac_above_mean = float(np.mean(I > I.mean()))
print(I.shape, round(contrast, 3), round(frac_above_mean, 3))   # (512, 512) about 1.0 and 0.37

# 真値: 指数分布 P(I > <I>) = exp(-1)、C = 1(統計の揺らぎの分だけ許す)
# ground truth: exponential law P(I > <I>) = exp(-1), C = 1 (tolerance = sampling scatter)
assert abs(contrast - 1.0) < 0.05
assert abs(frac_above_mean - math.exp(-1.0)) < 0.02
```

## 独立な 4 枚の平均でコントラストは 1/2 / Averaging 4 independent patterns halves the contrast

やりたいこと: 独立なスペックル M 枚の平均のコントラストは 1/√M。`n_patterns=4` で 0.5 になることを確かめる(角度・波長・時間の多重化のモデル)。
Task: The contrast of M averaged independent patterns is 1/sqrt(M); `n_patterns=4` gives 0.5 (angle, wavelength or time diversity).

```python
import numpy as np
import coherent

I = coherent.speckle_field(shape=(512, 512), cutoff=0.125, n_patterns=4, seed=2)
contrast = I.std() / I.mean()
print(round(contrast, 3))                     # about 0.5
assert abs(contrast - 1.0 / np.sqrt(4)) < 0.03   # 真値 1/sqrt(M) / ground truth 1/sqrt(M)
```

## 2 つの偏光を足すと 1/√2 / Two polarisations give 1/sqrt(2)

やりたいこと: 偏光を解消した光(直交する 2 つの偏光の独立なスペックルの和)のコントラストは 1/√2 ≈ 0.707。
Task: Depolarised light (sum of two independent speckle patterns in orthogonal polarisations) has contrast 1/sqrt(2) ≈ 0.707.

```python
import math
import coherent

I = coherent.speckle_field(shape=(512, 512), cutoff=0.125, polarizations=2, seed=3)
contrast = I.std() / I.mean()
print(round(contrast, 3))                     # about 0.70
assert abs(contrast - 1.0 / math.sqrt(2.0)) < 0.03
```

## 関連 / Related

- [speckle_statistics](speckle_statistics.md)
- [speckle_reduction](speckle_reduction.md)
- [triangulation_speckle_limit](triangulation_speckle_limit.md)
