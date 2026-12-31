# -*- coding: utf-8 -*-
"""bridge_regions — regions with their classes, to and from the files of labelling and training tools (COCO, YOLO, CVAT).

The form in the middle is an *annotation*: one picture and what was found in it. Every format is only read into it and written
from it; there is no way from one format straight to another::

    {"image":   "part_01.png"        name of the picture
     "size":    (H, W)               rows, columns
     "regions": realrun.RunFamily    the pixels, exact; they may overlap. Goes into object_table, object_select, ...
     "classes": ["dent", "scratch"]  one per region
     "scores":  (N,) or None         0..1
     "numbers": (N,)                 the number each region had where it came from
     "notes":   [str]}               what was left out or changed on the way

Region ``i`` is number ``i + 1`` in a table made from ``regions``.

* :func:`annotation_make` — from a label image or masks; :func:`annotation_labels` — back to a label image.
* :func:`annotations_write` / :func:`annotations_read` — the files.

Places: pixel (row 0, column 0) is the square from 0 to 1 in x and y. An outline runs along the edges of the pixels, and a pixel belongs
to an outline when its centre (column + 0.5, row + 0.5) is inside. So a region without holes comes back from an outline pixel by pixel.
"""
from __future__ import annotations

import html
import json
import os
import re
import tempfile
import unicodedata
from typing import Any, Mapping, Optional, Sequence

import numpy as np

__all__ = ["annotation_make", "annotation_labels", "annotations_write", "annotations_read", "ANNOTATION_FORMATS"]

ANNOTATION_FORMATS: tuple[str, ...] = ("coco", "coco-outline", "yolo", "yolo-box", "cvat")
_MAX_SIDE = 1 << 20


# --------------------------------------------------------------------------- #
# The form in the middle                                                       #
# --------------------------------------------------------------------------- #
def _family(runs: list, size: tuple):
    """A RunFamily of regions given as (rows, starts, ends), ends not included."""
    from realrun import RunFamily
    from realrun.runset import RunSet
    extent = ((0, size[0]), (0, size[1]))
    if not runs:
        return RunFamily.empty(0, 2, extent=extent)
    return RunFamily.from_runsets([RunSet.from_rows(y, a, b, extent=extent) for y, a, b in runs])


def _size(op, size):
    try:
        h, w = (int(v) for v in size)
    except (TypeError, ValueError):
        raise ValueError("%s: size must be (rows, columns), got %r" % (op, size)) from None
    if not (0 < h <= _MAX_SIDE and 0 < w <= _MAX_SIDE):
        raise ValueError("%s: size must be (rows, columns) between 1 and %d, got %r" % (op, _MAX_SIDE, size))
    return h, w


def _annotation(image, size, runs, classes, scores, numbers, notes) -> dict:
    return {"image": image, "size": size, "regions": _family(runs, size), "classes": list(classes),
            "scores": None if scores is None else np.asarray(scores, np.float64), "numbers": np.asarray(numbers, np.int64),
            "notes": list(dict.fromkeys(notes))}


def annotation_make(regions: Any, classes: Any, *, image: str, scores: Any = None) -> dict:
    """Put regions, their classes and the name of the picture together, ready for :func:`annotations_write`.

    Parameters
    ----------
    regions : array_like
        A label image (0 = background), a list of masks, or a ``realrun.RunFamily``; what :func:`object_table` takes, in 2-D.
    classes : str, list or dict
        One name for all; one name per region in the order of their numbers; or ``{number: name}``.
    image : str
        File name of the picture, as the other tool knows it.
    scores : list or dict, optional
        How sure a detector was, 0 to 1, in the same way.

    Returns
    -------
    dict
        The annotation: ``image``, ``size``, ``regions``, ``classes``, ``scores``, ``numbers``, ``notes``. No region (``regions`` with 0
        regions) gives an annotation without regions (reason: a good part is a training picture, too).

    Examples
    --------
    >>> import numpy as np
    >>> lab = np.zeros((20, 30), int); lab[2:6, 3:9] = 1; lab[10:12, 5:25] = 4
    >>> a = annotation_make(lab, {1: "dent", 4: "scratch"}, image="part_01.png")
    >>> a["classes"], a["numbers"].tolist(), a["size"]
    (['dent', 'scratch'], [1, 4], (20, 30))
    """
    op = "annotation_make"
    from objruns import regions_as_runs
    r = regions_as_runs(regions, op)
    if r.ndim != 2:
        raise ValueError("%s: regions of a picture are 2-D, got %d dimensions" % (op, r.ndim))
    if not isinstance(image, str) or not image.strip() or not image.isprintable():
        raise ValueError("%s: image must be the file name of the picture, got %r" % (op, image))
    numbers = np.asarray(r.labels, np.int64)

    def each(what, given):
        if isinstance(given, Mapping):
            lack = [int(n) for n in numbers if int(n) not in given]
            if lack:
                raise ValueError("%s: %s has nothing for the regions %s" % (op, what, lack[:8]))
            return [given[int(n)] for n in numbers]
        given = list(given)
        if len(given) != r.n:
            raise ValueError("%s: %d %s for %d regions (an empty mask is not a region)" % (op, len(given), what, r.n))
        return given
    names = [classes] * r.n if isinstance(classes, str) else each("classes", classes)
    for c in names:
        _class_name(op, c)
    sure = None if scores is None else np.asarray(each("scores", scores), np.float64)
    if sure is not None and not ((sure >= 0) & (sure <= 1)).all():
        raise ValueError("%s: scores must be between 0 and 1" % op)
    cut = np.append(r.first, len(r.y)) if r.n else np.zeros(1, int)
    runs = [(r.y[a:b], r.start[a:b], r.end[a:b]) for a, b in zip(cut[:-1], cut[1:])]
    return _annotation(image, _size(op, r.shape), runs, names, sure, numbers, [])


