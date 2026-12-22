# abcd_matrix — 近軸の光学系を 1 枚の ABCD 行列にまとめる / Compose a paraxial system into one ABCD matrix

op: `optics.abcd_matrix` · 例 4 本 / 4 examples

要素は**光が出会う順**に並べる: `("free", d_mm)` 自由空間、`("lens", f_mm)` 薄レンズ(負は凹)、`("mirror", r_mm)` 曲面鏡、`("interface", n1, n2)` 平らな屈折面、`("curved", n1, n2, r_mm)` 曲がった屈折面。行列は光線の状態 `[y_mm, theta_rad]` に掛かる。
List the elements **in the order light meets them**: `("free", d_mm)`, `("lens", f_mm)` (negative = diverging), `("mirror", r_mm)`, `("interface", n1, n2)`, `("curved", n1, n2, r_mm)`. The matrix acts on the ray state `[y_mm, theta_rad]`.

## 2 枚の薄レンズの合成焦点距離 / Combined focal length of two thin lenses

やりたいこと: f1 = 100 mm と f2 = 50 mm の薄レンズを 30 mm 離して置いた系の合成焦点距離を出し、教科書の式 1/f = 1/f1 + 1/f2 − d/(f1 f2) で検算する。
Task: Combined focal length of thin lenses f1 = 100 mm and f2 = 50 mm, 30 mm apart, checked against 1/f = 1/f1 + 1/f2 - d/(f1 f2).

```python
import optics

f1, f2, d = 100.0, 50.0, 30.0
M = optics.abcd_matrix([("lens", f1), ("free", d), ("lens", f2)])
f_sys = -1.0 / M[1, 0]                        # C = -1/f
print(round(f_sys, 4))                        # 41.6667 mm

f_textbook = 1.0 / (1.0 / f1 + 1.0 / f2 - d / (f1 * f2))   # 真値 / ground truth
assert abs(f_sys - f_textbook) < 1e-9
assert abs(M[0, 0] * M[1, 1] - M[0, 1] * M[1, 0] - 1.0) < 1e-12   # 同じ媒質の入出力なら det = 1
```

## レンズの前後に焦点距離ずつ:フーリエ変換の配置 / Lens between two focal-length gaps: the Fourier-transform layout

やりたいこと: f の距離・レンズ・f の距離の系は [[0, f], [−1/f, 0]](入射の角度が出射の高さになる)になることを確かめる。
Task: Free space f, lens f, free space f gives [[0, f], [-1/f, 0]] (input angle becomes output height).

```python
import numpy as np
import optics

f = 75.0
M = optics.abcd_matrix([("free", f), ("lens", f), ("free", f)])
print(np.round(M, 6))
assert M.shape == (2, 2)
assert np.allclose(M, [[0.0, f], [-1.0 / f, 0.0]], rtol=0, atol=1e-12)   # 真値 / ground truth (closed form)
```

## 焦点距離の異なるリレーで行列の順序を検算 / Check matrix order in an unequal-focal-length relay

焦点距離 f₁ = 40 mm と f₂ = 60 mm のフーリエ変換を光が出会う順に並べる。各半系の閉形式 [[0, fᵢ], [−1/fᵢ, 0]] を後半 × 前半の順に掛けると、像の倍率は −f₂/f₁、角度の倍率は −f₁/f₂ になる。
Put Fourier sections of focal lengths f₁ = 40 mm and f₂ = 60 mm in the order light meets them. Multiplying their closed-form matrices [[0, fᵢ], [−1/fᵢ, 0]] with the second section on the left gives image magnification −f₂/f₁ and angular magnification −f₁/f₂.

```python
import numpy as np
import optics

f1, f2 = 40.0, 60.0
first = [("free", f1), ("lens", f1), ("free", f1)]
second = [("free", f2), ("lens", f2), ("free", f2)]
relay = optics.abcd_matrix(first + second)
assert relay.shape == (2, 2)
assert np.allclose(relay, np.diag([-f2 / f1, -f1 / f2]), rtol=0, atol=1e-12)
```

## ガウスビームを薄レンズで集光(q パラメータの ABCD 則) / Focus a Gaussian beam with a thin lens (ABCD law for q)

やりたいこと: くびれ(半径 w0)をレンズの位置に置いたビームを焦点距離 f で絞ったとき、新しいくびれの位置と半径を ABCD 則 q' = (Aq + B)/(Cq + D) で出し、閉形式 z' = f/(1 + (f/z_R)²)、w0' = w0/√(1 + (z_R/f)²) と比べる。z_R は `gaussian_beam` から取る。
Task: A beam with its waist w0 at a thin lens of focal length f: find the new waist position and radius with the ABCD law q' = (Aq + B)/(Cq + D) and compare with the closed form z' = f/(1 + (f/z_R)^2), w0' = w0/sqrt(1 + (z_R/f)^2). z_R comes from `gaussian_beam`.

```python
import math
import optics

w0_um, lam_um, f_mm = 500.0, 1.064, 100.0
zr_mm = optics.gaussian_beam(w0_um, lam_um, 0.0)["rayleigh_mm"]
q_in = 1j * zr_mm                                   # くびれでは q = i z_R / q = i z_R at the waist

# レンズの後ろを 0.01 mm 刻みで進み、q の実部が 0 になる所(新しいくびれ)を探す
# step behind the lens and find where Re(q) crosses zero (the new waist)
best = None
for i in range(1, 20000):
    z = i * 0.01
    A, B, C, D = optics.abcd_matrix([("lens", f_mm), ("free", z)]).ravel()
    q = (A * q_in + B) / (C * q_in + D)
    if best is None or abs(q.real) < abs(best[1].real):
        best = (z, q)
z_waist, q_waist = best
w_new_um = math.sqrt(q_waist.imag * lam_um * 1e-3 / math.pi) * 1e3   # Im(q) = z_R' = pi w0'^2 / lambda

z_closed = f_mm / (1.0 + (f_mm / zr_mm) ** 2)
w_closed = w0_um / math.sqrt(1.0 + (zr_mm / f_mm) ** 2)
print(round(z_waist, 2), round(w_new_um, 2))        # 98.2 mm, 67.12 um
assert abs(z_waist - z_closed) < 0.01              # 刻み 0.01 mm の内 / within the 0.01 mm step
assert abs(w_new_um - w_closed) / w_closed < 1e-6
```

## 関連 / Related

- [abcd_trace](abcd_trace.md)
- [gaussian_beam](gaussian_beam.md)
- [lens_system](lens_system.md)
