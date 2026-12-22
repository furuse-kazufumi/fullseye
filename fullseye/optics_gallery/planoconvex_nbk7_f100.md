# 平凸単レンズ N-BK7、f ≈ 100 mm、F/4(凸面を物体側) / Plano-convex singlet, N-BK7, f ~ 100 mm, F/4 (convex side to the object)

処方: [`planoconvex_nbk7_f100.json`](planoconvex_nbk7_f100.json)(`raytrace.lens_system(**doc["lens_system"])` にそのまま渡せる)。 種類 `singlet_planoconvex`、面 2 枚。
Prescription: [`planoconvex_nbk7_f100.json`](planoconvex_nbk7_f100.json) (pass `doc["lens_system"]` to `raytrace.lens_system`). Kind `singlet_planoconvex`, 2 surfaces.

## 用途 / Use

最も簡単な正の単レンズ。平行光を 1 点に集める集光・コリメートの基準。凸面を平行光の側に向けると球面収差が小さい。EFL は厚さに依らず R/(n−1) なので、レイアウトを描く道具の自己点検に向く。

The simplest positive singlet: focusing or collimating, convex side toward the collimated beam. Its EFL is R/(n-1) whatever the thickness, which makes it a self-check for any layout tool.

## 出典 / Sources

- Thick-lens (lensmaker) equation with one flat surface: f = R1 / (n - 1) exactly, whatever the thickness, and BFL = f - t / n (e.g. E. Hecht, Optics, 5th ed., Pearson, 2017, sec. 6.2; W. J. Smith, Modern Optical Engineering, 4th ed., McGraw-Hill, 2008, ch. 2)
- N-BK7: Fullseye's own glass table (SCHOTT data sheet constants)
- 硝材 / glass: N-BK7 by name (raytrace.glass_catalog).

数値(R・間隔・硝材・焦点距離)は事実として写した。出典の文章・図は写していない。 Numbers are copied as facts; no text or figure of the sources is reproduced.

## 公表値と検算 / Published values and the check

| 量 / quantity | 公表 / published | 実測 / computed (paraxial, 0.5876 µm) |
|---|---|---|
| EFL (mm) | 100.000 | 100.000 |
| BFL (mm) | 96.704 | 96.704 |
| F 値 / F-number | 4 | 4.000 |
| 第 1 面 → 像面 / first vertex to image (mm) | - | 101.704 |

- 公表値の種類 / kind of the published EFL: 閉形式(教科書の式) / closed form (textbook formula)
- 式 / formula: `f = R1 / (n_d - 1)`, `BFL = f - t / n_d`
- 許容差 / tolerance: 相対 1e-9(式と追跡は同じ量なので、丸めの誤差だけ) / relative 1e-9 (formula and trace are the same quantity; only round-off is allowed)
- 差 / difference: EFL +0.0000 mm(相対 +2.3e-09)

許容差は試験 `tests/test_optics_gallery_2026_12_22.py` がその場で測る: 硝材の屈折率を 1 枚ずつ +2e-4 (カタログの版や代替の硝材の差の上限として)ずらした EFL の変化の和、R と間隔を出典の最後の桁の半分ずらした変化の和、数値で公表された EFL はその最後の桁の半分。第 1 の屈折面の R を 2 % 変えた処方がこの許容差から外れることも確かめる(許容差が緩すぎない)。 The tolerance is measured by the test: the summed EFL change for a +2e-4 index shift of each glass, for half the last printed digit of every R and spacing, and half the last digit of a numerically published EFL; a 2 % change of the first powered radius must fall outside it.

## 注記 / Notes

- R1 51.68 mm and t 5.0 mm are round numbers chosen here, not a catalogue part; the check is the closed form, not a published table
- stop semi-aperture 'ap' is derived here from the published F-number (or entrance-pupil diameter); other clear apertures are left to the ray trace (the sources' clear diameters are not transcribed)

## 図の作り方 / Drawing it

```python
import importlib.util, json, os
import raytrace as RT, optdraw as OD

gallery = os.path.join(importlib.util.find_spec("fullseye").submodule_search_locations[0], "optics_gallery")
with open(os.path.join(gallery, "planoconvex_nbk7_f100.json"), encoding="utf-8") as fh:
    doc = json.load(fh)
system = RT.lens_system(**doc["lens_system"])
p = RT.paraxial_trace(system)
print(round(p["efl"], 3), round(p["bfl"], 3))                # 100.000 96.704
d = OD.lens_section_drawing(system)                          # 鏡の系は折り返しの投影図 / folded view for mirrors
with open("planoconvex_nbk7_f100.svg", "w", encoding="utf-8") as fh:
    fh.write(OD.drawing_svg(d))
assert d["values"]["rays_vignetted"] == 0
```

ガラスは N-BK7。
