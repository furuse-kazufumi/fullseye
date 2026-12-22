# plate_focus_shift — 平行平板を通した焦点のずれと球面収差 / Focus shift and spherical aberration through a plane-parallel plate

op: `materials.plate_focus_shift` · 例 2 本 / 2 examples

ウェハ・窓・カバーガラスのような厚さ `thickness_mm` の平行平板を、開口数 `numerical_aperture` の収束光で通した時の焦点のずれ。近軸は `Δ₀ = t(1 − 1/n)`、縁の光線(sinθ = NA)は `Δ(θ) = t(1 − cosθ/√(n² − sin²θ))`、その差が平板の足す縦の球面収差。屈折率は `material` の表の `wavelength_nm` の値。返り値: `n`・`k`・`paraxial_shift_mm`・`marginal_shift_mm`・`spherical_aberration_mm`・`optical_thickness_mm`(= n·t)。/ Paraxial and marginal focus shift of a plate in a converging beam; their difference is the plate's longitudinal spherical aberration.

## Si ウェハの焦点のずれを実光線の追跡と突き合わせる / Check a silicon wafer's focus shift against a real ray trace

やりたいこと: 厚さ 775 µm の Si ウェハ(波長 1100 nm)を NA 0.3 の収束光で通した時の、縁の光線と近軸の焦点のずれを、同じ屈折率の平板を `raytrace.trace_rays` で実際に通した光線の軸との交点と突き合わせる(2 つの計算経路)。
Task: For a 775 µm silicon wafer at 1100 nm in an NA 0.3 beam, compare the marginal and paraxial focus shifts with where real rays traced through a plate of the same index by `raytrace.trace_rays` cross the axis (two computation paths).

```python
import numpy as np
import materials
import raytrace as RT

r = materials.plate_focus_shift("SI", thickness_mm=0.775, wavelength_nm=1100.0, numerical_aperture=0.3)
n, t = r["n"], r["thickness_mm"]
print(n, r["paraxial_shift_mm"], r["marginal_shift_mm"])   # n ≈ 3.54、約 0.556 と 0.566 mm / about 0.556 and 0.566 mm
plate = RT.lens_system([{"R": float("inf"), "t": t, "n": n, "ap": 20.0},
                        {"R": float("inf"), "t": 10.0, "n": 1.0, "ap": 20.0}], stop=0)

def traced_shift(sin_theta, z_focus=5.0):            # 平板が無ければ z = 5 mm に集まる光線 / ray aimed at z = 5 mm without the plate
    th = np.arcsin(sin_theta)
    tr = RT.trace_rays(plate, np.array([[0.0, (z_focus + 10.0) * np.tan(th), -10.0]]),
                       np.array([[0.0, -np.sin(th), np.cos(th)]]))
    assert tr["valid"][0]
    p, d = tr["points"][0, 2], tr["dirs"][0, 2]      # 平板の裏面の点と出た後の向き / exit point and direction
    return p[2] - p[1] / d[1] * d[2] - z_focus       # 軸と交わる z のずれ / shift of the axis crossing

assert abs(traced_shift(0.3) - r["marginal_shift_mm"]) < 1e-9        # 経路 2: 実光線 / path 2: real ray
assert abs(traced_shift(1e-4) - r["paraxial_shift_mm"]) < 1e-8       # 近軸極限 / paraxial limit
assert abs(r["paraxial_shift_mm"] - t * (1.0 - 1.0 / n)) < 1e-12
assert abs(r["optical_thickness_mm"] - n * t) < 1e-12
```

## 球面収差は小さい NA で 3 次の t·NA²(1 − 1/n²)/(2n) / At small NA the spherical aberration is the third-order t·NA²(1 − 1/n²)/(2n)

やりたいこと: NA 0.05 と 0.1 で、平板の縦の球面収差が 3 次の近似 t·NA²(1 − 1/n²)/(2n) に合い(NA が小さいほど近い)、NA の 2 乗にほぼ比例する事を確かめる。
Task: At NA 0.05 and 0.1 the plate's longitudinal spherical aberration matches the third-order t·NA²(1 − 1/n²)/(2n) (closer at smaller NA) and scales nearly as NA².

```python
import materials

t = 0.775
sa = {}
for na in (0.05, 0.1):
    r = materials.plate_focus_shift("SI", thickness_mm=t, wavelength_nm=1100.0, numerical_aperture=na)
    n = r["n"]
    third = t * na * na * (1.0 - 1.0 / n ** 2) / (2.0 * n)   # 3 次の真値 / third-order ground truth
    sa[na] = r["spherical_aberration_mm"]
    print(na, sa[na], third)                         # NA 0.1 で約 1.0 µm / about 1.0 µm at NA 0.1
    assert abs(sa[na] - third) / third < 0.005     # 差は高次の分 / the gap is higher order
assert len(sa) == 2 and abs(sa[0.1] / sa[0.05] - 4.0) < 0.02         # NA² に比例 / quadratic in NA
```

## 関連 / Related

- [trace_rays](trace_rays.md)
- [seidel_coefficients](seidel_coefficients.md)
- [defocus_from_shift](defocus_from_shift.md)