def _class_name(op, c):
    if not isinstance(c, str) or not c.strip() or not c.isprintable():
        raise ValueError("%s: a class is a text such as 'dent', got %r" % (op, c))
    return c


def _checked(op, a):
    if not isinstance(a, Mapping) or not {"image", "size", "regions", "classes"} <= set(a):
        raise ValueError("%s: an annotation is what annotation_make or annotations_read returns" % op)
    size, n = _size(op, a["size"]), len(a["regions"])
    if len(a["classes"]) != n or (a.get("scores") is not None and len(a["scores"]) != n):
        raise ValueError("%s: %s has %d regions but %d classes; take the same ones from both" % (op, a["image"], n, len(a["classes"])))
    from objruns import regions_as_runs
    r = regions_as_runs(a["regions"], op)
    if r.n != n:
        raise ValueError("%s: %d regions of %s have no pixel" % (op, n - r.n, a["image"]))
    if tuple(r.shape) != size:
        raise ValueError("%s: the regions of %s belong to a picture of %s, not %s" % (op, a["image"], r.shape, size))
    for c in a["classes"]:
        _class_name(op, c)
    cut = np.append(r.first, len(r.y)) if n else np.zeros(1, int)
    return size, [(np.asarray(r.y[i:j], np.int64), np.asarray(r.start[i:j], np.int64), np.asarray(r.end[i:j], np.int64))
                  for i, j in zip(cut[:-1], cut[1:])]


def annotation_labels(annotation: Any) -> np.ndarray:
    """The regions of an annotation as a label image; region ``i`` gets ``i + 1``.

    Parameters
    ----------
    annotation : dict
        From :func:`annotation_make` or :func:`annotations_read`.

    Returns
    -------
    ndarray
        int32 ``(H, W)``. Regions that overlap are refused, as a pixel has one number only; ``annotation["regions"]`` keeps them.

    Examples
    --------
    >>> import numpy as np
    >>> lab = np.zeros((4, 6), int); lab[1:3, 1:4] = 7
    >>> annotation_labels(annotation_make(lab, "dent", image="a.png")).max()
    np.int32(1)
    """
    op = "annotation_labels"
    size, runs = _checked(op, annotation)
    out = np.zeros(size[0] * size[1], np.int32)
    for i, (y, a, b) in enumerate(runs):
        at = _pixels(y * size[1] + a, b - a)
        if out[at].any():
            raise ValueError("%s: region %d overlaps region %d; a label image holds one number per pixel. "
                             "annotation['regions'] keeps both" % (op, i + 1, int(out[at].max())))
        out[at] = i + 1
    return out.reshape(size)


def _pixels(first, count):
    last = np.cumsum(count)
    return np.arange(int(last[-1]) if len(last) else 0) + np.repeat(first - last + count, count)


# --------------------------------------------------------------------------- #
# Runs <-> counts and outlines                                                 #
# --------------------------------------------------------------------------- #
def _crop(run):
    """(mask, top, left) of the smallest box around the region."""
    y, a, b = run
    top, left = int(y.min()), int(a.min())
    h, w = int(y.max()) + 1 - top, int(b.max()) - left
    m = np.zeros(h * w, bool)
    m[_pixels((y - top) * w + a - left, b - a)] = True
    return m.reshape(h, w), top, left


def _counts(first, last, total):
    """Counts of a run-length code that starts with the background, from sorted runs in a line of *total* pixels."""
    if not len(first):
        return [int(total)]
    new = np.append(True, first[1:] != last[:-1])                                             # runs that touch are one
    first, last = first[new], last[np.append(np.flatnonzero(new)[1:] - 1, len(last) - 1)]
    edge = np.empty(2 * len(first) + 1, np.int64)
    edge[0], edge[1::2], edge[2::2] = 0, first, last
    out = np.diff(edge)
    return out.tolist() + ([int(total - last[-1])] if total > last[-1] else [])


