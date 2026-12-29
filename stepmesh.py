"""Read STEP B-rep solids as triangle meshes in millimetres.
STEP の B-rep ソリッドをミリメートル単位の三角形メッシュとして読む。

This reader is experimental. It works best for parts made mostly of planes
and cylinders. Files with free-form surfaces are often refused.
試験的なリーダー。主に平面と円柱面でできた部品に適している。自由曲面を含むファイルは読み込めないことが多い。

Supported geometry comprises CLOSED_SHELLs of ADVANCED_FACEs on planes,
cylinders, cones, spheres and ring tori, including BREP_WITH_VOIDS. Edge geometry
uses lines, circles, ellipses, hyperbolas and splines with knots (including rational ones).
B-spline patches, including rational patches with verified closed directions,
are trimmed by their edges. Revolution profiles lie in a meridian half-plane.
Linear extrusions and signed offsets of the analytic primitives are supported.
平面、円柱、円錐、球、リングトーラス、空洞付きソリッド、スプライン辺を扱う。
有理曲面や閉じた方向を持つ B スプライン曲面は辺でトリムする。子午線半平面内の回転曲面、直線押出し、解析曲面のオフセットに対応する。

Rigid product assemblies and a single mapped part are supported. Drafting views
do not place solids. Stand-alone surface models are listed as omissions.
製品アセンブリの剛体配置と単一のマッピング配置に対応する。製図ビューは配置に使わず、独立した曲面モデルは省略として報告する。

Unsupported inputs include faceted or
triangle-only solids, CSG solids, general sweeps and pcurve-only
edges, horn/spindle tori, and loops winding in both parameters or wrapping
repeatedly. Periodic bands can use a common cut between their trims.
Wrapped bands with apertures require a cut disjoint from the apertures. The reader takes one unnamed DATA section.
Each assembly part can have its own length and angle units.
ファセット・分割済み形状、CSG、自由曲面、パラメータ曲線のみの辺、両方向に巻く境界は非対応。
周期曲面の両縁の間に切断線を置くことができ、アセンブリの単位は部品ごとに解決する。

The reader checks chord deviation on the triangulated patches and trim curves.
Spline interpolation bounds use paired points on the triangulated UV region and
its triangles, so the bound applies in both directions on that region.
Its tolerance is a tessellation target checked at those samples. Solid and
cavity boundaries are checked individually; distinct solids retain separate
indices, and their volumes are summed. This reader covers a subset of Part 21
geometry and provides no continuous Hausdorff bound or EXPRESS conformance check.
弦誤差は曲面と境界で検査する。スプラインの上界は UV 領域の対応点により双方向に成り立つ。
ソリッドや空洞の境界を検査し、
別々のソリッドは頂点を共有せず体積を合算する。連続誤差の上界や全規格適合は対象外。
"""
from __future__ import annotations

from collections import Counter, defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from fractions import Fraction
from heapq import heappop, heappush
import math
import os
import re
from sys import getsizeof
from time import monotonic
import warnings

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from _stepmesh_spline import SplineSurface, curve_stations, curve_values, homogeneous, knot_vector
from fsi18n import msg
from mesh_props import mesh_area, mesh_volume

MAX_BYTES = 256 * 1024 * 1024
MAX_ENTITIES = 5_000_000
MAX_DEPTH = 64
MAX_WORK = 64_000_000
_MAX_ALLOC_BYTES = 300_000_000
_ARRAY_BLOCK = 8192
_MAX_GEOMETRY_SECONDS = 40.
_MAX_UNCERTAINTY_MM = 0.01
_REPAIR_FRACTION = 1 / 6
SUPPORTED_SURFACES = ("PLANE", "CYLINDRICAL_SURFACE", "CONICAL_SURFACE", "SPHERICAL_SURFACE", "TOROIDAL_SURFACE",
                      "B_SPLINE_SURFACE_WITH_KNOTS", "SURFACE_OF_REVOLUTION", "SURFACE_OF_LINEAR_EXTRUSION",
                      "OFFSET_SURFACE")
SUPPORTED_CURVES = ("LINE", "CIRCLE", "ELLIPSE", "HYPERBOLA", "B_SPLINE_CURVE_WITH_KNOTS")
ASSEMBLY_TYPES = (
    "CONTEXT_DEPENDENT_SHAPE_REPRESENTATION", "ITEM_DEFINED_TRANSFORMATION",
    "REPRESENTATION_RELATIONSHIP_WITH_TRANSFORMATION", "NEXT_ASSEMBLY_USAGE_OCCURRENCE",
)
SOLID_TYPES = (
    "SOLID_MODEL", "MANIFOLD_SOLID_BREP", "BREP_WITH_VOIDS", "FACETED_BREP", "FACETED_BREP_AND_BREP_WITH_VOIDS",
    "TESSELLATED_SOLID", "CSG_SOLID", "SWEPT_AREA_SOLID", "EXTRUDED_AREA_SOLID", "REVOLVED_AREA_SOLID",
    "SWEPT_DISK_SOLID", "SOLID_REPLICA", "SECTIONED_SOLID_HORIZONTAL",
)
_SURFACE_MODELS = ("SHELL_BASED_SURFACE_MODEL", "FACE_BASED_SURFACE_MODEL")
_SURFACE_ITEMS = ("OPEN_SHELL", "CLOSED_SHELL", "ADVANCED_FACE", "FACE_SURFACE", "TESSELLATED_SHELL")
_CURVED_CHARTS = ("CAP_CHART", "TOROIDAL_SURFACE")


class StepError(ValueError):
    """A STEP refusal with a reason usable by callers. 呼び出し側で利用できる理由付きの STEP 読み込みエラー。"""

    def __init__(self, message, *, reason=None, detail=None):
        super().__init__(message)
        self.reason = reason
        self.detail = message if detail is None else detail


class _MeshInterference(StepError):
    """A verified triangle intersection. 実際に交差する三角形を検出した。"""


_REFUSAL_SUBJECTS = {
    "assembly": "the assembly in this STEP file",
    "placement": "the position of a part in this STEP file",
    "unsupported": "some of the shapes in this STEP file",
    "no_solid": "this STEP file as a closed solid",
    "unsupported_trim": "the way some faces are bounded",
    "trim": "the boundaries of a face",
    "spline_trim": "the boundaries of a curved face",
    "source_gap": "the gaps between surfaces at this tolerance",
    "tolerance": "this shape at the requested tolerance",
    "topology": "the solid's boundary safely",
    "work_limit": "this STEP file within its processing limit",
    "memory_limit": "this STEP file within its memory limit",
    "invalid_file": "this STEP file as exported",
}


def _refusal(reason, detail):
    subject = msg(_REFUSAL_SUBJECTS[reason])
    message = msg("This reader could not handle {subject}; that does not mean the file is wrong. "
                  "Export STL or 3MF from the CAD program.", subject=subject)
    message += " " + msg('For the optional STEP reader, run pip install "fullseye[step]".')
    return StepError(message, reason=reason, detail=detail)


def _with_detail(context, error, fallback=None):
    return StepError(f"{context}: {error}", reason=getattr(error, "reason", None) or fallback)


class _Work:
    def __init__(self, limit):
        self.limit = limit
        self.used = 0
        self.retained = 0
        self.deadline = monotonic() + _MAX_GEOMETRY_SECONDS


_WORK = ContextVar("stepmesh_work", default=None)


def _spend(amount, operation):
    work = _WORK.get()
    if work is None:
        return
    work.used += int(amount)
    if work.used > work.limit:
        raise StepError("STEP: work limit of %d units exceeded while %s" % (work.limit, operation), reason="work_limit")
    if monotonic() > work.deadline:
        raise StepError("STEP: geometry time limit of %g seconds exceeded while %s"
                        % (_MAX_GEOMETRY_SECONDS, operation), reason="work_limit")


def _memory(size, operation, *, retain=False):
    # Budget for buffers owned by this read, including temporary array copies.
    # 一時配列のコピーを含め、この読み込みが保持する領域を予算に入れる。
    work = _WORK.get()
    if work is None:
        return
    if work.retained + int(size) > _MAX_ALLOC_BYTES:
        raise StepError("STEP: memory budget exceeded while " + operation, reason="memory_limit")
    if retain:
        work.retained += int(size)


@contextmanager
def _memory_scope():
    work = _WORK.get()
    retained = work.retained if work is not None else 0
    try:
        yield
    finally:
        if work is not None:
            work.retained = retained


# ---------------------------------------------------------------- Part 21 syntax / 交換ファイル構文
class Ref(int):
    pass


class Enum(str):
    pass


class Typed:
    __slots__ = ("name", "args")

    def __init__(self, name, args):
        self.name, self.args = name, args


_TOKEN = re.compile(r"""\s*(?:
    (?P<str>'(?:[^']++|'')*+')
  | (?P<ref>\#\d+)
  | (?P<enum>\.[A-Z_][A-Z0-9_]*\.)
  | (?P<num>[+-]?(?:\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?))
  | (?P<kw>[A-Z_][A-Z0-9_\-]*)
  | (?P<hex>"[0-9A-F]*")
  | (?P<p>[(),=;$*])
)""", re.X)


_FILE_TOKEN = re.compile(
    r"""(?P<comment>/\*.*?\*/)|'(?:[^']++|'')*+'|"[0-9A-F]*"|"""
    r"""(?P<delimiter>\b(?:HEADER|DATA|ENDSEC|END-ISO-10303-21)\s*;)|(?P<unclosed>/\*|['"])""",
    re.S,
)
_ENTITY_HEAD = re.compile(r"#(\d+)\s*=\s*")
_ENTITY_NAME = re.compile(r"([A-Z_][A-Z0-9_]*)\s*")


def _data_section(text):
    if not text.lstrip().startswith("ISO-10303-21;"):
        raise StepError("STEP: not an ISO-10303-21 exchange file")
    sections, chunks = [], []
    start = end = None
    for m in _FILE_TOKEN.finditer(text):
        if m.lastgroup == "unclosed":
            raise StepError("STEP: an unterminated string or comment")
        if m.lastgroup == "comment" and start is not None:
            chunks.extend((text[start:m.start()], " "))
            start = m.end()
        if m.lastgroup != "delimiter":
            continue
        label = m[0][:-1].rstrip()
        sections.append(label)
        if label == "DATA":
            if sections != ["HEADER", "ENDSEC", "DATA"]:
                raise StepError("STEP: expected one unnamed DATA section after the HEADER")
            start = m.end()
        elif label == "ENDSEC" and start is not None:
            chunks.append(text[start:m.start()])
            start = None
        elif label == "END-ISO-10303-21":
            end = m.end()
    if sections != ["HEADER", "ENDSEC", "DATA", "ENDSEC", "END-ISO-10303-21"]:
        raise StepError("STEP: not an ISO-10303-21 exchange file with a complete DATA section")
    if re.sub(r"/\*.*?\*/", "", text[end:], flags=re.S).strip():
        raise StepError("STEP: unexpected data after END-ISO-10303-21")
    return "".join(chunks)


def _parse_params(s, pos, max_depth, depth=1):
    """Parse a parameter list from its opening parenthesis. 開き括弧からパラメータ列を読む。"""
    if depth > max_depth:
        raise StepError("STEP: lists nested deeper than %d" % max_depth)
    start = _TOKEN.match(s, pos)
    if start is None or start["p"] != "(":
        raise StepError("STEP: expected '(' before parameters")
    _memory(64, "storing entity parameters", retain=True)
    i, values = start.end(), []
    while True:
        m = _TOKEN.match(s, i)
        if m is None:
            raise StepError("STEP: cannot read near %r" % s[i:i + 40])
        kind = m.lastgroup
        tok, i = m[kind], m.end()
        if kind == "p" and tok == ")" and not values:
            return values, i
        if kind == "p" and tok == "(":
            val, i = _parse_params(s, m.start(), max_depth, depth + 1)
        elif kind == "kw":
            args, i = _parse_params(s, i, max_depth, depth + 1)
            val = Typed(tok, args)
        elif kind == "str":
            val = tok[1:-1].replace("''", "'")
        elif kind == "ref":
            val = Ref(int(tok[1:]))
        elif kind == "enum":
            val = Enum(tok[1:-1])
        elif kind == "num":
            val = float(tok) if any(c in tok for c in ".eE") else int(tok)
        elif kind == "p":
            if tok not in ("$", "*"):
                raise StepError("STEP: unexpected %r inside parameters" % tok)
            val = None if tok == "$" else "*"
        else:
            val = tok
        _memory(24 + getsizeof(val) + (getsizeof(tok) if kind == "kw" else 0),
                "storing entity parameters", retain=True)
        values.append(val)
        separator = _TOKEN.match(s, i)
        if separator is None or separator["p"] not in (",", ")"):
            raise StepError("STEP: expected ',' or ')' near %r" % s[i:i + 40])
        i = separator.end()
        if separator["p"] == ")":
            return values, i


