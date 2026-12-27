# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""measured_formula_report — 測った値を式に入れ、画像に置き、Word・PowerPoint・HTML に編集できる式で書き出す。
Put measured values into formulas, place them on the picture and write Word, PowerPoint and HTML files with editable equations.

    py -3.11 examples/measured_formula_report.py [OUTPUT_FOLDER]

【この例が示すこと / What it shows】
  1. 部品の画像から穴の面積と円の当てはめを測る(``blob_features``、``fit_circle``)
  2. 値を式に入れ、式・値を入れた式・答えの 3 段にする(``formula_values``)
  3. 画像の上に式を置く(``annotate_formula``)
  4. 結果を LaTeX にする(``result_latex``: 円の式、特徴量の表)
  5. docx / pptx / html に書く。窓で見る時は ``fullseye.show(式, kind="formula", values=...)``

【グラウンドトゥルース(すべて assert)】
半径 40 画素の円を面積の割合で描いた画像。1 画素 = 0.05 mm なので直径は 4.000 mm。面積から出した直径は 0.5 % 以内、
答えの字は計算した値と同じ桁で合い、書いたファイルには式が入っている。
"""
from __future__ import annotations

import os
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blob2d     # noqa: E402
import formula    # noqa: E402
import measure    # noqa: E402

RADIUS, PIXEL_MM = 40.0, 0.05


def part(size=(260, 420), centre=(130.0, 90.0)):
    """明るい板に暗い穴。縁の画素は、穴がかかる割合。"""
    yy, xx = np.mgrid[:size[0], :size[1]]
    hole = np.clip(RADIUS + 0.5 - np.hypot(yy - centre[0], xx - centre[1]), 0, 1)
    return 0.8 - 0.6 * hole, hole


def main(folder=None):
    folder = folder or tempfile.mkdtemp(prefix="measured_formula_")
    os.makedirs(folder, exist_ok=True)
    img, hole = part()
    features = blob2d.blob_features((hole > 0.5).astype(int))
    area = float(features["area"][0])
    source = {"op": "blob_features", "region": int(features["label"][0])}
    diameter = formula.formula_values(
        r"D = 2 s \sqrt{\frac{A}{\pi}}",
        {"A": {"value": area, "unit": "px^2", "name": "area", "error": 10.0, "from": source}, "s": {"value": PIXEL_MM, "unit": "mm/px", "name": "size of a pixel"}},
        unit="mm", units=False)
    print(diameter["text"], "|", diameter["answer"])
    assert abs(diameter["value"] - 2 * RADIUS * PIXEL_MM) < 0.005 * 4.0
    assert diameter["error"] is not None and "±" in diameter["text"]

    edge = np.argwhere((hole > 0) & (hole < 1))
    circle = formula.result_latex(measure.fit_circle(edge))["latex"]
    table = formula.result_latex(features, columns=["label", "area", "circularity"], units={"area": "px^2"})["latex"]
    print(circle)
    print(table)

    figure = formula.annotate_formula(img, diameter["latex"], (img.shape[1] - 10, 10), anchor="rt", font_size=22)
    left = formula.annotate_formula_layout(diameter["latex"], (img.shape[1] - 10, 10), anchor="rt", font_size=22)["rect"][0]
    assert left > 135 and np.array_equal(figure[:, :left], img[:, :left])          # 式は穴に掛からない
    from PIL import Image
    Image.fromarray(np.round(255 * figure).astype(np.uint8)).save(os.path.join(folder, "part.png"))

    formulas = [("Diameter from the area", diameter["latex"]), ("Fitted circle", circle)]
    for name, write in (("report.docx", formula.write_formula_docx), ("report.pptx", formula.write_formula_pptx), ("report.html", formula.write_formula_html)):
        print(write(os.path.join(folder, name), formulas, title="Hole of the part"))
    with zipfile.ZipFile(os.path.join(folder, "report.docx")) as z:
        assert z.read("word/document.xml").count(b"<m:oMathPara>") == 2
    return folder


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
