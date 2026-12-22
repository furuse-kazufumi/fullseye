# opd_map — 射出瞳の光路差(波面収差)の地図 / Optical path difference over the exit pupil

op: `raytrace.opd_map` · 例 3 本 / 3 examples

射出瞳の参照球面に対する光路差を波長単位で `size × size` の格子に返す(行 = +y が下向き、列 = +x)。瞳の外とけられは `fill`(既定 0、`np.nan` で瞳の縁が見える)。収差不足の球面収差は `W = +W040·ρ⁴`、`W040 = S_I/8`(Welford の符号)。/ OPD in waves on a `size × size` grid; outside the pupil is `fill`.

## 小さい開口では縁の光路差が S_I/8 / At small aperture the edge OPD is S_I/8

やりたいこと: 絞りを半径 2 mm にした平凸レンズの OPD の縁の値が Seidel の W040 = S_I/8 に合い、半分の半径でその 1/16(ρ⁴)になる事を確かめる。
Task: For a plano-convex lens stopped to 2 mm, the edge OPD equals the Seidel W040 = S_I/8 and is 1/16 of that at half the radius (ρ⁴).

```python
import numpy as np
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 2.0},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
m = RT.opd_map(system, field=0.0, size=65, fill=np.nan)   # 格子の中心は 32 / centre sample is 32
w040 = RT.seidel_coefficients(system)["waves"]["S_I"] / 8.0
edge, half = m[32, 64], m[32, 48]                    # ρ = 1 と ρ = 0.5 / at rho = 1 and 0.5
print(edge, w040, half / edge)                       # 約 0.0074 波 / about 0.0074 waves
assert m.shape == (65, 65) and m[32, 32] == 0.0      # 中心(主光線)は 0 / zero at the chief ray
assert abs(edge - w040) / w040 < 0.005
assert abs(half / edge - 0.5 ** 4) < 0.002
assert np.isnan(m[0, 0])                             # 角は瞳の外 / the corner is outside the pupil
```

## 像面を動かすと焦点ずれの W020 = δ/(8λN²) / Moving the image plane adds defocus W020 = δ/(8λN²)

やりたいこと: 無収差の放物面鏡(f/5)で像面を 10 µm 遠ざけ、縁の OPD が焦点ずれの閉形式 δ/(8λN²)(defocus_from_shift と同じ)に合う事を確かめる。
Task: Move the image plane of an aberration-free f/5 paraboloid by 10 µm and check the edge OPD against the defocus closed form δ/(8λN²) (the same as defocus_from_shift).

```python
import numpy as np
import optics
import raytrace as RT

mirror = RT.lens_system([{"R": -200.0, "t": None, "n": 1.0, "k": -1.0, "ap": 10.0, "mirror": True}], stop=0)
p = RT.paraxial_trace(mirror)
lam = mirror["wavelength_um"]
m = RT.opd_map(mirror, field=0.0, size=65, image_mm=p["image_mm"] + 0.010, fill=np.nan)
w020 = 10.0 / (8.0 * lam * p["fno"] ** 2)            # 真値: 近軸の焦点ずれ / paraxial defocus ground truth
print(m[32, 64], w020, optics.defocus_from_shift(10.0, lam, p["fno"]))
assert abs(m[32, 64] - w020) / w020 < 0.005
assert abs(m[16, 32] / m[32, 64] - 0.25) < 0.005     # ρ² の形(ρ = 0.5 で 1/4)/ quadratic in rho
```

## 放物面鏡の軸上の OPD は 0 / The on-axis OPD of a paraboloid is zero

やりたいこと: 放物面鏡の軸上の OPD が瞳の全体で数値の誤差の大きさに収まる事を確かめる。
Task: Check that the on-axis OPD of a paraboloid is zero to numerical precision over the whole pupil.

```python
import numpy as np
import raytrace as RT

mirror = RT.lens_system([{"R": -200.0, "t": None, "n": 1.0, "k": -1.0, "ap": 25.0, "mirror": True}], stop=0)
m = RT.opd_map(mirror, field=0.0, size=33, fill=np.nan)
inside = np.isfinite(m)
print(inside.sum(), np.nanmax(np.abs(m)))
assert inside.sum() > 0.7 * 33 * 33                  # 瞳の中のサンプル(π/4 程度)/ pupil samples, about pi/4
assert np.nanmax(np.abs(m)) < 1e-6                   # 真値: 無収差 / ground truth: stigmatic
```

## 関連 / Related

- [wavefront_from_opd](wavefront_from_opd.md)
- [seidel_coefficients](seidel_coefficients.md)
- [defocus_from_shift](defocus_from_shift.md)
- [psf_from_opd](psf_from_opd.md)
