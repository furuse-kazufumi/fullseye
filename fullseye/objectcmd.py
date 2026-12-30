# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""``fullseye objects FILE``: measure and choose the regions of a picture file from the command line.

One command for what ``object_table``, ``object_select``, ``blob_select_at``, ``blob_select_in`` and ``object_suggest`` do::

    fullseye objects labels.png                                     # the table of all regions
    fullseye objects labels.png --where "area > 200 and circularity > 0.8" --sort -area
    fullseye objects labels.png --at 120,80                         # the region under this point (x,y)
    fullseye objects labels.png --area 10,10,200,100 --touch        # what the rectangle x,y,width,height touches
    fullseye objects mask.png --image photo.png --features "basic gray" --table regions.csv --out kept.png
    fullseye objects labels.png --good 3,5,8 --bad 2,9              # propose a condition
    fullseye objects --items shape --lang ja                        # what the items mean
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import tempfile

import numpy as np

__all__ = ["add_parser", "run"]


def _numbers(count, whole=False):
    def read(text):
        try:
            values = [int(v) if whole else float(v) for v in text.split(",")]
        except ValueError:
            values = []
        if not values or (count and len(values) != count) or not all(math.isfinite(v) for v in values):
            raise argparse.ArgumentTypeError("give %s separated by commas, got %r" % (
                "%d numbers" % count if count else "whole numbers", text))
        return values
    return read


