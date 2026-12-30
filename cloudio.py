# -*- coding: utf-8 -*-
"""cloudio — a point cloud that carries its values: normals, colours, labels, intensity, whatever a file holds.

A *cloud* is a plain dict::

    {"points":     (N, 3) float64   x, y, z
     "normals":    (N, 3)           optional
     "colors":     (N, 3) in 0..1   optional, red, green, blue
     "attributes": {name: (N,)}     one value per point: "label", "intensity", ...
     "index":      (N,) int64       from the first selection on: the row of each point in the first cloud
     "pose":       {"rotation": (3, 3), "translation": (3,)}   optional, as the file gives it
     "unit":       "mm"             optional, never guessed
     "notes":      [str]}           what was left out or changed on the way here

``cloud["points"]`` goes into every op that takes an (N, 3) array. A value that does not exist is ``nan``.

* :func:`cloud_make` — from arrays, or from what other functions return; :func:`cloud_points` — back to (N, 3).
* :func:`cloud_take` — some of the points, with all their values and their row in the first cloud.
* :func:`cloud_merge` — several clouds in one, with a value ``source`` that tells which one a point came from.
* :func:`cloud_read` / :func:`cloud_write` — files, with every column (PLY, PCD, NPZ; LAS / E57 / XYZ to read).

Coordinates stay float64: a survey coordinate of a million metres keeps its tenths of a millimetre, and writing it as
float32 (0.06 there) gives a warning. The name ``cloud`` of the type is provisional.
"""
from __future__ import annotations

import io
import os
import re
import warnings
import zipfile
from typing import Any, Iterable, Mapping, Optional

import numpy as np

import mesh as _mesh
from arrayform import refuse_masked as _refuse_masked

__all__ = ["cloud_make", "cloud_points", "cloud_take", "cloud_merge", "cloud_read", "cloud_write",
           "CLOUD_READ_FORMATS", "CLOUD_WRITE_FORMATS"]

CLOUD_READ_FORMATS: tuple[str, ...] = (".ply", ".pcd", ".npz", ".las", ".laz", ".e57", ".xyz", ".txt", ".pts", ".asc",
                                       ".npy")
CLOUD_WRITE_FORMATS: tuple[str, ...] = (".ply", ".pcd", ".npz")

_TRIPLES = {"normals": ("nx", "ny", "nz"), "colors": ("red", "green", "blue")}
#: Names that stand for something else than an attribute.
RESERVED = ("x", "y", "z", "nx", "ny", "nz", "red", "green", "blue", "index")
#: Writing as float32 warns when a coordinate moves by more than this share of the size of the cloud.
_FLOAT32_SHARE = 1e-6


# --------------------------------------------------------------------------- #
# The form                                                                     #
# --------------------------------------------------------------------------- #
def _points(op, p):
    _refuse_masked(p, "%s: points" % op)
    a = np.asarray(p)
    if a.dtype.kind not in "fiu":
        raise ValueError("%s: points must be numbers, got dtype %s" % (op, a.dtype))
    if a.size == 0 and a.ndim < 2:
        a = a.reshape(0, 3)
    if a.ndim != 2 or a.shape[1] != 3:
        raise ValueError("%s: points must be an (N, 3) array of x, y, z, got shape %s" % (op, a.shape))
    a = a.astype(np.float64, copy=False)
    if not np.isfinite(a).all():
        raise ValueError("%s: %d of the %d points have a coordinate that is not finite"
                         % (op, int((~np.isfinite(a).all(1)).sum()), len(a)))
    return a


def _triple(op, what, v, n):
    _refuse_masked(v, "%s: %s" % (op, what))
    a = np.asarray(v)
    if a.shape != (n, 3) or a.dtype.kind not in "fiu":
        raise ValueError("%s: %s must be an (N, 3) array of numbers for the %d points, got %s %s"
                         % (op, what, n, a.dtype, a.shape))
    return a


def _colors(op, v, n):
    """Colours in 0..1; whole numbers of 8 or 16 bits are divided by their largest value."""
    a = _triple(op, "colors", v, n)
    if a.dtype.kind in "iu":
        if a.dtype not in (np.uint8, np.uint16):
            if a.size and (a.min() < 0 or a.max() > 255):
                raise ValueError("%s: whole-number colors must be uint8, uint16 or lie in 0..255, got %s from %s to %s"
                                 % (op, a.dtype, a.min(), a.max()))
            a = a.astype(np.uint8)
        return a / float(np.iinfo(a.dtype).max)
    a = a.astype(np.float64, copy=False)
    if (a < 0).any() or (a > 1).any():
        raise ValueError("%s: colors must lie in 0..1 (or be uint8 / uint16), got %.4g to %.4g"
                         % (op, np.nanmin(a), np.nanmax(a)))
    return a


def _attribute(op, name, v, n):
    if not isinstance(name, str) or not name or name != name.strip() or not name.isprintable():
        raise ValueError("%s: %r is not a name for an attribute" % (op, name))
    if name in RESERVED:
        raise ValueError("%s: the attribute name %r is taken (%s)" % (
            op, name, "the row in the first cloud" if name == "index" else "a part of points, normals or colors"))
    _refuse_masked(v, "%s: attribute %r" % (op, name))
    a = np.asarray(v)
    if a.shape != (n,) or a.dtype.kind not in "biufU":
        raise ValueError("%s: attribute %r must hold one number, yes/no or text for each of the %d points, got %s %s"
                         % (op, name, n, a.dtype, a.shape))
    return a


def _index(op, v, n):
    _refuse_masked(v, "%s: index" % op)
    a = np.asarray(v)
    if a.shape != (n,) or (a.dtype.kind not in "iu" and a.size):
        raise ValueError("%s: 'index' must hold one whole number for each of the %d points, got %s %s"
                         % (op, n, a.dtype, a.shape))
    if a.dtype.kind == "u" and a.size and int(a.max()) > np.iinfo(np.int64).max:
        raise ValueError("%s: 'index' holds %d, beyond the whole numbers of 64 bits with a sign" % (op, a.max()))
    return a.astype(np.int64)


def _common_type(op, name, columns):
    """The type that holds every value of the columns, which are all numbers, or all yes/no, or all text."""
    kind = np.result_type(*columns)
    whole = [c for c in columns if c.dtype.kind in "iu" and c.size]
    if kind.kind != "f" or not whole:
        return kind
    low, high = min(int(c.min()) for c in whole), max(int(c.max()) for c in whole)
    if all(c.dtype.kind in "iu" for c in columns):     # numpy takes float64 for int64 with uint64
        for kind in (np.int64, np.uint64):
            if np.iinfo(kind).min <= low and high <= np.iinfo(kind).max:
                return np.dtype(kind)
        raise ValueError("%s: attribute %r goes from %d to %d, which no whole-number type holds" % (op, name, low, high))
    if max(-low, high) > 2 ** 53:
        raise ValueError("%s: attribute %r has whole numbers above 2^53 in one cloud and decimals in another" % (op, name))
    return kind


