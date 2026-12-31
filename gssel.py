# -*- coding: utf-8 -*-
"""gssel — 3-D Gaussian Splatting: read and write every column, measure the Gaussians, select them by conditions.

* :func:`gs_read` / :func:`gs_write` — ``.ply`` with every column (base colour, higher colour terms, rotation, columns of
  other programs) and ``.splat``. What was not changed is written with the same bits.
* :func:`gs_features`, :func:`gs_select` — the Gaussians that satisfy a condition such as
  ``"opacity > 0.1 and length < 0.5 and flatness > 3"``. The names mean what they say: ``opacity`` is 0 to 1 and ``length``
  a length, not the logarithms and logits of the file.
* :func:`gs_remove_floaters` — drop what floats: far larger than
  those around it, needles, alone in empty space, almost invisible.
* :func:`gs_take` — chosen rows with everything they carry.
* :func:`gs_to_cloud` — a point cloud of the centres, for every function of :mod:`cloudsel`. The way back is ``keep``::

      cloud = gs_to_cloud(gs)
      part = gs_take(gs, cloud_select_in(cloud, box=(0, 0, 0, 1, 1, 1))["keep"])

Every answer goes into ``gs_render``, ``gs_viewer_html`` and ``gs_write`` as it is.
"""
from __future__ import annotations

import os
from typing import Any, Iterable, Mapping, Optional, Sequence, Union

import numpy as np

import cloudsel
import selectcond
from arrayform import refuse_masked as _refuse_masked

__all__ = ["GS_ITEMS", "gs_read", "gs_write", "gs_take", "gs_to_cloud", "gs_features", "gs_select", "gs_remove_floaters"]

_C0 = 0.28209479177387814                              # the constant term of the colour series
_INF = float("inf")
_SHARED = {"spacing_obj", "attributes", "columns"}     # keys of a gs dict that are not one value per Gaussian
_ROUND = "length, breadth and thickness alike there"

#: The values of a Gaussian, in the form of ``cloudsel.CLOUD_ITEMS``, whose names (of the centre) work here as well.
GS_ITEMS: dict[str, dict] = cloudsel._items(
    ("opacity", "-", 0, 1, "gs", None, "0 is invisible, 1 hides what is behind"),
    ("length", "length", 0, _INF, "gs", None, "size along the longest axis: one standard deviation, it is visible to about "
     "twice that on each side"),
    ("breadth", "length", 0, _INF, "gs", None, "size along the middle axis"),
    ("thickness", "length", 0, _INF, "gs", None, "size along the shortest axis"),
    ("elongation", "-", 1, _INF, "gs", "size 0", "length / breadth: large for a needle"),
    ("flatness", "-", 1, _INF, "gs", "size 0", "breadth / thickness: large for a disc"),
    ("gap", "-", 0, _INF, "gs", "a single Gaussian, or size 0", "neighbor_distance / length: far above 1 when it stands alone"),
    ("group", "-", 1, _INF, "gs", None, "number of the clump it belongs to, 1 is the largest; Gaussians closer than radius "
     "are linked"),
    ("group_size", "count", 1, _INF, "gs", None, "number of Gaussians in that clump"),
)
for _n, _m in (("nx", "x part of the direction of the shortest axis (its largest part is positive): the normal of a flat one"),
               ("ny", "y part of that direction"), ("nz", "z part of that direction")):
    GS_ITEMS[_n] = {**cloudsel.CLOUD_ITEMS[_n], "missing": _ROUND, "meaning": _m}
for _n in ("red", "green", "blue", "brightness", "saturation", "hue_deg"):
    GS_ITEMS[_n] = {**cloudsel.CLOUD_ITEMS[_n], "meaning": cloudsel.CLOUD_ITEMS[_n]["meaning"].replace(
        "the colour the cloud carries", "the base colour, without the terms that change with the direction of view")}
GS_ITEMS["slope_deg"] = {**cloudsel.CLOUD_ITEMS["slope_deg"], "missing": _ROUND,
                         "meaning": "angle between the shortest axis and up: 0 lies flat, 90 stands upright"}


# --------------------------------------------------------------------------- #
# The parts                                                                    #
# --------------------------------------------------------------------------- #
def _turns(q):
    """Unit quaternions; each one that is already of length 1 keeps its bits, whatever the others are."""
    q = np.asarray(q, np.float64)
    if q.ndim != 2 or q.shape[1] != 4:
        return q
    done = np.abs(np.linalg.norm(q, axis=1) - 1) < 1e-12
    return q if done.all() else np.where(done[:, None], q, _unit(q))


