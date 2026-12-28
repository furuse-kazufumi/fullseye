# grating_dispersion — 回折格子の式・角分散・分解能・重なる次数 / Grating equation, angular dispersion, resolving power and order overlap

op: `gratingspec.grating_dispersion` · 例 4 本 / 4 examples

格子の式 mλ = d(sin α + sin β)(Palmer の符号: α と β は法線から、同じ側が正)。d = 1/G(G は溝の密度 本/mm)。0 次と伝わらない次数は ValueError。
Grating equation m lambda = d (sin alpha + sin beta) (Palmer's sign convention: both angles from the normal, same side positive), d = 1/G. Order 0 and evanescent orders raise ValueError.

## 回折角と角分散・線分散を教科書の式で / Diffraction angle, angular and linear dispersion against the textbook

やりたいこと: 1200 本/mm、550 nm、入射 10°、1 次の回折角 β、角分散 dβ/dλ = m/(d cos β)、逆線分散 P = d cos β/(m f)(f = 100 mm)を出し、手で解いた値と比べる。
Task: For 1200 lines/mm, 550 nm, 10° incidence and first order, compute beta, the angular dispersion m/(d cos beta) and the reciprocal linear dispersion d cos beta/(m f) (f = 100 mm), and compare with a hand solution.

```python
import math
import gratingspec

G, lam, alpha, m, f = 1200.0, 550.0, 10.0, 1, 100.0
g = gratingspec.grating_dispersion(G, lam, alpha, m, focal_length_mm=f, illuminated_width_mm=25.0)
print(round(g["beta_deg"], 4), round(g["angular_dispersion_deg_per_nm"], 5), round(g["reciprocal_linear_dispersion_nm_per_mm"], 4))
# 29.1011 0.07869 7.2814

d_nm = 1e6 / G                                           # 溝の間隔 / groove spacing (nm)
beta = math.asin(m * lam / d_nm - math.sin(math.radians(alpha)))
assert abs(g["beta_deg"] - math.degrees(beta)) < 1e-9
angular_rad = m / (d_nm * math.cos(beta))
assert abs(g["angular_dispersion_rad_per_nm"] - angular_rad) < 1e-15
assert abs(g["angular_dispersion_deg_per_nm"] - math.degrees(angular_rad)) < 1e-12
assert abs(g["reciprocal_linear_dispersion_nm_per_mm"] - d_nm * math.cos(beta) / (m * f)) < 1e-9   # nm/mm
```

## 分解能 mN と Littrow の角 / Resolving power mN and the Littrow angle

やりたいこと: 幅 25 mm を照らした 1200 本/mm の格子の溝の数 N = 30000、分解能 R = |m| N(2 次で 60000)、Rayleigh の限界 λ/R、Littrow の角 sin θ = mλ/(2d) を確かめる。
Task: A 25 mm-wide illuminated 1200 lines/mm grating has N = 30000 grooves, resolving power R = |m| N (60000 in second order), Rayleigh limit lambda/R, and Littrow angle sin theta = m lambda/(2d).

```python
import math
import gratingspec

g = gratingspec.grating_dispersion(1200.0, 500.0, 20.0, 2, illuminated_width_mm=25.0)
N = 25.0 * 1200.0
print(g["grooves_illuminated"], g["resolving_power"], round(g["littrow_deg"], 4))   # 30000.0 60000.0 36.8699
assert g["grooves_illuminated"] == N
assert g["resolving_power"] == 2 * N
assert abs(g["rayleigh_limit_nm"] - 500.0 / (2 * N)) < 1e-12
assert abs(g["littrow_deg"] - math.degrees(math.asin(2 * 500.0 / (2 * 1e6 / 1200.0)))) < 1e-9
```

## 2 次・3 次の迷光の波長(次数の重なり) / Stray wavelengths from higher orders (order overlap)

やりたいこと: 1 次の 550 nm と同じ角度に、2 次の 275 nm と 3 次の 183.3 nm が出る(mλ が同じ)。`overlaps` がそれを返し、`free_spectral_range_nm` はこの op の慣用指標 λ/|m|。同一角度に重なる隣の高次との波長差は λ/(|m| + 1)。分光器の前に次数カットのフィルタが要る理由。
Task: The same angle as 550 nm in first order also receives 275 nm in second and 183.3 nm in third order (equal m lambda). `overlaps` lists them, and `free_spectral_range_nm` gives the conventional indicator λ/|m|. The wavelength gap to the adjacent higher order at the same angle is λ/(|m| + 1). This is why a spectrometer needs an order-sorting filter.

```python
import gratingspec

g = gratingspec.grating_dispersion(1200.0, 550.0, 10.0, 1)
overlaps = dict(g["overlaps"])
print(overlaps[2], round(overlaps[3], 4))                # 275.0 183.3333
assert abs(overlaps[2] - 550.0 / 2) < 1e-9               # 真値 m'λ' = mλ / ground truth
assert abs(overlaps[3] - 550.0 / 3) < 1e-9
assert g["free_spectral_range_nm"] == 550.0
```

## 2 枚の格子を続けて置く(`wave_grating_orders` へ渡す) / Two gratings in a row, with `wave_grating_orders`

やりたいこと: 1 枚目の回折光を、平行に置いた同じ格子の 2 枚目へ通す。入射角の符号は 2 つの op で逆(sin_in = −sin α、sin_out = sin β)。1 枚目を +1 次、2 枚目を −1 次で通すと、どの波長も元の向きに戻る(パルス圧縮の格子対)。
Task: Send the diffracted light of one grating through a second, equal grating parallel to it. The two ops count the angle of incidence with opposite signs (sin_in = -sin alpha, sin_out = sin beta). With order +1 in the first and -1 in the second, every wavelength leaves in the original direction (the grating pair of a pulse compressor).

```python
import math
import gratingspec
import mathops

G, alpha = 600.0, 12.0
incoming = -math.sin(math.radians(alpha))                # 光の進む向きで数えた入射 / the same incidence as a direction of travel
for lam in (500.0, 600.0, 700.0):
    first = gratingspec.grating_dispersion(G, lam, alpha, 1)
    sin_beta = math.sin(math.radians(first["beta_deg"]))
    same = mathops.wave_grating_orders(1000.0 / G, lam, incoming, orders=(1,))
    assert abs(same["sin_out"][0] - sin_beta) < 1e-12    # 2 つの op が同じ向きを言う / both ops name the same direction
    second = mathops.wave_grating_orders(1000.0 / G, lam, sin_beta, orders=(-1,))
    print(lam, round(first["beta_deg"], 3), round(float(second["angle_deg"][0]), 9))   # 向きは毎回 -12.0 / always -12.0
    assert abs(second["angle_deg"][0] + alpha) < 1e-9
```

## 関連 / Related

- [czerny_turner_design](czerny_turner_design.md)
- [spectrometer_bandpass](spectrometer_bandpass.md)
- [wave_grating_orders](wave_grating_orders.md)
- PoC: `examples/poc_spectrometer_illumination.py`