def _pose(op, v):
    if not isinstance(v, Mapping) or not {"rotation", "translation"} <= set(v):
        raise ValueError("%s: pose must be {'rotation': (3, 3), 'translation': (3,)}" % op)
    r, t = np.asarray(v["rotation"], np.float64), np.asarray(v["translation"], np.float64)
    if r.shape != (3, 3) or t.shape != (3,) or not (np.isfinite(r).all() and np.isfinite(t).all()):
        raise ValueError("%s: pose must be a finite rotation (3, 3) and translation (3,), got %s and %s"
                         % (op, r.shape, t.shape))
    if not np.allclose(r @ r.T, np.eye(3), atol=1e-6) or np.linalg.det(r) < 0:
        raise ValueError("%s: the rotation of the pose is not a rotation matrix" % op)
    return {"rotation": r, "translation": t}


def _unit(op, v):
    if not isinstance(v, str) or not v.strip() or not v.isprintable():
        raise ValueError("%s: unit must be a text such as 'mm', got %r" % (op, v))
    return v.strip()


def _as_cloud(op, c):
    """The parts of a cloud, checked; an (N, 3) array is a cloud without values. Other keys are not looked at."""
    if not isinstance(c, Mapping):
        return {"points": _points(op, c), "attributes": {}}
    if "points" not in c:
        raise ValueError("%s: a cloud is a dict with 'points' (cloud_make builds one from other forms), got the keys %s"
                         % (op, ", ".join(map(repr, c)) or "none"))
    out = {"points": _points(op, c["points"])}
    n = len(out["points"])
    if c.get("normals") is not None:
        out["normals"] = _triple(op, "normals", c["normals"], n)
    if c.get("colors") is not None:
        out["colors"] = _colors(op, c["colors"], n)
    more = c.get("attributes")
    if more is not None and not isinstance(more, Mapping):
        raise ValueError("%s: attributes must be a dict {name: one value per point}, got %s" % (op, type(more).__name__))
    out["attributes"] = {k: _attribute(op, k, v, n) for k, v in (more or {}).items()}
    if c.get("index") is not None:
        out["index"] = _index(op, c["index"], n)
    if c.get("pose") is not None:
        out["pose"] = _pose(op, c["pose"])
    if c.get("unit") is not None:
        out["unit"] = _unit(op, c["unit"])
    notes = c.get("notes")
    if notes:
        out["notes"] = [notes] if isinstance(notes, str) else [str(t) for t in notes]
    return out


def _noted(cloud, notes):
    if notes:
        cloud["notes"] = cloud.get("notes", []) + [t for t in notes if t not in cloud.get("notes", [])]
    return cloud


def cloud_make(points: Any, *, normals: Any = None, colors: Any = None, attributes: Optional[Mapping[str, Any]] = None,
               pose: Optional[Mapping[str, Any]] = None, unit: Optional[str] = None) -> dict:
    """Build a point cloud that carries values: normals, colours, and any named value per point.

    Parameters
    ----------
    points : array (N, 3) or dict or tuple
        Coordinates x, y, z; or what another function returned: a cloud, ``mesh_read_ply`` (``vertices``), ``e57_read``,
        ``prepare_object_model_3d``, or the pair ``(points, attributes)`` of ``read_las`` / ``read_pcd``. The arguments
        below are then added to it. Faces are not carried; ``notes`` says how many there were.
    normals : array (N, 3), optional
        Surface direction at each point, kept as given.
    colors : array (N, 3), optional
        Red, green, blue in 0..1, or whole numbers of 8 or 16 bits (kept as a share of 255 or 65535).
    attributes : dict, optional
        Name → one value per point, for example ``{"label": labels, "intensity": i}``.
    pose : dict, optional
        ``{"rotation": (3, 3), "translation": (3,)}``. It is carried along; the coordinates are not moved.
    unit : str, optional
        Unit of the coordinates, such as ``"mm"``. It is never guessed.

    Returns
    -------
    dict
        The cloud: ``points``, ``attributes`` and those of ``normals``, ``colors``, ``index``, ``pose``, ``unit``,
        ``notes`` that there are. An empty input (``points`` with no rows) returns an empty cloud (reason: a view
        without any point is an ordinary case).

    Examples
    --------
        >>> c = cloud_make([(0, 0, 0), (1, 0, 0)], attributes={"label": [3, 4]}, unit="mm")
        >>> sorted(c), c["attributes"]["label"].tolist()
        (['attributes', 'points', 'unit'], [3, 4])
    """
    op, notes, src = "cloud_make", [], points
    if isinstance(src, tuple) and len(src) == 2 and isinstance(src[1], Mapping):
        more = dict(src[1])
        rgb = more.pop("rgb", None)
        src = {"points": src[0], "colors": rgb, "attributes": more}
    if isinstance(src, Mapping):
        src = dict(src)
        if "points" not in src and "vertices" in src:
            src["points"] = src.pop("vertices")
        if "intensity" in src and "points" in src:                     # e57_read keeps it at the top
            src["attributes"] = {**(src.get("attributes") or {}), "intensity": src.pop("intensity")}
        faces = src.get("faces")
        if faces is not None and len(faces):
            notes.append("%d faces were left out: a cloud has points only" % len(faces))
    cloud = _as_cloud(op, src)
    given = np.asarray(src["points"] if isinstance(src, Mapping) else src)
    if given.size and not _exact(cloud["points"], given):
        notes.append("coordinates beyond 2^53 were rounded to float64")
    n = len(cloud["points"])
    if normals is not None:
        cloud["normals"] = _triple(op, "normals", normals, n)
    if colors is not None:
        cloud["colors"] = _colors(op, colors, n)
    if attributes is not None:
        if not isinstance(attributes, Mapping):
            raise ValueError("%s: attributes must be a dict {name: one value per point}" % op)
        cloud["attributes"].update({k: _attribute(op, k, v, n) for k, v in attributes.items()})
    if pose is not None:
        cloud["pose"] = _pose(op, pose)
    if unit is not None:
        cloud["unit"] = _unit(op, unit)
    return _noted(cloud, notes)


def cloud_points(cloud: Any) -> np.ndarray:
    """The coordinates (N, 3) of a cloud, for every op that takes plain points.

    Parameters
    ----------
    cloud : dict
        A cloud, see :func:`cloud_make`.

    Returns
    -------
    array (N, 3)
        x, y, z. A cloud with no points gives an empty array (reason: a selection may be empty).

    Examples
    --------
        >>> cloud_points(cloud_make([(1, 2, 3)], attributes={"label": [7]})).tolist()
        [[1.0, 2.0, 3.0]]
    """
    return _as_cloud("cloud_points", cloud)["points"]


