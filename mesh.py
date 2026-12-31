"""3-D mesh / point-cloud file readers and geometry helpers.

The *import* side of the perception stack: this turns a 3-D object file — a CAD
part, a scanned prop, the collision mesh of a MuJoCo asset — into the plain numpy
arrays the rest of the library already speaks, so a physical-AI project can hand
a robot something to look at and to grasp:

    import fullseye as fs
    V, F = fs.read_mesh("part.stl")            # (nv,3) float64, (nf,3) int64
    model = fs.sample_surface(V, F, 4000)      # -> (N,3) cloud
    n     = fs.estimate_normals(model)         # pointcloud.py: grasp approach dirs
    T     = fs.register(scan, model)           # registration.py: object pose
    occ, origin = fs.voxelize(V, F, 0.01)      # -> the `volume` data kind (3-D array)

Polygon mesh readers use public specifications:

  ``.obj``  Wavefront OBJ — Wavefront Technologies' *Advanced Visualizer* file
            format (public spec; ``v`` / ``f`` records).
  ``.stl``  binary **and** ASCII — 3D Systems, *StereoLithography Interface
            Specification* (1989). Binary STL is little-endian by spec.
  ``.ply``  ASCII and binary (little- **and** big-endian) — Greg Turk, "The PLY
            Polygon File Format" (Stanford, 1994).
  ``.off``  Object File Format — the Geomview / Princeton Shape Benchmark spec.
  ``.step`` / ``.stp``  CAD surfaces in mm via :func:`cadstress.cad_read_step`.

Point clouds additionally read ``.xyz`` (plain ``x y z [r g b]`` text), ``.pcd``
(Point Cloud Library format — ``ascii``, ``binary`` and LZF ``binary_compressed``)
and ``.npy`` / ``.npz`` (a numpy ``(N, 3)`` or ``(N, 6=xyz+rgb)`` array).

:func:`write_mesh` writes ``.obj`` / ``.off`` / ASCII+binary ``.ply`` exactly in
float64 and binary ``.stl`` in float32. :func:`write_points` writes ``.ply``
(binary or ASCII), ``.xyz`` and ``.npy`` / ``.npz`` (the numpy formats round-trip
coordinates and colours exactly).

Honest limitations (nothing here claims more than its round-trip test proves):

  * Polygons keep their winding in the projection along their Newell normal.
    Faces convex in that projection retain the original triangle fan.
    Newell 法線に沿った投影で向きを保ち、凸面では従来の扇形分割を使う。
  * :func:`voxelize` is **surface** voxelization — it marks the cells a triangle
    passes through, it does not fill the interior.
  * PLY vertex properties beyond ``x/y/z`` and an RGB triple are **ignored**
    (normals, alpha, confidence, custom properties). Element types other than
    ``vertex`` / ``face`` are parsed for structure but dropped.
  * Materials, textures, normals, groups, smoothing and per-face attributes are
    not read from any format — this module returns geometry only.
  * PCD ``binary_compressed`` uses PCL's LZF codec, decompressed here in pure
    Python; correct but not fast for very large clouds (bounded by
    ``MAX_FILE_BYTES``). PCD ``COUNT != 1`` per field is refused, and non-xyz
    fields (intensity, normals, curvature) are dropped — only ``x/y/z`` and an
    ``rgb`` triple are returned.
  * The heavier formats (glTF/GLB, COLLADA, LAS) are **not** supported here; they
    need more than numpy and belong in an optional extra.
  * ``.npy`` / ``.npz`` load with ``allow_pickle=False``, so an object-array or
    pickled archive is refused rather than executed (untrusted-input safety).
  * STL carries no vertex sharing, so :func:`read_mesh` welds bit-identical
    coordinates into shared vertices; coordinates that differ in the last float
    bit stay separate.

Every reader is **fail-closed** on untrusted input: magic bytes and headers are
validated, declared element counts are checked against the bytes actually
present, counts and file size are capped (``MAX_FILE_BYTES`` / ``MAX_ELEMENTS``),
and NaN/Inf coordinates are rejected. A malformed file raises ``ValueError`` with
a message naming the file and the problem — it never returns partial garbage.
"""
from __future__ import annotations

import io
import os
import re

import numpy as np

__all__ = [
    "read_mesh", "read_points", "write_mesh", "write_points",
    "sample_surface", "mesh_to_points", "voxelize",
    "bounds", "recenter", "normalize_scale",
    "MESH_FORMATS", "POINT_FORMATS", "WRITE_MESH_FORMATS", "WRITE_POINT_FORMATS",
]

#: STEP suffixes and the tessellation target for mesh import / STEP の拡張子とメッシュ取り込み時の目標値。
STEP_FORMATS = (".step", ".stp")
STEP_MESH_TOLERANCE_MM = 0.05
#: Extensions :func:`read_mesh` accepts.
MESH_FORMATS = (".obj", ".stl", ".ply", ".off") + STEP_FORMATS
#: Extensions :func:`read_points` accepts.
POINT_FORMATS = (".ply", ".xyz", ".txt", ".pts", ".asc", ".obj", ".pcd", ".off",
                 ".stl", ".npy", ".npz")
#: Extensions :func:`write_mesh` accepts.
WRITE_MESH_FORMATS = (".obj", ".stl", ".ply", ".off")
#: Extensions :func:`write_points` accepts.
WRITE_POINT_FORMATS = (".ply", ".xyz", ".txt", ".pts", ".asc", ".npy", ".npz")

#: Refuse files larger than this (untrusted input / accidental DoS guard).
MAX_FILE_BYTES = 1 << 29          # 512 MiB
#: Refuse a declared vertex/face/element count larger than this.
MAX_ELEMENTS = 50_000_000
#: Refuse a voxel grid with more cells than this (a bool array of that size).
MAX_VOXELS = 1 << 27              # ~134 M cells = 134 MB as bool
_MAX_SUBDIV = 4096                # per-triangle rasterisation subdivisions
_MAX_VOXEL_SAMPLES = 50_000_000   # total rasterisation samples across the mesh
_CHUNK = 1 << 20                  # sample points held in memory at once

_PLY_TYPES = {
    "char": "i1", "int8": "i1", "uchar": "u1", "uint8": "u1",
    "short": "i2", "int16": "i2", "ushort": "u2", "uint16": "u2",
    "int": "i4", "int32": "i4", "uint": "u4", "uint32": "u4",
    "float": "f4", "float32": "f4", "double": "f8", "float64": "f8",
}
_OFF_MAGIC = ("OFF", "COFF", "NOFF", "CNOFF", "STOFF", "STCOFF", "4OFF", "NCOFF")
#: PCD TYPE code (F/I/U) -> numpy kind, per the PCL PCD spec.
_PCD_KIND = {"F": "f", "I": "i", "U": "u"}


# ---- low-level guards ------------------------------------------------------ #
def _ext(path: str) -> str:
    return os.path.splitext(str(path))[1].lower()


def _read_bytes(path: str) -> bytes:
    """Read a file whole after checking it exists and is within the size cap."""
    p = str(path)
    if not os.path.isfile(p):
        raise FileNotFoundError(p)
    size = os.path.getsize(p)
    if size == 0:
        raise ValueError("%s is empty" % p)
    if size > MAX_FILE_BYTES:
        raise ValueError("%s is %d bytes, over the %d-byte cap (mesh.MAX_FILE_BYTES)"
                         % (p, size, MAX_FILE_BYTES))
    with open(p, "rb") as f:
        return f.read()


def _text(raw: bytes) -> str:
    return raw.decode("utf-8", "replace")


def _check_count(n: int, what: str, src: str) -> int:
    if n < 0:
        raise ValueError("%s: negative %s count (%d)" % (src, what, n))
    if n > MAX_ELEMENTS:
        raise ValueError("%s: declares %d %s, over the %d cap (mesh.MAX_ELEMENTS)"
                         % (src, n, what, MAX_ELEMENTS))
    return n


def _floats(tokens, what: str, src: str) -> np.ndarray:
    """Token list -> float64 array, with a message that names the file."""
    try:
        return np.array(tokens, dtype=np.float64)
    except (ValueError, TypeError):
        raise ValueError("%s: malformed %s — expected numbers, got %r"
                         % (src, what, list(tokens)[:6])) from None


def _ints(tokens, what: str, src: str) -> np.ndarray:
    try:
        return np.array(tokens, dtype=np.int64)
    except (ValueError, TypeError):
        raise ValueError("%s: malformed %s — expected integers, got %r"
                         % (src, what, list(tokens)[:6])) from None


def _one_int(tok, what: str, src: str) -> int:
    try:
        return int(tok)
    except (ValueError, TypeError):
        raise ValueError("%s: malformed %s — expected an integer, got %r"
                         % (src, what, tok)) from None


def _finite_points(P, what: str, src: str) -> np.ndarray:
    """Coerce to (N, 3) float64 and reject NaN/Inf (a poisoned coordinate would
    silently corrupt every downstream registration / grasp computation)."""
    A = np.asarray(P, np.float64)
    if A.size == 0:
        return np.zeros((0, 3), np.float64)
    if A.ndim != 2 or A.shape[1] != 3:
        raise ValueError("%s: %s must be (N, 3), got %r" % (src, what, (A.shape,)))
    bad = ~np.isfinite(A)
    if bad.any():
        row = int(np.flatnonzero(bad.any(axis=1))[0])
        raise ValueError("%s: %s contain %d non-finite value(s) (first at index %d: %r)"
                         % (src, what, int(bad.sum()), row, A[row].tolist()))
    return A


def _integer_faces(values, what: str, src: str) -> np.ndarray:
    """Coerce face indices only after rejecting bool, non-finite, and fractional values."""
    A = np.asarray(values)
    if A.dtype.kind == "O" and all(isinstance(v, (int, np.integer)) and not isinstance(v, bool)
                                   for v in A.flat):
        A = A.astype(np.int64)                # whole numbers in an object array (tables, mixed lists)
    if A.dtype.kind in "iu":
        return A.astype(np.int64, copy=False)
    if A.dtype.kind == "f":
        if not np.isfinite(A).all():
            raise ValueError("%s: %s contain non-finite values" % (src, what))
        if not np.equal(A, np.floor(A)).all():
            raise ValueError("%s: %s must contain integer-valued indices" % (src, what))
        return A.astype(np.int64)
    raise ValueError("%s: %s must contain integer-valued indices" % (src, what))


_POLYGON_EPS = 32 * np.finfo(float).eps


def _turn(a, b, c):
    edge, delta = b - a, c - a
    left = edge[..., 0] * delta[..., 1]
    right = edge[..., 1] * delta[..., 0]
    det = left - right
    return np.where(np.abs(det) <= _POLYGON_EPS * (np.abs(left) + np.abs(right)), 0, det)


