# brewster_angle_deg — ブリュースター角 / Brewster angle

op: `glassmirror.brewster_angle_deg` · 例 2 本 / 2 examples

`atan(n2/n1)` [deg]。この入射角で p 偏光の反射が 0 になる。ガラスや水面の映り込みを偏光板で消すときのカメラの角度。
`atan(n2/n1)` in degrees: the angle of incidence at which p-polarised reflection vanishes — the camera angle at which a polariser removes glare from glass or water.

## 空気からガラス(n = 1.5) / Air to glass (n = 1.5)

やりたいこと: 空気 → ガラスのブリュースター角を求め、その角度で p 偏光の反射率が 0 になることを別の op(`fresnel_dielectric`)で確かめる。
Task: Compute the air-to-glass Brewster angle and check, with another op (`fresnel_dielectric`), that p-polarised reflectance is zero there.

```python
import math
import glassmirror as GM

theta_b = GM.brewster_angle_deg(n1=1.0, n2=1.5)
rp = float(GM.fresnel_dielectric(math.cos(math.radians(theta_b)), 1.0, 1.5, "p"))
rs = float(GM.fresnel_dielectric(math.cos(math.radians(theta_b)), 1.0, 1.5, "s"))
print(round(theta_b, 4), rp, round(rs, 4))           # 56.3099 deg, ~0, 0.1479
# 真値: tan θB = n2/n1 = 1.5 → 56.3099°、そこで Rp = 0 / Ground truth
assert abs(theta_b - math.degrees(math.atan(1.5 / 1.0))) < 1e-12
assert rp < 1e-15 and rs > 0.1
```

## ガラスの中から空気へ(内側のブリュースター角) / Glass to air (internal Brewster angle)

やりたいこと: 内側(ガラス → 空気)のブリュースター角が 33.69° で、外側の角と足して 90° になること、そのとき屈折光と反射光が直交すること(Snell の法則)を確かめる。
Task: Check the internal (glass-to-air) Brewster angle is 33.69°, that it and the external one add up to 90°, and that the refracted and reflected rays are then perpendicular (Snell's law).

```python
import math
import glassmirror as GM

inner = GM.brewster_angle_deg(n1=1.5, n2=1.0)
outer = GM.brewster_angle_deg(n1=1.0, n2=1.5)
refr = math.degrees(math.asin(1.5 * math.sin(math.radians(inner))))   # Snell: 1.5 sin θi = 1.0 sin θt
print(round(inner, 4), round(outer + inner, 12), round(inner + refr, 12))
# 真値: atan(1/1.5) = 33.6901°、θB + θB' = 90°、θi + θt = 90° / Ground truth
assert abs(inner - math.degrees(math.atan(1 / 1.5))) < 1e-12
assert abs(outer + inner - 90.0) < 1e-12 and abs(inner + refr - 90.0) < 1e-9
```

## 関連 / Related

- [fresnel_dielectric](fresnel_dielectric.md)
