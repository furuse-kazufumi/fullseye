"""Heavier / modern 3-D object formats, imported through *optional* libraries.

The numpy-native readers in :mod:`mesh` (OBJ / STL / PLY / OFF) cover the formats
whose specs are simple enough to parse with nothing but the standard library and
numpy. This module extends "the more importable object formats the better" to the
formats that genuinely need a parser — glTF/GLB, LAS/LAZ and binary PCD — so an
evis / onocollo / hillco scene, a LiDAR scan or a PCL capture can still become the
plain numpy arrays the rest of the perception stack speaks:

    import fullseye as fs
    V, F     = fs.read_gltf_merged("scene.glb")   # (nv,3) float64, (nf,3) int64
    P, attrs = fs.read_las("scan.laz")            # (N,3) metric points + per-point attrs
    P, attrs = fs.read_pcd("capture.pcd")         # ascii / binary / binary_compressed

Unlike :mod:`mesh`, these readers depend on third-party libraries, so they are an
**optional extra**: each backend is *lazy-imported inside the reader*, and a
missing backend raises ``RuntimeError`` naming the exact ``pip install`` line. The
numpy core never imports them — ``import meshio_opt`` costs nothing but numpy.

Backends (all permissively licensed):

  ``.gltf`` / ``.glb``   glTF 2.0 via **pygltflib** (MIT). The Khronos glTF 2.0
                         spec: a scene is a graph of nodes, each with a 4x4 local
                         transform, referencing meshes made of primitives.
  ``.las`` / ``.laz``    LAS / LAZ via **laspy** + the **lazrs** backend (BSD-2 /
                         MIT). ASPRS *LAS Specification*: quantised integer XYZ
                         plus a header scale/offset, one of several point formats.
  ``.pcd``               PCD via **pypcd4** (BSD-3). The PCL *Point Cloud Data*
                         file format, incl. the ``binary_compressed`` layout that
                         :mod:`mesh` cannot read.

Honest limitations — nothing here claims more than its round-trip test proves:

  * **glTF returns geometry only.** POSITION accessors and triangle topology are
    decoded; materials, textures, normals, tangents, vertex colours, animations,
    skins, morph targets and cameras are **not** read. Only the mesh geometry and
    the node world transforms come out.
  * **Primitive modes.** ``TRIANGLES`` (the default) is read directly;
    ``TRIANGLE_STRIP`` and ``TRIANGLE_FAN`` are triangulated. ``POINTS`` /
    ``LINES`` / ``LINE_LOOP`` / ``LINE_STRIP`` primitives carry no faces and are
    **skipped** (they contribute no entry to the returned scene).
  * **LAS returns raw metric points** in the file's own coordinate system: the
    header scale and offset are applied (``coord = X*scale + offset``) but **no CRS
    reprojection** is done — a projected file stays in its projection.
  * **RGB scaling.** LAS colour is 16-bit per the ASPRS spec, but many tools write
    8-bit values into the 16-bit field; the heuristic here is decided *once for
    all three channels* (the bit depth belongs to the file): if any channel
    exceeds 255 all are divided by 65535, otherwise by 255. PCD
    ``rgb`` is unpacked by PCL's convention and divided by 255. Both are clipped to
    ``[0, 1]``. A genuinely dark 16-bit LAS whose every channel is <= 255 would be
    mis-scaled — document, don't guess silently.

Fail-closed on untrusted input (a hostile file must not exhaust memory): the file
size is capped (``MAX_FILE_BYTES``), PCD field counts are capped
(``MAX_PCD_COUNT``), and declared vertex / face / point counts are checked against
``MAX_VERTICES`` / ``MAX_FACES`` / ``MAX_POINTS`` **before** any large array is
allocated; binary-compressed PCD decoded sizes are checked against
``MAX_DECODED_BYTES`` and the LZF expansion ratio is checked against the format
bound; buffer byte ranges are bounds-checked against the data actually present;
parsed coordinates must be finite and every face index must be in range. A
missing file raises ``FileNotFoundError``; a broken or unsupported file raises
``ValueError`` naming the path.

Public specs: glTF 2.0 (Khronos Group); LAS (ASPRS LAS Specification); PCD (PCL,
Point Cloud Data file format).
"""
from __future__ import annotations

import binascii
import io
import json
import os
import operator
import struct

import numpy as np

__all__ = [
    "read_gltf", "read_gltf_merged", "read_las", "read_pcd",
    "formats_available", "OPT_FORMATS",
    "MAX_FILE_BYTES", "MAX_VERTICES", "MAX_FACES", "MAX_POINTS", "MAX_PCD_COUNT",
    "MAX_DECODED_BYTES",
    "MAX_GLTF_BYTE_STRIDE",
]

#: Refuse files larger than this (untrusted input / accidental DoS guard).
MAX_FILE_BYTES = 1 << 29          # 512 MiB
#: Refuse a declared vertex count (per accessor) larger than this.
MAX_VERTICES = 50_000_000
#: Refuse a declared / produced triangle count larger than this.
MAX_FACES = 100_000_000
#: Refuse a declared point count (LAS/PCD) larger than this.
MAX_POINTS = 200_000_000
#: Refuse a PCD field-count sum that would make pypcd4 manufacture too many names.
MAX_PCD_COUNT = 4096
#: Refuse a decoded binary-compressed PCD payload over this memory budget
#: before LZF allocates it.  It is large enough for the documented 2e8-point
#: XYZ cloud, while remaining below uint32's full range.
#: 展開後の上限。2 億点の XYZ 点群を許しつつ、uint32 全域より小さくする。
MAX_DECODED_BYTES = 3 * (1 << 30)  # 3 GiB
#: Maximum expansion ratio of a valid LZF stream (264 output bytes / 3 input
#: bytes), plus a small allowance for stream bookkeeping.
#: 正しい LZF の最大展開率(264 / 3)と、形式上の小さな余裕。
_LZF_MAX_EXPANSION = 88
_LZF_EXPANSION_ALLOWANCE = 32
#: glTF 2.0 byteStride is a 4-byte multiple no larger than 255 bytes.
MAX_GLTF_BYTE_STRIDE = 255

