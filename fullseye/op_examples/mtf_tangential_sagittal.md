# mtf_tangential_sagittal — PSF からタンジェンシャルとサジタルの MTF / Tangential and sagittal MTF from a point-spread function

op: `optics.mtf_tangential_sagittal` · 例 3 本 / 3 examples

`|FFT2(PSF)| / |OTF(0)|` の 2 本の切り口を、格子の周波数 `k/(n·pitch)` でナイキストまで返す(半径の平均はしない)。`raytrace` の決まりどおり画角は +y 方向なので、タンジェンシャル(メリジオナル)は y 方向、サジタルは x 方向。`tangential_axis="x"` で入れ替える。返り値: `{"tangential": (n, 2), "sagittal": (m, 2), "nyquist_cpmm", "tangential_axis"}`、周波数は本/mm。/ Two slices of the normalised OTF at the grid frequencies, no radial averaging; tangential is along y by default.

## 縦長のガウス形の PSF は 2 本の MTF が分かれる / An elongated Gaussian PSF splits the two curves

やりたいこと: x と y で σ の違うガウス形の PSF(σx = 1.5 画素、σy = 3 画素、画素 2 µm)のタンジェンシャル・サジタルの MTF を、それぞれ閉形式 exp(−2π²σ²ν²) と突き合わせる。
Task: For a Gaussian PSF with σx = 1.5 px and σy = 3 px (2 µm pixels) compare the tangential and sagittal MTF with exp(−2π²σ²ν²) on each axis.

```python
import numpy as np
import optics

n, pitch, sx, sy = 128, 2.0, 1.5, 3.0
yy, xx = np.mgrid[:n, :n] - n // 2
psf = np.exp(-xx ** 2 / (2 * sx ** 2) - yy ** 2 / (2 * sy ** 2))
m = optics.mtf_tangential_sagittal(psf, pixel_pitch_um=pitch)
print(m["nyquist_cpmm"], m["tangential"][8], m["sagittal"][8])   # ナイキスト 250 本/mm / Nyquist 250 cycles/mm
assert abs(m["nyquist_cpmm"] - 1.0 / (2.0 * pitch * 1e-3)) < 1e-9
assert m["tangential"].shape == (65, 2) and m["sagittal"].shape == (65, 2)
# 真値: ガウスのフーリエ変換 exp(−2π²σ²ν²)、σ は mm / ground truth: Fourier transform of a Gaussian (σ in mm)
nu_t, nu_s = m["tangential"][:, 0], m["sagittal"][:, 0]
assert np.abs(m["tangential"][:, 1] - np.exp(-2 * np.pi ** 2 * (sy * pitch * 1e-3) ** 2 * nu_t ** 2)).max() < 1e-6
assert np.abs(m["sagittal"][:, 1] - np.exp(-2 * np.pi ** 2 * (sx * pitch * 1e-3) ** 2 * nu_s ** 2)).max() < 1e-4
```

## 画角が x 方向なら軸を入れ替える / For a field along x, swap the axes

やりたいこと: 同じ PSF で `tangential_axis="x"` にすると、タンジェンシャルとサジタルがちょうど入れ替わる事を確かめる。
Task: With `tangential_axis="x"` on the same PSF the tangential and sagittal curves swap exactly.

```python
import numpy as np
import optics

n, pitch = 128, 2.0
yy, xx = np.mgrid[:n, :n] - n // 2
psf = np.exp(-xx ** 2 / (2 * 1.5 ** 2) - yy ** 2 / (2 * 3.0 ** 2))
along_y = optics.mtf_tangential_sagittal(psf, pixel_pitch_um=pitch)
along_x = optics.mtf_tangential_sagittal(psf, pixel_pitch_um=pitch, tangential_axis="x")
print(along_x["tangential_axis"], along_x["tangential"][8], along_y["sagittal"][8])
assert along_x["tangential_axis"] == "x" and along_x["tangential"].shape == (65, 2)
assert np.array_equal(along_x["tangential"], along_y["sagittal"])   # 入れ替わるだけ / a pure swap
assert np.array_equal(along_x["sagittal"], along_y["tangential"])
```

## 円い瞳では 2 本とも回折限界の閉形式 / A round pupil gives the diffraction-limited closed form on both curves

やりたいこと: 円い瞳(pupil_psf、λ = 0.55 µm、F5.6)の細かい格子の PSF で、2 本の MTF が等しく、どちらも (2/π)(arccos x − x√(1 − x²))(x = ν/ν_c、ν_c = 1/(λN))に合う事を確かめる。
Task: For the fine-grid PSF of a round pupil (pupil_psf, λ = 0.55 µm, f/5.6) both curves are equal and match (2/π)(arccos x − x√(1 − x²)) with x = ν/ν_c, ν_c = 1/(λN).

```python
import numpy as np
import optics

n, lam, N, over = 64, 0.55, 5.6, 8
yy, xx = (np.mgrid[:n, :n] - (n - 1) / 2.0) / (n / 2.0)
psf = optics.pupil_psf((xx ** 2 + yy ** 2 <= 1.0).astype(float), wavelength_um=lam, f_number=N, oversample=over)
dx = lam * N * n / psf.shape[0]                      # pupil_psf の細かい格子の間隔 (µm) / fine spacing
m = optics.mtf_tangential_sagittal(psf, pixel_pitch_um=dx)
x = np.clip(m["tangential"][:, 0] / (1.0 / (lam * 1e-3 * N)), 0.0, 1.0)   # 遮断で規格化 / normalised to the cutoff
closed = (2 / np.pi) * (np.arccos(x) - x * np.sqrt(1 - x * x))   # 真値: 瞳の重なりの面積 / ground truth: pupil overlap
print(m["tangential"][32], closed[32])
assert m["tangential"].shape[0] > 100 and (x < 1.0).sum() > 50      # 遮断の内側に十分なサンプル / enough samples inside the cutoff
assert np.abs(m["tangential"][:, 1] - m["sagittal"][:, 1]).max() < 1e-12   # 回転対称 / rotationally symmetric
assert np.abs(m["tangential"][:, 1] - closed).max() < 0.005
```

## 関連 / Related

- [mtf_diffraction](mtf_diffraction.md)
- [pupil_psf](pupil_psf.md)
- [through_focus_mtf](through_focus_mtf.md)
