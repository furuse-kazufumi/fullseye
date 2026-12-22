# through_focus_mtf — 焦点の前後での MTF(タンジェンシャル・サジタル) / Through-focus MTF, tangential and sagittal

op: `lensimage.through_focus_mtf` · 例 2 本 / 2 examples

像面を `defocus_mm` だけずらし(正 = レンズから遠ざける)、実際の瞳の回折 PSF からタンジェンシャルとサジタルの MTF を `frequency_cpmm` の周波数で読む。返り値: `defocus_mm`・`frequency_cpmm`・`tangential` / `sagittal`(ずらし × 周波数)・`best_focus_mm`・`cutoff_cpmm`・`fno`・`field`。既定の周波数は遮断の 10・25・50 %。/ Tangential and sagittal MTF versus image-plane shift; defaults to 10, 25 and 50 % of the cutoff.

## 無収差の鏡の合焦の MTF は回折限界の閉形式 / In focus, an aberration-free mirror gives the diffraction-limited closed form

やりたいこと: 放物面鏡(F5、軸上は無収差)の合焦の MTF が、回折限界の閉形式(mtf_diffraction と同じ式)に合い、タンジェンシャルとサジタルが等しく、最良の焦点が 0 になる事を確かめる。
Task: For an f/5 paraboloid (stigmatic on axis) the in-focus MTF matches the diffraction-limited closed form, tangential equals sagittal, and best focus is at zero.

```python
import numpy as np
import lensimage
import raytrace as RT

mirror = RT.lens_system([{"R": -200.0, "t": None, "n": 1.0, "k": -1.0, "ap": 10.0, "mirror": True}], stop=0)
lam_mm = mirror["wavelength_um"] * 1e-3
t = lensimage.through_focus_mtf(mirror, field=0.0, defocus_mm=np.linspace(-0.02, 0.02, 5))
x = t["frequency_cpmm"] / t["cutoff_cpmm"]
closed = (2 / np.pi) * (np.arccos(x) - x * np.sqrt(1 - x * x))   # 回折限界 / diffraction limit
print(t["fno"], t["cutoff_cpmm"], t["tangential"][2], closed)
assert abs(t["cutoff_cpmm"] - 1.0 / (lam_mm * t["fno"])) < 1e-6   # ν_c = 1/(λN)
assert t["tangential"].shape == (5, 3)
assert np.abs(t["tangential"][2] - closed).max() < 0.005          # 行 2 = 合焦 / row 2 is in focus
assert np.abs(t["tangential"] - t["sagittal"]).max() < 1e-9       # 軸上は回転対称 / symmetric on axis
assert abs(t["best_focus_mm"]) < 1e-4
```

## 焦点ずれの MTF は Hopkins の瞳の重なりの積分 / Defocused MTF is Hopkins' pupil-overlap integral

やりたいこと: 同じ鏡で像面を半波長の焦点ずれ(W020 = 0.5 波、δ = 8λN²·0.5)だけずらした MTF を、瞳の重なりの積分 OTF(s) = (1/π)∬ cos(4πW020·x·s) dxdy を numpy で別に計算した値と突き合わせる。
Task: Shift the image plane of the same mirror by half a wave of defocus (W020 = 0.5, δ = 8λN²·0.5) and compare the MTF with the pupil-overlap integral OTF(s) = (1/π)∬ cos(4πW020·x·s) dxdy computed separately with numpy.

```python
import numpy as np
import lensimage
import raytrace as RT

mirror = RT.lens_system([{"R": -200.0, "t": None, "n": 1.0, "k": -1.0, "ap": 10.0, "mirror": True}], stop=0)
N = RT.paraxial_trace(mirror)["fno"]
lam_mm = mirror["wavelength_um"] * 1e-3
w020 = 0.5
t = lensimage.through_focus_mtf(mirror, field=0.0, defocus_mm=[8 * lam_mm * N * N * w020])
g = np.linspace(-1, 1, 1601)
X, Y = np.meshgrid(g, g)

def hopkins(x_norm):                                 # x_norm = ν/ν_c、瞳の重なり / overlap of two shifted unit discs
    s = 2.0 * x_norm
    both = ((X - s / 2) ** 2 + Y ** 2 <= 1) & ((X + s / 2) ** 2 + Y ** 2 <= 1)
    return np.sum(both * np.cos(4 * np.pi * w020 * X * s)) * (g[1] - g[0]) ** 2 / np.pi

truth = np.array([hopkins(f / t["cutoff_cpmm"]) for f in t["frequency_cpmm"]])
print(t["tangential"][0], truth)                     # 約 0.74, 0.32, 0.087
assert t["tangential"].shape == (1, 3)
assert np.abs(t["tangential"][0] - truth).max() < 0.01
```

## 関連 / Related

- [mtf_diffraction](mtf_diffraction.md)
- [defocus_from_shift](defocus_from_shift.md)
- [psf_from_opd](psf_from_opd.md)
