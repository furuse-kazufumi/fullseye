# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Fixed inputs, structuring elements and the case list of the run-morphology benchmark.

Self-contained: numpy and the standard library only.  Everything here is deterministic
(fixed seeds), so two machines that run the same ``CASE_SET`` time the same work.

Change anything that alters an input, an element or the case list -> bump ``CASE_SET``.
"""
from __future__ import annotations

import functools
import itertools
import math

import numpy as np

#: Version of the inputs + elements + case list.  Results are comparable only within one.
CASE_SET = "rrbench-2"

SUITES = ("quick", "standard", "full")


# =========================================================================== inputs ===
def part_2d(n):
    """Machined-part silhouette: a plate with three holes, a ring and a slot."""
    y, x = np.mgrid[0:n, 0:n]
    m = (np.abs(y - n / 2) < n * 0.35) & (np.abs(x - n / 2) < n * 0.4)
    for cy, cx, r in ((0.3, 0.3, 0.08), (0.3, 0.7, 0.08), (0.7, 0.5, 0.12)):
        m &= (y - cy * n) ** 2 + (x - cx * n) ** 2 > (r * n) ** 2
    d2 = (y - n / 2) ** 2 + (x - n / 2) ** 2
    m |= (d2 < (0.45 * n) ** 2) & (d2 > (0.42 * n) ** 2)
    m[int(0.85 * n):int(0.88 * n), int(0.1 * n):int(0.9 * n)] = True
    return m


def text_2d(n, seed=1):
    """Text-like page: lines of glyph-sized cells made of 1-3 px strokes (fixed glyph size,
    so a larger page holds more text)."""
    rng = np.random.default_rng(seed)
    m = np.zeros((n, n), bool)
    ch, cw = 14, 9
    for top in range(16, n - 24, 22):
        x = 16
        while x < n - 24:
            if rng.random() < 0.15:
                x += cw
                continue
            for _ in range(rng.integers(2, 5)):
                t = int(rng.integers(1, 3))
                if rng.random() < 0.5:
                    cx = x + int(rng.integers(0, cw - t))
                    y0 = top + int(rng.integers(0, ch // 2))
                    y1 = top + int(rng.integers(ch // 2, ch))
                    m[y0:y1, cx:cx + t] = True
                else:
                    cy = top + int(rng.integers(0, ch - t))
                    x0 = x + int(rng.integers(0, cw // 2))
                    x1 = x + int(rng.integers(cw // 2, cw))
                    m[cy:cy + t, x0:x1] = True
            x += cw + 2
    return m


def speckle_2d(n, fill, seed=2):
    """Independent pixels set with probability ``fill``."""
    return np.random.default_rng(seed).random((n, n)) < fill


def thin_lines_2d(n, seed=3):
    """1-px straight segments in random directions (``n // 10`` of them)."""
    rng = np.random.default_rng(seed)
    m = np.zeros((n, n), bool)
    for _ in range(n // 10):
        y0, x0, y1, x1 = rng.integers(0, n, 4)
        k = int(max(abs(int(y1) - int(y0)), abs(int(x1) - int(x0)))) + 1
        yy = np.rint(np.linspace(y0, y1, k)).astype(np.int64)
        xx = np.rint(np.linspace(x0, x1, k)).astype(np.int64)
        m[yy, xx] = True
    return m


def ball_axes_3d(n):
    """A ball with a cylinder through it (along axis 0)."""
    z, y, x = np.ogrid[0:n, 0:n, 0:n]
    c = n / 2.0
    m = ((z - c) ** 2 + (y - c) ** 2 + (x - c) ** 2) <= (n * 0.22) ** 2
    m = m | (((y - c) ** 2 + (x - c) ** 2) <= (n * 0.06) ** 2)
    return np.ascontiguousarray(np.broadcast_to(m, (n, n, n)))


def _box_blur(v, r):
    for ax in range(v.ndim):
        widths = [(0, 0)] * v.ndim
        widths[ax] = (r + 1, r)
        c = np.cumsum(np.pad(v, widths, mode="edge"), axis=ax)
        hi = np.take(c, np.arange(2 * r + 1, c.shape[ax]), axis=ax)
        lo = np.take(c, np.arange(0, c.shape[ax] - 2 * r - 1), axis=ax)
        v = (hi - lo) / (2 * r + 1)
    return v


def porous_3d(n, seed=4, porosity=0.3):
    """CT-like porous solid: a cylinder of material with smooth random pores."""
    rng = np.random.default_rng(seed)
    v = _box_blur(rng.standard_normal((n, n, n)).astype(np.float32), 2)
    solid = v > np.quantile(v, porosity)
    z, y, x = np.ogrid[0:n, 0:n, 0:n]
    c = n / 2.0
    cyl = ((y - c) ** 2 + (x - c) ** 2) <= (0.45 * n) ** 2
    cyl = cyl & (z >= 4) & (z < n - 4)
    return np.ascontiguousarray(solid & cyl)


def grey_values(shape, seed=5):
    """Smooth float32 values in [0, 1)."""
    rng = np.random.default_rng(seed)
    v = rng.random(shape, dtype=np.float32)
    if len(shape) == 2:
        y, x = np.mgrid[0:shape[0], 0:shape[1]]
        v = 0.5 * v + 0.5 * (np.sin(x / 17.0) * np.cos(y / 23.0) * 0.5 + 0.5)
    return v.astype(np.float32)


def coverage_mask(shape, cover, seed=6):
    """Domain with about ``cover`` of the pixels: smooth blobs."""
    rng = np.random.default_rng(seed)
    v = rng.standard_normal(shape).astype(np.float32)
    blur = 6
    if len(shape) == 3:
        blur = 3
    v = _box_blur(v, blur)
    return v > np.quantile(v, 1.0 - cover)


def _shift(m, off):
    out = np.zeros_like(m)
    src, dst = [], []
    for d, n in zip(off, m.shape):
        src.append(slice(max(0, -d), n - max(0, d)))
        dst.append(slice(max(0, d), n - max(0, -d)))
    out[tuple(dst)] = m[tuple(src)]
    return out


#: input id -> (ndim, generator).  Ids are part of the case ids; never reuse one.
BINARY_INPUTS = {}
for _n in (512, 1024, 2048):
    BINARY_INPUTS["2d%d_part" % _n] = (2, functools.partial(part_2d, _n))
    BINARY_INPUTS["2d%d_text" % _n] = (2, functools.partial(text_2d, _n))
    BINARY_INPUTS["2d%d_speckle10" % _n] = (2, functools.partial(speckle_2d, _n, 0.10))
    BINARY_INPUTS["2d%d_speckle50" % _n] = (2, functools.partial(speckle_2d, _n, 0.50))
    BINARY_INPUTS["2d%d_thin" % _n] = (2, functools.partial(thin_lines_2d, _n))
for _n in (128, 256):
    BINARY_INPUTS["3d%d_ball" % _n] = (3, functools.partial(ball_axes_3d, _n))
    BINARY_INPUTS["3d%d_porous" % _n] = (3, functools.partial(porous_3d, _n))

#: second operands of the set operations: pair id -> (first input id, generator of B)
PAIRS = {
    "2d1024_part~shift": ("2d1024_part", lambda: _shift(part_2d(1024), (37, 53))),
    "2d1024_text~seed7": ("2d1024_text", lambda: text_2d(1024, seed=7)),
    "2d2048_speckle10~seed12": ("2d2048_speckle10", lambda: speckle_2d(2048, 0.10, 12)),
    "2d2048_speckle50~seed12": ("2d2048_speckle50", lambda: speckle_2d(2048, 0.50, 12)),
    "3d256_ball~shift": ("3d256_ball", lambda: _shift(ball_axes_3d(256), (5, 7, 11))),
    "3d256_porous~seed14": ("3d256_porous", lambda: porous_3d(256, seed=14)),
}

#: grey inputs: id -> (shape, coverage of the Domain)
GREY_INPUTS = {
    "g2d1024_cov5": ((1024, 1024), 0.05),
    "g2d1024_cov50": ((1024, 1024), 0.50),
    "g3d128_cov5": ((128, 128, 128), 0.05),
    "g3d128_cov50": ((128, 128, 128), 0.50),
}


def make_binary(input_id):
    return BINARY_INPUTS[input_id][1]()


def make_pair_b(pair_id):
    return PAIRS[pair_id][1]()


def make_grey(input_id):
    shape, cover = GREY_INPUTS[input_id]
    return grey_values(shape), coverage_mask(shape, cover)


# ========================================================================= elements ===
# Element kinds: "box" (half-width r on every axis), "poly" (the polygonal disc /
# polyhedral ball defined below), "exact" (digital disc/ball {|d|^2 <= r^2}).
ELEMENTS = [("box", 1), ("box", 3), ("box", 7), ("box", 15), ("poly", 3), ("poly", 7),
            ("poly", 15), ("exact", 3), ("exact", 7), ("exact", 15)]

_POLY_DIRS = {
    2: [(0, 1), (1, 0), (1, 1), (1, -1)],
    3: [(0, 0, 1), (0, 1, 0), (1, 0, 0),
        (0, 1, 1), (0, 1, -1), (1, 0, 1), (1, 0, -1), (1, 1, 0), (1, -1, 0),
        (1, 1, 1), (1, 1, -1), (1, -1, 1), (1, -1, -1)],
}
_POLY_GROUPS = {2: [(0, 1), (2, 3)], 3: [(0, 1, 2), (3, 4, 5, 6, 7, 8), (9, 10, 11, 12)]}
_POLY_MAX_BASE = 3


def _zonotope(base, dirs, groups, lens):
    fp = base.copy()
    for g, members in enumerate(groups):
        n = lens[g]
        for d in members:
            acc = fp.copy()
            for t in range(1, n + 1):
                for sgn in (1, -1):
                    acc |= _shift(fp, tuple(sgn * t * v for v in dirs[d]))
            fp = acc
    return fp


@functools.lru_cache(maxsize=None)
def poly_params(ndim, r):
    """``(r0, n_axis, n_diag[, n_body])``: the polygonal disc / polyhedral ball of radius r is
    the exact digital ball of radius ``r0`` Minkowski-summed with digital segments of
    half-length ``n_g`` along every direction of group g (axes; (face) diagonals; body
    diagonals).  Among ``r0 <= min(r, 3)`` and integer half-lengths whose sum stays inside
    the exact digital ball of radius r, the one with the most lattice points; ties: smaller
    ``r0``, then longer axis segments, then longer diagonals."""
    dirs = np.asarray(_POLY_DIRS[ndim], np.float64)
    groups = _POLY_GROUPS[ndim]
    R = int(math.floor(r))
    if R == 0:
        return (0,) * (len(groups) + 1)
    grid = np.indices((2 * R + 1,) * ndim) - R
    norm2 = np.sum(grid * grid, axis=0)
    inside = norm2 <= r * r + 1e-9
    signs = np.asarray(list(itertools.product((-1.0, 1.0), repeat=len(dirs))))
    cands = []
    for lens in itertools.product(range(R + 1), repeat=len(groups)):
        n = np.zeros(len(dirs))
        for g, members in enumerate(groups):
            n[list(members)] = lens[g]
        verts = (signs * n) @ dirs
        if np.max(np.sum(verts * verts, axis=1)) <= r * r + 1e-9:
            cands.append(lens)
    cands.sort(key=sum)
    best_key, best = None, None
    for r0 in range(0, min(R, _POLY_MAX_BASE) + 1):
        base = norm2 <= r0 * r0
        failed = []
        for lens in cands:
            if any(all(f <= l for f, l in zip(fl, lens)) for fl in failed):
                continue
            fp = _zonotope(base, _POLY_DIRS[ndim], groups, lens)
            if np.any(fp & ~inside):
                failed.append(lens)
                continue
            key = (int(fp.sum()), -r0) + tuple(lens)
            if best_key is None or key > best_key:
                best_key, best = key, (r0,) + tuple(lens)
    return best


@functools.lru_cache(maxsize=None)
def _footprint(kind, ndim, r):
    R = int(r)
    grid = np.indices((2 * R + 1,) * ndim) - R
    norm2 = np.sum(grid * grid, axis=0)
    if kind == "box":
        fp = np.ones((2 * R + 1,) * ndim, bool)
    elif kind == "exact":
        fp = norm2 <= R * R
    elif kind == "poly":
        p = poly_params(ndim, float(r))
        fp = _zonotope(norm2 <= p[0] * p[0], _POLY_DIRS[ndim], _POLY_GROUPS[ndim], p[1:])
    else:
        raise ValueError("unknown element kind %r" % (kind,))
    fp.setflags(write=False)
    return fp


def footprint(kind, ndim, r):
    """Dense boolean footprint, shape ``(2r+1,)*ndim``, centre at index ``r`` on every axis.
    All bench elements are symmetric (B == -B) and every 1-D section along the last axis is
    one interval."""
    return _footprint(kind, ndim, int(r))


def footprint_rows(fp):
    """``[(lead_offset tuple, lo, hi)]``: the footprint as one last-axis interval per leading
    offset (offsets relative to the centre)."""
    R = fp.shape[0] // 2
    out = []
    for idx in itertools.product(range(fp.shape[0]), repeat=fp.ndim - 1):
        row = fp[idx]
        nz = np.flatnonzero(row)
        if not len(nz):
            continue
        if nz[-1] - nz[0] + 1 != len(nz):
            raise ValueError("footprint row is not one interval")
        out.append((tuple(i - R for i in idx), int(nz[0]) - R, int(nz[-1]) - R))
    return out


# ============================================================================ cases ===
class Case:
    """One timed job.  Fields:

    * ``id``      -- unique, stable string (``family/op/input/params``);
    * ``family``  -- ``binary`` | ``setop`` | ``convert`` | ``grey``;
    * ``op``      -- binary: ``dilate`` ``erode`` ``open`` ``close``; setop: ``union``
      ``intersection`` ``difference``; convert: ``dense_to_runs`` ``runs_to_dense``; grey:
      ``dilate`` ``erode``;
    * ``input``   -- input id (setop: pair id; grey: grey input id);
    * ``ndim``;
    * ``params``  -- binary: ``{"se": kind, "r": r}``; grey: ``{"r": r}`` (box half-width on
      every axis); otherwise ``{}``;
    * ``suites``  -- the suites that contain the case.
    """
    __slots__ = ("id", "family", "op", "input", "ndim", "params", "suites")

    def __init__(self, family, op, input_id, ndim, params, suites):
        self.family = family
        self.op = op
        self.input = input_id
        self.ndim = ndim
        self.params = dict(params)
        self.suites = frozenset(suites)
        tail = ""
        if "se" in params:
            tail = "/%s%d" % (params["se"], params["r"])
        elif "r" in params:
            tail = "/box%d" % params["r"]
        self.id = "%s/%s/%s%s" % (family, op, input_id, tail)

    def footprint(self):
        """Binary cases: the element's dense footprint (see :func:`footprint`)."""
        return footprint(self.params["se"], self.ndim, self.params["r"])

    def as_dict(self):
        return {"id": self.id, "family": self.family, "op": self.op, "input": self.input,
                "ndim": self.ndim, "params": dict(self.params)}

    def __repr__(self):
        return "Case(%s)" % self.id


def _suites_binary(inp, kind, r, op):
    s = {"full"}
    n = int(inp[2:inp.index("_")])
    shape = inp.split("_", 1)[1]
    elem = "%s%d" % (kind, r)
    if inp.startswith("2d1024") or inp.startswith("3d"):
        if op in ("dilate", "erode"):
            s.add("standard")
        elif elem in ("box7", "poly7", "exact7") and not (inp.startswith("3d256")
                                                          and elem == "exact7"):
            s.add("standard")
    if inp.startswith("2d2048") and shape in ("part", "speckle10", "speckle50") and \
            op in ("dilate", "erode") and elem in ("box1", "box7", "poly7", "exact7"):
        s.add("standard")
    if inp.startswith("2d512") and shape in ("speckle10", "speckle50") and \
            op in ("dilate", "erode") and elem in ("box3", "exact7"):
        s.add("standard")
    if inp in ("2d1024_part", "2d1024_text", "2d2048_speckle10", "3d128_ball",
               "3d256_porous") and op in ("dilate", "erode") and \
            elem in ("box3", "poly7", "exact7"):
        s.add("quick")
    del n
    return s


@functools.lru_cache(maxsize=1)
def all_cases():
    cases = []
    for inp, (nd, _) in BINARY_INPUTS.items():
        for kind, r in ELEMENTS:
            for op in ("dilate", "erode", "open", "close"):
                cases.append(Case("binary", op, inp, nd, {"se": kind, "r": r},
                                  _suites_binary(inp, kind, r, op)))
    for pid, (inp, _) in PAIRS.items():
        nd = BINARY_INPUTS[inp][0]
        for op in ("union", "intersection", "difference"):
            s = {"full", "standard"}
            if pid in ("2d2048_speckle10~seed12", "3d256_porous~seed14") and op == "union":
                s.add("quick")
            cases.append(Case("setop", op, pid, nd, {}, s))
    for inp, (nd, _) in BINARY_INPUTS.items():
        for op in ("dense_to_runs", "runs_to_dense"):
            s = {"full"}
            if inp.startswith("2d2048") or inp.startswith("3d256") or inp == "2d1024_part":
                s.add("standard")
            if inp in ("2d2048_speckle50", "3d256_porous"):
                s.add("quick")
            cases.append(Case("convert", op, inp, nd, {}, s))
    for gid, (shape, _) in GREY_INPUTS.items():
        for r in (3, 7):
            for op in ("dilate", "erode"):
                s = {"full", "standard"}
                if r == 3 and op == "dilate" and gid in ("g2d1024_cov5", "g3d128_cov50"):
                    s.add("quick")
                cases.append(Case("grey", op, gid, len(shape), {"r": r}, s))
    ids = [c.id for c in cases]
    assert len(ids) == len(set(ids))
    return tuple(cases)


def select(suite="standard", pattern=None, family=None):
    """Cases of ``suite`` (``quick`` | ``standard`` | ``full``), optionally filtered by a
    regular expression on the id and by family."""
    import re
    if suite not in SUITES:
        raise ValueError("unknown suite %r (one of %s)" % (suite, ", ".join(SUITES)))
    rx = None
    if pattern:
        rx = re.compile(pattern)
    out = []
    for c in all_cases():
        if suite not in c.suites:
            continue
        if family and c.family not in family:
            continue
        if rx is not None and not rx.search(c.id):
            continue
        out.append(c)
    return out
