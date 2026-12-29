# -*- coding: utf-8 -*-
"""cloudsel — measure the points of a cloud, or its groups, and select by conditions, places and nearness.

* :func:`cloud_features` — one value per point for each name of :data:`CLOUD_ITEMS`: height, slope, curvature, distance
  from a plane, sphere, cylinder, another cloud or a mesh, distance to the neighbours. Only what is asked for is computed.
* :func:`cloud_select` — the points that satisfy a condition such as ``"height > 0.1 and curvature < 0.01"`` (the language
  of :mod:`selectcond`, the same for regions, contours and points). Values the cloud carries (``label``, ``intensity``)
  are used by their name.
* :func:`cloud_remove_outliers` — drop points far from the rest, judged by median and MAD, for all or group by group.
* :func:`cloud_select_in` — inside a box, tilted box, sphere, cylinder, polygon seen from above, or beside a plane.
* :func:`cloud_select_near` — the nearest points to given ones, or those within (or beyond) a distance of points, another
  cloud or a mesh.
* :func:`cloud_groups`, :func:`cloud_select_groups` — a table with one row per group (cluster), and whole groups selected.

To select by what a camera sees, carry the numbers of the image over to the points and use them in a condition. To thin a
cloud out there are ``voxel_grid_downsample`` and ``pc_poisson_disk``.

Every selection returns a cloud with all its values, ``index`` (the row of each point in the first cloud) and ``keep``
(one yes/no per point of the input, to mark instead of remove). The answers do not depend on the order of the points,
except where neighbours at exactly the same distance compete.
"""
from __future__ import annotations

import math
import os
from typing import Any, Iterable, Mapping, Optional, Sequence, Union

import numpy as np

import selectcond
from cloudio import _as_cloud, _take

__all__ = ["CLOUD_ITEMS", "GROUP_ITEMS", "cloud_features", "cloud_select", "cloud_remove_outliers", "cloud_select_in",
           "cloud_select_near", "cloud_groups", "cloud_select_groups"]

_CHUNK = 65536
_THREADS = min(4, os.cpu_count() or 1)
_MAX_REASONS = 1000


def _items(*rows):
    out = {}
    for name, unit, low, high, group, missing, meaning in rows:
        out[name] = {"unit": unit, "min": low, "max": high, "missing": missing, "meaning": meaning, "group": group,
                     "period": 360.0 if name == "hue_deg" else None}
    return out


_INF = math.inf
_FEW = "fewer than 4 points, or all neighbours at one place"

#: Every value of a point: ``unit`` (``length`` is the unit of the coordinates), ``min`` / ``max``, ``period`` of an angle,
#: ``missing`` (when there is none), ``meaning`` and ``group`` (what is computed together).
CLOUD_ITEMS: dict[str, dict] = _items(
    ("x", "length", -_INF, _INF, "own", None, "coordinate"),
    ("y", "length", -_INF, _INF, "own", None, "coordinate"),
    ("z", "length", -_INF, _INF, "own", None, "coordinate"),
    ("index", "count", 0, _INF, "own", None, "row of the point in the first cloud"),
    ("nx", "-", -1, 1, "normal", "no direction there", "x part of the normal the cloud carries"),
    ("ny", "-", -1, 1, "normal", "no direction there", "y part of that normal"),
    ("nz", "-", -1, 1, "normal", "no direction there", "z part of that normal"),
    ("red", "-", 0, 1, "color", "no colour there", "red of the colour the cloud carries"),
    ("green", "-", 0, 1, "color", "no colour there", "green"),
    ("blue", "-", 0, 1, "color", "no colour there", "blue"),
    ("brightness", "-", 0, 1, "color", "no colour there", "0.299 red + 0.587 green + 0.114 blue"),
    ("saturation", "-", 0, 1, "color", "no colour there, or black", "(largest - smallest) / largest of the three"),
    ("hue_deg", "deg", 0, 360, "color", "no colour there, or grey", "hue: 0 red, 120 green, 240 blue"),
    ("slope_deg", "deg", 0, 90, "slope", "no direction of the surface there",
     "tilt of the surface: angle between its normal and up; 0 is a floor, 90 a wall. From the normals of the cloud, "
     "else from the plane fitted to the neighbours"),
    ("neighbor_distance", "length", 0, _INF, "near", "a single point", "mean distance to the k nearest other points"),
    ("nearest_distance", "length", 0, _INF, "near", "a single point", "distance to the nearest other point"),
    ("neighbors", "count", 0, _INF, "count", None, "number of other points within radius"),
    ("curvature", "-", 0, 1 / 3, "shape", _FEW,
     "e0 / (e0 + e1 + e2), with e0 <= e1 <= e2 the spreads of the point and its k neighbours; 0 is flat"),
    ("planarity", "-", 0, 1, "shape", _FEW, "(e1 - e0) / e2: large on a flat patch. A plane sampled at random gives about 0.6 with 16 neighbours and 0.8 with 64; "
     "curvature near 0 is the steadier sign of flatness"),
    ("linearity", "-", 0, 1, "shape", _FEW, "(e2 - e1) / e2: 1 is a line, as on a wire"),
    ("scattering", "-", 0, 1, "shape", _FEW, "e0 / e2: 1 is alike in all directions, as in leaves"),
    ("height", "length", -_INF, _INF, "plane", None, "distance from the reference plane, positive on the side its normal "
     "points to"),
    ("plane_distance", "length", 0, _INF, "plane", None, "distance from the reference plane"),
    ("point_distance", "length", 0, _INF, "point", None, "distance from the reference point"),
    ("line_distance", "length", 0, _INF, "line", None, "distance from the endless reference line"),
    ("sphere_distance", "length", -_INF, _INF, "sphere", None, "distance from the surface of the reference sphere, "
     "negative inside"),
    ("cylinder_distance", "length", -_INF, _INF, "cylinder", None, "distance from the side of the endless reference "
     "cylinder, negative inside"),
    ("cloud_distance", "length", 0, _INF, "cloud", None, "distance to the nearest point of the reference cloud"),
    ("mesh_distance", "length", 0, _INF, "mesh", None, "distance to the nearest place on the reference mesh"),
)

#: What each reference must be.
_REFERENCES = {"plane": "(a, b, c, d) of a x + b y + c z + d = 0", "point": "(x, y, z)",
               "line": "(x, y, z, dx, dy, dz): a point and a direction", "sphere": "(x, y, z, radius)",
               "cylinder": "(x, y, z, dx, dy, dz, radius): a point on the axis, its direction, the radius",
               "cloud": "a cloud or an (M, 3) array", "mesh": "(vertices, faces)"}


# --------------------------------------------------------------------------- #
# Help                                                                         #
# --------------------------------------------------------------------------- #
def _whole(op, name, v, low=1):
    if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) or v < low:
        raise ValueError("%s: %s must be a whole number of at least %d, got %r" % (op, name, low, v))
    return int(v)


def _size(op, name, v, zero=False):
    ok = isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_))
    if not ok or not (0 < v < _INF or (zero and v == 0)):
        raise ValueError("%s: %s must be a %snumber, got %r" % (op, name, "non-negative " if zero else "positive ", v))
    return float(v)