def add_parser(sub) -> None:
    p = sub.add_parser("objects", help="measure and choose the regions of a label image or mask: --where \"area > 200\", --at x,y",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inp", nargs="?", help="label image or mask: .npy, .png, .tif ... (a mask is separated into its pieces first)")
    p.add_argument("--where", default="", metavar="CONDITION", help="keep the regions that satisfy this, e.g. \"area > 200 and circularity > 0.8\"")
    p.add_argument("--at", type=_numbers(2), metavar="X,Y", help="keep the region under this point (column, row)")
    p.add_argument("--area", type=_numbers(4), metavar="X,Y,W,H", help="keep the regions that lie in this rectangle")
    p.add_argument("--touch", action="store_true", help="with --area: also those that it only touches")
    p.add_argument("--features", default="", metavar="ITEMS", help="groups and items to show (basic shape gray color texture moments, or names)")
    p.add_argument("--image", default="", metavar="FILE", help="the picture itself, for grey, colour and texture items")
    p.add_argument("--sort", default=None, metavar="ITEM", help="order of the rows; --sort=-area = largest first")
    p.add_argument("--spacing", type=float, default=None, help="size of a pixel, e.g. in mm")
    kind = p.add_mutually_exclusive_group()
    kind.add_argument("--labels", action="store_true", help="the file is a label image, whatever it looks like")
    kind.add_argument("--threshold", type=float, metavar="T", help="the file is a grey picture: take what is brighter than T (0 to 1)")
    p.add_argument("--connectivity", type=int, choices=(4, 8), default=8, help="for a mask: do corners connect? (default 8 = yes)")
    p.add_argument("--check-connectivity", action="store_true", help="report both counts if corner contacts change them")
    p.add_argument("--full-scale", type=float, help="sensor white level in stored grayscale sample units")
    p.add_argument("--good", type=_numbers(0, True), metavar="N,N", help="with --bad: propose a condition that keeps these regions")
    p.add_argument("--bad", type=_numbers(0, True), metavar="N,N", help="and drops these")
    p.add_argument("--turned", action="store_true", help="with --good and --bad: the parts lie in any direction, use only items that turning does not change")
    p.add_argument("--out", default="", metavar="FILE", help="write the label image of the kept regions, numbers unchanged (.png, .tif or .npy)")
    p.add_argument("--table", default="", metavar="FILE", help="write the table (.csv, or .json)")
    p.add_argument("--limit", type=int, default=20, help="rows to print (default 20; 0 = all)")
    p.add_argument("--json", action="store_true", help="print the answer as JSON")
    p.add_argument("--items", nargs="?", const="", metavar="GROUP", help="list the items with their meaning, and do nothing else")
    p.add_argument("--lang", default="en", help="language of --items: en ja zh tw ko de hi")
    p.set_defaults(fn=run, usage_error=p.error)


def _samples(path: str) -> np.ndarray:
    """The numbers of the file as they are, without scaling."""
    if not os.path.isfile(path):
        raise ValueError("no such file: %s" % path)
    if path.lower().endswith(".npy"):
        return np.load(path, allow_pickle=False)
    try:
        import cv2
        data = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
        if data is not None and data.ndim == 3:
            data = data[:, :, [2, 1, 0]]
    except ImportError:
        from PIL import Image
        with Image.open(path) as picture:
            data = np.asarray(picture)
    if data is None:
        raise ValueError("cannot read a picture from %s" % path)
    return data


def _white(data) -> float:
    """The largest value of the numbers in the file: 1.0 on the scale of --threshold. Asked before a mean turns them into fractions."""
    return float(np.iinfo(data.dtype).max) if data.dtype.kind in "iu" else 1.0


def _to_labels(data: np.ndarray, a, say) -> np.ndarray:
    """The label image that the file holds, or that follows from it; says what was assumed."""
    from blob2d import blob_label
    if data.ndim == 3 and data.shape[-1] in (3, 4) and data.dtype.kind != "b":
        if a.threshold is None and not (data[..., :1] == data[..., 1:3]).all():
            raise ValueError("%s is a colour picture, not a label image: make a mask first, or give --threshold" % a.inp)
        full = _white(data)
        if a.threshold is not None:
            say("RGB to grey for thresholding uses the arithmetic mean of the channels")
        data = data[..., :3].mean(-1) if a.threshold is not None else data[..., 0]
    else:
        full = _white(data)
    if a.threshold is not None:
        if data.ndim != 2:
            raise ValueError("--threshold is for a 2-D picture, this one has %d dimensions" % data.ndim)
        data = data / full > a.threshold
        say("brighter than %g, then separated into pieces" % a.threshold)
    elif data.dtype.kind == "f":
        if not np.array_equal(data, np.round(data)):
            raise ValueError("%s holds fractions, not region numbers: give --threshold to cut a grey picture" % a.inp)
        data = data.astype(np.int64)
    if data.dtype.kind in "iu" and not a.labels:
        values = data[data != 0]
        if not values.size:
            say("the picture is empty")
        elif (values == values[0]).all():
            data = data != 0
            say("a mask (one value besides 0): separated into pieces, connectivity %d; --labels takes it as one region" % a.connectivity)
        else:
            left, right = data[..., :-1], data[..., 1:]
            both = (left != 0) & (right != 0)
            if both.sum() > 100 and (left[both] == right[both]).mean() < 0.5:
                raise ValueError("%s looks like a grey picture (neighbouring pixels differ nearly everywhere), not like a label image: "
                                 "give --threshold, or --labels if it is one" % a.inp)
    if data.dtype == bool:
        if data.ndim == 3:
            if a.check_connectivity:
                raise ValueError("--check-connectivity compares 2-D masks")
            from scipy import ndimage
            return ndimage.label(data, np.ones((3, 3, 3)))[0].astype(np.int32)
        return blob_label(data, a.connectivity, check_connectivity=a.check_connectivity)
    if a.check_connectivity:
        raise ValueError("--check-connectivity requires a binary mask or --threshold")
    return data


def _plain(v):
    if isinstance(v, np.ndarray):
        return [_plain(x) for x in v.tolist()]
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, np.generic):
        v = v.item()
    return None if isinstance(v, float) and not math.isfinite(v) else v


def _cell(v) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "-"
    return "%.5g" % v if isinstance(v, float) else str(v)


def _print_rows(heads, columns, limit) -> None:
    count = len(columns[0])
    shown = count if limit <= 0 else min(count, limit)
    rows = [heads] + [[_cell(c[i].item() if isinstance(c, np.ndarray) and c.dtype != object else c[i]) for c in columns] for i in range(shown)]
    wide = [max(len(r[k]) for r in rows) for k in range(len(heads))]
    for r in rows:
        print("  ".join(t.rjust(w) for t, w in zip(r, wide)))
    if shown < count:
        print("... %d more rows (--limit 0 shows all, --table FILE writes them)" % (count - shown))


