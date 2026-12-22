# wavefront_from_opd — 波面収差の RMS・PV・ストレール比を 1 回で / Wavefront RMS, PV and Strehl ratio in one call

op: `raytrace.wavefront_from_opd` · 例 2 本 / 2 examples

瞳の OPD のサンプル → Zernike の最小二乗の当てはめ(波長単位)→ RMS・PV・ストレール比(Maréchal の近似)。返り値: `rms_waves`・`pv_waves`・`strehl`・`marechal_valid`(RMS ≤ 0.1 波)・`zernike`(`{(n, m): 係数}`)・`rms_opd_direct`(当てはめを通さない RMS)・`pv_opd_direct`。/ OPD samples → least-squares Zernike fit → RMS / PV / Strehl.

## 純粋な球面収差 W040·ρ⁴ の RMS は W040·√(4/45) / The RMS of pure W040·ρ⁴ is W040·√(4/45)

やりたいこと: 絞りを半径 2 mm にした平凸レンズ(近軸焦点で波面は W040·ρ⁴)の RMS が、ρ⁴ の瞳の上の RMS の閉形式 W040·√(1/5 − 1/9) に合う事を確かめる。
Task: For a plano-convex lens stopped to 2 mm (wavefront W040·ρ⁴ at paraxial focus) check the RMS against the closed form W040·√(1/5 − 1/9).

```python
import math
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 2.0},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
w = RT.wavefront_from_opd(system, field=0.0)
w040 = RT.seidel_coefficients(system)["waves"]["S_I"] / 8.0
rms_true = w040 * math.sqrt(1.0 / 5.0 - 1.0 / 9.0)  # 真値: <ρ^8> - <ρ^4>^2 = 4/45 / ground truth on the unit disc
print(w["rms_waves"], rms_true)                      # 約 0.0022 波 / about 0.0022 waves
assert abs(w["rms_waves"] - rms_true) / rms_true < 0.01
assert abs(w["pv_waves"] - w040) / w040 < 0.01       # PV = 縁の値 / PV is the edge value
assert w["marechal_valid"]
```

## ストレール比は Maréchal の式 exp(−(2π·RMS)²) / The Strehl ratio is Maréchal's exp(−(2π·RMS)²)

やりたいこと: 縁で約 0.1 波の球面収差を持つ開口(半径 3.83 mm)で、返ったストレール比が RMS からの Maréchal の式と一致し、RMS が当てはめを通さない値とも一致する事を確かめる。
Task: With about 0.1 wave of spherical aberration (3.83 mm semi-aperture), check that the Strehl ratio is Maréchal's formula of the RMS and that the fitted RMS matches the direct one.

```python
import math
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 3.83},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
w = RT.wavefront_from_opd(system, field=0.0)
print(w["rms_waves"], w["rms_opd_direct"], w["strehl"])   # 約 0.03 波、ストレール約 0.966 / about 0.03 waves, Strehl about 0.966
assert abs(w["strehl"] - math.exp(-(2 * math.pi * w["rms_waves"]) ** 2)) < 1e-12
assert abs(w["rms_waves"] - w["rms_opd_direct"]) / w["rms_opd_direct"] < 0.03
w040 = RT.seidel_coefficients(system)["waves"]["S_I"] / 8.0
assert abs(w["rms_waves"] - w040 * math.sqrt(4.0 / 45.0)) / w["rms_waves"] < 0.02   # ρ⁴ の閉形式 / rho^4 closed form
```

## 関連 / Related

- [opd_map](opd_map.md)
- [wavefront_stats](wavefront_stats.md)
- [psf_from_opd](psf_from_opd.md)