def _runs_of(flat_first, flat_last, width):
    """Rows, starts, ends of runs in a flat line that is *width* long per row; a run may go over several rows."""
    r0, r1 = flat_first // width, (flat_last - 1) // width
    row = _pixels(r0, r1 - r0 + 1)
    line = np.repeat(np.arange(len(flat_first)), r1 - r0 + 1)
    return row, np.maximum(flat_first[line], row * width) - row * width, np.minimum(flat_last[line], (row + 1) * width) - row * width


def _from_counts(op, counts, across, along, where):
    """Runs (row, start, end) of counts that go along rows of length *along*; *across* rows."""
    c = np.asarray(counts)
    if c.ndim != 1 or c.dtype.kind not in "iu" or (len(c) and c.min() < 0) or int(c.sum()) != across * along:
        raise ValueError("%s: the run-length code of %s does not add up to its %d x %d pixels" % (op, where, across, along))
    edge = np.cumsum(c.astype(np.int64))
    first, last = edge[0::2], edge[1::2]
    first = first[:len(last)]
    keep = last > first
    return _runs_of(first[keep], last[keep], along)


def _turned(cols, a, b, size):
    """Runs along columns -> runs along rows."""
    if not len(cols):
        return cols, a, b
    m, left, top = _crop((cols, a, b))                                                        # its rows are columns
    m = np.pad(m.T, ((0, 0), (1, 1)))
    step = np.diff(m.astype(np.int8), axis=1)
    y, s = np.nonzero(step == 1)
    return y + top, s + left, np.nonzero(step == -1)[1] + left


def _uncompress(op, text, where):
    """The counts of the compressed code of COCO (six bits per character, differences from the third count on)."""
    out, at = [], 0
    try:
        data = text.encode("ascii") if isinstance(text, str) else bytes(text)
        while at < len(data):
            x = k = 0
            more = True
            while more:
                c = data[at] - 48
                if not 0 <= c < 64 or k > 12:
                    raise ValueError
                x |= (c & 31) << (5 * k)
                more = bool(c & 32)
                at, k = at + 1, k + 1
                if not more and c & 16:
                    x |= -1 << (5 * k)
            out.append(x + out[-2] if len(out) > 2 else x)
    except (ValueError, IndexError, UnicodeEncodeError):
        raise ValueError("%s: the compressed run-length code of %s is damaged" % (op, where)) from None
    return out


def _outlines(mask):
    """Closed outlines along the pixel edges, x y, corners only: (outer outlines, number of holes). Pixels that touch at a corner join."""
    p = np.pad(mask, 1)
    h, w = p.shape
    step = {}                                                                                # vertex -> next vertices, inside on the right
    y, x = np.nonzero(p[1:] & ~p[:-1])                                                        # top edges, to the right
    top = list(zip((y + 1).tolist(), x.tolist()))
    for a, b in top:
        step.setdefault((a, b), []).append((a, b + 1))
    y, x = np.nonzero(p[:-1] & ~p[1:])                                                        # bottom edges, to the left
    for a, b in zip((y + 1).tolist(), x.tolist()):
        step.setdefault((a, b + 1), []).append((a, b))
    y, x = np.nonzero(p[:, 1:] & ~p[:, :-1])                                                  # left edges, up
    for a, b in zip(y.tolist(), (x + 1).tolist()):
        step.setdefault((a + 1, b), []).append((a, b))
    y, x = np.nonzero(p[:, :-1] & ~p[:, 1:])                                                  # right edges, down
    for a, b in zip(y.tolist(), (x + 1).tolist()):
        step.setdefault((a, b), []).append((a + 1, b))
    outer, holes = [], 0
    for start in top:
        if (start[0], start[1] + 1) not in step.get(start, ()):
            continue
        at, way, loop, area = start, (0, 1), [], 0
        while True:
            ends = step[at]
            if len(ends) > 1:                                                                # a corner where two pixels touch: turn left, so they join
                left = (at[0] - way[1], at[1] + way[0])
                to = left if left in ends else ends[0]
            else:
                to = ends[0]
            ends.remove(to)
            if not ends:
                del step[at]
            new = (to[0] - at[0], to[1] - at[1])
            if new != way or not loop:
                loop.append(at)
            area += at[1] * to[0] - to[1] * at[0]
            at, way = to, new
            if at == start and at not in step:
                break
        if area > 0:
            outer.append(np.array(loop, np.int64)[:, ::-1] - 1)
        else:
            holes += 1
    return outer, holes