def _parts(op, gs):
    """(centres, sizes (N, 3), axes (N, 3, 3) as columns, base colour, opacity) of any form of a gs dict."""
    if not isinstance(gs, Mapping) or not gs:
        raise ValueError("%s: gs must be the dict of gs_read, gs_read_file or gs_from_world" % op)
    for k, v in gs.items():
        _refuse_masked(v, "%s: %s" % (op, k))
    try:
        opacity = np.asarray(gs["opacity"], np.float64)
        p = np.asarray(gs["xyz"] if "xyz" in gs else gs["mu"], np.float64)
        n = len(p)
        if "scale" in gs:
            size, q = np.asarray(gs["scale"], np.float64), _turns(gs["rot"])
            from gsviewer import _mat_from_quat
            axes = _mat_from_quat(q) if n and q.shape == (n, 4) else np.zeros((n, 3, 3))
            color, shapes = np.asarray(gs["rgb"], np.float64), q.shape == (n, 4)
        else:
            own = np.zeros((n, 3, 3))
            own[:, :2, :2] = np.asarray(gs["cov_t"], np.float64)
            own[:, 2, 2] = np.asarray(gs["sigma_n"], np.float64) ** 2
            e, v = np.linalg.eigh(own)
            size, axes = np.sqrt(np.maximum(e, 0)), np.asarray(gs["R"], np.float64) @ v
            color, shapes = np.asarray(gs["color"], np.float64), True
    except KeyError as exc:
        raise ValueError("%s: gs lacks %s (a dict of gs_read, gs_read_file or gs_from_world is needed)" % (op, exc)) from None
    if not (shapes and p.shape == size.shape == color.shape == (n, 3) and opacity.shape == (n,)):
        raise ValueError("%s: centres, sizes, rotations, colours and opacity of gs are not of one length" % op)
    if not (np.isfinite(p).all() and np.isfinite(size).all() and np.isfinite(opacity).all() and np.isfinite(color).all()):
        raise ValueError("%s: gs holds values that are not finite; gs_read leaves such Gaussians out" % op)
    return p, size, axes, color, opacity


def _take(gs, rows, n):
    def cut(name, v):
        return v[rows] if name not in _SHARED and isinstance(v, np.ndarray) and v.ndim and len(v) == n else v
    out = {k: cut(k, v) for k, v in gs.items() if k not in ("columns", "keep", "dropped", "undecided", "reasons", "why",
                                                            "dropped_share", "condition", "index")}
    if "columns" in gs:
        out["columns"] = {k: v[rows] for k, v in gs["columns"].items()}
    out["index"] = np.asarray(gs["index"])[rows] if "index" in gs else np.asarray(rows, np.int64)
    return out


def gs_take(gs: Mapping[str, Any], rows: Any) -> dict:
    """The chosen Gaussians with everything they carry: rotation, higher colour terms, every column of the file.

    Parameters
    ----------
    gs : dict
        From :func:`gs_read`, ``gs_read_file`` or ``gs_from_world``.
    rows : array
        Row numbers, or one yes/no per Gaussian (such as ``keep`` of a selection).

    Returns
    -------
    dict
        The same form as ``gs``, with ``index``: the rows in the first gs, also after several selections in a row.

    Examples
    --------
        >>> gs = {"xyz": np.eye(3), "scale": np.ones((3, 3)), "rot": np.eye(4)[[0, 0, 0]], "rgb": np.eye(3),
        ...       "opacity": np.array([0.1, 0.5, 0.9])}
        >>> gs_take(gs, [2])["opacity"].tolist()
        [0.9]
    """
    op = "gs_take"
    n = len(_parts(op, gs)[0])
    r = np.asarray(rows)
    if r.size == 0 and r.dtype.kind == "f":
        r = r.astype(np.int64)
    if r.ndim != 1 or r.dtype.kind not in "iub" or (r.dtype.kind == "b" and len(r) != n):
        raise ValueError("%s: rows must be row numbers, or %d yes/no values" % (op, n))
    if r.dtype.kind == "b":
        r = np.flatnonzero(r)
    if r.size and (r.min() < 0 or r.max() >= n):
        raise ValueError("%s: rows must lie in 0..%d, got %d to %d" % (op, n - 1, r.min(), r.max()))
    return _take(gs, r, n)


# --------------------------------------------------------------------------- #
# Files                                                                        #
# --------------------------------------------------------------------------- #
_RAW = {"xyz": ("x", "y", "z"), "rgb": ("f_dc_0", "f_dc_1", "f_dc_2"), "opacity": ("opacity",),
        "scale": ("scale_0", "scale_1", "scale_2"), "rot": ("rot_0", "rot_1", "rot_2", "rot_3")}


_TYPES = {"float": "f4", "float32": "f4", "double": "f8", "float64": "f8", "uchar": "u1", "uint8": "u1", "char": "i1",
          "int8": "i1", "ushort": "u2", "uint16": "u2", "short": "i2", "int16": "i2", "uint": "u4", "uint32": "u4", "int": "i4",
          "int32": "i4"}
