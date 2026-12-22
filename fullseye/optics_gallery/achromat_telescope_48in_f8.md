# 望遠鏡の対物の色消し 2 枚玉(Fraunhofer 型、空気間隔)EFL 48 in、f/8 / Telescope objective achromat (Fraunhofer, air-spaced), EFL 48 in, f/8

処方: [`achromat_telescope_48in_f8.json`](achromat_telescope_48in_f8.json)(`raytrace.lens_system(**doc["lens_system"])` にそのまま渡せる)。 種類 `achromatic_doublet_fraunhofer`、面 4 枚。
Prescription: [`achromat_telescope_48in_f8.json`](achromat_telescope_48in_f8.json) (pass `doc["lens_system"]` to `raytrace.lens_system`). Kind `achromatic_doublet_fraunhofer`, 4 surfaces.

## 用途 / Use

クラウン(前)とフリント(後)の空気間隔の色消し 2 枚玉。屈折望遠鏡の対物の基本形で、F と C の線の焦点をそろえる。長い焦点距離・小さい画角の例。

Air-spaced crown-in-front achromatic doublet, the classic refracting-telescope objective (F and C brought to one focus); long focal length, small field.

## 出典 / Sources

- M. Laikin, Lens Design, 4th ed., CRC Press, Boca Raton, 2007 (ISBN 978-0-8493-8278-9), ch. 2, p. 44 (48 in EFL, f/8 telescope objective, 1.5 deg field, BK7 / SF2); surface data as transcribed from the book in the optiland sample set (optiland.samples, MIT licence); not re-checked against the printed page here
- 硝材 / glass: N-BK7 by name; SF2 (lead flint) by its Sellmeier constants (SCHOTT Zemax catalog 2017-01-20b, as mirrored in the refractiveindex.info database (CC0 1.0)).

数値(R・間隔・硝材・焦点距離)は事実として写した。出典の文章・図は写していない。 Numbers are copied as facts; no text or figure of the sources is reproduced.

## 公表値と検算 / Published values and the check

| 量 / quantity | 公表 / published | 実測 / computed (paraxial, 0.5876 µm) |
|---|---|---|
| EFL (mm) | 1219.200 | 1219.473 |
| BFL (mm) | - | 1203.069 |
| F 値 / F-number | 8 | 8.000 |
| 第 1 面 → 像面 / first vertex to image (mm) | - | 1236.121 |

- 公表値の種類 / kind of the published EFL: 公称値(表題の焦点距離) / nominal (focal length in the title)
- 許容差 / tolerance: ±1.3800 mm(相対 1.1e-03)= 硝材 1.3758 + 印刷の桁 0.0042 / ±1.3800 mm = glass 1.3758 + printed digits 0.0042
- 差 / difference: EFL +0.2728 mm(相対 +2.2e-04)

許容差は試験 `tests/test_optics_gallery_2026_12_22.py` がその場で測る: 硝材の屈折率を 1 枚ずつ +2e-4 (カタログの版や代替の硝材の差の上限として)ずらした EFL の変化の和、R と間隔を出典の最後の桁の半分ずらした変化の和、数値で公表された EFL はその最後の桁の半分。第 1 の屈折面の R を 2 % 変えた処方がこの許容差から外れることも確かめる(許容差が緩すぎない)。 The tolerance is measured by the test: the summed EFL change for a +2e-4 index shift of each glass, for half the last printed digit of every R and spacing, and half the last digit of a numerically published EFL; a 2 % change of the first powered radius must fall outside it.

## 注記 / Notes

- source in inches; every length here is x 25.4 (mm)
- stop semi-aperture 'ap' is derived here from the published F-number (or entrance-pupil diameter); other clear apertures are left to the ray trace (the sources' clear diameters are not transcribed)

## 図の作り方 / Drawing it

```python
import importlib.util, json, os
import raytrace as RT, optdraw as OD

gallery = os.path.join(importlib.util.find_spec("fullseye").submodule_search_locations[0], "optics_gallery")
with open(os.path.join(gallery, "achromat_telescope_48in_f8.json"), encoding="utf-8") as fh:
    doc = json.load(fh)
system = RT.lens_system(**doc["lens_system"])
p = RT.paraxial_trace(system)
print(round(p["efl"], 3), round(p["bfl"], 3))                # 1219.473 1203.069
d = OD.lens_section_drawing(system)                          # 鏡の系は折り返しの投影図 / folded view for mirrors
with open("achromat_telescope_48in_f8.svg", "w", encoding="utf-8") as fh:
    fh.write(OD.drawing_svg(d))
assert d["values"]["rays_vignetted"] == 0
```

ガラスは N-BK7 / SF2。
