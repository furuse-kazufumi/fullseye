# decode_fringe — 位相シフト縞から高さまで一括 / Decode phase-shifted fringes all the way to height

op: `fringe.decode_fringe` · 例 2 本 / 2 examples

巻き込み位相 → 参照面との差 → 空間のアンラップ → `k` 倍で高さ。`ref_phase` を省くと `k ×` アンラップした位相。`min_modulation` で暗い・飽和した画素を NaN にする。空間のアンラップなので、段差で島に分かれると島ごとに `2πk` のずれが残りうる。
Wrapped phase → difference from the reference plane → spatial unwrap → height by `k`. Without `ref_phase` it returns `k ×` the unwrapped phase. `min_modulation` turns dark or saturated pixels into NaN. Unwrapping is spatial, so islands separated by steps can keep a `2πk` offset each.

## 参照面を使って山の高さを測る / Measure a bump against a reference plane

やりたいこと: 平らな参照面の縞と、ガウス形の山(高さ 0.8 mm、位相の利得 2.5 rad/mm)を置いた縞を作り、参照面を差し引いて山の高さが戻ることを確かめる。
Task: Make fringes of a flat reference plane and of a Gaussian bump (0.8 mm high, phase gain 2.5 rad/mm), subtract the reference and check the bump height comes back.

```python
import numpy as np
import fringe as F

H, W, gain = 96, 128, 2.5
y, x = np.mgrid[0:H, 0:W]
height = 0.8 * np.exp(-((x - 64) ** 2 + (y - 48) ** 2) / (2 * 15.0 ** 2))       # mm
ref_phase = F.decode_fringe(F.synthesize_fringes(np.zeros((H, W)), n_steps=4, freq=8.0))  # 参照面 / reference
z = F.decode_fringe(F.synthesize_fringes(height, n_steps=4, freq=8.0, phase_gain=gain),
                    ref_phase=ref_phase, k=1.0 / gain)
print(round(float(z.max()), 6), "mm")                     # 0.8 mm
# 真値: 縞を作った高さ / Ground truth: the height the fringes were made from
assert np.abs(z - height).max() < 1e-12
```

## 暗い画素を外す / Mask out dark pixels

やりたいこと: 視野の左 1/4 を暗く(縞が無い状態に)して `min_modulation=0.3` で外し、その画素が NaN、残りで高さが正しいことを確かめる。
Task: Darken the left quarter of the field (no fringes), drop it with `min_modulation=0.3`, and check those pixels are NaN and the rest has the right height.

```python
import numpy as np
import fringe as F

H, W = 64, 96
y, x = np.mgrid[0:H, 0:W]
height = 0.4 * np.sin(2 * np.pi * y / H)                  # rad 単位(k = 1)/ in rad (k = 1)
imgs = F.synthesize_fringes(height, n_steps=4, freq=6.0)
ref = F.decode_fringe(F.synthesize_fringes(np.zeros((H, W)), n_steps=4, freq=6.0))
imgs[:, :, : W // 4] = 0.02                              # 影 / a shadow
z = F.decode_fringe(imgs, ref_phase=ref, min_modulation=0.3)
dark = np.zeros((H, W), bool); dark[:, : W // 4] = True
print(int(np.isnan(z).sum()), "NaN pixels")
# 真値: 影は NaN、他は作った高さ / Ground truth: NaN in the shadow, the true height elsewhere
assert np.isnan(z[dark]).all() and dark.sum() == H * (W // 4)
assert np.abs(z[~dark] - height[~dark]).max() < 1e-12
```

## 関連 / Related

- [wrapped_phase](wrapped_phase.md)
- [synthesize_fringes](synthesize_fringes.md)
- [fringe_ftp_phase](fringe_ftp_phase.md)