def parse_step_text(text, *, max_entities=MAX_ENTITIES, max_depth=MAX_DEPTH):
    """Return entity records by ID, with all parts of complex entities. ID ごとに要素と複合要素の各部分を返す。"""
    _spend(1 + len(text) // 16, "scanning exchange text")
    s = _data_section(text)
    ent = {}
    i, n = 0, len(s)
    while True:
        while i < n and s[i] in " \t\r\n":
            i += 1
        if i >= n:
            break
        m = _ENTITY_HEAD.match(s, i)
        if not m:
            raise StepError("STEP: expected '#n =' near %r" % s[i:i + 40])
        eid = int(m.group(1))
        if eid in ent:
            raise StepError("STEP: entity #%d is defined twice" % eid)
        i = m.end()
        if len(ent) >= max_entities:
            raise StepError("STEP: more than %d entities" % max_entities)
        _spend(1, "reading entities")
        _memory(144, "storing entities", retain=True)
        if i < n and s[i] == "(":                           # Complex entity / 複合要素
            i += 1
            parts = []
            while True:
                while i < n and s[i] in " \t\r\n":
                    i += 1
                if i < n and s[i] == ")":
                    i += 1
                    break
                km = _ENTITY_NAME.match(s, i)
                if not km:
                    raise StepError("STEP: bad complex entity #%d" % eid)
                i = km.end()
                args, i = _parse_params(s, i, max_depth)
                parts.append((km.group(1), args))
            ent[eid] = parts
        else:
            km = _ENTITY_NAME.match(s, i)
            if not km:
                raise StepError("STEP: bad entity #%d" % eid)
            i = km.end()
            args, i = _parse_params(s, i, max_depth)
            ent[eid] = (km.group(1), args)
        while i < n and s[i] in " \t\r\n":
            i += 1
        if i >= n or s[i] != ";":
            raise StepError("STEP: entity #%d does not end with ';'" % eid)
        i += 1
    return ent


# ---------------------------------------------------------------- Model / モデル
class _Model:
    def __init__(self, ent):
        self.ent = ent
        self._busy = set()

    def get(self, ref, want=None):
        if not isinstance(ref, int):
            raise StepError("STEP: expected an entity reference, got %r" % (ref,))
        r = ref
        if r not in self.ent:
            raise StepError("STEP: reference #%d points to no entity" % r)
        e = self.ent[r]
        if isinstance(e, list):
            if want is None:
                return "COMPLEX", e
            for name, args in e:
                if name == want:
                    return name, args
            raise StepError("STEP: #%d has no %s part" % (r, want))
        if want is not None and e[0] != want:
            raise StepError("STEP: #%d is %s, expected %s" % (r, e[0], want))
        return e

    def parts(self, ref):
        name, args = self.get(ref)
        return dict(args) if name == "COMPLEX" else {name: args}

    def enter(self, ref):
        r = int(ref)
        if r in self._busy:
            raise StepError("STEP: reference cycle through #%d" % r)
        self._busy.add(r)

    def leave(self, ref):
        self._busy.discard(int(ref))


_PREFIXES = {
    None: 1., "EXA": 1e18, "PETA": 1e15, "TERA": 1e12, "GIGA": 1e9, "MEGA": 1e6, "KILO": 1e3,
    "HECTO": 1e2, "DECA": 1e1, "DECI": 1e-1, "CENTI": 1e-2, "MILLI": 1e-3, "MICRO": 1e-6,
    "NANO": 1e-9, "PICO": 1e-12, "FEMTO": 1e-15, "ATTO": 1e-18,
}


def _unit_scale(model, ref, kind, depth=0):
    if depth > MAX_DEPTH:
        raise StepError("STEP: unit definitions nested too deep")
    model.enter(ref)
    try:
        parts = model.parts(ref)
        if "SI_UNIT" in parts:
            prefix, name = parts["SI_UNIT"][-2:]
            expected, to_output = ("METRE", 1000.) if kind == "LENGTH" else ("RADIAN", 1.)
            if name != expected or prefix not in _PREFIXES:
                raise StepError("STEP: wrong dimension or SI prefix for %s unit #%d" % (kind, ref))
            return _PREFIXES[prefix] * to_output
        conv = parts.get("CONVERSION_BASED_UNIT")
        if conv is None:
            raise StepError("STEP: unit #%d is neither SI nor conversion-based" % ref)
        measure = model.parts(conv[-1])
        args = measure.get("MEASURE_WITH_UNIT") or measure.get(kind + "_MEASURE_WITH_UNIT")
        if args is None:
            raise StepError("STEP: conversion-based unit #%d has no %s measure" % (ref, kind))
        value, basis = args
        if isinstance(value, Typed):
            if value.name not in (kind + "_MEASURE", "POSITIVE_" + kind + "_MEASURE"):
                raise StepError("STEP: conversion-based unit #%d has the wrong measure dimension" % ref)
            value, = value.args
        scale = float(value) * _unit_scale(model, basis, kind, depth + 1)
        if not (math.isfinite(scale) and scale > 0):
            raise StepError("STEP: unit #%d has a non-positive or non-finite scale" % ref)
        return scale
    finally:
        model.leave(ref)


def _representations(model):
    for eid, record in model.ent.items():
        parts = dict(record) if isinstance(record, list) else {record[0]: record[1]}
        drafting = any("DRAUGHTING_MODEL" in name for name in parts)
        for name, args in parts.items():
            if len(args) == 3 and (name == "REPRESENTATION" or name.endswith("SHAPE_REPRESENTATION")):
                if isinstance(args[1], list):
                    yield eid, name, args[1], args[2], drafting


def _context_units(model, ref, members):
    parts = model.parts(ref)
    dimension = parts.get("GEOMETRIC_REPRESENTATION_CONTEXT")
    if dimension and dimension[0] != 3:
        raise StepError("STEP: context #%d for solid(s) %s is not 3D" % (ref, _id_list(members)))
    unit_args = parts.get("GLOBAL_UNIT_ASSIGNED_CONTEXT")
    units = {"LENGTH": set(), "PLANE_ANGLE": set()}
    for unit in unit_args[0] if unit_args else ():
        parts = model.parts(unit)
        for kind in units:
            if kind + "_UNIT" in parts:
                units[kind].add(_unit_scale(model, unit, kind))
    if not units["LENGTH"]:
        raise StepError("STEP: context #%d has no length unit for solid(s) %s" % (ref, _id_list(members)))
    return units["LENGTH"], units["PLANE_ANGLE"] or {1.}


def _units(model, solid_ids, representations, placed):
    """Resolve output scales from the contexts referring to the solids. ソリッドを参照する文脈から単位を解決する。"""
    contexts = {}
    for eid, name, items, ctx, drafting in representations:
        members = solid_ids.intersection(item for item in items if isinstance(item, Ref))
        if members or name.endswith("SHAPE_REPRESENTATION"):
            for item in items:
                if not isinstance(item, Ref) or item not in model.ent:
                    raise StepError("STEP: shape representation #%d has missing or invalid item %s"
                                    % (eid, "#%d" % item if isinstance(item, Ref) else repr(item)))
        if members and not drafting:
            contexts.setdefault(ctx, set()).update(members)
    missing = solid_ids.difference(*(contexts.values()))
    if missing:
        raise StepError("STEP: no length unit context for solid(s) " + _id_list(missing))

    units = {}
    for ref, members in contexts.items():
        length, angle = _context_units(model, ref, members)
        if len(length) != 1 or len(angle) != 1:
            raise StepError("STEP: more than one length or plane angle unit in context #%d" % ref)
        mm, rad = next(iter(length)), next(iter(angle))
        declared = _length_uncertainty(model, ref)
        for member in members:
            old_mm, old_rad, old_bound = units.get(member, (mm, rad, declared))
            if (old_mm, old_rad) != (mm, rad):
                raise StepError("STEP: solid #%d has conflicting length or plane angle units" % member)
            units[member] = (mm, rad, min(old_bound, declared))
    if not placed and len({mm for mm, _, _ in units.values()}) != 1:
        raise StepError("STEP: more than one length unit scale across solid representation contexts")
    if not placed and len({rad for _, rad, _ in units.values()}) != 1:
        raise StepError("STEP: more than one plane angle unit scale across solid representation contexts")
    return units


def _length_uncertainty(model, context):
    args = model.parts(context).get("GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT")
    bounds = []
    for ref in args[0] if args else ():
        _, measure = model.get(ref, "UNCERTAINTY_MEASURE_WITH_UNIT")
        value, unit = measure[:2]
        if not isinstance(value, Typed):
            raise StepError("STEP: uncertainty must have a measure type (entity #%d)" % ref)
        if value.name in ("LENGTH_MEASURE", "POSITIVE_LENGTH_MEASURE"):
            number, = value.args
            bound = float(number) * _unit_scale(model, unit, "LENGTH")
            if not math.isfinite(bound) or bound < 0 or isinstance(number, Ref):
                raise StepError("STEP: uncertainty must be finite and nonnegative (entity #%d)" % ref)
            bounds.append(bound)
    return min(bounds, default=0.)


# ---------------------------------------------------------------- Geometry / 幾何
def _point(model, ref):
    _, a = model.get(ref, "CARTESIAN_POINT")
    c = [float(x) for x in a[1]]
    if len(c) != 3 or not np.isfinite(c).all():
        raise StepError("STEP: #%d is not a 3D point" % int(ref))
    return np.array(c)


def _direction(model, ref):
    _, a = model.get(ref, "DIRECTION")
    d = np.array([float(x) for x in a[1]])
    if d.shape != (3,) or not np.isfinite(d).all() or not np.any(d):
        raise StepError("STEP: #%d is not a 3D direction" % int(ref))
    d /= np.max(np.abs(d))
    return d / np.linalg.norm(d)


def _placement(model, ref):
    _, a = model.get(ref, "AXIS2_PLACEMENT_3D")
    o = _point(model, a[1])
    z = _direction(model, a[2]) if a[2] is not None else np.array([0.0, 0, 1])
    # STEP first projects global X unless it is parallel to the axis. / 軸と平行な場合を除き全体座標の X を射影する。
    x0 = _direction(model, a[3]) if a[3] is not None else np.array([1., 0., 0.])
    if a[3] is None and np.linalg.norm(np.cross(x0, z)) < 1e-12:
        x0 = np.array([0., 1., 0.])
    x = x0 - (x0 @ z) * z
    if np.linalg.norm(x) < 1e-12:
        raise StepError("STEP: placement #%d has its reference direction along its axis" % int(ref))
    x /= np.linalg.norm(x)
    return o, x, np.cross(z, x), z


class _Surface:
    def __init__(self, kind, o, x, y, z, a=0.0, b=0.0):
        self.kind, self.o, self.x, self.y, self.z, self.a, self.b = kind, o, x, y, z, a, b
        self.periodic_u = kind != "PLANE"
        self.periodic_v = kind == "TOROIDAL_SURFACE"

    def eval(self, u, v):
        u = np.asarray(u, float)
        v = np.asarray(v, float)
        k = self.kind
        if k == "PLANE":
            r = u[..., None] * self.x + v[..., None] * self.y
        elif k == "CYLINDRICAL_SURFACE":
            r = self.a * (np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y) + v[..., None] * self.z
        elif k == "CONICAL_SURFACE":
            rad = self.a + v * math.tan(self.b)
            r = rad[..., None] * (np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y) + v[..., None] * self.z
        elif k == "SPHERICAL_SURFACE":
            r = self.a * (np.cos(v)[..., None] * (np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y)
                          + np.sin(v)[..., None] * self.z)
        else:
            rad = self.a + self.b * np.cos(v)
            r = rad[..., None] * (np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y) + \
                (self.b * np.sin(v))[..., None] * self.z
        return self.o + r

    def normal(self, u, v):
        """Normal in the surface's parameter orientation. 曲面パラメータの向きに従う法線。"""
        p = self.eval(u, v)
        k = self.kind
        if k == "PLANE":
            return np.broadcast_to(self.z, p.shape).copy()
        if k == "CYLINDRICAL_SURFACE":
            return np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y
        if k == "SPHERICAL_SURFACE":
            return (p - self.o) / self.a
        if k == "CONICAL_SURFACE":
            radial = np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y
            n = radial * math.cos(self.b) - self.z * math.sin(self.b)
            return n
        c = self.o + self.a * (np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y)
        return (p - c) / self.b

    def params(self, p):
        d = np.asarray(p) - self.o
        lx, ly, lz = d @ self.x, d @ self.y, d @ self.z
        k = self.kind
        if k == "PLANE":
            return np.stack([lx, ly], -1), np.zeros(lx.shape, bool)
        th = np.arctan2(ly, lx)
        rho = np.hypot(lx, ly)
        if k == "CYLINDRICAL_SURFACE":
            return np.stack([th, lz], -1), rho < 1e-9 * max(1.0, self.a)
        if k == "CONICAL_SURFACE":
            return np.stack([th, lz], -1), rho < 1e-9 * max(1.0, abs(self.a) + 1)
        if k == "SPHERICAL_SURFACE":
            return np.stack([th, np.arctan2(lz, rho)], -1), rho < 1e-9 * self.a
        return np.stack([th, np.arctan2(lz, rho - self.a)], -1), np.zeros(lx.shape, bool)


def _surface(model, ref, mm, rad, depth=0):
    name, a = model.get(ref)
    if name not in SUPPORTED_SURFACES and name != "COMPLEX":
        raise StepError("STEP: unsupported basis surface %s (entity #%d)" % (name, ref), reason="unsupported")
    if name in ("B_SPLINE_SURFACE_WITH_KNOTS", "COMPLEX"):
        return _spline_surface(model, ref, mm)
    if name == "SURFACE_OF_REVOLUTION":
        return _revolution(model, a, mm)
    if name == "SURFACE_OF_LINEAR_EXTRUSION":
        return _extrusion(model, a, mm)
    if name == "OFFSET_SURFACE":
        if depth >= MAX_DEPTH:
            raise StepError("STEP: offset surfaces are nested too deeply")
        model.enter(ref)
        try:
            basis = _surface(model, a[1], mm, rad, depth + 1)
            if a[3] != "F":
                raise StepError("STEP: offset surface may intersect itself")
            return _offset(basis, float(a[2]) * mm)
        finally:
            model.leave(ref)
    o, x, y, z = _placement(model, a[1])
    o = o * mm
    if name == "PLANE":
        return _Surface(name, o, x, y, z)
    radius = float(a[2]) * mm
    if not (math.isfinite(radius) and (radius > 0 or radius == 0 and name == "CONICAL_SURFACE")):
        raise StepError("STEP: surface #%d has an invalid radius" % ref)
    if name == "CONICAL_SURFACE":
        angle = float(a[3]) * rad
        if not 0 < abs(angle) < math.pi / 2:
            raise StepError("STEP: cone #%d has an invalid semi-angle" % ref)
        return _Surface(name, o, x, y, z, radius, angle)
    if name == "TOROIDAL_SURFACE":
        minor = float(a[3]) * mm
        if not 0 < minor < radius:
            raise StepError("STEP: torus #%d is not a ring torus" % ref)
        return _Surface(name, o, x, y, z, radius, minor)
    return _Surface(name, o, x, y, z, radius)


def _spline_surface(model, ref, mm):
    parts = model.parts(ref)
    span = parts["B_SPLINE_SURFACE_WITH_KNOTS"]
    if "B_SPLINE_SURFACE" in parts:
        p, q, control, _, u_closed, v_closed, self_crossing = parts["B_SPLINE_SURFACE"]
        mu, mv, ku, kv, _ = span
    else:
        _, p, q, control, _, u_closed, v_closed, self_crossing, mu, mv, ku, kv, _ = span
    if any(flag not in ("T", "F", "U") for flag in (u_closed, v_closed)) or self_crossing not in ("F", "U"):
        raise StepError("STEP: invalid closure or a self-intersecting B-spline surface",
                        reason="unsupported_trim")
    _memory(768 * sum(map(len, control)), "loading spline surface control points", retain=True)
    points = np.asarray([[_point(model, r) * mm for r in row] for row in control])
    if points.ndim != 3 or points.shape[-1] != 3:
        raise StepError("STEP: a B-spline surface must have a rectangular control net")
    U = knot_vector(p, points.shape[0], mu, ku)
    V = knot_vector(q, points.shape[1], mv, kv)
    weights = parts.get("RATIONAL_B_SPLINE_SURFACE", [None])[0]
    return SplineSurface(points, (p, q), (U, V), weights, _spend, (u_closed == "T", v_closed == "T"))


class _Curve:
    def __init__(self, kind, **kw):
        self.kind = kind
        self.__dict__.update(kw)
        self.closed = kind in ("CIRCLE", "ELLIPSE")

    def eval(self, t):
        t = np.asarray(t, float)
        if self.kind == "LINE":
            return self.p + t[..., None] * self.d
        if self.kind in ("CIRCLE", "ELLIPSE"):
            return self.o + self.a * np.cos(t)[..., None] * self.x + self.b * np.sin(t)[..., None] * self.y
        if self.kind == "HYPERBOLA":
            return self.o + self.a * np.cosh(t)[..., None] * self.x + self.b * np.sinh(t)[..., None] * self.y
        _spend(t.size * (self.degree + 1) ** 2, "evaluating B-spline curves")
        return self.anchor + curve_values(self.net, self.knots, self.degree, t)

    def param(self, p):
        p = np.asarray(p, float)
        if self.kind == "LINE":
            return (p - self.p) @ self.d
        if self.kind in ("CIRCLE", "ELLIPSE"):
            d = p - self.o
            return np.arctan2((d @ self.y) / self.b, (d @ self.x) / self.a)
        if self.kind == "HYPERBOLA":
            return np.arcsinh(((p - self.o) @ self.y) / self.b)
        if p.ndim != 1:
            return np.array([self.param(point) for point in p.reshape(-1, 3)]).reshape(p.shape[:-1])
        if self.search is None:
            keys = np.unique(self.knots[(self.t0 <= self.knots) & (self.knots <= self.t1)])
            intervals = keys[:-1, None] + np.diff(keys)[:, None] * np.arange(8) / 8
            ts = np.r_[intervals.ravel(), keys[-1]]
            self.search = ts, self.eval(ts)
        ts, P = self.search
        i = int(np.argmin(np.linalg.norm(P - p, axis=1)))
        lo, hi = ts[max(i - 1, 0)], ts[min(i + 1, len(ts) - 1)]
        for _ in range(60):                                 # Golden-section search / 黄金分割探索
            m1, m2 = lo + 0.382 * (hi - lo), lo + 0.618 * (hi - lo)
            if np.linalg.norm(self.eval(m1) - p) < np.linalg.norm(self.eval(m2) - p):
                hi = m2
            else:
                lo = m1
        options = np.array([0.5 * (lo + hi), ts[i], self.t0, self.t1])
        return float(options[np.argmin(np.linalg.norm(self.eval(options) - p, axis=1))])


def _curve(model, ref, mm):
    name, a = model.get(ref)
    if name == "COMPLEX":
        parts = model.parts(ref)
        if "B_SPLINE_CURVE_WITH_KNOTS" in parts and "B_SPLINE_CURVE" in parts:
            bc = parts["B_SPLINE_CURVE"]
            kn = parts["B_SPLINE_CURVE_WITH_KNOTS"]
            wts = parts.get("RATIONAL_B_SPLINE_CURVE", [None])[0]
            return _bspline(bc[0], [_point(model, r) * mm for r in bc[1]], kn[0], kn[1],
                            None if wts is None else [float(x) for x in wts])
        return "+".join(n for n, _ in model.ent[int(ref)])
    if name == "LINE":
        p = _point(model, a[1]) * mm
        _, va = model.get(a[2], "VECTOR")
        return _Curve("LINE", p=p, d=_direction(model, va[1]))
    if name in ("CIRCLE", "ELLIPSE", "HYPERBOLA"):
        o, x, y, _ = _placement(model, a[1])
        radius = float(a[2]) * mm
        minor = radius if name == "CIRCLE" else float(a[3]) * mm
        if not (math.isfinite(radius) and math.isfinite(minor) and min(radius, minor) > 0):
            raise StepError("STEP: %s #%d has invalid radii" % (name, ref))
        return _Curve(name, o=o * mm, x=x, y=y, a=radius, b=minor)
    if name == "B_SPLINE_CURVE_WITH_KNOTS":
        return _bspline(a[1], [_point(model, r) * mm for r in a[2]], a[6], a[7], None)
    return name


def _bspline(degree, ctrl, mults, knots, weights):
    _memory(192 * len(ctrl), "loading spline curve control points", retain=True)
    points = np.asarray(ctrl)
    U = knot_vector(degree, len(points), mults, knots)
    net = homogeneous(points - points[0], weights)
    return _Curve("B_SPLINE_CURVE_WITH_KNOTS", ctrl=points, anchor=points[0], knots=U, degree=degree,
                  net=net, t0=U[degree], t1=U[len(points)], search=None)


def _offset(surf, distance):
    """Apply the signed offset to an analytic support. 解析曲面に符号付きオフセットを適用する。"""
    if not math.isfinite(distance) or not isinstance(surf, _Surface):
        raise StepError("STEP: only finite offsets of analytic planes, cylinders, cones, spheres and ring tori are supported",
                        reason="unsupported")
    k, o, a, b = surf.kind, surf.o, surf.a, surf.b
    if k == "PLANE":
        o = o + distance * surf.z
    elif k == "CONICAL_SURFACE":
        o = o - distance * math.sin(b) * surf.z
        a += distance * math.cos(b)
    elif k == "TOROIDAL_SURFACE":
        b += distance
    else:
        a += distance
    if ((k in ("CYLINDRICAL_SURFACE", "SPHERICAL_SURFACE") and a <= 0)
            or k == "CONICAL_SURFACE" and a < 0 or k == "TOROIDAL_SURFACE" and not 0 < b < a
            or not np.isfinite(o).all() or not math.isfinite(a)):
        raise StepError("STEP: offset collapses or reverses its analytic surface")
    return _Surface(k, o, surf.x, surf.y, surf.z, a, b)


class _Revolution:
    """Revolve a curve in a meridian half-plane. 子午線の半平面内の曲線を回転する。"""

    kind = "SURFACE_OF_REVOLUTION"
    periodic_u, periodic_v = True, False

    def __init__(self, o, z, curve):
        self.o, self.z, self.curve = o, z, curve
        if curve.kind == "LINE":
            vectors = np.array([curve.p - o, curve.d])
        elif curve.kind == "B_SPLINE_CURVE_WITH_KNOTS":
            vectors = curve.ctrl - o
        else:
            vectors = np.array([curve.o - o, curve.x, curve.y])
        radial = vectors - (vectors @ z)[:, None] * z
        sizes = np.linalg.norm(radial, axis=1)
        valid = np.flatnonzero(sizes > 1e-12 * np.linalg.norm(vectors, axis=1))
        if not len(valid):
            raise StepError("STEP: the revolution profile lies on its rotation axis")
        self.x = radial[valid[0]] / sizes[valid[0]]
        self.y = np.cross(z, self.x)
        if np.any(np.abs(vectors @ self.y) > 1e-10 * np.linalg.norm(vectors, axis=1)):
            raise StepError("STEP: the revolution profile does not lie in a meridian plane")

    def _profile(self, v):
        delta = self.curve.eval(v) - self.o
        r = delta @ self.x
        if np.any(r < -1e-10 * np.linalg.norm(delta, axis=-1)):
            raise StepError("STEP: the revolution trim crosses its rotation axis")
        return r, delta @ self.z

    def eval(self, u, v):
        r, z = self._profile(v)
        radial = np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y
        return self.o + r[..., None] * radial + z[..., None] * self.z

    def params(self, points):
        delta = np.asarray(points) - self.o
        x, y, z = delta @ self.x, delta @ self.y, delta @ self.z
        r = np.hypot(x, y)
        v = self.curve.param(self.o + r[..., None] * self.x + z[..., None] * self.z)
        return np.stack([np.arctan2(y, x), v], axis=-1), r <= 1e-12 * np.linalg.norm(delta, axis=-1)

    def _tangent(self, v):
        if self.curve.kind == "LINE":
            return np.broadcast_to(self.curve.d, np.shape(v) + (3,))
        c = self.curve
        scale = c.t1 - c.t0 if c.kind == "B_SPLINE_CURVE_WITH_KNOTS" else 1.
        lo, hi = v - scale * 1e-6, v + scale * 1e-6
        if c.kind == "B_SPLINE_CURVE_WITH_KNOTS":
            lo, hi = np.maximum(lo, c.t0), np.minimum(hi, c.t1)
        return (c.eval(hi) - c.eval(lo)) / (hi - lo)[..., None]

    def normal(self, u, v):
        tangent = self._tangent(v)
        radial = np.cos(u)[..., None] * self.x + np.sin(u)[..., None] * self.y
        normal = (tangent @ self.z)[..., None] * radial - (tangent @ self.x)[..., None] * self.z
        norm = np.linalg.norm(normal, axis=-1)
        if np.any(norm == 0.):
            raise StepError("STEP: the revolution profile has a singular tangent")
        return normal / norm[..., None]

    def metric(self, uv):
        v = uv[:, 1].mean()
        r, _ = self._profile(v)
        return (max(r, 1e-12), max(np.linalg.norm(self._tangent(v)), 1e-12))


def _revolution(model, args, mm):
    _, profile, axis = args
    _, axis_args = model.get(axis, "AXIS1_PLACEMENT")
    o = _point(model, axis_args[1]) * mm
    z = _direction(model, axis_args[2]) if axis_args[2] is not None else np.array([0., 0., 1.])
    curve = _curve(model, profile, mm)
    if isinstance(curve, str):
        raise StepError("STEP: unsupported revolution profile %s (entity #%d)" % (curve, profile), reason="unsupported")
    return _Revolution(o, z, curve)


class _Extrusion:
    """A curve swept along a straight axis. 直線軸に沿って曲線を押し出す曲面。"""

    kind = "SURFACE_OF_LINEAR_EXTRUSION"
    periodic_v = False

    def __init__(self, curve, direction):
        self.curve = curve
        self.direction = direction
        self.periodic_u = curve.closed
        if curve.kind != "B_SPLINE_CURVE_WITH_KNOTS":
            normal = np.cross(curve.x, curve.y)
            along = normal @ direction
            if abs(along) <= 64 * np.finfo(float).eps:
                raise StepError("STEP: the extrusion runs in the plane of its conic profile", reason="unsupported")
            self.plane = normal / along

    def spline_chart(self, edges, tol):
        # Enclose the trim in a finite interval of the exact, unbounded sweep.
        # 無限に続く押出し面のうち、境界を含む範囲を厳密なスプラインとして表現する。
        c = self.curve
        axis = self.direction
        origin = c.ctrl[0]
        _memory(1536 * len(c.ctrl) + 128 * sum(len(e.ts) for e in edges),
                "building the spline chart of an extrusion", retain=True)
        heights = np.concatenate([(edge.points() - origin) @ axis for edge in edges])
        profile = (c.ctrl - origin) @ axis
        lo, hi = heights.min() - profile.max() - tol, heights.max() - profile.min() + tol
        poles = np.stack((c.ctrl + lo * axis, c.ctrl + hi * axis), axis=1)
        weights = np.repeat(c.net[:, 3, None], 2, axis=1)
        return SplineSurface(poles, (c.degree, 1), (c.knots, np.array([0., 0., 1., 1.])), weights, _spend)

    def eval(self, u, v):
        return self.curve.eval(u) + np.asarray(v)[..., None] * self.direction

    def params(self, points):
        v = (points - self.curve.o) @ self.plane
        u = self.curve.param(points - v[..., None] * self.direction)
        return np.stack((u, v), axis=-1), np.zeros(u.shape, dtype=bool)

    def normal(self, u, v):
        c = self.curve
        s, t = (np.sinh(u), np.cosh(u)) if c.kind == "HYPERBOLA" else (-np.sin(u), np.cos(u))
        tangent = (c.a * s)[..., None] * c.x + (c.b * t)[..., None] * c.y
        n = np.cross(tangent, self.direction)
        length = np.linalg.norm(n, axis=-1)
        if np.any(length == 0.) or not np.isfinite(length).all():
            raise StepError("STEP: the extrusion profile has a singular surface normal", reason="trim")
        return n / length[..., None]

    def metric(self, uv):
        return max(self.curve.a, self.curve.b), 1.

    def linear_error(self, uv):
        u = uv[..., 0]
        c = self.curve
        # The sweep is affine in the axis coordinate, so only the curve contributes.
        # 押出し軸方向はアフィンなので、曲線だけが補間誤差に寄与する。
        if c.kind == "HYPERBOLA":
            span = np.abs(u).max(axis=1)
            bound = np.hypot(c.a * np.cosh(span), c.b * np.sinh(span))
        else:
            bound = max(c.a, c.b)
        return bound * np.ptp(u, axis=1)**2 / 8


def _extrusion(model, args, mm):
    _, profile, vector = args
    _, (_, direction, magnitude) = model.get(vector, "VECTOR")
    if not (math.isfinite(float(magnitude)) and float(magnitude) > 0.):
        raise StepError("STEP: the extrusion vector must have a positive finite magnitude")
    direction = _direction(model, direction)
    curve = _curve(model, profile, mm)
    if isinstance(curve, str):
        raise StepError("STEP: unsupported extrusion profile %s (entity #%d)" % (curve, profile), reason="unsupported")
    if curve.kind == "LINE":
        normal = np.cross(curve.d, direction)
        size = np.linalg.norm(normal)
        if size <= 64 * np.finfo(float).eps:
            raise StepError("STEP: the extrusion line is parallel to its axis", reason="unsupported")
        normal /= size
        return _Surface("PLANE", curve.p, curve.d, np.cross(normal, curve.d), normal)
    return _Extrusion(curve, direction)


_BOUNDED_PATCHES = (SplineSurface, _Extrusion)


# ---------------------------------------------------------------- Chord samples / 弦誤差の標本
_FRACTIONS = np.array([.25, .5, .75])
_PERIOD = 2 * math.pi


def _angle_step(radius, tol):
    return min(math.pi / 2, 4 * math.asin(math.sqrt(min(.5, .5 * (tol / radius)))))


def _segments(span, step, budget):
    return budget if step * budget < span else max(1, math.ceil(span / step))


def _curve_probes(c, ts):
    spans = ts[:-1, None] + np.diff(ts)[:, None] * _FRACTIONS
    return c.eval(spans.ravel()).reshape(-1, len(_FRACTIONS), 3)


def _curve_errors(samples, points):
    chords = points[:-1, None] + _FRACTIONS[None, :, None] * (points[1:] - points[:-1])[:, None]
    return np.linalg.norm(samples - chords, axis=2).max(axis=1)


def _sample_curve(c, ta, tb, tol, limit):
    """Sample a 3D curve between its endpoints. 両端点の間で三次元曲線を標本化する。"""
    if c.kind == "LINE":
        return np.array([ta, tb])
    if c.kind in ("CIRCLE", "ELLIPSE", "HYPERBOLA"):
        # Bound interpolation error by the maximum second derivative. / 線形補間誤差を二階微分の最大値で抑える。
        bound = max(c.a, c.b)
        if c.kind == "HYPERBOLA":
            t = max(abs(ta), abs(tb))
            bound = math.hypot(c.a * math.cosh(t), c.b * math.sinh(t))
        step = min(math.pi / 2, math.sqrt(8 * (tol / bound)))
        count = max(2, _segments(abs(tb - ta), step, limit - 1))
        _memory(8 * (count + 1), "storing conic edge stations", retain=True)
        _spend(count, "sampling conic edges")
        return np.linspace(ta, tb, count + 1)
    ts = curve_stations(c.net, c.knots, c.degree, ta, tb, tol, limit, _spend, _memory)
    _memory(ts.nbytes, "storing spline edge stations", retain=True)
    return ts


# ---------------------------------------------------------------- Polygon triangulation / 多角形の三角形分割
def _area2(P):
    x, y = (P - P[0]).T
    return float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def _point_in_poly(pt, P):
    _spend(len(P), "testing trim containment")
    x, y = pt
    end = np.roll(P, -1, axis=0)
    cuts = (P[:, 1] > y) != (end[:, 1] > y)
    starts, ends = P[cuts], end[cuts]
    crossings = starts[:, 0] + (y - starts[:, 1]) * (ends[:, 0] - starts[:, 0]) / (ends[:, 1] - starts[:, 1])
    return np.count_nonzero(x < crossings) % 2 == 1


def _bridge_holes(outer, holes, contacts=()):
    """Join a CCW outer ring and CW holes. 反時計回りの外周と時計回りの内周を橋でつなぐ。"""
    pts = np.vstack([outer, *holes])
    bases = np.cumsum([len(outer), *(len(hole) for hole in holes)])
    eps = 1e-14 * float(np.ptp(pts, axis=0).max())
    ring = list(range(len(outer)))
    order = sorted(range(len(holes)), key=lambda h: -holes[h][:, 0].max())
    for h in order:
        H = holes[h]
        base = bases[h]
        if contacts and contacts[h] is not None:
            outside, inside = contacts[h]
            k = ring.index(outside)
            chain = [base + (inside + j) % len(H) for j in range(1, len(H))]
            ring = ring[:k + 1] + chain + [outside] + ring[k + 1:]
            continue
        hi = int(np.argmax(H[:, 0]))
        M = H[hi]
        # Nearest visible vertex, preferring the right. / 右側を優先し、見通せる最寄りの頂点を選ぶ。
        P = pts[ring]
        cand = sorted(range(len(ring)), key=lambda k: (P[k, 0] < M[0] - 1e-12, np.hypot(*(P[k] - M))))
        chosen = None
        for k in cand:
            _spend(len(P) + len(pts), "finding a visible bridge across trim holes")
            A = P[k]
            if not (_in_corner(P[k - 1], A, P[(k + 1) % len(P)], M, eps)
                    and _in_corner(H[hi - 1], M, H[(hi + 1) % len(H)], A, eps)):
                continue
            if not _bridge_clear(M, A, P, eps) or any(not _bridge_clear(M, A, hole, eps) for hole in holes):
                continue
            midpoint = (M + A) / 2
            if _point_in_poly(midpoint, outer) and not any(_point_in_poly(midpoint, hole) for hole in holes):
                chosen = k
                break
        if chosen is None:
            raise StepError("STEP: could not join a hole of a face to its outer loop")
        hring = [base + (hi + j) % len(H) for j in range(len(H))]
        ring = ring[:chosen + 1] + hring + [hring[0], ring[chosen]] + ring[chosen + 1:]
    return pts, ring


def _orient(a, b, c):
    ab, ac = b - a, c - a
    return ab[..., 0] * ac[..., 1] - ab[..., 1] * ac[..., 0]


def _in_corner(a, b, c, p, eps):
    left = _orient(a, b, p) > eps * np.linalg.norm(b - a)
    right = _orient(b, c, p) > eps * np.linalg.norm(c - b)
    return (left and right) if _orient(a, b, c) >= 0 else (left or right)


def _segment_hits(a, b, c, d, eps):
    """Include endpoint and collinear contacts. 端点接触や同一直線上の接触も含める。"""
    within = np.all((np.minimum(a, b) <= np.maximum(c, d) + eps)
                    & (np.minimum(c, d) <= np.maximum(a, b) + eps), axis=-1)
    p, q = _orient(a, b, c), _orient(a, b, d)
    t, u = _orient(c, d, a), _orient(c, d, b)
    ab, cd = eps * np.linalg.norm(b - a, axis=-1), eps * np.linalg.norm(d - c, axis=-1)
    return (within & ~((p > ab) & (q > ab)) & ~((p < -ab) & (q < -ab))
            & ~((t > cd) & (u > cd)) & ~((t < -cd) & (u < -cd)))


def _bridge_clear(a, b, ring, eps):
    end = np.roll(ring, -1, axis=0)
    at_start = ((ring == a).all(1) | (ring == b).all(1))
    at_end = ((end == a).all(1) | (end == b).all(1))
    # Incident edges can touch an endpoint. / 橋と接続する辺は端点で接触できる。
    other = np.where(at_start[:, None], end, ring)
    collinear = np.abs(_orient(a, b, other)) <= eps * np.linalg.norm(b - a)
    forward = np.where((ring == a).all(1) | (end == a).all(1), (other - a) @ (b - a), (other - b) @ (a - b))
    return not np.any(_segment_hits(a, b, ring, end, eps) & (~(at_start | at_end) | (collinear & (forward > 0))))


def _check_rings(rings, contacts=()):
    """Check the boundaries in UV before inserting bridges. 橋を作る前に UV 上で境界を検証する。"""
    if any(len(P) < 3 for P in rings):
        raise StepError("STEP: a trim loop has fewer than three points in its parameter plane")
    starts = np.vstack(rings)
    ends = np.vstack([np.roll(P, -1, axis=0) for P in rings])
    following = np.concatenate([np.roll(np.arange(len(P)), -1) + start
                                for P, start in zip(rings, np.cumsum([0, *(len(P) for P in rings[:-1])]))])
    eps = 1e-14 * float(np.ptp(starts, axis=0).max())
    if np.any(np.linalg.norm(ends - starts, axis=1) <= eps):
        raise StepError("STEP: a trim loop has coincident consecutive points in its parameter plane")
    allowed = np.arange(len(starts))
    base = len(rings[0])
    for hole, contact in zip(rings[1:], contacts):
        if contact is not None:
            outside, inside = contact
            allowed[base + inside] = outside
        base += len(hole)
    for i, j in _aabb_pairs(np.minimum(starts, ends), np.maximum(starts, ends), eps):
        separate = (following[i] != j) & (following[j] != i)
        i, j = i[separate], j[separate]
        hits = np.flatnonzero(_segment_hits(starts[i], ends[i], starts[j], ends[j], eps))
        for k in hits:
            a, b = i[k], j[k]
            a0, a1, b0, b1 = a, following[a], b, following[b]
            aa, bb = (a0, a1), (b0, b1)
            shared = [(x, y) for x in aa for y in bb if x != y and allowed[x] == allowed[y]]
            if len(shared) == 1:
                x, y = shared[0]
                va, vb = starts[a0 + a1 - x] - starts[x], starts[b0 + b1 - y] - starts[y]
                collinear = abs(_orient(np.zeros(2), va, vb)) <= eps * max(np.linalg.norm(va), np.linalg.norm(vb))
                if not collinear or va @ vb <= 0:
                    continue
            raise StepError("STEP: trim boundaries cross or touch in their parameter plane")


def _ear_clip(P, ring, metric=(1.0, 1.0), curved=None):
    """Clip the best-shaped valid ear from a CCW polygon. 反時計回りの多角形から形状のよい耳を順次切る。"""
    _memory(640 * len(ring), "triangulating face boundaries")
    idx = np.array(ring)
    tris = []
    uv = P
    P = (P - P[0]) * np.asarray(metric, float)
    scale = max(np.ptp(P[:, 0]), np.ptp(P[:, 1]), 1e-300)
    height = 64 * np.finfo(float).eps * scale
    _spend(len(P) * max(1, len(P).bit_length()), "indexing a trim polygon")
    order = np.argsort(P, axis=0, kind="stable").T
    sorted_coords = np.take_along_axis(P.T, order, axis=1)
    active = np.bincount(idx, minlength=len(P))
    cycle = np.arange(len(idx))
    before, after = np.roll(cycle, 1), np.roll(cycle, -1)
    alive = np.ones(len(idx), dtype=bool)
    heap = []

    def winds(indices):
        if curved is None:
            return True
        surf, xyz = curved
        centres, tri = uv[indices].mean(axis=-2), xyz[indices]
        cross = np.cross(tri[..., 1, :] - tri[..., 0, :], tri[..., 2, :] - tri[..., 0, :])
        return np.all((surf.normal(*np.moveaxis(centres, -1, 0)) * cross).sum(axis=-1) > 0)

    def offer(corners):
        _spend(len(corners), "triangulating trim boundaries")
        prev, following = before[corners], after[corners]
        a, b, c = P[idx[prev]], P[idx[corners]], P[idx[following]]
        cr = _orient(a, b, c)
        l2 = np.maximum.reduce([((b - a) ** 2).sum(1), ((c - b) ** 2).sum(1), ((c - a) ** 2).sum(1)])
        guard = height * np.sqrt(l2)
        good = cr > guard
        for item in zip(-cr[good] / l2[good], corners[good], prev[good], following[good], cr[good], guard[good]):
            heappush(heap, item)

    n = restart = len(idx)
    offer(cycle)
    while n > 3:
        if not heap:
            # A removed vertex can unblock a previously rejected ear. / 頂点を除くと候補の耳が開く場合がある。
            if restart == n:
                raise StepError("STEP: a face polygon could not be triangulated without a fold or degenerate ear")
            restart = n
            offer(cycle[alive])
            continue
        _, i, prev, following, cr, guard = heappop(heap)
        if not alive[i] or before[i] != prev or after[i] != following:
            continue
        ia, ib, ic = idx[[prev, i, following]]
        a, b, c = P[[ia, ib, ic]]
        if n == 4:
            last = idx[after[following]]
            if _orient(a, c, P[last]) <= guard or not winds([ia, ic, last]):
                continue
        # Search only the triangle's bounding box grown by the orientation guard.
        # 向き判定の丸め誤差分だけ広げた三角形の範囲に探索を限定する。
        lo, hi = np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c)
        margin = guard / cr * (2 * (hi - lo) + scale)
        ranges = [np.searchsorted(coords, [start, end], side="left")
                  for coords, start, end in zip(sorted_coords, lo - margin, hi + margin)]
        axis = int(ranges[1][1] - ranges[1][0] < ranges[0][1] - ranges[0][0])
        start, end = ranges[axis]
        candidates = order[axis, start:end]
        _spend(end - start + 1, "testing a trim triangle")
        near = P[candidates[active[candidates] > 0]]
        inside = ((_orient(a, b, near) >= -guard) & (_orient(b, c, near) >= -guard)
                  & (_orient(c, a, near) >= -guard))
        same = ((near == a).all(1) | (near == b).all(1) | (near == c).all(1))
        if np.any(inside & ~same) or not winds([ia, ib, ic]):
            continue
        tris.append((ia, ib, ic))
        active[ib] -= 1
        alive[i] = False
        before[following], after[prev] = prev, following
        n -= 1
        offer(np.array([prev, following]))
    i = cycle[alive][0]
    idx = idx[[before[i], i, after[i]]]
    final = P[idx]
    guard = height * np.linalg.norm(final - np.roll(final, -1, axis=0), axis=1).max()
    if len(idx) != 3 or _orient(*final) <= guard or not winds(idx):
        raise StepError("STEP: a face polygon ends in a degenerate ear")
    tris.append(tuple(int(x) for x in idx))
    return np.asarray(tris, dtype=np.int64)