def _fill(polygons, size):
    """Pixels whose centre is inside one of the outlines (even-odd inside each), as runs; what lies outside the picture is cut."""
    h, w = size
    rows, firsts, lasts = [], [], []
    for p in polygons:
        q = np.roll(p, -1, axis=0)
        up = p[:, 1] > q[:, 1]
        x0, y0, x1, y1 = (np.where(up, b, a) for a, b in ((p[:, 0], q[:, 0]), (p[:, 1], q[:, 1]), (q[:, 0], p[:, 0]), (q[:, 1], p[:, 1])))
        lo = np.clip(np.ceil(y0 - 0.5), 0, h).astype(np.int64)
        hi = np.clip(np.ceil(y1 - 0.5), 0, h).astype(np.int64)
        n = np.maximum(hi - lo, 0)
        row, edge = _pixels(lo, n), np.repeat(np.arange(len(p)), n)
        x = x0[edge] + (row + 0.5 - y0[edge]) * ((x1 - x0)[edge] / np.where(y1 > y0, y1 - y0, 1)[edge])
        order = np.lexsort((x, row))
        row, col = row[order], np.clip(np.ceil(x[order] - 0.5), 0, w).astype(np.int64)
        a, b = col[0::2], col[1::2]
        keep = b > a
        rows.append(row[0::2][keep])
        firsts.append(a[keep])
        lasts.append(b[keep])
    return np.concatenate(rows), np.concatenate(firsts), np.concatenate(lasts)


def _box_runs(op, x0, y0, x1, y1, size, where):
    if not all(np.isfinite(v) for v in (x0, y0, x1, y1)) or x1 < x0 or y1 < y0:
        raise ValueError("%s: the box of %s is not a box" % (op, where))
    return _fill([np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], float)], size)


# --------------------------------------------------------------------------- #
# Writing                                                                      #
# --------------------------------------------------------------------------- #
def annotations_write(annotations: Any, path: str, *, format: str, class_names: Optional[Sequence[str]] = None) -> dict:
    """Write regions and classes of one or many pictures as COCO, YOLO or CVAT.

    Parameters
    ----------
    annotations : dict or list
        One annotation (:func:`annotation_make`, :func:`annotations_read`) or a list, one per picture.
    path : str
        The ``.json`` file for COCO, the ``.xml`` file for CVAT, a folder for YOLO (``labels/<picture>.txt`` and ``data.yaml`` go there).
    format : {"coco", "coco-outline", "yolo", "yolo-box", "cvat"}
        ``"coco"`` and ``"cvat"`` hold the exact pixels, holes and pieces included. ``"coco-outline"`` and ``"yolo"`` hold outlines: a hole
        is filled. ``"yolo-box"`` holds a box only.
    class_names : list of str, optional
        All classes in the order of their numbers. Give the list of your training set: a number is all that YOLO writes. Default:
        the classes that occur, sorted by name.

    Returns
    -------
    dict
        ``files``, ``class_names``, ``regions`` (how many) and ``notes``: everything that the format could not hold, with numbers.

    Notes
    -----
    Numbers of classes start at 0 for YOLO and at 1 for COCO. YOLO divides x and y by the width and height of the picture. In YOLO
    a region of several pieces becomes one line per piece, which is counted as several objects. Pictures whose label files would be one file in
    this folder (``part.png`` and ``PART.png`` on Windows) are refused before anything is written.

    An outline runs along the edges of the pixels, so its box is exact. Tools that paint outlines with OpenCV (``cv2.fillPoly``:
    Ultralytics, supervision) also paint the line itself: there a region is one pixel larger to the right and below. That matters
    for regions of a few pixels; COCO and CVAT masks do not have it.

    Examples
    --------
        >>> import numpy as np
        >>> lab = np.zeros((20, 30), int); lab[2:6, 3:9] = 1
        >>> a = annotation_make(lab, "dent", image="part_01.png")
        >>> annotations_write(a, "train.json", format="coco")["class_names"]
        ['dent']
    """
    from argcheck import check_path_order

    check_path_order("annotations_write", path, annotations, "annotations", path_first=False, more=", format=...")
    op = "annotations_write"
    if format not in ANNOTATION_FORMATS:
        raise ValueError("%s: format must be one of %s, got %r" % (op, ", ".join(ANNOTATION_FORMATS), format))
    sets = [annotations] if isinstance(annotations, Mapping) else list(annotations)
    checked = [_checked(op, a) for a in sets]
    seen = [a["image"] for a in sets]
    if len(set(seen)) != len(seen):
        raise ValueError("%s: the picture %r comes twice" % (op, next(v for v in seen if seen.count(v) > 1)))
    used = sorted({c for a in sets for c in a["classes"]})
    names = used if class_names is None else [_class_name(op, c) for c in class_names]
    if len(set(names)) != len(names) or not set(used) <= set(names):
        raise ValueError("%s: class_names must be all different and hold %s" % (op, used))
    path, tell = os.fspath(path), {}

    def lost(what, n=1):
        tell[what] = tell.get(what, 0) + n
    if format.startswith("yolo"):
        files = _write_yolo(op, sets, checked, path, names, format == "yolo-box", lost)
    elif format == "cvat":
        files = _write_cvat(op, sets, checked, path, names, lost)
    else:
        files = _write_coco(op, sets, checked, path, names, format == "coco-outline", lost)
    return {"files": files, "class_names": names, "regions": sum(len(r) for _, r in checked),
            "notes": ["%d %s" % (n, what) for what, n in tell.items()]}