_NAMES = {v: k for k, v in reversed(list(_TYPES.items()))}


def _stored_types(blob):
    """Column → the type it has in the PLY (``mesh`` gives all of them as float64)."""
    out, inside = {}, False
    for line in blob[:blob.find(b"end_header")].decode("ascii", "replace").splitlines():
        w = line.split()
        if w[:1] == ["element"]:
            inside = w[1:2] == ["vertex"]
        elif inside and len(w) == 3 and w[0] == "property" and w[1] in _TYPES:
            out[w[2]] = _TYPES[w[1]]
    return out


def _unit(q):
    return q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-12)


def _decode(what, c):
    """The meaning of the columns of a PLY."""
    v = np.column_stack([c[k] for k in _RAW[what]]).astype(np.float64)
    if what == "rgb":
        return np.clip(0.5 + _C0 * v, 0.0, 1.0)
    if what == "opacity":
        return 1.0 / (1.0 + np.exp(-v[:, 0]))
    if what == "scale":
        return np.exp(v)
    return _unit(v) if what == "rot" else v


def gs_read(path: str) -> dict:
    """Read a 3-D Gaussian Splatting file (``.ply``, ``.splat``) with every column, ready to select, draw and write.

    Parameters
    ----------
    path : str
        A ``.ply`` as written by the training programs, or a ``.splat`` (32 bytes per Gaussian).

    Returns
    -------
    dict
        ``xyz`` (N, 3), ``rgb`` (base colour, 0 to 1), ``opacity`` (0 to 1), ``scale`` (sizes along the three axes), ``rot``
        (unit quaternion w, x, y, z), ``sh_degree`` (degree of the colour series; 0 is one colour for all directions),
        ``columns`` (every column of the file as it was stored, which :func:`gs_write` puts back), ``n_total``, ``format``
        and ``notes``. Gaussians with values that are not finite are left out and counted in ``notes``; ``index`` then holds
        the rows in the file.

    Examples
    --------
        >>> import tempfile
        >>> gs = {"xyz": np.eye(3), "scale": np.ones((3, 3)), "rot": np.eye(4)[[0, 0, 0]], "rgb": np.eye(3) / 2,
        ...       "opacity": np.array([0.25, 0.5, 0.75])}
        >>> path = os.path.join(tempfile.mkdtemp(), "a.ply")
        >>> _ = gs_write(gs, path)
        >>> gs_read(path)["opacity"].round(6).tolist()
        [0.25, 0.5, 0.75]
    """
    op, src = "gs_read", os.fspath(path)
    ext = os.path.splitext(src)[1].lower()
    notes = []
    if ext == ".splat":
        raw = np.fromfile(src, np.uint8)
        if not raw.size or raw.size % 32:
            raise ValueError("%s: %d bytes are not a .splat file (32 bytes per Gaussian)" % (op, raw.size))
        raw = raw.reshape(-1, 32)
        f = raw[:, :24].copy().view("<f4")
        c = {"xyz": f[:, :3], "scale": f[:, 3:], "rgba": raw[:, 24:28].copy(), "rot": raw[:, 28:].copy()}
        out = _splat_values(c)
        degree = 0
    elif ext == ".ply":
        import mesh
        with open(src, "rb") as f:
            blob = f.read()
        c, kinds = dict((mesh._ply_data(blob, src).get("vertex") or {}).get("scalars", {})), _stored_types(blob)
        for k, v in c.items():
            a, kind = np.asarray(v), np.dtype(kinds.get(k, np.asarray(v).dtype))
            if kind.kind in "iu" and not ((a == np.floor(a)) & (a >= np.iinfo(kind).min) & (a <= np.iinfo(kind).max)).all():
                raise ValueError("%s: column %s of %s holds a value that is not of its type %s" % (op, k, src, kind))
            c[k] = a.astype(kind)
        for name, el in mesh._ply_data(blob, src).items():
            left = list(el["lists"]) if name == "vertex" else ["%d rows of %s" % (el["count"], name)] if el["count"] else []
            notes += ["%s left out: only the columns with one value per Gaussian are read" % t for t in left]
        lost = [k for names in _RAW.values() for k in names if k not in c]
        if lost:
            raise ValueError("%s: %s is not a 3-D Gaussian Splatting PLY: no column %s" % (op, src, ", ".join(lost)))
        with np.errstate(over="ignore"):
            out = {what: _decode(what, c) for what in _RAW}
        rest, degree = sum(k.startswith("f_rest_") for k in c), 0
        while 3 * ((degree + 2) ** 2 - 1) <= rest:
            degree += 1
    else:
        raise ValueError("%s: %s is not one of the formats .ply, .splat" % (op, ext or "a name without an ending"))
    n = len(out["xyz"])
    good = np.all([np.isfinite(v).reshape(n, -1).all(1) for v in out.values()], axis=0) if n else np.zeros(0, bool)
    out.update(sh_degree=degree, columns=c, n_total=n, format=ext[1:])
    if not good.all():
        notes.append("%d of %d Gaussians hold values that are not finite and were left out" % ((~good).sum(), n))
        out = _take(out, np.flatnonzero(good), n)
    if degree:
        notes.append("the colour changes with the direction of view (degree %d); rgb is the base colour, gs_render draws "
                     "that one, gs_write keeps the rest" % degree)
    return {**out, "notes": notes}


