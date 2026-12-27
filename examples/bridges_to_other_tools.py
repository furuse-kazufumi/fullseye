# -*- coding: utf-8 -*-
"""One inspection, handed to four other tools: OpenCV, Excel / pandas, a labelling tool, a robot.

A picture comes in from OpenCV (blue first, 0..255), the parts are found and measured, and the result goes out as an Excel
workbook, as COCO, YOLO and CVAT files, and as the text that a ROS 2 robot takes. Each file is read back, and must be the same.

    python examples/bridges_to_other_tools.py [folder]
"""
import os
import sys
import tempfile

import numpy as np

import fullseye as fs


def scene():
    """Three screws' heads and a washer, as OpenCV would hand it over: uint8, blue first."""
    y, x = np.mgrid[:120, :200]
    bgr = np.full((120, 200, 3), (60, 50, 40), np.uint8)
    for cy, cx, r in ((30, 40, 14), (80, 60, 14), (40, 110, 9)):
        bgr[(y - cy) ** 2 + (x - cx) ** 2 <= r * r] = (90, 180, 240)
    d = (y - 75) ** 2 + (x - 150) ** 2
    bgr[(d <= 24 ** 2) & (d > 10 ** 2)] = (90, 180, 240)
    return bgr


def main() -> int:
    folder = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="fs_bridges_")
    os.makedirs(folder, exist_ok=True)
    bgr = scene()
    picture = fs.picture_from(bgr, colors="bgr")                              # red first, 0..1
    assert np.array_equal(fs.picture_to(picture, colors="bgr"), bgr)

    labels = np.zeros(bgr.shape[:2], int)
    y, x = np.mgrid[:120, :200]
    for i, (cy, cx, r) in enumerate(((30, 40, 15), (80, 60, 15), (40, 110, 10), (75, 150, 25)), 1):
        labels[(picture[..., 0] > 0.6) & ((y - cy) ** 2 + (x - cx) ** 2 <= r * r)] = i

    # Excel / pandas: the units and the reasons for missing values travel along
    table = fs.object_table(labels, features="area width circularity", spacing=0.2)
    book = os.path.join(folder, "parts.xlsx")
    fs.table_save(table, book)
    back = fs.table_open(book)
    assert np.allclose(back["area"], table["area"], rtol=1e-15) and back["units"] == table["units"]
    print("Excel   :", book, "| area", np.round(back["area"], 2).tolist(), back["units"]["area"])

    # labelling and training tools: what a format cannot hold is said
    found = fs.annotation_make(labels, ["screw", "screw", "screw", "washer"], image="parts.png")
    for form, place in (("coco", "coco.json"), ("cvat", "cvat.xml"), ("yolo", "yolo")):
        path = os.path.join(folder, place)
        done = fs.annotations_write(found, path, format=form)
        kw = {"sizes": labels.shape} if form == "yolo" else {}
        again = fs.annotation_labels(fs.annotations_read(path, format=form, **kw)[0])
        print("%-8s: %5d pixels differ | %s" % (form.upper(), (again != labels).sum(), "; ".join(done["notes"]) or "nothing lost"))
        assert form == "yolo" or np.array_equal(again, labels)

    # a robot: metres, turns as x y z w, one text over a WebSocket (rosbridge)
    pose = {"rotation": np.eye(3), "translation": [150 * 0.2, 75 * 0.2, 400.0]}
    text = fs.ros_text(fs.ros_message(pose, "PoseStamped", frame_id="camera_optical_frame", unit="mm"), "/fullseye/washer")
    got = fs.ros_value(fs.ros_from_text(text))
    assert np.allclose(got["pose"]["translation"], [0.03, 0.015, 0.4])
    print("ROS 2   : %d characters | position %s %s" % (len(text), got["pose"]["translation"].tolist(), got["unit"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