def _vector(op, name, v, n, what):
    try:
        a = np.asarray(v, np.float64)
    except (TypeError, ValueError):
        a = np.zeros(0)
    if a.shape != (n,) or not np.isfinite(a).all():
        raise ValueError("%s: %s must be %d finite numbers %s" % (op, name, n, what))
    return a


def _direction(op, name, v):
    size = float(np.linalg.norm(v))
    if not size > 0:
        raise ValueError("%s: the direction of %s has length 0" % (op, name))
    return v / size


def _pieces(n):
    return [slice(s, min(s + _CHUNK, n)) for s in range(0, n, _CHUNK)]


def _each(work, n):
    """``work(slice)`` for all pieces of ``n`` rows, on a few threads."""
    parts = _pieces(n)
    if len(parts) < 2:
        for s in parts:
            work(s)
        return
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(_THREADS) as pool:
        list(pool.map(work, parts))


def _length(v):
    return np.sqrt(np.einsum("ij,ij->i", v, v))


def _spread(e, floor):
    """The eigenvalues e0 <= e1 <= e2 without rounding below 0, nan where there is no spread at all."""
    e = np.maximum(e, 0.0)
    e[~(e.sum(1) > floor)] = np.nan
    return e


def _shape_values(e):
    with np.errstate(invalid="ignore", divide="ignore"):
        return {"curvature": e[:, 0] / e.sum(1), "planarity": (e[:, 1] - e[:, 0]) / e[:, 2],
                "linearity": (e[:, 2] - e[:, 1]) / e[:, 2], "scattering": e[:, 0] / e[:, 2]}


# --------------------------------------------------------------------------- #
# Distance to a mesh                                                           #
# --------------------------------------------------------------------------- #
def _to_triangles(p, a, ab, ac):
    """Distance of each point from its triangle (corner ``a``, sides ``ab`` and ``ac``)."""
    ap = p - a
    d1, d2 = np.einsum("ij,ij->i", ab, ap), np.einsum("ij,ij->i", ac, ap)
    aa, bb, c = np.einsum("ij,ij->i", ab, ab), np.einsum("ij,ij->i", ac, ac), np.einsum("ij,ij->i", ab, ac)
    det = aa * bb - c * c
    with np.errstate(invalid="ignore", divide="ignore"):
        v, w = (bb * d1 - c * d2) / det, (aa * d2 - c * d1) / det
        inside = (v >= 0) & (w >= 0) & (v + w <= 1) & (det > 1e-14 * aa * bb)
        r = ap - np.where(inside, v, 0.0)[:, None] * ab - np.where(inside, w, 0.0)[:, None] * ac
        best = np.where(inside, np.einsum("ij,ij->i", r, r), _INF)
        out = np.flatnonzero(~inside)
        ap, ab, ac = ap[out], ab[out], ac[out]
        edge = np.full(len(out), _INF)
        for start, way in ((ap, ab), (ap, ac), (ap - ab, ac - ab)):
            size = np.einsum("ij,ij->i", way, way)
            t = np.clip(np.where(size > 0, np.einsum("ij,ij->i", start, way) / size, 0.0), 0.0, 1.0)
            r = start - t[:, None] * way
            edge = np.minimum(edge, np.einsum("ij,ij->i", r, r))
    best[out] = edge
    return np.sqrt(best)


def _mesh_arrays(op, name, mesh):
    try:
        v, f = mesh
        v, f = np.asarray(v, np.float64), np.asarray(f)
    except (TypeError, ValueError):
        raise ValueError("%s: %s must be a mesh (vertices, faces)" % (op, name)) from None
    if v.ndim != 2 or v.shape[1] != 3 or f.ndim != 2 or f.shape[1] != 3 or f.dtype.kind not in "iu" or not len(f):
        raise ValueError("%s: %s must be a mesh: vertices (V, 3) and at least one triangle in faces (F, 3), got %s and %s"
                         % (op, name, v.shape, f.shape))
    if f.min() < 0 or f.max() >= len(v) or not np.isfinite(v).all():
        raise ValueError("%s: %s has faces that name no vertex, or vertices that are not finite" % (op, name))
    return v, f


