# fresnel_dielectric — 誘電体界面の Fresnel 反射率 / Fresnel reflectance of a dielectric interface

op: `glassmirror.fresnel_dielectric` · 例 3 本 / 3 examples

`cos_i` は入射角の cos(スカラか配列)。`polarization` は `"unpolarized"`(s と p の平均)・`"s"`・`"p"`。臨界角を超えると厳密に 1.0(全反射)。吸収の無い界面なので透過率は 1 − R。
`cos_i` is the cosine of the angle of incidence (scalar or array); `polarization` is `"unpolarized"` (mean of s and p), `"s"` or `"p"`. Past the critical angle the result is exactly 1.0 (total internal reflection). The interface is lossless, so transmittance is 1 − R.

## 垂直入射で 4 % / 4 % at normal incidence

やりたいこと: 空気 → ガラス(n = 1.5)の垂直入射の反射率が ((n1 − n2)/(n1 + n2))² = 0.04 になることを確かめる。
Task: Check that air-to-glass (n = 1.5) reflectance at normal incidence is ((n1 − n2)/(n1 + n2))² = 0.04.

```python
import glassmirror as GM

r = float(GM.fresnel_dielectric(1.0, n1=1.0, n2=1.5))
print(r)                                             # 0.04
# 真値(教科書) / Ground truth (textbook)
assert abs(r - ((1.0 - 1.5) / (1.0 + 1.5)) ** 2) < 1e-15
```

## 45° 入射の s・p 偏光 / s and p at 45° incidence

やりたいこと: 45° 入射の s・p の反射率を、Snell の法則と Fresnel の式の正弦・正接の形から手で計算した値と比べる。
Task: Compare s and p reflectance at 45° with values computed by hand from Snell's law and the sine/tangent forms of the Fresnel equations.

```python
import math
import glassmirror as GM

ti = math.radians(45.0)
tt = math.asin(math.sin(ti) / 1.5)                    # Snell の法則 / Snell's law
rs_ref = (math.sin(ti - tt) / math.sin(ti + tt)) ** 2
rp_ref = (math.tan(ti - tt) / math.tan(ti + tt)) ** 2
rs = float(GM.fresnel_dielectric(math.cos(ti), 1.0, 1.5, "s"))
rp = float(GM.fresnel_dielectric(math.cos(ti), 1.0, 1.5, "p"))
ru = float(GM.fresnel_dielectric(math.cos(ti), 1.0, 1.5))
print(round(rs, 6), round(rp, 6), round(ru, 6))      # 0.092013 0.008466 0.05024
# 真値: Fresnel の式(正弦・正接の形)、無偏光は平均 / Ground truth: Fresnel equations; unpolarised = mean
assert abs(rs - rs_ref) < 1e-14 and abs(rp - rp_ref) < 1e-14
assert abs(ru - (rs_ref + rp_ref) / 2) < 1e-14
```

## ガラスの中からの全反射 / Total internal reflection from inside the glass

やりたいこと: ガラス(n = 1.5)→ 空気で、臨界角 asin(1/1.5) = 41.81° より浅い入射は一部が抜け、深い入射は全部(1.0)反射することを確かめる。
Task: For glass (n = 1.5) to air, check that light below the critical angle asin(1/1.5) = 41.81° partly escapes while light beyond it is reflected completely (1.0).

```python
import math
import numpy as np
import glassmirror as GM

crit = math.degrees(math.asin(1.0 / 1.5))               # 臨界角 41.81° / critical angle
angles = np.array([0.0, 20.0, 40.0, 41.0, 42.0, 50.0, 70.0])
r = GM.fresnel_dielectric(np.cos(np.radians(angles)), n1=1.5, n2=1.0)
print(round(crit, 3), np.round(r, 4))
# 真値: 臨界角の先は全反射 R = 1、手前は R < 1 / Ground truth: R = 1 beyond the critical angle, < 1 before it
assert np.all(r[angles > crit] == 1.0) and np.all(r[angles < crit] < 1.0)
assert int(np.sum(angles > crit)) == 3
```

## 関連 / Related

- [brewster_angle_deg](brewster_angle_deg.md)
