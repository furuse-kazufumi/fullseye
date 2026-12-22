# blackbody_spectrum — 黒体の分光放射輝度(Planck の式) / Blackbody spectral radiance (Planck's law)

op: `spectralrad.blackbody_spectrum` · 例 3 本 / 3 examples

`L(λ, T) = 2hc²/λ⁵ · 1/(exp(hc/λkT) − 1)`、単位 W m⁻² sr⁻¹ nm⁻¹。返り値は `(n_points, 2)`: 列 0 が波長 [nm]、列 1 が L。`normalize_nm` を与えるとその波長で 1 の相対分布。ハロゲン電球(約 2800〜3200 K)・太陽(約 5772 K)・赤外の熱源の近似に使う。
`L(λ, T) = 2hc²/λ⁵ · 1/(exp(hc/λkT) − 1)` in W m⁻² sr⁻¹ nm⁻¹. Returns `(n_points, 2)`: column 0 wavelength [nm], column 1 L. With `normalize_nm` the curve is relative, 1 at that wavelength. Use it for halogen lamps (about 2800–3200 K), the Sun (about 5772 K) or infrared sources.

## ウィーンの変位則(ピークの波長) / Wien's displacement law (peak wavelength)

やりたいこと: 5772 K(太陽)と 2856 K(CIE 光源 A)のピーク波長が b/T(b = 2.897771955 × 10⁶ nm·K)になることを 0.1 nm 刻みで確かめる。
Task: Check, on a 0.1 nm grid, that the peak wavelength at 5772 K (the Sun) and 2856 K (CIE illuminant A) is b/T with b = 2.897771955 × 10⁶ nm·K.

```python
import numpy as np
import spectralrad as SR

b = 2.897771955e6                                    # ウィーンの定数 [nm K](CODATA)/ Wien's constant
for T, lo, hi in ((5772.0, 300.0, 800.0), (2856.0, 800.0, 1300.0)):
    s = SR.blackbody_spectrum(temperature_k=T, wl_min_nm=lo, wl_max_nm=hi, n_points=5001)
    peak = s[np.argmax(s[:, 1]), 0]
    print(T, "K peak", round(peak, 1), "nm, b/T =", round(b / T, 1))
    # 真値: λmax = b / T / Ground truth: Wien's displacement law
    assert abs(peak - b / T) <= 0.1
```

## シュテファン=ボルツマンの法則(全放射) / Stefan–Boltzmann law (total exitance)

やりたいこと: 1000 K の分光放射輝度を全波長で積分して π を掛けた放射発散度が σT⁴ = 56 704 W/m² になることを確かめる。
Task: Integrate the 1000 K spectral radiance over wavelength, multiply by π, and check the exitance equals σT⁴ = 56 704 W/m².

```python
import numpy as np
import spectralrad as SR

T = 1000.0
s = SR.blackbody_spectrum(temperature_k=T, wl_min_nm=100.0, wl_max_nm=200000.0, n_points=400001)
M = np.pi * np.trapezoid(s[:, 1], s[:, 0])            # ランバート面: M = πL / a Lambertian emitter: M = πL
sigma = 5.670374419e-8                                 # シュテファン=ボルツマン定数(CODATA)/ Stefan–Boltzmann constant
print(round(M, 1), round(sigma * T ** 4, 1))
# 真値: M = σT⁴(200 µm より長い裾は 2 × 10⁻⁵ 未満)/ Ground truth: σT⁴ (the tail past 200 µm is below 2e-5)
assert abs(M - sigma * T ** 4) < 1e-4 * sigma * T ** 4
```

## 相対分布(ある波長で 1) / Relative spectrum normalised at one wavelength

やりたいこと: 3000 K の分布を 560 nm で 1 にし、450 nm と 650 nm の値を Planck の式から手で計算した比と比べる。
Task: Normalise the 3000 K curve to 1 at 560 nm and compare its values at 450 and 650 nm with ratios computed by hand from Planck's law.

```python
import numpy as np
import spectralrad as SR

T = 3000.0
s = SR.blackbody_spectrum(temperature_k=T, wl_min_nm=450.0, wl_max_nm=650.0, n_points=21, normalize_nm=560.0)
c2 = 1.438776877e7                                    # 第 2 放射定数 hc/k [nm K] / second radiation constant
planck = lambda lam: lam ** -5 / np.expm1(c2 / (lam * T))
print(np.round(s[[0, 11, 20]], 6))                    # 450, 560, 650 nm
# 真値: Planck の式の比 / Ground truth: ratio of Planck's law
assert s[11, 0] == 560.0 and abs(s[11, 1] - 1.0) < 1e-12
assert abs(s[0, 1] - planck(450.0) / planck(560.0)) < 1e-9
assert abs(s[20, 1] - planck(650.0) / planck(560.0)) < 1e-9
```

## 関連 / Related

- [emva_photon_exposure](emva_photon_exposure.md)