def _table_bytes(path, table) -> bytes:
    names = table["columns"]
    if path.lower().endswith(".json"):
        return json.dumps(_plain({"units": table["units"], "notes": table["notes"], **{n: table[n] for n in names}}), ensure_ascii=False).encode("utf-8")
    if not path.lower().endswith(".csv"):
        raise ValueError("--table writes .csv or .json, got %s" % path)
    f = io.StringIO(newline="")
    w = csv.writer(f)
    w.writerow(names)
    w.writerow([table["units"][n] for n in names])
    columns = [table[n].tolist() for n in names]
    w.writerows([["" if v is None or v != v else v for v in row] for row in zip(*columns)])
    return f.getvalue().encode("utf-8-sig")


def _labels_bytes(path, labels) -> bytes:
    if path.lower().endswith(".npy"):
        f = io.BytesIO()
        np.save(f, labels)
        return f.getvalue()
    if labels.ndim != 2:
        raise ValueError("a label volume is written as .npy")
    top = int(labels.max()) if labels.size else 0
    if labels.size and labels.min() < 0:
        raise ValueError("--out: numbers below 0 fit only into .npy")
    if top > 65535 or not path.lower().endswith((".png", ".tif", ".tiff")):
        raise ValueError("--out: numbers up to %d fit into .npy%s" % (top, "" if top > 65535 else ", .png or .tif (16 bit)"))
    data = labels.astype(np.uint16)
    try:
        import cv2
        ok, code = cv2.imencode(os.path.splitext(path)[1], data)
        if not ok:
            raise ValueError("cannot write %s" % path)
        return code.tobytes()
    except ImportError:
        from PIL import Image
        f = io.BytesIO()
        Image.fromarray(data).save(f, "PNG" if path.lower().endswith(".png") else "TIFF")
        return f.getvalue()


def _check_outputs(a) -> None:
    """What can be known before anything is computed: the files of the answer have a folder, and names of their own."""
    named = [(option, path, os.path.normcase(os.path.realpath(path)))
             for option, path in (("the input", a.inp), ("--image", a.image), ("--table", a.table), ("--out", a.out)) if path]
    for option, path, real in named[1:]:
        if not option.startswith(("--table", "--out")):
            continue
        if os.path.isdir(real) or not os.path.isdir(os.path.dirname(real)):
            raise ValueError("%s %s: %s" % (option, path, "this is a folder" if os.path.isdir(real) else "there is no such folder"))
        for other, _path, place in named:
            if place == real and other != option and (other, option) != ("the input", "--out"):
                raise ValueError("%s and %s are the same file: %s" % (other, option, path))


def _write_all(files) -> None:
    """All of ``[(path, bytes), ...]`` or none: first everything beside its place, then the old files aside, then the new ones in. When a
    step fails, the old files come back."""
    staged, aside, done = [], [], []
    try:
        for path, data in files:
            target = os.path.realpath(path)
            handle, temporary = tempfile.mkstemp(prefix=".fullseye-", suffix=os.path.splitext(target)[1], dir=os.path.dirname(target))
            staged.append((temporary, target))
            with os.fdopen(handle, "wb") as f:
                f.write(data)
            _usual_rights(temporary, target)
        for temporary, target in staged:
            if os.path.lexists(target):
                old = temporary + ".old"
                os.rename(target, old)
                aside.append((old, target))
        for temporary, target in staged:
            os.replace(temporary, target)
            done.append(target)
    except BaseException:
        for target in done:
            if target not in [t for _old, t in aside]:
                os.unlink(target)
        for old, target in aside:
            os.replace(old, target)
        raise
    finally:
        for temporary, _target in staged:
            if os.path.exists(temporary):
                os.unlink(temporary)
    for old, _target in aside:
        try:
            os.unlink(old)
        except OSError:                                          # the answer is written; a second name of the old file is no failure
            pass


def _usual_rights(temporary, target) -> None:
    """A temporary file is private; the result has the rights of the file it replaces, or those of any new file."""
    if os.name == "nt":
        return
    from defs_io import _current_umask
    os.chmod(temporary, os.stat(target).st_mode & 0o777 if os.path.exists(target) else 0o666 & ~_current_umask())


def _list_items(a) -> int:
    from objtable import object_items
    found = object_items(a.items or None, lang=a.lang)
    if a.json:
        print(json.dumps(_plain(found), ensure_ascii=False))
        return 0
    for i in range(found["n"]):
        print("%-24s %-8s %-4s %-14s %-8s %s" % (found["name"][i], found["group"][i], found["ndim"][i].replace(" ", "+"), found["unit"][i],
                                                 found["turning"][i], found["definition"][i]))
    return 0


