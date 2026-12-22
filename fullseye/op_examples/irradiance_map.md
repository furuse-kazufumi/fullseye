# irradiance_map — 照明から部品の面への照度の地図 / Irradiance on the part plane

op: `illumdesign.irradiance_map` · 例 4 本 / 4 examples

光源は `illumdesign.light_source` の dict(`point`・`ring`・`bar`・`dome`・`coaxial`・`backlight`・`custom`)。面は光軸中心で `size_mm = (縦, 横)` を `shape = (行, 列)` に分ける。画素の中心は `x = ((j + 0.5)/W − 0.5)·横`、`y = (0.5 − (i + 0.5)/H)·縦`(行 0 が上、+y が上)。単位は 強度 / mm²。
The light is a dict from `illumdesign.light_source` (`point`, `ring`, `bar`, `dome`, `coaxial`, `backlight`, `custom`). The plane is centred on the axis, `size_mm = (height, width)` sampled on `shape = (rows, cols)`; pixel centres are `x = ((j + 0.5)/W − 0.5)·width`, `y = (0.5 − (i + 0.5)/H)·height` (row 0 at the top, +y up). Units: intensity / mm².

## 点光源の cos³ 則 / The cos³ law of an isotropic point source

やりたいこと: 高さ 100 mm の等方的な点光源(`cos_exponent=0`)の照度が、真下で I0/h²、横にずれると I0 cos³θ/h² になることを確かめる。
Task: Check that an isotropic point source (`cos_exponent=0`) 100 mm up gives I0/h² straight below and I0 cos³θ/h² off to the side.

```python
import numpy as np
import illumdesign as I

h, w, cols = 100.0, 200.0, 201
light = I.light_source("point", height_mm=h, intensity=1.0, cos_exponent=0.0)
E = I.irradiance_map(light, size_mm=(1.0, w), shape=(1, cols))[0]
x = ((np.arange(cols) + 0.5) / cols - 0.5) * w               # 画素の中心 / pixel centres
theta = np.arctan(x / h)
print(E[100] * h * h, round(E[0] / E[100], 4))              # 1.0, cos³(44.8°)
# 真値: 逆二乗と入射角の cos → E = I0 cos³θ / h² / Ground truth: inverse square × obliquity
assert x[100] == 0.0 and abs(E[100] - 1.0 / h ** 2) < 1e-18
assert np.abs(E - np.cos(theta) ** 3 / h ** 2).max() < 1e-12 / h ** 2
```

## 逆二乗則: 高さを 2 倍にすると 1/4 / Inverse-square law: double the height, a quarter of the light

やりたいこと: 光源の高さを 50 → 100 → 200 mm と 2 倍ずつにし、真下の照度が 1/4 ずつになることを確かめる。
Task: Double the source height 50 → 100 → 200 mm and check the irradiance straight below drops by 4 each time.

```python
import illumdesign as I

centre = []
for h in (50.0, 100.0, 200.0):
    light = I.light_source("point", height_mm=h, intensity=2.5, cos_exponent=1.0)
    centre.append(float(I.irradiance_map(light, size_mm=(1.0, 1.0), shape=(1, 1))[0, 0]))
print(centre)
# 真値: E = I0 / h²(真下では cos = 1)/ Ground truth: E = I0 / h² on the axis
for h, e in zip((50.0, 100.0, 200.0), centre):
    assert abs(e - 2.5 / h ** 2) < 1e-15
assert abs(centre[0] / centre[1] - 4.0) < 1e-12 and abs(centre[1] / centre[2] - 4.0) < 1e-12
```

## 下向きのランバート光源は cos⁴ 則 / A downward Lambertian source follows the cos⁴ law

やりたいこと: 下向きの LED(ランバート配光、`cos_exponent=1`)では、出る向きの cos が 1 つ増えて I0 cos⁴θ/h² になることを、`relative_illumination` の cos⁴ と比べて確かめる。
Task: For a downward LED (Lambertian, `cos_exponent=1`) the emission cosine adds one power: I0 cos⁴θ/h². Compare with the cos⁴ curve of `relative_illumination`.

```python
import numpy as np
import illumdesign as I
import optics as O

h = 100.0
light = I.light_source("point", height_mm=h, intensity=1.0, cos_exponent=1.0)
x = np.array([0.0, h * np.tan(np.radians(30.0)), h])         # 0°, 30°, 45° の位置 / at 0°, 30°, 45°
E = np.array([I.irradiance_map(dict(light, emitters=light["emitters"] - [xi, 0.0, 0.0]),
                               size_mm=(1e-3, 1e-3), shape=(1, 1))[0, 0] for xi in x])
rel = O.relative_illumination(half_angle_deg=45.0, samples=4)   # 0, 15, 30, 45 deg
print(np.round(E / E[0], 6), np.round(rel[[0, 2, 3], 1], 6))
# 真値: 別の op(relative_illumination の cos⁴)/ Ground truth: the cos⁴ of another op
assert np.abs(E / E[0] - rel[[0, 2, 3], 1]).max() < 1e-12
```

## ランバート面の円板で E = πL / A Lambertian disc gives E = πL

やりたいこと: 輝度 L の一様なランバートの円板(半径 R、高さ d)の真下の照度が π L sin²α(sin α = R/√(R² + d²))になり、円板が大きくなると πL に近づくことを確かめる。円板は小さな下向きのランバート光源の集まりで作る(1 個の強度 = L × 面積 / 個数)。
Task: Check that a uniform Lambertian disc of radiance L (radius R, height d) gives π L sin²α below its centre (sin α = R/√(R² + d²)), approaching πL as the disc grows. The disc is a set of small downward Lambertian emitters (intensity of each = L × area / count).

```python
import numpy as np
import illumdesign as I

L, d, n = 1.0, 100.0, 4096                              # 個数の上限は MAX_EMITTERS = 4096 / capped by MAX_EMITTERS
out = []
for R in (50.0, 100.0, 1000.0):
    k = np.arange(n)
    r = R * np.sqrt((k + 0.5) / n)                              # 等面積の点(ひまわり配置)/ equal-area points
    ph = k * np.pi * (3.0 - np.sqrt(5.0))
    pts = np.stack([r * np.cos(ph), r * np.sin(ph), np.full(n, d)], axis=1)
    disc = I.light_source("custom", emitters=pts, directions=np.tile([0.0, 0.0, -1.0], (n, 1)),
                          intensity=L * np.pi * R * R / n, cos_exponent=1.0)
    E = float(I.irradiance_map(disc, size_mm=(1e-3, 1e-3), shape=(1, 1))[0, 0])
    sin2 = R * R / (R * R + d * d)
    out.append((R, E, np.pi * L * sin2))
    print(R, round(E, 6), round(np.pi * L * sin2, 6))
# 真値: 円板の照度の閉形式 E = πL sin²α、R → ∞ で E = πL / Ground truth: closed form, E → πL
for R, E, ref in out:
    assert abs(E - ref) < 1e-4 * ref
assert abs(out[-1][1] - np.pi * L) < 0.01 * np.pi * L
```

## 関連 / Related

- [illumination_uniformity](illumination_uniformity.md)
- [relative_illumination](relative_illumination.md)
- [render_lambertian](render_lambertian.md)
