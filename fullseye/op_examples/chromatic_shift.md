# chromatic_shift — 色収差(波長ごとの焦点・像高・スポット) / Chromatic aberration: focus, image height and spot per wavelength

op: `raytrace.chromatic_shift` · 例 3 本 / 3 examples

処方を波長ごとに計算し直す(既定は F・d・C 線)。`per_wavelength` の各行に `wavelength_um`・`efl`・`bfl`・`chief_height`・`rms_spot`、まとめに `axial_color`(BFL(最初) − BFL(最後))・`lateral_color`・`efl_range`・`rms_polychromatic`。/ Re-evaluates the prescription per wavelength (default F, d, C lines).

## 単レンズの軸上色収差は約 −f/V / A singlet's axial colour is about −f/V

やりたいこと: 平凸の BK7 レンズ(f = 100 mm、アッベ数 V = 64.17)の F 線と C 線の焦点の差が、薄レンズの真値 −f/V(約 −1.56 mm)に合う事を確かめる。
Task: Check that the F-to-C focal shift of a BK7 plano-convex f = 100 mm lens (Abbe number 64.17) matches the thin-lens value −f/V (about −1.56 mm).

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": (1.5168, 64.17), "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
cs = RT.chromatic_shift(system)                      # 既定の波長は F, d, C / default F, d, C lines
f, V = 100.0, 64.17
print(cs["axial_color"], -f / V)                     # -1.53 mm と -1.56 mm
assert len(cs["per_wavelength"]) == 3
assert cs["axial_color"] < 0                         # 青(F)が手前で焦点を結ぶ / blue focuses closer
assert abs(cs["axial_color"] - (-f / V)) / (f / V) < 0.03    # 厚さ 5 mm の分だけ違う / thickness accounts for the rest
assert abs(cs["efl_range"] - f / V) / (f / V) < 0.01
```

## 波長ごとの焦点距離は、その波長の屈折率で厚レンズの式 / Each wavelength's EFL is the thick-lens formula at that wavelength's index

やりたいこと: 波長ごとの EFL を、カタログのガラス N-BK7 のその波長の屈折率で計算した厚レンズの閉形式と突き合わせる(2 つの計算経路)。
Task: Compare each wavelength's EFL with the thick-lens closed form at the N-BK7 catalogue index for that wavelength (two computation paths).

```python
import raytrace as RT

R1, t = 51.68, 5.0
system = RT.lens_system([{"R": R1, "t": t, "n": "N-BK7", "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
cs = RT.chromatic_shift(system, wavelengths=(0.48613, 0.58756, 0.65627, 0.85))
assert len(cs["per_wavelength"]) == 4
# SCHOTT の公表値 n_F = 1.52238, n_d = 1.51680, n_C = 1.51432 / published catalogue indices
for lam, n_pub in ((0.48613, 1.52238), (0.58756, 1.51680), (0.65627, 1.51432)):
    assert abs(RT.refractive_index("N-BK7", lam) - n_pub) < 2e-5
for row in cs["per_wavelength"]:
    n = RT.refractive_index("N-BK7", row["wavelength_um"])
    closed = RT.thick_lens(R1, float("inf"), t, n)          # 閉形式 / closed form
    print(row["wavelength_um"], round(n, 5), row["efl"], closed["efl"])
    assert abs(row["efl"] - closed["efl"]) < 1e-9
    assert abs(row["efl"] - R1 / (n - 1.0)) < 1e-9          # 平凸: f = R/(n-1) / plano-convex ground truth
```

## 軸上色収差と Seidel の C_L が一致する / Axial colour agrees with the Seidel C_L

やりたいこと: 実光線で求めた軸上色収差(BFL の差)と、Seidel の軸上色収差係数 C_L から出す近軸の値 C_L/u'² を突き合わせる(2 つの計算経路)。
Task: Compare the traced axial colour (BFL difference) with the paraxial value C_L/u'² from the Seidel axial-colour sum (two computation paths).

```python
import raytrace as RT

system = RT.lens_system([{"R": 51.68, "t": 5.0, "n": (1.5168, 64.17), "ap": 12.5},
                         {"R": float("inf"), "t": None, "n": 1.0}], stop=0)
axial = RT.chromatic_shift(system)["axial_color"]                       # 経路 1 / path 1
c_l = RT.seidel_coefficients(system)["total"]["C_L"]                    # 経路 2 / path 2
u = RT.paraxial_trace(system)["na_image"]
print(axial, c_l / u ** 2)                           # -1.531 と -1.541 mm
assert abs(axial - c_l / u ** 2) / abs(axial) < 0.01
```

## 関連 / Related

- [seidel_coefficients](seidel_coefficients.md)
- [thick_lens](thick_lens.md)
- [paraxial_trace](paraxial_trace.md)