# glTF component types (little-endian by spec) -> numpy scalar dtype.
_GLTF_COMPONENT = {
    5120: "<i1", 5121: "<u1", 5122: "<i2", 5123: "<u2",
    5125: "<u4", 5126: "<f4",
}
# glTF accessor element types -> component count.
_GLTF_NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4,
               "MAT2": 4, "MAT3": 9, "MAT4": 16}
# Primitive modes.
_MODE_TRIANGLES, _MODE_TRISTRIP, _MODE_TRIFAN = 4, 5, 6


# ---- shared guards --------------------------------------------------------- #
def _ext(path: str) -> str:
    return os.path.splitext(str(path))[1].lower()


def _stat_or_raise(path: str) -> int:
    """Check the file exists and is within the size cap; return its size."""
    p = str(path)
    if not os.path.isfile(p):
        raise FileNotFoundError(p)
    size = os.path.getsize(p)
    if size == 0:
        raise ValueError("%s is empty" % p)
    if size > MAX_FILE_BYTES:
        raise ValueError("%s is %d bytes, over the %d-byte cap (meshio_opt.MAX_FILE_BYTES)"
                         % (p, size, MAX_FILE_BYTES))
    return size


def _need(module: str, func: str, pip: str):
    """Lazy-import an optional backend or raise a clear install message."""
    try:
        return __import__(module)
    except ImportError as e:
        raise RuntimeError("%s needs %s: pip install %s" % (func, module, pip)) from e


def _can_import(module: str) -> bool:
    try:
        __import__(module)
        return True
    except Exception:
        return False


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


def _check_count(n: int, what: str, cap: int, const: str, src: str) -> int:
    if n < 0:
        raise ValueError("%s: negative %s count (%d)" % (src, what, n))
    if n > cap:
        raise ValueError("%s: declares %d %s, over the %d cap (meshio_opt.%s)"
                         % (src, n, what, cap, const))
    return n


# =========================================================================== #
# glTF 2.0 / GLB                                                              #
# =========================================================================== #
def _quat_to_mat(q) -> np.ndarray:
    """Unit quaternion [x, y, z, w] (glTF order) -> 3x3 rotation matrix."""
    x, y, z, w = (float(v) for v in q)
    n = x * x + y * y + z * z + w * w
    if not np.isfinite(n) or n <= 0.0:
        raise ValueError("glTF node rotation quaternion must have finite non-zero length")
    # glTF は単位 quaternion を要求する。有限な非単位入力は従来互換のため正規化して解釈する。
    # glTF requires unit quaternions; normalize finite non-unit input for compatibility.
    s = 2.0 / n
    xx, yy, zz = x * x * s, y * y * s, z * z * s
    xy, xz, yz = x * y * s, x * z * s, y * z * s
    wx, wy, wz = w * x * s, w * y * s, w * z * s
    return np.array([[1.0 - (yy + zz), xy - wz, xz + wy],
                     [xy + wz, 1.0 - (xx + zz), yz - wx],
                     [xz - wy, yz + wx, 1.0 - (xx + yy)]], np.float64)


def _node_local_matrix(node) -> np.ndarray:
    """A glTF node's local transform -> 4x4 float64 (column vectors on the right).

    glTF stores either an explicit column-major ``matrix`` or a
    translation/rotation/scale triple; when both are absent the transform is
    identity. TRS composes as T @ R @ S per the spec."""
    matrix = getattr(node, "matrix", None)
    if matrix is not None:
        A = np.asarray(matrix, np.float64)
        if A.size != 16:
            raise ValueError("glTF node matrix must contain 16 values, got %d" % A.size)
        if not np.isfinite(A).all():
            raise ValueError("glTF node matrix must contain only finite values")
        return A.reshape(4, 4).T                         # column-major -> row-major
    M = np.eye(4)
    scale = getattr(node, "scale", None)
    if scale is not None:
        S = np.asarray(scale, np.float64)
        if S.shape != (3,):
            raise ValueError("glTF node scale must have 3 values, got shape %r" % (S.shape,))
        if not np.isfinite(S).all():
            raise ValueError("glTF node scale must contain only finite values")
        M = M @ np.diag(list(S) + [1.0])
    rotation = getattr(node, "rotation", None)
    if rotation is not None:
        Q = np.asarray(rotation, np.float64)
        if Q.shape != (4,):
            raise ValueError("glTF node rotation must have 4 values, got shape %r" % (Q.shape,))
        if not np.isfinite(Q).all():
            raise ValueError("glTF node rotation must contain only finite values")
        R = np.eye(4)
        R[:3, :3] = _quat_to_mat(Q)
        M = R @ M
    translation = getattr(node, "translation", None)
    if translation is not None:
        T = np.asarray(translation, np.float64)
        if T.shape != (3,):
            raise ValueError("glTF node translation must have 3 values, got shape %r" % (T.shape,))
        if not np.isfinite(T).all():
            raise ValueError("glTF node translation must contain only finite values")
        T = np.eye(4)
        T[:3, 3] = translation
        M = T @ M
    return M


def _gltf_nonnegative_integer(value, what: str, src: str) -> int:
    """Require a non-negative glTF structural integer / 構造値を厳密な非負整数にする。"""
    if isinstance(value, (bool, np.bool_)):
        raise ValueError("%s: %s must be a non-negative integer, got %r" % (src, what, value))
    try:
        result = operator.index(value)
    except TypeError:
        raise ValueError("%s: %s must be a non-negative integer, got %r" %
                         (src, what, value)) from None
    if result < 0:
        raise ValueError("%s: %s must be a non-negative integer, got %d" % (src, what, result))
    return int(result)


def _gltf_declared_buffer_length(buf, index: int, src: str):
    raw_length = getattr(buf, "byteLength", None)
    if raw_length is None:
        raise ValueError("%s: buffer %d is missing byteLength" % (src, index))
    return _gltf_nonnegative_integer(raw_length, "buffer %d byteLength" % index, src)