def run(a) -> int:
    try:
        return _list_items(a) if a.items is not None else _run(a)
    except (ValueError, OSError) as e:
        raise SystemExit("objects: %s" % e) from None


def _run(a) -> int:
    from blob2d import blob_select_at, blob_select_in
    from objtable import object_select, object_suggest, object_table
    if not a.inp:
        a.usage_error("the following arguments are required: inp (a label image or mask; or --items)")
    if (a.good is None) != (a.bad is None):
        a.usage_error("--good and --bad belong together")
    if a.turned and a.good is None:
        a.usage_error("--turned belongs to --good and --bad")
    if a.touch and a.area is None:
        a.usage_error("--touch belongs to --area")
    if a.full_scale is not None and (a.where or a.good is not None):
        a.usage_error("--full-scale goes with the grey feature table. Pass --image and --features gray.")
    _check_outputs(a)
    notes: list = []
    from backend_safe import events_since, mark
    from fullseye.misfit import notes as measurement_notes

    start = mark()
    labels = _to_labels(_samples(a.inp), a, notes.append)
    notes.extend(measurement_notes(events_since(start), a.lang))
    picture = _samples(a.image) if a.image else None
    features = a.features or None
    if a.good is not None:
        found = object_suggest(labels, a.good, a.bad, image=picture, features=features, spacing=a.spacing, turned=a.turned or None)
        if a.json:
            print(json.dumps(_plain(found), ensure_ascii=False))
            return 0
        print("condition: %s" % (found["where"] or "none"))
        print("divides the samples: %s%s" % ("yes" if found["separable"] else "no", "" if found["sure"] else ", but it may be chance"))
        for o in found["options"]:
            print("  %-32s gap %.3g x the spread   good %.4g .. %.4g   bad %.4g .. %.4g" % (o["where"], o["margin"], *o["good"], *o["bad"]))
        for n in found["notes"]:
            print("note: %s" % n)
        return 0
    only = None
    if a.at is not None:
        only = blob_select_at(labels, x=a.at[0], y=a.at[1])["chosen"]
    if a.area is not None:
        inside = blob_select_in(labels, a.area, "touch" if a.touch else "inside")["chosen"]
        only = inside if only is None else [n for n in only if n in set(inside)]
    if a.where:
        found = object_select(labels, a.where, image=picture, features=features, spacing=a.spacing, only=only, sort=a.sort)
        table, kept, notes = found["table"], found["regions"], notes + found["notes"]
        total = "%d kept, %d dropped" % (len(found["labels"]), len(found["dropped"]))
    else:
        found = None
        table = object_table(labels, image=picture, features=features or "basic circularity elongation orientation_deg", spacing=a.spacing, only=only, sort=a.sort, full_scale=a.full_scale)
        kept = labels if only is None else np.where(np.isin(labels, table["label"]), labels, 0)
        total = "%d region%s" % (table["n"], "" if table["n"] == 1 else "s")
        notes += table["notes"]
    _write_all([(path, encode(path, what)) for path, encode, what in ((a.table, _table_bytes, table), (a.out, _labels_bytes, kept)) if path])
    if a.json:
        answer = {"labels": table["label"], "table": {n: table[n] for n in table["columns"]}, "units": table["units"], "notes": notes}
        if "saturation" in table:
            answer.update(saturation=table["saturation"], full_scale=table["full_scale"])
        if found is not None:
            answer.update(condition=found["condition"], dropped=found["dropped"], undecided=found["undecided"], reasons=found["reasons"])
        print(json.dumps(_plain(answer), ensure_ascii=False))
        return 0
    if table["n"]:
        _print_rows(list(table["columns"]), [table[n] for n in table["columns"]], a.limit)
    print(total)
    if found is not None and found["reasons"]:
        for number, why in list(found["reasons"].items())[:5]:
            print("dropped %d: %s" % (number, why))
        if len(found["dropped"]) > 5:
            print("... --json gives the reasons for 100 of them")
    for n in notes:
        print("note: %s" % n)
    for path in (a.table, a.out):
        if path:
            print("wrote %s" % path)
    return 0