def _put_text(path, text):
    from defs_io import atomic_write

    def put(tmp):
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    atomic_write(path, put, suffix=os.path.splitext(path)[1])


def _outlined(run, lost):
    mask, top, left = _crop(run)
    outer, holes = _outlines(mask)
    if holes:
        lost("holes were filled: an outline cannot hold them", holes)
    return [p + (left, top) for p in outer]


def _write_coco(op, sets, checked, path, names, outline, lost):
    images, rows = [], []
    for i, (a, (size, runs)) in enumerate(zip(sets, checked), 1):
        h, w = size
        images.append({"id": i, "file_name": a["image"], "height": h, "width": w})
        for k, run in enumerate(runs):
            y, s, e = run
            if outline:
                shape = [p.ravel().tolist() for p in _outlined(run, lost)]
            else:
                m, top, left = _crop(run)
                step = np.diff(np.pad(m.T, ((0, 0), (1, 1))).astype(np.int8), axis=1)
                c, b0 = np.nonzero(step == 1)
                first, last = (c + left) * h + b0 + top, (c + left) * h + np.nonzero(step == -1)[1] + top
                shape = {"size": [h, w], "counts": _counts(first, last, h * w)}
            x0, y0 = int(s.min()), int(y.min())
            row = {"id": len(rows) + 1, "image_id": i, "category_id": names.index(a["classes"][k]) + 1, "segmentation": shape,
                   "area": int((e - s).sum()), "bbox": [x0, y0, int(e.max()) - x0, int(y.max()) + 1 - y0], "iscrowd": 0}
            if a.get("scores") is not None:
                row["score"] = float(a["scores"][k])
            rows.append(row)
    _put_text(path, json.dumps({"info": {"description": "written by Fullseye"}, "licenses": [], "images": images, "annotations": rows,
                                "categories": [{"id": i, "name": c, "supercategory": ""} for i, c in enumerate(names, 1)]},
                               ensure_ascii=False, allow_nan=False))
    return [path]


def _stem(name):
    return os.path.splitext(re.split(r"[\\/]", name)[-1])[0]


def _one_file_each(op, stems, folder):
    """Refuse names that are one file in this folder. Whether ``part`` and ``PART`` are depends on the disk, so it is tried out there."""
    alike: dict = {}
    for s in stems:
        alike.setdefault(unicodedata.normalize("NFKC", s).casefold(), []).append(s)
    alike = {k: v for k, v in alike.items() if len(v) > 1}
    if not alike:
        return
    with tempfile.TemporaryDirectory(prefix=".fullseye-names-", dir=folder) as trial:
        for group in alike.values():
            for i, s in enumerate(group):
                try:
                    open(os.path.join(trial, s + ".txt"), "x").close()
                except FileExistsError:
                    raise ValueError("%s: the pictures %s would share one label file in this folder, which does not tell their names apart; rename one"
                                     % (op, " and ".join(map(repr, group[:i + 1])))) from None


def _write_yolo(op, sets, checked, path, names, boxes, lost):
    stems = [_stem(a["image"]) for a in sets]
    twice = [s for s in stems if stems.count(s) > 1]
    if twice or not all(s.strip(". ") for s in stems):
        raise ValueError("%s: YOLO names a file after the picture without its folder and ending; %r is not usable or comes twice"
                         % (op, (twice or stems)[0]))
    colon = next((s for s in stems if ":" in s), None) if os.name == "nt" else None
    if colon is not None:                                                                  # Windows would write into a hidden stream of another file
        raise ValueError("%s: %r cannot be the name of a file on Windows" % (op, colon))
    os.makedirs(os.path.join(path, "labels"), exist_ok=True)
    _one_file_each(op, stems, os.path.join(path, "labels"))
    files = []
    for a, stem, ((h, w), runs) in zip(sets, stems, checked):
        lines = []
        if a.get("scores") is not None and runs:
            lost("scores were left out", len(runs))
        for c, run in zip(a["classes"], runs):
            k = names.index(c)
            if boxes:
                y, s, e = run
                x0, x1, y0, y1 = int(s.min()), int(e.max()), int(y.min()), int(y.max()) + 1
                if int((e - s).sum()) != (x1 - x0) * (y1 - y0):
                    lost("regions are only their box now")
                lines.append("%d %.17g %.17g %.17g %.17g" % (k, (x0 + x1) / 2 / w, (y0 + y1) / 2 / h, (x1 - x0) / w, (y1 - y0) / h))
                continue
            parts = _outlined(run, lost)
            if len(parts) > 1:
                lost("regions of several pieces became one line per piece")
            lines += ["%d " % k + " ".join("%.17g" % v for v in (p / (w, h)).ravel()) for p in parts]
        file = os.path.join(path, "labels", stem + ".txt")
        _put_text(file, "".join(v + "\n" for v in lines))
        files.append(file)
    if not boxes and any(runs for _, runs in checked):
        lost("file(s) hold outlines: tools that paint them with OpenCV make each region 1 pixel larger to the right and below", len(sets))
    lost("size(s) of a picture are not in the files: annotations_read needs the pictures or sizes=", len(sets))
    file = os.path.join(path, "data.yaml")
    _put_text(file, "path: .\ntrain: images\nval: images\nnames:\n" +
              "".join("  %d: %s\n" % (i, json.dumps(c, ensure_ascii=False)) for i, c in enumerate(names)))
    return files + [file]