def _check_polygon_edges(xy, src):
    # Reject backtracking and intersections of nonadjacent edges.
    # 折り返しと、隣り合わない辺の交差を拒否する。
    prev, nxt = np.roll(xy, 1, axis=0), np.roll(xy, -1, axis=0)
    turns = _turn(prev, xy, nxt)
    if np.any((turns == 0) & (np.sum((prev - xy) * (nxt - xy), axis=1) > 0)):
        raise ValueError(f"{src}: self-intersecting polygon")

    low, high = np.minimum(xy, nxt), np.maximum(xy, nxt)
    for i in range(len(xy) - 2):
        stop = len(xy) - 1 if i == 0 else len(xy)
        other = slice(i + 2, stop)
        overlap = ((low[other] <= high[i]) & (high[other] >= low[i])).all(axis=1)
        if not np.any(overlap):
            continue
        a, b = xy[other][overlap], nxt[other][overlap]
        ab = _turn(xy[i], nxt[i], a), _turn(xy[i], nxt[i], b)
        ba = _turn(a, b, xy[i]), _turn(a, b, nxt[i])
        if np.any((np.minimum(*ab) <= 0) & (np.maximum(*ab) >= 0)
                  & (np.minimum(*ba) <= 0) & (np.maximum(*ba) >= 0)):
            raise ValueError(f"{src}: self-intersecting polygon")
    return turns


def _clip_ears(xy, remaining, winding, src):
    triangles = []
    while len(remaining) > 3:
        for i, corner in enumerate(remaining):
            before, after = remaining[i - 1], remaining[(i + 1) % len(remaining)]
            a, b, c = xy[[before, corner, after]]
            if winding * _turn(a, b, c) <= 0:
                continue
            others = xy[[k for k in remaining if k not in (before, corner, after)]]
            if np.any((winding * _turn(a, b, others) >= 0)
                      & (winding * _turn(b, c, others) >= 0)
                      & (winding * _turn(c, a, others) >= 0)):
                continue
            triangles.append((before, corner, after))
            del remaining[i]
            break
        else:
            raise ValueError(f"{src}: polygon cannot be triangulated without degeneracy")
    triangles.append(tuple(remaining))
    return triangles


def _restore_polygon_corners(triangles, corners, size):
    # Split the triangle on each collapsed boundary edge to restore its corner indices.
    # 縮約した境界辺を含む三角形を分け、元の頂点添字を戻す。
    repeats = {}
    for a, b in zip(corners, np.roll(corners, -1)):
        distance = (b - a) % size
        if distance > 1:
            repeats[a, b] = [(a + step) % size for step in range(1, distance)]
    result = []
    for triangle in triangles:
        restored = list(triangle)
        for i, a in enumerate(triangle):
            j, k = (i + 1) % 3, (i + 2) % 3
            for corner in repeats.get((a, triangle[j]), ()):
                result.append((restored[i], corner, restored[k]))
                restored[i] = corner
        result.append(tuple(restored))
    return result


def _triangulate_polygon(vertices, face, src, bends):
    """Project along Newell, keep convex fans and clip concave ears.
    Newell 法線に沿って投影し、凸面は扇形分割、凹面は耳切り法で分割する。
    """
    # Use a local origin and a cyclic order independent of the first file corner.
    # ファイル上の先頭頂点によらない局所原点と巡回順を使う。
    start = int(np.lexsort(vertices.T[::-1])[0])
    scale = 1.0
    maximum = np.abs(vertices).max()
    if maximum > np.finfo(float).max / 2:
        scale = maximum
        vertices = vertices / scale
    points = vertices - vertices[start]
    span = float(np.ptp(points, axis=0).max())
    if not span:
        raise ValueError(f"{src}: zero-area polygon")
    points /= span
    ordered = np.roll(points, -start, axis=0)
    normal = np.cross(ordered, np.roll(ordered, -1, axis=0)).sum(axis=0)
    axis = int(np.abs(normal).argmax())
    if normal[axis] == 0:
        raise ValueError(f"{src}: self-intersecting or zero-area polygon")

    # Intersect the lines parallel to Newell with a coordinate plane.
    # Newell 法線と平行な直線を座標平面と交差させる。
    axes = [(axis + 1) % 3, (axis + 2) % 3]
    xy = points[:, axes] - points[:, axis, None] * (normal[axes] / normal[axis])
    corners = np.flatnonzero(np.any(xy != np.roll(xy, 1, axis=0), axis=1))
    if len(corners) < 3:
        raise ValueError(f"{src}: zero-area polygon")
    turns = _check_polygon_edges(xy[corners], src)
    winding = np.sign(normal[axis])
    if bends is not None:
        unit = normal / abs(normal[axis])
        unit /= np.linalg.norm(unit)
        departure = np.max(np.abs((points - ordered.mean(axis=0)) @ unit))
        if departure > _POLYGON_EPS:
            bends.append((1, float(departure) * span * scale))
    if np.all(winding * turns >= 0):
        return _fan_faces(face)

    # Visit ears in the same order for cyclic shifts and either winding.
    # 始点の変更や向きの反転にかかわらず、同じ順番で耳を検査する。
    anchor = int(np.lexsort(vertices[corners].T[::-1])[0])
    remaining = np.roll(corners, -anchor).tolist()
    reverse = tuple(vertices[remaining[1]]) > tuple(vertices[remaining[-1]])
    if reverse:
        remaining[1:] = remaining[:0:-1]
        winding = -winding
    triangles = _clip_ears(xy, remaining, winding, src)
    if reverse:
        triangles = [(a, c, b) for a, b, c in triangles]
    if len(corners) < len(face):
        triangles = _restore_polygon_corners(triangles, corners, len(face))
    return face[np.asarray(triangles)]


def _fan_faces(faces):
    # Preserve the original index order and diagonal / 従来の添字順と対角線を保つ。
    triangles = np.empty((*faces.shape[:-1], faces.shape[-1] - 2, 3), np.int64)
    triangles[..., 0] = faces[..., :1]
    triangles[..., 1] = faces[..., 1:-1]
    triangles[..., 2] = faces[..., 2:]
    return triangles.reshape(-1, 3)


def _quad_diagonals(vertices, faces, bends):
    # The Newell normal is the cross product of the diagonals. A valid diagonal
    # splits the projected quad into two triangles with positive oriented areas.
    # 対角線の外積が Newell 法線。有効な対角線は投影を符号付き面積が正の三角形二つに分ける。
    a, b, c, d = vertices[faces.T]
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        b, c, diagonal = b - a, c - a, d - b
        normal = np.cross(c, diagonal)
        norm2 = np.einsum("ij,ij->i", normal, normal)
        dual = np.cross(normal, b)
        dot_abc = np.einsum("ij,ij->i", c, dual)
        dot_abd = np.einsum("ij,ij->i", diagonal, dual)
        extent2 = (np.einsum("ij,ij->i", b, b) + np.einsum("ij,ij->i", c, c)
                   + np.einsum("ij,ij->i", diagonal, diagonal))
        length = np.sqrt(norm2)
        margin = _POLYGON_EPS * extent2 * length
        limit = norm2 - margin
        ac = (dot_abc > margin) & (dot_abc < limit)
        bd = (dot_abd > margin) & (dot_abd < limit)
        flip = bd & ((dot_abc < -margin) | (dot_abc > norm2 + margin))
        valid = ac | flip
        if bends is not None:
            # Opposite corners have equal height because the normal is perpendicular
            # to both diagonals. The centroid lies halfway between those heights.
            # 法線は両対角線に垂直なので対頂点の高さは等しく、重心はその中間にある。
            height = 0.5 * np.abs(np.einsum("ij,ij->i", b, normal))
            bent = valid & (height > _POLYGON_EPS * length * np.sqrt(extent2))
            if np.any(bent):
                departure = height[bent] / length[bent]
                bends.append((len(departure), float(departure.max())))
    return flip, valid


def _check_triangle_area(V, F, src, indices=None):
    """Validate source triangles for in-memory readers and writers.
    メモリ上の読み書き用に入力三角形の面積を検査する。
    """
    tri = V[F]
    area2 = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    bad = np.flatnonzero(area2 == 0)
    if bad.size:
        i = bad[0] if indices is None else indices[bad[0]]
        raise ValueError(f"{src}: degenerate face at index {int(i)}")


def _finish_mesh(V, faces, src: str, *, notes=None, check_triangles=False):
    """Validate and triangulate faces / 頂点と面を検証し三角形に分割する。"""
    V = _finite_points(V, "vertices", src)
    bends = [] if notes is not None else None

    def check(face):
        if face.size:
            lo, hi = int(face.min()), int(face.max())
            if lo < 0 or hi >= len(V):
                raise ValueError(f"{src}: face index {hi if hi >= len(V) else lo} out of range for {len(V)} vertices")

    if isinstance(faces, np.ndarray) and faces.ndim == 2:
        faces = _integer_faces(faces, "faces", src)
        if faces.shape[1] < 3:
            raise ValueError(f"{src}: face with {faces.shape[1]} vertices (need >= 3)")
        check(faces)
    elif len(faces):
        faces = [_integer_faces(face, "faces", src) for face in faces]
        sizes = np.fromiter(map(len, faces), np.int64, len(faces))
        smallest = int(sizes.min())
        if smallest < 3:
            raise ValueError(f"{src}: face with {smallest} vertices (need >= 3)")
        if smallest == sizes.max():
            faces = np.asarray(faces, np.int64)
            check(faces)
    else:
        faces = np.empty((0, 3), np.int64)

    if isinstance(faces, np.ndarray) and faces.shape[1] == 3:
        if check_triangles:
            _check_triangle_area(V, faces, src)
        return V, faces
    if isinstance(faces, np.ndarray) and faces.shape[1] == 4:
        F = _fan_faces(faces).reshape(-1, 2, 3)
        # Bound the working set for vectorized quad tests / 四角形の一括検査の作業領域を制限する。
        block = 8192
        for begin in range(0, len(faces), block):
            batch = faces[begin:begin + block]
            output = F[begin:begin + block]
            flip, valid = _quad_diagonals(V, batch, bends)
            if np.any(flip):
                output[flip] = _fan_faces(batch[flip][:, [1, 2, 3, 0]]).reshape(-1, 2, 3)
            for row in np.flatnonzero(~valid):
                face = batch[row]
                output[row] = _triangulate_polygon(V[face], face, src, bends)
        F = F.reshape(-1, 3)
    else:
        triangles = []
        source_triangles, triangle_rows = [], []
        for face in faces:
            check(face)
            if len(face) == 3:
                if check_triangles:
                    source_triangles.append(face)
                    triangle_rows.append(len(triangles))
                triangles.append(face)
            else:
                triangles.extend(_triangulate_polygon(V[face], face, src, bends))
        if source_triangles:
            _check_triangle_area(V, np.asarray(source_triangles), src, triangle_rows)
        F = np.asarray(triangles, dtype=np.int64).reshape(-1, 3)
    if bends:
        count = sum(n for n, _ in bends)
        departure = max(d for _, d in bends)
        polygon = "polygon" if count == 1 else "polygons"
        notes.append(f"Triangulated {count} bent {polygon}. The maximum departure from a Newell plane "
                     f"through its polygon centroid was {departure:.9g} in the input coordinate units.")
    return V, F