def _metric(surf, P):
    if isinstance(surf, (*_BOUNDED_PATCHES, _Revolution)):
        return surf.metric(P)
    k = surf.kind
    if k in ("PLANE", "CAP_CHART"):
        return (1.0, 1.0)
    if k == "CYLINDRICAL_SURFACE":
        return (surf.a, 1.0)
    if k == "CONICAL_SURFACE":
        return (max(abs(surf.a + float(np.mean(P[:, 1])) * math.tan(surf.b)), 1e-9), 1.0)
    if k == "SPHERICAL_SURFACE":
        return (surf.a * max(math.cos(float(np.mean(P[:, 1]))), 0.1), surf.a)
    return (surf.a + surf.b, surf.b)


# ---------------------------------------------------------------- Face meshing / 面の分割
def _slop(points):
    span = float(np.ptp(points, axis=0).max())
    magnitude = float(np.abs(points).max())
    return 2e-10 * span + 64 * np.finfo(float).eps * max(1., magnitude)


def _gap(actual, exact, allowance, message):
    distance = float(np.linalg.norm(actual - exact, axis=-1).max())
    if not math.isfinite(distance) or distance > max(allowance, _slop(np.vstack((actual, exact)))):
        raise StepError("STEP: %s (gap %.9g mm, allowance %.9g mm)"
                        % (message, distance, allowance), reason="source_gap")
    return distance


def _flag(arg):
    if not isinstance(arg, Enum) or arg not in ("T", "F"):
        raise StepError("STEP: expected a .T. or .F. orientation")
    return arg == "T"


def _id_list(ids):
    return ", ".join("#%d" % eid for eid in sorted(ids))


def _counts(counts):
    return ", ".join("%s x %d" % item for item in sorted(counts.items()))


@dataclass
class _Edge:
    start: Ref
    end: Ref
    curve: _Curve
    ts: np.ndarray
    endpoints: np.ndarray
    gap: float

    def points(self):
        points = self.curve.eval(self.ts)
        points[[0, -1]] = self.endpoints
        return points

    @property
    def full_period(self):
        return self.curve.closed and math.isclose(abs(self.ts[-1] - self.ts[0]), _PERIOD, rel_tol=0., abs_tol=1e-12)


def _vertex(model, ref, mm):
    return _point(model, model.get(ref, "VERTEX_POINT")[1][1]) * mm


def _read_edge(model, edge, curves, tol, mm, limit, allowance):
    _, a = model.get(edge, "EDGE_CURVE")
    start, end, curve_ref, same_sense = a[1:]
    if not isinstance(start, Ref) or not isinstance(end, Ref):
        raise StepError("STEP: edge #%d is missing a vertex endpoint" % edge)
    same = _flag(same_sense)
    vertices = np.array([_vertex(model, start, mm), _vertex(model, end, mm)])
    name, args = model.get(curve_ref)
    if name in ("SURFACE_CURVE", "SEAM_CURVE"):
        curve_ref = args[1]
    if curve_ref not in curves:
        curves[curve_ref] = _curve(model, curve_ref, mm)
    c = curves[curve_ref]
    if isinstance(c, str):
        raise StepError("STEP: edge #%d uses unsupported curve %s" % (edge, c), reason="unsupported")
    if start == end and c.kind == "B_SPLINE_CURVE_WITH_KNOTS":
        ta, tb = (c.t0, c.t1) if same else (c.t1, c.t0)
    else:
        ta, tb = map(c.param, vertices)
        if c.closed:
            span = (tb - ta if same else ta - tb) % _PERIOD
            # A surface edge can export its full turn with two copies of the seam vertex.
            # 曲面上の閉じた辺では、継ぎ目の頂点が別々に書き出される場合がある。
            if start == end or (name in ("SURFACE_CURVE", "SEAM_CURVE") and span == 0
                                and np.array_equal(vertices[0], vertices[1])):
                span = _PERIOD
            tb = ta + (span if same else -span)
    if (tb - ta if same else ta - tb) <= 0:
        raise StepError("STEP: edge #%d has a zero or reversed parameter span" % edge)
    gap = _gap(vertices, c.eval(np.array([ta, tb])), allowance,
               "edge #%d vertex endpoints do not lie on its curve" % edge)
    return _Edge(start, end, c, _sample_curve(c, ta, tb, tol, limit), vertices, gap)


@dataclass
class _Loop:
    ref: Ref
    outer: bool
    forward: bool
    vertex: np.ndarray | None
    edges: list
    pinch: np.ndarray | None = None


@dataclass
class _Face:
    ref: Ref
    surface: _Surface
    forward: bool
    loops: list[_Loop]


@dataclass
class _Ring:
    loop: _Loop
    uv: np.ndarray
    xyz: np.ndarray
    winds: tuple[int, int]
    gap: float


def _read_loop(model, ref, edge_cache, curves, mm, tol, limit, allowance):
    name, a = model.get(ref)
    if name not in ("FACE_BOUND", "FACE_OUTER_BOUND"):
        raise StepError("STEP: bound #%d has type %s" % (ref, name))
    loop_ref, ori = a[1], _flag(a[2])
    kind, args = model.get(loop_ref)
    if kind == "VERTEX_LOOP":
        return _Loop(loop_ref, name == "FACE_OUTER_BOUND", ori, _vertex(model, args[1], mm), [])
    if kind != "EDGE_LOOP" or not args[1]:
        raise StepError("STEP: loop #%d is empty or has unsupported type %s" % (loop_ref, kind))
    uses, starts, ends = [], [], []
    for use in args[1]:
        _, oa = model.get(use, "ORIENTED_EDGE")
        eref, forward = oa[3], _flag(oa[4])
        if eref not in edge_cache:
            edge_cache[eref] = _read_edge(model, eref, curves, tol, mm, limit, allowance)
        e = edge_cache[eref]
        uses.append((eref, forward))
        starts.append(e.start if forward else e.end)
        ends.append(e.end if forward else e.start)
    for i, (end, start) in enumerate(zip(ends, starts[1:] + starts[:1])):
        if end != start:
            before, after = uses[i][0], uses[(i + 1) % len(uses)][0]
            if any(e.full_period and {e.start, e.end} == {start, end}
                   for e in (edge_cache[before], edge_cache[after])):
                continue
            raise StepError("STEP: loop #%d is disconnected between edges #%d and #%d (vertices #%d and #%d)"
                            % (loop_ref, before, after, end, start))
    repeated = [v for v, n in Counter(starts).items() if n == 2]
    pinch = _vertex(model, repeated[0], mm) if len(repeated) == 1 and len(set(starts)) == len(starts) - 1 else None
    return _Loop(loop_ref, name == "FACE_OUTER_BOUND", ori, None, uses, pinch)


def _rim_phase(surf, edge):
    uv, _ = surf.params(edge.curve.eval(np.linspace(edge.ts[0], edge.ts[-1], 5)))
    for axis in range(2 if surf.periodic_v else 1):
        angles = np.unwrap(uv[:, axis])
        turns = (angles[-1] - angles[0]) / _PERIOD
        sign = round(turns)
        if abs(sign) == 1 and np.allclose(np.diff(angles), sign * math.pi / 2, rtol=0., atol=2e-9):
            return axis, angles[0] / _PERIOD, sign
    return None