def _gltf_raw_document(path: str, src: str):
    """Read glTF JSON before backend coercion / backend が値を丸める前の JSON を読む。"""
    try:
        with open(path, "rb") as stream:
            first = stream.read(12)
            if first[:4] != b"glTF":
                stream.seek(0)
                raw_json = stream.read()
            else:
                if len(first) != 12:
                    raise ValueError("truncated GLB header")
                _magic, version, total_length = struct.unpack("<4sII", first)
                if version != 2:
                    raise ValueError("unsupported GLB version %d" % version)
                if total_length < 20 or total_length > os.fstat(stream.fileno()).st_size:
                    raise ValueError("invalid GLB length %d" % total_length)
                chunk_head = stream.read(8)
                if len(chunk_head) != 8:
                    raise ValueError("truncated GLB JSON chunk header")
                chunk_length, chunk_type = struct.unpack("<I4s", chunk_head)
                if chunk_type != b"JSON" or chunk_length > total_length - 20:
                    raise ValueError("missing or invalid GLB JSON chunk")
                raw_json = stream.read(chunk_length)
                if len(raw_json) != chunk_length:
                    raise ValueError("truncated GLB JSON chunk")
                # The decoder keeps the last JSON chunk, so a second one would escape every check of the first.
                # 復号側は最後の JSON の塊を使うので、2 つ目があると最初の塊の検査が効かない。
                position = 20 + chunk_length
                while position + 8 <= total_length:
                    stream.seek(position)
                    chunk_length, chunk_type = struct.unpack("<I4s", stream.read(8))
                    if chunk_type == b"JSON":
                        raise ValueError("a GLB file must hold exactly one JSON chunk")
                    position += 8 + chunk_length
        document = json.loads(raw_json)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise ValueError("%s: not a valid glTF/GLB JSON declaration (%s)" % (src, exc)) from None
    if not isinstance(document, dict):
        raise ValueError("%s: glTF JSON declaration must be an object" % src)
    return document


def _gltf_raw_entries(document, name: str):
    """Return a JSON array or no entries / JSON 配列だけを構造検査の対象にする。"""
    values = document.get(name, [])
    return values if isinstance(values, list) else []


def _validate_gltf_raw_integers(path: str, src: str) -> None:
    """Reject structural JSON coercions before decoding / 構造整数の丸め受理を復号前に防ぐ。"""
    document = _gltf_raw_document(path, src)
    for i, buffer in enumerate(_gltf_raw_entries(document, "buffers")):
        if isinstance(buffer, dict):
            _gltf_nonnegative_integer(buffer.get("byteLength"), "buffer %d byteLength" % i, src)
    for i, view in enumerate(_gltf_raw_entries(document, "bufferViews")):
        if isinstance(view, dict):
            _gltf_nonnegative_integer(view.get("buffer"), "bufferView %d buffer" % i, src)
            _gltf_nonnegative_integer(view.get("byteLength"),
                                      "bufferView %d byteLength" % i, src)
            for key in ("byteOffset", "byteStride"):
                if key in view:
                    _gltf_nonnegative_integer(view[key], "bufferView %d %s" % (i, key), src)
    for i, accessor in enumerate(_gltf_raw_entries(document, "accessors")):
        if isinstance(accessor, dict):
            if accessor.get("bufferView") is not None:
                _gltf_nonnegative_integer(accessor["bufferView"], "accessor %d bufferView" % i, src)
            _gltf_nonnegative_integer(accessor.get("count"), "accessor %d count" % i, src)
            component_type = _gltf_nonnegative_integer(
                accessor.get("componentType"), "accessor %d componentType" % i, src)
            if component_type not in _GLTF_COMPONENT:
                raise ValueError("%s: accessor %d unknown componentType %r" %
                                 (src, i, component_type))
            accessor_type = accessor.get("type")
            if not isinstance(accessor_type, str) or accessor_type not in _GLTF_NCOMP:
                raise ValueError("%s: accessor %d unknown type %r" %
                                 (src, i, accessor_type))
            if "byteOffset" in accessor:
                _gltf_nonnegative_integer(accessor["byteOffset"], "accessor %d byteOffset" % i, src)
    for i, mesh in enumerate(_gltf_raw_entries(document, "meshes")):
        if not isinstance(mesh, dict):
            continue
        primitives = mesh.get("primitives", [])
        if not isinstance(primitives, list):
            continue
        for j, primitive in enumerate(primitives):
            if not isinstance(primitive, dict):
                continue
            prefix = "mesh %d primitive %d" % (i, j)
            if "mode" in primitive:
                _gltf_nonnegative_integer(primitive["mode"], "%s mode" % prefix, src)
            if "indices" in primitive and primitive["indices"] is not None:
                _gltf_nonnegative_integer(primitive["indices"], "%s indices accessor" % prefix, src)
            attributes = primitive.get("attributes")
            if isinstance(attributes, dict) and "POSITION" in attributes:
                _gltf_nonnegative_integer(attributes["POSITION"], "%s POSITION accessor" % prefix, src)
    for i, node in enumerate(_gltf_raw_entries(document, "nodes")):
        if not isinstance(node, dict):
            continue
        if "mesh" in node and node["mesh"] is not None:
            _gltf_nonnegative_integer(node["mesh"], "node %d mesh index" % i, src)
        children = node.get("children", [])
        if isinstance(children, list):
            for j, child in enumerate(children):
                _gltf_nonnegative_integer(child, "node %d child %d index" % (i, j), src)
    for i, scene in enumerate(_gltf_raw_entries(document, "scenes")):
        if isinstance(scene, dict) and isinstance(scene.get("nodes", []), list):
            for j, node in enumerate(scene["nodes"]):
                _gltf_nonnegative_integer(node, "scene %d node %d index" % (i, j), src)
    if document.get("scene") is not None:
        _gltf_nonnegative_integer(document["scene"], "scene index", src)


