# thin_film_reflectance — 薄膜の分光反射率(特性行列の厳密解) / Spectral reflectance of a thin film (exact characteristic matrix)

op: `matappear.thin_film_reflectance` · 例 4 本 / 4 examples

波長 `nm`、膜厚 `thickness_nm`、膜の屈折率 `n_film`、基板 `n_sub`(実数・複素数 n + ik・材料名、例 "BK7"・"TI")。入射側は `n_out`(既定は空気)。多重反射を全部含む。膜の下の層は `under_layers`。
Wavelength `nm`, thickness `thickness_nm`, film index `n_film`, substrate `n_sub` (real, complex n + ik, or a material name such as "BK7" or "TI"). Incident medium `n_out` (air by default). All multiple reflections included; extra layers go in `under_layers`.

## 膜厚 0 はガラスのフレネル反射 / Zero thickness is the bare-glass Fresnel reflection

やりたいこと: 膜厚 0 では反射率が基板単体のフレネル反射 ((1 − n)/(1 + n))² になる。屈折率 1.5 のガラスで 0.04。
Task: At zero thickness the reflectance is the bare substrate's Fresnel value ((1 - n)/(1 + n))^2: 0.04 for n = 1.5 glass.

```python
import numpy as np
import matappear

R = matappear.thin_film_reflectance([450.0, 550.0, 650.0], thickness_nm=0.0, n_film=1.38, n_sub=1.5)
print(R)                                     # [0.04 0.04 0.04]
assert R.shape == (3,)
assert np.all((0 <= R) & (R <= 1))
assert np.allclose(R, ((1.0 - 1.5) / (1.0 + 1.5)) ** 2, rtol=0, atol=1e-15)
```

## λ/4 の反射防止膜は設計の波長で反射 0 / A quarter-wave AR coating reflects nothing at its design wavelength

やりたいこと: 屈折率 √1.5 の膜を 550 nm の λ/4 の厚さ(550/(4n))でガラス(1.5)に付けると、550 nm で反射が 0、両側の波長では 0 より大きく素のガラスの 0.04 より小さい。
Task: A film of index sqrt(1.5) and quarter-wave thickness at 550 nm (550/(4n)) on n = 1.5 glass reflects 0 at 550 nm, and between 0 and the bare-glass 0.04 on either side.

```python
import math
import numpy as np
import matappear

n_film = math.sqrt(1.5)
R = matappear.thin_film_reflectance([450.0, 550.0, 650.0], thickness_nm=550.0 / (4 * n_film), n_film=n_film, n_sub=1.5)
print(R)                                     # about [0.0049, 0, 0.0024]
assert R.shape == (3,)
assert np.all((0 <= R) & (R <= 1))
# 四分の一波長の光学膜厚での Airy 反射率 / Airy reflectance at quarter-wave optical thickness.
r01 = (1.0 - n_film) / (1.0 + n_film)
r12 = (n_film - 1.5) / (n_film + 1.5)
phase = np.exp(1j * np.pi * 550.0 / np.array([450.0, 550.0, 650.0]))
expected = np.abs((r01 + r12 * phase) / (1 + r01 * r12 * phase)) ** 2
assert np.allclose(R, expected, rtol=0, atol=1e-12)
assert R[1] < 1e-20
```

## シャボン玉の膜を Airy の式で検算 / A soap film against the Airy formula

やりたいこと: 空気の中の水の膜(n = 1.33、厚さ 350 nm、両側が空気)の反射率を、1 層の Airy の式 R = |r1 + r2 e^{2iβ}|² / |1 + r1 r2 e^{2iβ}|²(β = 2π n d / λ、垂直入射)で別に計算して比べる。
Task: A water film in air (n = 1.33, 350 nm, air on both sides) against the single-layer Airy formula R = |r1 + r2 e^{2i beta}|^2 / |1 + r1 r2 e^{2i beta}|^2 with beta = 2 pi n d / lambda (normal incidence), written separately.

```python
import numpy as np
import matappear

lam = np.linspace(400.0, 700.0, 31)
n, d = 1.33, 350.0
R = matappear.thin_film_reflectance(lam, thickness_nm=d, n_film=n, n_sub=1.0)

assert R.shape == (31,)
assert np.all((0 <= R) & (R <= 1))

r1 = (1.0 - n) / (1.0 + n)                   # 空気 → 膜 / air to film
r2 = (n - 1.0) / (n + 1.0)                   # 膜 → 空気 / film to air
e = np.exp(2j * (2 * np.pi * n * d / lam))
airy = np.abs(r1 + r2 * e) ** 2 / np.abs(1 + r1 * r2 * e) ** 2
print(round(float(R.max()), 4), round(float(lam[np.argmax(R)]), 1))
assert np.allclose(R, airy, rtol=0, atol=1e-12)
```

## 材料名 "BK7" は Schott の Sellmeier 式の屈折率 / The material name "BK7" uses the Schott Sellmeier index

やりたいこと: 基板を材料名 "BK7" で渡したときの膜厚 0 の反射率が、Schott の公表の Sellmeier 係数で計算した屈折率のフレネル反射と合うことを確かめる。
Task: With the substrate given by name ("BK7") and zero thickness, the reflectance matches the Fresnel reflection of the index from Schott's published Sellmeier coefficients.

```python
import numpy as np
import matappear

lam_nm = np.array([486.13, 587.56, 656.27])
R = matappear.thin_film_reflectance(lam_nm, thickness_nm=0.0, n_film=1.38, n_sub="BK7")

# Schott N-BK7 の Sellmeier 係数(公表値、λ は µm)/ published Schott N-BK7 Sellmeier coefficients
B = (1.03961212, 0.231792344, 1.01046945)
C = (0.00600069867, 0.0200179144, 103.560653)
L2 = (lam_nm / 1000.0) ** 2
n = np.sqrt(1.0 + sum(b * L2 / (L2 - c) for b, c in zip(B, C)))
print(np.round(n, 5))                         # [1.52238 1.51680 1.51432]
assert abs(n[1] - 1.5168) < 1e-4              # n_d of N-BK7 (Schott datasheet)
assert np.allclose(R, ((1.0 - n) / (1.0 + n)) ** 2, atol=2e-5)
```

## 関連 / Related

- [grating_wavelengths](grating_wavelengths.md)
- [chromatic_confocal_readout](chromatic_confocal_readout.md)
