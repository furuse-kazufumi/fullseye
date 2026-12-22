# oct_layer_thickness — A スキャンの界面から層の厚さ / Layer thicknesses from the interfaces of an A-scan

op: `octscan.oct_layer_thickness` · 例 2 本 / 2 examples

A スキャンの界面のピーク(雑音の `min_snr_db` 上)を `n_interfaces` 本選び、光学厚(隣の界面の光路の差)と、`n_group`(層ごとの群屈折率: 数・材料名・模型)で割った物理厚を返す。見える界面が足りない・界面の間隔が点像の幅の `min_separation_fwhm` 倍より狭いときは ValueError(偏った厚さを返さない)。
Picks `n_interfaces` interface peaks (above `min_snr_db` over the noise) and returns optical thicknesses (path differences) and physical thicknesses divided by `n_group` (group index per layer: a number, a material name or a model). Too few visible interfaces, or a spacing narrower than `min_separation_fwhm` × the point-spread width, raises ValueError instead of returning a biased thickness.

## PMMA 25 µm とポリカーボネート 40 µm の 2 層 / Two layers: PMMA 25 um over polycarbonate 40 um

やりたいこと: 2 層の膜を合成して A スキャンにし、群屈折率(材料表の PMMA と POLYCARBONATE)で割った厚さが 25 µm と 40 µm に 0.05 µm で戻ること、界面の光路が合成の真値(群遅延)に合うことを確かめる。
Task: Synthesise a two-layer film, make the A-scan, and check the thicknesses divided by the group indices (materials table PMMA and POLYCARBONATE) return 25 and 40 um within 0.05 um, and the interface paths match the synthesis truth (group delay).

```python
import numpy as np
import octscan

film = {"layers": [{"material": "PMMA", "thickness_um": 25.0}, {"material": "POLYCARBONATE", "thickness_um": 40.0}],
        "substrate": {"n": 1.51, "n_group": 1.53}, "surface_um": 300.0}
it = octscan.oct_interferogram(film, center_nm=840.0, bandwidth_nm=50.0, n_pixels=1024, grid="k", noise=False,
                               photons_ref_per_pixel=2e4, photons_mirror_per_pixel=1e6)
a = octscan.oct_ascan(it, window="hann", zero_pad=8)
L = octscan.oct_layer_thickness(a, n_group=["PMMA", "POLYCARBONATE"], n_interfaces=3, z_range_um=(200, 500))
print(np.round(L["thickness_um"], 3), np.round(L["z_opt_um"], 2))
assert np.allclose(L["thickness_um"], [25.0, 40.0], atol=0.05)
assert np.allclose(L["z_opt_um"], [f["group_delay_um"] for f in it["interfaces"]], atol=0.05)
```

## 薄すぎる層は断り、測れる層は測る / A too-thin layer is refused; a measurable one is measured

やりたいこと: PMMA 4 µm は 2 つの界面の点像が重なるので ValueError、9 µm は測れて 1.5 % 以内に戻る。境は点像の幅の 1.4 倍 ÷ 群屈折率。
Task: A 4 um PMMA layer overlaps the two interface responses and raises ValueError; 9 um is measured within 1.5 %. The limit is 1.4 × the point-spread width ÷ the group index.

```python
import octscan

def ascan(t_um):
    s = {"layers": [{"material": "PMMA", "thickness_um": t_um}], "substrate": {"n": 1.60, "n_group": 1.63},
         "surface_um": 300.0}
    it = octscan.oct_interferogram(s, center_nm=840.0, bandwidth_nm=50.0, n_pixels=1024, grid="k", noise=False,
                                   photons_ref_per_pixel=2e4, photons_mirror_per_pixel=1e6)
    return octscan.oct_ascan(it, window="hann", zero_pad=8)

refused = False
try:
    octscan.oct_layer_thickness(ascan(4.0), n_group=["PMMA"], n_interfaces=2, z_range_um=(200, 450))
except ValueError as e:
    refused = True
    print("refused:", str(e)[:80])
L = octscan.oct_layer_thickness(ascan(9.0), n_group=["PMMA"], n_interfaces=2, z_range_um=(200, 450))
print(round(L["thickness_um"][0], 3), round(L["min_thickness_um"][0], 2))
assert refused
assert abs(L["thickness_um"][0] - 9.0) / 9.0 < 0.015       # 真値 = 合成に入れた 9 um / the synthesised 9 um
```

## 関連 / Related

- [oct_ascan](oct_ascan.md)
- [oct_design](oct_design.md)
