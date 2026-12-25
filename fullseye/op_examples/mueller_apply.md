# mueller_apply — ミュラー行列をストークスベクトルに掛ける / Push a Stokes vector through a Mueller matrix

op: `optics.mueller_apply` · 例 2 本 / 2 examples

`mueller` は `(4, 4)`(`mueller_element` で作る)、`stokes` は `[S0, S1, S2, S3]`。偏光度が 1 を超える入力は断る。画素ごとの行列 `(H, W, 4, 4)` も通せる。

## 自然光は偏光子で半分になる / Unpolarized light loses half at a polarizer

やりたいこと: 自然光は偏光子で半分になる。`mueller_apply` を使う走る例(コピーしてそのまま動く)。
Task: Unpolarized light loses half at a polarizer with `mueller_apply` (runnable as is).

```python
import numpy as np
import optics as O

out = O.mueller_apply(O.mueller_element("polarizer", 0.0), np.array([1.0, 0.0, 0.0, 0.0]))
assert np.allclose(out, [0.5, 0.5, 0.0, 0.0], rtol=0, atol=1e-12)   # 真値: 強度 1/2、横の直線偏光
```

## ストークスでもマリュスの法則 / Malus's law in the Stokes picture

やりたいこと: ストークスでもマリュスの法則。`mueller_apply` を使う走る例(コピーしてそのまま動く)。
Task: Malus's law in the Stokes picture with `mueller_apply` (runnable as is).

```python
import math
import numpy as np
import optics as O

for theta in (0.0, 20.0, 60.0, 90.0):
    out = O.mueller_apply(O.mueller_element("polarizer", theta), np.array([1.0, 1.0, 0.0, 0.0]))
    # 真値: 横の直線偏光(強度 1)が θ の偏光子を通ると cos² θ
    assert abs(out[0] - math.cos(math.radians(theta)) ** 2) < 1e-12, theta
```

## 関連 / Related

- [stokes_analyze](stokes_analyze.md)
- [stokes_from_jones](stokes_from_jones.md)