def _take(cloud, rows):
    """``cloud`` (checked) with the given rows; ``rows`` are valid row numbers."""
    out = {"points": cloud["points"][rows]}
    for k in ("normals", "colors"):
        if k in cloud:
            out[k] = cloud[k][rows]
    out["attributes"] = {k: v[rows] for k, v in cloud["attributes"].items()}
    out["index"] = cloud["index"][rows] if "index" in cloud else np.array(rows, np.int64)
    for k in ("pose", "unit", "notes"):
        if k in cloud:
            out[k] = cloud[k]
    return out


def cloud_take(cloud: Any, rows: Any) -> dict:
    """Some points of a cloud, with all their values and the number each had in the first cloud.

    Parameters
    ----------
    cloud : dict or array (N, 3)
        The cloud.
    rows : array
        Row numbers of ``cloud``, in the wanted order; or one yes/no per point.

    Returns
    -------
    dict
        The cloud with these points. ``index`` holds the row of each one in the first cloud, also after several
        selections in a row. A cloud with no points gives an empty cloud (reason: a selection may
        be empty).

    Examples
    --------
        >>> c = cloud_make([(0, 0, 0), (1, 0, 0), (2, 0, 0)], attributes={"label": [5, 6, 7]})
        >>> d = cloud_take(cloud_take(c, [True, False, True]), [1])
        >>> d["index"].tolist(), d["attributes"]["label"].tolist()
        ([2], [7])
    """
    op = "cloud_take"
    c = _as_cloud(op, cloud)
    n = len(c["points"])
    r = np.asarray(rows)
    if r.dtype == bool:
        if r.shape != (n,):
            raise ValueError("%s: rows has %s yes/no values for %d points" % (op, r.shape, n))
        r = np.flatnonzero(r)
    elif r.size == 0:
        r = np.zeros(0, np.int64)
    elif r.dtype.kind not in "iu" or r.ndim != 1:
        raise ValueError("%s: rows must be a list of row numbers or one yes/no per point, got %s %s"
                         % (op, r.dtype, r.shape))
    elif r.min() < 0 or r.max() >= n:
        raise ValueError("%s: rows must lie in 0..%d, got %d to %d" % (op, n - 1, r.min(), r.max()))
    return _take(c, r)


def cloud_merge(clouds: Any, other: Any = None) -> dict:
    """Several clouds in one, with every value they have and a value ``source`` that says where a point came from.

    Parameters
    ----------
    clouds : list
        Clouds or (N, 3) arrays, in one coordinate system.
    other : cloud, optional
        For two clouds: ``cloud_merge(a, b)`` is ``cloud_merge([a, b])``.

    Returns
    -------
    dict
        The cloud. ``attributes["source"]`` is the position in the list, ``index`` the number the point had there;
        only the two together name a point. Clouds that were merged before keep their parts apart: the parts are
        numbered on, and ``notes`` says which numbers they have now. Where a cloud lacks a value that another one has,
        it is ``nan`` (``notes`` says so); for whole numbers, yes/no and text there is no such value and the call is
        refused. Different units or poses are refused.
        An empty list gives an empty cloud (reason: nothing to join is not an error).

    Examples
    --------
        >>> m = cloud_merge([[(0, 0, 0)], cloud_take([(1, 1, 1), (2, 2, 2)], [1])])
        >>> m["attributes"]["source"].tolist(), m["index"].tolist()
        ([0, 1], [0, 1])
    """
    op = "cloud_merge"
    if other is not None:
        clouds = [clouds, other]
    elif isinstance(clouds, Mapping):
        raise ValueError("%s: clouds must be a list of clouds, got one cloud" % op)
    cs = [_as_cloud("%s: cloud %d" % (op, k), c) for k, c in enumerate(clouds)]
    if not cs:
        return cloud_make(np.zeros((0, 3)))
    sizes, notes = [len(c["points"]) for c in cs], []
    for k, c in enumerate(cs):
        notes += ["cloud %d: %s" % (k, t) for t in c.get("notes", ())]
    out = {"points": np.concatenate([c["points"] for c in cs])}
    for what in ("normals", "colors"):
        lost = [k for k, c in enumerate(cs) if what not in c and sizes[k]]
        if any(what in c for c in cs):
            out[what] = np.concatenate([c[what] if what in c else np.full((n, 3), np.nan) for c, n in zip(cs, sizes)])
            if lost:
                notes.append("no %s in cloud %s: nan there" % (what, ", ".join(map(str, lost))))
    source, first = [], 0
    for k, (c, n) in enumerate(zip(cs, sizes)):
        old = c["attributes"].pop("source", None)
        if old is None:
            source.append(np.full(n, first, np.int64))
            if first != k:
                notes.append("source %d is cloud %d" % (first, k))
            first += 1
        else:
            seen, at = np.unique(old, return_inverse=True)
            source.append(first + at.reshape(-1))
            notes.append("source %s is cloud %d, sources %s there" % (
                "%d to %d" % (first, first + len(seen) - 1) if len(seen) > 1 else first, k,
                ", ".join(str(s) for s in seen.tolist())))
            first += max(len(seen), 1)
    names = list(dict.fromkeys(name for c in cs for name in c["attributes"]))
    out["attributes"] = {}
    for name in names:
        have = [c["attributes"].get(name) for c in cs]
        kinds = {("number" if h.dtype.kind in "iuf" else h.dtype.kind) for h in have if h is not None and len(h)}
        lost = [k for k, h in enumerate(have) if h is None and sizes[k]]
        if len(kinds) > 1:
            raise ValueError("%s: attribute %r holds numbers in one cloud and yes/no or text in another" % (op, name))
        given = [h for h in have if h is not None]
        given = [h for h in given if h.size] or given  # an empty column has a type but no value to keep
        kind = _common_type(op, name, given)
        if lost and kind.kind != "f":
            raise ValueError("%s: cloud %s has no attribute %r, and a missing value cannot be written in %s; add it "
                             "with cloud_make(cloud, attributes={%r: ...}) first"
                             % (op, ", ".join(map(str, lost)), name, kind, name))
        if lost:
            notes.append("no %s in cloud %s: nan there" % (name, ", ".join(map(str, lost))))
        out["attributes"][name] = np.concatenate(
            [h.astype(kind, copy=False) if h is not None else np.full(n, np.nan, kind) for h, n in zip(have, sizes)])
    out["attributes"]["source"] = np.concatenate(source)
    out["index"] = np.concatenate([c["index"] if "index" in c else np.arange(n, dtype=np.int64)
                                   for c, n in zip(cs, sizes)])
    units = {c["unit"] for c in cs if "unit" in c}
    if len(units) > 1:
        raise ValueError("%s: the clouds have different units: %s" % (op, ", ".join(sorted(units))))
    if units:
        out["unit"] = units.pop()
        if any("unit" not in c for c in cs):
            notes.append("cloud %s names no unit; taken as %s"
                         % (", ".join(str(k) for k, c in enumerate(cs) if "unit" not in c), out["unit"]))
    poses = [c.get("pose") for c in cs]
    if any(p is not None for p in poses):
        a = next(p for p in poses if p is not None)
        if any(p is None or not all(np.array_equal(p[k], a[k]) for k in a) for p in poses):
            raise ValueError("%s: the clouds have different poses, so their coordinates do not belong together; move "
                             "them into one system and leave out 'pose'" % op)
        out["pose"] = a
    return _noted(out, notes)