def _mesh_distance(p, v, f):
    """Exact distance to the nearest triangle. Large triangles are cut for the search only, so that the distance to the
    centre of a piece, less its radius, is a useful lower limit."""
    from scipy.spatial import cKDTree
    a, ab, ac = v[f[:, 0]], v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]
    if len(f) <= 12:                                   # as many as a box has: simply all of them
        few = np.full(len(p), _INF)

        def every(s):
            for k in range(len(f)):
                few[s] = np.minimum(few[s], _to_triangles(p[s], *(np.broadcast_to(x[k], p[s].shape) for x in (a, ab, ac))))
        _each(every, len(p))
        return few
    area = 0.5 * _length(np.cross(ab, ac))
    side = np.maximum(np.maximum(_length(ab), _length(ac)), _length(ac - ab))
    want = max(math.sqrt(max(float(area.sum()), 0.0) / max(20000, len(f))) * 2.0, float(side.max()) / 256.0)
    cut = np.ones(len(f), np.int64) if not want > 0 else np.maximum(np.ceil(side / want), 1).astype(np.int64)
    centres, radii, owner = [], [], []
    for m in np.unique(cut).tolist():                  # at most 256 different ones
        k = np.flatnonzero(cut == m)
        i, j = np.meshgrid(np.arange(m), np.arange(m), indexing="ij")
        lower = (i + j < m).ravel()
        upper = (i + j < m - 1).ravel()
        s = np.r_[(i.ravel()[lower] + 1 / 3), (i.ravel()[upper] + 2 / 3)] / m
        t = np.r_[(j.ravel()[lower] + 1 / 3), (j.ravel()[upper] + 2 / 3)] / m
        centres.append((a[k][:, None] + s[None, :, None] * ab[k][:, None] + t[None, :, None] * ac[k][:, None])
                       .reshape(-1, 3))
        radii.append(np.repeat(side[k] / m * 0.6666666666666667, s.size))    # a corner is at most 2/3 of a side away
        owner.append(np.repeat(k, s.size))
    centres, radii, owner = np.concatenate(centres), np.concatenate(radii), np.concatenate(owner)
    tree, widest = cKDTree(centres), float(radii.max())
    out = np.full(len(p), _INF)

    def look(rows, k):
        """Try the k nearest pieces; the rows for which a piece further out could still be nearer."""
        far, at = tree.query(p[rows], k)
        far, at = far.reshape(len(rows), k), at.reshape(len(rows), k)
        best = out[rows]
        for c in range(k):
            ask = np.flatnonzero(far[:, c] - radii[at[:, c]] < best)
            if ask.size:
                o = owner[at[ask, c]]
                best[ask] = np.minimum(best[ask], _to_triangles(p[rows[ask]], a[o], ab[o], ac[o]))
        out[rows] = best
        return rows[far[:, -1] - widest < best]

    def work(s):
        rows, k = np.arange(s.start, s.stop), min(6, len(centres))
        while rows.size:
            block = max(1, 3000000 // k)               # a far point may have to look at very many pieces
            rows = np.concatenate([look(rows[b:b + block], k) for b in range(0, len(rows), block)])
            if k == len(centres):
                break
            k = min(6 * k, len(centres))
    _each(work, len(p))
    return out


def _cloud_distance(p, q):
    from scipy.spatial import cKDTree
    return cKDTree(q).query(p, 1, workers=_THREADS)[0]


# --------------------------------------------------------------------------- #
# The values of a point                                                        #
# --------------------------------------------------------------------------- #
class _Values:
    def __init__(self, op, cloud, k, radius, reference, up):
        self.op, self.cloud, self.p, self.notes = op, cloud, cloud["points"], []
        self.k = _whole(op, "k", k)
        self.radius = None if radius is None else _size(op, "radius", radius)
        self.up = _direction(op, "up", _vector(op, "up", up, 3, "(x, y, z)"))
        if reference is not None and not isinstance(reference, Mapping):
            raise ValueError("%s: reference must be a dict such as {'plane': (0, 0, 1, 0)}" % op)
        self.reference = dict(reference or {})
        lost = [r for r in self.reference if r not in _REFERENCES]
        if lost:
            raise ValueError("%s: unknown reference %r; there are %s" % (op, lost[0], ", ".join(_REFERENCES)))
        self._near = self._fit = None
        self.sloping = False                           # the direction of the fitted plane is wanted as well

    def _given(self, kind, n=None):
        if kind not in self.reference:
            raise ValueError("%s: the distance from a %s needs reference={%r: ...}, %s"
                             % (self.op, kind, kind, _REFERENCES[kind]))
        v = self.reference[kind]
        return v if n is None else _vector(self.op, "reference %r" % kind, v, n, _REFERENCES[kind])

    def _neighbours(self):
        """Distances (N, k) of the k nearest other points, and rows (N, k + 1): the point itself, then those."""
        if self._near is None:
            from scipy.spatial import cKDTree
            n = len(self.p)
            k = min(self.k, n - 1)
            if k < self.k:
                self.notes.append("k = %d: there are only %d other points" % (self.k, max(n - 1, 0)))
            if k < 1:
                self._near = np.zeros((n, 0)), np.zeros((n, 0), np.int64)
            else:
                d, at = cKDTree(self.p).query(self.p, k + 1, workers=_THREADS)
                # Among points at one place the tree may give another one first, or leave the point itself out.
                me = np.arange(n)[:, None]
                own = at == me
                own[~own.any(1), -1] = True            # not there: k + 1 others at distance 0, one is too many
                self._near = d[~own].reshape(n, k), np.hstack([me, at[~own].reshape(n, k)])
        return self._near

    def own(self):
        n = len(self.p)
        return {"x": self.p[:, 0], "y": self.p[:, 1], "z": self.p[:, 2],
                "index": self.cloud.get("index", np.arange(n, dtype=np.int64))}

    def normal(self):
        if "normals" not in self.cloud:
            raise ValueError("%s: the cloud carries no normals (nx, ny, nz); estimate_normals computes them, slope_deg "
                             "needs none" % self.op)
        n = self._unit_normals()
        return {"nx": n[:, 0], "ny": n[:, 1], "nz": n[:, 2]}

    def _unit_normals(self):
        n = self.cloud["normals"].astype(np.float64)
        size = _length(n)[:, None]
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(size > 0, n / size, np.nan)

    def color(self):
        if "colors" not in self.cloud:
            raise ValueError("%s: the cloud carries no colours" % self.op)
        c = self.cloud["colors"]
        r, g, b = c.T
        top, low = c.max(1), c.min(1)
        span = top - low
        with np.errstate(invalid="ignore", divide="ignore"):
            hue = np.where(top == r, (g - b) / span, np.where(top == g, 2 + (b - r) / span, 4 + (r - g) / span))
            hue = np.where(span > 0, np.mod(hue * 60.0, 360.0), np.nan)
            return {"red": r, "green": g, "blue": b, "brightness": 0.299 * r + 0.587 * g + 0.114 * b,
                    "saturation": np.where(top > 0, span / top, np.nan), "hue_deg": hue}

    def _fitted(self):
        """Spread of the point and its neighbours; with ``sloping`` also |cosine| of the angle between normal and up."""
        if self._fit is None:
            n = len(self.p)
            at = self._neighbours()[1]
            e, up = np.full((n, 3), np.nan), np.full(n, np.nan)
            if at.shape[1] >= 4:
                def work(s):
                    nb = self.p[at[s]]
                    floor = (1e-12 * np.abs(nb).max((1, 2))) ** 2          # of these points: a far one elsewhere is no reason
                    nb = nb - nb.mean(1, keepdims=True)
                    cov = np.einsum("nki,nkj->nij", nb, nb)
                    if self.sloping:
                        e[s], way = np.linalg.eigh(cov)
                        up[s] = np.abs(way[:, :, 0] @ self.up)
                    else:
                        e[s] = np.linalg.eigvalsh(cov)
                    e[s] = _spread(e[s], floor)
                _each(work, n)
            up[~(e[:, 1] - e[:, 0] > 1e-9 * e[:, 2])] = np.nan             # a line or a ball has no normal
            self._fit = {"spread": e, "axis": up}
        return self._fit

    def slope(self):
        c = np.abs(self._unit_normals() @ self.up) if "normals" in self.cloud else self._fitted()["axis"]
        return {"slope_deg": np.degrees(np.arccos(np.minimum(c, 1.0)))}

    def near(self):
        d = self._neighbours()[0]
        if not d.shape[1]:
            none = np.full(len(self.p), np.nan)
            return {"neighbor_distance": none, "nearest_distance": none}
        return {"neighbor_distance": d.mean(1), "nearest_distance": d[:, 0]}

    def count(self):
        if self.radius is None:
            raise ValueError("%s: the number of neighbors needs radius=..." % self.op)
        from scipy.spatial import cKDTree
        n = cKDTree(self.p).query_ball_point(self.p, self.radius, workers=_THREADS, return_length=True)
        return {"neighbors": np.asarray(n, np.int64) - 1}

    def shape(self):
        return _shape_values(self._fitted()["spread"])

    def plane(self):
        v = self._given("plane", 4)
        size = float(np.linalg.norm(v[:3]))
        if not size > 0:
            raise ValueError("%s: the plane %s has no direction" % (self.op, v.tolist()))
        h = (self.p @ v[:3] + v[3]) / size
        return {"height": h, "plane_distance": np.abs(h)}

    def point(self):
        return {"point_distance": _length(self.p - self._given("point", 3))}

    def _off_axis(self, kind, v):
        way = _direction(self.op, "the " + kind, v[3:6])
        q = self.p - v[:3]
        return _length(q - (q @ way)[:, None] * way)

    def line(self):
        return {"line_distance": self._off_axis("line", self._given("line", 6))}

    def sphere(self):
        v = self._given("sphere", 4)
        return {"sphere_distance": _length(self.p - v[:3]) - _size(self.op, "the radius of the sphere", float(v[3]))}

    def cylinder(self):
        v = self._given("cylinder", 7)
        r = _size(self.op, "the radius of the cylinder", float(v[6]))
        return {"cylinder_distance": self._off_axis("cylinder", v) - r}

    def cloud_(self):
        q = _as_cloud("%s: reference 'cloud'" % self.op, self._given("cloud"))["points"]
        if not len(q):
            raise ValueError("%s: the reference cloud has no points" % self.op)
        return {"cloud_distance": _cloud_distance(self.p, q)}

    def mesh(self):
        v, f = _mesh_arrays(self.op, "reference 'mesh'", self._given("mesh"))
        return {"mesh_distance": _mesh_distance(self.p, v, f)}


def _ready(values):
    """The items that can be computed with what was given."""
    out = []
    for name, i in CLOUD_ITEMS.items():
        g = i["group"]
        if (g == "normal" and "normals" not in values.cloud or g == "color" and "colors" not in values.cloud
                or g == "count" and values.radius is None or g in _REFERENCES and g not in values.reference):
            continue
        out.append(name)
    return out


def _table(values, names):
    """Name → one value per point. A value the cloud carries goes before one that would be computed."""
    carried = values.cloud["attributes"]
    names = [names] if isinstance(names, str) else list(names)
    lost = [n for n in names if n not in carried and n not in CLOUD_ITEMS]
    if lost:
        import difflib
        every = list(CLOUD_ITEMS) + list(carried)
        close = difflib.get_close_matches(str(lost[0]), every, 3)
        raise selectcond.ConditionError("%s: unknown name %r%s. The names are: %s" % (
            values.op, lost[0], " (close: %s)" % ", ".join(close) if close else "", ", ".join(every)))
    out, done = {}, {}
    values.sloping = "slope_deg" in names and "slope_deg" not in carried
    for n in dict.fromkeys(names):
        if n in carried:
            out[n] = carried[n]
            if n in CLOUD_ITEMS:
                values.notes.append("%s is the value the cloud carries, it was not computed" % n)
            continue
        g = CLOUD_ITEMS[n]["group"]
        if g not in done:
            done[g] = getattr(values, g + "_" if g == "cloud" else g)()
        out[n] = done[g][n]
    return out


def cloud_features(cloud: Any, names: Union[str, Iterable[str], None] = None, *, k: int = 16,
                   radius: Optional[float] = None, reference: Optional[Mapping[str, Any]] = None,
                   up: Sequence[float] = (0.0, 0.0, 1.0)) -> dict:
    """Measure every point of a cloud: a table with one value per point for each name.

    Parameters
    ----------
    cloud : dict or array (N, 3)
        A cloud (see ``cloud_make``) or plain points.
    names : str or list of str, optional
        The values wanted, see :data:`CLOUD_ITEMS`, or attributes of the cloud. Default: all that can be computed with
        what is given (that takes longer: only what is asked for is computed).
    k : int
        Neighbours used for ``neighbor_distance``, ``curvature``, ``planarity``, ``linearity``, ``scattering`` and
        ``slope_deg``.
    radius : float, optional
        For ``neighbors``, the number of other points within it.
    reference : dict, optional
        What to measure distances from: ``{"plane": (a, b, c, d)}`` for ``height`` and ``plane_distance``; ``"point"``
        (x, y, z), ``"line"`` (point, direction), ``"sphere"`` (centre, radius), ``"cylinder"`` (point on the axis,
        direction, radius), ``"cloud"`` or ``"mesh"`` (vertices, faces).
    up : (x, y, z)
        The upward direction, for ``slope_deg``.

    Returns
    -------
    dict
        Name → array (N,). A value that does not exist is ``nan``.
        A cloud with no points gives an empty table (reason: a selection may be empty).

    Examples
    --------
        >>> t = cloud_features([(0, 0, 0), (0, 0, 3), (4, 0, 0)], ["height", "nearest_distance"],
        ...                    reference={"plane": (0, 0, 1, -1)})
        >>> t["height"].tolist(), t["nearest_distance"].tolist()
        ([-1.0, 2.0, -1.0], [3.0, 3.0, 4.0])
    """
    op = "cloud_features"
    c = _as_cloud(op, cloud)
    v = _Values(op, c, k, radius, reference, up)
    return _table(v, _ready(v) + [n for n in c["attributes"] if n not in CLOUD_ITEMS] if names is None else names)


# --------------------------------------------------------------------------- #
# Selecting points                                                             #
# --------------------------------------------------------------------------- #
def _answer(c, keep, undecided=(), reasons=None, notes=(), **more):
    rows = np.flatnonzero(keep)
    number = c.get("index", np.arange(len(keep), dtype=np.int64))
    out = _take(c, rows)
    out["notes"] = list(dict.fromkeys(c.get("notes", []) + list(notes)))
    out.update(keep=keep, dropped=number[~keep], undecided=number[np.asarray(undecided, np.int64)],
               dropped_share=1.0 - len(rows) / len(keep) if len(keep) else 0.0)
    if reasons is not None:
        out["reasons"] = reasons
    out.update(more)
    return out


def cloud_select(cloud: Any, condition: Any, *, missing: str = "drop", k: int = 16, radius: Optional[float] = None,
                 reference: Optional[Mapping[str, Any]] = None, up: Sequence[float] = (0.0, 0.0, 1.0)) -> dict:
    """Select points by a condition on their values, for example ``"height > 0.1 and curvature < 0.01"``.

    Parameters
    ----------
    cloud : dict or array (N, 3)
        A cloud (see ``cloud_make``) or plain points.
    condition : str
        A condition on the names of :data:`CLOUD_ITEMS` and on the attributes of the cloud: ``"label == 3"``,
        ``"slope_deg < 10 and z in [0, 0.5]"``, ``"not outlier(plane_distance, 5)"``, ``"bottom(point_distance, 100)"``.
        The language is described in :mod:`selectcond`; row numbers in ``like`` and ``nearest`` are rows of ``cloud``.
    missing : str
        A point without a value that the condition needs is dropped (``"drop"``, default), kept (``"keep"``) or refused
        (``"error"``); it is listed in ``undecided`` in any case.
    k, radius, reference, up
        As in :func:`cloud_features`.

    Returns
    -------
    dict
        The cloud of the selected points with all their values, ``index`` (their rows in the first cloud), and:
        ``keep`` (yes/no for each point of the input), ``dropped`` and ``undecided`` (numbers in the first cloud),
        ``dropped_share`` (0 to 1), ``reasons`` (texts for the first 1000 dropped points), ``condition``, ``notes``.
        A cloud with no points gives an empty selection (reason: a selection may be empty).

    Examples
    --------
        >>> r = cloud_select([(0, 0, 0), (0, 0, 2), (1, 0, 3)], "z > 1 and x < 0.5")
        >>> r["index"].tolist(), r["reasons"]
        ([1], ['z = 0 (asked: z > 1)', 'x = 1 (asked: x < 0.5)'])
    """
    op = "cloud_select"
    c = _as_cloud(op, cloud)
    cond = selectcond.condition(condition)
    v = _Values(op, c, k, radius, reference, up)
    sel = selectcond.select_rows(_table(v, cond.names), cond, missing=missing, periods={"hue_deg": 360.0})
    return _answer(c, sel.keep, sel.missing, sel.reasons(sel.dropped[:_MAX_REASONS]), v.notes + sel.notes,
                   condition=sel.condition)


def cloud_remove_outliers(cloud: Any, limit: float = 5.0, *, measure: str = "neighbor_distance", side: str = "high",
                          group: Optional[str] = None, k: int = 16, radius: Optional[float] = None,
                          reference: Optional[Mapping[str, Any]] = None) -> dict:
    """Remove the points whose distance is far from the usual one, judged by median and MAD.

    Without further arguments these are the stray points: their mean distance to the ``k`` nearest points is more than
    ``limit`` MAD above the median (MAD: the median distance from the median). With ``measure="plane_distance"`` and a
    ``reference`` plane they are the points off that plane, and so on.

    Parameters
    ----------
    cloud : dict or array (N, 3)
        A cloud (see ``cloud_make``) or plain points.
    limit : float
        How many MAD are allowed. Smaller removes more.
    measure : str
        The value that is judged: a name of :data:`CLOUD_ITEMS` or an attribute of the cloud.
    side : str
        ``"high"`` (default), ``"low"`` or ``"both"``: which side of the median is judged.
    group : str, optional
        An attribute such as ``"label"``: each group is judged by its own median. Use it when the groups have different
        densities.
    k, radius, reference
        As in :func:`cloud_features`.

    Returns
    -------
    dict
        As :func:`cloud_select`; ``keep`` marks the good points of the input. ``groups`` lists ``rows``, ``median``,
        ``mad`` and ``outliers`` of each group (one in all without ``group``). Where the MAD is 0 or a group has fewer
        than 5 points nothing is judged or removed, and ``notes`` says so.
        A cloud with no points gives an empty selection (reason: a selection may be empty).

    Examples
    --------
        >>> import numpy as np
        >>> p = np.random.default_rng(0).random((500, 3))
        >>> r = cloud_remove_outliers(np.vstack([p, [(9, 9, 9)]]), 8)
        >>> r["dropped"].tolist()
        [500]
    """
    op = "cloud_remove_outliers"
    c = _as_cloud(op, cloud)
    cond = selectcond.outlier(measure, limit, side, by=group)
    if group is not None and group not in c["attributes"]:
        raise ValueError("%s: the cloud has no attribute %r to group by (it has %s)"
                         % (op, group, ", ".join(c["attributes"]) or "none"))
    v = _Values(op, c, k, radius, reference, (0, 0, 1))
    sel = selectcond.select_rows(_table(v, cond.names), ~cond, missing="keep")
    groups = {n: a for n, a in sel.checks[0]["groups"].items() if a is not None}
    return _answer(c, sel.keep, sel.missing, sel.reasons(sel.dropped[:_MAX_REASONS]), v.notes + sel.notes,
                   condition=sel.condition, groups=groups)


#: Share of the coordinates that take part in a value by which that value may be off (64 roundings).
_ROUNDING = 64 * float(np.finfo(np.float64).eps)


def _in_polygon(p, poly):
    """Even-odd rule for (N, 2) points; the border counts as inside."""
    odd, edge = np.zeros(len(p), bool), np.zeros(len(p), bool)
    x, y = p[:, 0], p[:, 1]
    for (x0, y0), (x1, y1) in zip(poly, np.roll(poly, -1, 0)):
        cross = (x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)
        edge |= ((cross == 0) & (x >= min(x0, x1)) & (x <= max(x0, x1)) & (y >= min(y0, y1)) & (y <= max(y0, y1)))
        if y0 != y1:
            odd ^= ((y0 > y) != (y1 > y)) & ((cross > 0) == (y1 > y0))
    return odd | edge


def _tilted(op, box, p):
    if not isinstance(box, Mapping) or "axes" not in box:
        raise ValueError("%s: tilted_box must be the answer of obb or smallest_box3, or {'center': (3,), 'axes': (3, 3) "
                         "with one axis per column, 'extents': the three half lengths}" % op)
    if "extents" in box:
        parts = box.get("center"), box["axes"], box["extents"]
    elif {"cd", "cr", "cc", "l1", "l2", "l3"} <= set(box):                 # measure3d: one axis per row
        parts = [box[n] for n in ("cd", "cr", "cc")], np.asarray(box["axes"]).T, [box[n] for n in ("l1", "l2", "l3")]
    else:
        raise ValueError("%s: tilted_box lacks 'extents', the three half lengths" % op)
    c, axes, half = _vector(op, "the centre of tilted_box", parts[0], 3, "(x, y, z)"), np.asarray(parts[1], np.float64), \
        _vector(op, "the extents of tilted_box", parts[2], 3, "(half lengths)")
    if axes.shape != (3, 3) or not np.allclose(axes.T @ axes, np.eye(3), atol=1e-6) or (half < 0).any():
        raise ValueError("%s: tilted_box needs three axes of length 1 at right angles and half lengths of 0 or more" % op)
    slack = _ROUNDING * ((np.abs(p) + np.abs(c)) @ np.abs(axes) + half)
    return (np.abs((p - c) @ axes) <= half + slack).all(1)


def _in_cylinder(p, s, way, long, radius):
    q = p - s[:3]
    along = q @ way
    off = q - along[:, None] * way
    size = _length(off)
    # Rounding of each part, for this point only; what lies along the axis does not blur the distance from it.
    part = np.abs(p) + np.abs(s[:3]) + np.abs(along)[:, None] * np.abs(way)
    turn = float(np.abs(s[:6]).max()) / long           # the ends are rounded too, which tilts the axis
    end = _ROUNDING * (part @ np.abs(way) + long + turn * size)
    with np.errstate(invalid="ignore", divide="ignore"):
        side = np.where(size > 0, np.einsum("ij,ij->i", np.abs(off), part) / size, 0.0)
    return (along >= -end) & (along <= long + end) & (size <= radius + _ROUNDING * (side + radius + turn * np.abs(along)))


def cloud_select_in(cloud: Any, *, box: Optional[Sequence[float]] = None, tilted_box: Optional[Mapping[str, Any]] = None,
                    sphere: Optional[Sequence[float]] = None, cylinder: Optional[Sequence[float]] = None,
                    plane: Optional[Sequence[float]] = None, polygon: Any = None,
                    z_range: Optional[Sequence[float]] = None, outside: bool = False) -> dict:
    """Select the points inside a box, a tilted box, a sphere, a cylinder or a polygon seen from above, or beside a plane.

    Exactly one shape is given. The border counts as inside.

    Parameters
    ----------
    cloud : dict or array (N, 3)
        A cloud (see ``cloud_make``) or plain points.
    box : (x_min, y_min, z_min, x_max, y_max, z_max)
        A box along the axes; ``inf`` leaves a side open.
    tilted_box : dict
        The answer of ``obb`` or ``smallest_box3``, or ``{"center", "axes", "extents"}`` (one axis per column, half
        lengths).
    sphere : (x, y, z, radius)
        A ball.
    cylinder : (x1, y1, z1, x2, y2, z2, radius)
        A cylinder from the middle of one end to the middle of the other.
    plane : (a, b, c, d)
        The side where ``a x + b y + c z + d >= 0``.
    polygon : array (M, 2)
        Corners (x, y) of a polygon seen from above (along z), with ``z_range=(z_min, z_max)`` if the height matters.
    z_range : (z_min, z_max)
        Only together with ``polygon``.
    outside : bool
        Take the points that are not inside.

    Returns
    -------
    dict
        The cloud of the selected points with all their values and ``index``, ``keep``, ``dropped``, ``undecided``
        (empty) and ``dropped_share`` as in :func:`cloud_select`.
        A cloud with no points gives an empty selection (reason: a selection may be empty).

    Examples
    --------
        >>> cloud_select_in([(0, 0, 0), (2, 0, 0), (0, 5, 0)], box=(-1, -1, -1, 3, 1, 1))["index"].tolist()
        [0, 1]
    """
    op = "cloud_select_in"
    c = _as_cloud(op, cloud)
    p = c["points"]
    given = {n: v for n, v in (("box", box), ("tilted_box", tilted_box), ("sphere", sphere), ("cylinder", cylinder),
                               ("plane", plane), ("polygon", polygon)) if v is not None}
    if len(given) != 1:
        raise ValueError("%s: give exactly one of box, tilted_box, sphere, cylinder, plane, polygon (got %s)"
                         % (op, ", ".join(given) or "none"))
    if z_range is not None and polygon is None:
        raise ValueError("%s: z_range goes with polygon only" % op)
    if box is not None:
        b = np.asarray(box, np.float64)
        if b.shape != (6,) or np.isnan(b).any() or (b[:3] > b[3:]).any():
            raise ValueError("%s: box must be (x_min, y_min, z_min, x_max, y_max, z_max) with each min <= max, got %r"
                             % (op, box))
        keep = ((p >= b[:3]) & (p <= b[3:])).all(1)
    elif tilted_box is not None:
        keep = _tilted(op, tilted_box, p)
    elif sphere is not None:
        s = _vector(op, "sphere", sphere, 4, "(x, y, z, radius)")
        keep = _length(p - s[:3]) <= _size(op, "the radius of the sphere", float(s[3]), zero=True)
    elif cylinder is not None:
        s = _vector(op, "cylinder", cylinder, 7, "(x1, y1, z1, x2, y2, z2, radius)")
        way, long = _direction(op, "cylinder", s[3:6] - s[:3]), float(np.linalg.norm(s[3:6] - s[:3]))
        keep = _in_cylinder(p, s, way, long, _size(op, "the radius of the cylinder", float(s[6])))
    elif plane is not None:
        s = _vector(op, "plane", plane, 4, "(a, b, c, d)")
        _direction(op, "plane", s[:3])
        keep = p @ s[:3] + s[3] >= 0
    else:
        a = np.asarray(polygon, np.float64)
        if a.ndim != 2 or a.shape[1] != 2 or len(a) < 3 or not np.isfinite(a).all():
            raise ValueError("%s: polygon must hold at least 3 corners (x, y), got shape %s" % (op, a.shape))
        keep = np.zeros(len(p), bool)
        maybe = ((p[:, :2] >= a.min(0)) & (p[:, :2] <= a.max(0))).all(1)
        if z_range is not None:
            z = np.asarray(z_range, np.float64)
            if z.shape != (2,) or np.isnan(z).any() or z[0] > z[1]:
                raise ValueError("%s: z_range must be (z_min, z_max), got %r" % (op, z_range))
            maybe &= (p[:, 2] >= z[0]) & (p[:, 2] <= z[1])
        at = np.flatnonzero(maybe)
        _each(lambda s: keep.__setitem__(at[s], _in_polygon(p[at[s], :2], a)), len(at))
    return _answer(c, ~keep if outside else keep)


def cloud_select_near(cloud: Any, to: Any, *, distance: Optional[float] = None, count: Optional[int] = None,
                      outside: bool = False) -> dict:
    """Select the points nearest to something: within a distance of points, of another cloud or of a mesh, or the k nearest.

    Parameters
    ----------
    cloud : dict or array (N, 3)
        A cloud (see ``cloud_make``) or plain points.
    to : (x, y, z), array (M, 3), dict or tuple
        One point, several points, a cloud, or a mesh ``(vertices, faces)``.
    distance : float
        The points at most this far away (from the nearest one of several).
    count : int
        The ``count`` nearest points; of equally near ones those that come first. Together with ``distance``: at most
        that many.
    outside : bool
        With ``distance``: the points further away than that.

    Returns
    -------
    dict
        The cloud of the selected points with all their values, ``distance`` (of each selected point) and ``index``,
        ``keep``, ``dropped``, ``undecided`` (empty), ``dropped_share`` as in :func:`cloud_select`.
        A cloud with no points gives an empty selection (reason: a selection may be empty).

    Examples
    --------
        >>> r = cloud_select_near([(0, 0, 0), (0, 0, 3), (0, 4, 0)], (0, 0, 1), count=2)
        >>> r["index"].tolist(), r["distance"].tolist()
        ([0, 1], [1.0, 2.0])
    """
    op = "cloud_select_near"
    c = _as_cloud(op, cloud)
    p = c["points"]
    if distance is None and count is None:
        raise ValueError("%s: give distance (how far) or count (how many)" % op)
    if outside and (distance is None or count is not None):
        raise ValueError("%s: outside goes with distance only" % op)
    if isinstance(to, tuple) and len(to) == 2 and np.ndim(to[0]) == 2:
        d = _mesh_distance(p, *_mesh_arrays(op, "to", to))
    else:
        if not isinstance(to, Mapping) and np.shape(to) == (3,):
            d = _length(p - _vector(op, "to", to, 3, "(x, y, z)"))
        else:
            q = _as_cloud("%s: to" % op, to)["points"]
            if not len(q):
                raise ValueError("%s: there is nothing in 'to'" % op)
            d = _cloud_distance(p, q)
    keep = np.ones(len(p), bool)
    if distance is not None:
        near = d <= _size(op, "distance", distance, zero=True)
        keep = ~near if outside else near
    if count is not None:
        rows = np.flatnonzero(keep)
        rows = rows[np.argsort(d[rows], kind="stable")[:_whole(op, "count", count)]]
        keep = np.zeros(len(p), bool)
        keep[rows] = True
    return _answer(c, keep, distance=d[keep])


# --------------------------------------------------------------------------- #
# Groups                                                                       #
# --------------------------------------------------------------------------- #
#: Every value of a group of points, in the form of :data:`CLOUD_ITEMS`. ``mean_<name>`` is the mean of an attribute.
GROUP_ITEMS: dict[str, dict] = _items(
    ("label", "-", -_INF, _INF, "own", None, "the number or name of the group in the cloud"),
    ("points", "count", 1, _INF, "own", None, "number of points"),
    ("share", "-", 0, 1, "own", None, "points / all points of the cloud"),
    ("x", "length", -_INF, _INF, "own", None, "mean of the x coordinates"),
    ("y", "length", -_INF, _INF, "own", None, "mean of the y coordinates"),
    ("z", "length", -_INF, _INF, "own", None, "mean of the z coordinates"),
    *[("%s_%s" % (a, e), "length", -_INF, _INF, "box", None, "%s %s coordinate" % (w, a))
      for a in "xyz" for e, w in (("min", "smallest"), ("max", "largest"))],
    *[("size_" + a, "length", 0, _INF, "box", None, "%s_max - %s_min" % (a, a)) for a in "xyz"],
    ("radius", "length", 0, _INF, "own", None, "largest distance of a point from (x, y, z)"),
    ("length", "length", 0, _INF, "axes", None, "extent along the direction of the largest spread"),
    ("breadth", "length", 0, _INF, "axes", None, "extent along the second direction"),
    ("thickness", "length", 0, _INF, "axes", None, "extent along the direction of the smallest spread"),
    ("box_volume", "length^3", 0, _INF, "axes", None, "length * breadth * thickness (not the smallest possible box)"),
    ("hull_volume", "length^3", 0, _INF, "hull", "points on one plane", "volume of the convex hull"),
    ("density", "1/length^3", 0, _INF, "axes", "box_volume 0", "points / box_volume"),
    *[("axis_" + a, "-", -1, 1, "axes", "no longest direction (disc, ball, a single place)",
       "%s part of the direction of the largest spread; its largest part is positive" % a) for a in "xyz"],
    *[("normal_" + a, "-", -1, 1, "axes", "no thinnest direction (rod, ball, a single place)",
       "%s part of the direction of the smallest spread; its largest part is positive" % a) for a in "xyz"],
    ("curvature", "-", 0, 1 / 3, "axes", "all points at one place", "as for a point, over the whole group"),
    ("planarity", "-", 0, 1, "axes", "all points at one place", "(e1 - e0) / e2 of the whole group: 1 is a flat plate as broad as long"),
    ("linearity", "-", 0, 1, "axes", "all points at one place", "1 is a rod"),
    ("scattering", "-", 0, 1, "axes", "all points at one place", "1 is a ball or a cube"),
    ("red", "-", 0, 1, "color", "no colours", "mean red"),
    ("green", "-", 0, 1, "color", "no colours", "mean green"),
    ("blue", "-", 0, 1, "color", "no colours", "mean blue"),
)


class _Groups:
    """The points of a cloud, sorted by group."""

    def __init__(self, op, cloud, group, none):
        self.op, self.cloud, self.notes = op, cloud, []
        if none is not None and (isinstance(none, bool) or none not in (0, -1)):
            raise ValueError("%s: none must be 0 (0 is no group, groups count from 1) or -1 (negative is no group, groups "
                             "count from 0), got %r" % (op, none))
        have = cloud["attributes"]
        if not isinstance(group, str) or group not in have:
            raise ValueError("%s: the cloud has no attribute %r to group by (it has %s). segment3d.euclidean_cluster gives "
                             "one number per point: cloud_make(cloud, attributes={'label': numbers})"
                             % (op, group, ", ".join(have) or "none"))
        v = have[group]
        if v.dtype.kind == "f":
            some = ~np.isnan(v)
            if not (v[some] == np.floor(v[some])).all():
                raise ValueError("%s: attribute %r holds decimals, not group numbers" % (op, group))
        else:
            some = np.ones(len(v), bool)
        if v.dtype.kind in "iuf":
            negative, zero = bool((v < 0).any()), bool((v == 0).any())
            if none == 0 and negative:
                raise ValueError("%s: none=0 says that groups count from 1, but attribute %r has negative numbers" % (op, group))
            if none is None and zero and not negative:
                raise ValueError("%s: attribute %r has 0 and no negative number, so it is open whether 0 is a group. Say none=0 "
                                 "(0 is no group, groups count from 1) or none=-1 (0 is a group, negative is none, as from "
                                 "euclidean_cluster); group_label_convert changes one into the other" % (op, group))
            if none is None and negative:
                self.notes.append("%s has negative numbers: read as groups from 0, negative is no group" % group)
            some &= ~(v == 0) if none == 0 else ~(v < 0)
        rows = np.flatnonzero(some)
        self.labels, of = np.unique(v[rows], return_inverse=True)
        if self.labels.dtype.kind == "f":
            self.labels = self.labels.astype(np.int64)
        of = of.reshape(-1)
        order = np.argsort(of, kind="stable")
        self.rows, self.of = rows[order], of[order]    # points by group, and the group of each
        self.counts = np.bincount(of, minlength=len(self.labels))
        self.start = np.r_[0, np.cumsum(self.counts)[:-1]].astype(np.int64)
        self.outside = len(v) - len(rows)
        self.p = cloud["points"][self.rows]
        self.centre = self._mean(self.p) if len(self.labels) else np.zeros((0, 3))
        if len(self.labels):                           # a second pass, for coordinates far from the origin
            self.centre = self.centre + self._mean(self.p - self.centre[self.of])

    def _mean(self, v):
        v = v.astype(np.float64)
        total = np.add.reduceat(v, self.start, axis=0)
        return total / (self.counts if v.ndim == 1 else self.counts[:, None])

    def own(self):
        q = self.p - self.centre[self.of]
        return {"label": self.labels, "points": self.counts.astype(np.int64),
                "share": self.counts / max(len(self.cloud["points"]), 1),
                "x": self.centre[:, 0], "y": self.centre[:, 1], "z": self.centre[:, 2],
                "radius": np.maximum.reduceat(_length(q), self.start)}

    def box(self):
        low, high = np.minimum.reduceat(self.p, self.start, 0), np.maximum.reduceat(self.p, self.start, 0)
        out = {}
        for j, a in enumerate("xyz"):
            out.update({a + "_min": low[:, j], a + "_max": high[:, j], "size_" + a: high[:, j] - low[:, j]})
        return out

    def axes(self):
        q = self.p - self.centre[self.of]
        cov = np.add.reduceat(np.einsum("ni,nj->nij", q, q), self.start, 0)
        e, v = np.linalg.eigh(cov)
        floor = (1e-12 * np.maximum.reduceat(np.abs(self.p).max(1), self.start)) ** 2
        e = np.maximum(e, 0.0)
        none = ~(e.sum(1) > floor)
        s = np.einsum("nj,njk->nk", q, v[self.of])
        size = np.maximum.reduceat(s, self.start, 0) - np.minimum.reduceat(s, self.start, 0)
        out = {"length": size[:, 2], "breadth": size[:, 1], "thickness": size[:, 0], "box_volume": size.prod(1)}
        with np.errstate(divide="ignore"):
            out["density"] = np.where(out["box_volume"] > 0, self.counts / out["box_volume"], np.nan)
        for name, j, other in (("axis_", 2, 1), ("normal_", 0, 1)):
            a = v[:, :, j]
            big = np.take_along_axis(a, np.abs(a).argmax(1)[:, None], 1)
            a = a * np.where(big < 0, -1.0, 1.0)
            a[none | ~(np.abs(e[:, j] - e[:, other]) > 1e-9 * e[:, 2])] = np.nan
            out.update({name + "xyz"[i]: a[:, i] for i in range(3)})
        e[none] = np.nan
        out.update(_shape_values(e))
        return out

    def hull(self):
        from scipy.spatial import ConvexHull, QhullError
        out = np.full(len(self.labels), np.nan)
        for g, (s, n) in enumerate(zip(self.start.tolist(), self.counts.tolist())):
            if n > 3:
                try:
                    out[g] = ConvexHull(self.p[s:s + n] - self.centre[g]).volume
                except QhullError:                     # all on one plane
                    pass
        return {"hull_volume": out}

    def color(self):
        if "colors" not in self.cloud:
            raise ValueError("%s: the cloud carries no colours" % self.op)
        c = self._mean(self.cloud["colors"][self.rows])
        return {"red": c[:, 0], "green": c[:, 1], "blue": c[:, 2]}

    def table(self, names):
        have = {"mean_" + n: n for n, v in self.cloud["attributes"].items() if v.dtype.kind in "biuf"}
        if names is None:
            names = [n for n, i in GROUP_ITEMS.items() if i["group"] != "color" or "colors" in self.cloud]
        names = list(dict.fromkeys([names] if isinstance(names, str) else names))
        lost = [n for n in names if n not in GROUP_ITEMS and n not in have]
        if lost:
            import difflib
            every = list(GROUP_ITEMS) + list(have)
            close = difflib.get_close_matches(str(lost[0]), every, 3)
            raise selectcond.ConditionError("%s: unknown name %r%s. The names are: %s" % (
                self.op, lost[0], " (close: %s)" % ", ".join(close) if close else "", ", ".join(every)))
        if not len(self.labels):
            return {n: np.zeros(0, np.int64 if n in ("points", "label") else np.float64) for n in names}
        out, done = {}, {}
        for n in names:
            if n in have:
                out[n] = self._mean(self.cloud["attributes"][have[n]][self.rows])
                continue
            g = GROUP_ITEMS[n]["group"]
            if g not in done:
                done[g] = getattr(self, g)()
            out[n] = done[g][n]
        return out


def cloud_groups(cloud: Any, names: Union[str, Iterable[str], None] = None, *, group: str = "label",
                 none: Optional[int] = None) -> dict:
    """Measure the groups (clusters) of a point cloud: a table with one row per group.

    Parameters
    ----------
    cloud : dict
        A cloud with an attribute that holds the group of each point, for example from ``euclidean_cluster``:
        ``cloud_make(points, attributes={"label": numbers})``. Points with ``nan`` are in no group.
    names : str or list of str, optional
        The values wanted, see :data:`GROUP_ITEMS`, or ``mean_<attribute>``. Default: all of :data:`GROUP_ITEMS`.
    group : str
        The attribute with the groups.
    none : int, optional
        Which number means "in no group": ``0`` (groups count from 1) or ``-1`` (every negative one; groups count from 0, as
        ``euclidean_cluster`` gives them). Without it negative numbers settle the matter; a 0 without any negative number
        is refused, because it could mean either.

    Returns
    -------
    dict
        Name → array with one entry per group, in ascending order of ``label``, which keeps the number of the cloud.
        A value that does not exist is ``nan``. A cloud with no points gives an empty table
        (reason: a selection may be empty).

    Examples
    --------
        >>> c = {"points": [(0, 0, 0), (4, 0, 0), (9, 9, 9), (5, 5, 5)], "attributes": {"label": [7, 7, 3, -1]}}
        >>> t = cloud_groups(c, ["label", "points", "size_x"])
        >>> t["label"].tolist(), t["points"].tolist(), t["size_x"].tolist()
        ([3, 7], [1, 2], [0.0, 4.0])
    """
    op = "cloud_groups"
    return _Groups(op, _as_cloud(op, cloud), group, none).table(names)


def _by_label(op, node, labels):
    """The condition with the group numbers of ``like`` and ``nearest`` turned into rows of the table."""
    if node[0] in ("and", "or", "then"):
        return (node[0], tuple(_by_label(op, c, labels) for c in node[1]))
    if node[0] == "not":
        return ("not", _by_label(op, node[1], labels))
    if node[0] in ("like", "nearest") and node[1][0] == "row":
        at = np.flatnonzero(labels == node[1][1]) if labels.dtype.kind in "iu" else ()
        if not len(at):
            raise ValueError("%s: %s names group %d, which is not in the cloud" % (op, node[0], node[1][1]))
        return (node[0], ("row", int(at[0]))) + node[2:]
    return node


def cloud_select_groups(cloud: Any, condition: Any = None, *, group: str = "label", none: Optional[int] = None,
                        at: Any = None, missing: str = "drop") -> dict:
    """Select whole groups (clusters) of a point cloud by a condition, or the groups at given places.

    Parameters
    ----------
    cloud : dict
        A cloud with an attribute that holds the group of each point, as for :func:`cloud_groups`.
    condition : str, optional
        A condition on the names of :data:`GROUP_ITEMS` and on ``mean_<attribute>``: ``"points > 100 and planarity >
        0.9"``, ``"top(points, 3)"`` (the three largest), ``"like(7, 20%, length, breadth)"`` (as long and broad as group
        7). Numbers in ``like`` and ``nearest`` are numbers of groups.
    group : str
        The attribute with the groups.
    none : int, optional
        Which number means "in no group", ``0`` or ``-1``, as in :func:`cloud_groups`.
    at : (x, y, z) or array (M, 3), optional
        The groups of the points nearest to these places (a click). Together with ``condition`` both must hold.
    missing : str
        For a group without a value that the condition needs, as in :func:`cloud_select`.

    Returns
    -------
    dict
        The cloud of all points in the selected groups; their numbers do not change. ``groups`` holds the selected
        ones, ``dropped_groups`` the others with a text for each in ``reasons``; ``index``, ``keep``, ``dropped``,
        ``undecided`` and ``dropped_share`` are about the points, as in :func:`cloud_select`. Points in no group are
        dropped and counted in ``notes``.
        A cloud with no points gives an empty selection (reason: a selection may be empty).

    Examples
    --------
        >>> c = {"points": [(0, 0, 0), (4, 0, 0), (9, 9, 9), (5, 5, 5)], "attributes": {"label": [7, 7, 3, -1]}}
        >>> r = cloud_select_groups(c, "points > 1")
        >>> r["groups"].tolist(), r["index"].tolist(), r["reasons"]
        ([7], [0, 1], ['points = 1 (asked: points > 1)'])
    """
    op = "cloud_select_groups"
    c = _as_cloud(op, cloud)
    if condition is None and at is None:
        raise ValueError("%s: give a condition, or places in at" % op)
    g = _Groups(op, c, group, none)
    n = len(g.labels)
    chosen, why, more = np.ones(n, bool), [""] * n, {}
    notes = g.notes + (["%d points are in no group" % g.outside] if g.outside else [])
    undecided = np.zeros(n, bool)
    if condition is not None:
        cond = selectcond.condition(condition)
        text = str(cond)
        if n:
            _by_label(op, cond._node, g.labels)                  # only to refuse a number that is not there
        sel = selectcond._select(g.table(cond.names), cond, missing, numbers=g.labels, each="group")
        chosen, notes, more["condition"] = sel.keep.copy(), notes + sel.notes, text
        undecided[sel.missing] = True
        for row, t in zip(sel.dropped.tolist(), sel.reasons()):
            why[row] = t
    if at is not None:
        places = _as_cloud("%s: at" % op, np.atleast_2d(np.asarray(at, np.float64)))["points"]
        there = np.zeros(n, bool)
        if len(g.p) and len(places):
            from scipy.spatial import cKDTree
            there[g.of[cKDTree(g.p).query(places)[1]]] = True
        for row in np.flatnonzero(chosen & ~there).tolist():
            why[row] = "no place in at is nearest to it"
        chosen &= there
    keep, open_ = np.zeros(len(c["points"]), bool), np.zeros(len(c["points"]), bool)
    keep[g.rows] = chosen[g.of]
    open_[g.rows] = undecided[g.of]
    return _answer(c, keep, np.flatnonzero(open_), [why[k] for k in np.flatnonzero(~chosen).tolist()], notes,
                   groups=g.labels[chosen], dropped_groups=g.labels[~chosen], **more)