def _splat_values(c):
    a = c["rgba"].astype(np.float64) / 255.0
    return {"xyz": c["xyz"].astype(np.float64), "rgb": a[:, :3], "opacity": a[:, 3], "scale": c["scale"].astype(np.float64),
            "rot": _unit((c["rot"].astype(np.float64) - 128.0) / 128.0)}


def _quaternion(axes):
    from gsviewer import _quat_from_mat
    turn = axes.copy()
    turn[np.linalg.det(turn) < 0, :, 0] *= -1.0
    return _quat_from_mat(turn)


def gs_write(gs: Mapping[str, Any], path: str) -> dict:
    """Write Gaussians to ``.ply`` (every column) or ``.splat`` (centre, size, rotation, one colour).

    Parameters
    ----------
    gs : dict
        From :func:`gs_read` or a selection of it; also from ``gs_read_file`` or ``gs_from_world``.
    path : str
        The file. Values that were read and not changed since are written with the same bits; changed ones are encoded
        again.

    Returns
    -------
    dict
        ``path``, ``gaussians``, ``columns`` (names written) and ``notes``: what this format cannot hold.

    Examples
    --------
        >>> import tempfile
        >>> gs = {"xyz": np.eye(3), "scale": np.ones((3, 3)), "rot": np.eye(4)[[0, 0, 0]], "rgb": np.eye(3) / 2,
        ...       "opacity": np.array([0.25, 0.5, 0.75])}
        >>> gs_write(gs, os.path.join(tempfile.mkdtemp(), "a.splat"))["gaussians"]
        3
    """
    from argcheck import check_path_order

    check_path_order("gs_write", path, gs, "gs", path_first=False, error=ValueError)
    op = "gs_write"
    if not isinstance(path, (str, os.PathLike)):
        raise ValueError("%s: path must be a file name; the order is (gs, path)" % op)
    src = os.fspath(path)
    ext = os.path.splitext(src)[1].lower()
    if ext not in (".ply", ".splat"):
        raise ValueError("%s: %s is not one of the formats .ply, .splat" % (op, ext or "a name without an ending"))
    p, size, axes, color, opacity = _parts(op, gs)
    if ((color < 0) | (color > 1)).any() or ((opacity < 0) | (opacity > 1)).any() or (size < 0).any():
        raise ValueError("%s: colours and opacity must lie in 0..1 and sizes must not be negative" % op)
    rot = _turns(gs["rot"]) if "rot" in gs else _quaternion(axes)
    now, n, notes = {"xyz": p, "rgb": color, "opacity": opacity, "scale": size, "rot": rot}, len(p), []
    raw = gs.get("columns", {})
    if any(len(v) != n for v in raw.values()):
        raise ValueError("%s: columns do not have one value for each of the %d Gaussians; select with gs_take" % (op, n))
    from_ply = "f_dc_0" in raw
    if ext == ".ply":
        c, far = dict(raw) if from_ply else {}, 0.0
        for what, names in _RAW.items():
            if from_ply:
                with np.errstate(over="ignore"):
                    new = _decode(what, raw) != now[what]
                new = new.reshape(n, -1)
                if what == "rot":
                    new |= new.any(1, keepdims=True)   # the four parts are one value
                if not new.any():
                    continue                           # as it was read
                if gs.get("sh_degree") and what == "rot":
                    notes.append("rotations were changed, the higher colour terms were not turned with them")
            else:
                new = np.ones((n, len(names)), bool)
            v = now[what].reshape(n, -1)
            if what == "rgb":
                v = (v - 0.5) / _C0
            elif what == "opacity":
                edge = 1.0 / 1024                      # 0 and 1 have no logit; this is below one step of 8 bits
                if (((v < edge) | (v > 1 - edge)) & new).any():
                    notes.append("opacity is limited to %g..%g: the format stores its logit" % (edge, 1 - edge))
                v = np.clip(v, edge, 1 - edge)
                v = np.log(v / (1 - v))
            elif what == "scale":
                if ((v <= 0) & new).any():
                    notes.append("sizes of 0 became 1e-12: the format stores the logarithm")
                v = np.log(np.maximum(v, 1e-12))
            for j, k in enumerate(names):              # what was not changed keeps the bits of the file
                kind = np.result_type(raw[k], np.float32) if from_ply else np.dtype(np.float32)
                with np.errstate(over="ignore"):
                    col = v[:, j].astype(kind)
                if not np.isfinite(col).all():
                    raise ValueError("%s: %s holds values that float32 cannot hold" % (op, what))
                if what == "xyz":
                    far = max(far, float(np.abs(col - v[:, j])[new[:, j]].max(initial=0.0)))
                c[k] = np.where(new[:, j], col, raw[k]).astype(kind) if from_ply else col
        if far:
            notes.append("centres were rounded to float32, by up to %.2g" % far)
        order = [k for k in raw] if from_ply else [k for names in _RAW.values() for k in names]
        rec = np.zeros(n, [(k, np.asarray(c[k]).dtype.newbyteorder("<")) for k in order])
        for k in order:
            rec[k] = c[k]
        head = "ply\nformat binary_little_endian 1.0\nelement vertex %d\n%send_header\n" % (
            n, "".join("property %s %s\n" % (_NAMES[rec.dtype[k].str[1:]], k) for k in order))
        blob = head.encode("ascii") + rec.tobytes()
    else:
        order = ["xyz", "scale", "rgba", "rot"]
        if gs.get("sh_degree"):
            notes.append("a .splat holds one colour per Gaussian: the terms that change with the direction of view are left out")
        more = [k for k in raw if from_ply and not k.startswith("f_rest_") and k not in sum(_RAW.values(), ())
                and not (k in ("nx", "ny", "nz") and not np.any(raw[k]))]
        if more:
            notes.append("columns left out: " + ", ".join(more))
        rec = np.zeros((n, 32), np.uint8)
        with np.errstate(over="ignore"):
            f = np.hstack([p, size]).astype("<f4")
        if not np.isfinite(f).all():
            raise ValueError("%s: centres or sizes do not fit into float32" % op)
        if not np.array_equal(f, np.hstack([p, size])):
            notes.append("centres and sizes were rounded to float32")
        rec[:, :24] = f.view(np.uint8).reshape(n, 24) if n else 0
        rec[:, 24:28] = np.rint(np.column_stack([color, opacity]) * 255)
        rec[:, 28:] = np.clip(np.rint(rot * 128 + 128), 0, 255)
        old = _splat_values(raw) if "rgba" in raw else None
        if old is not None:
            same = (old["rot"] == rot).all(1)
            rec[same, 28:] = raw["rot"][same]
        if old is None or not (same.all() and np.array_equal(np.c_[old["rgb"], old["opacity"]], np.c_[color, opacity])):
            notes.append("a .splat holds colour, opacity and rotation in 8 bits each: they were rounded")
        blob = rec.tobytes()
    with open(src, "wb") as f:
        f.write(blob)
    return {"path": src, "gaussians": n, "columns": order, "notes": notes}