# --------------------------------------------------------------------------- #
# Columns of a file <-> cloud                                                  #
# --------------------------------------------------------------------------- #
_NORMAL_NAMES = (("nx", "ny", "nz"), ("normal_x", "normal_y", "normal_z"), ("n_x", "n_y", "n_z"))
_COLOR_NAMES = (("red", "green", "blue"), ("r", "g", "b"), ("diffuse_red", "diffuse_green", "diffuse_blue"))


def _file_colors(cols, names, notes):
    trio = [np.asarray(cols[c]) for c in names]
    a = np.column_stack(trio)
    if all(c.dtype.kind in "iu" for c in trio):
        if all(c.dtype == np.uint16 for c in trio):
            return a / 65535.0
        if a.size and (a.max() > 255 or a.min() < 0):
            raise ValueError("colours of type %s from %d to %d: neither 8 nor 16 bits"
                             % (trio[0].dtype, a.min(), a.max()))
        return a / 255.0
    a = a.astype(np.float64)
    top = np.nanmax(a) if a.size and not np.isnan(a).all() else 0.0
    if top > 1.0:
        if top > 255.0:
            raise ValueError("decimal colours up to %.4g: neither 0..1 nor 0..255" % top)
        notes.append("decimal colours up to %.4g were read as 0..255" % top)
        a = a / 255.0
    if a.size and np.nanmin(a) < 0:
        raise ValueError("negative colours (down to %.4g)" % np.nanmin(a))
    return a


def _exact(new, old):
    """True if the numbers *new* are the numbers *old* (nan stays nan)."""
    if old.dtype.kind in "iu" and new.dtype.kind == "f":
        big = float(2 ** (64 if old.dtype.kind == "u" else 63))
        fits = np.abs(new) < big
        fits |= (new == -big) & (old.dtype.kind == "i")
        return bool(fits.all()) and bool((np.where(fits, new, 0).astype(old.dtype) == old).all())
    return bool(np.array_equal(new, old, equal_nan=old.dtype.kind == "f"))


def _without_rows(cloud, src, notes, missing):
    """``cloud`` without the points that have no coordinates, or a refusal of the file."""
    good = np.isfinite(cloud["points"]).all(1)
    if good.all():
        return cloud
    bad = int(good.size - good.sum())
    if missing == "error":
        raise ValueError("%s: %d of the %d points have no coordinates" % (src, bad, good.size))
    notes.append("%d of the %d points have no coordinates and were left out; index is %s"
                 % (bad, good.size, "the one stored in the file" if "index" in cloud else "the row in the file"))
    return _take(cloud, np.flatnonzero(good))


_NAME_WORDS = "fullseye attribute "


def _name_lines(cloud):
    """Remarks for the attributes whose names would be read as normals, colours or index."""
    special = {"index"}.union(*_NORMAL_NAMES, *_COLOR_NAMES)
    return [_NAME_WORDS + name for name in cloud["attributes"] if name.lower() in special]


def _from_columns(cols, src, notes, missing, packed=None, remarks=()):
    """A cloud from the columns of a file (name → one value per point, in the type of the file)."""
    own = {s[len(_NAME_WORDS):] for s in remarks if s.startswith(_NAME_WORDS)} - set(RESERVED)
    low = {}
    for name in sorted(cols, key=lambda c: c != c.lower()):               # x before X
        if name not in own:
            low.setdefault(name.lower(), name)
    lost = [a for a in "xyz" if a not in low]
    if lost:
        raise ValueError("%s: there is no column %s (the columns are %s)"
                         % (src, ", ".join(lost), ", ".join(cols) or "none"))
    used = {low[a] for a in "xyz"}
    p = np.column_stack([np.asarray(cols[low[a]], np.float64) for a in "xyz"])
    if not all(_exact(p[:, k], np.asarray(cols[low[a]])) for k, a in enumerate("xyz")):
        notes.append("coordinates beyond 2^53 were rounded to float64")
    cloud = {"points": p, "attributes": {}}
    for trio in _NORMAL_NAMES:
        if all(a in low for a in trio):
            cloud["normals"] = np.column_stack([np.asarray(cols[low[a]]) for a in trio])
            used |= {low[a] for a in trio}
            break
    try:
        if packed is not None:
            cloud["colors"] = packed / 255.0
        for trio in _COLOR_NAMES if packed is None else ():
            if all(a in low for a in trio):
                cloud["colors"] = _file_colors(cols, [low[a] for a in trio], notes)
                used |= {low[a] for a in trio}
                break
    except ValueError as e:
        raise ValueError("%s: %s" % (src, e)) from None
    for name, v in cols.items():
        if name in used:
            continue
        v = np.asarray(v)
        if (name == low.get("index") and v.dtype.kind in "iu"
                and not (v.dtype.kind == "u" and v.size and int(v.max()) > np.iinfo(np.int64).max)):
            cloud["index"] = v.astype(np.int64)
            continue
        to = name
        while to in RESERVED or to in cloud["attributes"] or (to != name and to in cols):
            to += "_"
        if to != name:
            notes.append("column %s is the attribute %s here" % (name, to))
        cloud["attributes"][to] = v
    return _without_rows(cloud, src, notes, missing)


# --------------------------------------------------------------------------- #
# PLY                                                                          #
# --------------------------------------------------------------------------- #
_POSE_WORDS = "fullseye pose"


def _comment_facts(op, lines, cloud):
    """Unit and pose from the remarks that :func:`cloud_write` leaves."""
    for s in lines:
        if s.startswith("fullseye unit "):
            cloud["unit"] = _unit(op, s[len("fullseye unit "):])
        elif s.startswith(_POSE_WORDS + " "):
            try:
                v = np.array([float(t) for t in s[len(_POSE_WORDS):].split()])
                cloud["pose"] = _pose(op, {"rotation": v[:9].reshape(3, 3), "translation": v[9:]})
            except ValueError:
                raise ValueError("%s: the remark %r in the file is not a pose" % (op, s[:60])) from None


