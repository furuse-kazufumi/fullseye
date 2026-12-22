# render_lambertian — 法線とアルベドからランバート面の画像を作る / Render a Lambertian image from normals and albedo

op: `photometric.render_lambertian` · 例 2 本 / 2 examples

`I = albedo × (max(n·L, 0) + ambient)`。`normals` は `(H, W, 3)` の単位法線(正規化はしない)、`light` は光源の向き(内部で単位長にするので長さは効かない)。光が裏から当たる画素は 0(付着影)。鏡面・相互反射・投影影は含まない。
`I = albedo × (max(n·L, 0) + ambient)`. `normals` is `(H, W, 3)` unit normals (not renormalised); `light` is a direction (normalised inside, so its length has no effect). Pixels lit from behind are 0 (attached shadow). No specular, interreflection or cast shadow.

## 光の入射角とランバートの cos 則 / Lambert's cosine law versus the angle of incidence

やりたいこと: 平らな面(法線 +z)に、天頂角 0〜80° から光を当て、明るさが albedo·cosθ になることを確かめる。
Task: Light a flat surface (normal +z) from zenith angles 0–80° and check the brightness is albedo·cosθ.

```python
import numpy as np
import photometric as PH

normals = np.zeros((4, 4, 3)); normals[..., 2] = 1.0           # 平らな面 / flat surface
albedo = 0.8
angles = np.arange(0.0, 81.0, 10.0)
vals = [float(PH.render_lambertian(normals, albedo, [5 * np.sin(np.radians(a)), 0.0, 5 * np.cos(np.radians(a))])[0, 0])
        for a in angles]                                         # 長さを変えても同じ / length does not matter
print(np.round(vals, 5))
# 真値: ランバートの cos 則 I = ρ cosθ(float32 で返る)/ Ground truth: Lambert's cosine law (float32 output)
assert len(vals) == 9
assert np.abs(np.array(vals) - albedo * np.cos(np.radians(angles))).max() < 1e-6
```

## 球の陰影と付着影 / Shading and attached shadow of a sphere

やりたいこと: 半径 1 の球の法線地図を作り、横(+x)から光を当てて、明るい側が n·L、裏側がちょうど 0 になることを確かめる。
Task: Build the normal map of a unit sphere, light it from the side (+x) and check the lit side is n·L and the far side exactly 0.

```python
import numpy as np
import photometric as PH

n = 64
y, x = np.mgrid[-1:1:n * 1j, -1:1:n * 1j]
inside = x ** 2 + y ** 2 < 0.95 ** 2
z = np.sqrt(np.clip(1.0 - x ** 2 - y ** 2, 0.0, None))
normals = np.stack([x, y, z], axis=-1)                         # 球の法線 = 位置 / sphere normal = position
img = PH.render_lambertian(normals, 1.0, [1.0, 0.0, 0.0])
lit, dark = inside & (x > 0), inside & (x < 0)
print(int(lit.sum()), int(dark.sum()), float(img[lit].max()))
# 真値: 明るさ = n·L = x、x < 0 は影で 0 / Ground truth: brightness = n·L = x; zero where x < 0
assert lit.sum() > 1000 and dark.sum() > 1000
assert np.abs(img[lit] - x[lit]).max() < 1e-6
assert np.all(img[dark] == 0.0)
```

## 関連 / Related

- [irradiance_map](irradiance_map.md)
