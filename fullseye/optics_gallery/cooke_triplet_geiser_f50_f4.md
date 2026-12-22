# Cooke トリプレット(Geiser の例)f = 50 mm、F/4、半画角 20° / Cooke triplet (Geiser's example), f = 50 mm, F/4, 20 deg half field

処方: [`cooke_triplet_geiser_f50_f4.json`](cooke_triplet_geiser_f50_f4.json)(`raytrace.lens_system(**doc["lens_system"])` にそのまま渡せる)。 種類 `cooke_triplet`、面 6 枚。
Prescription: [`cooke_triplet_geiser_f50_f4.json`](cooke_triplet_geiser_f50_f4.json) (pass `doc["lens_system"]` to `raytrace.lens_system`). Kind `cooke_triplet`, 6 surfaces.

## 用途 / Use

正・負・正の 3 枚で単色の 5 収差と色収差を同時に補正できる最小の形(Cooke トリプレット)。絞りは中央の負レンズの前面。写真・投影の入門の例。

The Cooke triplet: positive, negative, positive, the smallest form that corrects the five monochromatic aberrations and colour together; stop on the front of the middle negative element.

## 出典 / Sources

- J. Sasian, OPTI 517 Lens Design, Lecture 20 'Cooke triplet' (University of Arizona, public course notes, 2016): Geiser's example, f = 50 mm, f/4, +/-20 deg, LAK9 / SF5, stop on the front of the negative element
- 硝材 / glass: LAK9 / SF5 are replaced by N-LAK9 / N-SF5 of Fullseye's glass table (n_d 1.69100 / 1.67271).

数値(R・間隔・硝材・焦点距離)は事実として写した。出典の文章・図は写していない。 Numbers are copied as facts; no text or figure of the sources is reproduced.

## 公表値と検算 / Published values and the check

| 量 / quantity | 公表 / published | 実測 / computed (paraxial, 0.5876 µm) |
|---|---|---|
| EFL (mm) | 50.000 | 50.001 |
| BFL (mm) | - | 41.238 |
| F 値 / F-number | 4 | 4.000 |
| 入射瞳径 / entrance pupil (mm) | 12.5 | 12.500 |
| 第 1 面 → 像面 / first vertex to image (mm) | - | 60.718 |

- 公表値の種類 / kind of the published EFL: 公称値(表題の焦点距離) / nominal (focal length in the title)
- 許容差 / tolerance: ±0.0693 mm(相対 1.4e-03)= 硝材 0.0635 + 印刷の桁 0.0058 / ±0.0693 mm = glass 0.0635 + printed digits 0.0058
- 差 / difference: EFL +0.0010 mm(相対 +2.0e-05)

許容差は試験 `tests/test_optics_gallery_2026_12_22.py` がその場で測る: 硝材の屈折率を 1 枚ずつ +2e-4 (カタログの版や代替の硝材の差の上限として)ずらした EFL の変化の和、R と間隔を出典の最後の桁の半分ずらした変化の和、数値で公表された EFL はその最後の桁の半分。第 1 の屈折面の R を 2 % 変えた処方がこの許容差から外れることも確かめる(許容差が緩すぎない)。 The tolerance is measured by the test: the summed EFL change for a +2e-4 index shift of each glass, for half the last printed digit of every R and spacing, and half the last digit of a numerically published EFL; a 2 % change of the first powered radius must fall outside it.

## 注記 / Notes

- the lecture gives f = 50 mm and f/4; the entrance pupil diameter 12.5 mm = 50 / 4 follows from them
- stop semi-aperture 'ap' is derived here from the published F-number (or entrance-pupil diameter); other clear apertures are left to the ray trace (the sources' clear diameters are not transcribed)

## 図の作り方 / Drawing it

```python
import importlib.util, json, os
import raytrace as RT, optdraw as OD

gallery = os.path.join(importlib.util.find_spec("fullseye").submodule_search_locations[0], "optics_gallery")
with open(os.path.join(gallery, "cooke_triplet_geiser_f50_f4.json"), encoding="utf-8") as fh:
    doc = json.load(fh)
system = RT.lens_system(**doc["lens_system"])
p = RT.paraxial_trace(system)
print(round(p["efl"], 3), round(p["bfl"], 3))                # 50.001 41.238
d = OD.lens_section_drawing(system)                          # 鏡の系は折り返しの投影図 / folded view for mirrors
with open("cooke_triplet_geiser_f50_f4.svg", "w", encoding="utf-8") as fh:
    fh.write(OD.drawing_svg(d))
assert d["values"]["rays_vignetted"] == 0
```

ガラスは N-LAK9 / N-SF5。