def _weld(P: np.ndarray):
    """Per-corner triangle soup (3m, 3) -> shared (V, F) by exact coordinate match."""
    V, inv = np.unique(P, axis=0, return_inverse=True)
    return V.astype(np.float64), np.asarray(inv).ravel().reshape(-1, 3).astype(np.int64)


# ---- Wavefront OBJ --------------------------------------------------------- #
def _read_obj_vertices(raw: bytes, src: str):
    """``v`` records -> (V, C). Colours only when a line carries exactly 6 numbers
    (``x y z r g b``, the common vertex-colour extension); ``v x y z w`` keeps w
    out of the colours."""
    # ★2026-11-05 redteam I14: records are keyword + whitespace (any blanks, tabs included);
    # "v\t1 2 3" and "f\t1 2 3" used to be skipped because the test was startswith("v ").
    rows, widths = [], []
    for ln in _text(raw).splitlines():
        s = ln.strip()
        if not s or s[0] == "#":
            continue
        parts = s.split()
        if parts[0] != "v":
            continue
        if len(parts) < 4:
            raise ValueError("%s: OBJ 'v' record needs 3 coordinates, got %r" % (src, s[:60]))
        rows.append(parts[1:7])
        widths.append(len(parts) - 1)
    # OBJ declares no counts, so "not one v record" cannot be told from "not an OBJ":
    # fail closed rather than hand back an empty mesh for an arbitrary file.
    if not rows:
        raise ValueError("%s: no 'v' vertex records — not a Wavefront OBJ file?" % src)
    V = _floats([r[:3] for r in rows], "OBJ vertex", src)
    C = None
    if all(w == 6 for w in widths):
        C = np.clip(_floats([r[3:6] for r in rows], "OBJ vertex colour", src), 0.0, 1.0)
    return V, C


def _read_obj(raw: bytes, src: str, *, notes=None, check_triangles=False):
    V, _ = _read_obj_vertices(raw, src)
    nv_seen, seen, faces = 0, 0, []
    for ln in _text(raw).splitlines():
        s = ln.strip()
        if not s or s[0] == "#":
            continue
        keyword = s.split(None, 1)[0]
        if keyword == "v":
            seen += 1
            continue
        if keyword != "f":
            continue
        nv_seen = seen
        idx = []
        for tok in s.split()[1:]:
            first = tok.split("/")[0]
            if not first:
                raise ValueError("%s: OBJ face vertex %r has no vertex index" % (src, tok))
            i = _one_int(first, "OBJ face index", src)
            if i == 0:
                raise ValueError("%s: OBJ indices are 1-based, got 0" % src)
            idx.append(i - 1 if i > 0 else nv_seen + i)      # negative = relative, per spec
        if len(idx) < 3:
            raise ValueError("%s: OBJ face with %d vertices (need >= 3)" % (src, len(idx)))
        faces.append(np.asarray(idx, np.int64))
    return _finish_mesh(V, faces, src, notes=notes, check_triangles=check_triangles)


# ---- OFF ------------------------------------------------------------------- #
def _off_lines(raw: bytes) -> list:
    out = []
    for ln in _text(raw).splitlines():
        s = ln.split("#")[0].strip()
        if s:
            out.append(s)
    return out


def _read_off(raw: bytes, src: str, *, notes=None, check_triangles=False):
    lines = _off_lines(raw)
    if not lines:
        raise ValueError("%s: OFF file has no content" % src)
    head = lines[0].split()
    if head[0].upper() not in _OFF_MAGIC:
        raise ValueError("%s: not an OFF file — first line is %r, expected an 'OFF' magic"
                         % (src, lines[0][:40]))
    if len(head) >= 4:                       # counts on the magic line: "OFF 8 12 0"
        counts, li = head[1:4], 1
    else:
        if len(lines) < 2:
            raise ValueError("%s: OFF file ends before its counts line" % src)
        counts, li = lines[1].split(), 2
    if len(counts) < 3:
        raise ValueError("%s: OFF counts line needs 'nvert nface nedge', got %r"
                         % (src, " ".join(counts)))
    nv = _check_count(_one_int(counts[0], "OFF vertex count", src), "vertices", src)
    nf = _check_count(_one_int(counts[1], "OFF face count", src), "faces", src)
    if len(lines) < li + nv + nf:
        raise ValueError("%s: OFF declares %d vertices + %d faces but only %d data lines follow"
                         % (src, nv, nf, len(lines) - li))
    # ★2026-11-05 redteam I13: a "4" in the magic (Geomview "[ST][C][N][4]OFF") means every
    # vertex is homogeneous ``x y z w`` -- the point is (x/w, y/w, z/w). w used to be dropped
    # (4OFF "2 0 0 2" read as (2, 0, 0) instead of (1, 0, 0)).
    homogeneous = "4" in head[0]
    ncoord = 4 if homogeneous else 3
    vrows = []
    for i in range(nv):
        t = lines[li + i].split()
        if len(t) < ncoord:
            raise ValueError("%s: OFF vertex line %d has %d value(s), need %d"
                             % (src, i, len(t), ncoord))
        vrows.append(t[:ncoord])
    if not vrows:
        V = np.zeros((0, 3))
    elif homogeneous:
        H = _floats(vrows, "OFF homogeneous vertex", src)
        w = H[:, 3]
        if not np.all(np.isfinite(w)) or np.any(w == 0):
            bad = int(np.flatnonzero(~np.isfinite(w) | (w == 0))[0])
            raise ValueError("%s: 4OFF vertex %d has w = %r — a point at infinity has no position"
                             % (src, bad, float(w[bad])))
        V = H[:, :3] / w[:, None]
    else:
        V = _floats(vrows, "OFF vertex", src)
    faces = []
    for i in range(nf):
        t = lines[li + nv + i].split()
        k = _one_int(t[0], "OFF face size", src) if t else 0
        if k < 3:
            raise ValueError("%s: OFF face line %d declares %d vertices (need >= 3)"
                             % (src, i, k))
        if len(t) < k + 1:
            raise ValueError("%s: OFF face line %d declares %d indices but carries %d"
                             % (src, i, k, len(t) - 1))
        faces.append(_ints(t[1:k + 1], "OFF face index", src))
    return _finish_mesh(V, faces, src, notes=notes, check_triangles=check_triangles)


# ---- STL (binary + ASCII) --------------------------------------------------- #
_STL_DTYPE = np.dtype([("normal", "<f4", (3,)), ("v", "<f4", (3, 3)), ("attr", "<u2")])


def _read_stl(raw: bytes, src: str):
    head = raw[:5].lower()
    probe = raw[:4096].lower()
    # A binary STL whose 80-byte header happens to start with "solid" (some
    # exporters write one) is recognised by its exact size 84 + 50*n first.
    if len(raw) >= 84:
        n_tri = int(np.frombuffer(raw, "<u4", count=1, offset=80)[0])
        if 84 + _STL_DTYPE.itemsize * n_tri == len(raw):
            return _read_stl_binary(raw, src)
    if head == b"solid" and b"facet" in probe:
        return _read_stl_ascii(raw, src)
    if len(raw) < 84:
        raise ValueError("%s: %d bytes is neither a binary STL (needs an 80-byte header + "
                         "4-byte triangle count) nor an ASCII STL ('solid' + 'facet' records)"
                         % (src, len(raw)))
    return _read_stl_binary(raw, src)