def _read_ply(raw, src, missing):
    notes = []
    data = _mesh._ply_data(raw, src)
    if "vertex" not in data:
        raise ValueError("%s: the PLY file has no 'vertex' element" % src)
    v = data["vertex"]
    cols = {}
    for name, a in v["scalars"].items():
        kind = np.dtype(_mesh._PLY_TYPES.get(v["types"].get(name, ""), "f8"))
        if kind.kind in "iu" and not (np.isfinite(a).all() and (a == np.floor(a)).all()
                                      and (not a.size or (a.min() >= np.iinfo(kind).min
                                                          and a.max() <= np.iinfo(kind).max))):
            raise ValueError("%s: column %s holds a value that is not of its type %s" % (src, name, kind))
        cols[name] = a.astype(kind, copy=False)
    for name in v["lists"]:
        notes.append("the list %s of each point was left out" % name)
    for name, el in data.items():
        if name != "vertex" and el["count"]:
            notes.append("%d %s were left out: a cloud has points only"
                         % (el["count"], "faces" if name == "face" else "rows of " + name))
    head = raw[:raw.find(b"end_header")].decode("ascii", "replace")
    remarks = [ln.strip()[8:].strip() for ln in head.splitlines() if ln.strip().startswith("comment ")]
    cloud = _from_columns(cols, src, notes, missing, remarks=remarks)
    _comment_facts(src, remarks, cloud)
    return _noted(cloud, notes)


def _plain_name(name):
    return bool(re.fullmatch(r"[!-~]+", name))


_PLY_OUT = {np.dtype(np.int8): "char", np.dtype(np.uint8): "uchar", np.dtype(np.int16): "short",
            np.dtype(np.uint16): "ushort", np.dtype(np.int32): "int", np.dtype(np.uint32): "uint",
            np.dtype(np.float32): "float", np.dtype(np.float64): "double"}


def _narrow(op, name, a, widest):
    """A whole-number column in a type of at most ``widest`` bytes, or a refusal."""
    if a.dtype.kind == "b":
        return a.astype(np.uint8)
    if a.dtype.kind == "f" and a.dtype.itemsize not in (4, 8):
        b = a.astype(np.float64 if a.dtype.itemsize > 4 else np.float32)
        if not _exact(b, a):
            raise ValueError("%s: %s holds decimals finer than float64; convert them first" % (op, name))
        return b
    if a.dtype.kind in "iu" and a.dtype.itemsize > widest:
        for kind in (np.int32, np.uint32):
            if not a.size or (a.min() >= np.iinfo(kind).min and a.max() <= np.iinfo(kind).max):
                return a.astype(kind)
        raise ValueError("%s: %s holds whole numbers beyond 32 bits (%d to %d), which PLY cannot hold; write .pcd or "
                         ".npz" % (op, name, a.min(), a.max()))
    return a


def _is_steps(c, top):
    s = c * top
    return bool(np.isfinite(c).all() and (np.abs(s - np.rint(s)) <= 1e-6).all())


def _color_columns(op, c, allow16, notes, form):
    """(array of whole numbers, notes): 8 bits if that is exact, 16 if that is and the format has it."""
    if not np.isfinite(c).all():
        raise ValueError("%s: %d points have no colour (nan), which %s cannot hold; write .npz, or give them one"
                         % (op, int((~np.isfinite(c)).any(1).sum()), form))
    def whole(top, kind):
        a = np.rint(c * top)
        off = float(np.abs(a / top - c).max(initial=0.0))
        if off:
            notes.append("colours were rounded to %d bits, by up to %.2g" % (8 * np.dtype(kind).itemsize, off))
        return a.astype(kind)
    if _is_steps(c, 255.0):
        return whole(255.0, np.uint8)
    if _is_steps(c, 65535.0):
        if allow16:
            notes.append("colours were written with 16 bits; many viewers expect 8")
            return whole(65535.0, np.uint16)
        text = "colours of 16 bits were rounded to 8: %s holds no more (.ply and .npz do)" % form
    else:
        text = "colours were rounded to 8 bits (.npz keeps them as they are)"
    notes.append(text)
    warnings.warn("%s: %s" % (op, text), stacklevel=4)
    return np.rint(c * 255.0).astype(np.uint8)


def _coordinates(op, p, double, notes):
    if double:
        return p.astype("<f8", copy=False)
    a = p.astype(np.float32)
    if len(p):
        if not np.isfinite(a).all():
            raise ValueError("%s: the coordinates do not fit into float32; use double=True" % op)
        off = float(np.abs(a - p).max())
        size = float(np.linalg.norm(p.max(0) - p.min(0)))
        if off:
            text = "coordinates were rounded to float32, by up to %.2g" % off
            notes.append(text)
            if off > _FLOAT32_SHARE * size:
                warnings.warn("%s: %s in a cloud %.4g across; double=True keeps them, or subtract an origin first"
                              % (op, text, size), stacklevel=4)
    return a


def _records(columns, n):
    rec = np.empty(n, np.dtype([("f%d" % k, a.dtype.newbyteorder("<")) for k, (_, a) in enumerate(columns)]))
    for k, (_, a) in enumerate(columns):
        rec["f%d" % k] = a
    return rec.tobytes()


def _numbers_only(op, cloud, form, notes):
    for name, a in cloud["attributes"].items():
        if a.dtype.kind == "b":
            notes.append("the yes/no values %s were written as 1 and 0" % name)
        if a.dtype.kind == "U":
            raise ValueError("%s: attribute %r is text, which %s cannot hold; write .npz" % (op, name, form))
        if not _plain_name(name):
            raise ValueError("%s: %s cannot hold the attribute name %r (ASCII without blanks)" % (op, form, name))


def _bytes_ply(op, cloud, double, notes):
    _numbers_only(op, cloud, "PLY", notes)
    p = _coordinates(op, cloud["points"], double, notes)
    n = len(p)
    cols = [(a, p[:, k]) for k, a in enumerate("xyz")]
    if "normals" in cloud:
        nrm = _narrow(op, "normals", cloud["normals"], 4)
        cols += [(a, nrm[:, k]) for k, a in enumerate(_TRIPLES["normals"])]
    if "colors" in cloud:
        c = _color_columns(op, cloud["colors"], True, notes, "PLY")
        cols += [(a, c[:, k]) for k, a in enumerate(_TRIPLES["colors"])]
    cols += [(name, _narrow(op, name, a, 4)) for name, a in cloud["attributes"].items()]
    if "index" in cloud:
        cols.append(("index", _narrow(op, "index", cloud["index"], 4)))
    head = ["ply", "format binary_little_endian 1.0", "comment written by fullseye.cloudio"]
    head += ["comment " + s for s in _name_lines(cloud)]
    if "unit" in cloud:
        if not cloud["unit"].isascii():
            raise ValueError("%s: PLY cannot hold the unit %r (ASCII only)" % (op, cloud["unit"]))
        head.append("comment fullseye unit " + cloud["unit"])
    if "pose" in cloud:
        v = np.r_[cloud["pose"]["rotation"].ravel(), cloud["pose"]["translation"]]
        head.append("comment %s %s" % (_POSE_WORDS, " ".join("%.17g" % t for t in v)))
    head += ["element vertex %d" % n] + ["property %s %s" % (_PLY_OUT[a.dtype.newbyteorder("=")], name)
                                         for name, a in cols] + ["end_header", ""]
    return "\n".join(head).encode("ascii") + _records(cols, n)


