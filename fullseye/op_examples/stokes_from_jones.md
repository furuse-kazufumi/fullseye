# stokes_from_jones — Jones ベクトルから Stokes ベクトルへ / Jones vector to Stokes vector

op: `optics.stokes_from_jones` · 例 2 本 / 2 examples

`S0 = |Ex|² + |Ey|²`、`S1 = |Ex|² − |Ey|²`、`S2 = 2 Re(Ex Ey*)`、`S3 = 2 Im(Ex Ey*)`。この規約では `[1, −i]/√2` が `S3 = +1`(`stokes_analyze` は "right" と呼ぶ)。教科書や他のライブラリで S3 の符号が逆のものがあるので注意。
`S0 = |Ex|² + |Ey|²`, `S1 = |Ex|² − |Ey|²`, `S2 = 2 Re(Ex Ey*)`, `S3 = 2 Im(Ex Ey*)`. In this convention `[1, −i]/√2` gives `S3 = +1` (`stokes_analyze` calls it "right"); some textbooks and libraries use the opposite sign of S3.

## 基本の 4 つの偏光状態 / The four basic polarisation states

やりたいこと: 水平・垂直・45°・円偏光の Jones ベクトルを Stokes ベクトルに直し、教科書の値と比べる。
Task: Convert horizontal, vertical, 45° and circular Jones vectors to Stokes vectors and compare with the textbook values.

```python
import numpy as np
import optics as O

r2 = np.sqrt(0.5)
cases = {
    "H": ([1.0, 0.0], [1, 1, 0, 0]),
    "V": ([0.0, 1.0], [1, -1, 0, 0]),
    "D45": ([r2, r2], [1, 0, 1, 0]),
    "circ": ([r2, -1j * r2], [1, 0, 0, 1]),   # この規約で S3 = +1 / S3 = +1 in this convention
}
for name, (jones, want) in cases.items():
    s = O.stokes_from_jones(jones)
    print(name, np.round(s, 12))
    # 真値: 教科書の Stokes ベクトル / Ground truth: textbook Stokes vectors
    assert np.abs(s - np.array(want, float)).max() < 1e-15, name
```

## Jones の光は必ず完全偏光 / Jones light is always fully polarised

やりたいこと: 乱数で作った楕円偏光でも S0² = S1² + S2² + S3²(偏光度 1)になり、S0 が強度 |Ex|² + |Ey|² と一致することを確かめる。
Task: For random elliptical states, check S0² = S1² + S2² + S3² (degree of polarisation 1) and that S0 equals the intensity |Ex|² + |Ey|².

```python
import numpy as np
import optics as O

rng = np.random.default_rng(7)
states = rng.normal(size=(50, 2)) + 1j * rng.normal(size=(50, 2))
for v in states:
    s = O.stokes_from_jones(v)
    # 真値: 完全偏光の恒等式、S0 = 強度 / Ground truth: fully polarised identity; S0 = intensity
    assert abs(s[0] ** 2 - (s[1] ** 2 + s[2] ** 2 + s[3] ** 2)) < 1e-12 * s[0] ** 2
    assert abs(s[0] - float(np.sum(np.abs(v) ** 2))) < 1e-12 * s[0]
print("checked", len(states), "states")
assert len(states) == 50
```

## 関連 / Related

- [jones_apply](jones_apply.md)
- [stokes_analyze](stokes_analyze.md)
