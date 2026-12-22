# confocal_axial_response — 共焦点顕微鏡の軸方向の応答 I(z) / Axial response I(z) of a confocal microscope

op: `chromconf.confocal_axial_response` · 例 2 本 / 2 examples

焦点からのずれ z [µm] に対する検出強度を pairs `(z, I)` で返す。鏡面(`target="mirror"`)は I = [sin(u/2)/(u/2)]²、点の散乱体(`"point"`)は [sin(u/4)/(u/4)]⁴、u = 8π n z sin²(α/2)/λ(Corle–Chou–Kino 1986、Wilson & Sheppard 1984)。NA は媒質の中の n sin α。
Returns pairs `(z, I)`: detected intensity against defocus z [um]. A mirror (`target="mirror"`) gives [sin(u/2)/(u/2)]^2, a point scatterer (`"point"`) [sin(u/4)/(u/4)]^4, with u = 8 pi n z sin^2(alpha/2)/lambda (Corle–Chou–Kino 1986, Wilson & Sheppard 1984). NA is n sin alpha in the medium.

## 鏡面の応答を sinc² の閉形式で / The mirror response against the sinc^2 closed form

やりたいこと: NA 0.3、550 nm の鏡面の応答を、numpy の sinc で書いた閉形式と比べる。
Task: Compare the mirror response at NA 0.3 and 550 nm with the closed form written with numpy's sinc.

```python
import math
import numpy as np
import chromconf

na, lam_um = 0.3, 0.55
r = chromconf.confocal_axial_response(-20.0, 20.0, 801, lam_um * 1e3, na)
s2 = (1.0 - math.sqrt(1.0 - na * na)) / 2.0            # sin^2(alpha/2)
assert r.shape == (801, 2)
z_um = np.linspace(-20.0, 20.0, 801)
closed = np.sinc(4.0 * z_um * s2 / lam_um) ** 2      # np.sinc(x) = sin(pi x)/(pi x)
assert np.allclose(r[:, 0], z_um, rtol=0, atol=1e-12)
assert np.all((0 <= r[:, 1]) & (r[:, 1] <= 1.0 + 1e-12))
assert np.allclose(r[:, 1], closed, rtol=0, atol=1e-12)
print(r.shape, float(r[400, 1]))
```

## 半値全幅は λ/NA² に比例(深さの分解能) / The FWHM scales as lambda/NA^2 (depth resolution)

やりたいこと: 応答の半値全幅を数えて、sinc² の半値(x = 1.3916)から解いた幅と比べ、NA を 0.1 → 0.2 にすると約 1/4 になることを確かめる。
Task: Count the FWHM of the response, compare it with the width solved from the half maximum of sinc^2 (x = 1.3916), and check that NA 0.1 → 0.2 shrinks it by about 1/4.

```python
import math
import numpy as np
from scipy.optimize import brentq
import chromconf

lam_um = 0.5
x_half = brentq(lambda x: (math.sin(x) / x) ** 2 - 0.5, 0.5, 2.5)   # sinc^2 の半値 / half max of sinc^2
widths = {}
for na in (0.1, 0.2):
    r = chromconf.confocal_axial_response(-200.0, 200.0, 40001, lam_um * 1e3, na)
    above = r[r[:, 1] >= 0.5, 0]
    widths[na] = above.max() - above.min()
    s2 = (1.0 - math.sqrt(1.0 - na * na)) / 2.0
    fwhm_closed = 2.0 * (2.0 * x_half) * lam_um / (8.0 * math.pi * s2)   # u/2 = x_half
    assert abs(widths[na] - fwhm_closed) < 0.02                         # 格子 0.01 um / 0.01 um grid
print({k: round(float(v), 2) for k, v in widths.items()})               # 44.18 and 10.96 um
assert abs(widths[0.2] / widths[0.1] - 0.25) < 0.01
```

## 関連 / Related

- [chromatic_confocal_probe](chromatic_confocal_probe.md)
- [chromatic_confocal_readout](chromatic_confocal_readout.md)
