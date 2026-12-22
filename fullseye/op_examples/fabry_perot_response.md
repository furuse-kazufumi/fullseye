# fabry_perot_response — Fabry-Perot 共振器の設計量(FSR・フィネス・線幅) / Fabry-Perot cavity design quantities (FSR, finesse, linewidth)

op: `cavityoptics.fabry_perot_response` · 例 3 本 / 3 examples

鏡の透過率は**強度**の透過率(0 ≤ T < 1)、損失は吸収と散乱(T + ℓ < 1)。真空の FSR は c/(2L)。分散媒質で満たしたエタロンの局所的な FSR は c/(2n_g L) で、往復位相の周波数微分から求まる。無分散近似では n_g = n なので光路長 nL を `length_m` に渡せる。
Mirror transmittances are **intensity** transmittances (0 ≤ T < 1), losses are absorption plus scattering (T + ℓ < 1). The vacuum FSR is c/(2L). The round-trip phase derivative gives a local FSR of c/(2n_g L) in a dispersive, filled etalon. In the nondispersive approximation n_g = n, so pass the optical length nL as `length_m`.

## 10 mm のエタロン: FSR とAiry の線幅 / A 10 mm etalon: FSR and Airy linewidth

やりたいこと: 鏡の反射率 99 %(透過 1 %)、間隔 10 mm の対称なエタロンの自由スペクトル領域とフィネスを出し、FSR = c/(2L) と Airy 透過曲線の半値全幅で検算する。`finesse` は高フィネス近似 F ≈ FSR/FWHM の値で、式は π√(r₁r₂)/(1 − r₁r₂)。rᵢ は振幅反射係数。
Task: A symmetric 10 mm etalon with 99 % mirrors (1 % transmission): Check the vacuum FSR and the Airy transmission FWHM. The reported `finesse` is the high-finesse approximation π√(r₁r₂)/(1 − r₁r₂) to FSR/FWHM, with amplitude reflection coefficients rᵢ.

```python
import math
import cavityoptics

L_m, T = 0.010, 0.01
fp = cavityoptics.fabry_perot_response(L_m, 1550.0, itm_transmittance=T, etm_transmittance=T)
print(round(fp["fsr_hz"] / 1e9, 4), round(fp["finesse"], 2))     # 14.9896 GHz, 312.58

c = 299792458.0                                    # 光速(定義値)/ speed of light (exact, SI)
fsr = c / (2.0 * L_m)
a = 1.0 - T
finesse_approx = math.pi * math.sqrt(a) / T
fwhm = fsr * (2.0 / math.pi) * math.asin(T / (2.0 * math.sqrt(a)))
assert abs(fp["fsr_hz"] - fsr) < 1e-3
assert abs(fp["finesse"] - finesse_approx) < 1e-9
assert abs(fp["linewidth_approx_hz"] - fsr / finesse_approx) < 1e-3
assert abs(fp["linewidth_hz"] - fwhm) < 1e-3
```

## 線幅を Airy 関数の半値で独立に測る / Measure the linewidth independently at the half maximum of the Airy function

やりたいこと: 透過の Airy 関数 T(φ) = T1 T2 / |1 − r1 r2 e^{iφ}|² を細かく標本化して半値の幅を数え、op の `linewidth_hz` と比べる。損失の無い対称な共振器では共振で透過 1・反射 0(インピーダンス整合)。
Task: Sample the transmission Airy function T(phi) = T1 T2 / |1 - r1 r2 e^{i phi}|^2 finely, count its full width at half maximum and compare with `linewidth_hz`. A lossless symmetric cavity transmits 1 and reflects 0 on resonance (impedance matched).

```python
import numpy as np
import cavityoptics

L_m, T = 0.05, 0.02
fp = cavityoptics.fabry_perot_response(L_m, 1064.0, itm_transmittance=T, etm_transmittance=T)
r1 = r2 = np.sqrt(1.0 - T)
fsr = 299792458.0 / (2.0 * L_m)
assert abs(fp["fsr_hz"] - fsr) < 1e-3
nu = np.linspace(-0.02 * fsr, 0.02 * fsr, 400001)          # 共振のまわりの周波数のずれ / detuning
phi = 2.0 * np.pi * nu / fsr                                # 往復の位相 / round-trip phase
trans = T * T / np.abs(1.0 - r1 * r2 * np.exp(1j * phi)) ** 2
above = nu[trans >= 0.5 * trans.max()]
assert len(above) >= 2 and len(above) < nu.size
fwhm_sampled = above[-1] - above[0]
print(round(fp["linewidth_hz"] / 1e6, 4), round(fwhm_sampled / 1e6, 4))   # 19.2795 / 19.2791 MHz
assert abs(fwhm_sampled - fp["linewidth_hz"]) < 2 * (nu[1] - nu[0])
assert 0 <= fp["transmission_max"] <= 1.0 + 1e-12
assert abs(fp["transmission_max"] - 1.0) < 1e-12
assert 0 <= fp["reflection_min"] < 1e-12
assert abs(fp["pole_hz"] - fwhm_sampled / 2.0) < nu[1] - nu[0]
```

## aLIGO の腕の共振器(既定値)と公表値 / The aLIGO arm cavity (defaults) against published values

やりたいこと: 既定値は aLIGO の腕(L = 3994.5 m、入力鏡 1.4 %、終端鏡 5 ppm、1064 nm)。公表値(フィネス約 450、FSR 37.5 kHz、共振器の極 約 42 Hz)と比べる。
Task: The defaults are the aLIGO arm (L = 3994.5 m, 1.4 % input mirror, 5 ppm end mirror, 1064 nm); compare with the published values (finesse about 450, FSR 37.5 kHz, cavity pole about 42 Hz).

```python
import math
import cavityoptics

fp = cavityoptics.fabry_perot_response()
print(round(fp["finesse"], 1), round(fp["fsr_hz"], 1), round(fp["pole_hz"], 2), round(fp["power_gain"], 1))
# 445.5 37525.7 42.12 283.5

# 公表値: フィネス 450 と鏡の透過率は Aasi et al., Class. Quantum Grav. 32, 074001 (2015) の表、
# 極 約 42 Hz は aLIGO の文献で広く引かれる値 / published: finesse 450 and the mirror transmittances from
# the table of Aasi et al. (2015); the ~42 Hz pole is the value widely quoted for aLIGO
assert abs(fp["fsr_hz"] - 37.5e3) < 0.1e3
assert 430.0 < fp["finesse"] < 460.0
assert 40.0 < fp["pole_hz"] < 44.0
# 循環の増幅 = T1 / (1 - r1 r2)^2(損失なし)/ power gain closed form
T1, T2, L_m = 0.014, 5e-6, 3994.5
a = math.sqrt((1.0 - T1) * (1.0 - T2))
fsr = 299792458.0 / (2.0 * L_m)
assert abs(fp["fsr_hz"] - fsr) < 1e-6
assert abs(fp["finesse"] - math.pi * math.sqrt(a) / (1.0 - a)) < 1e-8
assert abs(fp["pole_hz"] - fsr / math.pi * math.asin((1.0 - a) / (2.0 * math.sqrt(a)))) < 1e-8
assert abs(fp["power_gain"] - T1 / (1.0 - a) ** 2) < 1e-6
```

## 関連 / Related

- [gaussian_beam](gaussian_beam.md)
- PoC: `examples/poc_gw_detector_pseudo_simulation.py`