def _write_cvat(op, sets, checked, path, names, lost):
    out = ['<?xml version="1.0" encoding="utf-8"?>', "<annotations>", "  <version>1.1</version>", "  <meta><task><labels>"]
    out += ["    <label><name>%s</name><attributes></attributes></label>" % html.escape(c) for c in names]
    out.append("  </labels></task></meta>")
    for i, (a, (size, runs)) in enumerate(zip(sets, checked)):
        if a.get("scores") is not None and runs:
            lost("scores were left out", len(runs))
        out.append('  <image id="%d" name="%s" width="%d" height="%d">' % (i, html.escape(a["image"]), size[1], size[0]))
        for c, run in zip(a["classes"], runs):
            y, s, e = run
            top, left, h, w = int(y.min()), int(s.min()), int(np.ptp(y)) + 1, int(e.max() - s.min())
            at = (y - top) * w - left
            out.append('    <mask label="%s" source="auto" occluded="0" rle="%s" left="%d" top="%d" width="%d" height="%d" z_order="0"></mask>'
                       % (html.escape(c), ", ".join(map(str, _counts(at + s, at + e, h * w))), left, top, w, h))
        out.append("  </image>")
    _put_text(path, "\n".join(out + ["</annotations>", ""]))
    return [path]


# --------------------------------------------------------------------------- #
# Reading                                                                      #
# --------------------------------------------------------------------------- #
def annotations_read(path: str, *, format: str, sizes: Any = None, class_names: Optional[Sequence[str]] = None) -> list:
    """Read regions and classes from the files of a labelling tool or a training set.

    Parameters
    ----------
    path : str
        COCO: the ``.json`` file. CVAT: the ``.xml`` file ("CVAT for images 1.1"). YOLO: the folder with ``labels`` and ``data.yaml``,
        or one ``.txt`` file.
    format : {"coco", "yolo", "cvat"}
        Outlines, masks and boxes are told apart in the file. A box becomes the region of its pixels, and a note says so.
    sizes : tuple or dict, optional
        YOLO only, which does not say how large a picture is: ``(rows, columns)`` for all, or ``{file name without ending: (rows, columns)}``.
        Not needed when the pictures are in ``images`` next to ``labels``.
    class_names : list of str, optional
        YOLO only: the classes in the order of their numbers, when there is no ``data.yaml``.

    Returns
    -------
    list of dict
        One annotation per picture, see :func:`annotation_make`; pictures without regions included. ``notes`` names what was not taken
        over: keypoints, lines, attributes, regions without a pixel.

    Notes
    -----
    An outline is filled by the centres of the pixels. ``pycocotools`` rounds outlines in its own way, so a slanted outline can differ from it
    by pixels on the rim; masks are the same in both.

    Examples
    --------
        >>> import numpy as np
        >>> lab = np.zeros((20, 30), int); lab[2:6, 3:9] = 1
        >>> done = annotations_write(annotation_make(lab, "dent", image="part_01.png"), "train.json", format="coco")
        >>> back = annotations_read("train.json", format="coco")[0]
        >>> back["classes"], bool((annotation_labels(back) == lab).all())
        (['dent'], True)
    """
    op, path = "annotations_read", os.fspath(path)
    kind = {"coco-outline": "coco", "yolo-box": "yolo"}.get(format, format)
    if kind not in ("coco", "yolo", "cvat"):
        raise ValueError("%s: format must be 'coco', 'yolo' or 'cvat', got %r" % (op, format))
    if kind != "yolo" and (sizes is not None or class_names is not None):
        raise ValueError("%s: sizes and class_names are for YOLO; a %s file has them inside" % (op, kind.upper()))
    if kind == "coco":
        return _read_coco(op, path)
    return _read_cvat(op, path) if kind == "cvat" else _read_yolo(op, path, sizes, class_names)


