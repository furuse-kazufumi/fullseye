# gaussian_beam — ガウスビームの広がり(スポット半径・波面の曲率・Gouy 位相) / Gaussian-beam spot radius, wavefront curvature and Gouy phase

op: `optics.gaussian_beam` · 例 3 本 / 3 examples

単位: くびれの半径 `waist_um` と波長 `wavelength_um` は µm、くびれからの距離 `distance_mm` は mm。ビーム半径 w は強度 I/I₀ = exp(−2r²/w²) が 1/e²、場の振幅 E/E₀ = exp(−r²/w²) が 1/e になる半径。強度の 1/e² 直径は 2w、強度 FWHM の直径は w√(2 ln 2)。基本モード(TEM00)だけで、M² は受けない。
Units: `waist_um` and `wavelength_um` in µm, `distance_mm` from the waist in mm. The beam radius w is where intensity I/I₀ = exp(−2r²/w²) is 1/e² and field amplitude E/E₀ = exp(−r²/w²) is 1/e. The 1/e² intensity diameter is 2w, and the intensity FWHM diameter is w√(2 ln 2). Fundamental mode (TEM00) only; no M² factor.

## レイリー長とスポット半径を閉形式で検算 / Rayleigh length and spot radius against the closed form

やりたいこと: Nd:YAG(1.064 µm)のくびれ半径 100 µm のビームが 10 mm 先でどれだけ広がるかを出し、教科書の式で検算する。
Task: Find how far a 100 µm-waist Nd:YAG (1.064 µm) beam has spread 10 mm from the waist, checked against the textbook formulas.

```python
import math
import optics

w0_um, lam_um, z_mm = 100.0, 1.064, 10.0
b = optics.gaussian_beam(waist_um=w0_um, wavelength_um=lam_um, distance_mm=z_mm)
print(round(b["rayleigh_mm"], 3), round(b["radius_um"], 2))     # 29.526 mm, 105.58 um

# 真値(教科書の閉形式)/ ground truth (closed form): z_R = pi w0^2 / lambda, w(z) = w0 sqrt(1 + (z/z_R)^2)
zr_mm = math.pi * w0_um ** 2 / lam_um * 1e-3
w_um = w0_um * math.sqrt(1.0 + (z_mm / zr_mm) ** 2)
assert abs(b["rayleigh_mm"] - zr_mm) < 1e-9
assert abs(b["radius_um"] - w_um) < 1e-9
```

## レイリー長の所では √2 倍・曲率半径最小・Gouy 45° / At z = z_R: sqrt(2) spot, minimum wavefront radius, 45° Gouy phase

やりたいこと: ちょうどレイリー長の位置での値が、教科書の 3 つの事実(スポットが √2 倍、波面の曲率半径が 2 z_R で最小、Gouy 位相 45°)に合うことを確かめる。くびれ(z = 0)では波面は平面で、曲率半径は inf、曲率は 0。
Task: At exactly one Rayleigh length the spot is sqrt(2) w0, the wavefront radius is 2 z_R (its minimum) and the Gouy phase is 45°; at the waist the wavefront is flat (radius inf, curvature 0).

```python
import math
import optics

w0_um, lam_um = 50.0, 0.633                       # He-Ne, 50 um waist / He-Ne レーザー、くびれ半径 50 um
zr_mm = math.pi * w0_um ** 2 / lam_um * 1e-3
at_zr = optics.gaussian_beam(w0_um, lam_um, zr_mm)
at_waist = optics.gaussian_beam(w0_um, lam_um, 0.0)

# 曲率半径 R(z) = z (1 + (z_R/z)^2) を z のまわりで数値で調べ、最小が z_R にあることも確かめる
# scan R(z) numerically: its minimum over z is at z = z_R
zs = [zr_mm * f for f in (0.5, 0.8, 0.95, 1.05, 1.2, 2.0)]
radii = [optics.gaussian_beam(w0_um, lam_um, z)["wavefront_radius_mm"] for z in zs]
assert min(radii) > at_zr["wavefront_radius_mm"]
assert abs(at_waist["rayleigh_mm"] - zr_mm) < 1e-9
assert at_waist["wavefront_radius_mm"] == math.inf and at_waist["curvature_per_mm"] == 0.0
assert abs(at_zr["radius_um"] - math.sqrt(2.0) * w0_um) < 1e-9
assert abs(at_zr["wavefront_radius_mm"] - 2.0 * zr_mm) < 1e-9
assert abs(at_zr["gouy_deg"] - 45.0) < 1e-9
```

## ガラスの中のビームと遠方の広がり角 / A beam inside glass and its far-field divergence

やりたいこと: 屈折率 1.5 の媒質の中では、レイリー長が n 倍に延び、広がり角が 1/n になる。ビームパラメータ積 w0·θ = λ/(πn) を確かめる。
Task: In a medium of index 1.5 the Rayleigh length grows by n and the divergence shrinks by 1/n; check the beam-parameter product w0·θ = λ/(π n).

```python
import math
import optics

w0_um, lam_um, n = 20.0, 1.55, 1.5
air = optics.gaussian_beam(w0_um, lam_um, 0.0, n_medium=1.0)
glass = optics.gaussian_beam(w0_um, lam_um, 0.0, n_medium=n)
print(round(air["divergence_mrad"], 2), round(glass["divergence_mrad"], 2))   # 24.67 mrad, 16.45 mrad

# 真値 / ground truth: theta = lambda / (pi n w0)  (half angle, rad), z_R = pi w0^2 n / lambda
for beam, index in ((air, 1.0), (glass, n)):
    theta_mrad = lam_um / (math.pi * index * w0_um) * 1e3
    zr_mm = math.pi * w0_um ** 2 * index / lam_um * 1e-3
    assert abs(beam["divergence_mrad"] - theta_mrad) < 1e-9
    assert abs(beam["rayleigh_mm"] - zr_mm) < 1e-12
assert abs(glass["waist_um"] * glass["divergence_mrad"] * 1e-3 - lam_um / (math.pi * n)) < 1e-12
```

## 関連 / Related

- [abcd_matrix](abcd_matrix.md) — ABCD 行列でビームを集光する例 / focusing a beam with an ABCD matrix
- [abcd_trace](abcd_trace.md)
- [fabry_perot_response](fabry_perot_response.md)