def _gltf_buffers(gltf, gltf_dir: str, src: str, external: bool = True) -> list:
    """Resolve every glTF buffer to raw bytes (GLB blob / data URI / external).

    With ``external=False`` a buffer in another file is refused before its path is looked at.
    """
    import base64
    from urllib.parse import unquote

    out = []
    for i, buf in enumerate(getattr(gltf, "buffers", None) or []):
        uri = getattr(buf, "uri", None)
        if not uri:
            data = gltf.binary_blob()
            if data is None:
                raise ValueError("%s: buffer %d has no URI and the file carries no binary "
                                 "blob (GLB chunk)" % (src, i))
            data = bytes(data)
        elif uri.startswith("data:"):
            comma = uri.find(",")
            if comma < 0:
                raise ValueError("%s: buffer %d has a malformed data URI" % (src, i))
            if not uri[:comma].lower().endswith(";base64"):
                raise ValueError("%s: buffer %d data URI must end its header with ;base64"
                                 % (src, i))
            encoded = uri[comma + 1:]
            for whitespace in "\t\n\f\r ":
                encoded = encoded.replace(whitespace, "")
            try:
                data = base64.b64decode(encoded.encode("ascii"), validate=True)
            except (UnicodeEncodeError, binascii.Error, ValueError) as e:
                raise ValueError("%s: buffer %d data URI is not valid base64: %s"
                                 % (src, i, e)) from e
        elif not external:
            raise ValueError("%s: buffer %d is in another file; a self-contained file is required" % (src, i))
        else:
            ext = os.path.normpath(os.path.join(gltf_dir, unquote(uri)))
            if not os.path.isfile(ext):
                raise ValueError("%s: external buffer %r not found" % (src, uri))
            if os.path.getsize(ext) > MAX_FILE_BYTES:
                raise ValueError("%s: external buffer %r over the %d-byte cap"
                                 % (src, uri, MAX_FILE_BYTES))
            with open(ext, "rb") as f:
                data = f.read()
        declared_length = _gltf_declared_buffer_length(buf, i, src)
        if len(data) < declared_length:
            raise ValueError("%s: buffer %d declares %d bytes but provides only %d" %
                             (src, i, declared_length, len(data)))
        out.append(data)
    return out


def _read_accessor(gltf, buffers, ai: int, src: str, *, indices: bool = False) -> np.ndarray:
    """Decode accessor *ai* -> (count, ncomp) array (honours interleaving/stride).

    Sparse accessors are not supported (they carry no dense geometry in the meshes
    this reader targets); an accessor without a bufferView is rejected."""
    ai = _gltf_nonnegative_integer(ai, "accessor index", src)
    accessors = getattr(gltf, "accessors", None) or []
    if ai < 0 or ai >= len(accessors):
        raise ValueError("%s: accessor index %d out of range" % (src, ai))
    acc = accessors[ai]
    if getattr(acc, "sparse", None) is not None:
        raise ValueError("%s: sparse accessors are not supported" % src)
    raw_bvi = getattr(acc, "bufferView", None)
    if raw_bvi is None:
        raise ValueError("%s: accessor %d has no bufferView" % (src, ai))
    bvi = _gltf_nonnegative_integer(raw_bvi, "accessor %d bufferView" % ai, src)
    ctype = getattr(acc, "componentType", None)
    if ctype not in _GLTF_COMPONENT:
        raise ValueError("%s: accessor %d unknown componentType %r" % (src, ai, ctype))
    atype = getattr(acc, "type", None)
    if atype not in _GLTF_NCOMP:
        raise ValueError("%s: accessor %d unknown type %r" % (src, ai, atype))
    if indices and ctype not in (5121, 5123, 5125):
        raise ValueError("%s: index accessor %d must use an unsigned integer componentType, got %r"
                         % (src, ai, ctype))
    if indices and atype != "SCALAR":
        raise ValueError("%s: index accessor %d must have type SCALAR, got %r"
                         % (src, ai, atype))
    comp = np.dtype(_GLTF_COMPONENT[ctype])
    ncomp = _GLTF_NCOMP[atype]
    count = _gltf_nonnegative_integer(getattr(acc, "count", None),
                                      "accessor %d count" % ai, src)
    _check_count(count, "accessor elements", MAX_VERTICES, "MAX_VERTICES", src)

    bviews = getattr(gltf, "bufferViews", None) or []
    if bvi < 0 or bvi >= len(bviews):
        raise ValueError("%s: bufferView index %d out of range" % (src, bvi))
    bv = bviews[bvi]
    bi = _gltf_nonnegative_integer(getattr(bv, "buffer", None),
                                   "bufferView %d buffer" % bvi, src)
    if bi >= len(buffers):
        raise ValueError("%s: bufferView %d references missing buffer %d" % (src, bvi, bi))
    data = buffers[bi]
    buffer_specs = getattr(gltf, "buffers", None) or []
    declared_length = None
    if buffer_specs:
        if bi >= len(buffer_specs):
            raise ValueError("%s: buffer index %d is out of range" % (src, bi))
        declared_length = _gltf_declared_buffer_length(buffer_specs[bi], bi, src)
        if len(data) < declared_length:
            raise ValueError("%s: buffer %d declares %d bytes but provides only %d" %
                             (src, bi, declared_length, len(data)))
    buffer_end = len(data) if declared_length is None else declared_length
    elem = comp.itemsize * ncomp
    raw_view_offset = getattr(bv, "byteOffset", None)
    view_offset = 0 if raw_view_offset is None else _gltf_nonnegative_integer(
        raw_view_offset, "bufferView %d byteOffset" % bvi, src)
    raw_view_length = getattr(bv, "byteLength", None)
    if raw_view_length is None:
        raise ValueError("%s: bufferView %d is missing byteLength" % (src, bvi))
    view_length = _gltf_nonnegative_integer(raw_view_length,
                                            "bufferView %d byteLength" % bvi, src)
    if view_offset > buffer_end or view_length > buffer_end - view_offset:
        raise ValueError("%s: bufferView %d lies outside buffer %d" % (src, bvi, bi))
    view_end = view_offset + view_length
    raw_stride = getattr(bv, "byteStride", None)
    if raw_stride is None:
        stride = elem
    else:
        stride = _gltf_nonnegative_integer(raw_stride, "accessor %d byteStride" % ai, src)
        if stride < elem or stride % 4 or stride > MAX_GLTF_BYTE_STRIDE:
            raise ValueError("%s: accessor %d byteStride %d must be >= %d, a multiple of 4, and <= %d"
                             % (src, ai, stride, elem, MAX_GLTF_BYTE_STRIDE))
    raw_accessor_offset = getattr(acc, "byteOffset", None)
    accessor_offset = 0 if raw_accessor_offset is None else _gltf_nonnegative_integer(
        raw_accessor_offset, "accessor %d byteOffset" % ai, src)
    if accessor_offset % comp.itemsize:
        raise ValueError("%s: accessor %d byteOffset %d is not aligned to component size %d"
                         % (src, ai, accessor_offset, comp.itemsize))
    start = view_offset + accessor_offset
    if count == 0:
        return np.zeros((0, ncomp), comp)
    span = start + stride * (count - 1) + elem
    if start < view_offset or span > view_end or span > buffer_end or span > len(data):
        limit_label = "declared buffer" if declared_length is not None else "buffer"
        raise ValueError("%s: accessor %d needs bytes [%d, %d) but its %s holds %d"
                         % (src, ai, start, span, limit_label, buffer_end))
    raw = np.frombuffer(data, np.uint8, count=stride * (count - 1) + elem, offset=start)
    view = np.lib.stride_tricks.as_strided(raw, shape=(count, elem),
                                           strides=(stride, 1))
    return np.ascontiguousarray(view).view(comp).reshape(count, ncomp)


