# jones_apply — ジョーンズ行列を偏光の状態に掛ける / Apply a Jones matrix to a polarization state

op: `optics.jones_apply` · 例 2 本 / 2 examples

`state` はジョーンズベクトル `[Ex, Ey]`(複素数)。素子を何枚も通す時は、光が通る順に掛ける。

## 直交した偏光子は光を通さない / Crossed polarizers block the light

やりたいこと: 直交した偏光子は光を通さない。`jones_apply` を使う走る例(コピーしてそのまま動く)。
Task: Crossed polarizers block the light with `jones_apply` (runnable as is).

```python
import numpy as np
import optics as O

s = np.array([1.0, 0.0], complex)
s = O.jones_apply(O.jones_element("polarizer", 0.0), s)
s = O.jones_apply(O.jones_element("polarizer", 90.0), s)
assert float(np.sum(np.abs(s) ** 2)) < 1e-30          # 真値: 0
```

## 間に 45° の偏光子を入れると 1/4 通る / A 45-degree polarizer in between lets a quarter through

やりたいこと: 間に 45° の偏光子を入れると 1/4 通る。`jones_apply` を使う走る例(コピーしてそのまま動く)。
Task: A 45-degree polarizer in between lets a quarter through with `jones_apply` (runnable as is).

```python
import numpy as np
import optics as O

s = np.array([1.0, 0.0], complex)
for angle in (0.0, 45.0, 90.0):
    s = O.jones_apply(O.jones_element("polarizer", angle), s)
# 真値: マリュスの法則を 2 回、cos² 45° × cos² 45° = 1/4
assert abs(float(np.sum(np.abs(s) ** 2)) - 0.25) < 1e-12
```

## 関連 / Related

- [jones_element](jones_element.md)
- [stokes_from_jones](stokes_from_jones.md)
