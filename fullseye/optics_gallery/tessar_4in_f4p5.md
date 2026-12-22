# Tessar 型 EFL 4 in、f/4.5、半画角 20.5° / Tessar, EFL 4 in, f/4.5, 20.5 deg half field

処方: [`tessar_4in_f4p5.json`](tessar_4in_f4p5.json)(`raytrace.lens_system(**doc["lens_system"])` にそのまま渡せる)。 種類 `tessar`、面 8 枚。
Prescription: [`tessar_4in_f4p5.json`](tessar_4in_f4p5.json) (pass `doc["lens_system"]` to `raytrace.lens_system`). Kind `tessar`, 8 surfaces.

## 用途 / Use

Cooke トリプレットの後群を貼り合わせにした Tessar 型(3 群 4 枚)。絞りは中の負レンズと後群の間。カメラの標準レンズの古典。

The Tessar: a triplet whose rear element is a cemented pair (three groups, four elements); the stop sits between the negative element and the rear group. The classic camera standard lens.

## 出典 / Sources

- M. Laikin, Lens Design, 4th ed., CRC Press, Boca Raton, 2007 (ISBN 978-0-8493-8278-9), ch. 4, p. 63 (Table 4.2: 4-in. focal length, f/4.5 Tessar, 3.0 in image diameter); surface data as transcribed from the book in the optiland sample set (optiland.samples, MIT licence); not re-checked against the printed page here
- 硝材 / glass: N-SK15, F2 (lead flint) and K10 by their Sellmeier constants (SCHOTT Zemax catalog 2017-01-20b, as mirrored in the refractiveindex.info database (CC0 1.0)).

数値(R・間隔・硝材・焦点距離)は事実として写した。出典の文章・図は写していない。 Numbers are copied as facts; no text or figure of the sources is reproduced.

## 公表値と検算 / Published values and the check

| 量 / quantity | 公表 / published | 実測 / computed (paraxial, 0.5876 µm) |
|---|---|---|
| EFL (mm) | 101.600 | 101.544 |
| BFL (mm) | - | 86.836 |
| F 値 / F-number | 4.5 | 4.500 |
| 第 1 面 → 像面 / first vertex to image (mm) | - | 117.607 |

- 公表値の種類 / kind of the published EFL: 公称値(表題の焦点距離) / nominal (focal length in the title)
- 許容差 / tolerance: ±0.2989 mm(相対 2.9e-03)= 硝材 0.2727 + 印刷の桁 0.0263 / ±0.2989 mm = glass 0.2727 + printed digits 0.0263
- 差 / difference: EFL -0.0564 mm(相対 -5.6e-04)

許容差は試験 `tests/test_optics_gallery_2026_12_22.py` がその場で測る: 硝材の屈折率を 1 枚ずつ +2e-4 (カタログの版や代替の硝材の差の上限として)ずらした EFL の変化の和、R と間隔を出典の最後の桁の半分ずらした変化の和、数値で公表された EFL はその最後の桁の半分。第 1 の屈折面の R を 2 % 変えた処方がこの許容差から外れることも確かめる(許容差が緩すぎない)。 The tolerance is measured by the test: the summed EFL change for a +2e-4 index shift of each glass, for half the last printed digit of every R and spacing, and half the last digit of a numerically published EFL; a 2 % change of the first powered radius must fall outside it.

## 注記 / Notes

- source in inches; every length here is x 25.4 (mm)
- stop semi-aperture 'ap' is derived here from the published F-number (or entrance-pupil diameter); other clear apertures are left to the ray trace (the sources' clear diameters are not transcribed)

## 図の作り方 / Drawing it

```python
import importlib.util, json, os
import raytrace as RT, optdraw as OD

gallery = os.path.join(importlib.util.find_spec("fullseye").submodule_search_locations[0], "optics_gallery")
with open(os.path.join(gallery, "tessar_4in_f4p5.json"), encoding="utf-8") as fh:
    doc = json.load(fh)
system = RT.lens_system(**doc["lens_system"])
p = RT.paraxial_trace(system)
print(round(p["efl"], 3), round(p["bfl"], 3))                # 101.544 86.836
d = OD.lens_section_drawing(system)                          # 鏡の系は折り返しの投影図 / folded view for mirrors
with open("tessar_4in_f4p5.svg", "w", encoding="utf-8") as fh:
    fh.write(OD.drawing_svg(d))
assert d["values"]["rays_vignetted"] == 0
```

ガラスは N-SK15 / F2 / K10。