# --------------------------------------------------------------------------- #
# Measuring and selecting                                                      #
# --------------------------------------------------------------------------- #
def _shape(size, axes):
    order = np.argsort(size, axis=1, kind="stable")
    s = np.take_along_axis(size, order, 1)
    normal = np.take_along_axis(axes, order[:, None, :1], 2)[:, :, 0]
    big = np.take_along_axis(normal, np.abs(normal).argmax(1)[:, None], 1)
    normal = np.where(big < 0, -normal, normal)
    normal[~(s[:, 1] - s[:, 0] > 1e-6 * s[:, 1])] = np.nan
    return s[:, 2], s[:, 1], s[:, 0], normal


def _cloud(op, gs):
    p, size, axes, color, opacity = _parts(op, gs)
    a, b, c, normal = _shape(size, axes)
    with np.errstate(divide="ignore", invalid="ignore"):
        more = {"opacity": opacity, "length": a, "breadth": b, "thickness": c, "elongation": a / b, "flatness": b / c}
    if "label" in gs and np.shape(gs["label"]) == (len(p),):
        more["label"] = np.asarray(gs["label"])
    out = {"points": p, "normals": normal, "colors": np.clip(color, 0, 1), "attributes": more}
    if "index" in gs:
        out["index"] = np.asarray(gs["index"], np.int64)
    return out


