"""Measure every part of a photo in one table, keep the parts that satisfy a condition, and let samples propose the condition.

    python examples/object_table_select.py                                          # the coins
    python examples/object_table_select.py --where "area > 1000 then top(mean_gray, 3)"   # the three brightest of the large parts
    python examples/object_table_select.py --show                                   # also shows the kept parts in a window
"""
from __future__ import annotations

import argparse

import numpy as np

import fullseye as fs


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--where", default="area > 1000 and circularity > 0.85 and not touches_border", metavar="CONDITION")
    p.add_argument("--show", action="store_true", help="show the kept parts in a window")
    args = p.parse_args(argv)

    photo = fs.sample_photo("coins")
    labels = fs.ledger.blob_label(fs.run_pipeline(photo, ["otsu", "fill_holes"]) > 0.5)

    # One row per part. A speck of a few pixels has no roundness: its value is missing, and the table says why.
    table = fs.object_table(labels, image=photo, features="area circularity orientation_deg mean_gray", sort="-area")
    print("%d parts; no circularity for %d of them: %s" % (
        table["n"], np.isnan(table["circularity"]).sum(), table["missing"]["circularity"][0]["reason"]))

    # Only what the condition names is measured, the cheap items first. The numbers of the parts stay as they are.
    kept = fs.object_select(labels, args.where, image=photo, features="mean_gray", sort="-area")
    print("%s: %d kept, %d dropped" % (kept["condition"], len(kept["labels"]), len(kept["dropped"])))
    for number, area in list(zip(kept["table"]["label"], kept["table"]["area"]))[:3]:
        print("  part %d: %d px" % (number, area))
    for number, why in [(n, w) for n, w in kept["reasons"].items() if not w.startswith("area")][:3]:
        print("  part %d is dropped: %s" % (number, why))
    if args.show and kept["found"]:
        print(fs.show(np.where(kept["regions"] > 0, photo, 0.0), title=args.where, window="main"))

    # The other way round: name good and bad parts and get a condition, with a word on how far to trust it.
    coins = fs.object_select(labels, "area > 1000 and circularity > 0.85")["labels"]
    specks = fs.object_select(labels, "area < 200")["labels"]
    many = fs.object_suggest(labels, coins[:8], specks[:8], features="area width height")
    few = fs.object_suggest(labels, coins[:2], specks[:2], features="area width height")
    print("8 + 8 samples: %s (%s)" % (many["where"], "certain enough" if many["sure"] else many["notes"][-1]))
    print("2 + 2 samples: %s (%s)" % (few["where"], "certain enough" if few["sure"] else few["notes"][-1]))
    again = fs.object_select(labels, many["where"])["labels"]
    assert set(coins[:8].tolist()) <= set(again.tolist()) and not set(specks[:8].tolist()) & set(again.tolist())
    assert many["sure"] and not few["sure"]
    print("PASS: the proposed condition keeps the good samples and drops the bad ones")


if __name__ == "__main__":
    main()