def _triangulate_indices(idx: np.ndarray, mode, src: str) -> np.ndarray:
    """Index stream + primitive mode -> (nf, 3) int64 triangles.

    ``None``/``TRIANGLES`` groups by threes; strips and fans are triangulated;
    non-triangle modes return an empty face array (the caller skips the primitive).
    """
    idx = np.asarray(idx, np.int64).ravel()
    m = _MODE_TRIANGLES if mode is None else _gltf_nonnegative_integer(mode, "primitive mode", src)
    if m == _MODE_TRIANGLES:
        if idx.size % 3:
            raise ValueError("%s: TRIANGLES primitive has %d indices, not a multiple of 3"
                             % (src, idx.size))
        return idx.reshape(-1, 3)
    if m == _MODE_TRISTRIP:
        if idx.size < 3:
            return np.zeros((0, 3), np.int64)
        a, b, c = idx[:-2], idx[1:-1], idx[2:]
        tris = np.stack([a, b, c], axis=1)
        tris[1::2] = tris[1::2][:, [1, 0, 2]]          # flip winding on odd triangles
        return tris.astype(np.int64)
    if m == _MODE_TRIFAN:
        if idx.size < 3:
            return np.zeros((0, 3), np.int64)
        return np.stack([np.full(idx.size - 2, idx[0]), idx[1:-1], idx[2:]],
                        axis=1).astype(np.int64)
    return np.zeros((0, 3), np.int64)                  # POINTS / LINES* -> no faces


def _iter_mesh_nodes(gltf, src: str):
    """Yield ``(node, mesh_index, world_matrix)`` for every mesh-bearing node,
    composing parent transforms along the scene graph (depth-first)."""
    nodes = getattr(gltf, "nodes", None) or []
    scenes = getattr(gltf, "scenes", None) or []
    scene_i = getattr(gltf, "scene", None)

    def node_index(value, relation):
        index = _gltf_nonnegative_integer(value, "%s node index" % relation, src)
        if index >= len(nodes):
            raise ValueError("%s: %s node index %d out of range for %d nodes" %
                             (src, relation, index, len(nodes)))
        return int(index)

    if scene_i is not None:
        selected_scene = _gltf_nonnegative_integer(scene_i, "scene index", src)
        if selected_scene >= len(scenes):
            raise ValueError("%s: scene index %d out of range for %d scenes" %
                             (src, selected_scene, len(scenes)))
        roots = list(getattr(scenes[selected_scene], "nodes", None) or [])
    elif scenes:
        roots = list(getattr(scenes[0], "nodes", None) or [])
    else:
        child = set()
        for nd in nodes:
            for c in (getattr(nd, "children", None) or []):
                child.add(node_index(c, "child"))
        roots = [i for i in range(len(nodes)) if i not in child]
    if not nodes:
        return
    stack = [(node_index(r, "scene root"), np.eye(4)) for r in reversed(roots)]
    visited = set()
    while stack:
        ni, parent = stack.pop()
        if ni in visited:
            continue
        visited.add(ni)                                 # guard against cyclic graphs
        node = nodes[ni]
        world = parent @ _node_local_matrix(node)
        if not np.isfinite(world).all():
            raise ValueError("glTF node %d world transform contains non-finite values" % ni)
        mi = getattr(node, "mesh", None)
        if mi is not None:
            yield node, _gltf_nonnegative_integer(mi, "node mesh index", src), world
        for c in (getattr(node, "children", None) or []):
            stack.append((node_index(c, "child"), world))