def gs_to_cloud(gs: Mapping[str, Any]) -> dict:
    """The centres of Gaussians as a point cloud with base colour, normal, opacity and sizes.

    Parameters
    ----------
    gs : dict
        From :func:`gs_read`, ``gs_read_file`` or ``gs_from_world``.

    Returns
    -------
    dict
        A cloud (see ``cloud_make``): ``normals`` are the directions of the shortest axes (``nan`` where there is none),
        ``attributes`` hold ``opacity``, ``length``, ``breadth``, ``thickness``, ``elongation``, ``flatness``. A cloud cannot
        be turned back into Gaussians, ``notes`` says what is missing; select on the cloud and use ``gs_take(gs, keep)``.

    Examples
    --------
        >>> gs = {"xyz": np.eye(3), "scale": np.array([[3, 2, 1.0]] * 3), "rot": np.eye(4)[[0, 0, 0]], "rgb": np.eye(3),
        ...       "opacity": np.array([0.1, 0.5, 0.9])}
        >>> c = gs_to_cloud(gs)
        >>> c["normals"][0].tolist(), c["attributes"]["flatness"][0].item()
        ([0.0, 0.0, 1.0], 2.0)
    """
    out = _cloud("gs_to_cloud", gs)
    lost = ["the turn of each Gaussian about its normal"]
    if gs.get("sh_degree"):
        lost.append("the colour terms that change with the direction of view (degree %d)" % gs["sh_degree"])
    out["notes"] = ["not in the cloud: %s; to go back use gs_take(gs, keep)" % " and ".join(lost)]
    return out


