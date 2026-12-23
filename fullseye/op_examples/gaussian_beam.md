# gaussian_beam — ガウスビームの広がり / Gaussian-beam propagation

op: `optics.gaussian_beam` · 例 2 本 / 2 examples

`waist_um` はくびれの半径(1/e²)、`distance_mm` はくびれからの距離。返り値は半径 `radius_um`・レイリー長 `rayleigh_mm`・波面の曲率半径・グイ位相・広がり角など。

## レイリー長の所で半径は √2 倍 / At the Rayleigh range the radius grows by sqrt(2)

やりたいこと: レイリー長の所で半径は √2 倍。`gaussian_beam` を使う走る例(コピーしてそのまま動く)。
Task: At the Rayleigh range the radius grows by sqrt(2) with `gaussian_beam` (runnable as is).

```python
import math
import optics as O

w0, lam = 100.0, 1.064                              # um
zR_mm = math.pi * w0 ** 2 / lam / 1000.0            # 真値: zR = π w0² / λ
r = O.gaussian_beam(waist_um=w0, wavelength_um=lam, distance_mm=zR_mm)
print(round(r["rayleigh_mm"], 3), round(r["radius_um"], 3))    # 29.526 141.421
assert abs(r["rayleigh_mm"] - zR_mm) < 1e-9
assert abs(r["radius_um"] - math.sqrt(2.0) * w0) < 1e-9
assert abs(r["wavefront_radius_mm"] - 2 * zR_mm) < 1e-9 and abs(r["gouy_deg"] - 45.0) < 1e-9
```

## 遠くでの広がり角 / Far-field divergence

やりたいこと: 遠くでの広がり角。`gaussian_beam` を使う走る例(コピーしてそのまま動く)。
Task: Far-field divergence with `gaussian_beam` (runnable as is).

```python
import math
import optics as O

w0, lam = 50.0, 0.633                               # HeNe、くびれの半径 50 um
r = O.gaussian_beam(waist_um=w0, wavelength_um=lam, distance_mm=10000.0)
theta = lam / (math.pi * w0)                        # 真値: θ = λ/(π w0)、ラジアン
assert abs(r["divergence_mrad"] - 1000.0 * theta) < 1e-9
# 遠くでは半径 ≒ 距離 × 広がり角
assert abs(r["radius_um"] / (10000.0 * 1000.0 * theta) - 1.0) < 1e-3
```

## 関連 / Related

- [abcd_matrix](abcd_matrix.md)
- [thin_lens](thin_lens.md)