class _Page:
    """What is collected for one picture."""

    def __init__(self, image, size):
        self.image, self.size = image, size
        self.runs, self.classes, self.scores, self.numbers, self.tell = [], [], [], [], {}

    def note(self, what):
        self.tell[what] = self.tell.get(what, 0) + 1

    def add(self, runs, name, number, score=None):
        if not len(runs[0]):
            return self.note("regions without a pixel were left out")
        self.runs.append(runs)
        self.classes.append(name)
        self.numbers.append(number)
        self.scores.append(score)

    def done(self):
        some = [s is not None for s in self.scores]
        if any(some) and not all(some):
            self.tell["regions had no score; the scores of all were left out"] = some.count(False)
        return _annotation(self.image, self.size, self.runs, self.classes, self.scores if some and all(some) else None, self.numbers,
                           ["%d %s" % (n, what) for what, n in self.tell.items()])


def _polygon(op, values, where):
    p = np.asarray(values, np.float64)
    if p.ndim != 1 or len(p) < 6 or len(p) % 2 or not np.isfinite(p).all():
        raise ValueError("%s: an outline of %s needs three or more points x y, got %d numbers" % (op, where, p.size))
    return p.reshape(-1, 2)


def _read_coco(op, path):
    with open(path, encoding="utf-8-sig") as f:
        d = json.load(f)
    if not isinstance(d, dict) or not {"images", "annotations", "categories"} <= set(d):
        raise ValueError("%s: a COCO file has images, annotations and categories; a list of results alone lacks the sizes and names" % op)
    try:
        names = {c["id"]: _class_name(op, c["name"]) for c in d["categories"]}
        pages = {m["id"]: _Page(str(m["file_name"]), _size(op, (m["height"], m["width"]))) for m in d["images"]}
        for r in d["annotations"]:
            where = "annotation %r" % r.get("id")
            if r["image_id"] not in pages or r["category_id"] not in names:
                raise ValueError("%s: %s names a picture or a category that is not in the file" % (op, where))
            page, seg = pages[r["image_id"]], r.get("segmentation")
            h, w = page.size
            if isinstance(seg, dict):
                if [int(v) for v in seg["size"]] != [h, w]:
                    raise ValueError("%s: the mask of %s is %s, its picture %s" % (op, where, seg["size"], [h, w]))
                counts = seg["counts"] if isinstance(seg["counts"], list) else _uncompress(op, seg["counts"], where)
                runs = _turned(*_from_counts(op, counts, w, h, where), page.size)
            elif seg:
                runs = _fill([_polygon(op, p, where) for p in seg], page.size)
            elif r.get("bbox"):
                x, y, bw, bh = (float(v) for v in r["bbox"])
                runs = _box_runs(op, x, y, x + bw, y + bh, page.size, where)
                page.note("regions are boxes: the file has no outline for them")
            else:
                page.note("annotations without outline and box were left out")
                continue
            if r.get("iscrowd"):
                page.note("regions are marked as a group of objects (iscrowd), which is not kept")
            if r.get("keypoints"):
                page.note("sets of keypoints were left out")
            page.add(runs, names[r["category_id"]], int(r.get("id", len(page.runs) + 1)), r.get("score"))
    except (KeyError, TypeError) as exc:
        raise ValueError("%s: %s is not a COCO file of objects: %s %s" % (op, path, type(exc).__name__, exc)) from exc
    return [p.done() for p in pages.values()]


def _read_cvat(op, path):
    from safe_xml import safe_xml_parse
    from pathlib import Path
    root = safe_xml_parse(Path(path))
    root = root.getroot() if hasattr(root, "getroot") else root
    if root.tag != "annotations" or (root.find("image") is None and root.find("track") is not None):
        raise ValueError("%s: this is not 'CVAT for images 1.1' (a video has its regions in tracks); choose that format in CVAT" % op)
    out = []
    try:
        for m in root.findall("image"):
            page = _Page(m.attrib["name"], _size(op, (m.attrib["height"], m.attrib["width"])))
            for k, e in enumerate(m, 1):
                g, where = e.attrib, "%s %d in %s" % (e.tag, k, m.attrib["name"])
                if e.tag == "mask":
                    left, top, w, h = (int(g[v]) for v in ("left", "top", "width", "height"))
                    if min(left, top) < 0 or min(w, h) < 1 or left + w > page.size[1] or top + h > page.size[0]:
                        raise ValueError("%s: %s reaches beyond its picture" % (op, where))
                    y, a, b = _from_counts(op, [int(v) for v in g["rle"].split(",")], h, w, where)
                    runs = (y + top, a + left, b + left)
                elif e.tag == "polygon":
                    runs = _fill([_polygon(op, [float(v) for v in re.split("[,;]", g["points"])], where)], page.size)
                elif e.tag == "box" and float(g.get("rotation", 0)) == 0:
                    runs = _box_runs(op, *(float(g[v]) for v in ("xtl", "ytl", "xbr", "ybr")), page.size, where)
                    page.note("regions are boxes: the file has no outline for them")
                else:
                    page.note("shapes %r were left out" % ("turned box" if e.tag == "box" else e.tag))
                    continue
                if len(e):
                    page.note("regions had attributes, which were left out")
                page.add(runs, _class_name(op, g["label"]), k)
            out.append(page.done())
    except (KeyError, ValueError) as exc:
        if isinstance(exc, ValueError) and str(exc).startswith(op):
            raise
        raise ValueError("%s: %s is not 'CVAT for images 1.1': %s %s" % (op, path, type(exc).__name__, exc)) from exc
    return out


