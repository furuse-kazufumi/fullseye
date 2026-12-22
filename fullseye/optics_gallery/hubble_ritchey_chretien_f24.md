# Hubble 宇宙望遠鏡(Ritchey-Chretien 型カセグレン)EFL 57.6 m、f/24 / Hubble Space Telescope (Ritchey-Chretien Cassegrain), EFL 57.6 m, f/24

処方: [`hubble_ritchey_chretien_f24.json`](hubble_ritchey_chretien_f24.json)(`raytrace.lens_system(**doc["lens_system"])` にそのまま渡せる)。 種類 `cassegrain_ritchey_chretien`、面 3 枚。
Prescription: [`hubble_ritchey_chretien_f24.json`](hubble_ritchey_chretien_f24.json) (pass `doc["lens_system"]` to `raytrace.lens_system`). Kind `cassegrain_ritchey_chretien`, 3 surfaces.

## 用途 / Use

2 枚の双曲面鏡の Ritchey-Chretien 型カセグレン(Hubble 宇宙望遠鏡の公称設計)。主鏡の穴の後ろに焦点を結ぶ。大きな望遠鏡の折り返しの光路と、凸の副鏡の符号の書き方の見本。

Ritchey-Chretien Cassegrain (two hyperboloids; the nominal design of the Hubble Space Telescope) focusing behind the primary's hole. A template for folded paths and the sign of a convex secondary.

## 出典 / Sources

- Nominal pre-launch design (primary R -11040.0 mm, k -1.0022985; secondary R 1358.0 mm, k -1.49600; separation 4906.071 mm; focus 1500.0 mm behind the primary vertex; entrance pupil 2400 mm) as tabulated in the COMSOL Ray Optics Module application 'Hubble Space Telescope' (doc.comsol.com, version 6.1), which cites C. Burrows, Hubble Space Telescope Optical Telescope Assembly Handbook, STScI, 1990, and D. Schroeder, Astronomical Optics, 2nd ed., Academic Press, 2000
- System focal length 57600 mm, f/24, mirror separation 4906.9 mm: 'Experience with the Hubble Space Telescope: 20 years of an archetype', arXiv:1203.0002
- 硝材 / glass: mirrors only

数値(R・間隔・硝材・焦点距離)は事実として写した。出典の文章・図は写していない。 Numbers are copied as facts; no text or figure of the sources is reproduced.

## 公表値と検算 / Published values and the check

| 量 / quantity | 公表 / published | 実測 / computed (paraxial, 0.5500 µm) |
|---|---|---|
| EFL (mm) | 57600.000 | 57599.852 |
| BFL (mm) | 6406.071 | 6406.199 |
| F 値 / F-number | 24 | 24.000 |
| 入射瞳径 / entrance pupil (mm) | 2400 | 2400.000 |
| 第 1 面 → 像面 / first vertex to image (mm) | - | 16218.213 |

- 公表値の種類 / kind of the published EFL: 数値(印刷の桁つき) / number (with its printed digits)
- BFL: published as focus 1500.0 mm behind the primary vertex = 1500.0 + 4906.071 mm from the secondary
- 許容差 / tolerance: ±43.3410 mm(相対 7.5e-04)= 硝材 0.0000 + 印刷の桁 42.8410 + 公表値の最後の桁の半分 0.5000 / ±43.3410 mm = glass 0.0000 + printed digits 42.8410 + half the last digit 0.5000
- 差 / difference: EFL -0.1475 mm(相対 -2.6e-06)

許容差は試験 `tests/test_optics_gallery_2026_12_22.py` がその場で測る: 硝材の屈折率を 1 枚ずつ +2e-4 (カタログの版や代替の硝材の差の上限として)ずらした EFL の変化の和、R と間隔を出典の最後の桁の半分ずらした変化の和、数値で公表された EFL はその最後の桁の半分。第 1 の屈折面の R を 2 % 変えた処方がこの許容差から外れることも確かめる(許容差が緩すぎない)。 The tolerance is measured by the test: the summed EFL change for a +2e-4 index shift of each glass, for half the last printed digit of every R and spacing, and half the last digit of a numerically published EFL; a 2 % change of the first powered radius must fall outside it.

## 注記 / Notes

- sign: the source's secondary radius +1358.0 is written -1358.0 here (Fullseye: R > 0 when the centre of curvature lies at +z; the convex secondary faces the primary, which lies at +z)
- surface 0 is a dummy plane 4906.071 mm in front of the primary (at the secondary's plane), so that the collimated rays start in front of the primary's rim (rim sag about -65 mm); without it the ray trace launches the rays 10 mm in front of the primary vertex and drops the outer zone of the pupil
- half field 0.1 deg is a drawing choice, not a published value
- mirrors: lens_section_drawing hands this to noncoaxial_drawing (folded projection)
- stop semi-aperture 'ap' is derived here from the published F-number (or entrance-pupil diameter); other clear apertures are left to the ray trace (the sources' clear diameters are not transcribed)

## 図の作り方 / Drawing it

```python
import importlib.util, json, os
import raytrace as RT, optdraw as OD

gallery = os.path.join(importlib.util.find_spec("fullseye").submodule_search_locations[0], "optics_gallery")
with open(os.path.join(gallery, "hubble_ritchey_chretien_f24.json"), encoding="utf-8") as fh:
    doc = json.load(fh)
system = RT.lens_system(**doc["lens_system"])
p = RT.paraxial_trace(system)
print(round(p["efl"], 3), round(p["bfl"], 3))                # 57599.852 6406.199
d = OD.lens_section_drawing(system)                          # 鏡の系は折り返しの投影図 / folded view for mirrors
with open("hubble_ritchey_chretien_f24.svg", "w", encoding="utf-8") as fh:
    fh.write(OD.drawing_svg(d))
assert d["values"]["rays_vignetted"] == 0
```

ガラスは 無し(鏡だけ) / none (mirrors only)。
