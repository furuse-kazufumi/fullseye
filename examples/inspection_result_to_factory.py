# -*- coding: utf-8 -*-
"""inspection_result_to_factory — measure a part, judge it, write the result in one form, and hand it to the factory's systems.

    py -3.11 examples/inspection_result_to_factory.py

Three washers: a good one, one with a hole that is too large, and a picture without a part. The results go to MQTT on this PC. Nothing listens there, so they
wait in a folder, and the sender says so; the inspection goes on. The same results go to a CSV file for Excel.
"""
import os
import sys
import tempfile
import warnings

import numpy as np
from scipy.ndimage import binary_fill_holes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import fullseye as fs  # noqa: E402

MM = 0.05                                                           # one pixel
LIMITS = {"outer": {"nominal": 8.0, "tol": 0.1}, "hole": {"nominal": 4.0, "tol": 0.1}}


def washer(hole_mm):
    y, x = np.mgrid[:200, :200]
    r = np.hypot(y - 100, x - 100) * MM
    return ((r <= 4.0) & (r > hole_mm / 2)).astype(float)


def inspect(picture, serial):
    who = dict(part="W-8-4", lot="2026-12-27", serial=serial, device="station 1", pipeline="washer", pipeline_version="1", settings={"mm_per_pixel": MM})
    metal = picture > 0.5
    units = {"outer": "mm", "hole": "mm"}
    if not metal.any():
        return fs.result_make({}, LIMITS, units, refused="no part in the picture", **who)
    filled = binary_fill_holes(metal).sum()                          # the disc without its hole
    return fs.result_make({"outer": 2 * np.sqrt(filled / np.pi) * MM, "hole": 2 * np.sqrt((filled - metal.sum()) / np.pi) * MM}, LIMITS, units, **who)


def main():
    pictures = {"001": washer(4.0), "002": washer(4.6), "003": np.zeros((200, 200))}
    results = [inspect(p, serial) for serial, p in pictures.items()]
    for r in results:
        print(r["part"]["serial"], r["verdict"], [(i["name"], i["value"] and round(i["value"], 3), i["unit"], i["verdict"]) for i in r["items"]], r["reasons"][:1])
    assert [r["verdict"] for r in results] == ["OK", "NG", "unknown"]
    with tempfile.TemporaryDirectory() as d:
        line = fs.ResultSender("mqtt://127.0.0.1:9/line1/results", outbox=os.path.join(d, "outbox"), timeout=1)
        for r in results:
            line.send(r)
        print("all delivered:", line.flush(1.5))
        s = line.status()
        print("waiting:", s["pending"], "| delivering:", s["delivering"])
        assert s["pending"] == 3
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")                         # it warns that three results were not sent, as it should
            line.close(0)
        fs.table_save(fs.result_table(results), os.path.join(d, "results.csv"))
        back = fs.table_open(os.path.join(d, "results.csv"))
        print("rows for Excel:", back["n"], sorted(set(back["part_verdict"])))


if __name__ == "__main__":
    main()
