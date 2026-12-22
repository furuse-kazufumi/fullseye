# wrapped_phase — 位相シフト縞から巻き込み位相 / Wrapped phase from phase-shifted fringes

op: `fringe.wrapped_phase` · 例 3 本 / 3 examples

N 枚(N ≥ 3)の等間隔位相シフト `δ_n = 2πn/N` の縞から `φ = atan2(Σ I_n sin δ_n, Σ I_n cos δ_n)`、値域 (−π, π]。平均輝度は消える。シフト量が等間隔でない・順序が違う画像列はエラーにならず間違った位相になるので注意。
From N ≥ 3 fringes with equal shifts `δ_n = 2πn/N`: `φ = atan2(Σ I_n sin δ_n, Σ I_n cos δ_n)` in (−π, π]. The mean brightness cancels. Unequal or misordered shifts are not detected: they give a wrong phase without an error.

## 既知の位相が戻る / The known phase comes back

やりたいこと: ガウス形の山(高さ 2 rad)を 8 周期の搬送波で 4 ステップの縞にし、巻き込み位相が真の位相(2π の差を除いて)と一致することを確かめる。
Task: Turn a Gaussian bump (2 rad high) on an 8-period carrier into 4-step fringes and check the wrapped phase equals the true phase modulo 2π.

```python
import numpy as np
import fringe as F

H, W = 96, 128
y, x = np.mgrid[0:H, 0:W]
height = 2.0 * np.exp(-((x - 64) ** 2 + (y - 48) ** 2) / (2 * 15.0 ** 2))
imgs, truth = F.synthesize_fringes(height, n_steps=4, freq=8.0, return_phase=True)
w = F.wrapped_phase(imgs)
err = np.angle(np.exp(1j * (w - truth)))               # 2π の差を除いた誤差 / error modulo 2π
print(w.shape, float(w.min()), float(w.max()), float(np.abs(err).max()))
# 真値: 縞を作った位相 / Ground truth: the phase the fringes were made from
assert w.shape == (H, W) and w.min() > -np.pi and w.max() <= np.pi
assert np.abs(err).max() < 1e-12
```

## 4 ステップの式と同じ / Same as the four-step formula

やりたいこと: `method="four_step"` の φ = atan2(I1 − I3, I0 − I2) と一般の N ステップの式が同じ答えになることを確かめる。
Task: Check that `method="four_step"`, φ = atan2(I1 − I3, I0 − I2), gives the same answer as the general N-step formula.

```python
import numpy as np
import fringe as F

y, x = np.mgrid[0:40, 0:60]
imgs, truth = F.synthesize_fringes(0.5 * np.sin(x / 9.0) * np.cos(y / 7.0), n_steps=4, freq=3.0, return_phase=True)
general = F.wrapped_phase(imgs)
four = F.wrapped_phase(imgs, method="four_step")
by_hand = np.arctan2(imgs[1] - imgs[3], imgs[0] - imgs[2])
print(float(np.abs(general - four).max()))
# 真値: 教科書の 4 ステップの式(手で書いたもの)/ Ground truth: the textbook four-step formula written by hand
assert np.abs(np.angle(np.exp(1j * (four - by_hand)))).max() < 1e-12
assert np.abs(np.angle(np.exp(1j * (general - truth)))).max() < 1e-12
```

## 明るさのむらは位相に影響しない / Brightness variations do not affect the phase

やりたいこと: 縞の平均輝度と振幅を画素ごとに変えても(照明むら・反射率の違い)、3 ステップで同じ位相が戻ることを確かめる。
Task: Vary the fringe bias and amplitude per pixel (uneven lighting, varying reflectance) and check the 3-step phase is unchanged.

```python
import numpy as np
import fringe as F

H, W, N = 30, 50, 3
y, x = np.mgrid[0:H, 0:W]
phi = 2 * np.pi * 2.5 * x / W + 0.3 * np.sin(y / 5.0)
bias = 0.3 + 0.2 * x / W                                  # 平均輝度のむら / uneven bias
amp = 0.25 * (0.4 + 0.6 * y / H)                          # 反射率のむら / uneven amplitude
imgs = np.stack([bias + amp * np.cos(phi - 2 * np.pi * n / N) for n in range(N)])
w = F.wrapped_phase(imgs)
print(float(np.abs(np.angle(np.exp(1j * (w - phi)))).max()))
# 真値: 作ったときの位相 φ / Ground truth: the phase φ used to make the frames
assert np.abs(np.angle(np.exp(1j * (w - phi)))).max() < 1e-12
```

## 関連 / Related

- [synthesize_fringes](synthesize_fringes.md)
- [decode_fringe](decode_fringe.md)