def read_gltf(path: str, *, external: bool = True) -> list:
    """Read a glTF 2.0 / GLB file -> a **scene**: a list of mesh-primitive dicts.

    Each entry is ``{"name": str, "V": (nv,3) float64, "F": (nf,3) int64,
    "transform": (4,4) float64}``, one per triangle-bearing primitive. ``V`` and
    ``F`` are the primitive's *local* geometry (POSITION accessor + triangulated
    indices); ``transform`` is the node's **world** matrix (parent transforms
    composed), with column vectors on the right, so a vertex is placed in the
    scene by ``transform @ [x, y, z, 1]``. Bake it with :func:`read_gltf_merged`.

    Geometry only: materials, textures, normals, vertex colours, animations, skins
    and cameras are not read (see the module docstring). ``TRIANGLES`` primitives
    are read directly, ``TRIANGLE_STRIP`` / ``TRIANGLE_FAN`` are triangulated, and
    ``POINTS`` / ``LINES`` primitives (no faces) are skipped.

    ``external=False`` refuses buffers in other files instead of opening them.

    Reference: glTF 2.0 specification (Khronos Group).

    Raises ``FileNotFoundError`` if the path is missing, ``RuntimeError`` if
    pygltflib is not installed, and ``ValueError`` (naming the path) on a malformed
    file, a declared count over ``MAX_VERTICES`` / ``MAX_FACES``, a buffer range
    that runs past the data, or a non-finite / out-of-range vertex or index.
    """
    src = str(path)
    _stat_or_raise(src)
    _validate_gltf_raw_integers(src, src)
    pygltflib = _need("pygltflib", "read_gltf", "pygltflib")
    try:
        gltf = pygltflib.GLTF2().load(src)
    except (ValueError, FileNotFoundError, RuntimeError):
        raise
    except Exception as e:
        raise ValueError("%s: not a valid glTF/GLB file (%s: %s)"
                         % (src, type(e).__name__, e)) from None
    if gltf is None:
        raise ValueError("%s: could not parse as glTF/GLB" % src)

    buffers = _gltf_buffers(gltf, os.path.dirname(os.path.abspath(src)), src, external)
    meshes = getattr(gltf, "meshes", None) or []
    scene = []
    accessor_cache = {}

    def accessor(ai, *, indices=False):
        ai = _gltf_nonnegative_integer(ai, "accessor index", src)
        key = (ai, indices)
        if key not in accessor_cache:
            accessor_cache[key] = _read_accessor(gltf, buffers, ai, src, indices=indices)
        return accessor_cache[key]
    for node, mi, world in _iter_mesh_nodes(gltf, src):
        if mi < 0 or mi >= len(meshes):
            raise ValueError("%s: node references missing mesh %d" % (src, mi))
        mesh_obj = meshes[mi]
        base = getattr(node, "name", None) or getattr(mesh_obj, "name", None) or ("mesh%d" % mi)
        for pi, prim in enumerate(getattr(mesh_obj, "primitives", None) or []):
            attrs = getattr(prim, "attributes", None)
            pos_ai = getattr(attrs, "POSITION", None) if attrs is not None else None
            if pos_ai is None:
                continue                                # nothing to place (e.g. pure morph target)
            V = _finite_points(accessor(pos_ai)
                                .astype(np.float64), "vertices", src)
            idx_ai = getattr(prim, "indices", None)
            if idx_ai is not None:
                idx = accessor(idx_ai, indices=True).astype(np.int64).ravel()
            else:
                idx = np.arange(V.shape[0], dtype=np.int64)
            F = _triangulate_indices(idx, getattr(prim, "mode", None), src)
            if F.shape[0] == 0:
                continue                                # points/lines primitive -> skip
            _check_count(F.shape[0], "triangles", MAX_FACES, "MAX_FACES", src)
            lo, hi = int(F.min()), int(F.max())
            if lo < 0 or hi >= V.shape[0]:
                raise ValueError("%s: face index %d out of range for %d vertices"
                                 % (src, hi if hi >= V.shape[0] else lo, V.shape[0]))
            name = base if len(getattr(mesh_obj, "primitives", [])) == 1 else "%s[%d]" % (base, pi)
            scene.append({"name": str(name), "V": V, "F": F,
                          "transform": world.astype(np.float64)})
    return scene


def read_gltf_merged(path: str, apply_transforms: bool = True, *, external: bool = True):
    """Read a glTF/GLB and merge every primitive into one ``(V, F)`` mesh.

    The common case for evis: bake each primitive's world *transform* into its
    vertices (when *apply_transforms*) and concatenate, offsetting face indices, so
    the whole scene becomes a single graspable triangle mesh — ``V`` (nv,3) float64,
    ``F`` (nf,3) int64. With ``apply_transforms=False`` the local vertices are kept
    (transforms ignored). Returns two empty arrays for a scene with no triangles.
    Reflections reverse the baked triangle order to preserve orientation.
    鏡映を焼き込むときは、向きを保つように三角形の頂点順を反転する。

    Same backend, ``external`` option, limitations and errors as :func:`read_gltf`.
    """
    scene = read_gltf(path, external=external)
    Vs, Fs, off = [], [], 0
    for m in scene:
        V, F = m["V"], m["F"]
        if apply_transforms:
            T = m["transform"]
            V = V @ T[:3, :3].T + T[:3, 3]
            if np.linalg.slogdet(T[:3, :3])[0] < 0:
                F = F[:, [0, 2, 1]]
        Vs.append(V)
        Fs.append(F + off)
        off += V.shape[0]
    if not Vs:
        return np.zeros((0, 3), np.float64), np.zeros((0, 3), np.int64)
    V = _finite_points(np.concatenate(Vs, axis=0), "vertices", str(path))
    F = np.concatenate(Fs, axis=0).astype(np.int64)
    return V, F


# =========================================================================== #
# LAS / LAZ                                                                    #
# =========================================================================== #
def _scale_rgb(channels: list, src: str) -> np.ndarray:
    """Stack r/g/b -> (N,3) float64 in [0,1] with the 16-bit/8-bit heuristic."""
    C = np.column_stack([np.asarray(c, np.float64) for c in channels])
    if C.size and not np.isfinite(C).all():
        bad = int((~np.isfinite(C)).sum())
        raise ValueError("%s: RGB contains %d non-finite value(s)" % (src, bad))
    # The bit depth is a property of the file, not of each channel: decide it
    # ONCE from all three. ★ Per-channel, a 16-bit orange scene whose blue stays
    # <= 255 (in 16-bit units) had blue divided by 255 -> 0.78 instead of 0.003.
    if C.size and np.isfinite(C).all():
        C = C / (65535.0 if C.max() > 255.0 else 255.0)
    return np.clip(C, 0.0, 1.0)


