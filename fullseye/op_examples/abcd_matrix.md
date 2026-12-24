# abcd_matrix — 近軸の光学系を ABCD 行列にまとめる / Compose a paraxial system into an ABCD matrix

op: `optics.abcd_matrix` · 例 2 本 / 2 examples

要素は光が通る順に `("free", 距離)`・`("lens", 焦点距離)`・`("mirror", 半径)`・`("interface", n1, n2)`・`("curved", n1, n2, 半径)`。返り値は `[高さ mm, 角度 rad]` に掛ける 2×2 の行列。

## 2 枚の薄レンズの合成焦点距離 / Combined focal length of two thin lenses

やりたいこと: 2 枚の薄レンズの合成焦点距離。`abcd_matrix` を使う走る例(コピーしてそのまま動く)。
Task: Combined focal length of two thin lenses with `abcd_matrix` (runnable as is).

```python
import optics as O

f1, f2, d = 100.0, -50.0, 60.0
M = O.abcd_matrix([("lens", f1), ("free", d), ("lens", f2)])
# 真値: 1/f = 1/f1 + 1/f2 - d/(f1 f2)。行列の C は -1/f
f = 1.0 / (1.0 / f1 + 1.0 / f2 - d / (f1 * f2))
print(round(-1.0 / M[1, 0], 3))                     # 500.0 mm(望遠の組)
assert abs(-1.0 / M[1, 0] - f) < 1e-9
assert abs(M[0, 0] * M[1, 1] - M[0, 1] * M[1, 0] - 1.0) < 1e-12    # 同じ媒質の中なので det = 1
```

## f・レンズ・f(2f 系)はフーリエ変換の行列 / An f-lens-f (2f) arrangement is the Fourier-transform matrix

やりたいこと: f・レンズ・f(2f 系)はフーリエ変換の行列。`abcd_matrix` を使う走る例(コピーしてそのまま動く)。
Task: An f-lens-f (2f) arrangement is the Fourier-transform matrix with `abcd_matrix` (runnable as is).

```python
import numpy as np
import optics as O

f = 75.0
M = O.abcd_matrix([("free", f), ("lens", f), ("free", f)])
# 真値: f の空間・レンズ・f の空間で [[0, f], [-1/f, 0]]
assert np.allclose(M, [[0.0, f], [-1.0 / f, 0.0]], rtol=0, atol=1e-12)
```

## 関連 / Related

- [abcd_trace](abcd_trace.md)
- [thin_lens](thin_lens.md)
