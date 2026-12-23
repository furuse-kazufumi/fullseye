# abcd_trace — 近軸の光線を ABCD 行列で追う / Trace a paraxial ray through an ABCD matrix

op: `optics.abcd_trace` · 例 2 本 / 2 examples

入力と出力の角度はミリラジアン。返り値は出口の高さ `height_mm`・角度 `angle_mrad`・行列式 `determinant`・結像の面か `imaging`。

## 平行光は焦点で光軸を横切る / A ray parallel to the axis crosses it at the focus

やりたいこと: 平行光は焦点で光軸を横切る。`abcd_trace` を使う走る例(コピーしてそのまま動く)。
Task: A ray parallel to the axis crosses it at the focus with `abcd_trace` (runnable as is).

```python
import optics as O

f = 40.0
M = O.abcd_matrix([("lens", f), ("free", f)])
r = O.abcd_trace(M, height_mm=3.0, angle_mrad=0.0)
# 真値: 高さ 3 mm の平行光は、レンズで -y/f 曲がり、f 先で高さ 0
assert abs(r["height_mm"]) < 1e-12
assert abs(r["angle_mrad"] - 1000.0 * (-3.0 / f)) < 1e-9
```

## 結像の面と倍率 / Image plane and magnification

やりたいこと: 結像の面と倍率。`abcd_trace` を使う走る例(コピーしてそのまま動く)。
Task: Image plane and magnification with `abcd_trace` (runnable as is).

```python
import optics as O

f, a = 50.0, 150.0
b = 1.0 / (1.0 / f - 1.0 / a)                       # 真値: レンズの式で像の距離
M = O.abcd_matrix([("free", a), ("lens", f), ("free", b)])
r = O.abcd_trace(M, height_mm=2.0, angle_mrad=5.0)
assert r["imaging"]                                  # 出口の高さが入口の角度に依らない
assert abs(r["height_mm"] - 2.0 * (-b / a)) < 1e-9   # 倍率 -b/a
```

## 関連 / Related

- [abcd_matrix](abcd_matrix.md)
- [gaussian_beam](gaussian_beam.md)
