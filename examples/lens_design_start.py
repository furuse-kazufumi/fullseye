# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""事例: 「こう撮りたい」から始めて、どのレンズを買えばよいか、設計が要るかまでを 1 回の呼び出しで出す(lens_design_start)。

やりたいこと: 光学に詳しくない人(または AI)が、カメラ・部品の大きさ・距離・見たい細部だけを知っている。
そこから焦点距離・F 値・被写界深度を出し、市販のレンズで足りるのか、設計が要るのか、どのレンズでも無理なのかを決める。

使う op: lens_design_start(判断)、optical_budget(next_steps が挙げる確かめ)、example_system / chief_ray /
paraxial_trace(検算)。

検証(GT):
  * 倍率 = センサ幅 / 視野、f = WD·m/(1+m)(薄肉レンズ、手計算)。
  * 次の一手として返る optical_budget の呼び出しが、そのまま動いて同じ被写界深度を返す。
  * 計算した焦点距離に拡大縮小した実際の 2 枚玉(example_system)で光線を追うと、視野の端の主光線がセンサの端に 1 % 以内で届く。

Task: from "a 2/3 inch 5 MP camera looks at a 100 mm wide part from 300 mm, details of 0.1 mm" to the lens to look for,
and to an honest answer when an ordinary lens is not enough or when no lens can do it.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fullseye as fs

REQUESTS = [
    ("A 2/3 inch 5 MP camera, a part 100 mm wide, 300 mm away, details of 0.1 mm",
     dict(sensor_format="2/3", sensor_px=(2448, 2048), field_mm=100.0, working_distance_mm=300.0, detail_mm=0.1),
     "stock_lens_other_distance"),
    ("Measure shafts, 30 mm field, the height varies by 10 mm, 0.05 mm must be seen",
     dict(sensor_px=(2448, 2048), pixel_um=3.45, field_mm=30.0, working_distance_mm=110.0, detail_mm=0.05, depth_mm=10.0,
          telecentric=True), "special_stock_lens"),
    ("Read 0.5 mm bars on a pallet of 1200 x 800 mm from 2 m with a 6 MP camera",
     dict(sensor_format="1/1.8", sensor_px=(3088, 2064), field_mm=(1200.0, 800.0), working_distance_mm=2000.0,
          detail_mm=0.5), "change_requirements"),
    ("Look through silicon at 1050 to 1300 nm, life size, 100 mm away",
     dict(sensor_px=(640, 512), pixel_um=15.0, magnification=1.0, working_distance_mm=100.0, wavelength_nm=(1050.0, 1300.0)),
     "custom_design_likely"),
    ("I already have a 25 mm lens: from where does it see 100 mm?",
     dict(sensor_px=(2448, 2048), pixel_um=3.45, focal_mm=25.0, field_mm=100.0), "stock_lens"),
]


def traced_image_height(focal_mm, distance_mm, object_height_mm):
    """Where the chief ray of a real doublet, scaled to *focal_mm*, meets the paraxial image plane."""
    unit = fs.ledger.paraxial_trace(fs.ledger.example_system("doublet"))
    k = focal_mm / unit["efl"]
    surfaces = [dict(R=61.47 * k, t=6.0 * k, n=(1.5168, 64.17), ap=2.0 * k), dict(R=-44.64 * k, t=2.5 * k, n=(1.6477, 33.85)),
                dict(R=-129.94 * k, t=None, n=1.0)]
    lens = fs.ledger.lens_system(surfaces, stop=0)
    front = distance_mm - fs.ledger.paraxial_trace(lens)["pp_front"]          # from the first surface, not the plane
    lens = fs.ledger.lens_system(surfaces, stop=0, object_mm=front, field=object_height_mm)
    ray = fs.ledger.chief_ray(lens)
    return abs(float(ray["image_y"]))


def main():
    for text, call, expected in REQUESTS:
        answer = fs.ledger.lens_design_start(**call)
        print("\n" + text)
        print("  ->", answer["verdict"])
        print("    ", answer["summary"])
        assert answer["verdict"] == expected, (text, answer["verdict"])

    first = fs.ledger.lens_design_start(**REQUESTS[0][1])
    p = first["paraxial"]
    m = p["sensor_mm"][0] / 100.0
    assert abs(p["magnification"] - m) < 1e-12 and abs(p["focal_mm"] - 300.0 * m / (1.0 + m)) < 1e-9

    print("\nusual focal lengths for the first request:")
    for row in first["stock"]["focal_lengths"]:
        at, to = row["at_this_distance"], row["for_this_field"]
        print("  %5.0f mm: sees %6.1f mm at 300 mm (%.2f pixels on 0.1 mm); sees 100 mm from %6.1f mm"
              % (row["focal_mm"], at["field_mm"][0], at["pixels_per_detail"], to["working_distance_mm"]))

    step = next(s for s in first["next_steps"] if s["op"] == "optical_budget")
    budget = fs.ledger.optical_budget(**step["args"])
    assert abs(budget["dof_geometric_um"] * 1e-3 - first["stock"]["recommended"]["depth_of_field_mm"]) < 1e-9

    half = 0.5 * p["sensor_mm"][0]
    traced = traced_image_height(p["focal_mm"], 300.0, 50.0)
    print("\nedge of the part, 50 mm off axis: a traced doublet puts it at %.4f mm, half the sensor is %.4f mm" % (traced, half))
    assert abs(traced / half - 1.0) < 0.01
    print("PASS")


if __name__ == "__main__":
    main()