def _align_band_edges(faces, edges):
    """Share angular stations across full conic rims. 帯を構成する円錐曲線の両縁で同じ角度を標本化する。"""
    neighbours = {e: {} for e in edges}
    for face in faces:
        loops = [loop for loop in face.loops if loop.edges]
        if not face.surface.periodic_u or len(loops) != 2 or any(len(loop.edges) != 1 for loop in loops):
            continue
        a, b = (loop.edges[0][0] for loop in loops)
        if not all(edges[k].full_period for k in (a, b)):
            continue
        pa, pb = (_rim_phase(face.surface, edges[e]) for e in (a, b))
        if pa is None or pb is None or pa[0] != pb[0]:
            continue
        # A local rim fraction maps to the other as offset + sign*f. / 周回比率の原点と向きを対応づける。
        _, origin_a, sign_a = pa
        _, origin_b, sign_b = pb
        sign = sign_a * sign_b
        offset = (origin_a - origin_b) * sign_b
        neighbours[a][b] = (offset, sign)
        neighbours[b][a] = (-offset * sign, sign)
    seen = set()
    for start, links in neighbours.items():
        if not links or start in seen:
            continue
        phases, pending = {start: (0., 1)}, [start]
        while pending:
            edge = pending.pop()
            origin, sign = phases[edge]
            for other, (offset, senses) in neighbours[edge].items():
                other_sign = sign * senses
                new_origin = origin - other_sign * offset
                if other in phases:
                    stored, stored_sign = phases[other]
                    if stored_sign != other_sign or abs(math.remainder(new_origin - stored, 1.)) > 1e-10:
                        raise StepError("STEP: inconsistent periodic phases between edges #%d and #%d" % (edge, other))
                else:
                    phases[other] = (new_origin, other_sign)
                    pending.append(other)
        seen.update(phases)
        count = max(len(edges[e].ts) - 1 for e in phases)
        _memory(8 * len(phases) * (count + len(phases) + 1), "aligning periodic edge stations", retain=True)
        stations = np.r_[np.arange(count) / count, [origin % 1. for origin, _ in phases.values()]]
        for edge, (origin, sign) in phases.items():
            e = edges[edge]
            fractions = np.sort(((stations - origin) * sign) % 1.)
            fractions = fractions[(fractions > 1e-10) & (fractions < 1. - 1e-10)]
            fractions = fractions[np.r_[True, np.diff(fractions) > 1e-10]] if len(fractions) else fractions
            e.ts = e.ts[0] + np.r_[0., fractions, 1.] * (e.ts[-1] - e.ts[0])


def _sample_face_loop(surf, loop, points, chart, allowance):
    if loop.vertex is not None:
        xyz = loop.vertex[None]
        uv, poles = surf.params(xyz)
    else:
        pieces = [(points[edge], *chart[edge], slice(None, -1) if fwd else slice(None, 0, -1))
                  for edge, fwd in loop.edges]
        if isinstance(surf, SplineSurface) and surf.collapsed:
            for i, (p, uv, singular, trim) in enumerate(pieces):
                step = trim.step or 1
                end = -1 if step == 1 else 0
                next_p, next_uv, _, next_trim = pieces[(i + 1) % len(pieces)]
                start = 0 if next_trim.step != -1 else -1
                if (np.array_equal(p[end], next_p[start]) and not np.array_equal(uv[end], next_uv[start])
                        and any(uv[end, a] == next_uv[start, a] == v for a, v, _ in surf.collapsed)):
                    pieces[i] = (p, uv, singular, slice(None, None, step))
        xyz, uv, poles = (np.concatenate([piece[k][piece[-1]] for piece in pieces]) for k in range(3))
    message = "loop #%d leaves its face surface" % loop.ref
    gap = _gap(xyz, surf.eval(*uv.T), allowance, message)
    if loop.vertex is not None:
        return _Ring(loop, uv, xyz, (0, 0), gap)
    if len(uv) < 3 or poles.all():
        raise StepError("STEP: loop #%d has no area or period" % loop.ref)
    if poles.any():
        # A pole needs the longitudes of both incident sides. / 極には両側の経度を与える。
        expanded = []
        valid = np.flatnonzero(~poles)
        for i, (u, v) in enumerate(uv):
            if poles[i]:
                k = np.searchsorted(valid, i)
                expanded.extend(((uv[valid[k - 1], 0], v), (uv[valid[k % len(valid)], 0], v)))
            else:
                expanded.append((u, v))
        uv = np.asarray(expanded)
        xyz = np.repeat(xyz, 1 + poles, axis=0)
    uv = np.vstack((uv, uv[0]))
    for dim, periodic in enumerate((surf.periodic_u, surf.periodic_v)):
        if periodic:
            uv[:, dim] = np.unwrap(uv[:, dim])
    winds = tuple(np.rint((uv[-1] - uv[0]) / _PERIOD).astype(int))
    return _Ring(loop, uv, np.vstack((xyz, xyz[0])), winds, gap)


def _refine_spline_trim(surf, edge, allowance, tol, limit):
    # Split the shared edge before either incident face is built. / 隣接面を分割する前に共有辺の標本を増やす。
    _memory(544 * len(edge.ts), "projecting a spline trim")
    xyz = edge.points()
    uv, _ = surf.params(xyz)
    uv = surf.trim_parameters(xyz, uv)
    message = "trim edge leaves its B-spline face"
    _gap(xyz, surf.eval(*uv.T), allowance, message)
    while True:
        segments = np.stack((uv[:-1], uv[1:]), axis=1)
        refine = surf.linear_error(segments) > tol
        if not refine.any():
            _memory(24 * len(edge.ts), "storing a spline trim chart", retain=True)
            return edge.ts, uv
        count = len(edge.ts) + np.count_nonzero(refine)
        if count > limit:
            raise StepError("STEP: B-spline trim cannot meet its chord tolerance within the point limit",
                            reason="tolerance")
        _memory(544 * count, "refining a spline trim")
        mids = edge.ts[:-1] + np.diff(edge.ts) / 2
        if np.any((mids[refine] == edge.ts[:-1][refine]) | (mids[refine] == edge.ts[1:][refine])):
            raise StepError("STEP: B-spline trim cannot be refined further in its parameter plane",
                            reason="spline_trim")
        at = np.flatnonzero(refine) + 1
        added = edge.curve.eval(mids[refine])
        middle, _ = surf.params(added, segments[refine].mean(axis=1))
        edge.ts = np.insert(edge.ts, at, mids[refine])
        uv = np.insert(uv, at, middle, axis=0)
        if surf.collapsed:
            xyz = np.insert(xyz, at, added, axis=0)
            uv = surf.trim_parameters(xyz, uv)
            _gap(xyz, surf.eval(*uv.T), allowance, message)
        else:
            _gap(added, surf.eval(*middle.T), allowance, message)


def _grid(surf, low, high, rows, axis, low_pole, high_pole):
    """Triangulate a parameter strip, collapsing singular rows. 特異な行を一点にまとめながら帯を分割する。"""
    count = (rows + 1) * len(low)
    _spend(count, "sampling a periodic surface")
    _memory(256 * count, "sampling a periodic surface")
    ratio = np.linspace(0., 1., rows + 1)[:, None, None]
    uv = (low[None] + ratio * (high - low)[None]).reshape(-1, 2)
    width = len(low)
    ids = np.arange(len(uv)).reshape(-1, width)
    a, b, c, d = ids[:-1, :-1], ids[:-1, 1:], ids[1:, 1:], ids[1:, :-1]
    lower = np.stack((a, b, c), axis=-1)[int(low_pole):]
    upper = np.stack((a, c, d), axis=-1)[:rows - int(high_pole)]
    tri = np.vstack((lower.reshape(-1, 3), upper.reshape(-1, 3)))
    if axis == 1:
        uv, tri = uv[:, ::-1], tri[:, ::-1]
    return uv, surf.eval(*uv.T), tri


