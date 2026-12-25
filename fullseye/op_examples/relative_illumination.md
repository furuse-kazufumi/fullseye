# relative_illumination — 周辺光量の落ち(cos⁴ 則) / Natural vignetting (cosine-fourth law)

op: `optics.relative_illumination` · 例 2 本 / 2 examples

返り値は `(samples, 2)` の配列で、列 0 が画角(度)、列 1 が中心を 1 とした照度。`exponent` はレンズの種類に合わせる(理想の対称なレンズは 4)。

## 画角 45° で中心の 1/4 / A quarter of the centre at 45 degrees

やりたいこと: 画角 45° で中心の 1/4。`relative_illumination` を使う走る例(コピーしてそのまま動く)。
Task: A quarter of the centre at 45 degrees with `relative_illumination` (runnable as is).

```python
import math
import optics as O

c = O.relative_illumination(half_angle_deg=45.0, samples=91)
angle, rel = c[:, 0], c[:, 1]
# 真値: E(θ)/E(0) = cos^4 θ。45° で 1/4、30° で 9/16
assert abs(rel[0] - 1.0) < 1e-12 and abs(rel[-1] - 0.25) < 1e-12
i30 = int(round(30.0 / 45.0 * 90))
assert abs(angle[i30] - 30.0) < 1e-9 and abs(rel[i30] - math.cos(math.radians(30.0)) ** 4) < 1e-12
```

## 落ちの緩いレンズ(cos³) / A lens with a gentler fall-off (cosine-cubed)

やりたいこと: 落ちの緩いレンズ(cos³)。`relative_illumination` を使う走る例(コピーしてそのまま動く)。
Task: A lens with a gentler fall-off (cosine-cubed) with `relative_illumination` (runnable as is).

```python
import math
import numpy as np
import optics as O

c = O.relative_illumination(half_angle_deg=40.0, samples=41, exponent=3.0)
# 真値: どの画角でも cos^3 θ。同じ画角の cos^4 より明るい
assert np.allclose(c[:, 1], np.cos(np.radians(c[:, 0])) ** 3, rtol=0, atol=1e-12)
assert c[-1, 1] > math.cos(math.radians(40.0)) ** 4
```

## 関連 / Related

- [depth_of_field](depth_of_field.md)
- [mtf_diffraction](mtf_diffraction.md)
