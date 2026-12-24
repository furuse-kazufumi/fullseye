# abcd_trace — 1 本の近軸光線を ABCD 行列に通す / Trace one paraxial ray through an ABCD matrix

op: `optics.abcd_trace` · 例 3 本 / 3 examples

光線の高さは mm、角度は **mrad**(行列の中ではラジアン)。返り値は出射の `height_mm`・`angle_mrad`・行列の `determinant`(= n_in/n_out)・`imaging`(B = 0 なら結像の面)。
Height in mm, angle in **mrad** (radians inside the matrix). Returns the outgoing `height_mm`, `angle_mrad`, the `determinant` (= n_in/n_out) and `imaging` (B = 0: a conjugate plane).

## 平行光は焦点で軸を横切る / A parallel ray crosses the axis at the focus

やりたいこと: 光軸に平行な高さ 2 mm の光線を f = 50 mm の薄レンズに入れ、焦点距離だけ進んだ所で高さが 0、角度が −y/f になることを確かめる。
Task: A ray parallel to the axis at 2 mm height through an f = 50 mm thin lens reaches height 0 one focal length behind it, with angle -y/f.

```python
import optics

f, y = 50.0, 2.0
M = optics.abcd_matrix([("lens", f), ("free", f)])
r = optics.abcd_trace(M, height_mm=y, angle_mrad=0.0)
print(r)
assert abs(r["height_mm"]) < 1e-12                   # 焦点で軸の上 / on the axis at the focus
assert abs(r["angle_mrad"] - (-y / f * 1e3)) < 1e-9  # 薄レンズは -y/f 曲げる / a thin lens bends by -y/f
assert abs(r["determinant"] - 1.0) < 1e-12
```

## 2f–2f の結像: 角度に依らず同じ像の点へ / 2f-2f imaging: every angle lands on the same image point

やりたいこと: 物体を 2f に置くと像は 2f 先に倍率 −1 でできる。物体の 1 点から出た角度の違う光線が、全部同じ高さ −y に集まる(B = 0、`imaging` が True)ことを確かめる。
Task: Object at 2f images at 2f with magnification -1; rays from one object point at different angles all land at height -y (B = 0, `imaging` True).

```python
import optics

f, y = 60.0, 1.5
M = optics.abcd_matrix([("free", 2 * f), ("lens", f), ("free", 2 * f)])
heights = [optics.abcd_trace(M, y, a)["height_mm"] for a in (-20.0, -5.0, 0.0, 7.0, 20.0)]
print([round(h, 12) for h in heights])
assert optics.abcd_trace(M, y, 0.0)["imaging"] is True
assert max(abs(h - (-y)) for h in heights) < 1e-9     # 真値: 倍率 -1 / ground truth: magnification -1
```

## 平らな屈折面: スネルの近軸形と det = n1/n2 / A flat refracting surface: paraxial Snell and det = n1/n2

やりたいこと: 空気からガラス(n = 1.5)に入る平らな面で、角度が n1/n2 倍(近軸のスネルの法則)、行列式が n1/n2 になることを確かめる。
Task: Air to glass (n = 1.5) through a flat surface: the angle scales by n1/n2 (paraxial Snell) and the determinant is n1/n2.

```python
import math
import optics

n1, n2, a_mrad = 1.0, 1.5, 10.0
r = optics.abcd_trace(optics.abcd_matrix([("interface", n1, n2)]), height_mm=3.0, angle_mrad=a_mrad)
snell = math.asin(n1 / n2 * math.sin(a_mrad * 1e-3)) * 1e3     # 厳密なスネル / exact Snell (mrad)
print(round(r["angle_mrad"], 6), round(snell, 6))
assert abs(r["angle_mrad"] - a_mrad * n1 / n2) < 1e-12           # 近軸の真値 / paraxial truth
assert abs(r["angle_mrad"] - snell) < 1e-4                       # 10 mrad では厳密値とも 1e-4 mrad 以内
assert abs(r["determinant"] - n1 / n2) < 1e-12 and r["height_mm"] == 3.0
```

## 関連 / Related

- [abcd_matrix](abcd_matrix.md)
- [gaussian_beam](gaussian_beam.md)