# --------------------------------------------------------------------------- #
# PCD                                                                          #
# --------------------------------------------------------------------------- #
def _quat_to_rot(q):
    w, x, y, z = np.asarray(q, np.float64) / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _rot_to_quat(r):
    k = np.array([[r[0, 0] - r[1, 1] - r[2, 2], 0, 0, 0], [r[0, 1] + r[1, 0], r[1, 1] - r[0, 0] - r[2, 2], 0, 0],
                  [r[0, 2] + r[2, 0], r[1, 2] + r[2, 1], r[2, 2] - r[0, 0] - r[1, 1], 0],
                  [r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1], np.trace(r)]])
    x, y, z, w = np.linalg.eigh(k)[1][:, -1]
    q = np.array([w, x, y, z])
    return q if w >= 0 else -q


def _read_pcd(raw, src, missing):
    notes = []
    hdr, offset = _mesh._pcd_header(raw, src)
    fields = hdr["fields"]
    if not fields:
        raise ValueError("%s: PCD header has no 'FIELDS' line" % src)
    try:
        counts = [int(c) for c in hdr["counts"]] if hdr["counts"] is not None else [1] * len(fields)
    except ValueError:
        counts = []
    types = hdr["types"] or ["F"] * len(fields)
    sizes = hdr["sizes"] or ["4"] * len(fields)
    if not len(fields) == len(counts) == len(types) == len(sizes) or min(counts) < 1 or sum(counts) > 100000:
        raise ValueError("%s: FIELDS, SIZE, TYPE and COUNT of the PCD header do not fit together" % src)
    kinds = [_mesh._pcd_np_type(t, s, src) for t, s in zip(types, sizes)]
    n = hdr["npts"]
    if n is None:
        raise ValueError("%s: the PCD header gives no number of points" % src)
    n = _mesh._check_count(int(n), "points", src)
    form = hdr["data"]
    step = sum(np.dtype(k).itemsize * c for k, c in zip(kinds, counts))
    if step * n > _mesh.MAX_FILE_BYTES:
        raise ValueError("%s: %d points of %d bytes are over the limit of %d bytes" % (src, n, step, _mesh.MAX_FILE_BYTES))
    if form == "ascii":
        lines = [ln for ln in raw[offset:].decode("utf-8", "replace").splitlines() if ln.strip() and ln.lstrip()[0] != "#"]
        if len(lines) < n:
            raise ValueError("%s: PCD declares %d points but only %d data rows follow" % (src, n, len(lines)))
        width = sum(counts)
        tokens = " ".join(lines[:n]).split()
        if len(tokens) != width * n or (n and len(lines[0].split()) != width):
            raise ValueError("%s: the PCD rows do not have %d values each" % (src, width))
        parts, at = [], 0
        for name, k, c in zip(fields, kinds, counts):
            try:
                got = [np.array(tokens[at + j::width], "S").astype(np.float64 if k[1] == "f" else k) if n
                       else np.zeros(0, k) for j in range(c)]
            except (ValueError, OverflowError):
                raise ValueError("%s: column %s holds a value that is not a number of its type" % (src, name)) from None
            parts.append(np.column_stack([g.astype(k) for g in got]) if c > 1 else got[0].astype(k))
            at += c
    elif form in ("binary", "binary_compressed"):
        need = step * n
        if form == "binary":
            if offset + need > len(raw):
                raise ValueError("%s: binary PCD declares %d points (%d bytes) but only %d bytes follow the header"
                                 % (src, n, need, len(raw) - offset))
            rec = np.frombuffer(raw, np.dtype([("f%d" % j, k, (c,)) for j, (k, c) in enumerate(zip(kinds, counts))]),
                                count=n, offset=offset)
            parts = [rec["f%d" % j] for j in range(len(fields))]
        else:
            if offset + 8 > len(raw):
                raise ValueError("%s: binary_compressed PCD ends before its 8-byte size header" % src)
            packed, full = (int(v) for v in np.frombuffer(raw, "<u4", 2, offset))
            if full != need or offset + 8 + packed > len(raw):
                raise ValueError("%s: binary_compressed PCD: the sizes %d and %d do not fit the header or the file"
                                 % (src, packed, full))
            buf = _mesh._lzf_decompress(raw[offset + 8:offset + 8 + packed], full, src) if full else b""
            parts, at = [], 0
            for k, c in zip(kinds, counts):
                parts.append(np.frombuffer(buf, k, n * c, at).reshape(n, c))
                at += np.dtype(k).itemsize * n * c
        parts = [a[:, 0] if c == 1 else a for a, c in zip(parts, counts)]
    else:
        raise ValueError("%s: PCD DATA %r is not one of ascii, binary, binary_compressed" % (src, form))
    cols, packed = {}, None
    for name, a, c, k in zip(fields, parts, counts, kinds):
        if name == "_":                                # bytes that only fill up the record
            continue
        if name.lower() in ("rgb", "rgba") and c == 1 and packed is None and np.dtype(k).itemsize == 4:
            bits = np.ascontiguousarray(a).view("<u4")
            packed = np.column_stack([(bits >> 16) & 255, (bits >> 8) & 255, bits & 255]).astype(np.float64)
            alpha = (bits >> 24).astype(np.uint8)
            if alpha.size and (alpha.min() != alpha.max() or alpha[0] not in (0, 255)):
                if name.lower() == "rgba":
                    cols["alpha"] = alpha
                else:
                    notes.append("the fourth byte of the column %s was left out: it is no colour" % name)
            continue
        for j, one in enumerate(a.T if c > 1 else [a]):
            key = "%s_%d" % (name, j) if c > 1 else name
            if key in cols:
                raise ValueError("%s: two columns are called %s" % (src, key))
            cols[key] = one
    head = raw[:offset].decode("utf-8", "replace").splitlines()       # as _bytes_pcd writes it
    remarks = [ln.strip()[1:].strip() for ln in head if ln.strip().startswith("#")]
    cloud = _from_columns(cols, src, notes, missing, packed, remarks)
    _comment_facts(src, remarks, cloud)
    for ln in head:
        t = ln.split()
        if t and t[0].upper() == "VIEWPOINT" and len(t) == 8 and "pose" not in cloud:
            try:
                v = np.array([float(x) for x in t[1:]])
            except ValueError:
                raise ValueError("%s: malformed PCD VIEWPOINT" % src) from None
            if np.isfinite(v).all() and np.linalg.norm(v[3:]) > 0 and not np.array_equal(v, [0, 0, 0, 1, 0, 0, 0]):
                cloud["pose"] = {"rotation": _quat_to_rot(v[3:]), "translation": v[:3]}
                notes.append("the file has a viewpoint: it is the pose here, the coordinates were not moved")
    if (hdr["height"] or 1) > 1:
        notes.append("the file is a grid of %d rows and %d columns: point k was in row k // %d, column k %% %d"
                     % (hdr["height"], hdr["width"], hdr["width"], hdr["width"]))
    return _noted(cloud, notes)