def _whole_surface(surf, tol, limit):
    sphere = surf.kind == "SPHERICAL_SURFACE"
    v0, v1 = (-math.pi / 2, math.pi / 2) if sphere else (-math.pi, math.pi)
    step_tol = tol / (2.5 if sphere else 4)
    nu = max(4, _segments(_PERIOD, _angle_step(surf.a + surf.b, step_tol), limit))
    nv = max(3, _segments(v1 - v0, _angle_step(surf.a if sphere else surf.b, step_tol), limit))
    # Keep an auditable coarse candidate when the budget binds. / 予算に達した場合も粗い候補を測定する。
    if (nu + 1) * (nv + 1) > limit:
        shrink = math.sqrt(limit / ((nu + 1) * (nv + 1)))
        nu, nv = max(4, int(nu * shrink)), max(3, int(nv * shrink))
        nu = max(4, min(nu, limit // (nv + 1) - 1))
    u = np.linspace(0., _PERIOD, nu + 1)
    return _grid(surf, np.column_stack((u, np.full_like(u, v0))), np.column_stack((u, np.full_like(u, v1))),
                 nv, 0, sphere, sphere)


class _CapChart:
    """Charts regular at a sphere pole or cone tip. 球の極や円錐の頂点で経度に依存しない座標系。"""

    kind = "CAP_CHART"

    def __init__(self, surface, basis=None, central=False):
        self.surf = surface
        self.basis = basis
        self.central = central

    def params(self, xyz):
        d = xyz - self.surf.o
        if self.basis is None:
            return np.stack((d @ self.surf.x, d @ -self.surf.y), axis=-1), None
        local = (d @ self.basis.T) / np.linalg.norm(d, axis=-1, keepdims=True)
        if self.central:
            return self.surf.a * local[..., :2] / local[..., 2:], None
        return 2 * self.surf.a * local[..., :2] / (1. + local[..., 2:]), None

    def eval(self, x, y):
        if self.basis is None:
            radius = np.hypot(x, y)
            v = (radius - self.surf.a) / math.tan(self.surf.b)
            return self.surf.o + x[..., None] * self.surf.x - y[..., None] * self.surf.y + v[..., None] * self.surf.z
        if self.central:
            local = np.stack((x, y, np.full_like(x, self.surf.a)), axis=-1)
            return self.surf.o + self.surf.a * (local / np.linalg.norm(local, axis=-1, keepdims=True)) @ self.basis
        u, v = x / (2 * self.surf.a), y / (2 * self.surf.a)
        r2 = u * u + v * v
        return self.surf.o + self.surf.a * (np.stack((2 * u, 2 * v, 1 - r2), -1) / (1 + r2)[..., None]) @ self.basis

    def normal(self, x, y):
        if self.basis is None:
            return self.surf.normal(np.arctan2(-y, x), np.zeros_like(x))
        return (self.eval(x, y) - self.surf.o) / self.surf.a


def _cap_mesh(surf, face, rim, tol, limit):
    # Keep the original shared 3D rim, dropping only copies inserted at singular stations.
    # 元の共有境界を保ち、特異点で挿入された同一点の複製だけを除く。
    points = rim.xyz[:-1]
    xyz = points[np.any(points != np.roll(points, 1, axis=0), axis=1)]
    if len(xyz) < 3:
        raise StepError("STEP: a singular trim has fewer than three distinct stations", reason="unsupported_trim")
    if surf.kind == "CONICAL_SURFACE":
        chart = _CapChart(surf)
        uv, _ = chart.params(xyz)
        if np.min(np.linalg.norm(uv, axis=1)) > _slop(xyz) and _point_in_poly((0., 0.), uv):
            raise StepError("STEP: this cone chart requires a shared trim station at the apex", reason="unsupported_trim")
    else:
        directions = xyz - surf.o
        directions /= np.linalg.norm(directions, axis=1, keepdims=True)
        mean = directions.mean(axis=0)
        axes = np.vstack((np.eye(3), -np.eye(3), mean))
        axes = axes[np.linalg.norm(axes, axis=1) > 1e-12]
        axes /= np.linalg.norm(axes, axis=1, keepdims=True)
        safety = 1 + (directions @ axes.T).min(axis=0)
        sense = 1 if rim.loop.forward == face.forward else -1
        for i in np.argsort(-safety, kind="stable"):
            if safety[i] <= 1e-3:
                continue
            z = axes[i]
            x = np.cross(np.eye(3)[np.argmin(np.abs(z))], z)
            x /= np.linalg.norm(x)
            # Central projection keeps great-circle trims straight in one hemisphere.
            # 一つの半球内では中心射影により大円の境界が直線になる。
            chart = _CapChart(surf, np.stack((x, np.cross(z, x), z)), central=safety[i] > 1.15)
            uv, _ = chart.params(xyz)
            if sense * _area2(uv) > 0:
                break
        else:
            raise StepError("STEP: could not chart the oriented spherical trim away from its opposite pole",
                            reason="unsupported_trim")
    if _area2(uv) < 0:
        uv, xyz = uv[::-1], xyz[::-1]
    mesh = _triangulate(chart, uv, xyz, (), tol, limit)
    face.surface = chart
    return (*mesh, False, None)


def _wrapped_pole(surf, axis, direction):
    if axis == 0:
        if surf.kind == "CONICAL_SURFACE":
            return -surf.a / math.tan(surf.b)
        if surf.kind == "SPHERICAL_SURFACE":
            return math.copysign(math.pi / 2, direction)
        if isinstance(surf, _Revolution) and surf.curve.kind == "LINE":
            across = surf.curve.d @ surf.x
            if abs(across) > 64 * np.finfo(float).eps:
                return (surf.o - surf.curve.p) @ surf.x / across
    if isinstance(surf, SplineSurface):
        pole = [value for i, value, _ in surf.collapsed if i == 1 - axis and (value > 0.) == (direction > 0.)]
        if len(pole) == 1:
            return pole[0]
    return None


def _band(surf, face, wrapping, tol, limit, holes=()):
    axis = int(wrapping[0].winds[0] == 0)
    curves, boundary, direction = [], [], []
    for rim in wrapping:
        w = rim.winds[axis]
        if abs(w) != 1 or rim.winds[1 - axis]:
            raise StepError("STEP: periodic loops must wind once and in the same parameter direction",
                            reason="unsupported_trim")
        P = rim.uv if axis == 0 else rim.uv[:, ::-1]
        P = P if w > 0 else P[::-1]
        curves.append(P)
        boundary.append(rim.xyz if w > 0 else rim.xyz[::-1])
        direction.append(w * (1 if rim.loop.forward == face.forward else -1) * (1 if axis == 0 else -1))
    singular_lo = singular_hi = False
    if len(curves) == 1:
        P = curves[0]
        apex = _wrapped_pole(surf, axis, direction[0])
        if apex is None:
            raise StepError("STEP: a single wrapped trim has no boundary pole", reason="unsupported_trim")
        singular_hi = apex > np.mean(P[:, 1])
        singular_lo = not singular_hi
        pole = np.column_stack((P[:, 0], np.full(len(P), apex)))
        low, high = (P, pole) if singular_hi else (pole, P)
        low_xyz, high_xyz = (boundary[0], None) if singular_hi else (None, boundary[0])
        if isinstance(surf, SplineSurface):
            # The chart's collapsed rim keeps its parameters and uses one spatial pole.
            # 退化した縁のパラメータは保持し、三次元座標は同じ極を使う。
            v = next(p for i, value, p in surf.collapsed if i == 1 - axis and value == apex)
            pole_xyz = np.broadcast_to(v, (len(P), 3))
            return (*_cut_band(surf, low, high, boundary[0] if singular_hi else pole_xyz,
                               pole_xyz if singular_hi else boundary[0], axis, tol, limit, holes), False, None)
    elif len(curves) == 2:
        if surf.periodic_v:
            if direction[0] == direction[1]:
                raise StepError("STEP: torus band bounds must run in opposite directions")
            order = (0, 1) if direction[0] > 0 else (1, 0)
        else:
            order = sorted(range(2), key=lambda i: np.mean(curves[i][:, 1]))
        low, high = (curves[i] for i in order)
        low_xyz, high_xyz = (boundary[i] for i in order)
    else:
        raise StepError("STEP: unsupported number of wrapped bounds on %s" % surf.kind, reason="unsupported_trim")
    if holes:
        if singular_lo or singular_hi:
            raise StepError("STEP: a wrapped cap with a hole needs a regular trim chart", reason="unsupported_trim")
        return (*_cut_band(surf, low, high, low_xyz, high_xyz, axis, tol, limit, holes), False, None)
    if isinstance(surf, _BOUNDED_PATCHES):
        return (*_cut_band(surf, low, high, low_xyz, high_xyz, axis, tol, limit), False, None)
    if isinstance(surf, _Revolution) and surf.curve.kind != "LINE":
        return (*_cut_band(surf, low, high, low_xyz, high_xyz, axis, tol, limit), False, None)
    monotone = np.all(np.diff(low[:, 0]) > 0) and np.all(np.diff(high[:, 0]) > 0)
    if not monotone:
        if singular_lo or singular_hi:
            if surf.kind in ("CONICAL_SURFACE", "SPHERICAL_SURFACE"):
                return _cap_mesh(surf, face, wrapping[0], tol, limit)
            raise StepError("STEP: a wrapped revolution cap has a non-monotone boundary", reason="unsupported_trim")
        return (*_cut_band(surf, low, high, low_xyz, high_xyz, axis, tol, limit), False, None)
    phase = high[:-1, 0] - low[0, 0]
    index = int(np.argmin(np.abs(phase - _PERIOD * np.rint(phase / _PERIOD))))
    if index:
        high = np.roll(high[:-1], -index, axis=0)
        high = np.vstack((high, high[0]))
        high[:, 0] = np.unwrap(high[:, 0])
        if surf.periodic_v:
            high[:, 1] = np.unwrap(high[:, 1])
        if high_xyz is not None:
            high_xyz = np.roll(high_xyz[:-1], -index, axis=0)
            high_xyz = np.vstack((high_xyz, high_xyz[0]))
    else:
        high = high.copy()
    high[:, 0] += _PERIOD * round((low[0, 0] - high[0, 0]) / _PERIOD)
    if len(low) != len(high) or not np.allclose(low[:, 0], high[:, 0], rtol=0., atol=2e-9):
        return (*_cut_band(surf, low, high, low_xyz, high_xyz, axis, tol, limit), False, None)
    high[:, 0] = low[:, 0]
    if surf.periodic_v:
        gap = np.mean(high[:, 1]) - np.mean(low[:, 1])
        high[:, 1] -= math.floor(gap / _PERIOD) * _PERIOD
    if np.any(high[:, 1] <= low[:, 1]) or surf.periodic_v and np.any(high[:, 1] - low[:, 1] >= _PERIOD):
        raise StepError("STEP: band rims intersect or enclose a full transverse period")
    rows = 1
    if surf.kind == "SPHERICAL_SURFACE" or surf.periodic_v:
        r = surf.a if surf.kind == "SPHERICAL_SURFACE" else surf.b if axis == 0 else surf.a + surf.b
        rows = _segments(float(np.max(high[:, 1] - low[:, 1])), _angle_step(r, tol / 4),
                         max(1, limit // len(low) - 1))
        if singular_lo or singular_hi:
            rows = max(2, rows)
    caps = None
    if surf.kind == "CYLINDRICAL_SURFACE":
        caps = []
        for rim in (low, high):
            terms = _cylinder_terms(rim[:, 0])
            coefs = np.linalg.lstsq(terms, rim[:, 1], rcond=None)[0]
            if np.max(np.abs(terms @ coefs - rim[:, 1])) > _slop(surf.eval(*rim.T)):
                return (*_cut_band(surf, low, high, low_xyz, high_xyz, axis, tol, limit), False, None)
            caps.append(coefs)
        gap = caps[1] - caps[0]
        if gap[0] <= math.hypot(*gap[1:]):
            raise StepError("STEP: the two cylinder rim planes cross inside the band")
        caps = np.column_stack(caps)
    uv, xyz, tri = _grid(surf, low, high, rows, axis, singular_lo, singular_hi)
    if low_xyz is not None:
        xyz[:len(low)] = low_xyz
    if high_xyz is not None:
        xyz[-len(high):] = high_xyz
    radial = surf.kind in ("CYLINDRICAL_SURFACE", "CONICAL_SURFACE")
    if isinstance(surf, _Revolution) and surf.curve.kind == "LINE" and (singular_lo or singular_hi):
        rim = high if singular_lo else low
        radial = (abs(surf.curve.d @ surf.z) > 64 * np.finfo(float).eps
                  and np.ptp(rim[:, 1]) <= _slop(surf.eval(*rim.T)))
    return uv, xyz, tri, radial, caps


def _rotate_rim(uv, xyz, index):
    return (np.vstack((uv[index:-1], uv[:index + 1] + [_PERIOD, 0.])),
            np.vstack((xyz[index:-1], xyz[:index + 1])))


def _cut_band(surf, low, high, low_xyz, high_xyz, axis, tol, limit, holes=()):
    """Lift two rims into a strip bounded by periodic copies of one cut.
    両縁を持ち上げ、同じ切断線を周期分だけ離した帯に収める。
    """
    high = high.copy()
    if surf.periodic_v:
        gap = np.mean(high[:, 1]) - np.mean(low[:, 1])
        high[:, 1] -= math.floor(gap / _PERIOD) * _PERIOD
        if np.ptp(np.r_[low[:, 1], high[:, 1]]) >= _PERIOD:
            raise StepError("STEP: band trim spans a full transverse period")
    metric = np.asarray(_metric(surf, low if axis == 0 else low[:, ::-1]))[::1 - 2 * axis]
    for i in np.linspace(0, len(low) - 2, min(32, len(low) - 1), dtype=int):
        L, X = _rotate_rim(low, low_xyz, i)
        offsets = high[:-1] - L[0]
        turns = np.rint(offsets[:, 0] / _PERIOD)
        offsets[:, 0] -= turns * _PERIOD
        distance = np.linalg.norm(offsets * metric, axis=1)
        for j in np.argsort(distance, kind="stable")[:8]:
            _spend(len(L) + len(high), "finding a clear periodic cut")
            dx, dy = offsets[j]
            if dy <= 0.:
                continue
            H, Y = _rotate_rim(high, high_xyz, j)
            H[:, 0] -= turns[j] * _PERIOD
            # A shear makes the cut vertical. The entire region fits within one period.
            # せん断変換後、領域全体が一周期分の帯に収まることを確認する。
            side = np.vstack((L[1:-1], H[1:-1])) - L[0]
            across = side[:, 0] - dx / dy * side[:, 1]
            if np.all((across > 1e-12) & (across < _PERIOD - 1e-12)):
                inner = _place_band_holes(surf, L, H, axis, holes) if holes else ()
                if inner is not None:
                    return _mesh_cut(surf, L, H, X, Y, axis, tol, limit, inner)
    raise StepError("STEP: could not place a clear cut between the two periodic trim loops")


def _place_band_holes(surf, low, high, axis, holes):
    envelope = np.vstack((low, high[::-1]))
    lo, hi = envelope.min(axis=0), envelope.max(axis=0)
    centre = (lo + hi) / 2
    inner = []
    for ring in holes:
        uv, xyz = ring.uv[:-1, ::1 - 2 * axis], ring.xyz[:-1]
        turns = np.rint((centre - uv.mean(axis=0)) / _PERIOD)
        transverse = (turns[1], turns[1] - 1, turns[1] + 1) if surf.periodic_v else (0.,)
        for du, dv in ((m, n) for m in (turns[0], turns[0] - 1, turns[0] + 1) for n in transverse):
            shifted = uv + _PERIOD * np.array([du, dv])
            if np.all((shifted >= lo) & (shifted <= hi)) and all(_point_in_poly(q, envelope) for q in shifted):
                lifted = shifted[:, ::1 - 2 * axis]
                inner.append((lifted, xyz) if _area2(lifted) < 0 else (lifted[::-1], xyz[::-1]))
                break
        else:
            return None
    return inner


def _mesh_cut(surf, low, high, low_xyz, high_xyz, axis, tol, limit, holes=()):
    rim_low, rim_high = low, high
    start, stop = low[0], high[0]
    if axis:
        start, stop = start[::-1], stop[::-1]
        low, high = low[:, ::-1], high[:, ::-1]
    # Sample the cut once and share the samples across its two copies. / 切断線の両側で同じ標本を使う。
    budget = max(2, (limit - len(low) - len(high)) // 2 + 2)
    stations = np.array([0., 1.])
    while True:
        cut = start + stations[:, None] * (stop - start)
        xyz = surf.eval(*cut.T)
        mid = (cut[:-1] + cut[1:]) / 2
        error = np.linalg.norm(surf.eval(*mid.T) - (xyz[:-1] + xyz[1:]) / 2, axis=1)
        if isinstance(surf, _BOUNDED_PATCHES):
            error = np.maximum(error, surf.linear_error(np.stack((cut[:-1], cut[1:]), axis=1)))
        more = error > tol / 4
        if not more.any():
            break
        if len(stations) + np.count_nonzero(more) > budget:
            raise StepError("STEP: periodic cut cannot meet the chord tolerance within the point limit")
        stations = np.sort(np.r_[stations, (stations[:-1] + stations[1:])[more] / 2])
    if not holes and len(stations) == 2 and (isinstance(surf, _BOUNDED_PATCHES) or surf.kind in
                                          ("CYLINDRICAL_SURFACE", "CONICAL_SURFACE")):
        strip = _monotone_strip(surf, rim_low, rim_high, low_xyz, high_xyz, tol, limit, axis)
        if strip is not None:
            return strip
    turn = np.array([_PERIOD, 0.]) if axis == 0 else np.array([0., _PERIOD])
    P = np.vstack((low, cut[1:-1] + turn, high[::-1], cut[-2:0:-1]))
    V = np.vstack((low_xyz, xyz[1:-1], high_xyz[::-1], xyz[-2:0:-1]))
    return _triangulate(surf, P if not axis else P[::-1], V if not axis else V[::-1], holes, tol, limit)


def _monotone_strip(surf, low, high, low_xyz, high_xyz, tol, limit, axis=0):
    """Advance around both rims while keeping every shared station. 共有標本を保って両側の縁を順に分割する。"""
    dx, dy = high[0] - low[0]
    left = low[:, 0] - (dx / dy) * (low[:, 1] - low[0, 1])
    right = high[:, 0] - (dx / dy) * (high[:, 1] - low[0, 1])
    if np.any(np.diff(left) <= 0) or np.any(np.diff(right) <= 0):
        return None
    u = np.r_[left, right]
    if np.any(np.interp(u, left, low[:, 1]) >= np.interp(u, right, high[:, 1])):
        return None
    count = len(left)
    _spend(len(u), "joining unequal periodic rims")
    triangles = []
    i, j = 0, 0
    for _ in range(len(u) - 2):
        if j == len(right) - 1 or i + 1 < count and left[i + 1] <= right[j + 1]:
            triangles.append((i, i + 1, count + j))
            i += 1
        else:
            triangles.append((i, count + j + 1, count + j))
            j += 1
    ring = np.r_[np.arange(count), np.arange(len(u) - 1, count - 1, -1)]
    uv, tri = np.vstack((low, high)), np.asarray(triangles)
    if axis:
        uv, tri = uv[:, ::-1], tri[:, ::-1]
    return _refine(surf, uv, np.vstack((low_xyz, high_xyz)), tri, ring, tol / 2, limit)


def _seamed_strip(surf, outer, xyz, tol, limit):
    """Use the authored stations of a rectangular periodic boundary. 周期長方形の境界標本を使う。"""
    axis = int(not surf.periodic_u)
    uv = outer[:, ::1 - 2 * axis]
    lo, hi = uv.min(axis=0), uv.max(axis=0)
    eps = 64 * np.finfo(float).eps * max(1., np.abs(uv).max())
    if abs(hi[0] - lo[0] - _PERIOD) > eps:
        return None
    low, high = uv[:, 1] - lo[1] <= eps, hi[1] - uv[:, 1] <= eps
    if not np.all(low ^ high):
        return None
    cut = low != np.roll(low, 1)
    ends = uv[cut, 0]
    if len(ends) != 2 or not np.all(np.abs(np.sort(ends) - [lo[0], hi[0]]) <= eps):
        return None
    a, b = (np.flatnonzero(mask) for mask in (low, high))
    a, b = a[np.argsort(uv[a, 0])], b[np.argsort(uv[b, 0])]
    return _monotone_strip(surf, uv[a], uv[b], xyz[a], xyz[b], tol, limit, axis)


_TRI_SPLITS = (
    ((0, 1, 2),), ((0, 3, 2), (3, 1, 2)), ((1, 4, 0), (4, 2, 0)),
    ((1, 4, 3), (0, 3, 2), (3, 4, 2)), ((2, 5, 1), (5, 0, 1)),
    ((0, 3, 5), (2, 5, 1), (5, 3, 1)), ((2, 5, 4), (1, 4, 0), (4, 5, 0)),
    ((0, 3, 5), (1, 4, 3), (2, 5, 4), (3, 4, 5)),
)


def _refine(surf, uv, xyz, faces, ring, tol, limit):
    """Split shared interior edges conformingly. 共有する内側の辺を両側で同じ点に分割する。"""
    if surf.kind == "PLANE":
        return uv, xyz, faces
    boundary = np.sort(np.column_stack((ring, np.roll(ring, -1))), axis=1)
    metric = _metric(surf, uv)
    while len(uv) < limit:
        _spend(4 * len(faces), "refining surface triangles")
        _memory(1024 * len(faces) + 96 * len(uv), "refining surface triangles")
        stride = len(uv)
        left, right = faces.ravel(), faces[:, [1, 2, 0]].ravel()
        keys = np.minimum(left, right) * stride + np.maximum(left, right)
        unique, inverse = np.unique(keys, return_inverse=True)
        edges = np.column_stack(np.divmod(unique, stride))
        del keys, unique, left, right
        eid = inverse.reshape(-1, 3)
        fixed = np.isin(edges @ [stride, 1], boundary @ [stride, 1])
        mids = uv[edges].mean(axis=1)
        # A midpoint that rounds to an endpoint cannot improve the mesh.
        # 端点へ丸められる中点では、分割を進めても改善しない。
        fixed |= np.any(np.all(mids[:, None] == uv[edges], axis=2), axis=1)
        midpoint_error = np.linalg.norm(surf.eval(*mids.T) - xyz[edges].mean(axis=1), axis=1)
        mid_uv = uv[faces].mean(axis=1)
        triangles = xyz[faces]
        centre_error = np.linalg.norm(surf.eval(*mid_uv.T) - triangles.mean(axis=1), axis=1)
        if isinstance(surf, _BOUNDED_PATCHES):
            midpoint_error = np.maximum(midpoint_error, surf.linear_error(uv[edges]))
            centre_error = np.maximum(centre_error, surf.linear_error(uv[faces]))
        split = (midpoint_error > tol) & ~fixed
        longest = np.linalg.norm((uv[edges[:, 1]] - uv[edges[:, 0]]) * metric, axis=1)
        longest[fixed] = -1
        too_coarse = (centre_error > tol) & np.any(~fixed[eid], axis=1)
        candidates = eid[too_coarse]
        scores = np.where(fixed, -1., midpoint_error)
        flat = np.max(scores[candidates], axis=1) == 0
        choices = np.where(flat[:, None], longest[candidates], scores[candidates])
        split[candidates[np.arange(len(candidates)), choices.argmax(axis=1)]] = True
        if surf.kind in _CURVED_CHARTS or isinstance(surf, _BOUNDED_PATCHES):
            test = ~np.any(split[eid], axis=1) & np.any(~fixed[eid], axis=1)
            if isinstance(surf, SplineSurface) and surf.collapsed:
                test &= np.all(np.any(triangles != np.roll(triangles, -1, axis=1), axis=2), axis=1)
            tri = triangles[test]
            cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            folded = np.einsum("ij,ij->i", surf.normal(*mid_uv[test].T), cross) <= 0
            bad = eid[test][folded]
            split[bad[np.arange(len(bad)), longest[bad].argmax(axis=1)]] = True
        if isinstance(surf, SplineSurface) and surf.collapsed:
            sides = np.roll(triangles, -1, axis=1) - triangles
            size = np.linalg.norm(sides, axis=2)
            cross = np.cross(sides[:, 0], sides[:, 1])
            narrow = (size.min(axis=1) > 0) & (np.linalg.norm(cross, axis=1) <= _slop(xyz) * size.max(axis=1))
            bad = eid[narrow & np.any(~fixed[eid], axis=1)]
            split[bad[np.arange(len(bad)), longest[bad].argmax(axis=1)]] = True
        selected = np.flatnonzero(split)
        if not len(selected):
            break
        if len(selected) > limit - len(uv):
            selected = selected[np.argsort(-midpoint_error[selected], kind="stable")[:limit - len(uv)]]
        midpoint = np.full(len(edges), -1, dtype=np.int64)
        midpoint[selected] = np.arange(len(uv), len(uv) + len(selected))
        corners = np.column_stack((faces, midpoint[eid]))
        mask = (corners[:, 3:] >= 0) @ [1, 2, 4]
        added_faces = np.count_nonzero(corners[:, 3:] >= 0)
        _memory(1024 * (len(faces) + added_faces) + 96 * (len(uv) + len(selected)), "splitting surface triangles")
        faces = np.vstack([corners[mask == k][:, pattern].reshape(-1, 3) for k, pattern in enumerate(_TRI_SPLITS)])
        uv = np.vstack((uv, mids[selected]))
        xyz = np.vstack((xyz, surf.eval(*mids[selected].T)))
    return uv, xyz, faces


def _polygon(surf, rings, tol, limit):
    labelled = [i for i, ring in enumerate(rings) if ring.loop.outer]
    if len(labelled) > 1:
        raise StepError("STEP: a face has more than one outer loop")
    polys = [(ring.uv[:-1], ring.xyz[:-1]) for ring in rings]
    if surf.kind == "PLANE" and len(rings) == 1 and rings[0].loop.pinch is not None:
        return _split_planar_lobes(surf, *polys[0], rings[0].loop.pinch, tol, limit)
    area = [_area2(poly) for poly, _ in polys]
    largest = max(range(len(polys)), key=lambda i: abs(area[i]))
    oi = labelled[0] if labelled else largest
    if surf.kind == "PLANE" and oi != largest:
        # Some exporters exchange outer and inner flags. Require oriented, strict containment to recover.
        # 外周と内周の指定が逆の場合、向きと厳密な包含が一致するときだけ修復する。
        sign = [a if ring.loop.forward else -a for a, ring in zip(area, rings)]
        envelope = polys[largest][0]
        if all(sign[i] * sign[largest] < 0 and all(_point_in_poly(q, envelope) for q in poly)
               for i, (poly, _) in enumerate(polys) if i != largest):
            oi = largest
    outer, xyz = polys.pop(oi)
    if _area2(outer) < 0:
        outer, xyz = outer[::-1], xyz[::-1]
    outer_xyz = xyz
    holes, contacts, used_contacts = [], [], set()
    outer_index = {tuple(q): i for i, q in enumerate(outer)}
    for hole, xyz in polys:
        shifts_u = (0., _PERIOD, -_PERIOD) if surf.periodic_u else (0.,)
        shifts_v = (0., _PERIOD, -_PERIOD) if surf.periodic_v else (0.,)
        for du, dv in ((du, dv) for du in shifts_u for dv in shifts_v):
            placed = hole + [du, dv]
            touching = [(outer_index[tuple(q)], j) for j, q in enumerate(placed) if tuple(q) in outer_index]
            if len(touching) > 1:
                continue
            contact = touching[0] if touching else None
            if contact is not None and (contact[0] in used_contacts or not np.array_equal(outer_xyz[contact[0]], xyz[contact[1]])):
                continue
            if all((contact is not None and i == contact[1]) or _point_in_poly(q, outer) for i, q in enumerate(placed)):
                break
        else:
            raise StepError("STEP: a face hole lies outside its outer loop")
        clockwise = _area2(placed) < 0
        holes.append((placed, xyz) if clockwise else (placed[::-1], xyz[::-1]))
        if contact is not None:
            used_contacts.add(contact[0])
            contact = contact if clockwise else (contact[0], len(placed) - 1 - contact[1])
        contacts.append(contact)
    return _triangulate(surf, outer, outer_xyz, holes, tol, limit, contacts)


def _split_planar_lobes(surf, uv, xyz, pinch, tol, limit):
    """Resolve two planar rings meeting at one authored vertex. STEP の同じ頂点で接する平面の境界を処理する。"""
    cuts = np.flatnonzero((xyz == pinch).all(axis=1))
    if len(cuts) != 2:
        raise StepError("STEP: a repeated planar trim vertex has ambiguous stations")
    start, end = cuts
    a, b = np.arange(start, end), np.r_[np.arange(end, len(uv)), np.arange(start)]
    P, Q = uv[a], uv[b]
    _check_rings([P, Q], [(0, 0)])
    pa, qa = _area2(P), _area2(Q)
    if pa * qa < 0:
        if abs(pa) < abs(qa):
            a, b, pa = b, a, qa
        if all(_point_in_poly(q, uv[a]) for q in uv[b[1:]]):
            if pa < 0:
                a, b = a[::-1], b[::-1]
            contact = (0, 0) if pa > 0 else (len(a) - 1, len(b) - 1)
            return _triangulate(surf, uv[a], xyz[a], [(uv[b], xyz[b])], tol, limit, [contact])
    if pa * qa <= 0 or any(_point_in_poly(q, P) for q in Q[1:]) or any(_point_in_poly(p, Q) for p in P[1:]):
        raise StepError("STEP: planar trim lobes overlap or have inconsistent winding")
    if pa < 0:
        a, b = a[::-1], b[::-1]
    x, X, f = _triangulate(surf, uv[a], xyz[a], (), tol, limit)
    y, Y, g = _triangulate(surf, uv[b], xyz[b], (), tol, limit)
    return np.vstack((x, y)), np.vstack((X, Y)), np.vstack((f, g + len(x)))


def _triangulate(surf, outer, xyz, holes, tol, limit, contacts=()):
    boundaries = [hole for hole, _ in holes]
    _memory(640 * (len(outer) + sum(map(len, boundaries))), "assembling a face polygon")
    _check_rings([outer, *boundaries], contacts)
    if isinstance(surf, _BOUNDED_PATCHES) and (surf.periodic_u or surf.periodic_v) and not holes:
        strip = _seamed_strip(surf, outer, xyz, tol, limit)
        if strip is not None:
            return strip
    if any(_point_in_poly(h[0], k) or _point_in_poly(k[0], h)
           for i, h in enumerate(boundaries) for k in boundaries[i + 1:]):
        raise StepError("STEP: one trim hole encloses another hole")
    uv, ring = _bridge_holes(outer, boundaries, contacts) if holes else (outer, np.arange(len(outer)))
    vertices = np.vstack([xyz, *(p for _, p in holes)])
    curved = (surf, vertices) if surf.kind in _CURVED_CHARTS else None
    # A star-shaped stereographic rim can use its chart centre as a mesh station.
    # 星形の平射図法の境界では座標系の中心をメッシュの頂点にできる。
    centre = np.zeros(2)
    if (isinstance(surf, _CapChart) and surf.basis is not None and not surf.central and not holes
            and np.all(_orient(uv, np.roll(uv, -1, axis=0), centre) > 0)):
        triangles = np.column_stack((ring, np.roll(ring, -1), np.full(len(ring), len(uv))))
        uv = np.vstack((uv, centre))
        vertices = np.vstack((vertices, surf.eval(*centre)))
    else:
        triangles = _ear_clip(uv, ring, _metric(surf, uv), curved)
    return _refine(surf, uv, vertices, triangles, ring, tol / 2, limit)


_FACET_SAMPLES = np.array([[i / 4, j / 4, (4 - i - j) / 4] for i in range(5) for j in range(5 - i)]
                          + [[1 / 3, 1 / 3, 1 / 3]])


def _cylinder_terms(u):
    return np.stack((np.ones_like(u), np.cos(u), np.sin(u)), axis=-1)


def _face_chord_error(surf, uv, triangles, radial, caps):
    """Measure paired analytic and mesh probes. 解析曲面とメッシュの対応点で誤差を測る。"""
    error = 0.
    if surf.kind == "PLANE":
        return error
    for start in range(0, len(triangles), 1024):
        tri = triangles[start:start + 1024]
        _spend(len(tri) * len(_FACET_SAMPLES), "checking patch deviation")
        param = uv[start:start + 1024]
        probes = np.einsum("bi,tij->tbj", _FACET_SAMPLES, tri)
        if radial:
            puv, _ = surf.params(probes)
            if isinstance(surf, _Revolution):
                # Preserve height along the axis at a conical pole.
                # 円錐の極では軸方向の高さを保って射影する。
                puv[..., 1] = ((probes - surf.curve.p) @ surf.z) / (surf.curve.d @ surf.z)
            if caps is not None:
                # Preserve height fraction between the two trims while moving the chord
                # point to the corresponding polar angle on the cylinder.
                # 円柱の同じ偏角へ移す際、上下のトリム間での高さの比率を保つ。
                u = param[..., 0]
                left, right = u.min(axis=1), u.max(axis=1)
                across = (u == right[:, None]) @ _FACET_SAMPLES.T
                start_z, end_z = _cylinder_terms(left) @ caps, _cylinder_terms(right) @ caps
                chord_z = start_z[:, None] + across[..., None] * (end_z - start_z)[:, None]
                fraction = np.clip((puv[..., 1] - chord_z[..., 0]) / (chord_z[..., 1] - chord_z[..., 0]), 0., 1.)
                rim_z = _cylinder_terms(puv[..., 0]) @ caps
                puv[..., 1] = rim_z[..., 0] + fraction * (rim_z[..., 1] - rim_z[..., 0])
        else:
            puv = np.einsum("bi,tij->tbj", _FACET_SAMPLES, param)
        exact = surf.eval(puv[..., 0], puv[..., 1])
        deviation = float(np.linalg.norm(exact - probes, axis=2).max())
        if not math.isfinite(deviation):
            return math.inf
        error = max(error, deviation)
    return error


def _face_mesh(face, points, chart, tol, limit, allowance):
    surf = face.surface
    rings = [_sample_face_loop(surf, loop, points, chart, allowance) for loop in face.loops]
    wires = [ring for ring in rings if ring.loop.edges]
    wraps = [ring for ring in wires if any(ring.winds)]
    isolated = [ring for ring in rings if ring.loop.vertex is not None]
    vertices = [ring.uv[0] for ring in isolated]
    radial, caps = False, None
    if wraps:
        holes = [ring for ring in wires if not any(ring.winds)]
        if vertices:
            rim = wraps[0]
            axis = int(rim.winds[0] == 0)
            direction = rim.winds[axis] * (1 if rim.loop.forward == face.forward else -1) * (1 - 2 * axis)
            position = _wrapped_pole(surf, axis, direction)
            if position is None or len(isolated) != 1 or len(wraps) != 1:
                raise StepError("STEP: unexpected isolated vertex bound on a periodic band")
            vertex = isolated[0]
            pole_uv = [0., position] if axis == 0 else [position, 0.]
            pole_xyz = surf.eval(*(np.array([p]) for p in pole_uv))
            vertex.gap = max(vertex.gap, _gap(vertex.xyz, pole_xyz, allowance,
                                             "isolated trim vertex does not lie at the band pole"))
        uv, xyz, tri, radial, caps = _band(surf, face, wraps, tol, limit, holes)
        if isolated:
            at_pole = np.linalg.norm(xyz - pole_xyz, axis=1) <= _slop(xyz) + isolated[0].gap
            if not at_pole.any():
                raise StepError("STEP: the periodic trim mesh does not reach its declared pole")
            xyz[at_pole] = isolated[0].xyz[0]
        surf = face.surface
    elif not wires:
        sphere = surf.kind == "SPHERICAL_SURFACE"
        if sphere:
            distinct_poles = {round(v[1], 10) for v in vertices}
            valid = (len(distinct_poles) == len(vertices) and 1 <= len(vertices) <= 2
                     and all(abs(abs(v[1]) - math.pi / 2) < 1e-10 for v in vertices))
        else:
            valid = surf.kind == "TOROIDAL_SURFACE" and len(vertices) == 1
        if not valid:
            raise StepError("STEP: vertex-only bounds must identify a sphere pole or a whole ring torus")
        uv, xyz, tri = _whole_surface(surf, tol, limit)
        radial = sphere
    elif vertices:
        raise StepError("STEP: isolated vertex bound on a trimmed face")
    elif (len(wires) == 1 and surf.kind in ("CONICAL_SURFACE", "SPHERICAL_SURFACE")
          and surf.params(wires[0].xyz)[1].any()):
        uv, xyz, tri, radial, caps = _cap_mesh(surf, face, wires[0], tol, limit)
        surf = face.surface
    else:
        P = wires[0].uv
        uses = Counter(e for e, _ in wires[0].loop.edges)
        if (surf.kind == "TOROIDAL_SURFACE" and len(wires) == 1 and all(n == 2 for n in uses.values())
                and np.allclose(np.ptp(P, axis=0), _PERIOD)
                and np.all(np.min(np.abs(np.diff(P, axis=0)), axis=1) < 1e-9)
                and math.isclose(abs(_area2(P)) / 2, _PERIOD ** 2)):
            uv, xyz, tri = _whole_surface(surf, tol, limit)
        else:
            uv, xyz, tri = _polygon(surf, wires, tol, limit)
    if isinstance(surf, SplineSurface) and surf.collapsed:
        # The two parameter endpoints of a collapsed side become one 3D vertex.
        # 退化した境界の両端は三次元では同じ頂点になる。
        start, end = tri, np.roll(tri, -1, axis=1)
        coincident = (xyz[start] == xyz[end]).all(axis=2)
        for axis, value, _ in surf.collapsed:
            on_side = (uv[start, axis] == value) & (uv[end, axis] == value)
            keep = ~(coincident & on_side).any(axis=1)
            tri, start, end, coincident = tri[keep], start[keep], end[keep], coincident[keep]
    if not len(tri):
        raise StepError("STEP: no triangles for a face")
    _memory(96 * len(tri), "recording face triangle parameters")
    if len(xyz) > limit:
        error = _face_chord_error(surf, uv[tri], xyz[tri], radial, caps)
        raise StepError("STEP: face exceeds max_points_per_face %d (sampled patch deviation %.9g mm)" % (limit, error),
                        reason="tolerance")
    if not face.forward:
        tri = tri[:, ::-1]
    return xyz, tri, uv[tri], radial, caps, max(ring.gap for ring in rings)


# ---------------------------------------------------------------- Mesh validation / メッシュの検査
def _join_meshes(parts):
    _memory(2 * sum(v.nbytes + f.nbytes for v, f in parts), "joining mesh arrays")
    vertices, faces = [], []
    offset = 0
    for v, f in parts:
        vertices.append(v)
        faces.append(f + offset)
        offset += len(v)
    return np.vstack(vertices), np.vstack(faces)


def _weld(vertices, faces):
    """Weld only within one shell. 一つのシェル内でだけ頂点を結合する。"""
    _spend(len(vertices) + len(faces), "joining shell vertices")
    _memory(144 * len(vertices) + 96 * len(faces), "joining shell vertices")
    if not np.isfinite(vertices).all():
        raise StepError("STEP: a mesh has non-finite coordinates")
    vertices, inv = np.unique(vertices, axis=0, return_inverse=True)
    faces = inv.reshape(-1)[faces]
    tree = cKDTree(vertices)
    eps = _slop(vertices)
    # Count near pairs before allocating them. / 近接する組は配列を確保する前に数える。
    count = (tree.count_neighbors(tree, eps) - len(vertices)) // 2
    _spend(count, "checking vertices for welding")
    _memory(144 * len(vertices) + 96 * len(faces) + 80 * count, "welding nearby vertices")
    pairs = tree.query_pairs(eps, output_type="ndarray")
    if len(pairs):
        _, group = _components(pairs, len(vertices))
        _, first, inv = np.unique(group, return_index=True, return_inverse=True)
        joined = vertices[first]
        for start in range(0, len(vertices), _ARRAY_BLOCK):
            sl = slice(start, start + _ARRAY_BLOCK)
            if np.any(np.linalg.norm(vertices[sl] - joined[inv[sl]], axis=1) > eps):
                raise StepError("STEP: a chain of nearby vertices would move a boundary too far", reason="topology")
        vertices, faces = joined, inv.reshape(-1)[faces]
    used, index = np.unique(faces, return_inverse=True)
    return vertices[used], index.reshape(faces.shape)


def _welded_triangles(faces, owners, vertex_count):
    """A collapsed facet must still be covered by an edge of its own face.
    縮退した三角形は、同じ面の残った辺で覆われていることを確認する。
    """
    ordered = np.sort(faces, axis=1)
    keep = (ordered[:, 0] != ordered[:, 1]) & (ordered[:, 1] != ordered[:, 2])
    if keep.all():
        return keep
    collapsed = ordered[~keep]
    invalid = owners[~keep]
    if np.any(collapsed[:, 0] == collapsed[:, 2]):
        raise StepError("STEP: shell vertex welding collapsed a triangle to a point", reason="topology")
    for f in np.unique(invalid):
        tri = faces[keep & (owners == f)]
        side = np.sort(tri[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
        keys = np.unique(side @ [vertex_count, 1])
        wanted = collapsed[invalid == f][:, [0, 2]] @ [vertex_count, 1]
        if not np.isin(wanted, keys).all():
            raise StepError("STEP: welding would erase a boundary of face #%d" % f, reason="topology")
    return keep


def _components(links, size):
    return connected_components(coo_matrix((np.ones(len(links), dtype=bool), links.T), shape=(size, size)),
                                directed=False)


def _check_shell_edges(vertices, faces, owners, partial):
    _spend(3 * len(faces), "checking the shell's triangle edges")
    _memory(488 * len(faces) + 32 * len(vertices), "checking the shell's triangle edges")
    eps = _slop(vertices)
    degenerate = set()
    for start in range(0, len(faces), _ARRAY_BLOCK):
        sl = slice(start, start + _ARRAY_BLOCK)
        tri = vertices[faces[sl]]
        sides = np.roll(tri, -1, axis=1) - tri
        area2 = np.linalg.norm(np.cross(sides[:, 0], sides[:, 1]), axis=1)
        bad = ~np.isfinite(area2) | (area2 <= eps * np.linalg.norm(sides, axis=2).max(axis=1))
        degenerate.update(owners[sl][bad])
    if degenerate:
        raise StepError("STEP: degenerate or non-finite triangles on face(s) " + _id_list(degenerate),
                        reason="topology")
    directed = faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    keys = directed.min(axis=1) * len(vertices) + directed.max(axis=1)
    _, inv, counts = np.unique(keys, return_inverse=True, return_counts=True)
    balance = np.bincount(inv, weights=np.where(directed[:, 0] < directed[:, 1], 1., -1.))
    winding = (counts == 2) & (balance != 0)
    wrong = (counts > 2) | winding | ((counts < 2) & (not partial))
    if wrong.any():
        ids = set(owners[np.flatnonzero(wrong[inv]) // 3])
        raise StepError("STEP: %d edges with invalid incidence and %d inconsistently wound edges on face(s) %s"
                        % (np.count_nonzero(counts != 2), winding.sum(), _id_list(ids)), reason="topology")
    if not partial:
        uses = np.argsort(keys).reshape(-1, 2)
        if _components(uses // 3, len(faces))[0] != 1:
            raise StepError("STEP: a CLOSED_SHELL must have one edge-connected boundary", reason="topology")
        following = uses // 3 * 3 + (uses + 1) % 3
        links = np.vstack((np.column_stack((uses[:, 0], following[:, 1])),
                           np.column_stack((uses[:, 1], following[:, 0]))))
        if _components(links, 3 * len(faces))[0] != len(vertices):
            raise StepError("STEP: a vertex has more than one triangle fan", reason="topology")
    return int(np.count_nonzero(counts != 2))


def _box_pairs(triangles, eps, block=65536):
    """Yield overlapping AABB pairs in bounded blocks. AABB が重なる組を一定量ずつ列挙する。"""
    low, high = triangles.min(axis=1), triangles.max(axis=1)
    if len(triangles) < 4096:
        yield from _aabb_pairs(low, high, eps, block)
    else:
        yield from _tree_box_pairs(low, high, eps, block)


def _tree_box_pairs(low, high, eps, block):
    """Prune groups of triangles along all three axes. 三軸で離れた三角形群を探索から除く。"""
    width = 16
    centres = low + (high - low) / 2
    lower, upper, children, sizes, leaves = [], [], [], [], []

    def build(ids):
        _spend(len(ids), "partitioning triangle bounds")
        node = len(sizes)
        sizes.append(len(ids))
        children.append((-1, -1))
        leaves.append(None)
        lower.append(low[ids].min(axis=0))
        upper.append(high[ids].max(axis=0))
        if len(ids) <= width:
            leaves[node] = np.pad(ids, (0, width - len(ids)), constant_values=-1)
        else:
            axis = int(np.argmax(np.ptp(centres[ids], axis=0)))
            mid = len(ids) // 2
            order = ids[np.argpartition(centres[ids, axis], mid)]
            children[node] = build(order[:mid]), build(order[mid:])
        return node

    build(np.arange(len(low)))
    lower, upper, children, sizes = map(np.asarray, (lower, upper, children, sizes))
    leaf_index = np.array([leaf if leaf is not None else np.full(width, -1) for leaf in leaves])
    batch = max(1, block // width**2)
    pending = [(np.zeros(1, dtype=int), np.zeros(1, dtype=int))]
    while pending:
        i, j = pending.pop()
        _spend(len(i), "checking triangle bounds groups")
        meet = np.all((lower[i] <= upper[j] + eps) & (lower[j] <= upper[i] + eps), axis=1)
        i, j = i[meet], j[meet]
        il, jl = sizes[i] <= width, sizes[j] <= width
        ready = il & jl
        left, right = leaf_index[i[ready], :, None], leaf_index[j[ready], None, :]
        valid = (left >= 0) & (right >= 0) & ((i[ready] != j[ready])[:, None, None] | (left < right))
        _spend(valid.sum(), "checking overlapping triangle bounds")
        a = np.broadcast_to(left, valid.shape)[valid]
        b = np.broadcast_to(right, valid.shape)[valid]
        overlap = np.all((low[a] <= high[b] + eps) & (low[b] <= high[a] + eps), axis=1)
        if overlap.any():
            yield a[overlap], b[overlap]
        same = (i == j) & ~ready
        left, right = children[i[same]].T
        split_i = ~ready & ~same & ~il & (jl | (sizes[i] >= sizes[j]))
        split_j = ~ready & ~same & ~split_i
        next_i = np.r_[left, left, right, children[i[split_i]].ravel(), np.repeat(i[split_j], 2)]
        next_j = np.r_[left, right, right, np.repeat(j[split_i], 2), children[j[split_j]].ravel()]
        pending.extend((next_i[k:k + batch], next_j[k:k + batch]) for k in range(0, len(next_i), batch))


def _aabb_pairs(low, high, eps, block=65536):
    if len(low) < 2:
        return
    _spend(len(low) * low.shape[1], "sorting bounds for overlap checks")
    first = np.arange(1, len(low) + 1)
    # Use the axis with the fewest interval candidates. / 区間の候補組が最も少ない軸を使う。
    best = math.inf
    for axis in range(low.shape[1]):
        indices = np.argsort(low[:, axis], kind="stable")
        stops = np.searchsorted(low[indices, axis], high[indices, axis] + eps, side="right")
        counts = stops - first
        if (total := counts.sum()) < best:
            best, order, offsets = total, indices, np.r_[0, np.cumsum(counts)]
    low, high = low[order], high[order]
    for start in range(0, offsets[-1], block):
        stop = min(start + block, offsets[-1])
        _spend(stop - start, "checking overlapping bounds")
        pair = np.arange(start, stop)
        i = np.searchsorted(offsets, pair, side="right") - 1
        j = first[i] + pair - offsets[i]
        meet = np.all((low[i] <= high[j] + eps) & (low[j] <= high[i] + eps), axis=1)
        if meet.any():
            yield order[i[meet]], order[j[meet]]


def _coplanar_hits(a, b, normal, eps, touching):
    """Apply the in-plane separating axes of both triangles. 両三角形の面内分離軸を検査する。"""
    side = np.concatenate((np.roll(a, -1, axis=1) - a, np.roll(b, -1, axis=1) - b), axis=1)
    axes = np.cross(normal[:, None], side)
    axes /= np.linalg.norm(axes, axis=2)[..., None]
    pa = np.einsum("nai,nvi->nav", axes, a - a[:, :1])
    pb = np.einsum("nai,nvi->nav", axes, b - a[:, :1])
    gap = np.minimum(pa.max(axis=2), pb.max(axis=2)) - np.maximum(pa.min(axis=2), pb.min(axis=2))
    return np.all(gap > np.where(touching, -eps, eps)[:, None], axis=1)


def _pierces(a, b, normal, signed, shared, eps):
    """Test triangle edges against the other plane and its triangle. 辺と相手三角形の交差を調べる。"""
    denom = signed - np.roll(signed, -1, axis=1)
    t = np.divide(signed, denom, out=np.full_like(signed, np.inf), where=np.abs(denom) > eps)
    ends = (t >= -1e-9) & (t <= 1. + 1e-9)
    if not ends.any():
        return np.zeros(len(a), dtype=bool)
    ab = np.roll(a, -1, axis=1) - a
    q = a + np.where(ends, np.clip(t, 0., 1.), 0.)[..., None] * ab
    side = np.cross(normal[:, None], np.roll(b, -1, axis=1) - b)
    side /= np.linalg.norm(side, axis=2)[..., None]
    within = np.all(np.einsum("nqei,nei->nqe", q[:, :, None] - b[:, None], side) >= -eps, axis=2)
    at_shared = np.linalg.norm(q[:, :, None] - a[:, None], axis=3) <= 4 * eps
    return np.any(ends & within & ~np.any(at_shared & shared[:, None], axis=2), axis=1)


def _exact_triangle_contact(a, b, shared):
    """Resolve a suspect intersection on the exact binary vertex coordinates.
    交差の疑いを、頂点の二進浮動小数点の値そのものから判定する。
    """
    coords = [float(x).as_integer_ratio() for x in np.r_[a.ravel(), b.ravel()]]
    # The denominators are powers of two, so one integer scale preserves all signs.
    # 分母は二の累乗なので、一つの整数尺度で符号を正確に保てる。
    scale = max(d for _, d in coords)
    values = [n * (scale // d) for n, d in coords]
    points = list(zip(values[::3], values[1::3], values[2::3]))
    a, b = points[:3], points[3:]
    allowed = [a[k] for k in np.flatnonzero(shared)]

    def sub(p, q):
        return tuple(x - y for x, y in zip(p, q))

    def dot(p, q):
        return sum(x * y for x, y in zip(p, q))

    def cross(p, q):
        return tuple(p[i - 2] * q[i - 1] - p[i - 1] * q[i - 2] for i in range(3))

    def sides(p):
        return [sub(p[i], p[i - 1]) for i in range(3)]

    ea, eb = sides(a), sides(b)
    na, nb = cross(ea[1], ea[2]), cross(eb[1], eb[2])
    da, db = ([dot(sub(v, p0), n) for v in p] for p, p0, n in ((a, b[0], nb), (b, a[0], na)))
    if min(da) > 0 or max(da) < 0 or min(db) > 0 or max(db) < 0:
        return False
    line = cross(na, nb)
    if not any(line):
        contact = None
        for edge in (*ea, *eb):
            axis = cross(na, edge)
            pa, pb = ([dot(v, axis) for v in p] for p in (a, b))
            lo, hi = max(min(pa), min(pb)), min(max(pa), max(pb))
            if lo > hi:
                return False
            if lo == hi:
                ta, tb = ([dot(v, edge) for v, s in zip(p, proj) if s == lo]
                          for p, proj in ((a, pa), (b, pb)))
                contact = (max(min(ta), min(tb)), min(max(ta), max(tb)), [dot(v, edge) for v in allowed])
        if contact is None:
            return True
        lo, hi, span = contact
    else:
        axis = max(range(3), key=lambda i: abs(line[i]))

        def section(p, d):
            stations = [v[axis] for v, s in zip(p, d) if s == 0]
            for i in range(3):
                j = i - 1
                if d[i] * d[j] < 0:
                    stations.append(Fraction(d[j] * p[i][axis] - d[i] * p[j][axis], d[j] - d[i]))
            return min(stations), max(stations)

        a0, a1 = section(a, da)
        b0, b1 = section(b, db)
        lo, hi, span = max(a0, b0), min(a1, b1), [v[axis] for v in allowed]
    return lo <= hi and (not span or lo < min(span) or hi > max(span))


def _check_crossings(vertices, faces, owners):
    _memory(320 * len(faces) + 1024 * min(_ARRAY_BLOCK, len(faces)**2), "checking shell triangle crossings")
    triangles = vertices[faces]
    normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    eps = _slop(vertices)
    for i, j in _box_pairs(triangles, eps, _ARRAY_BLOCK):
        _spend(3 * len(i), "checking triangle crossings")
        a, b, na, nb = triangles[i], triangles[j], normals[i], normals[j]
        da = np.einsum("nvi,ni->nv", a - b[:, :1], nb)
        db = np.einsum("nvi,ni->nv", b - a[:, :1], na)
        shared = faces[i, :, None] == faces[j, None, :]
        on_a, on_b = shared.any(axis=2), shared.any(axis=1)
        # Shared indices lie on both planes exactly, including at grazing angles.
        # 同じ頂点は、交差角が浅い場合も双方の面上に正確にある。
        da[on_a] = 0.
        db[on_b] = 0.
        touching = (da.min(axis=1) <= eps) & (da.max(axis=1) >= -eps)
        touching &= (db.min(axis=1) <= eps) & (db.max(axis=1) >= -eps)
        coplanar = (np.abs(da).max(axis=1) <= eps) & (np.abs(db).max(axis=1) <= eps)
        shared_count = on_a.sum(axis=1)
        plane = np.flatnonzero(touching & coplanar)
        cross = np.flatnonzero(touching & ~coplanar & (shared_count < 2))
        hit = np.zeros(len(i), dtype=bool)
        hit[plane] = _coplanar_hits(a[plane], b[plane], na[plane], eps, shared_count[plane] == 0)
        hit[cross] = (_pierces(a[cross], b[cross], nb[cross], da[cross], on_a[cross], eps)
                      | _pierces(b[cross], a[cross], na[cross], db[cross], on_b[cross], eps))
        for k in np.flatnonzero(hit):
            _spend(1, "resolving a close triangle contact")
            if _exact_triangle_contact(a[k], b[k], on_a[k]):
                raise _MeshInterference("STEP: crossing or overlap between faces #%d and #%d (triangles %d and %d)"
                                        % (owners[i[k]], owners[j[k]], i[k], j[k]), reason="topology")


def _inside(point, mesh):
    """Classify a point away from the boundary by solid angle. 境界から離れた点を立体角で内外判定する。"""
    V, F = mesh
    _spend(len(F), "checking cavity containment")
    a, b, c = (V[F] - point).transpose(1, 0, 2)
    lengths = np.linalg.norm(np.stack((a, b, c)), axis=-1)
    x, y, z = lengths
    dot = np.einsum
    denom = x * y * z + dot("ij,ij->i", a, b) * z + dot("ij,ij->i", b, c) * x + dot("ij,ij->i", c, a) * y
    numer = dot("ij,ij->i", a, np.cross(b, c))
    return abs(np.arctan2(numer, denom).sum()) > math.pi


# ---------------------------------------------------------------- Solid inventory and public API / ソリッドの照合と公開 API
def _inventory(model, representations):
    solids, surfaces, maps, placements = {}, [], set(), defaultdict(set)
    for ref, e in model.ent.items():
        parts = dict(e) if isinstance(e, list) else {e[0]: e[1]}
        names = set(parts)
        for name in names.intersection(ASSEMBLY_TYPES):
            placements[name].add(ref)
        if "MAPPED_ITEM" in names:
            maps.add(ref)
        for name in sorted(names.intersection(_SURFACE_MODELS)):
            label = parts["REPRESENTATION_ITEM"][0] if "REPRESENTATION_ITEM" in parts else parts[name][0]
            surfaces.append({"id": ref, "type": name, "name": str(label)})
        extra = sorted(name for name in names if name.endswith("_SOLID") and name not in SOLID_TYPES)
        types = names.intersection(SOLID_TYPES)
        if extra:
            solids[ref] = "+".join(extra)
        elif types:
            # Prefer the most specific supported or unsupported subtype. / 最も具体的な型を優先する。
            solids[ref] = next(name for name in reversed(SOLID_TYPES) if name in types)
    # Directly represented shells or faces have their own surface occurrence / 表現から直接参照されるシェルや面も独立した曲面。
    seen = {s["id"] for s in surfaces}
    for _, _, items, _, drafting in representations:
        if drafting:
            continue
        for item in items:
            if not isinstance(item, Ref) or item in seen:
                continue
            record = model.ent.get(item)
            if isinstance(record, tuple) and record[0] in _SURFACE_ITEMS:
                kind, args = record
                if args and isinstance(args[0], str):
                    surfaces.append({"id": item, "type": kind, "name": args[0]})
                    seen.add(item)
    return solids, surfaces, maps, placements


def _mapping_frame(model, ref):
    kind, args = model.get(ref)
    if kind == "AXIS2_PLACEMENT_3D":
        point, *axes = _placement(model, ref)
        return point, np.stack(axes)
    if kind != "CARTESIAN_TRANSFORMATION_OPERATOR_3D":
        raise StepError("STEP: a mapped part uses an unsupported placement frame (entity #%d)" % ref, reason="placement")
    _, x, y, origin, scale, z = args
    axes = np.stack([axis if ref is None else _direction(model, ref) for axis, ref in zip(np.eye(3), (x, y, z))])
    if (scale is not None and scale != 1
            or not np.allclose(axes @ axes.T, np.eye(3), rtol=0., atol=1e-12) or np.linalg.det(axes) <= 0):
        raise StepError("STEP: mapped placement must be a rigid rotation and translation (entity #%d)" % ref,
                        reason="placement")
    return _point(model, origin), axes


def _mapped_placement(model, solids, maps, representations, mm, rad):
    """Resolve one geometric mapping. 単一の幾何配置を解決する。"""
    shapes = {rep: (items, ctx) for rep, _, items, ctx, drafting in representations if not drafting}
    uses = [(rep, item) for rep, (items, _) in shapes.items() for item in items if isinstance(item, Ref)
            and item in maps]
    if not uses:
        return None
    if len(uses) != 1 or len(solids) != 1:
        raise StepError("STEP: reader does not apply placements for multiple mapped parts (entities %s)"
                        % _id_list({item for _, item in uses}), reason="assembly")
    destination, item = uses[0]
    _, (_, mapping, target) = model.get(item, "MAPPED_ITEM")
    _, (origin, source) = model.get(mapping, "REPRESENTATION_MAP")
    solid = next(iter(solids))
    direct = [rep for rep, (items, _) in shapes.items() if solid in items]
    if direct != [source] or any(ref in maps for ref in shapes[source][0]):
        raise StepError("STEP: a mapped part must refer to its own single solid representation (entity #%d)" % item,
                        reason="placement")
    # A separate product root can also instantiate the source. / 別の製品ルートからも配置される場合は拒否する。
    for record in model.ent.values():
        if isinstance(record, tuple) and record[0] in ("SHAPE_DEFINITION_REPRESENTATION",
                                                        "SHAPE_REPRESENTATION_RELATIONSHIP") and source in record[1]:
            raise StepError("STEP: the mapped source can also appear as a separate part (entity #%d)" % item,
                            reason="assembly")
    if _context_units(model, shapes[destination][1], solids) != ({mm}, {rad}):
        raise StepError("STEP: a mapped part uses different units in its two representations (entity #%d)" % item,
                        reason="placement")
    point, *source_axes = _placement(model, origin)
    axes = np.stack(source_axes)
    target_point, target_axes = _mapping_frame(model, target)
    rotation = axes.T @ target_axes
    translation = mm * (target_point - point @ rotation)
    if not np.isfinite(translation).all():
        raise StepError("STEP: the mapped part has a non-finite translation (entity #%d)" % item, reason="placement")
    return rotation, translation


@dataclass
class _Part:
    name: str
    path: tuple[int, ...]
    solids: list[int]
    rotation: np.ndarray
    translation: np.ndarray
    units: tuple[float, float]
    items: list[int]


def _rigid_transform(source, source_mm, target, target_mm):
    point, *axes = source
    origin, *target_axes = target
    rotation = np.stack(axes).T @ np.stack(target_axes)
    translation = target_mm * origin - (source_mm * point) @ rotation
    if not np.isfinite(translation).all():
        raise StepError("STEP: a part has a non-finite placement translation", reason="placement")
    return rotation, translation


def _product_representations(model, shapes):
    products, related = {}, defaultdict(list)
    for ref in model.ent:
        parts = model.parts(ref)
        definition = parts.get("SHAPE_DEFINITION_REPRESENTATION")
        if definition and definition[1] in shapes:
            _, args = model.get(definition[0], "PRODUCT_DEFINITION_SHAPE")
            product = args[2]
            if product in products:
                raise StepError("STEP: multiple shape definitions for product #%d" % product, reason="assembly")
            products[product] = definition[1]
        if "SHAPE_REPRESENTATION_RELATIONSHIP" in parts and "REPRESENTATION_RELATIONSHIP_WITH_TRANSFORMATION" not in parts:
            args = parts["SHAPE_REPRESENTATION_RELATIONSHIP"] or parts["REPRESENTATION_RELATIONSHIP"]
            a, b = args[2:]
            if a in shapes and b in shapes:
                related[a].append(b)
                related[b].append(a)
    # An untransformed B-rep representation can supply the items of a product shape.
    # 変換のない B-rep 表現から製品形状の幾何を取得できる。
    owners, siblings = {}, defaultdict(list)
    for product, rep in products.items():
        pending = [rep]
        while pending:
            other = pending.pop()
            if other in owners:
                if owners[other] != product:
                    raise StepError("STEP: shape #%d belongs to two assembly products" % other, reason="assembly")
                continue
            owners[other] = product
            siblings[product].append(other)
            pending.extend(related[other])
    return products, owners, siblings


def _product_name(model, definition):
    _, args = model.get(definition, "PRODUCT_DEFINITION")
    formed = model.parts(args[2])
    formation = (formed.get("PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE")
                 or formed["PRODUCT_DEFINITION_FORMATION"])
    _, product = model.get(formation[2], "PRODUCT")
    return str(product[1]).strip() or str(product[0]).strip() or "Product #%d" % definition


def _construction_inventory(text):
    """Count solid occurrences and identify standalone surfaces / ソリッドの配置数と独立曲面を調べる。"""
    token = _WORK.set(_Work(MAX_WORK))
    try:
        model = _Model(parse_step_text(text))
        representations = list(_representations(model))
        solids, surfaces, maps, placements = _inventory(model, representations)
        count = None
        if solids and not maps:
            if any(placements.values()):
                try:
                    count = sum(len(part.solids) for part in _assembly_parts(model, solids, representations, placements, maps))
                except (ValueError, KeyError, IndexError, TypeError, OverflowError):
                    pass  # The native reader can handle assemblies this parser cannot / 未対応の配置数は不明。
            else:
                count = len(solids)
        elif not solids and surfaces and not maps:
            count = 0
        if not surfaces:
            return bool(solids), [], count
        shapes = {rep: (items, ctx) for rep, _, items, ctx, drawing in representations if not drawing}
        groups = []
        for rep, (items, _) in shapes.items():
            kind, args = model.get(rep)
            if kind == "MANIFOLD_SURFACE_SHAPE_REPRESENTATION":
                groups.append((str(args[0]).strip(), set(items)))
        _, _, siblings = _product_representations(model, shapes)
        for product, reps in siblings.items():
            groups.append((_product_name(model, product), {item for rep in reps for item in shapes[rep][0]}))
        solid_names = {str(args[0]).strip() for sid, kind in solids.items()
                       if (args := (model.parts(sid).get("REPRESENTATION_ITEM") or model.parts(sid).get(kind)))}
        solid_names.update(name for name, members in groups if members.intersection(solids) or members.intersection(maps))
        for surface in surfaces:
            aliases = {surface["name"].strip()}
            aliases.update(name for name, members in groups if surface["id"] in members)
            surface["aliases"] = aliases - solid_names - {""}
            if not surface["name"].strip():
                surface["name"] = f"{surface['type']} #{surface['id']}"
        return bool(solids), surfaces, count
    finally:
        _WORK.reset(token)


def _assembly_parts(model, solids, representations, placements, maps):
    contexts, transforms, relations, occurrences = (placements[kind] for kind in ASSEMBLY_TYPES)
    if not contexts or not occurrences:
        raise StepError("STEP: reader does not apply placements without a complete product occurrence graph",
                        reason="assembly")
    shapes = {rep: (items, ctx) for rep, _, items, ctx, drafting in representations if not drafting}
    products, owners, siblings = _product_representations(model, shapes)
    used_contexts, scales = set(), {}

    def scale(rep):
        context = shapes[rep][1]
        if context not in scales:
            mm, rad = _context_units(model, context, ())
            if len(mm) != 1 or len(rad) != 1:
                raise StepError("STEP: ambiguous units in assembly shape #%d" % rep, reason="assembly")
            scales[context] = next(iter(mm)), next(iter(rad))
        return scales[context]

    children, used_transforms, used_relations, placed_children = defaultdict(list), set(), set(), set()
    for ref in sorted(contexts):
        _, (relation, placement) = model.get(ref, ASSEMBLY_TYPES[0])
        _, (_, _, use) = model.get(placement, "PRODUCT_DEFINITION_SHAPE")
        _, (_, _, _, parent, child, _) = model.get(use, ASSEMBLY_TYPES[3])
        rel = model.parts(relation)
        _, _, first, second = rel["REPRESENTATION_RELATIONSHIP"]
        transform, = rel[ASSEMBLY_TYPES[2]]
        valid = (use not in used_contexts and relation not in used_relations and parent != child
                 and parent in products and child in products
                 and {owners.get(first), owners.get(second)} == {parent, child})
        if not valid:
            raise StepError("STEP: inconsistent assembly occurrence #%d" % use, reason="assembly")
        _, (_, _, a, b) = model.get(transform, ASSEMBLY_TYPES[1])
        if owners[first] == parent:
            first, second, a, b = second, first, b, a
        if a not in shapes[first][0] or b not in shapes[second][0]:
            raise StepError("STEP: assembly frames do not belong to the related shapes (occurrence #%d)" % use,
                            reason="placement")
        rotation, translation = _rigid_transform(_placement(model, a), scale(first)[0],
                                                 _placement(model, b), scale(second)[0])
        children[parent].append((use, child, rotation, translation))
        used_contexts.add(use)
        used_relations.add(relation)
        used_transforms.add(transform)
        placed_children.add(child)
    if (used_contexts, used_relations, used_transforms) != (occurrences, relations, transforms):
        raise StepError("STEP: some assembly placement records have no product occurrence", reason="assembly")

    definitions = {}
    owned_solids = set()
    for product, reps in siblings.items():
        items = list(dict.fromkeys(item for rep in reps for item in shapes[rep][0]))
        members = [item for item in items if item in solids]
        units = scale(products[product])
        if (any(scale(rep) != units for rep in reps) or owned_solids.intersection(members)
                or maps.intersection(items)):
            raise StepError("STEP: ambiguous assembly geometry for product #%d" % product, reason="assembly")
        owned_solids.update(members)
        definitions[product] = (_product_name(model, product), members, units, items)
    if owned_solids != solids.keys():
        raise StepError("STEP: assembly contains solid definitions without a product", reason="assembly")

    parts, visited = [], set()

    def visit(product, path, rotation, translation, active):
        _memory(640 + 32 * len(path), "storing assembly occurrences", retain=True)
        _spend(1, "expanding assembly occurrences")
        if product in active or len(active) >= MAX_DEPTH:
            raise StepError("STEP: cyclic or too deeply nested assembly at product #%d" % product, reason="assembly")
        visited.add(product)
        name, members, units, items = definitions[product]
        if members or product not in children:
            parts.append(_Part(name, path, members, rotation, translation, units, items))
        for use, child, local_rotation, local_translation in children.get(product, ()):
            visit(child, (*path, use), local_rotation @ rotation,
                  local_translation @ rotation + translation, active | {product})

    for product in sorted(products.keys() - placed_children):
        visit(product, (), np.eye(3), np.zeros(3), set())
    if visited != products.keys():
        raise StepError("STEP: assembly contains a product cycle without a root", reason="assembly")
    return parts


def _shells(model, ref, kind):
    name, args = model.get(ref)
    if name != "COMPLEX":
        outer = args[1]
        voids = args[2] if kind == "BREP_WITH_VOIDS" else []
    else:
        parts = dict(args)
        outer = parts["MANIFOLD_SOLID_BREP"][-1]
        voids = parts["BREP_WITH_VOIDS"][-1] if kind == "BREP_WITH_VOIDS" else []
    shells = [outer]
    for void in voids:
        _, oriented = model.get(void, "ORIENTED_CLOSED_SHELL")
        if _flag(oriented[-1]):
            raise StepError("STEP: void shell #%d must reverse its closed shell orientation" % void)
        shells.append(oriented[-2])
    if len(shells) != len(set(shells)):
        raise StepError("STEP: outer or void shell is repeated in solid #%d" % ref)
    return shells


def _face_type(model, fref):
    name, args = model.get(fref)
    if name != "ADVANCED_FACE":
        return "+".join(n for n, _ in args) if name == "COMPLEX" else name
    kind, surface = model.get(args[2])
    if kind == "COMPLEX":
        names = {n for n, _ in surface}
        if {"B_SPLINE_SURFACE", "B_SPLINE_SURFACE_WITH_KNOTS"} <= names:
            return None
        return "+".join(n for n, _ in surface)
    return None if kind in SUPPORTED_SURFACES else kind


@dataclass
class _Shell:
    ref: Ref
    faces: list
    omitted: dict


def _solid_plan(model, solid, kind):
    shells, seen = [], set()
    for ref in _shells(model, solid, kind):
        _, args = model.get(ref, "CLOSED_SHELL")
        frefs = args[1]
        if not frefs or len(set(frefs)) != len(frefs) or seen.intersection(frefs):
            raise StepError("STEP: shell #%d has no faces or repeats a face" % ref)
        seen.update(frefs)
        supported, omitted = [], {}
        for fref in frefs:
            label = _face_type(model, fref)
            if label is None:
                supported.append(fref)
            else:
                omitted[fref] = label
        shells.append(_Shell(ref, supported, omitted))
    return shells


def _gap_budget(faces, edges):
    # A whole edge, including a closed one, is a feature. Its sampling intervals are not features.
    # 閉じた辺を含め、辺全体の長さを使い、標本の間隔は形状寸法に含めない。
    lengths = [float(np.linalg.norm(np.diff(e.curve.eval(e.ts), axis=0), axis=1).sum()) for e in edges.values()]
    lengths.extend(min(e.curve.a, e.curve.b) for e in edges.values() if e.curve.closed)
    lengths.extend(r for f in faces if isinstance(f.surface, _Surface) for r in (f.surface.a, f.surface.b)
                   if r > 0 and f.surface.kind != "CONICAL_SURFACE")
    smallest = min(lengths, default=0.)
    if not math.isfinite(smallest) or smallest < 0:
        raise StepError("STEP: invalid edge or surface feature scale", reason="source_gap")
    return _REPAIR_FRACTION * smallest


def _shared_trims(faces, edges, allowance, gap_limit, spline_charts):
    """Measure both face projections and keep one 3D trim. 両側の曲面の射影を比較し、境界を共有する。"""
    _memory(736 * sum(len(e.ts) for e in edges.values()), "measuring shared trims", retain=True)
    points, raw, errors, projections, charts = {}, {}, {}, defaultdict(list), defaultdict(dict)
    for ref, edge in edges.items():
        curve = edge.curve.eval(edge.ts)
        points[ref] = curve.copy()
        points[ref][[0, -1]] = edge.endpoints
        probes = _curve_probes(edge.curve, edge.ts)
        raw[ref] = np.vstack((points[ref], probes.reshape(-1, 3)))
        errors[ref] = float(_curve_errors(probes, curve).max())

    for face in faces:
        refs = list(dict.fromkeys(e for loop in face.loops for e, _ in loop.edges))
        if refs:
            sizes = [len(raw[e]) for e in refs]
            _spend(sum(sizes), "projecting shared trims onto their faces")
            samples = np.concatenate([raw[e] for e in refs])
            if isinstance(face.surface, SplineSurface):
                starts = []
                for ref in refs:
                    ts, uv = spline_charts[face.ref][ref]
                    target = edges[ref].ts
                    if ts is not target:
                        order = slice(None) if ts[0] < ts[-1] else slice(None, None, -1)
                        uv = np.column_stack([np.interp(target, ts[order], p[order]) for p in uv.T])
                    intervals = np.diff(uv, axis=0)
                    probes = uv[:-1, None] + _FRACTIONS[None, :, None] * intervals[:, None]
                    starts.extend((uv, probes.reshape(-1, 2)))
                uv, poles = face.surface.params(samples, np.vstack(starts))
                offset = 0
                for ref, size in zip(refs, sizes):
                    uv_trims = slice(offset, offset + len(points[ref]))
                    face.surface.trim_parameters(samples[uv_trims], uv[uv_trims])
                    offset += size
            else:
                uv, poles = face.surface.params(samples)
            exact = face.surface.eval(*uv.T)
            offsets = np.cumsum(sizes)[:-1]
            for ref, projection, coords, singular in zip(refs, np.split(exact, offsets), np.split(uv, offsets),
                                                         np.split(poles, offsets)):
                projections[ref].append(projection)
                charts[face.ref][ref] = coords, singular

    repaired, gaps, inserted = set(), {}, set()
    for ref, edge in edges.items():
        candidates = projections[ref]
        message = "edge #%d %s gap exceeds one sixth of the smallest shell feature" % (ref, edge.curve.kind)
        gap = max(edge.gap, *(_gap(raw[ref], p, gap_limit, message) for p in candidates))
        if len(candidates) == 2 and gap > _slop(raw[ref]):
            gap = max(gap, _gap(*candidates, gap_limit, message + " between adjacent surfaces"))
        gaps[ref] = gap
        if gap <= max(allowance, _slop(raw[ref])):
            continue
        repaired.add(ref)
        station = points[ref]
        # Equal weighting avoids assigning the whole mismatch to either face. Use the authored vertices
        # at both ends, so all edges incident to a vertex still meet there.
        # ずれを両側の面に分け、端点はすべての入射辺で共有する元の頂点を使う。
        if len(station) == 2 and len(candidates) == 2:
            points[ref] = np.vstack((station[0], (candidates[0][3] + candidates[1][3]) / 2, station[1]))
            inserted.add(ref)
        elif len(candidates) == 2:
            station[1:-1] = (candidates[0][1:len(station) - 1] + candidates[1][1:len(station) - 1]) / 2
    for chart in charts.values():
        for ref, (uv, poles) in chart.items():
            take = [0, 3, 1] if ref in inserted else slice(len(points[ref]))
            chart[ref] = uv[take], poles[take]
    return points, charts, errors, repaired, gaps


@_memory_scope()
def _mesh_shell(model, shell, mm, rad, tol, limit, allowance):
    faces, edges, curves = [], {}, {}
    use = Counter()
    for fref in shell.faces:
        try:
            _, args = model.get(fref, "ADVANCED_FACE")
            surf = _surface(model, args[2], mm, rad)
            loops = [_read_loop(model, b, edges, curves, mm, tol / 4, limit, math.inf) for b in args[1]]
            if not loops or len(set(args[1])) != len(loops):
                raise StepError("STEP: advanced face has no bounds or a repeated bound")
            if isinstance(surf, _Extrusion) and surf.curve.kind == "B_SPLINE_CURVE_WITH_KNOTS":
                refs = {e for loop in loops for e, _ in loop.edges}
                if not refs:
                    raise StepError("STEP: the spline extrusion needs edge bounds", reason="unsupported_trim")
                surf = surf.spline_chart([edges[e] for e in sorted(refs)], tol)
            use.update(eref for loop in loops for eref, _ in loop.edges)
            faces.append(_Face(fref, surf, _flag(args[3]), loops))
        except (ValueError, IndexError, KeyError, TypeError, OverflowError) as err:
            raise _with_detail("STEP: face #%d" % fref, err) from err
    for eref, n in use.items():
        if n > 2 or n != 2 and not shell.omitted:
            incident = {f.ref for f in faces if any(e == eref for loop in f.loops for e, _ in loop.edges)}
            raise StepError("STEP: edge #%d is used %d times in shell #%d at face(s) %s"
                            % (eref, n, shell.ref, _id_list(incident)), reason="topology")
    _align_band_edges(faces, edges)
    gap_limit = _gap_budget(faces, edges)
    for ref, edge in edges.items():
        if edge.gap > max(gap_limit, _slop(edge.endpoints)):
            raise StepError("STEP: edge #%d vertex-to-curve gap %.9g mm exceeds one sixth of the smallest shell feature "
                            "(allowance %.9g mm)" % (ref, edge.gap, gap_limit), reason="source_gap")
    spline_charts = defaultdict(dict)
    for face in faces:
        if isinstance(face.surface, SplineSurface):
            for ref in {e for loop in face.loops for e, _ in loop.edges}:
                try:
                    spline_charts[face.ref][ref] = _refine_spline_trim(face.surface, edges[ref], gap_limit, tol / 4, limit)
                except (ValueError, IndexError, TypeError, OverflowError) as err:
                    raise _with_detail("STEP: face #%d trim edge #%d" % (face.ref, ref), err, "spline_trim") from err
    points, charts, errors, repaired, gaps = _shared_trims(faces, edges, allowance, gap_limit, spline_charts)
    source_gap = max(gaps.values(), default=0.)
    parts, ids, samples = [], [], []
    for face in faces:
        try:
            V, F, uv, radial, caps, gap = _face_mesh(face, points, charts[face.ref], tol, limit, gap_limit)
        except (ValueError, IndexError, TypeError, OverflowError) as err:
            raise _with_detail("STEP: face #%d" % face.ref, err, "trim") from err
        _memory(V.nbytes + F.nbytes + uv.nbytes + 8 * len(F), "storing face triangles", retain=True)
        parts.append((V, F))
        ids.append(np.full(len(F), face.ref, dtype=np.int64))
        samples.append((uv, radial, caps, gap))
        source_gap = max(source_gap, gap)
    V, F = _weld(*_join_meshes(parts))
    _memory(V.nbytes + F.nbytes + 16 * len(F), "storing welded shell triangles", retain=True)
    owners = np.concatenate(ids)
    keep = _welded_triangles(F, owners, len(V))
    open_edges = _check_shell_edges(V, F[keep], owners[keep], bool(shell.omitted))
    worst, offset = 0., 0
    for face, (_, part), (uv, radial, caps, gap) in zip(faces, parts, samples):
        tri = V[F[offset:offset + len(part)]]
        intact = keep[offset:offset + len(part)]
        offset += len(part)
        if isinstance(face.surface, (*_BOUNDED_PATCHES, _Revolution)):
            centre = uv[intact].mean(axis=1)
        else:
            centre, _ = face.surface.params(tri[intact].mean(axis=1))
        norm = face.surface.normal(*centre.T)
        if not face.forward:
            norm = -norm
        sound = tri[intact]
        signed = np.einsum("ij,ij->i", norm, np.cross(sound[:, 1] - sound[:, 0], sound[:, 2] - sound[:, 0]))
        if np.any(signed <= 0) or not np.isfinite(signed).all():
            raise StepError("STEP: face #%d triangle winding disagrees with the oriented surface" % face.ref,
                            reason="topology")
        refs = {e for loop in face.loops for e, _ in loop.edges}
        trim_error = max((errors[e] for e in refs), default=0.)
        input_gap = max(gap, max((gaps[e] for e in refs), default=0.))
        trim = input_gap + trim_error
        repair = bool(refs & repaired) or gap > max(allowance, _slop(tri.reshape(-1, 3)))
        patch_limit = tol + input_gap if repair else tol
        if isinstance(face.surface, _BOUNDED_PATCHES):
            exact = face.surface.eval(uv[..., 0], uv[..., 1])
            snap = np.linalg.norm(tri - exact, axis=2).max(axis=1)
            linear = face.surface.linear_error(uv)
            # The paired bound already covers every facet probe. / 対応点の上界で面内の標本も覆われる。
            error = (linear + snap).max()
            if not (error <= patch_limit and linear.max() <= tol):
                raise StepError("STEP: face #%d cannot certify %.9g mm in both directions (patch bound %.9g mm)"
                                % (face.ref, tol, error), reason="tolerance")
        else:
            error = _face_chord_error(face.surface, uv, tri, radial, caps)
        if not math.isfinite(error) or max(error, trim) > patch_limit:
            raise StepError("STEP: face #%d cannot meet %.9g mm (sampled patch deviation %.9g mm, "
                            "trim deviation %.9g mm)" % (face.ref, tol, error, trim), reason="tolerance")
        worst = max(worst, error, trim, input_gap)
    F, owners = F[keep], owners[keep]
    volume = None
    if not shell.omitted:
        volume = mesh_volume((V - V.mean(axis=0), F))
        if not (math.isfinite(volume) and volume > 0):
            raise StepError("STEP: shell #%d has invalid outward signed volume %.9g mm^3" % (shell.ref, volume),
                            reason="topology")
    return (V, F), owners, open_edges, volume, worst, source_gap


@_memory_scope()
def _mesh_solid(model, shells, mm, rad, tol, limit, allowance):
    parts, owners, volumes = [], [], []
    open_edges, error, source_gap = 0, 0., 0.
    for i, shell in enumerate(shells):
        if not shell.faces:
            continue
        try:
            (V, F), ids, opened, volume, deviation, gap = _mesh_shell(model, shell, mm, rad, tol, limit, allowance)
        except (ValueError, IndexError, KeyError, TypeError, OverflowError) as err:
            raise _with_detail("STEP: shell #%d" % shell.ref, err) from err
        _memory(V.nbytes + F.nbytes + ids.nbytes, "storing solid shells", retain=True)
        parts.append((V, F if i == 0 else F[:, ::-1]))
        owners.append(ids)
        volumes.append(volume if i == 0 or volume is None else -volume)
        open_edges += opened
        error = max(error, deviation)
        source_gap = max(source_gap, gap)
    if not parts:
        return None, 0, None, 0., 0.
    V, F = _join_meshes(parts)
    _check_crossings(V, F, np.concatenate(owners))
    volume = None
    if not any(shell.omitted for shell in shells):
        for i, cavity in enumerate(parts[1:], start=1):
            if not _inside(cavity[0][0], parts[0]):
                raise StepError("STEP: void shell #%d is outside the outer shell #%d" % (shells[i].ref, shells[0].ref),
                                reason="topology")
            if any(_inside(cavity[0][0], other) or _inside(other[0][0], cavity) for other in parts[1:i]):
                raise StepError("STEP: void shell #%d nests with another void shell" % shells[i].ref, reason="topology")
        volume = math.fsum(volumes)
        if volume <= 0:
            raise StepError("STEP: cavities leave non-positive signed mesh volume %.9g mm^3" % volume, reason="topology")
    return (V, F), open_edges, volume, error, source_gap


def _read_solid_meshes(model, tol, limit, skip_unsupported):
    representations = list(_representations(model))
    solids, surface_models, maps, placements = _inventory(model, representations)
    if not solids:
        raise StepError("STEP: no supported solid representation in the file", reason="no_solid")
    plans, unsupported, omitted = {}, Counter(), {}
    omitted_solids = {}
    for sid, kind in solids.items():
        if kind not in ("MANIFOLD_SOLID_BREP", "BREP_WITH_VOIDS"):
            unsupported[kind] += 1
            omitted_solids[sid] = kind
            continue
        try:
            plans[sid] = _solid_plan(model, sid, kind)
        except (ValueError, IndexError, KeyError, TypeError, OverflowError) as err:
            raise _with_detail("STEP: solid #%d" % sid, err) from err
        missing_faces = {f: label for shell in plans[sid] for f, label in shell.omitted.items()}
        if missing_faces:
            unsupported.update(missing_faces.values())
            omitted.update(missing_faces)
            omitted_solids[sid] = "unsupported faces " + _id_list(missing_faces)
    if unsupported and not skip_unsupported:
        missing = "; ".join("#%d (%s)" % (sid, why) for sid, why in sorted(omitted_solids.items()))
        raise StepError("STEP: unsupported %s; incomplete solids %d/%d: %s"
                        % (_counts(unsupported), len(omitted_solids), len(solids), missing), reason="unsupported")
    units = _units(model, set(solids), representations, bool(placements))
    if placements:
        instances = _assembly_parts(model, solids, representations, placements, maps)
    else:
        mm, rad, _ = next(iter(units.values()))
        mapping = _mapped_placement(model, solids, maps, representations, mm, rad) if maps else None
        rotation, translation = mapping if mapping is not None else (np.eye(3), np.zeros(3))
        instances = []
        for sid, kind in solids.items():
            args = model.parts(sid).get("REPRESENTATION_ITEM") or model.parts(sid).get(kind, ())
            name = str(args[0]).strip() if args and isinstance(args[0], str) else ""
            instances.append(_Part(name or "Solid #%d" % sid, (), [sid], rotation, translation, (mm, rad), [sid]))

    prototypes = {}
    for sid, shells in plans.items():
        mm, rad, uncertainty = units[sid]
        # File uncertainty uses at most a quarter of the chord budget. / ファイルの不確かさは弦誤差予算の四分の一まで。
        allowance = min(uncertainty, _MAX_UNCERTAINTY_MM, tol / 4)
        try:
            try:
                prototypes[sid] = _mesh_solid(model, shells, mm, rad, tol, limit, allowance)
            except _MeshInterference:
                pass
            if sid not in prototypes:
                # Retry a verified intersection using a finer mesh under the same read budget.
                # 交差を確認した場合は、同じ読み込み予算でより細かく分割して再検証する。
                prototypes[sid] = _mesh_solid(model, shells, mm, rad, tol / 2, limit, min(allowance, tol / 8))
            mesh = prototypes[sid][0]
            if mesh is not None:
                _memory(sum(a.nbytes for a in mesh), "storing solid prototypes", retain=True)
        except StepError as err:
            raise _with_detail("STEP: solid #%d" % sid, err) from err

    meshes, parts, volumes = [], [], []
    open_edges, error, faces_meshed, faces_in_file, source_gap = 0, 0., 0, 0, 0.
    solids_in_file, vertex_count, triangle_count = 0, 0, 0
    surface_ids = {s["id"] for s in surface_models}
    for instance in instances:
        rotation, translation = instance.rotation, instance.translation
        if not np.isfinite(translation).all():
            raise StepError("STEP: a part has a non-finite composed placement", reason="placement")
        moved_part = not (np.array_equal(rotation, np.eye(3)) and not translation.any())
        first_vertex, first_triangle = vertex_count, triangle_count
        solid_ranges = []
        solids_in_file += len(instance.solids)
        for sid in instance.solids:
            if sid not in plans:
                continue
            mesh, opened, volume, deviation, gap = prototypes[sid]
            faces_in_file += sum(len(s.faces) + len(s.omitted) for s in plans[sid])
            if mesh is None:
                continue
            _spend(len(mesh[0]) + len(mesh[1]), "placing solid triangles")
            if moved_part:
                _memory(4 * mesh[0].nbytes, "applying a part placement")
                vertices = mesh[0] @ rotation + translation
                if not np.isfinite(vertices).all():
                    raise StepError("STEP: a placed part has non-finite mesh coordinates", reason="placement")
                moved = np.linalg.norm((vertices - translation) @ rotation.T - mesh[0], axis=1).max()
                if moved > min(tol / 4, _slop(mesh[0])):
                    raise StepError("STEP: placing this part would lose too much coordinate precision", reason="placement")
                _memory(vertices.nbytes, "storing placed solid vertices", retain=True)
                mesh = (vertices, mesh[1])
            face_count = sum(len(s.faces) for s in plans[sid])
            solid_ranges.append({"id": sid, "vertices": (vertex_count, vertex_count + len(mesh[0])),
                                 "triangles": (triangle_count, triangle_count + len(mesh[1])), "faces": face_count})
            vertex_count += len(mesh[0])
            triangle_count += len(mesh[1])
            meshes.append(mesh)
            faces_meshed += face_count
            if volume is not None:
                volumes.append(volume)
            open_edges += opened
            error = max(error, deviation)
            source_gap = max(source_gap, gap)
        matrix = np.eye(4)
        matrix[:3, :3], matrix[:3, 3] = rotation.T, translation
        parts.append({"name": instance.name, "occurrence_path": instance.path, "transform": matrix.tolist(),
                      "vertices": (first_vertex, vertex_count), "triangles": (first_triangle, triangle_count),
                      "solids": solid_ranges, "length_unit_mm": instance.units[0], "angle_unit_rad": instance.units[1],
                      "omitted_surface_models": sorted(surface_ids.intersection(instance.items))})
    if not meshes:
        raise StepError("STEP: 0 of %d solids produced triangles; unsupported %s" % (len(solids), _counts(unsupported)),
                        reason="no_solid")
    result = _join_meshes(meshes)
    _memory(result[0].nbytes + 128 * len(result[1]), "evaluating joined mesh area")
    closed = len(volumes) == solids_in_file and open_edges == 0
    lengths, angles = ({scale[i] for scale in units.values()} for i in (0, 1))
    return result, {
        "closed": closed, "open_edges": open_edges, "winding_errors": 0, "crossings": 0,
        "solids": len(volumes), "solids_in_file": solids_in_file, "faces_meshed": faces_meshed, "parts": parts,
        "faces_in_file": faces_in_file if len(plans) == len(solids) else None,
        "omitted_solids": sorted(omitted_solids), "omitted_faces": sorted(omitted),
        "omitted_surface_models": surface_models,
        "unsupported": dict(unsupported), "length_unit_mm": next(iter(lengths)) if len(lengths) == 1 else None,
        "angle_unit_rad": next(iter(angles)) if len(angles) == 1 else None,
        "volume_mm3": math.fsum(volumes) if closed else None, "area_mm2": mesh_area(result),
        "chord_tol_mm": tol, "sampled_chord_error_mm": error, "source_gap_mm": source_gap,
    }


def _read_text(path_or_text, max_bytes):
    if isinstance(path_or_text, str):
        _memory(2 * getsizeof(path_or_text), "checking the exchange input")
    if isinstance(path_or_text, str) and path_or_text.lstrip().startswith("ISO-10303-21;"):
        text = path_or_text
        if len(text) > max_bytes:
            raise StepError("read_step_mesh: the text exceeds max_bytes %d" % max_bytes)
        if not text.isascii():
            _memory(4 * len(text), "checking the exchange text size")
            if len(text.encode("utf-8")) > max_bytes:
                raise StepError("read_step_mesh: the text exceeds max_bytes %d" % max_bytes)
        return text
    with open(path_or_text, "rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        if size > max_bytes:
            raise StepError("read_step_mesh: the file has %d bytes, above max_bytes %d" % (size, max_bytes))
        _memory(2 * size, "reading the exchange file")
        raw = stream.read(size + 1)
    if len(raw) != size:
        raise StepError("read_step_mesh: file size changed during the read")
    return raw.decode("latin-1")


def read_step_mesh(path_or_text, *, chord_tol_mm=0.05, return_info=False, skip_unsupported=False, max_bytes=MAX_BYTES,
                   max_entities=MAX_ENTITIES, max_depth=MAX_DEPTH, max_points_per_face=2_000_000, max_work=MAX_WORK):
    """Return a STEP mesh ``(V, F)`` in millimetres from a path or exchange text.
    ファイル名または交換形式の文字列から三角形メッシュ ``(V, F)`` を mm 単位で返す。

    ``V`` contains float64 positions and ``F`` contains int64 triangle indices.
    ``return_info=True`` gives ``((V, F), info)`` with file and complete solid
    counts, omitted IDs, unit scales (radians by default), mesh area and signed
    volume, and sampled chord deviation on patches and trims. The reported
    error includes measured source gaps. The reader starts repairing above the
    assigned length uncertainty, capped at 0.01 mm and a quarter of the chord
    tolerance. It rejects gaps over one sixth of the smallest sampled edge
    length or analytic radius in the shell. The reported deviation can exceed
    the tessellation target by the measured input discrepancy.
    ``parts`` lists named occurrences, each with half-open vertex and triangle
    ranges in the joined world mesh and a homogeneous transform from local mm
    to world mm (column-vector convention). Non-solid children have empty ranges.
    Unit scales are given per part. Global scales are None if the solids differ.
    診断を指定すると、件数、省略 ID、単位、面積、符号付き体積、入力の隙間を含む弦誤差も返す。
    ファイルに記録された長さの不確かさは 0.01 mm および指定弦誤差の四分の一以下に制限する。
    その不確かさを超える隙間は共有境界で補整し、シェルの辺長や半径の最小値の六分の一を超えれば拒否する。
    報告する誤差は入力のずれの分だけ分割時の目標値を超えることがある。
    各配置部品の名前、結合済みメッシュの半開区間、局所 mm から全体 mm への列ベクトル用同次変換を返す。
    ソリッドのない子は空の区間を持つ。単位は部品ごとに返し、異なる場合は全体の単位を None とする。

    This experimental reader works best on parts made mostly of planes and
    cylinders. Files with free-form surfaces are often refused. The
    ``chord_tol_mm`` target measures distance from the CAD surface to the
    triangles. A cut at a shallow angle can deviate farther in the section plane.
    試験的なリーダーで、主に平面と円柱面でできた部品に適している。自由曲面を含むファイルは読み込めないことが多い。
    ``chord_tol_mm`` は CAD 曲面から三角形までの距離の目標値。浅い角度の断面では断面内のずれがより大きくなり得る。

    Raises StepError for invalid, incomplete, or unsupported geometry and for
    a sampled deviation over the tolerance. A refusal gives a plain-language
    message, its category in ``reason``, and technical diagnostics in ``detail``.
    With both ``return_info=True`` and
    ``skip_unsupported=True``, unsupported face or surface types and solid types
    may be omitted.
    A partial result has ``closed=False`` and ``volume_mm3=None``; its area covers
    the returned triangles. Independent surface models are named in
    ``omitted_surface_models`` or in a warning when diagnostics are not requested.
    Invalid placements and topology raise even when skipping is enabled.
    未対応・不正な形状や許容誤差超過では例外を返す。例外の ``reason`` は理由の種別、``detail`` は技術的な詳細。
    省略を明示した場合の部分結果は体積を持たない。
    独立した曲面モデルの名前は診断または警告に出す。

    ``max_work`` caps charged work across parsing, sampling and validation. The
    reader also checks a geometry deadline and a memory budget for parsing
    and mesh construction. These limits apply when skipping unsupported
    geometry. Diagnostics report ``work_units``.
    構文解析、標本化、検証の作業量と所要時間を制限し、読み込みとメッシュ作成のメモリ使用量を制限する。
    省略する場合にも適用し、診断に作業量を返す。
    """
    tol = float(chord_tol_mm)
    if not (math.isfinite(tol) and tol > 0):
        raise StepError("read_step_mesh: chord_tol_mm must be finite and positive")
    if not isinstance(max_points_per_face, int) or max_points_per_face < 4:
        raise StepError("read_step_mesh: max_points_per_face must be an integer of at least 4")
    if any(not isinstance(value, int) or value <= 0 for value in (max_bytes, max_entities, max_depth)):
        raise StepError("read_step_mesh: max_bytes, max_entities and max_depth must be positive integers")
    if type(max_work) is not int or max_work <= 0:
        raise StepError("read_step_mesh: max_work must be a positive integer")
    if skip_unsupported and not return_info:
        raise StepError("read_step_mesh: skip_unsupported requires return_info to identify omissions")
    work = _Work(max_work)
    token = _WORK.set(work)
    try:
        text = _read_text(path_or_text, max_bytes)
        text_buffers = 3 * getsizeof(text)
        _memory(text_buffers, "scanning the exchange file", retain=True)
        model = _Model(parse_step_text(text, max_entities=max_entities, max_depth=max_depth))
        del text
        work.retained -= text_buffers
        mesh, info = _read_solid_meshes(model, tol, max_points_per_face, skip_unsupported)
        _spend(0, "finishing mesh validation")
    except MemoryError as err:
        raise _refusal("memory_limit", str(err)) from None
    except StepError as err:
        raise _refusal(err.reason or "invalid_file", err.detail) from None
    except (ValueError, IndexError, KeyError, TypeError, OverflowError, RecursionError) as err:
        raise _refusal("invalid_file", f"Invalid entity data: {err}") from None
    finally:
        _WORK.reset(token)
    info["work_units"] = work.used
    if info["omitted_surface_models"] and not return_info:
        names = [f"{item['name']!r} ({item['type']}, entity #{item['id']})" if item["name"]
                 else f"{item['type']} (entity #{item['id']})" for item in info["omitted_surface_models"]]
        warnings.warn("STEP: left out stand-alone surface models " + ", ".join(names), stacklevel=2)
    return (mesh, info) if return_info else mesh


def mesh_volume_area(vertices, faces):
    """Return signed mesh volume and area via mesh_props. mesh_props で符号付き体積と面積を返す。"""
    return mesh_volume((vertices, faces)), mesh_area((vertices, faces))
