"""Click one coin in a window, or drag a rectangle over several, and get only these: their mask and their rows of the table.

    python examples/click_select_region.py                    # no window: takes the point (x=212, y=193)
    python examples/click_select_region.py --at 60,120        # another point, written as a window reports it (marked=x,y)
    python examples/click_select_region.py --at 0,90,180,70  # a dragged rectangle (marked=x,y,width,height)
    python examples/click_select_region.py --show --wait 60   # shows the photo and waits up to 60 s for a click on a coin
"""
from __future__ import annotations

import argparse
import time

import numpy as np

import fullseye as fs


def wait_for_mark(seconds):
    """What the person marks in the window "main": ``(x, y)``, ``(x, y, width, height)`` or ``None``."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        for window in fs.windows()["windows"]:
            mark = window.get("marked") or {}
            if window.get("name") == "main" and mark:
                return tuple(mark.get("point") or mark["area"])
        time.sleep(0.3)
    return None


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--at", default="212,193", metavar="X,Y[,W,H]", help="the point or the rectangle, as in marked=...")
    p.add_argument("--show", action="store_true", help="show the photo and the chosen coin in a window")
    p.add_argument("--wait", type=float, default=0.0, metavar="SECONDS", help="with --show: wait for a click")
    args = p.parse_args(argv)
    mark = tuple(float(v) for v in args.at.split(","))

    photo = fs.sample_photo("coins")
    if args.show:
        print(fs.show(photo, title="click one coin", window="main"))
        mark = wait_for_mark(args.wait) or mark

    # The bright parts, numbered. In the upper left corner the ground is bright too: there one part is no single coin.
    coins = fs.run_pipeline(photo, ["otsu", "fill_holes", "opening"]) > 0.5
    labels = fs.ledger.blob_label(coins)

    if len(mark) == 4:
        inside = fs.ledger.blob_select_in(labels, mark)                       # how="touch" also takes those it only touches
        if args.show and inside["found"]:
            print(fs.show(inside["mask"], title="in the rectangle", window="main"))
        table = fs.ledger.blob_features(labels, only=inside["chosen"])
        for number, area in zip(table["label"], table["area"]):
            print("part %d: area %d px" % (number, area))
        assert table["area"].sum() == inside["mask"].sum()
        print("PASS: %d in the rectangle" % table["n"])
        return

    # The coin under the point. x is the column and y the row, always by name.
    x, y = mark
    hit = fs.ledger.blob_select_at(labels, x=x, y=y)
    if not hit["found"]:
        print("no coin at x=%g, y=%g" % (x, y))
        return
    if args.show:
        print(fs.show(hit["mask"], title="the coin at %g,%g" % (x, y), window="main"))

    # The table of features for this coin only; it keeps its number.
    one = fs.ledger.blob_features(labels, only=hit["chosen"])
    direction = fs.angle_wrap(np.degrees(one["angle"][0]), period=180)       # an axis has no front end: -90 to 90 degrees
    print("part %d of %d: area %d px, axis %.1f degrees, %.1f x %.1f px" % (
        one["label"][0], labels.max(), one["area"][0], direction, one["major"][0], one["minor"][0]))

    # The same with a mask, and with outlines instead of pixels.
    part = fs.ledger.region_select_at(coins, x=x, y=y)
    assert np.array_equal(part["mask"], hit["mask"])
    outlines = [[(c0 - 0.5, r0 - 0.5), (c1 - 0.5, r0 - 0.5), (c1 - 0.5, r1 - 0.5), (c0 - 0.5, r1 - 0.5)] for r0, c0, r1, c1 in
                zip(*(fs.ledger.blob_features(labels)[k] for k in ("bbox_r0", "bbox_c0", "bbox_r1", "bbox_c1")))]
    box = fs.polygon_select_at(outlines, x=x, y=y)
    assert fs.points_in_polygon((x, y), box["polygon"]) >= 0 and int(hit["label"]) - 1 in box["indices"]
    assert one["n"] == 1 and one["area"][0] == hit["mask"].sum()
    print("PASS: the click gave one coin, its mask and its row of the table")


if __name__ == "__main__":
    main()
