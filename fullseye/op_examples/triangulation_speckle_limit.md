# triangulation_speckle_limit — レーザー三角測量のスペックルによる高さの床 / Speckle floor of laser triangulation

op: `coherent.triangulation_speckle_limit` · 例 2 本 / 2 examples

δz = C λ / (2π sin u_obs sin θ)(Dorsch, Häusler & Herrmann, Appl. Opt. 33(7):1306, 1994)。u_obs は観察側の開口角、θ は三角測量の角度、C は多重化などで変わる照明側のスペックルコントラスト。画素積分で下がる見かけの C は別量で、連続強度の重心を保存する箱平均による低下をそのままこの式に入れることはできない。2π の係数は二次資料からの引用(op の docstring に記載)で、指数(λ に +1、sin u と sin θ に −1)はシミュで確かめてある。
delta_z = C lambda / (2 pi sin u_obs sin theta) (Dorsch, Häusler & Herrmann 1994). u_obs is the observation aperture angle, theta the triangulation angle, C is the illumination speckle contrast, which can change with diversity. Pixel integration lowers the apparent image contrast. A continuous box average preserves the intensity centroid, so this model does not use the drop in apparent contrast as an improvement in centroid precision. The 2 pi factor is quoted from secondary sources (stated in the op's docstring); the exponents are gated by simulation.

## 赤のレーザーの床を閉形式で / The floor of a red laser against the closed form

やりたいこと: λ = 0.65 µm、sin u = 0.05、sin θ = 0.5 の高さの床と横の床、スペックルの大きさ 0.5145 λ/sin u を出し、式で検算する。
Task: Height floor, lateral floor and speckle size 0.5145 lambda/sin u for lambda = 0.65 um, sin u = 0.05, sin theta = 0.5, checked against the formulas.

```python
import math
from scipy.optimize import brentq
from scipy.special import j1
import coherent

lam, su, st = 0.65, 0.05, 0.5
r = coherent.triangulation_speckle_limit(wavelength_um=lam, sin_u_obs=su, sin_theta=st, contrast=1.0)
print(round(r["delta_z_um"], 3), round(r["delta_x_um"], 3), round(r["speckle_fwhm_um"], 3))   # 4.138 2.069 6.688

assert abs(r["delta_x_um"] - lam / (2 * math.pi * su)) < 1e-12
assert abs(r["delta_z_um"] - lam / (2 * math.pi * su * st)) < 1e-12
# スペックルの大きさ: |2 J1(x)/x|^2 = 1/2 の x から(0.5145 は x_half/pi の丸め)
# speckle size from |2 J1(x)/x|^2 = 1/2 (0.5145 is x_half/pi rounded)
x_half = brentq(lambda x: (2.0 * j1(x) / x) ** 2 - 0.5, 0.5, 3.0)
assert abs(r["speckle_fwhm_um"] - x_half / math.pi * lam / su) < 1e-5
```

## 青のレーザーと 4 枚の多重化で床を下げる / Lower the floor with a blue laser and 4-fold diversity

やりたいこと: 波長を 0.65 → 0.405 µm にし、`speckle_reduction` の 4 パターンのコントラスト(1/2)を渡すと、床が (0.405/0.65)·(1/2) 倍になる(指数 λ⁺¹、C⁺¹)。
Task: Changing 0.65 → 0.405 um and passing the 4-pattern contrast (1/2) from `speckle_reduction` scales the floor by (0.405/0.65)·(1/2) (exponents lambda^+1, C^+1).

```python
import math
import coherent

red = coherent.triangulation_speckle_limit(0.65, 0.05, 0.5, contrast=1.0)
C4 = coherent.speckle_reduction(n_patterns=4)["contrast"]
blue = coherent.triangulation_speckle_limit(0.405, 0.05, 0.5, contrast=C4)
shorter = coherent.triangulation_speckle_limit(0.405, 0.05, 0.5, contrast=1.0)
diverse = coherent.triangulation_speckle_limit(0.65, 0.05, 0.5, contrast=C4)
print(round(red["delta_z_um"], 3), round(blue["delta_z_um"], 3))     # 4.138 1.289
assert abs(C4 - 0.5) < 1e-12
denominator = 2 * math.pi * 0.05 * 0.5
for result, wavelength, contrast in ((red, 0.65, 1.0), (shorter, 0.405, 1.0),
                                      (diverse, 0.65, 0.5), (blue, 0.405, 0.5)):
    assert abs(result["delta_z_um"] - contrast * wavelength / denominator) < 1e-12
```

## 関連 / Related

- [speckle_reduction](speckle_reduction.md)
- [light_section_profile](light_section_profile.md)
- PoC: `examples/poc_laser_line_speckle_floor.py`