def _yaml_names(op, path):
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    if re.search(r"^kpt_shape\s*:", text, re.M):
        raise ValueError("%s: this YOLO set holds keypoints, which are not regions" % op)
    try:
        import yaml
        names = (yaml.safe_load(text) or {}).get("names")
    except ImportError:
        block = re.search(r"^names\s*:[ \t]*\n((?:[ \t]+.*\n?|\s*\n)+)", text + "\n", re.M)
        rows = re.findall(r"^\s+(\d+)\s*:\s*(.+?)\s*$", block.group(1), re.M) if block else []
        names = {int(k): json.loads(v) if v[:1] == '"' else v.strip("'") for k, v in rows}
    names = dict(enumerate(names)) if isinstance(names, list) else names
    if not isinstance(names, dict) or not names:
        raise ValueError("%s: no names found in %s; give class_names=" % (op, path))
    return {int(k): _class_name(op, str(v)) for k, v in names.items()}


def _read_yolo(op, path, sizes, class_names):
    single = os.path.isfile(path)
    base = os.path.dirname(os.path.dirname(os.path.abspath(path))) if single else path
    folder = os.path.dirname(os.path.abspath(path)) if single else os.path.join(path, "labels")
    if not os.path.isdir(folder):
        raise ValueError("%s: %s has no folder 'labels'" % (op, path))
    files = [os.path.basename(path)] if single else sorted(f for f in os.listdir(folder) if f.endswith(".txt"))
    if class_names is not None:
        names = {i: _class_name(op, c) for i, c in enumerate(class_names)}
    elif os.path.isfile(os.path.join(base, "data.yaml")):
        names = _yaml_names(op, os.path.join(base, "data.yaml"))
    else:
        raise ValueError("%s: YOLO files hold numbers only; there is no data.yaml, so give class_names=" % op)
    pictures = {}
    if os.path.isdir(os.path.join(base, "images")):
        pictures = {_stem(f): f for f in sorted(os.listdir(os.path.join(base, "images")))}
    out = []
    for file in files:
        stem = file[:-4]
        size = sizes.get(stem) if isinstance(sizes, Mapping) else sizes
        if size is None and stem in pictures:
            from PIL import Image
            with Image.open(os.path.join(base, "images", pictures[stem])) as im:
                size = im.size[::-1]
        if size is None:
            raise ValueError("%s: YOLO does not say how large the picture %r is; give sizes=(rows, columns)" % (op, stem))
        page = _Page(pictures.get(stem, stem), _size(op, size))
        h, w = page.size
        with open(os.path.join(folder, file), encoding="utf-8-sig") as f:
            lines = f.read().splitlines()
        for k, line in enumerate(lines, 1):
            where = "line %d of %s" % (k, file)
            if not line.strip():
                continue
            try:
                v = [float(t) for t in line.split()]
            except ValueError:
                raise ValueError("%s: %s holds something else than numbers" % (op, where)) from None
            if not v[0].is_integer() or int(v[0]) not in names:
                raise ValueError("%s: %s has the class %g, the names go up to %d" % (op, where, v[0], max(names)))
            p, score = v[1:], None
            if len(p) % 2:
                p, score = p[:-1], p[-1]                                                      # a prediction saved with its confidence
            if not all(-1e-6 <= t <= 1 + 1e-6 for t in p):
                raise ValueError("%s: %s has places outside 0..1; YOLO divides by the size of the picture" % (op, where))
            if len(p) == 4:
                x, y, bw, bh = p
                runs = _box_runs(op, (x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h, page.size, where)
                page.note("regions are boxes: the file has no outline for them")
            else:
                runs = _fill([_polygon(op, p, where) * (w, h)], page.size)
            page.add(runs, names[int(v[0])], k, score)
        out.append(page.done())
    return out