def _check_las_header(src: str) -> None:
    """Refuse a LAS / LAZ file whose header declares more records than the file can hold, before laspy reads them.

    laspy reads one record after the other up to the declared number: a 2 kB file with a damaged count ran for hours or took gigabytes.
    Sizes from the ASPRS LAS specification 1.0 to 1.4: 54 bytes for the header of a variable length record, 60 for an extended one.
    Anything that is not a LAS header is left to laspy.
    """
    size = os.path.getsize(src)
    with open(src, "rb") as fh:
        head = fh.read(375)
    if head[:4] != b"LASF" or len(head) < 111:
        return
    header_size, start, n_vlr, point_format, record_length, n_points = struct.unpack_from("<HIIBHI", head, 94)
    extended = head[24] == 1 and head[25] >= 4 and len(head) >= 255
    if header_size + 54 * n_vlr > size:
        raise ValueError("%s: the header declares %d variable length records, but the file (%d bytes) has room for %d at most; the file is "
                         "damaged or cut off" % (src, n_vlr, size, max(0, (size - header_size) // 54)))
    if extended:
        first, n_evlr, n_points = struct.unpack_from("<QIQ", head, 235)
        if n_evlr and first + 60 * n_evlr > size:
            raise ValueError("%s: the header declares %d extended variable length records from byte %d, but the file has %d bytes; the file "
                             "is damaged or cut off" % (src, n_evlr, first, size))
    _check_count(n_points, "points", MAX_POINTS, "MAX_POINTS", src)
    if not point_format & 0xC0 and start + n_points * record_length > size:      # the top bits mark compressed points (LAZ)
        raise ValueError("%s: the header declares %d points of %d bytes from byte %d, but the file has only %d bytes (%d points); the file "
                         "is damaged or cut off" % (src, n_points, record_length, start, size,
                                                    max(0, (size - start) // record_length) if record_length else 0))


def read_las(path: str):
    """Read a LAS / LAZ point cloud -> ``(P, attrs)``.

    ``P`` is (N, 3) float64 in the file's metric coordinates: the ASPRS header
    scale and offset are applied (``coord = X*scale + offset``). No CRS
    reprojection is performed — the points stay in whatever system the file uses.
    ``.laz`` is handled by laspy's lazrs backend.

    ``attrs`` is a dict of whichever per-point arrays the point format carries,
    among: ``intensity``, ``classification``, ``return_number`` (integer arrays),
    ``red`` / ``green`` / ``blue`` (returned together as ``rgb``, an (N,3) float64
    array in [0,1] — see the module docstring for the 16-bit/8-bit scaling
    heuristic) and ``gps_time`` (float64).

    Reference: ASPRS LAS Specification.

    Raises ``FileNotFoundError`` if the path is missing, ``RuntimeError`` if laspy
    is not installed, and ``ValueError`` (naming the path) on a broken file or a
    point count over ``MAX_POINTS``.
    """
    src = str(path)
    _stat_or_raise(src)
    laspy = _need("laspy", "read_las", "laspy lazrs")
    _check_las_header(src)
    try:
        with laspy.open(src) as reader:                 # header first: check count before reading
            n = int(reader.header.point_count)
            _check_count(n, "points", MAX_POINTS, "MAX_POINTS", src)
            las = reader.read()
    except (ValueError, FileNotFoundError, RuntimeError):
        raise
    except Exception as e:
        raise ValueError("%s: not a valid LAS/LAZ file (%s: %s)"
                         % (src, type(e).__name__, e)) from None

    P = _finite_points(np.column_stack([np.asarray(las.x, np.float64),
                                        np.asarray(las.y, np.float64),
                                        np.asarray(las.z, np.float64)]), "points", src)
    dims = set(las.point_format.dimension_names)
    attrs: dict = {}
    if "intensity" in dims:
        attrs["intensity"] = np.asarray(las.intensity)
    if "classification" in dims:
        attrs["classification"] = np.asarray(las.classification)
    if "return_number" in dims:
        attrs["return_number"] = np.asarray(las.return_number)
    if {"red", "green", "blue"} <= dims:
        attrs["rgb"] = _scale_rgb([las.red, las.green, las.blue], src)
    if "gps_time" in dims:
        gps_time = np.asarray(las.gps_time, np.float64)
        if gps_time.size and not np.isfinite(gps_time).all():
            bad = int((~np.isfinite(gps_time)).sum())
            first = int(np.flatnonzero(~np.isfinite(gps_time))[0])
            raise ValueError("%s: gps_time contains %d non-finite value(s) (first at index %d)"
                             % (src, bad, first))
        attrs["gps_time"] = gps_time
    return P, attrs


# =========================================================================== #
# PCD (ascii / binary / binary_compressed)                                     #
# =========================================================================== #
def _read_pcd_bytes(src: str) -> bytes:
    """Read one PCD file into bounded bytes, without a second path open."""
    if not os.path.isfile(src):
        raise FileNotFoundError(src)
    with open(src, "rb") as fh:
        size = os.fstat(fh.fileno()).st_size
        if size == 0:
            raise ValueError("%s is empty" % src)
        if size > MAX_FILE_BYTES:
            raise ValueError("%s is %d bytes, over the %d-byte cap (meshio_opt.MAX_FILE_BYTES)"
                             % (src, size, MAX_FILE_BYTES))
        data = fh.read()
    if len(data) != size:
        raise ValueError("%s changed while it was being read (expected %d bytes, got %d)"
                         % (src, size, len(data)))
    return data


def _pcd_metadata(data: bytes, src: str):
    """Parse the same bounded header prefix that pypcd4 reads."""
    from pypcd4.pypcd4 import MetaData

    lines = []
    stream = io.BytesIO(data)
    header_end = 0
    try:
        for bline in stream:
            line = bline.decode(encoding="utf-8").strip()
            if line.startswith("#") or not line:
                continue
            lines.append(line)
            header_end = stream.tell()
            if line.startswith("DATA") or len(lines) >= 10:
                break
        metadata = MetaData.parse_header(lines)
    except (UnicodeDecodeError, TypeError, ValueError, IndexError, KeyError) as e:
        raise ValueError("%s: not a valid PCD file (%s: %s)" %
                         (src, type(e).__name__, e)) from None
    return metadata, header_end


def _check_pcd_header(data: bytes, src: str, metadata, header_end: int) -> None:
    """Reject PCD declarations that would make pypcd4 allocate too much."""
    fields = tuple(metadata.fields)
    sizes = tuple(int(value) for value in metadata.size)
    types = tuple(metadata.type)
    counts = tuple(int(value) for value in metadata.count)
    if not (len(fields) == len(sizes) == len(types) == len(counts)):
        raise ValueError("%s: PCD FIELDS, SIZE, TYPE, and COUNT lengths must match" % src)
    count_total = sum(counts)
    if count_total > MAX_PCD_COUNT:
        raise ValueError("%s: PCD COUNT total %d over the %d cap "
                         "(meshio_opt.MAX_PCD_COUNT)"
                         % (src, count_total, MAX_PCD_COUNT))
    points = _check_count(int(metadata.points), "points", MAX_POINTS, "MAX_POINTS", src)
    itemsize = sum(size * count for size, count in zip(sizes, counts))
    payload_bytes = len(data) - header_end
    encoding = str(metadata.data.value if hasattr(metadata.data, "value") else metadata.data)
    if points == 0 or encoding == "ascii":
        return
    expected = points * itemsize
    if encoding == "binary":
        if expected > payload_bytes:
            raise ValueError("%s: PCD binary payload has %d bytes, needs %d (size mismatch)"
                             % (src, payload_bytes, expected))
        return
    if payload_bytes < 8:
        raise ValueError("%s: PCD binary_compressed payload is missing its 8-byte size header"
                         % src)
    compressed_size, uncompressed_size = struct.unpack_from("<II", data, header_end)
    if compressed_size > payload_bytes - 8:
        raise ValueError("%s: PCD compressed payload declares %d bytes, only %d remain"
                         % (src, compressed_size, payload_bytes - 8))
    if uncompressed_size != expected:
        raise ValueError("%s: PCD uncompressed size %d != %d (points x itemsize)"
                         % (src, uncompressed_size, expected))
    if uncompressed_size > (_LZF_MAX_EXPANSION * compressed_size
                            + _LZF_EXPANSION_ALLOWANCE):
        raise ValueError("%s: PCD decoded payload %d bytes exceeds the LZF "
                         "expansion bound for %d compressed bytes"
                         % (src, uncompressed_size, compressed_size))
    if uncompressed_size > MAX_DECODED_BYTES:
        raise ValueError("%s: PCD decoded payload %d bytes over the %d-byte cap "
                         "(meshio_opt.MAX_DECODED_BYTES)"
                         % (src, uncompressed_size, MAX_DECODED_BYTES))


def read_pcd(path: str):
    """Read a PCD point cloud -> ``(P, attrs)``.

    Handles all three PCL layouts — ``ascii``, ``binary`` and
    ``binary_compressed`` — the last of which :func:`mesh.read_points` cannot read.
    ``P`` is (N, 3) float64 from the ``x`` / ``y`` / ``z`` fields. ``attrs`` carries
    ``rgb`` (an (N,3) float64 array in [0,1]) when the cloud has either a packed
    ``rgb`` field (PCL's float-packed convention) or separate ``r`` / ``g`` / ``b``
    fields; both are divided by 255 and clipped. Other fields (normals, labels, intensity) are not
    returned; a warning names them, once. :func:`cloudio.cloud_read` returns every field.

    Reference: PCL Point Cloud Data (PCD) file format.

    Raises ``FileNotFoundError`` if the path is missing, ``RuntimeError`` if pypcd4
    is not installed, and ``ValueError`` (naming the path) on a broken file, a point
    count over ``MAX_POINTS``, a decoded payload over ``MAX_DECODED_BYTES``, or a
    cloud lacking x/y/z fields.  PCD headers are checked before pypcd4 allocates;
    the declared ``points * itemsize`` must match the compressed header's
    uncompressed size before the backend is called, the LZF expansion ratio is
    bounded, and the decoded-size cap is enforced before LZF allocates.
    圧縮データは展開前に宣言サイズ・LZF 展開率・上限を検査し、危険な入力を拒否する。
    """
    src = str(path)
    data = _read_pcd_bytes(src)
    _need("pypcd4", "read_pcd", "pypcd4")
    from pypcd4 import PointCloud

    metadata, header_end = _pcd_metadata(data, src)
    _check_pcd_header(data, src, metadata, header_end)
    try:
        pc = PointCloud.from_fileobj(io.BytesIO(data))
    except Exception as e:
        raise ValueError("%s: not a valid PCD file (%s: %s)"
                         % (src, type(e).__name__, e)) from None

    fields = tuple(pc.fields)
    low = [f.lower() for f in fields]
    for axis in ("x", "y", "z"):
        if axis not in low:
            raise ValueError("%s: PCD has no %r field (fields: %s)"
                             % (src, axis, ", ".join(fields) or "none"))
    n = int(pc.points)
    _check_count(n, "points", MAX_POINTS, "MAX_POINTS", src)

    def col(name):
        return np.asarray(pc.pc_data[fields[low.index(name)]], np.float64)

    P = _finite_points(np.column_stack([col("x"), col("y"), col("z")]), "points", src)
    attrs: dict = {}
    if "rgb" in low or "rgba" in low:
        packed = np.asarray(pc.pc_data[fields[low.index("rgb" if "rgb" in low else "rgba")]])
        dec = np.asarray(PointCloud.decode_rgb(packed.ravel())).reshape(-1, 3).astype(np.float64)
        attrs["rgb"] = np.clip(dec / 255.0, 0.0, 1.0)
    elif {"r", "g", "b"} <= set(low):
        attrs["rgb"] = np.clip(np.column_stack([col("r"), col("g"), col("b")]) / 255.0, 0.0, 1.0)
    from mesh import _POINT_COLUMNS, _tell_left_out
    _tell_left_out("read_pcd", [f for f in low if f not in _POINT_COLUMNS])
    return P, attrs


# =========================================================================== #
# Introspection                                                                #
# =========================================================================== #
#: Extension -> optional reader. glTF/GLB return a scene (list of dicts); LAS/LAZ
#: and PCD return ``(points, attrs)``.
OPT_FORMATS = {
    ".gltf": read_gltf,
    ".glb": read_gltf,
    ".las": read_las,
    ".laz": read_las,
    ".pcd": read_pcd,
}


def formats_available() -> dict:
    """Report which optional backends are importable here -> ``{format: bool}``.

    Keys ``gltf`` (pygltflib), ``las`` (laspy), ``laz`` (laspy + a LAZ backend:
    lazrs or laszip), ``pcd`` (pypcd4). ``True`` means the reader for that format
    will run without raising the ``pip install`` ``RuntimeError``."""
    laspy_ok = _can_import("laspy")
    return {
        "gltf": _can_import("pygltflib"),
        "las": laspy_ok,
        "laz": laspy_ok and (_can_import("lazrs") or _can_import("laszip")),
        "pcd": _can_import("pypcd4"),
    }