def _bytes_pcd(op, cloud, double, notes):
    _numbers_only(op, cloud, "PCD", notes)
    p = _coordinates(op, cloud["points"], double, notes)
    n = len(p)
    cols = [(a, p[:, k]) for k, a in enumerate("xyz")]
    if "normals" in cloud:
        given = cloud["normals"]
        with np.errstate(over="ignore"):
            nrm = given.astype("<f8" if double else np.float32)
        if not np.array_equal(np.isfinite(nrm), np.isfinite(given)):
            raise ValueError("%s: the normals do not fit into float32; use double=True" % op)
        if not _exact(nrm, given):
            notes.append("normals were rounded to %s%s" % (("float64", "") if double else ("float32", "; double=True keeps them")))
        cols += [("normal_" + a, nrm[:, k]) for k, a in enumerate("xyz")]
    if "colors" in cloud:
        c = _color_columns(op, cloud["colors"], False, notes, "PCD").astype(np.uint32)
        cols.append(("rgb", (c[:, 0] << 16 | c[:, 1] << 8 | c[:, 2]).astype("<u4").view("<f4")))
    taken = {name for name, _ in cols} | {"_", "rgb", "rgba", "normal_x", "normal_y", "normal_z"}
    for name, a in cloud["attributes"].items():
        if name.lower() in taken:
            raise ValueError("%s: the attribute name %r has another meaning in PCD; write .npz or rename it" % (op, name))
        cols.append((name, _narrow(op, name, a, 8)))
    if "index" in cloud:
        cols.append(("index", cloud["index"]))
    view = [0, 0, 0, 1, 0, 0, 0]
    head = ["# .PCD v0.7 - Point Cloud Data file format"] + ["# " + s for s in _name_lines(cloud)]
    if "unit" in cloud:
        head.append("# fullseye unit " + cloud["unit"])
    if "pose" in cloud:
        q = _rot_to_quat(cloud["pose"]["rotation"])
        view = list(cloud["pose"]["translation"]) + list(q)
        v = np.r_[cloud["pose"]["rotation"].ravel(), cloud["pose"]["translation"]]
        head.append("# %s %s" % (_POSE_WORDS, " ".join("%.17g" % t for t in v)))
    head += ["VERSION 0.7", "FIELDS " + " ".join(name for name, _ in cols),
             "SIZE " + " ".join(str(a.dtype.itemsize) for _, a in cols),
             "TYPE " + " ".join(a.dtype.kind.upper() for _, a in cols),
             "COUNT " + " ".join("1" for _ in cols), "WIDTH %d" % n, "HEIGHT 1",
             "VIEWPOINT " + " ".join("%.17g" % v for v in view), "POINTS %d" % n, "DATA binary", ""]
    return "\n".join(head).encode("utf-8") + _records(cols, n)


# --------------------------------------------------------------------------- #
# NPZ                                                                          #
# --------------------------------------------------------------------------- #
def _bytes_npz(op, cloud, double, notes):
    p = _coordinates(op, cloud["points"], double, notes)
    out = {"points": p}
    for k in ("normals", "colors", "index"):
        if k in cloud:
            out[k] = cloud[k]
    if "unit" in cloud:
        out["unit"] = np.array(cloud["unit"])
    if "pose" in cloud:
        out.update(pose_rotation=cloud["pose"]["rotation"], pose_translation=cloud["pose"]["translation"])
    # the names as one text array: a name may hold characters that a file name may not
    out["attribute_names"] = np.array(list(cloud["attributes"]), dtype=str)
    out.update({"attribute_%d" % k: a for k, a in enumerate(cloud["attributes"].values())})
    buf = io.BytesIO()
    np.savez(buf, **out)
    return buf.getvalue()


def _rows_seen(a):
    """(which rows of an array of a file have coordinates, how many do not); (None, 0) if it is no list of points."""
    if a is None or np.ndim(a) != 2 or a.shape[1] < 3 or a.dtype.kind != "f":
        return None, 0
    good = np.isfinite(a[:, :3]).all(1)
    return good, int(good.size - good.sum())


def _seen(src, cloud, good, missing):
    """``cloud``, read from the rows ``good`` of a file: the number each point has in the file, or a refusal."""
    if good is None or good.all():
        return cloud
    bad = int(good.size - good.sum())
    if missing == "error":
        raise ValueError("%s: %d of the %d points have no coordinates" % (src, bad, good.size))
    cloud["index"] = np.flatnonzero(good).astype(np.int64)
    return _noted(cloud, ["%d of the %d points have no coordinates and were left out; index is the row in the file"
                          % (bad, good.size)])


def _with_missing(src, form, make, missing):
    """``make(form)`` for a dict whose ``points`` may lack coordinates. Everything else in the file is checked first."""
    p, notes = np.asarray(form["points"]), []
    if p.dtype.kind != "f" or p.ndim != 2 or p.shape[1] != 3 or np.isfinite(p).all():
        return make(form)
    cloud = make({**form, "points": np.where(np.isfinite(p), p, 0.0)})
    cloud["points"] = p.astype(np.float64)
    return _noted(_without_rows(cloud, src, notes, missing), notes)


def _read_npz(raw, src, missing):
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            full = sum(i.file_size for i in z.infolist())
        if full > _mesh.MAX_FILE_BYTES:
            raise ValueError("%d bytes when unpacked, over the limit of %d" % (full, _mesh.MAX_FILE_BYTES))
        with np.load(io.BytesIO(raw), allow_pickle=False) as z:
            got = {k: z[k] for k in z.files}
    except Exception as e:                              # noqa: BLE001 — untrusted input
        raise ValueError("%s: not a readable .npz file (%s)" % (src, e)) from None
    if "attribute_names" not in got:                   # not from cloud_write: the forms of write_points
        name = next((k for k in ("xyz", "points") if k in got), next(iter(got)) if len(got) == 1 else None)
        good, n = _rows_seen(got.get(name))
        if n:                                          # the same file without these rows
            buf = io.BytesIO()
            np.savez(buf, **{k: v[good] if np.ndim(v) and len(v) == len(good) else v for k, v in got.items()})
            raw = buf.getvalue()
        p, c = _mesh._read_npz(raw, src)
        return _seen(src, cloud_make(p, colors=c), good, missing)
    names = [str(t) for t in np.atleast_1d(got["attribute_names"]).tolist()]
    lost = [k for k in ["points"] + ["attribute_%d" % k for k in range(len(names))] if k not in got]
    if lost:
        raise ValueError("%s: the .npz file lacks %s" % (src, ", ".join(lost)))
    c = {k: got[k] for k in ("points", "normals", "colors", "index") if k in got}
    c["attributes"] = {name: got["attribute_%d" % k] for k, name in enumerate(names)}
    if "unit" in got:
        c["unit"] = str(got["unit"])
    if "pose_rotation" in got and "pose_translation" in got:
        c["pose"] = {"rotation": got["pose_rotation"], "translation": got["pose_translation"]}
    return _with_missing(src, c, lambda c: _as_cloud(src, c), missing)