def _clumps(p, radius):
    """Number of the clump of each point (1 the largest): points at most ``radius`` apart are linked."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    # All points of one small cell are linked, so only one link per pair of cells has to be found.
    # Counted from 0 and not from the smallest coordinate, so that a far point does not blur the others.
    cell = np.floor(p / (radius / np.sqrt(3) * (1 - 1e-9))) + 0.0
    _, of = np.unique(cell, axis=0, return_inverse=True)
    of = of.reshape(-1)
    order = np.argsort(of, kind="stable")
    start = np.r_[0, np.cumsum(np.bincount(of))[:-1]]
    q = p[order]
    wide = np.linalg.norm(np.maximum.reduceat(q, start, 0) - np.minimum.reduceat(q, start, 0), axis=1) > radius
    if wide.any():                                     # so far out that a cell is no more than rounding: point by point
        of = np.unique(np.where(wide[of], len(wide) + np.arange(len(of)), of), return_inverse=True)[1].reshape(-1)
    order = np.argsort(of, kind="stable")
    count = np.bincount(of)
    start = np.r_[0, np.cumsum(count)[:-1]]
    q, m = p[order], len(count)
    middle = np.add.reduceat(q, start, 0) / count[:, None]
    far = np.sqrt(np.maximum.reduceat(((q - middle[of[order]]) ** 2).sum(1), start))
    blur = 16 * np.finfo(np.float64).eps * np.abs(middle).max(1)       # of the middles; these two steps only sort out
    far = far + blur
    pairs = cKDTree(middle).query_pairs((radius + 2 * float(far.max())) * (1 + 1e-12), output_type="ndarray")
    gap = np.linalg.norm(middle[pairs[:, 0]] - middle[pairs[:, 1]], axis=1)
    pairs, gap = pairs[gap <= (radius + far[pairs[:, 0]] + far[pairs[:, 1]]) * (1 + 1e-12)], None
    link = np.zeros(len(pairs), bool)
    a, b = q[start[pairs[:, 0]]], q[start[pairs[:, 1]]]
    link |= np.linalg.norm(a - b, axis=1) <= radius
    known = connected_components(coo_matrix((np.ones(link.sum()), pairs[link].T), (m, m)), directed=False)[1]
    for k in np.flatnonzero(~link & (known[pairs[:, 0]] != known[pairs[:, 1]])).tolist():
        i, j = pairs[k]
        a, b = q[start[i]:start[i] + count[i]], q[start[j]:start[j] + count[j]]
        link[k] = cKDTree(a).query(b, distance_upper_bound=radius * (1 + 1e-12))[0].min() <= radius
    group = connected_components(coo_matrix((np.ones(link.sum()), pairs[link].T), (m, m)), directed=False)[1][of]
    size = np.bincount(group)
    rank = np.empty(len(size), np.int64)
    first = np.unique(group, return_index=True)[1]       # of equally large ones the one that comes first in the rows
    rank[np.lexsort((first, -size))] = np.arange(1, len(size) + 1)
    return rank[group], size[group]


def _table(op, gs, names, k, radius, reference, up):
    cloud = _cloud(op, gs)
    v = cloudsel._Values(op, cloud, k, radius, reference, up)
    own = [n for n in names if n in ("gap", "group", "group_size")]
    if own and len(cloud["points"]):
        if "gap" in own:
            with np.errstate(divide="ignore", invalid="ignore"):
                cloud["attributes"]["gap"] = v.near()["neighbor_distance"] / cloud["attributes"]["length"]
        if len(set(own) - {"gap"}):
            if v.radius is None:
                raise ValueError("%s: clumps need radius=..., the distance that still links two Gaussians" % op)
            g, s = _clumps(cloud["points"], v.radius)
            cloud["attributes"].update(group=g, group_size=s)
    elif own:
        cloud["attributes"].update({n: np.zeros(0) for n in own})
    else:
        lost = [n for n in names if n not in cloud["attributes"] and n not in cloudsel.CLOUD_ITEMS]
        if lost:
            import difflib
            every = list(dict.fromkeys([*GS_ITEMS, *cloudsel.CLOUD_ITEMS, *cloud["attributes"]]))
            close = difflib.get_close_matches(str(lost[0]), every, 3)
            raise selectcond.ConditionError("%s: unknown name %r%s. The names are: %s" % (
                op, lost[0], " (close: %s)" % ", ".join(close) if close else "", ", ".join(every)))
    return cloudsel._table(v, names), v.notes


def gs_features(gs: Mapping[str, Any], names: Union[str, Iterable[str], None] = None, *, k: int = 16,
                radius: Optional[float] = None, reference: Optional[Mapping[str, Any]] = None,
                up: Sequence[float] = (0.0, 0.0, 1.0)) -> dict:
    """Measure every Gaussian: size, shape, opacity, base colour, direction, neighbours, clump. A table of one value each.

    Parameters
    ----------
    gs : dict
        From :func:`gs_read`, ``gs_read_file`` or ``gs_from_world``.
    names : str or list of str, optional
        Names of :data:`GS_ITEMS`, or of ``cloudsel.CLOUD_ITEMS`` for the centres (``height``, ``neighbors``, ...).
        Default: all of :data:`GS_ITEMS`, those of the clumps only with ``radius``.
    k : int
        Neighbours for ``neighbor_distance`` and ``gap``.
    radius : float, optional
        For ``neighbors`` (how many centres within it: the density) and for ``group`` and ``group_size``.
    reference, up
        As in ``cloud_features``.

    Returns
    -------
    dict
        Name → array (N,). A value that does not exist is ``nan``.

    Examples
    --------
        >>> gs = {"xyz": np.eye(3), "scale": np.array([[3, 2, 1.0]] * 3), "rot": np.eye(4)[[0, 0, 0]], "rgb": np.eye(3),
        ...       "opacity": np.array([0.1, 0.5, 0.9])}
        >>> t = gs_features(gs, ["length", "elongation", "nz"])
        >>> t["length"].tolist(), t["elongation"].tolist(), t["nz"].tolist()
        ([3.0, 3.0, 3.0], [1.5, 1.5, 1.5], [1.0, 1.0, 1.0])
    """
    if names is None:
        names = [n for n in GS_ITEMS if radius is not None or n not in ("group", "group_size")]
    names = [names] if isinstance(names, str) else list(names)
    return _table("gs_features", gs, names, k, radius, reference, up)[0]


def _answer(gs, keep, undecided, reasons, notes, **more):
    out = _take(gs, np.flatnonzero(keep), len(keep))
    number = np.asarray(gs["index"]) if "index" in gs else np.arange(len(keep), dtype=np.int64)
    out.update(keep=keep, dropped=number[~keep], undecided=number[undecided], reasons=reasons,
               dropped_share=float((~keep).mean()) if len(keep) else 0.0,
               notes=list(dict.fromkeys([*gs.get("notes", []), *notes])), **more)
    return out


def gs_select(gs: Mapping[str, Any], condition: Any, *, missing: str = "drop", k: int = 16, radius: Optional[float] = None,
              reference: Optional[Mapping[str, Any]] = None, up: Sequence[float] = (0.0, 0.0, 1.0)) -> dict:
    """Select Gaussians by a condition, for example ``"opacity > 0.1 and length < 0.5 and flatness > 3"``.

    Parameters
    ----------
    gs : dict
        From :func:`gs_read`, ``gs_read_file`` or ``gs_from_world``.
    condition : str
        A condition on the names that :func:`gs_features` knows, in the language of :mod:`selectcond`:
        ``"group == 1"`` (the largest clump), ``"not outlier(length, 8)"``, ``"red > 0.5 and slope_deg < 20"``.
    missing : str
        A Gaussian without a value that the condition needs is dropped (``"drop"``), kept (``"keep"``) or refused
        (``"error"``).
    k, radius, reference, up
        As in :func:`gs_features`.

    Returns
    -------
    dict
        The selected Gaussians in the form of ``gs``, nothing left out, with ``index`` (rows in the first gs), ``keep``
        (yes/no for each one of the input), ``dropped``, ``undecided``, ``dropped_share``, ``reasons`` (for the first 1000),
        ``condition`` and ``notes``.

    Examples
    --------
        >>> gs = {"xyz": np.eye(3), "scale": np.ones((3, 3)), "rot": np.eye(4)[[0, 0, 0]], "rgb": np.eye(3),
        ...       "opacity": np.array([0.1, 0.5, 0.9])}
        >>> r = gs_select(gs, "opacity > 0.3")
        >>> r["index"].tolist(), r["reasons"]
        ([1, 2], ['opacity = 0.1 (asked: opacity > 0.3)'])
    """
    op = "gs_select"
    cond = selectcond.condition(condition)
    table, notes = _table(op, gs, cond.names, k, radius, reference, up)
    sel = selectcond.select_rows(table, cond, missing=missing, periods={"hue_deg": 360.0})
    return _answer(gs, sel.keep, sel.missing, sel.reasons(sel.dropped[:1000]), notes + sel.notes, condition=sel.condition)


def gs_remove_floaters(gs: Mapping[str, Any], *, large: Optional[float] = 10.0, needle: Optional[float] = 30.0,
                       alone: Optional[float] = 10.0, faint: Optional[float] = 0.02, k: int = 8) -> dict:
    """Remove Gaussians that float in front of a scene: far larger than those around them, needles, alone, almost invisible.

    Each one is compared with its neighbours (first the faint, the needles and the lonely are dropped, then the large ones
    among those that are left, until none is found), not with the whole scene, so a coarse background or a field of stars stays
    although its Gaussians are larger and further apart than those of the object. Draw the result with ``gs_render`` at
    the same camera as before and compare.

    Parameters
    ----------
    gs : dict
        From :func:`gs_read`, ``gs_read_file`` or ``gs_from_world``.
    large : float or None
        Drops a Gaussian whose ``length`` is more than ``large`` times the median length of its ``k`` nearest neighbours,
        and whose neighbours are further away than half its length. A large one that lies among many small ones fills a
        surface and stays.
    needle : float or None
        Drops one with ``elongation`` above this that is also 3 times as long as its neighbours.
    alone : float or None
        Drops one whose ``gap`` (distance to the neighbours in units of its own length) is more than ``alone`` times the
        median gap of the scene.
    faint : float or None
        Drops one with an ``opacity`` below this.
    k : int
        Number of neighbours. ``None`` for a limit switches that rule off.

    Returns
    -------
    dict
        As :func:`gs_select`, and ``why``: how many Gaussians each rule dropped (one can break several).

    Examples
    --------
        >>> r = np.random.default_rng(0)
        >>> gs = {"xyz": np.vstack([r.random((200, 3)), [(9, 9, 9)]]), "scale": np.full((201, 3), 0.02),
        ...       "rot": np.tile([1.0, 0, 0, 0], (201, 1)), "rgb": np.full((201, 3), 0.5), "opacity": np.full(201, 0.9)}
        >>> gs_remove_floaters(gs)["dropped"].tolist()
        [200]
    """
    op = "gs_remove_floaters"
    for name, v in (("large", large), ("needle", needle), ("alone", alone), ("faint", faint)):
        if v is not None:
            cloudsel._size(op, name, v)
    v = cloudsel._Values(op, _cloud(op, gs), k, None, None, (0, 0, 1))
    t = v.cloud["attributes"]
    n = len(v.p)
    far, at = v._neighbours() if n else (np.zeros((0, 0)), None)
    rules, texts = {}, {}

    def compare(far, at, size):
        with np.errstate(divide="ignore", invalid="ignore"):
            return size / np.median(size[at[:, 1:]], axis=1), far.mean(1) / size
    if faint is not None:
        rules["faint"] = t["opacity"] < faint
        texts["faint"] = lambda i: "opacity %.3g" % t["opacity"][i]
    if far.shape[1]:
        times, gap = compare(far, at, t["length"])
        usual = float(np.nanmedian(gap)) if np.isfinite(gap).any() else np.nan
        if needle is not None:
            rules["needle"] = (t["elongation"] > needle) & (times > 3)
            texts["needle"] = lambda i: "needle, elongation %.3g" % t["elongation"][i]
        if alone is not None:
            rules["alone"] = gap > alone * usual
            texts["alone"] = lambda i: "alone, gap %.3g (usual %.3g)" % (gap[i], usual)
        if large is not None:
            hit, against = np.zeros(n, bool), np.zeros(n)
            for _ in range(8):                         # those beside a large one show up once it is gone
                rows = np.flatnonzero(~np.logical_or.reduce([hit, *rules.values()]))
                if len(rows) < 2:
                    break
                left = cloudsel._Values(op, {"points": v.p[rows], "attributes": {}}, k, None, None, (0, 0, 1))
                ratio, room = compare(*left._neighbours(), t["length"][rows])
                new = (ratio > large) & (room > 0.5)
                if not new.any():
                    break
                hit[rows[new]], against[rows[new]] = True, ratio[new]
            rules["large"] = hit
            texts["large"] = lambda i: "%.3g times as long as its neighbours" % against[i]
    keep = ~np.logical_or.reduce(list(rules.values())) if rules else np.ones(n, bool)
    reasons = ["; ".join(texts[r](i) for r, hit in rules.items() if hit[i]) for i in np.flatnonzero(~keep)[:1000].tolist()]
    return _answer(gs, keep, np.zeros(0, np.int64), reasons, v.notes, why={r: int(hit.sum()) for r, hit in rules.items()})
