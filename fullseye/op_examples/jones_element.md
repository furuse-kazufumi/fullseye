# jones_element — 偏光素子のジョーンズ行列 / Jones matrix of a polarization element

op: `optics.jones_element` · 例 2 本 / 2 examples

`kind` は `"polarizer"`・`"retarder"`・`"quarter_wave"`・`"half_wave"`・`"rotator"`。角度は x 軸から。返り値は `[Ex, Ey]` に掛ける 2×2 の複素行列。

## 偏光子を通る強度(マリュスの法則) / Intensity through a polarizer (Malus's law)

やりたいこと: 偏光子を通る強度(マリュスの法則)。`jones_element` を使う走る例(コピーしてそのまま動く)。
Task: Intensity through a polarizer (Malus's law) with `jones_element` (runnable as is).

```python
import math
import numpy as np
import optics as O

J = O.jones_element("polarizer", angle_deg=30.0)
out = O.jones_apply(J, np.array([1.0, 0.0], complex))   # x 方向の直線偏光、強度 1
I = float(np.sum(np.abs(out) ** 2))
assert abs(I - math.cos(math.radians(30.0)) ** 2) < 1e-12  # 真値: cos² 30° = 0.75
```

## 半波長板を 22.5° に置くと偏光が 45° 回る / A half-wave plate at 22.5 degrees turns the polarization by 45

やりたいこと: 半波長板を 22.5° に置くと偏光が 45° 回る。`jones_element` を使う走る例(コピーしてそのまま動く)。
Task: A half-wave plate at 22.5 degrees turns the polarization by 45 with `jones_element` (runnable as is).

```python
import numpy as np
import optics as O

out = O.jones_apply(O.jones_element("half_wave", angle_deg=22.5), np.array([1.0, 0.0], complex))
# 真値: 半波長板は偏光の向きを 2 × 22.5° = 45° 回す。x と y の強度が半分ずつ、位相がそろう
assert np.allclose(np.abs(out) ** 2, [0.5, 0.5], rtol=0, atol=1e-12)
assert abs(np.angle(out[1] / out[0])) < 1e-12
```

## 関連 / Related

- [jones_apply](jones_apply.md)
- [stokes_from_jones](stokes_from_jones.md)
