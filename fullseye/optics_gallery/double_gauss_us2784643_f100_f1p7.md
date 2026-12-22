# ダブルガウス(US 2,784,643 の系統)f = 100.2 mm、f/1.7 / Double Gauss (after US 2,784,643), f = 100.2 mm, f/1.7

処方: [`double_gauss_us2784643_f100_f1p7.json`](double_gauss_us2784643_f100_f1p7.json)(`raytrace.lens_system(**doc["lens_system"])` にそのまま渡せる)。 種類 `double_gauss`、面 11 枚。
Prescription: [`double_gauss_us2784643_f100_f1p7.json`](double_gauss_us2784643_f100_f1p7.json) (pass `doc["lens_system"]` to `raytrace.lens_system`). Kind `double_gauss`, 11 surfaces.

## 用途 / Use

絞りを挟んで対称に近いダブルガウス(Planar 型)。明るい標準レンズの基本形で、f/1.7 の大口径でも収差が小さい。前後とも凹面を絞りに向けた厚い貼り合わせを持つ。

The double Gauss (Planar type), nearly symmetric about the stop with thick cemented meniscus groups concave toward it; the basic form of fast standard lenses (here f/1.7).

## 出典 / Sources

- Lens data (radii, thicknesses, glasses S-LAM3 / S-BAH11 / N-SF5), focal length 100.2 mm, f/1.7, entrance pupil 58.941 mm, 19 deg field of view, nominal wavelength 550 nm: COMSOL Ray Optics Module application 'Double Gauss Lens' (doc.comsol.com, model documentation, version 6.3)
- That documentation gives the design as Lautenbacher and Brendel (Agfa Camera-Werk), US patent 2,784,643 (1957, expired), as tabulated in W. J. Smith, Modern Lens Design, 2nd ed., McGraw-Hill, 2005, p. 323, with some glasses replaced by equivalents
- 硝材 / glass: N-SF5 by name; S-BAH11 from Fullseye's material table; S-LAM3 by its Sellmeier constants (OHARA Zemax catalog 2017-11-30, as mirrored in the refractiveindex.info database (CC0 1.0)). The glasses are the documentation's substitutes, not the patent's melts.

数値(R・間隔・硝材・焦点距離)は事実として写した。出典の文章・図は写していない。 Numbers are copied as facts; no text or figure of the sources is reproduced.

## 公表値と検算 / Published values and the check

| 量 / quantity | 公表 / published | 実測 / computed (paraxial, 0.5500 µm) |
|---|---|---|
| EFL (mm) | 100.200 | 100.151 |
| BFL (mm) | - | 61.357 |
| F 値 / F-number | 1.7 | 1.699 |
| 入射瞳径 / entrance pupil (mm) | 58.941 | 58.941 |
| 第 1 面 → 像面 / first vertex to image (mm) | - | 137.108 |

- 公表値の種類 / kind of the published EFL: 数値(印刷の桁つき) / number (with its printed digits)
- 許容差 / tolerance: ±0.1858 mm(相対 1.9e-03)= 硝材 0.1277 + 印刷の桁 0.0081 + 公表値の最後の桁の半分 0.0500 / ±0.1858 mm = glass 0.1277 + printed digits 0.0081 + half the last digit 0.0500
- 差 / difference: EFL -0.0489 mm(相対 -4.9e-04)

許容差は試験 `tests/test_optics_gallery_2026_12_22.py` がその場で測る: 硝材の屈折率を 1 枚ずつ +2e-4 (カタログの版や代替の硝材の差の上限として)ずらした EFL の変化の和、R と間隔を出典の最後の桁の半分ずらした変化の和、数値で公表された EFL はその最後の桁の半分。第 1 の屈折面の R を 2 % 変えた処方がこの許容差から外れることも確かめる(許容差が緩すぎない)。 The tolerance is measured by the test: the summed EFL change for a +2e-4 index shift of each glass, for half the last printed digit of every R and spacing, and half the last digit of a numerically published EFL; a 2 % change of the first powered radius must fall outside it.

## 注記 / Notes

- the source does not say at which wavelength the 100.2 mm holds; it is checked at the documentation's nominal 550 nm
- half field 9.5 deg (half of the stated 19 deg field of view) is used for the drawing only
- stop semi-aperture 'ap' is derived here from the published F-number (or entrance-pupil diameter); other clear apertures are left to the ray trace (the sources' clear diameters are not transcribed)

## 図の作り方 / Drawing it

```python
import importlib.util, json, os
import raytrace as RT, optdraw as OD

gallery = os.path.join(importlib.util.find_spec("fullseye").submodule_search_locations[0], "optics_gallery")
with open(os.path.join(gallery, "double_gauss_us2784643_f100_f1p7.json"), encoding="utf-8") as fh:
    doc = json.load(fh)
system = RT.lens_system(**doc["lens_system"])
p = RT.paraxial_trace(system)
print(round(p["efl"], 3), round(p["bfl"], 3))                # 100.151 61.357
d = OD.lens_section_drawing(system)                          # 鏡の系は折り返しの投影図 / folded view for mirrors
with open("double_gauss_us2784643_f100_f1p7.svg", "w", encoding="utf-8") as fh:
    fh.write(OD.drawing_svg(d))
assert d["values"]["rays_vignetted"] == 0
```

ガラスは S-LAM3 / S-BAH11 / N-SF5。
