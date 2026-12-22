# illumination_uniformity — 照度の均一さの数字 / Uniformity figures of an irradiance map

op: `illumdesign.illumination_uniformity` · 例 2 本 / 2 examples

中央の `region_fraction`(縦横それぞれの割合)の中で `uniformity = min/max`、`cv = std/mean`、外周 5 % の帯の平均と中心の比 `edge_falloff`、最大の位置の中心からのずれ `peak_offset_px` を返す。負の値・NaN の地図は断る。
Over the central `region_fraction` of each axis: `uniformity = min/max`, `cv = std/mean`, `edge_falloff` (mean of the outer 5 % band over the centre value) and `peak_offset_px` (where the maximum sits relative to the centre). Negative or NaN maps are refused.

## 真上の LED 1 個の均一さ / Uniformity under a single LED overhead

やりたいこと: 高さ 100 mm の下向きランバート LED で 100 × 100 mm を照らし、全面の min/max が隅の cos⁴θ になることを確かめる。
Task: Light 100 × 100 mm with a downward Lambertian LED 100 mm up and check that the full-field min/max is cos⁴θ of the corner.

```python
import math
import illumdesign as I

h, size, n = 100.0, 100.0, 101
light = I.light_source("point", height_mm=h, intensity=1.0, cos_exponent=1.0)
E = I.irradiance_map(light, size_mm=(size, size), shape=(n, n))
u = I.illumination_uniformity(E, region_fraction=1.0)
r_corner = math.hypot(*(2 * [(0.5 / n - 0.5) * size]))         # 隅の画素の中心までの距離 / to the corner pixel centre
cos_t = h / math.hypot(h, r_corner)
print(round(u["uniformity"], 6), round(cos_t ** 4, 6), u["peak_offset_px"])
# 真値: 最大は真下(中心の画素)、最小は隅で E 比 = cos⁴θ / Ground truth: max at the centre, min at the corner
assert abs(u["uniformity"] - cos_t ** 4) < 1e-12
assert tuple(u["peak_offset_px"]) == (0, 0)
```

## リング照明の高さで均一さが変わる / Ring-light height changes the uniformity

やりたいこと: 半径 60 mm・24 個のリング照明を高さ 30 mm と 150 mm に置き、中央 50 mm 角の均一さを比べる。高いほうが均一になること、そして uniformity が地図から自分で取った min/max と一致することを確かめる。
Task: Put a 24-emitter ring of radius 60 mm at heights 30 mm and 150 mm and compare the uniformity over the central 50 mm; check the higher ring is more uniform and that `uniformity` matches min/max taken from the map by hand.

```python
import numpy as np
import illumdesign as I

res = {}
for h in (30.0, 150.0):
    ring = I.light_source("ring", radius_mm=60.0, height_mm=h, n=24)
    E = I.irradiance_map(ring, size_mm=(100.0, 100.0), shape=(100, 100))
    u = I.illumination_uniformity(E, region_fraction=0.5)
    centre = E[25:75, 25:75]                                    # 中央 50 % / central 50 %
    res[h] = u["uniformity"]
    print(h, round(u["uniformity"], 4), round(u["cv"], 4))
    # 真値: 地図から直接取った min/max / Ground truth: min/max read straight off the map
    assert abs(u["uniformity"] - centre.min() / centre.max()) < 1e-12
assert len(res) == 2 and res[150.0] > res[30.0]
```

## 関連 / Related

- [irradiance_map](irradiance_map.md)
- [relative_illumination](relative_illumination.md)