def _read_stl_ascii(raw: bytes, src: str):
    toks = _text(raw).split()
    rows, i, n, last = [], 0, len(toks), 0
    while i < n:
        if toks[i] == "vertex":
            if i + 3 >= n:
                raise ValueError("%s: ASCII STL ends inside a 'vertex' record" % src)
            rows.append(toks[i + 1:i + 4])
            i += 4
            last = i
        else:
            i += 1
    if not rows:
        raise ValueError("%s: ASCII STL has no 'vertex' records" % src)
    if not any(t.lower() == "endsolid" for t in toks[last:]):
        raise ValueError("%s: ASCII STL ends after %d triangles without 'endsolid'; the file is cut off" % (src, len(rows) // 3))
    if len(rows) % 3:
        raise ValueError("%s: ASCII STL has %d vertex records, not a multiple of 3"
                         % (src, len(rows)))
    _check_count(len(rows) // 3, "triangles", src)
    P = _finite_points(_floats(rows, "STL vertex", src), "vertices", src)
    V, F = _weld(P)
    return _finish_mesh(V, F, src)


def _read_stl_binary(raw: bytes, src: str):
    n = int(np.frombuffer(raw, "<u4", count=1, offset=80)[0])       # spec: little-endian
    _check_count(n, "triangles", src)
    need = 84 + _STL_DTYPE.itemsize * n
    if need > len(raw):
        raise ValueError("%s: binary STL header declares %d triangles (%d bytes) but the "
                         "file holds %d bytes" % (src, n, need, len(raw)))
    if n == 0:
        return np.zeros((0, 3), np.float64), np.zeros((0, 3), np.int64)
    tri = np.frombuffer(raw, _STL_DTYPE, count=n, offset=84)
    P = _finite_points(tri["v"].astype(np.float64).reshape(-1, 3), "vertices", src)
    V, F = _weld(P)
    return _finish_mesh(V, F, src)


# ---- PLY ------------------------------------------------------------------- #
def _ply_header(raw: bytes, src: str):
    """-> (format, elements, data_offset). Elements keep their declared property
    list so the body reader knows the exact byte / token layout."""
    if not raw.startswith(b"ply"):
        raise ValueError("%s: not a PLY file — missing the 'ply' magic" % src)
    # ★ match the whole line: a comment that merely mentions end_header used to
    #   end the header there and shift the binary body (silent garbage).
    m = re.search(rb"(?m)^[ \t]*end_header[ \t]*\r?$", raw)
    if m is None:
        raise ValueError("%s: PLY header has no 'end_header' line" % src)
    end = m.start()
    nl = raw.find(b"\n", end)
    if nl < 0:
        raise ValueError("%s: PLY 'end_header' line is not terminated" % src)
    fmt, elements = None, []
    for ln in raw[:end].decode("ascii", "replace").splitlines():
        parts = ln.split()
        if not parts:
            continue
        key = parts[0]
        if key == "format":
            if len(parts) < 2:
                raise ValueError("%s: PLY 'format' line is incomplete" % src)
            fmt = parts[1]
        elif key == "element":
            if len(parts) < 3:
                raise ValueError("%s: PLY 'element' line is incomplete" % src)
            cnt = _check_count(_one_int(parts[2], "PLY element count", src),
                               "%r elements" % parts[1], src)
            elements.append({"name": parts[1], "count": cnt, "props": []})
        elif key == "property":
            if not elements:
                raise ValueError("%s: PLY 'property' before any 'element'" % src)
            if len(parts) >= 2 and parts[1] == "list":
                if len(parts) < 5:
                    raise ValueError("%s: PLY list property is incomplete: %r" % (src, ln[:60]))
                if parts[2] not in _PLY_TYPES or parts[3] not in _PLY_TYPES:
                    raise ValueError("%s: unsupported PLY property type in %r" % (src, ln[:60]))
                elements[-1]["props"].append({"kind": "list", "count_type": parts[2],
                                              "type": parts[3], "name": parts[4]})
            else:
                if len(parts) < 3:
                    raise ValueError("%s: PLY property is incomplete: %r" % (src, ln[:60]))
                if parts[1] not in _PLY_TYPES:
                    raise ValueError("%s: unsupported PLY property type %r" % (src, parts[1]))
                elements[-1]["props"].append({"kind": "scalar", "type": parts[1],
                                              "name": parts[2]})
    if fmt not in ("ascii", "binary_little_endian", "binary_big_endian"):
        raise ValueError("%s: unsupported PLY format %r (want ascii / binary_little_endian "
                         "/ binary_big_endian)" % (src, fmt))
    return fmt, elements, nl + 1


def _ply_ascii(elements, text: str, src: str, keep=None) -> dict:
    toks = text.split()
    pos, out = 0, {}
    for el in elements:
        n, props = el["count"], el["props"]
        allowed = None if keep is None else keep.get(el["name"], ())
        sc, li = {}, {}
        if props and all(p["kind"] == "scalar" for p in props):
            k, need = len(props), n * len(props)
            if pos + need > len(toks):
                raise ValueError("%s: PLY element %r declares %d rows (%d values) but only "
                                 "%d values remain" % (src, el["name"], n, need, len(toks) - pos))
            if allowed is None or all(p["name"] in allowed for p in props):
                block = _floats(toks[pos:pos + need], "PLY %r data" % el["name"], src).reshape(n, k)
                sc.update((p["name"], block[:, j]) for j, p in enumerate(props))
            else:
                for j, p in enumerate(props):
                    if p["name"] in allowed:
                        sc[p["name"]] = _floats(toks[pos + j:pos + need:k], "PLY %r" % p["name"], src)
            pos += need
        else:
            for p in props:
                if allowed is None or p["name"] in allowed:
                    (sc if p["kind"] == "scalar" else li)[p["name"]] = (
                        np.zeros(n, np.float64) if p["kind"] == "scalar" else [])
            for i in range(n):
                for p in props:
                    if pos >= len(toks):
                        raise ValueError("%s: PLY element %r ends after %d of %d rows"
                                         % (src, el["name"], i, n))
                    if p["kind"] == "scalar":
                        if p["name"] in sc:
                            sc[p["name"]][i] = _floats([toks[pos]], "PLY %r" % p["name"], src)[0]
                        pos += 1
                    else:
                        c = _one_int(toks[pos], "PLY list length", src)
                        pos += 1
                        if c < 0 or pos + c > len(toks):
                            raise ValueError("%s: PLY list of length %d at row %d runs past the "
                                             "end of the file" % (src, c, i))
                        if p["name"] in li:
                            li[p["name"]].append(_ints(toks[pos:pos + c], "PLY list value", src))
                        pos += c
        out[el["name"]] = {"scalars": sc, "lists": li, "count": n,
                           "types": {p["name"]: p["type"] for p in props}}
    return out


def _ply_binary(elements, raw: bytes, offset: int, endian: str, src: str, keep=None, *, view_xyz=False) -> dict:
    out, total = {}, len(raw)
    for el in elements:
        n, props = el["count"], el["props"]
        allowed = None if keep is None else keep.get(el["name"], ())
        sc, li = {}, {}
        if props and all(p["kind"] == "scalar" for p in props):
            dt = np.dtype([("f%d" % j, endian + _PLY_TYPES[p["type"]])
                           for j, p in enumerate(props)])
            need = dt.itemsize * n
            if offset + need > total:
                raise ValueError("%s: PLY element %r declares %d rows (%d bytes) but only %d "
                                 "bytes remain" % (src, el["name"], n, need, total - offset))
            arr = np.frombuffer(raw, dt, count=n, offset=offset)
            offset += need
            for j, p in enumerate(props):
                if allowed is None or p["name"] in allowed:
                    # Mesh readers copy these columns together in _ply_xyz.
                    # メッシュの座標列は _ply_xyz でまとめてコピーする。
                    copy = not (view_xyz and el["name"] == "vertex" and p["name"] in ("x", "y", "z"))
                    sc[p["name"]] = arr["f%d" % j].astype(np.float64, copy=copy)
        elif (len(props) == 1 and props[0]["kind"] == "list" and n > 0
              and (allowed is None or props[0]["name"] in allowed)):
            p = props[0]
            ct, vt = endian + _PLY_TYPES[p["count_type"]], endian + _PLY_TYPES[p["type"]]
            csz = np.dtype(ct).itemsize
            if offset + csz > total:
                raise ValueError("%s: PLY element %r declares %d rows but the data ends at the "
                                 "first length field" % (src, el["name"], n))
            k = int(np.frombuffer(raw, ct, count=1, offset=offset)[0])
            if k < 0:
                raise ValueError("%s: PLY negative list length (%d)" % (src, k))
            uniform = False
            if k >= 1 and offset + (csz + np.dtype(vt).itemsize * k) * n <= total:
                dt = np.dtype([("n", ct), ("v", vt, (k,))])
                arr = np.frombuffer(raw, dt, count=n, offset=offset)
                if bool(np.all(arr["n"] == k)):                    # every row has k entries
                    li[p["name"]] = arr["v"].astype(np.int64)      # (n, k) — fast path
                    offset += dt.itemsize * n
                    uniform = True
            if not uniform:
                offset, li[p["name"]] = _ply_binary_lists(raw, offset, n, ct, vt, el, src)
        else:
            rows = {p["name"]: (np.zeros(n, np.float64) if p["kind"] == "scalar" else [])
                    for p in props if allowed is None or p["name"] in allowed}
            for i in range(n):
                for p in props:
                    if p["kind"] == "scalar":
                        dt = np.dtype(endian + _PLY_TYPES[p["type"]])
                        if offset + dt.itemsize > total:
                            raise ValueError("%s: PLY element %r ends after %d of %d rows"
                                             % (src, el["name"], i, n))
                        if p["name"] in rows:
                            rows[p["name"]][i] = float(np.frombuffer(raw, dt, count=1, offset=offset)[0])
                        offset += dt.itemsize
                    else:
                        ct = np.dtype(endian + _PLY_TYPES[p["count_type"]])
                        vt = np.dtype(endian + _PLY_TYPES[p["type"]])
                        if offset + ct.itemsize > total:
                            raise ValueError("%s: PLY element %r ends after %d of %d rows"
                                             % (src, el["name"], i, n))
                        c = int(np.frombuffer(raw, ct, count=1, offset=offset)[0])
                        offset += ct.itemsize
                        if c < 0 or offset + c * vt.itemsize > total:
                            raise ValueError("%s: PLY list of length %d at row %d runs past the "
                                             "end of the file" % (src, c, i))
                        if p["name"] in rows:
                            rows[p["name"]].append(np.frombuffer(raw, vt, count=c, offset=offset).astype(np.int64))
                        offset += c * vt.itemsize
            for p in props:
                if p["name"] in rows:
                    (sc if p["kind"] == "scalar" else li)[p["name"]] = rows[p["name"]]
        out[el["name"]] = {"scalars": sc, "lists": li, "count": n,
                           "types": {p["name"]: p["type"] for p in props}}
    return out


def _ply_binary_lists(raw: bytes, offset: int, n: int, ct: str, vt: str, el, src: str):
    """Ragged binary list element (faces of mixed degree) — sequential fallback."""
    cdt, vdt, total, out = np.dtype(ct), np.dtype(vt), len(raw), []
    for i in range(n):
        if offset + cdt.itemsize > total:
            raise ValueError("%s: PLY element %r ends after %d of %d rows"
                             % (src, el["name"], i, n))
        c = int(np.frombuffer(raw, cdt, count=1, offset=offset)[0])
        offset += cdt.itemsize
        if c < 0 or offset + c * vdt.itemsize > total:
            raise ValueError("%s: PLY list of length %d at row %d runs past the end of the file"
                             % (src, c, i))
        out.append(np.frombuffer(raw, vdt, count=c, offset=offset).astype(np.int64))
        offset += c * vdt.itemsize
    return offset, out


def _ply_data(raw: bytes, src: str, *, header=None, keep=None, view_xyz=False) -> dict:
    fmt, elements, offset = _ply_header(raw, src) if header is None else header
    if fmt == "ascii":
        return _ply_ascii(elements, raw[offset:].decode("utf-8", "replace"), src, keep)
    endian = "<" if fmt == "binary_little_endian" else ">"
    return _ply_binary(elements, raw, offset, endian, src, keep, view_xyz=view_xyz)


def _ply_xyz(el, src: str) -> np.ndarray:
    sc = el["scalars"]
    missing = [c for c in ("x", "y", "z") if c not in sc]
    if missing:
        raise ValueError("%s: PLY vertex element lacks propert%s %s"
                         % (src, "y" if len(missing) == 1 else "ies", ", ".join(missing)))
    return np.column_stack([sc["x"], sc["y"], sc["z"]]).astype(np.float64)


def _ply_rgb(el):
    """RGB in [0, 1] from whichever colour naming the file uses, else None.
    Integer channels are divided by their dtype maximum; float channels are
    assumed already normalised and clipped."""
    sc, types = el["scalars"], el["types"]
    for trio in (("red", "green", "blue"), ("r", "g", "b"),
                 ("diffuse_red", "diffuse_green", "diffuse_blue")):
        if all(c in sc for c in trio):
            C = np.column_stack([sc[c] for c in trio]).astype(np.float64)
            dt = np.dtype(_PLY_TYPES.get(types.get(trio[0], "uchar"), "u1"))
            if dt.kind in "iu":
                C = C / float(np.iinfo(dt).max)
            return np.clip(C, 0.0, 1.0)
    return None


def _read_ply_mesh(raw: bytes, src: str, *, omitted=None, notes=None):
    index_names = ("vertex_indices", "vertex_index", "vertex-indices")
    if omitted is None:
        data = _ply_data(raw, src, view_xyz=True)
    else:
        header = _ply_header(raw, src)
        keep = {"vertex": ("x", "y", "z"), "face": ()}
        for element in header[1]:
            name = element["name"]
            if name not in keep:
                omitted.append(name)
                continue
            if name == "face":
                lists = {p["name"]: p for p in element["props"] if p["kind"] == "list"}
                index = next((lists[k] for k in index_names if k in lists), None)
                if index is not None:
                    if any(_PLY_TYPES[index[k]][0] not in "iu" for k in ("count_type", "type")):
                        raise ValueError(f"{src}: PLY face list lengths and indices require integer types")
                    keep[name] = (index["name"],)
            omitted.extend(f"{name}.{p['name']}" for p in element["props"] if p["name"] not in keep[name])
        data = _ply_data(raw, src, header=header, keep=keep, view_xyz=True)
    if "vertex" not in data:
        raise ValueError("%s: PLY has no 'vertex' element" % src)
    V = _ply_xyz(data["vertex"], src)
    faces = np.zeros((0, 3), np.int64)
    face = data.get("face")
    if face is not None and face["count"]:
        for key in index_names:
            if key in face["lists"]:
                faces = face["lists"][key]
                break
        else:
            if face["lists"]:
                faces = next(iter(face["lists"].values()))
            else:
                raise ValueError("%s: PLY 'face' element has no vertex-index list property" % src)
    return _finish_mesh(V, faces, src, notes=notes)


_TOLD_LEFT_OUT: set = set()


def _tell_left_out(op: str, names) -> None:
    """Say once per function and set of names that a file holds values which *op* does not return."""
    names = tuple(names)
    if names and (op, names) not in _TOLD_LEFT_OUT:
        _TOLD_LEFT_OUT.add((op, names))
        import warnings
        warnings.warn("%s: the file also holds %s%s, which are not returned; cloud_read returns every value"
                      % (op, ", ".join(names[:8]), " and %d more" % (len(names) - 8) if len(names) > 8 else ""),
                      stacklevel=4)


_POINT_COLUMNS = frozenset(("x", "y", "z", "r", "g", "b", "red", "green", "blue", "diffuse_red", "diffuse_green",
                            "diffuse_blue", "rgb", "rgba", "_"))


def _read_ply_points(raw: bytes, src: str):
    data = _ply_data(raw, src)
    if "vertex" not in data:
        raise ValueError("%s: PLY has no 'vertex' element" % src)
    out = _ply_xyz(data["vertex"], src), _ply_rgb(data["vertex"])
    _tell_left_out("read_points", [c for c in data["vertex"]["scalars"] if c not in _POINT_COLUMNS])
    return out


# ---- XYZ / PCD (points only) ------------------------------------------------ #
def _read_xyz(raw: bytes, src: str):
    """Plain text ``x y z [r g b]``, one point per line (``#`` starts a comment)."""
    rows = []
    comma_lines = plain_lines = comment_lines = 0
    for i, ln in enumerate(_text(raw).splitlines()):
        s = ln.split("#")[0].strip()
        if not s:
            comment_lines += ln.strip().startswith("#")
            continue
        if "," in s:
            # ★ A comma is a column separator only when it is the ONLY one on the
            #   line. "1,5 2,5 3,5" (decimal commas, European locale) used to be
            #   re-split into 6 columns and read as xyz + colour (silently wrong).
            toks = [t.strip() for t in s.split(",")]
            if any((not t) or len(t.split()) != 1 for t in toks):
                raise ValueError("%s: XYZ line %d mixes ',' with whitespace (decimal commas?) "
                                 "— use '.' as the decimal mark and one separator" % (src, i + 1))
            comma_lines += 1
            rows.append(toks)
        else:
            plain_lines += 1
            rows.append(s.split())
    if comma_lines and plain_lines:
        raise ValueError("%s: XYZ file mixes comma-separated and whitespace-separated lines"
                         % src)
    if not rows:
        # ★2026-11-05 redteam I26: write_points writes a 0-point cloud as a header comment
        # ("# 0 points ..."), and that file must read back as a (0, 3) cloud. A file with no
        # comment and no data (only blanks) is still refused -- it is not a point cloud.
        if comment_lines:
            return np.zeros((0, 3), np.float64), None
        raise ValueError("%s: XYZ file has no data lines" % src)
    _check_count(len(rows), "points", src)
    w = len(rows[0])
    if w < 3:
        raise ValueError("%s: XYZ needs at least 3 columns (x y z), first line has %d"
                         % (src, w))
    bad = next((i for i, r in enumerate(rows) if len(r) != w), None)
    if bad is not None:
        raise ValueError("%s: XYZ line %d has %d columns, expected %d — the file is not a "
                         "uniform 'x y z [r g b]' table" % (src, bad, len(rows[bad]), w))
    A = _floats(rows, "XYZ row", src).reshape(len(rows), w)
    C = None
    if w >= 6:
        C = A[:, 3:6]
        if np.isfinite(C).all() and C.max() > 1.0:       # 0..255 convention
            C = C / 255.0
        C = np.clip(C, 0.0, 1.0)
    return A[:, :3], C


def _pcd_header(raw: bytes, src: str):
    """Parse the ASCII PCD header -> ``(hdr, data_offset)``. The header is ASCII
    even for a binary body, so it is scanned byte-line by byte-line and the byte
    offset just past the ``DATA`` line's newline is returned for the binary readers
    (PCL, *The PCD (Point Cloud Data) file format*)."""
    fields = types = sizes = counts = None
    npts = width = height = data = None
    offset, pos, n = 0, 0, len(raw)
    while pos < n:
        nl = raw.find(b"\n", pos)
        end, nxt = (n, n) if nl < 0 else (nl, nl + 1)
        s = raw[pos:end].decode("ascii", "replace").strip()
        pos = nxt
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        key = parts[0].upper()
        if key == "FIELDS":
            fields = parts[1:]
        elif key == "SIZE":
            sizes = parts[1:]
        elif key == "TYPE":
            types = parts[1:]
        elif key == "COUNT":
            counts = parts[1:]
        elif key == "WIDTH":
            width = _one_int(parts[1], "PCD WIDTH", src) if len(parts) > 1 else None
        elif key == "HEIGHT":
            height = _one_int(parts[1], "PCD HEIGHT", src) if len(parts) > 1 else None
        elif key == "POINTS":
            npts = _one_int(parts[1], "PCD POINTS", src) if len(parts) > 1 else None
        elif key == "DATA":
            data = parts[1].lower() if len(parts) > 1 else ""
            offset = nxt
            break
    if data is None:
        raise ValueError("%s: no PCD 'DATA' line — not a PCD file?" % src)
    if npts is None and width is not None and height is not None:
        npts = width * height
    hdr = {"fields": fields, "types": types, "sizes": sizes, "counts": counts,
           "npts": npts, "width": width, "height": height, "data": data,
           "low": [f.lower() for f in fields] if fields else []}
    return hdr, offset


def _pcd_check_layout(hdr: dict, src: str) -> None:
    """Constraints shared by every PCD body encoding."""
    if not hdr["fields"]:
        raise ValueError("%s: PCD header has no 'FIELDS' line" % src)
    counts = hdr["counts"]
    if counts is not None and any(c != "1" for c in counts):
        raise ValueError("%s: PCD COUNT != 1 per field is not supported (got %r)"
                         % (src, " ".join(counts)))


def _pcd_np_type(tc: str, sz, src: str) -> str:
    """PCD ``(TYPE, SIZE)`` -> a little-endian numpy dtype string. PCD binary is
    written in the host byte order, which is little-endian on every platform PCL
    targets; that is what is honoured here."""
    kind = _PCD_KIND.get(str(tc).upper())
    if kind is None:
        raise ValueError("%s: unsupported PCD TYPE %r (want F, I or U)" % (src, tc))
    try:
        s = int(sz)
    except (ValueError, TypeError):
        raise ValueError("%s: malformed PCD SIZE %r" % (src, sz)) from None
    if kind == "f" and s not in (4, 8):
        raise ValueError("%s: PCD float SIZE %d unsupported (want 4 or 8)" % (src, s))
    if kind in "iu" and s not in (1, 2, 4, 8):
        raise ValueError("%s: PCD %s SIZE %d unsupported (want 1/2/4/8)"
                         % (src, "int" if kind == "i" else "uint", s))
    return "<%s%d" % (kind, s)


def _pcd_binary_layout(hdr: dict, src: str):
    """Validate + return the per-field numpy dtype strings for a binary PCD."""
    fields, types, sizes = hdr["fields"], hdr["types"], hdr["sizes"]
    if types is None or sizes is None:
        raise ValueError("%s: binary PCD needs both SIZE and TYPE header lines" % src)
    if not (len(fields) == len(sizes) == len(types)):
        raise ValueError("%s: PCD FIELDS/SIZE/TYPE lengths differ (%d/%d/%d)"
                         % (src, len(fields), len(sizes), len(types)))
    if hdr["npts"] is None:
        raise ValueError("%s: binary PCD needs a POINTS or WIDTH*HEIGHT count" % src)
    return [_pcd_np_type(types[j], sizes[j], src) for j in range(len(fields))]


def _pcd_extract(col: dict, hdr: dict, src: str):
    """Column dict (field name -> 1-D array) -> ``(P, C)``. ``x/y/z`` build the
    cloud; colours come from ``r/g/b``, ``red/green/blue`` (0..255) or a packed
    ``rgb``/``rgba`` field, exactly as the ASCII path always has. Non-xyz/rgb
    fields (intensity, normals, curvature, ...) are dropped."""
    low, types = hdr["low"], hdr["types"]
    for axis in ("x", "y", "z"):
        if axis not in col:
            raise ValueError("%s: PCD FIELDS %r has no %r field"
                             % (src, " ".join(hdr["fields"]), axis))
    P = np.column_stack([col[a].astype(np.float64) for a in ("x", "y", "z")])
    C = None
    for trio in (("r", "g", "b"), ("red", "green", "blue")):
        if all(c in col for c in trio):
            C = np.clip(np.column_stack([col[c].astype(np.float64) for c in trio])
                        / 255.0, 0.0, 1.0)
            break
    if C is None and ("rgb" in col or "rgba" in col):
        name = "rgb" if "rgb" in col else "rgba"
        j = low.index(name)
        kind = (types[j].upper() if types is not None and j < len(types) else "F")
        vals = col[name]
        packed = (vals.astype(np.float32).view(np.uint32) if kind == "F"
                  else vals.astype(np.int64).astype(np.uint32))
        C = np.clip(np.column_stack([(packed >> 16) & 255, (packed >> 8) & 255,
                                     packed & 255]).astype(np.float64) / 255.0, 0.0, 1.0)
    return P, C


def _read_pcd(raw: bytes, src: str):
    """PCD (Point Cloud Library file format), all three encodings:

      * ``ascii`` — whitespace ``FIELDS`` values, one point per line.
      * ``binary`` — packed little-endian records (array-of-structures).
      * ``binary_compressed`` — LZF-compressed, structure-of-arrays layout.

    Only the ``x/y/z`` (and ``r/g/b`` / packed ``rgb``) fields are returned;
    ``COUNT != 1`` is refused. Fields are read with the declared ``SIZE``/``TYPE``.
    """
    hdr, offset = _pcd_header(raw, src)
    _pcd_check_layout(hdr, src)
    data = hdr["data"]
    if data == "ascii":
        return _read_pcd_ascii(raw, offset, hdr, src)
    if data == "binary":
        return _read_pcd_binary(raw, offset, hdr, src)
    if data == "binary_compressed":
        return _read_pcd_binary_compressed(raw, offset, hdr, src)
    raise ValueError("%s: PCD DATA %r is not supported — want 'ascii', 'binary' or "
                     "'binary_compressed'" % (src, data))


def _read_pcd_ascii(raw: bytes, offset: int, hdr: dict, src: str):
    fields, npts = hdr["fields"], hdr["npts"]
    rows = []
    for ln in raw[offset:].decode("utf-8", "replace").splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        rows.append(s.split())
    if npts is None:
        npts = len(rows)
    _check_count(npts, "points", src)
    if len(rows) < npts:
        raise ValueError("%s: PCD declares %d points but only %d data rows follow"
                         % (src, npts, len(rows)))
    rows = rows[:npts]
    nf = len(fields)
    bad = next((i for i, r in enumerate(rows) if len(r) != nf), None)
    if bad is not None:
        raise ValueError("%s: PCD row %d has %d values, expected %d (one per FIELD)"
                         % (src, bad, len(rows[bad]), nf))
    A = _floats(rows, "PCD row", src).reshape(npts, nf) if npts else np.zeros((0, nf))
    col = {hdr["low"][j]: A[:, j] for j in range(nf)}
    return _pcd_extract(col, hdr, src)


def _read_pcd_binary(raw: bytes, offset: int, hdr: dict, src: str):
    formats = _pcd_binary_layout(hdr, src)
    npts = _check_count(int(hdr["npts"]), "points", src)
    dt = np.dtype([("f%d" % j, formats[j]) for j in range(len(formats))])
    need = dt.itemsize * npts
    if offset + need > len(raw):
        raise ValueError("%s: binary PCD declares %d points (%d bytes) but only %d bytes "
                         "follow the header" % (src, npts, need, len(raw) - offset))
    if npts == 0:
        col = {hdr["low"][j]: np.zeros(0, formats[j]) for j in range(len(formats))}
    else:
        arr = np.frombuffer(raw, dt, count=npts, offset=offset)
        col = {hdr["low"][j]: arr["f%d" % j] for j in range(len(formats))}
    return _pcd_extract(col, hdr, src)


def _read_pcd_binary_compressed(raw: bytes, offset: int, hdr: dict, src: str):
    formats = _pcd_binary_layout(hdr, src)
    npts = _check_count(int(hdr["npts"]), "points", src)
    if offset + 8 > len(raw):
        raise ValueError("%s: binary_compressed PCD ends before its 8-byte size header" % src)
    csize, usize = (int(v) for v in np.frombuffer(raw, "<u4", count=2, offset=offset))
    body = offset + 8
    if csize > len(raw) - body:
        raise ValueError("%s: binary_compressed PCD declares %d compressed bytes but only %d "
                         "follow" % (src, csize, len(raw) - body))
    sizes = [np.dtype(f).itemsize for f in formats]
    expect = int(np.sum(sizes)) * npts
    if usize != expect:
        raise ValueError("%s: binary_compressed PCD uncompressed size %d != %d "
                         "(fields x points)" % (src, usize, expect))
    if usize > MAX_FILE_BYTES:
        raise ValueError("%s: binary_compressed PCD uncompressed size %d over the %d-byte cap "
                         "(mesh.MAX_FILE_BYTES)" % (src, usize, MAX_FILE_BYTES))
    buf = _lzf_decompress(raw[body:body + csize], usize, src)
    # binary_compressed is structure-of-arrays: every point's field 0, then every
    # point's field 1, ... — the transpose of the packed binary record layout.
    col, off = {}, 0
    for j, fmt in enumerate(formats):
        col[hdr["low"][j]] = (np.frombuffer(buf, fmt, count=npts, offset=off)
                              if npts else np.zeros(0, fmt))
        off += sizes[j] * npts
    return _pcd_extract(col, hdr, src)


def _lzf_decompress(data: bytes, expected_len: int, src: str) -> bytes:
    """Decompress an LZF stream (Marc Lehmann's *liblzf*, the codec PCL uses for
    ``binary_compressed`` PCD). Pure-Python and bounds-checked: a control byte
    ``< 32`` is a literal run of ``ctrl+1`` bytes; otherwise it is a back-reference
    whose length is ``(ctrl >> 5) + 2`` (extended by one byte when the field is 7)
    at distance ``((ctrl & 0x1f) << 8) + next + 1``. Every offset is validated
    against the output produced so far, and the total is capped at *expected_len*,
    so a malformed stream raises ``ValueError`` rather than looping or over-reading.

    Runs and back-references are copied by slice (one Python step per control byte)."""
    out = bytearray()
    ip, n = 0, len(data)
    while ip < n:
        ctrl = data[ip]
        ip += 1
        if ctrl < 32:                                   # literal run
            run = ctrl + 1
            if ip + run > n:
                raise ValueError("%s: LZF literal run runs past the compressed data" % src)
            out += data[ip:ip + run]
            ip += run
        else:                                           # back reference
            length = ctrl >> 5
            if length == 7:
                if ip >= n:
                    raise ValueError("%s: LZF stream truncated in an extended length" % src)
                length += data[ip]
                ip += 1
            if ip >= n:
                raise ValueError("%s: LZF stream truncated in a back-reference" % src)
            ref = len(out) - ((ctrl & 0x1f) << 8) - 1 - data[ip]
            ip += 1
            if ref < 0:
                raise ValueError("%s: LZF back-reference points before the output start" % src)
            length += 2                                 # min match length is 3
            chunk = out[ref:ref + length]
            if len(chunk) < length:                     # it runs into what it writes: the piece repeats
                chunk = (bytes(chunk) * (length // len(chunk) + 1))[:length]
            out += chunk
        if len(out) > expected_len:
            raise ValueError("%s: LZF output exceeds the declared uncompressed size (%d)"
                             % (src, expected_len))
    if len(out) != expected_len:
        raise ValueError("%s: LZF decompressed to %d bytes, header declared %d"
                         % (src, len(out), expected_len))
    return bytes(out)


# ---- NPY / NPZ (points only) ------------------------------------------------ #
def _points_from_array(A, src: str, what: str = "array"):
    """An in-memory array -> ``(P, C)``: an ``(N, 3)`` cloud, or ``(N, 6)`` as
    ``xyz`` + ``rgb`` (a colour column whose maximum exceeds 1 is read as 0..255,
    matching the ``.xyz`` convention; values already in ``[0, 1]`` are kept exactly
    so a ``write_points`` round-trip is lossless)."""
    A = np.asarray(A)
    if A.ndim != 2 or A.shape[1] not in (3, 6):
        raise ValueError("%s: %s must be (N, 3) xyz or (N, 6) xyz+rgb, got shape %r"
                         % (src, what, (A.shape,)))
    _check_count(A.shape[0], "points", src)
    P = A[:, :3].astype(np.float64)
    C = None
    if A.shape[1] == 6:
        C = A[:, 3:6].astype(np.float64)
        if C.size and np.isfinite(C).all() and C.max() > 1.0:
            C = C / 255.0
        C = np.clip(C, 0.0, 1.0)
    return P, C


def _read_npy(raw: bytes, src: str):
    """A ``.npy`` array (NumPy's public NPY format). Loaded with
    ``allow_pickle=False`` so an untrusted file cannot smuggle a pickle."""
    try:
        A = np.load(io.BytesIO(raw), allow_pickle=False)
    except Exception as e:                              # noqa: BLE001 — untrusted input
        raise ValueError("%s: not a readable .npy array (%s)" % (src, e)) from None
    return _points_from_array(A, src, ".npy array")


def _read_npz(raw: bytes, src: str):
    """A ``.npz`` archive. The primary cloud is the ``xyz`` key, else ``points``,
    else the sole array; an optional ``colors`` (or ``rgb``) key supplies separate
    colours when the primary array is ``(N, 3)``. ``allow_pickle=False`` throughout."""
    try:
        z = np.load(io.BytesIO(raw), allow_pickle=False)
    except Exception as e:                              # noqa: BLE001 — untrusted input
        raise ValueError("%s: not a readable .npz archive (%s)" % (src, e)) from None
    try:
        keys = list(z.keys())

        def _pick(names):
            for k in names:
                if k in keys:
                    return np.asarray(z[k])
            return None

        A = _pick(("xyz", "points"))
        if A is None:
            if len(keys) == 1:
                A = np.asarray(z[keys[0]])
            else:
                raise ValueError("%s: .npz holds %d arrays %r — need a sole array or an "
                                 "'xyz'/'points' key" % (src, len(keys), keys))
        Csep = _pick(("colors", "rgb"))
    finally:
        z.close()
    P, C = _points_from_array(A, src, ".npz array")
    if Csep is not None and C is None:
        Csep = np.asarray(Csep, np.float64)
        if Csep.ndim != 2 or Csep.shape != (P.shape[0], 3):
            raise ValueError("%s: .npz colours have shape %r, need (%d, 3)"
                             % (src, (Csep.shape,), P.shape[0]))
        if Csep.size and np.isfinite(Csep).all() and Csep.max() > 1.0:
            Csep = Csep / 255.0
        C = np.clip(Csep, 0.0, 1.0)
    return P, C


# ---- public readers --------------------------------------------------------- #
def read_mesh(path: str):
    """Read a triangle mesh -> ``(V, F)``: vertices (nv, 3) float64 and triangle
    indices (nf, 3) int64.

    The format comes from the extension (``.obj``, ``.stl``, ``.ply``, ``.off``, ``.step``, ``.stp``).
    STEP uses :func:`cadstress.cad_read_step` and returns vertices in millimetres.
    A warning identifies the reader. The real distance from the CAD surface can exceed
    the tessellation target. Use ``cad_read_step`` for part names, placements and diagnostics.
    STEP の座標は mm 単位で、リーダー名を警告として表示する。CAD 曲面からの実距離は分割の目標値を超えることがある。
    部品名、配置、診断は ``cad_read_step`` で取得できる。
    STL and PLY additionally sniff **binary vs ASCII** from the header/content and
    honour the declared endianness. Polygons are triangulated in the projection
    along their Newell normal, preserving winding and retaining the original fan
    for convex projections. A bent polygon's 3-D area can depend on the chosen
    diagonals. A crossing or zero-area projection raises ``ValueError``.
    Newell 法線に沿った投影で向きを保って三角形に分割し、投影が凸なら従来の扇形分割を使う。
    曲がった面の三次元面積は対角線の選択に依存し得る。投影に交差がある場合や面積がない場合は拒否する。
    STL has no vertex sharing, so its per-triangle corners are
    welded on exact coordinate equality (8 vertices for a cube, not 36).

    Raises ``ValueError`` on a malformed header, a declared count that does not
    fit the file, an out-of-range face index, or a NaN/Inf coordinate — never a
    partially parsed mesh.
    """
    from argcheck import check_path

    src = check_path(path, "read_mesh")
    ext = _ext(src)
    if ext not in MESH_FORMATS:
        raise ValueError("unsupported mesh format %r for %s — read_mesh handles %s"
                         % (ext, src, ", ".join(MESH_FORMATS)))
    if ext in STEP_FORMATS:
        import warnings

        from cadstress import cad_read_step

        part = cad_read_step(src, tolerance_mm=STEP_MESH_TOLERANCE_MM)
        warnings.warn(" ".join([f"STEP read by {part['backend']}.", *part["warnings"]]), stacklevel=2)
        return part["vertices_mm"], part["faces"]
    raw = _read_bytes(src)
    if ext == ".obj":
        return _read_obj(raw, src)
    if ext == ".off":
        return _read_off(raw, src)
    if ext == ".stl":
        return _read_stl(raw, src)
    return _read_ply_mesh(raw, src)


def read_points(path: str, with_colors: bool = False):
    """Read a point cloud -> ``P`` (n, 3) float64, or ``(P, C)`` when
    *with_colors* (``C`` is (n, 3) in [0, 1], or ``None`` when the file carries
    no colours).

    Supported: ``.ply`` (the ``vertex`` element, with ``red/green/blue``,
    ``r/g/b`` or ``diffuse_*`` colours), ``.xyz`` / ``.txt`` / ``.pts`` / ``.asc``
    (whitespace ``x y z [r g b]``; a colour column whose maximum exceeds 1 is read
    as 0..255), ``.obj`` (``v`` records only — faces ignored), ``.pcd`` (``ascii``,
    ``binary`` and ``binary_compressed``; fields ``x y z`` plus ``r g b`` or a
    packed ``rgb``), ``.npy`` / ``.npz`` (an ``(N, 3)`` or ``(N, 6=xyz+rgb)`` array;
    ``.npz`` takes the ``xyz``/``points`` key or the sole array), and ``.stl`` /
    ``.off`` via their mesh vertices. ``.npy`` / ``.npz`` load with
    ``allow_pickle=False`` so an untrusted archive cannot execute code.

    Normals, labels, intensity and other columns of a ``.ply`` or ``.pcd`` are not returned; a warning
    names them, once. :func:`cloudio.cloud_read` returns every column.
    """
    from argcheck import check_path

    src = check_path(path, "read_points")
    ext = _ext(src)
    if ext not in POINT_FORMATS:
        raise ValueError("unsupported point format %r for %s — read_points handles %s"
                         % (ext, src, ", ".join(POINT_FORMATS)))
    raw = _read_bytes(src)
    if ext == ".ply":
        P, C = _read_ply_points(raw, src)
    elif ext == ".pcd":
        P, C = _read_pcd(raw, src)
        _tell_left_out("read_points", [c for c in _pcd_header(raw, src)[0]["low"] if c not in _POINT_COLUMNS])
    elif ext == ".obj":
        P, C = _read_obj_vertices(raw, src)
    elif ext == ".stl":
        P, C = _read_stl(raw, src)[0], None
    elif ext == ".off":
        P, C = _read_off(raw, src)[0], None
    elif ext == ".npy":
        P, C = _read_npy(raw, src)
    elif ext == ".npz":
        P, C = _read_npz(raw, src)
    else:
        P, C = _read_xyz(raw, src)
    P = _finite_points(P, "points", src)
    if C is not None:
        C = np.asarray(C, np.float64)
        if C.shape != P.shape:
            raise ValueError("%s: %d colours for %d points" % (src, C.shape[0], P.shape[0]))
        if not np.isfinite(C).all():
            raise ValueError("%s: colours contain non-finite values" % src)
    return (P, C) if with_colors else P


# ---- mesh writer ------------------------------------------------------------ #
def write_mesh(path: str, vertices, faces, binary: bool = False) -> None:
    """Write a triangle mesh to ``.obj``, ``.ply``, ``.stl`` or ``.off``.

      * ``.obj`` / ``.off`` — ASCII, 17 significant digits: **exact** float64.
      * ``.ply`` — ASCII by default (17 digits, ``double`` properties: exact
        float64); ``binary=True`` writes ``binary_little_endian`` with ``double``
        vertices (also exact) and a ``uchar/int`` ``vertex_indices`` face list.
      * ``.stl`` — binary STL only (3D Systems' *StereoLithography* spec): 80-byte
        header, ``uint32`` count, 50 bytes/triangle with a computed facet normal.
        STL is **float32**, so coordinates round-trip at single precision.

    Geometry only — no materials, textures or per-vertex colours (see
    :func:`write_points` for coloured clouds). Raises ``ValueError`` on a bad
    extension, a non-``(M, 3)`` face array, an out-of-range index or a NaN/Inf.
    """
    from argcheck import check_path, check_path_order

    check_path_order("write_mesh", path, vertices, "vertices", more=", <faces>", error=ValueError)
    src = check_path(path, "write_mesh")
    ext = _ext(src)
    if ext not in WRITE_MESH_FORMATS:
        raise ValueError("unsupported mesh write format %r for %s — write_mesh handles %s"
                         % (ext, src, ", ".join(WRITE_MESH_FORMATS)))
    V = _finite_points(vertices, "vertices", src)
    F = _integer_faces(faces, "faces", src)
    if F.size == 0:
        F = np.zeros((0, 3), np.int64)
    if F.ndim != 2 or F.shape[1] != 3:
        raise ValueError("%s: faces must be (M, 3) triangles, got %r" % (src, (F.shape,)))
    if F.size and (int(F.min()) < 0 or int(F.max()) >= V.shape[0]):
        raise ValueError("%s: face index out of range for %d vertices" % (src, V.shape[0]))
    if ext == ".obj":
        _write_obj(src, V, F)
    elif ext == ".off":
        _write_off(src, V, F)
    elif ext == ".stl":
        _write_stl_binary(src, V, F)
    elif binary:
        _write_ply_mesh_binary(src, V, F)
    else:
        _write_ply_mesh_ascii(src, V, F)


def _write_obj(src: str, V: np.ndarray, F: np.ndarray) -> None:
    out = ["# Wavefront OBJ written by fullseye.mesh", "o mesh"]
    out += ["v %.17g %.17g %.17g" % (x, y, z) for x, y, z in V]
    out += ["f %d %d %d" % (i + 1, j + 1, k + 1) for i, j, k in F]         # OBJ is 1-based
    with open(src, "w", encoding="ascii") as f:
        f.write("\n".join(out) + "\n")


def _write_off(src: str, V: np.ndarray, F: np.ndarray) -> None:
    out = ["OFF", "%d %d 0" % (V.shape[0], F.shape[0])]
    out += ["%.17g %.17g %.17g" % (x, y, z) for x, y, z in V]
    out += ["3 %d %d %d" % (i, j, k) for i, j, k in F]
    with open(src, "w", encoding="ascii") as f:
        f.write("\n".join(out) + "\n")


def _write_ply_mesh_ascii(src: str, V: np.ndarray, F: np.ndarray) -> None:
    out = ["ply", "format ascii 1.0", "comment written by fullseye.mesh",
           "element vertex %d" % V.shape[0],
           "property double x", "property double y", "property double z",
           "element face %d" % F.shape[0],
           "property list uchar int vertex_indices", "end_header"]
    out += ["%.17g %.17g %.17g" % (x, y, z) for x, y, z in V]
    out += ["3 %d %d %d" % (i, j, k) for i, j, k in F]
    with open(src, "w", encoding="ascii") as f:
        f.write("\n".join(out) + "\n")


def _write_ply_mesh_binary(src: str, V: np.ndarray, F: np.ndarray) -> None:
    header = ("ply\nformat binary_little_endian 1.0\ncomment written by fullseye.mesh\n"
              "element vertex %d\nproperty double x\nproperty double y\nproperty double z\n"
              "element face %d\nproperty list uchar int vertex_indices\n"
              "end_header\n" % (V.shape[0], F.shape[0])).encode("ascii")
    faces = np.zeros(F.shape[0], np.dtype([("n", "u1"), ("v", "<i4", (3,))]))
    faces["n"] = 3
    faces["v"] = F.astype("<i4")
    with open(src, "wb") as f:
        f.write(header)
        f.write(np.ascontiguousarray(V, "<f8").tobytes())
        f.write(faces.tobytes())


def _write_stl_binary(src: str, V: np.ndarray, F: np.ndarray) -> None:
    tri = V[F] if F.shape[0] else np.zeros((0, 3, 3), np.float64)          # (nf, 3, 3)
    nrm = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(nrm, axis=1, keepdims=True)
    nrm = np.divide(nrm, ln, out=np.zeros_like(nrm), where=ln > 0)         # 0 for degenerate
    tri = _stl_float32(tri, "coordinates", src)
    nrm = _stl_float32(nrm, "normals", src)
    rec = np.zeros(F.shape[0], _STL_DTYPE)
    rec["normal"] = nrm
    rec["v"] = tri
    head = b"binary STL written by fullseye.mesh".ljust(80, b"\0")
    with open(src, "wb") as f:
        f.write(head)
        f.write(np.array([F.shape[0]], "<u4").tobytes())
        f.write(rec.tobytes())


def _stl_float32(values: np.ndarray, kind: str, source: str) -> np.ndarray:
    """Convert STL data to float32 and reject overflow / STL float32 化で溢れる値を拒否する。"""
    source_values = np.asarray(values)
    limit = np.finfo(np.float32).max
    if not np.isfinite(source_values).all() or np.any(np.abs(source_values) > limit):
        raise ValueError("%s: %s are not representable as finite float32 values" % (source, kind))
    return source_values.astype("<f4")


# ---- point-cloud writer ----------------------------------------------------- #
def write_points(path: str, points, colors=None, binary: bool = True) -> None:
    """Write a point cloud to ``.ply``, ``.xyz`` (``.txt`` / ``.pts`` / ``.asc``),
    ``.npy`` or ``.npz`` — the numpy-native export side of :func:`read_points`.

    *points* is ``(N, 3)``; optional *colors* is ``(N, 3)`` in ``[0, 1]``.

      * ``.npy`` / ``.npz`` — one array, ``(N, 3)`` or ``(N, 6=xyz+rgb)`` when
        coloured. Coordinates **and** colours round-trip **exactly** (colours stay
        float in ``[0, 1]``). ``.npz`` stores it under the ``points`` key.
      * ``.xyz`` — text ``x y z [r g b]``, 17 digits; colours written as floats in
        ``[0, 1]`` (exact round-trip through :func:`read_points`). An empty cloud is
        written as one ``# 0 points`` comment line and reads back as ``(0, 3)``.
      * ``.ply`` — ``binary_little_endian`` by default (``binary=False`` for
        ASCII), ``double`` xyz (exact) and, when coloured, ``uchar`` red/green/blue
        **quantised to 8 bits** (use ``.npy``/``.npz`` for exact colour).

    This is the mesh module's own cloud writer (npy/xyz/binary-PLY); the ASCII-PLY
    convenience writer in :mod:`imgio` (``save_ply``) is separate and not
    duplicated here. Raises ``ValueError`` on a bad extension, a shape mismatch or
    a NaN/Inf coordinate/colour.
    """
    from argcheck import check_path, check_path_order

    check_path_order("write_points", path, points, "points", error=ValueError)
    src = check_path(path, "write_points")
    ext = _ext(src)
    if ext not in WRITE_POINT_FORMATS:
        raise ValueError("unsupported point write format %r for %s — write_points handles %s"
                         % (ext, src, ", ".join(WRITE_POINT_FORMATS)))
    P = _finite_points(points, "points", src)
    C = None
    if colors is not None:
        C = np.asarray(colors, np.float64)
        if C.ndim != 2 or C.shape != P.shape:
            raise ValueError("%s: colours must be (N, 3) matching %d points, got %r"
                             % (src, P.shape[0], (C.shape,)))
        if not np.isfinite(C).all():
            raise ValueError("%s: colours contain non-finite values" % src)
        C = np.clip(C, 0.0, 1.0)
    if ext == ".ply":
        _write_ply_points(src, P, C, binary)
    elif ext in (".npy", ".npz"):
        _write_npy_points(src, P, C, ext == ".npz")
    else:
        _write_xyz_points(src, P, C)


def _points_array(P: np.ndarray, C):
    """Fold optional colours into a single ``(N, 3)`` or ``(N, 6)`` float64 array."""
    return P if C is None else np.column_stack([P, C]).astype(np.float64)


def _write_npy_points(src: str, P: np.ndarray, C, as_npz: bool) -> None:
    arr = _points_array(P, C)
    # an open file, not a path: NumPy adds a second suffix to "a.NPZ" / "a.NPY"
    with open(src, "wb") as f:
        if as_npz:
            np.savez(f, points=arr)
        else:
            np.save(f, arr)


def _write_xyz_points(src: str, P: np.ndarray, C) -> None:
    if C is None:
        rows = ["%.17g %.17g %.17g" % (x, y, z) for x, y, z in P]
    else:
        rows = ["%.17g %.17g %.17g %.17g %.17g %.17g" % (x, y, z, r, g, b)
                for (x, y, z), (r, g, b) in zip(P, C)]
    if not rows:
        # an empty file cannot be told from a truncated one; say what it is (I26)
        rows = ["# 0 points (x y z%s)" % ("" if C is None else " r g b")]
    with open(src, "w", encoding="ascii") as f:
        f.write("\n".join(rows) + "\n")


def _write_ply_points(src: str, P: np.ndarray, C, binary: bool) -> None:
    n = P.shape[0]
    lines = ["ply",
             "format %s 1.0" % ("binary_little_endian" if binary else "ascii"),
             "comment written by fullseye.mesh",
             "element vertex %d" % n,
             "property double x", "property double y", "property double z"]
    if C is not None:
        lines += ["property uchar red", "property uchar green", "property uchar blue"]
    lines.append("end_header")
    header = "\n".join(lines) + "\n"
    q = None if C is None else np.clip(np.rint(C * 255.0), 0, 255).astype(np.uint8)
    if binary:
        if C is None:
            dt = np.dtype([("x", "<f8"), ("y", "<f8"), ("z", "<f8")])
            rec = np.zeros(n, dt)
        else:
            dt = np.dtype([("x", "<f8"), ("y", "<f8"), ("z", "<f8"),
                           ("red", "u1"), ("green", "u1"), ("blue", "u1")])
            rec = np.zeros(n, dt)
            rec["red"], rec["green"], rec["blue"] = q[:, 0], q[:, 1], q[:, 2]
        rec["x"], rec["y"], rec["z"] = P[:, 0], P[:, 1], P[:, 2]
        with open(src, "wb") as f:
            f.write(header.encode("ascii"))
            f.write(rec.tobytes())
    else:
        if C is None:
            body = ["%.17g %.17g %.17g" % (x, y, z) for x, y, z in P]
        else:
            body = ["%.17g %.17g %.17g %d %d %d" % (x, y, z, r, g, b)
                    for (x, y, z), (r, g, b) in zip(P, q)]
        with open(src, "w", encoding="ascii") as f:
            f.write(header + "\n".join(body) + ("\n" if body else ""))


# ---- geometry helpers -------------------------------------------------------- #
def _tri_corners(V, F, src: str = "mesh"):
    """(V, F) -> the three corner arrays A, B, C, each (nf, 3), after validation."""
    V = _finite_points(V, "vertices", src)
    F = _integer_faces(F, "faces", src)
    if F.size == 0:
        raise ValueError("mesh has no faces")
    if F.ndim != 2 or F.shape[1] != 3:
        raise ValueError("faces must be (M, 3) triangles, got %r" % (F.shape,))
    if int(F.min()) < 0 or int(F.max()) >= V.shape[0]:
        raise ValueError("face index out of range for %d vertices" % V.shape[0])
    return V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]


def sample_surface(V, F, n: int, seed: int = 0) -> np.ndarray:
    """Uniformly sample *n* points over the mesh **surface** -> (n, 3) float64.

    Area-weighted: a triangle is drawn with probability proportional to its area,
    then a point is drawn uniformly inside it with the reflected-barycentric trick
    (``u+v>1 -> (1-u, 1-v)``), so density is uniform per unit area rather than per
    triangle. Deterministic for a given *seed* (``np.random.default_rng(seed)``).

    This is the bridge from an imported CAD/scan mesh to the (N, 3) cloud
    :mod:`pointcloud` and :mod:`registration` work on.
    """
    A, B, C = _tri_corners(V, F)
    n = int(n)
    if n < 0:
        raise ValueError("n must be >= 0, got %r" % (n,))
    if n == 0:
        return np.zeros((0, 3), np.float64)
    area = 0.5 * np.linalg.norm(np.cross(B - A, C - A), axis=1)
    total = float(area.sum())
    if not np.isfinite(total) or total <= 0.0:
        raise ValueError("mesh has zero total surface area — nothing to sample")
    rng = np.random.default_rng(seed)
    cum = np.cumsum(area) / total
    cum[-1] = 1.0
    idx = np.searchsorted(cum, rng.random(n), side="right")
    idx = np.clip(idx, 0, area.shape[0] - 1)
    u, v = rng.random(n), rng.random(n)
    fold = (u + v) > 1.0
    u[fold], v[fold] = 1.0 - u[fold], 1.0 - v[fold]
    a, ab, ac = A[idx], B[idx] - A[idx], C[idx] - A[idx]
    return a + u[:, None] * ab + v[:, None] * ac


def mesh_to_points(V, F, n: int, seed: int = 0) -> np.ndarray:
    """Alias of :func:`sample_surface` — mesh in, point cloud out."""
    return sample_surface(V, F, n, seed=seed)


def voxelize(V, F, pitch: float):
    """Rasterise the mesh onto a regular grid -> ``(occ, origin)``.

    *occ* is a bool (nx, ny, nz) array (the ``volume`` data kind, indexed x, y, z) and
    *origin* is the float64 (3,) world coordinate of the **corner** of cell
    ``occ[0, 0, 0]`` — i.e. that cell covers ``[origin, origin + pitch)`` on each
    axis, so a world point maps to ``floor((p - origin) / pitch)``. *origin* is
    the mesh's bounding-box minimum.

    This is **surface** voxelization: every cell a triangle passes through is
    marked and the interior is left empty (a hollow shell). Solid/interior fill
    needs an inside-outside test, which this module does not do — do not read an
    occupied cell as "material here", only as "surface here".

    Triangles are covered by a barycentric lattice with spacing <= ``pitch/2``,
    which marks every cell the triangle meets for the meshes tested; it is a
    dense-sampling rasteriser, not an exact triangle-box intersection test, so a
    sliver triangle crossing a cell corner can in principle be missed.
    """
    A, B, C = _tri_corners(V, F)
    pitch = float(pitch)
    if not np.isfinite(pitch) or pitch <= 0.0:
        raise ValueError("pitch must be > 0, got %r" % (pitch,))
    lo = np.minimum(np.minimum(A.min(0), B.min(0)), C.min(0))
    hi = np.maximum(np.maximum(A.max(0), B.max(0)), C.max(0))
    span = np.maximum(np.floor((hi - lo) / pitch) + 1.0, 1.0)      # float: no int overflow
    cells = float(np.prod(span))
    if not np.isfinite(cells) or cells > MAX_VOXELS:
        raise ValueError("pitch %g gives a %s grid (%.3g cells), over the %d cap "
                         "(mesh.MAX_VOXELS) — use a larger pitch"
                         % (pitch, tuple(span.tolist()), cells, MAX_VOXELS))
    shape = span.astype(np.int64)
    edge = np.maximum(np.maximum(np.linalg.norm(B - A, axis=1),
                                 np.linalg.norm(C - A, axis=1)),
                      np.linalg.norm(C - B, axis=1))
    sub = np.clip(np.ceil(edge / (0.5 * pitch)), 1.0, _MAX_SUBDIV).astype(np.int64)
    est = float(np.sum((sub + 1.0) * (sub + 2.0) / 2.0))
    if est > _MAX_VOXEL_SAMPLES:
        raise ValueError("pitch %g needs ~%d surface samples, over the %d cap — use a larger "
                         "pitch or a coarser mesh" % (pitch, int(est), _MAX_VOXEL_SAMPLES))
    occ = np.zeros(tuple(int(s) for s in shape), bool)
    hi_idx = shape - 1
    for nsub in np.unique(sub):
        sel = np.flatnonzero(sub == nsub)
        gi, gj = np.meshgrid(np.arange(nsub + 1), np.arange(nsub + 1), indexing="ij")
        keep = (gi + gj) <= nsub
        u = (gi[keep] / float(nsub))[None, :, None]
        v = (gj[keep] / float(nsub))[None, :, None]
        k = int(u.shape[1])
        step = max(1, _CHUNK // max(k, 1))
        for s0 in range(0, sel.shape[0], step):
            t = sel[s0:s0 + step]
            a, ab, ac = A[t][:, None, :], (B - A)[t][:, None, :], (C - A)[t][:, None, :]
            pts = (a + u * ab + v * ac).reshape(-1, 3)
            ijk = np.floor((pts - lo) / pitch).astype(np.int64)
            np.clip(ijk, 0, hi_idx, out=ijk)
            occ[ijk[:, 0], ijk[:, 1], ijk[:, 2]] = True
    return occ, lo.astype(np.float64)


def bounds(V):
    """Axis-aligned bounding box -> ``(min, max)``, each float64 (3,)."""
    P = _finite_points(V, "vertices", "bounds")
    if P.shape[0] == 0:
        raise ValueError("bounds needs at least one vertex")
    return P.min(axis=0), P.max(axis=0)


def recenter(V) -> np.ndarray:
    """Translate so the vertex centroid sits at the origin. Returns a new array."""
    P = _finite_points(V, "vertices", "recenter")
    if P.shape[0] == 0:
        return P
    return P - P.mean(axis=0)


def normalize_scale(V, size: float = 1.0) -> np.ndarray:
    """Scale about the origin so the largest bounding-box extent equals *size*.

    Pure scaling — combine with :func:`recenter` for the usual "centred unit
    model" normalisation (``normalize_scale(recenter(V))``). A degenerate mesh
    (all vertices coincident) has no extent to normalise and raises ``ValueError``.
    """
    P = _finite_points(V, "vertices", "normalize_scale")
    size = float(size)
    if size <= 0.0:
        raise ValueError("size must be > 0, got %r" % (size,))
    if P.shape[0] == 0:
        return P
    extent = float((P.max(axis=0) - P.min(axis=0)).max())
    if extent <= 0.0:
        raise ValueError("degenerate mesh: bounding-box extent is 0, nothing to scale")
    return P * (size / extent)