# --------------------------------------------------------------------------- #
# Files                                                                        #
# --------------------------------------------------------------------------- #
def cloud_read(path: str, *, missing: str = "drop") -> dict:
    """Read a point cloud file with every value it holds: normals, colours, labels, intensity, any other column.

    Parameters
    ----------
    path : str
        ``.ply``, ``.pcd`` (ascii, binary, binary_compressed), ``.npz``; ``.las`` / ``.laz`` (needs laspy), ``.e57``
        (needs pye57); ``.xyz``, ``.txt``, ``.pts``, ``.asc``, ``.npy`` with x y z or x y z r g b. Further
        columns of a text file become ``column_4``, ...
    missing : str
        Depth cameras store a point without coordinates (``nan``) where they saw nothing. ``"drop"`` (default) leaves
        these out, ``index`` then holds the row in the file; ``"error"`` refuses the file.

    Returns
    -------
    dict
        A cloud, see :func:`cloud_make`. A column of several values becomes ``name_0``, ``name_1``, …
        ``notes`` lists what a cloud cannot hold (faces, the grid of an organised file). A viewpoint in the file is
        returned as ``pose``; the coordinates are not moved.

    Examples
    --------
        >>> import os, tempfile
        >>> path = os.path.join(tempfile.mkdtemp(), "a.ply")
        >>> _ = cloud_write(cloud_make([(0, 0, 0), (1, 2, 3)], attributes={"label": [4, 5]}), path)
        >>> cloud_read(path)["attributes"]["label"].tolist()
        [4, 5]
    """
    op, src = "cloud_read", os.fspath(path)
    if missing not in ("drop", "error"):
        raise ValueError("%s: missing must be 'drop' or 'error', got %r" % (op, missing))
    ext = os.path.splitext(src)[1].lower()
    if ext not in CLOUD_READ_FORMATS:
        raise ValueError("%s: %s is not one of the formats %s" % (op, ext or "a name without an ending",
                                                                  ", ".join(CLOUD_READ_FORMATS)))
    if ext in (".las", ".laz"):
        import meshio_opt
        return cloud_make(meshio_opt.read_las(src))
    raw = _mesh._read_bytes(src)
    if ext == ".ply":
        return _read_ply(raw, src, missing)
    if ext == ".pcd":
        return _read_pcd(raw, src, missing)
    if ext == ".npz":
        return _read_npz(raw, src, missing)
    if ext == ".e57":
        import fileio
        return cloud_make(fileio.e57_read(raw))
    if ext == ".npy":
        try:
            a = np.load(io.BytesIO(raw), allow_pickle=False)
        except Exception as e:                          # noqa: BLE001 — untrusted input
            raise ValueError("%s: not a readable .npy array (%s)" % (src, e)) from None
        good, n = _rows_seen(a)
        p, c = _mesh._points_from_array(a[good] if n else a, src, ".npy array")
        return _seen(src, cloud_make(p, colors=c), good, missing)
    p, _ = _mesh._read_xyz(raw, src)                    # checks the form of the table
    rows = [ln.split("#")[0].replace(",", " ").split() for ln in _mesh._text(raw).splitlines()]
    a = np.array([r for r in rows if r], np.float64).reshape(len(p), -1) if len(p) else np.zeros((0, 3))
    good, n = _rows_seen(a)
    first = 6 if a.shape[1] >= 6 else 3
    p, c = _mesh._points_from_array(a[good][:, :first], src, "table")
    if c is not None and not np.isfinite(c).all():
        raise ValueError("%s: colours contain non-finite values" % src)
    cloud = cloud_make(p, colors=c, attributes={"column_%d" % (j + 1): a[good, j] for j in range(first, a.shape[1])})
    if a.shape[1] > first:
        _noted(cloud, ["the file has no names: columns from the %dth on are the attributes column_%d, ..." % (first + 1, first + 1)])
    return _seen(src, cloud, good, missing)


def cloud_write(cloud: Any, path: str, *, double: Optional[bool] = None) -> dict:
    """Write a point cloud with every value it carries; what a format cannot hold is refused by name, never left out.

    Parameters
    ----------
    cloud : dict or array (N, 3)
        The cloud.
    path : str
        ``.ply`` (binary), ``.pcd`` (binary) or ``.npz`` (preserves the cloud fields; coordinates retain float64 by default).
        NPZ はクラウドの各フィールドを保存する。座標は既定で float64、``double=False`` なら float32。
    double : bool, optional
        Coordinates, and in ``.pcd`` the normals, as float64 (``True``) or float32 (``False``). Without it ``.ply`` and ``.npz`` get float64 and
        ``.pcd`` float32, which is what programs built on PCL expect. Rounding that moves a coordinate by more than a
        millionth of the size of the cloud gives a warning: that happens with survey coordinates far from the origin.

    Returns
    -------
    dict
        ``path``, ``points`` (how many), ``columns`` (the names of the values written) and ``notes`` (what was rounded).
        Colours that came with 8 bits are written unchanged. Colours of 16 bits stay so in ``.ply`` and ``.npz``;
        finer ones are rounded to 8 bits with a warning, except in ``.npz``.

    Examples
    --------
        >>> import os, tempfile
        >>> r = cloud_write(cloud_make([(0, 0, 1)], normals=[(0, 0, 1)]), os.path.join(tempfile.mkdtemp(), "a.pcd"))
        >>> r["points"], r["columns"]
        (1, ['points', 'normals'])
    """
    from argcheck import check_path_order

    check_path_order("cloud_write", path, cloud, "cloud", path_first=False, error=ValueError)
    op = "cloud_write"
    if not isinstance(path, (str, os.PathLike)):
        raise ValueError("%s: path must be a file name; the order is (cloud, path)" % op)
    src = os.fspath(path)
    ext = os.path.splitext(src)[1].lower()
    if ext not in CLOUD_WRITE_FORMATS:
        raise ValueError("%s: %s is not one of the formats %s" % (op, ext or "a name without an ending",
                                                                  ", ".join(CLOUD_WRITE_FORMATS)))
    c, notes = _as_cloud(op, cloud), []
    if double is None:
        double = ext != ".pcd"
    data = {".ply": _bytes_ply, ".pcd": _bytes_pcd, ".npz": _bytes_npz}[ext](op, c, bool(double), notes)
    with open(src, "wb") as f:
        f.write(data)
    return {"path": src, "points": len(c["points"]),
            "columns": ["points"] + [k for k in ("normals", "colors") if k in c] + list(c["attributes"])
            + (["index"] if "index" in c else []), "notes": notes}
