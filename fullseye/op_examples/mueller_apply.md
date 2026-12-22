# mueller_apply — Stokes ベクトルを Mueller 行列に通す / Push a Stokes vector through a Mueller matrix

op: `optics.mueller_apply` · 例 3 本 / 3 examples

`S' = M @ S`。入力の Stokes ベクトルは物理的に有り得るか(`S0 ≥ 0`、偏光度 ≤ 1)を確かめ、有り得ない入力は `ValueError` で断る。`(..., 4, 4)` と `(..., 4)` を渡すと画素ごとに計算する。
`S' = M @ S`. The input Stokes vector is checked for realisability (`S0 ≥ 0`, degree of polarisation ≤ 1) and an impossible one is refused with `ValueError`. Pass `(..., 4, 4)` and `(..., 4)` to compute per pixel.

## 1/2 波長板で偏光の向きを回す / Rotate the polarisation with a half-wave plate

やりたいこと: 水平の直線偏光 `[1, 1, 0, 0]` を 22.5° の 1/2 波長板に通すと 45° の直線偏光 `[1, 0, 1, 0]` になることを確かめる。
Task: Check that horizontal light `[1, 1, 0, 0]` through a half-wave plate at 22.5° becomes 45° linear light `[1, 0, 1, 0]`.

```python
import numpy as np
import optics as O

out = O.mueller_apply(O.mueller_element("half_wave", 22.5), [1.0, 1.0, 0.0, 0.0])
print(np.round(out, 12))
# 真値: λ/2 板は直線偏光の向きを 2θ = 45° 回す / Ground truth: a λ/2 plate rotates linear light by 2θ
assert np.abs(out - np.array([1.0, 0.0, 1.0, 0.0])).max() < 1e-15
```

## 光だけが場所で変わる(偏光の向きの場) / Only the light varies over the image

やりたいこと: 画素ごとに向きの違う直線偏光 `(H, W, 4)` を 0° の偏光板 1 枚に通し、明るさが ½(1 + cos 2φ) = cos²φ になることを確かめる。
Task: Pass an `(H, W, 4)` field of linear states with varying azimuth φ through one 0° polariser and check the brightness is ½(1 + cos 2φ) = cos²φ.

```python
import numpy as np
import optics as O

phi = np.radians(np.linspace(0.0, 180.0, 12).reshape(3, 4))       # 偏光の向きの場 / azimuth field
stokes = np.stack([np.ones_like(phi), np.cos(2 * phi), np.sin(2 * phi), np.zeros_like(phi)], axis=-1)
out = O.mueller_apply(O.mueller_element("polarizer", 0.0), stokes)
print(out.shape, np.round(out[..., 0], 4))
# 真値: マリュスの法則 / Ground truth: Malus's law
assert out.shape == (3, 4, 4)
assert np.abs(out[..., 0] - np.cos(phi) ** 2).max() < 1e-15
```

## 偏光度が 1 を超える入力は断る / An input with degree of polarisation above 1 is refused

やりたいこと: 有り得ない Stokes ベクトル `[1, 2, 0, 0]` が断られることと、境界の完全偏光 `[1, 1, 0, 0]` は通ることを確かめる。
Task: Check that the impossible Stokes vector `[1, 2, 0, 0]` is refused while the boundary case `[1, 1, 0, 0]` (fully polarised) is accepted.

```python
import numpy as np
import optics as O

M = O.mueller_element("polarizer", 0.0)
try:
    O.mueller_apply(M, [1.0, 2.0, 0.0, 0.0])
    refused = False
except ValueError as e:
    refused = "not physically realisable" in str(e)
    print(e)
ok = O.mueller_apply(M, [1.0, 1.0, 0.0, 0.0])
# 真値: 偏光度 2 は有り得ない(断る)、水平偏光は 0° の偏光板をそのまま通る(強度 1)
# Ground truth: DoP 2 is impossible (refused); horizontal light passes a 0° polariser unchanged
assert refused
assert np.abs(ok - np.array([1.0, 1.0, 0.0, 0.0])).max() < 1e-15
```

## 関連 / Related

- [mueller_element](mueller_element.md)
- [stokes_analyze](stokes_analyze.md)
