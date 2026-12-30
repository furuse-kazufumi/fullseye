"""cadstress.py -- from the shape of a part to its stress: read a STEP file, and calculate the stress under supports and loads (provisional).

Units: mm, N, MPa.  Flat parts of one thickness are calculated as a plate that is loaded in its own plane (plane stress), everything else as a
solid with the elements of ``softbody``.  Nothing here says that a part is safe.
"""
from __future__ import annotations

import json
import os
import re
import tempfile

import numpy as np

import cadplane as _plane

__all__ = ["cad_read_step", "cad_solve_stress"]

_NOT_CHECKED = ("yielding", "buckling", "fatigue", "contact and bolts", "heat and residual stress", "whether the supports and loads are those of the real part")


# --------------------------------------------------------------------------- #
# STEP
# --------------------------------------------------------------------------- #
def _step_units(text):
    """Length units assigned to STEP geometry / STEP の形状に割り当てられた長さの単位。"""
    t = re.sub(r"\s+", "", text.upper())
    found = {}
    for m in re.finditer(r"(#\d+)=\(([^;]*LENGTH_UNIT\(\)[^;]*)\);", t):
        named = re.search(r"CONVERSION_BASED_UNIT\('([^']*)'", m[2])
        si = re.search(r"SI_UNIT\((\.[A-Z]+\.|\$),\.METRE\.\)", m[2])
        if named:
            found[m[1]] = (named[1].lower(), True)
        elif si:
            found[m[1]] = ({"$": "m", ".MILLI.": "mm", ".CENTI.": "cm", ".MICRO.": "um"}.get(si[1], si[1].strip(".").lower() + "metre"), False)
    contexts = re.findall(r"GLOBAL_UNIT_ASSIGNED_CONTEXT\(\(([^()]*)\)\)", t)
    if contexts:
        return sorted({found[ref][0] for context in contexts for ref in context.split(",") if ref in found})
    # Without a context, prefer a named unit to its SI basis / 文脈がなければ換算元の SI 単位より名前付き単位を優先。
    return sorted({n for n, conv in found.values() if conv} or {n for n, _ in found.values()})


def _glb_triangles(data):
    """GLB vertices (metres), triangles and part ranges / GLB の頂点 (m)、三角形、部品別の範囲。"""
    try:
        if data[:8] != b"glTF\x02\0\0\0" or int.from_bytes(data[8:12], "little") != len(data):
            raise ValueError("invalid GLB header")
        n = int.from_bytes(data[12:16], "little")
        if data[16:20] != b"JSON" or data[24 + n:28 + n] != b"BIN\0" or int.from_bytes(data[20 + n:24 + n], "little") != len(data) - 28 - n:
            raise ValueError("invalid GLB chunks")
        doc, blob = json.loads(data[20:20 + n]), memoryview(data)[28 + n:]
        kinds = {5121: "<u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}

        def table(i):
            a = doc["accessors"][i]
            v = doc["bufferViews"][a["bufferView"]]
            w, kind = {"SCALAR": 1, "VEC3": 3}[a["type"]], np.dtype(kinds[a["componentType"]])
            at, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", 0)
            if step and step != w * kind.itemsize:
                return np.ndarray((a["count"], w), kind, blob, at, (step, kind.itemsize)).copy()
            return np.frombuffer(blob, kind, a["count"] * w, at).reshape(-1, w)
        V, F, parts, count, n_faces = [], [], [], 0, 0

        def walk(i, M, path, names):
            nonlocal count, n_faces
            if i < 0 or i in path or len(path) > 64:
                raise ValueError("invalid or deeply nested node hierarchy")
            node = doc["nodes"][i]
            path = (*path, i)
            names = (*names, node.get("name") or "")
            A = np.eye(4)
            if "matrix" in node:
                A = np.array(node["matrix"], float).reshape(4, 4).T
            else:
                x, y, z, w = node.get("rotation", (0, 0, 0, 1))
                A[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                                      [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * node.get("scale", (1, 1, 1))
                A[:3, 3] = node.get("translation", (0, 0, 0))
            M = M @ A
            winding = np.linalg.slogdet(M[:3, :3])[0]
            if not np.isfinite(M).all() or not winding:
                raise ValueError("a node transform is not finite or invertible")
            if "mesh" in node:
                mesh = doc["meshes"][node["mesh"]]
                v_start, f_start = count, n_faces
                for pr in mesh["primitives"]:
                    if pr.get("mode", 4) != 4:
                        continue
                    v = table(pr["attributes"]["POSITION"]).astype(float)
                    f = table(pr["indices"]).reshape(-1, 3).astype(np.int64) if "indices" in pr else np.arange(len(v)).reshape(-1, 3)
                    if len(f) and f.max() >= len(v):
                        raise ValueError("a triangle names a vertex that does not exist")
                    V.append(v @ M[:3, :3].T + M[:3, 3])
                    F.append((f if winding > 0 else f[:, ::-1]) + count)
                    count += len(v)
                    n_faces += len(f)
                if n_faces > f_start:
                    mesh_name = mesh.get("name")
                    name = node.get("name") or mesh_name or f"node {i}"
                    transform = M.copy()
                    transform[:3, 3] *= 1000
                    parts.append({"name": name, "mesh_name": mesh_name, "occurrence_path": path, "node_names": names, "transform": transform.tolist(),
                                  "vertices": (v_start, count), "triangles": (f_start, n_faces)})
            for c in node.get("children", ()):
                walk(c, M, path, names)
        for i in doc["scenes"][doc.get("scene", 0)]["nodes"]:
            walk(i, np.eye(4), (), ())
    except (KeyError, IndexError, TypeError, ValueError, OverflowError) as e:
        raise ValueError(f"the converted file could not be read: {e}") from None
    if not parts:
        raise ValueError("the STEP file holds no surface")
    return np.concatenate(V), np.concatenate(F), parts


def _step_face_components(V, F):
    """Label faces connected by shared vertices / 頂点を共有する面に連結成分の番号を付ける。"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    edges = np.concatenate([F[:, :2], F[:, 1:]])
    graph = coo_matrix((np.ones(len(edges), dtype=bool), edges.T), shape=(len(V), len(V)))
    return connected_components(graph, directed=False)[1][F[:, 0]]


def _step_piece_count(V, F, size):
    """Count the separate pieces after joining corners that lie at one place / 同じ位置の角をつないでから、離れた塊を数える。"""
    from meshrepair import weld_vertices

    return len(np.unique(_step_face_components(*weld_vertices(V, F, tol=2e-6 * float(size.max())))))


def _step_shell_orientation_issue(V, F, six):
    """Check nesting of separate shells / 独立した殻の入れ子と向きを確認する。"""
    labels = _step_face_components(V, F)
    _, groups, count = np.unique(labels, return_inverse=True, return_counts=True)
    if len(count) == 1:
        return None

    from softmesh import _winding_number

    shells = np.split(F[np.argsort(groups)], np.cumsum(count)[:-1])
    lower, upper = np.empty((len(shells), 3)), np.empty((len(shells), 3))
    for i, faces in enumerate(shells):
        points = V[faces.ravel()]
        lower[i], upper[i] = points.min(axis=0), points.max(axis=0)
    for i, signed in enumerate(np.bincount(groups, weights=six)):
        # The bounding box only filters candidates. Cavities must face inward.
        # 外接箱は候補の絞り込み用。空洞の面は内向きでなければならない。
        candidates = np.flatnonzero(((lower < lower[i]) & (upper > upper[i])).all(axis=1))
        point = V[shells[i][0, :1]]
        depth = sum(abs(_winding_number(point, V, shells[j])[0]) > 0.5 for j in candidates)
        if depth % 2 and signed >= 0:
            return "has an inner shell whose triangles face away from the cavity"
        if depth % 2 == 0 and signed <= 0:
            return "has a shell with no positive volume. Its triangles may face inward"
    return None


def _step_mass_properties(V, F, name):
    """Mass properties from balanced edges and signed shells / 両方向が釣り合う辺と殻の符号から体積と重心を求める。"""
    def unavailable(reason):
        return None, None, f"part {name!r} {reason}. Volume and centroid unavailable"

    if not len(F):
        return unavailable("has no usable triangles")
    a, b = F.ravel(), F[:, [1, 2, 0]].ravel()
    _, inverse, counts = np.unique(np.minimum(a, b) * len(V) + np.maximum(a, b), return_inverse=True, return_counts=True)
    forward = np.bincount(inverse.ravel(), weights=a < b)
    open_edges = int(np.count_nonzero(counts == 1))
    bad_edges = int(np.count_nonzero((counts > 1) & (2 * forward != counts)))
    if open_edges or bad_edges:
        issues = []
        if open_edges:
            issues.append(f"{open_edges} open edge" + ("s" if open_edges != 1 else ""))
        if bad_edges:
            issues.append(f"triangles running unevenly in the two directions along {bad_edges} "
                          + ("edge" if bad_edges == 1 else "edges"))
        return unavailable("has " + " and ".join(issues))
    origin = V[F[0, 0]]
    a, b, c = (V[F[:, i]] - origin for i in range(3))
    six = np.einsum("ij,ij->i", a, np.cross(b - a, c - a))
    total = float(six.sum())
    volume = total / 6
    if not np.isfinite(volume) or volume <= 0:
        return unavailable("is turned inside out (negative signed volume)" if volume < 0 else
                           "has no positive, finite volume")
    issue = _step_shell_orientation_issue(V, F, six)
    if issue:
        return unavailable(issue)
    centroid = origin + np.einsum("i,ij->j", six, a + b + c) / total / 4
    if not np.isfinite(centroid).all():
        return unavailable("has a centroid that could not be calculated")
    return volume, centroid, None


def _step_file_mass_properties(properties):
    """Combine checked parts by their volumes / 検証済み部品を体積で重み付けして合算する。"""
    warnings = [warning for _, _, warning in properties if warning is not None]
    if len(warnings) > 5:
        warnings = warnings[:5] + [f"and {len(warnings) - 5} more parts with volume and centroid unavailable"]
    if not properties or warnings:
        return None, None, warnings
    volumes, centers, _ = zip(*properties)
    volume = sum(volumes)
    if np.isfinite(volume):
        centroid = (np.asarray(volumes) / volume) @ np.asarray(centers)
        if np.isfinite(centroid).all():
            return volume, centroid, []
    return None, None, ["the combined volume or centroid could not be calculated"]


def _cascadio_mesh(cascadio, path, text, tol):
    """Convert a STEP scene and keep each mesh occurrence / STEP を変換し、配置ごとにメッシュを保持する。"""
    from meshrepair import weld_vertices

    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "part.glb")
        try:
            code = cascadio.step_to_glb(path, out, tol_linear=tol, tol_angular=0.15)
        except (ValueError, RuntimeError, OSError) as exc:
            raise ValueError(f"cascadio could not convert the STEP file: {exc}") from None
        if code or not os.path.isfile(out):
            raise ValueError(f"the STEP file could not be converted (cascadio returned {code})")
        with open(out, "rb") as f:
            V, F, nodes = _glb_triangles(f.read())
    V *= 1000.0  # GLB coordinates are in metres / GLB の座標はメートル単位。
    size = np.ptp(V, axis=0)
    has_solids, source_surfaces, solid_count, warn = True, [], None, []
    identify_surfaces = bool(re.search(
        r"\b(?:(?:SHELL|FACE)_BASED_SURFACE_MODEL|MANIFOLD_SURFACE_SHAPE_REPRESENTATION|OPEN_SHELL)\s*\(", text, flags=re.I))
    from stepmesh import _construction_inventory

    try:
        has_solids, source_surfaces, solid_count = _construction_inventory(text)
        has_solids = has_solids or not source_surfaces
    except (ValueError, KeyError, IndexError, TypeError, OverflowError):
        if identify_surfaces:
            warn.append("cascadio could not identify the STEP construction surfaces; solid volume and centroid unavailable")
    pieces, parts, surfaces, matched = [], [], [], set()
    nv = nf = 0
    for node in nodes:
        start, stop = node["vertices"]
        vr = V[start:stop]
        fr = F[slice(*node["triangles"])] - start
        v, f = weld_vertices(vr, fr, tol=2e-6 * float(np.ptp(vr, axis=0).max()))
        node["vertices"], node["triangles"] = (nv, nv + len(v)), (nf, nf + len(f))
        pieces.append((v, f + nv))
        nv += len(v)
        nf += len(f)
        labels = {name.strip() for name in (*node["node_names"], node["mesh_name"] or "")}
        known = [s for s in source_surfaces if labels & s["aliases"]]
        if not has_solids and len(nodes) == 1:
            known = source_surfaces
        if known or not has_solids:
            matched.update(s["id"] for s in known)
            node["source_surfaces"] = [s["name"] for s in known]
            surfaces.append(node)
        else:
            parts.append(node)
    missing = [s for s in source_surfaces if s["id"] not in matched]
    for surface in missing:
        surfaces.append({"name": surface["name"], "id": int(surface["id"]), "vertices": None, "triangles": None})
    complete = not warn and (not has_solids or not missing)
    if has_solids and missing:
        names = ", ".join(repr(s["name"]) for s in missing)
        warn.append(f"cascadio could not match construction surfaces {names} to separate mesh nodes; solid volume and centroid unavailable")
    V, F = (np.concatenate(arrays) for arrays in zip(*pieces))
    if not len(F):
        raise ValueError("the STEP file holds no usable triangles")
    return V, F, size, parts, surfaces, solid_count, warn, complete


def cad_read_step(path, *, tolerance_mm=0.01) -> dict:
    """STEP ファイルの部品を、mm の三角形の形として読み、宣言された単位と外形の寸法を添えて返す。

    Read a part from a STEP file as triangles in mm, with the unit that the file declares and the outer size.

    Uses ``cascadio`` when installed (``pip install "fullseye[step]"``), otherwise the built-in ``stepmesh`` reader.
    ``tolerance_mm`` is a tessellation target. The real distance from the CAD surface to the mesh can exceed it.
    With cascadio that distance is unmeasured. Compare ``size_mm`` with the drawing before using the mesh.
    オプションの cascadio を優先し、なければ内蔵リーダーを使う。実際の曲面からメッシュまでの距離は目標値を超える場合がある。
    cascadio ではその距離を計測しない。使用前に ``size_mm`` を図面と照合する。

    Args:
        path: a ``.step`` or ``.stp`` file.
        tolerance_mm: requested tessellation tolerance in mm.

    Returns:
        ``vertices_mm (N,3)``, ``faces (M,3)``, ``size_mm`` (x, y, z), ``volume_mm3``, ``centroid_mm``, ``unit_in_file``
        (``None`` when the file names none; mm is then assumed), ``backend``, ``warnings`` and ``source``.
        ``bodies`` counts the separate pieces of the mesh: triangles that share a corner belong to one piece.
        ``part_count`` counts the named parts, the entries in ``parts``. One part can hold several pieces.
        ``solids`` counts the solids that the file places, touching or not, and is ``None`` when the reader cannot tell.
        ``parts`` lists named mesh occurrences with half-open vertex and triangle ranges and
        column-vector transforms from local mm to world mm. ``surfaces`` lists independent construction surfaces.
        Their ranges are ``None`` when the reader cannot isolate their triangles. The mesh includes all returned ranges.
        ``sampled_chord_error_mm`` is only available with stepmesh. ``tolerance_mm`` records the target.
        Volume and centroid combine the individually checked solid parts and are ``None`` for open, inverted or ambiguous geometry.
        ``mass_properties_reason`` explains unavailable volume and centroid.
        Parts that overlap are counted twice: two copies in the same place give twice the volume.
        :func:`cad_solve_stress` takes the table as its shape.
        部品と構築面は別々に名前と範囲を返す。体積と重心は部品別の検証結果から求め、検証できない場合は ``None``。
        ``bodies`` はメッシュの離れた塊の数で、角を共有する三角形は 1 つの塊に数える。
        ``part_count`` は名前のある部品の数(``parts`` の行数)で、1 つの部品に塊が 2 つ以上あることもある。
        ``solids`` はファイルが配置するソリッドの数で、触れていても別に数え、分からない時は ``None``。
        体積と重心を返せない理由も添える。

    Raises:
        ValueError: the file is missing or invalid, the reader refuses it, or it holds no usable triangles.

    呼び出し例 / call example::

        import cadstress
        part = cadstress.cad_read_step("bracket.step")
        print(part["backend"], part["unit_in_file"], part["size_mm"])
    """
    path = os.fspath(path)
    tol = _positive(tolerance_mm, "tolerance_mm")
    if not os.path.isfile(path):
        raise ValueError(f"no such file: {path}")
    try:
        import cascadio
    except ModuleNotFoundError as exc:
        if exc.name != "cascadio":
            raise ImportError("the installed cascadio STEP reader could not load a dependency") from exc
        cascadio = None
    except ImportError as exc:
        raise ImportError("the installed cascadio STEP reader could not be loaded") from exc
    if cascadio is None:
        from stepmesh import MAX_BYTES, StepError, _read_text, read_step_mesh

        try:
            text = _read_text(os.path.abspath(path), MAX_BYTES)
        except StepError as exc:
            raise StepError(f'stepmesh: {exc}. For the optional reader, run pip install "fullseye[step]".') from None
    else:
        with open(path, encoding="latin1") as stream:
            text = stream.read()
    text = re.sub(r"/\*.*?\*/|'(?:[^']|'')*'", lambda m: " " if m[0].startswith("/*") else m[0], text, flags=re.S).lstrip()
    header = re.match(r"ISO-10303-21\s*;", text, flags=re.I)
    if header is None:
        raise ValueError("this is not a STEP file (it does not start with ISO-10303-21)")
    units = _step_units(text)
    sampled = None
    if cascadio is None:
        backend = "stepmesh"
        if not text.startswith("ISO-10303-21;"):
            text = "ISO-10303-21;" + text[header.end():]
        try:
            (V, F), info = read_step_mesh(text, chord_tol_mm=tol, return_info=True)
        except StepError as exc:
            raise StepError(f"stepmesh: {exc}", reason=exc.reason, detail=exc.detail) from None
        size = np.ptp(V, axis=0)
        parts = [part for part in info["parts"] if part["solids"]]
        surfaces = [{"name": item["name"] or f"{item['type']} #{item['id']}", "id": int(item["id"]),
                     "vertices": None, "triangles": None} for item in info["omitted_surface_models"]]
        sampled, complete = info["sampled_chord_error_mm"], info["closed"]
        solid_count = info["solids_in_file"]
        reader_warnings = [] if complete else ["stepmesh could not reconstruct every solid as a closed mesh"]
    else:
        backend = "cascadio"
        V, F, size, parts, surfaces, solid_count, reader_warnings, complete = _cascadio_mesh(cascadio, path, text, tol)

    warn = []
    if not units:
        warn.append("the file names no length unit; mm is assumed")
    if len(units) > 1:
        warn.append(f"the file names several length units: {', '.join(units)}")
    if size.max() > 5000 or size.max() < 0.5:
        warn.append(f"the part is {size.max():.4g} mm long; is the unit in the file ({', '.join(units) or 'none'}) right?")
    if solid_count is None:
        warn.append("The number of solids is unknown. A stress calculation needs one solid.")
    elif solid_count != 1:
        warn.append(f"The file holds {solid_count} solids. A stress calculation needs one solid.")
    if surfaces:
        names = ", ".join(dict.fromkeys(repr(name) for surface in surfaces for name in (surface.get("source_surfaces") or [surface["name"]])))
        if backend == "stepmesh":
            warn.append(f"stepmesh left out construction surfaces {names}; to read them, run pip install \"fullseye[step]\"")
        else:
            warn.append(f"the file includes construction surfaces: {names}")
    warn.extend(reader_warnings)
    properties = []
    for part in parts:
        start, stop = part["vertices"]
        properties.append(_step_mass_properties(V[start:stop], F[slice(*part["triangles"])] - start, part["name"]))
    volume, centroid, mass_warnings = _step_file_mass_properties(properties)
    warn.extend(mass_warnings)
    if not complete:
        volume = centroid = None
    reason = None
    if volume is None:
        reason = ". ".join(reader_warnings + mass_warnings) or "the STEP file contains no solid parts"
    return {"vertices_mm": V, "faces": F, "size_mm": size, "volume_mm3": volume, "centroid_mm": centroid,
            "mass_properties_reason": reason, "unit_in_file": ", ".join(units) or None, "warnings": warn,
            "part_count": len(parts), "solids": solid_count, "bodies": _step_piece_count(V, F, size), "source": os.path.basename(path),
            "backend": backend, "parts": parts, "surfaces": surfaces, "tolerance_mm": tol, "sampled_chord_error_mm": sampled}


# --------------------------------------------------------------------------- #
# shape
# --------------------------------------------------------------------------- #
def _positive(v, name):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number, got {type(v).__name__}") from None
    if not (np.isfinite(x) and x > 0):
        raise ValueError(f"{name} must be above 0 and finite, got {v!r}")
    return x


def _read_shape(shape, thickness_mm, mm_per_px):
    """-> dict(outline, holes, t, z0, axes) for something flat, or dict(V, F, why)."""
    if isinstance(shape, dict) and "outline_mm" in shape:
        if set(shape) - {"outline_mm", "holes_mm", "thickness_mm"}:
            raise ValueError(f"an outline has the keys outline_mm, holes_mm and thickness_mm, got {sorted(map(str, shape))}")
        t = _positive(shape.get("thickness_mm", thickness_mm), "thickness_mm")
        return dict(loops=(shape["outline_mm"], shape.get("holes_mm") or []), t=t, z0=0.0, axes=(0, 1, 2), why="an outline with a thickness was given")
    if isinstance(shape, dict) and "vertices_mm" in shape and "faces" in shape:
        if shape.get("volume_mm3", 1) is None:
            raise ValueError("the STEP result has no valid solid volume; a stress calculation needs a closed solid")
        solids = shape.get("solids")
        if solids is not None and solids != 1:
            raise ValueError(f"The STEP result has {solids} solids. A stress calculation needs one solid.")
        if solids is None and shape.get("bodies", 1) > 1:
            raise ValueError(f"the shape has {shape['bodies']} separate bodies; a stress calculation needs one connected part")
        V, F = shape["vertices_mm"], shape["faces"]
        if shape.get("surfaces") and len(shape.get("parts", ())) == 1:
            part = shape["parts"][0]
            start, stop = part["vertices"]
            V, F = V[start:stop], F[slice(*part["triangles"])] - start
    elif isinstance(shape, (tuple, list)) and len(shape) == 2:
        V, F = shape
    elif isinstance(shape, np.ndarray) and shape.ndim == 2 and shape.dtype == bool:
        if mm_per_px is None or thickness_mm is None:
            raise ValueError("a picture region needs mm_per_px and thickness_mm")
        return dict(loops=_plane.region_outline(shape, _positive(mm_per_px, "mm_per_px")), t=_positive(thickness_mm, "thickness_mm"), z0=0.0, axes=(0, 1, 2),
                    why="a picture region with a thickness was given")
    else:
        raise ValueError("shape must be the result of cad_read_step, (vertices, triangles) in mm, {'outline_mm', 'holes_mm', 'thickness_mm'}, or a true/false picture region")
    from meshrepair import weld_vertices
    V, F = np.asarray(V, float), np.asarray(F)
    if V.ndim != 2 or V.shape[1:] != (3,) or not len(V) or not np.isfinite(V).all():
        raise ValueError("the vertices must be an (N, 3) table of finite numbers in mm")
    if F.ndim != 2 or F.shape[1:] != (3,) or not len(F) or F.dtype.kind not in "iu" or F.min() < 0 or F.max() >= len(V):
        raise ValueError("the triangles must be an (M, 3) table of vertex numbers")
    size = np.ptp(V, axis=0)
    V, F = weld_vertices(V, F, tol=1e-7 * float(size.max()))
    solid = dict(V=V, F=F, size=np.ptp(V, axis=0))
    way = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]).astype(np.int64)
    if not np.array_equal(np.sort(way[:, 0] * len(V) + way[:, 1]), np.sort(way[:, 1] * len(V) + way[:, 0])):
        raise ValueError("the surface is open, or its triangles are not turned the same way; a stress calculation needs a closed solid")
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-300)
    for k in np.argsort(size):
        k = int(k)
        lo, hi = V[:, k].min(), V[:, k].max()
        eps = 1e-6 * size.max()
        cap = abs(n[:, k]) > 1 - 1e-6
        if ((V[:, k] - lo < eps) | (hi - V[:, k] < eps)).all() and (cap | (abs(n[:, k]) < 1e-6)).all():
            axes = (k + 1) % 3, (k + 2) % 3
            if hi - lo > 0.25 * size[list(axes)].min():
                return dict(solid, why=f"the part is {hi - lo:.4g} mm thick, more than a quarter of its width: calculated as a solid")
            top = F[cap & (V[F].mean(1)[:, k] > 0.5 * (lo + hi))]
            nx = {}
            have = {(int(a), int(b)) for f in top for a, b in zip(f, np.roll(f, -1))}
            for a, b in have:
                if (b, a) not in have:
                    if a in nx:
                        return dict(solid, why="two holes or edges of the flat face touch in a point: calculated as a solid")
                    nx[a] = b
            loops = []
            while nx:
                a = next(iter(nx))
                path = [a]
                while (b := nx.pop(path[-1], None)) is not None and b != a:
                    path.append(b)
                if b is None:
                    raise ValueError("the surface is open; a stress calculation needs a closed solid")
                loops.append(V[path][:, list(axes)])
            loops.sort(key=lambda P: -abs(_plane._area(P)))
            if len(loops) > 1 and not _plane._inside(np.concatenate(loops[1:]), [loops[0]]).all():
                raise ValueError("the shape has several separate parts; a stress calculation needs one connected part")
            return dict(solid, loops=(loops[0], loops[1:]), t=float(hi - lo), z0=float(lo), axes=(*axes, k), why=f"every surface is flat or at a right angle to the {'xyz'[k]} axis: a plate of one thickness")
    return dict(solid, why="the thickness is not the same everywhere, or the plate does not lie along the axes: calculated as a solid")


def _triple(v, what, free=False):
    v = [None, None, None] if v is None else v
    if np.shape(np.asarray(v, dtype=object)) != (3,):
        raise ValueError(f"{what} must be 3 numbers (x, y, z)" + (", None = free" if free else ""))
    out = np.array([np.nan if (free and a is None) else float(a) for a in v])
    if np.isinf(out).any() or (not free and np.isnan(out).any()):
        raise ValueError(f"{what} must be finite")
    return out


def _check_lists(supports, loads):
    supports, loads = list(supports), list(loads)
    if not supports:
        raise ValueError("no supports: the part would fly away; say where it is held")
    for k, s in enumerate(supports):
        if not isinstance(s, dict) or set(s) != {"where", "move_mm"}:
            raise ValueError(f"supports[{k}] must be {{'where': place, 'move_mm': (x, y, z)}}, None = free")
    for k, ld in enumerate(loads):
        if not isinstance(ld, dict) or len(ld) != 2 or "where" not in ld or not set(ld) & {"force_n", "traction_mpa", "pressure_mpa"}:
            raise ValueError(f"loads[{k}] must be {{'where': place}} with one of force_n, traction_mpa, pressure_mpa")
    return supports, loads


def _edge_length(T, P):
    return float(np.mean([np.linalg.norm(P[T[:, a]] - P[T[:, b]], axis=1).mean() for a, b in ((0, 1), (1, 2), (2, 0))]))


# --------------------------------------------------------------------------- #
# the chosen part of a surface
# --------------------------------------------------------------------------- #
_SLIVER = 1e-3                                             # of the size of the part: a strip this narrow beside a chosen side is the tolerance of the caller
_A, _B = np.array([0.5 - np.sqrt(0.15), 0.5, 0.5 + np.sqrt(0.15)]), np.array([5, 8, 5]) / 18          # Gauss, 3 points from 0 to 1
_AE, _BE = np.array([0, 0.5 - np.sqrt(0.05), 0.5 + np.sqrt(0.05), 1]), np.array([1, 5, 5, 1]) / 12      # Lobatto, 4 points with both ends: a step beside an end cannot hide
_LINE = (np.arange(128) + 0.5) / 128
_LINE = np.sort(np.r_[0, 1e-6, 0.5, 1 - 1e-6, 1, _LINE + 1e-4 * np.sign(_LINE - 0.5)])      # off the round numbers, the same from both ends, and just inside the ends too


class _Skin:
    """Pieces of the surface of a part, and which share of each a place selects.

    A piece is a strip of the rim of a plate (a curved line with 3 nodes, times the thickness; parameters: along, through) or a triangle with 6 nodes (parameters L1, L2).
    What a place selects is added up on the pieces themselves, not on whole elements: a box is cut out of a flat piece exactly, the limits of a function are found by
    halving.  A function is asked at 133 places through the thickness and at least 17 along a piece; what is finer than that can be missed."""

    def __init__(self, X, size, ends, through=None, all_through=False, grid=17):
        self.line = np.array([0, 0.5, 1]) if all_through else _LINE
        self.along = np.sort(np.r_[1e-6, 1 - 1e-6, np.linspace(0, 1, grid)])
        self.X, self.size, self.ends, self.through, self.all_through = X, size, ends, through, all_through
        a, b, c = X[:, 0], X[:, 1], X[:, 2]
        if through is None:
            off = np.linalg.norm(X[:, 3:] - 0.5 * np.stack([a + b, b + c, c + a], 1), axis=2).max(1)
            self.corner = X[:, :3]
        else:
            off = np.linalg.norm(c - 0.5 * (a + b), axis=1)
            self.corner = np.stack([a, b, b + through, a + through], 1)
        self.flat = off < 1e-9 * size
        self.unit = np.array([[0, 0], [1, 0], [0, 1.0]] if through is None else [[0, 0], [1, 0], [1, 1], [0, 1.0]])

    def at(self, i, q):
        """Positions, area vectors for one unit of the parameters, and the values of the functions of the nodes."""
        if self.through is None:
            N, d = _plane._shape(np.column_stack([1 - q.sum(1), q]))
            t = np.einsum("nca,nax->cnx", d, self.X[i])
            return np.einsum("na,nax->nx", N, self.X[i]), np.cross(t[0], t[1]), N
        f = q[:, 0]
        N, d = np.column_stack([(1 - f) * (1 - 2 * f), f * (2 * f - 1), 4 * f * (1 - f)]), np.column_stack([4 * f - 3, 4 * f - 1, 4 - 8 * f])
        return np.einsum("na,nax->nx", N, self.X[i]) + q[:, 1:] * self.through, np.cross(np.einsum("na,nax->nx", d, self.X[i]), self.through), N

    def places(self, i, q):
        """Positions only."""
        if self.through is None:
            a, b, c = 1 - q[:, 0] - q[:, 1], q[:, 0], q[:, 1]
            N = (a * (2 * a - 1), b * (2 * b - 1), c * (2 * c - 1), 4 * a * b, 4 * b * c, 4 * c * a)
        else:
            f = q[:, 0]
            N = ((1 - f) * (1 - 2 * f), f * (2 * f - 1), 4 * f * (1 - f))
        out = np.empty((len(q), 3))
        for ax in range(3):
            out[:, ax] = sum(n * self.X[:, k, ax][i] for k, n in enumerate(N))
            if self.through is not None and self.through[ax]:
                out[:, ax] += q[:, 1] * self.through[ax]
        return out

    def chosen(self, where, P, what):
        """True / false for positions.  The outermost points of the part are always asked too, for functions that look for the largest x themselves."""
        from softbody import _select
        try:
            return _select(where, np.concatenate([P, self.ends]), what)[:len(P)]
        except ValueError as e:
            if "selects nothing" in str(e):
                return np.zeros(len(P), bool)
            raise

    def push(self, traction, P, n):
        """Values of a function of positions and normals, with the outermost points asked too."""
        m = len(self.ends)
        return np.asarray(traction(np.concatenate([P, self.ends]), np.concatenate([n, np.repeat(n[:1], m, 0)])), float).reshape(-1, 3)[:len(P)]

    def largest(self, traction):
        """About the largest value of a function on the pieces."""
        c = np.repeat(np.arange(len(self.X)), 4), np.tile([[0.31, 0.27], [0.05, 0.03], [0.93, 0.04], [0.04, 0.93]], (len(self.X), 1))
        P, A, _ = self.at(*c)
        v = abs(self.push(traction, P, A / np.linalg.norm(A, axis=1)[:, None]))
        return float(v[np.isfinite(v)].max(initial=0))

    def cover(self, where, what, traction=None, least=0.0):
        """Points of the chosen surface: piece, parameters, weight (to be multiplied with the area vector)."""
        if self.through is None:
            full = np.array(_plane._L6)[:, 1:], 0.5 * _plane._W6
        else:
            r = (np.arange(4)[:, None] + _A).ravel() / 4
            full = np.array([(a, b) for a in _A for b in r]), np.outer(_B, np.tile(_B, 4) / 4).ravel()
        rule = lambda i: (np.repeat(i, len(full[1])), np.tile(full[0], (len(i), 1)), np.tile(full[1], len(i)))         # noqa: E731
        if isinstance(where, dict) and not callable(traction):
            self.chosen(where, self.ends, what)            # refuses a box that is none
            box = np.array([[s * np.inf if v is None else float(v) for v in where.get(key, (None,) * 3)] for key, s in (("low_mm", -1), ("high_mm", 1))])
            if self.all_through:
                k = int(np.argmax(abs(self.through)))
                z = self.X[0, 0, k] + np.array([0, self.through[k]])
                if box[0, k] <= z[1] + 1e-6 * self.size and box[1, k] >= z[0] - 1e-6 * self.size:
                    box[:, k] = -np.inf, np.inf
            eps = 1e-6 * self.size
            C = self.corner if self.through is None else np.concatenate([self.corner, self.X[:, 2:], self.X[:, 2:] + self.through], 1)
            C = C if self.through is not None else self.X
            lo, hi = C.min(1), C.max(1)
            inside = ((lo >= box[0] - eps) & (hi <= box[1] + eps)).all(1)
            some = ~inside & ((hi >= box[0] - eps) & (lo <= box[1] + eps)).all(1)
            thin = hi - lo < 4 * eps                        # a side at right angles to a limit lies on it or not; a side along it is cut exactly there
            parts = [rule(np.flatnonzero(inside))] + [self._cut(e, box + np.array([[-1], [1]]) * eps * thin[e]) for e in np.flatnonzero(some & self.flat)]
            rest = np.flatnonzero(some & ~self.flat)
        else:
            parts, rest = [], np.arange(len(self.X))
        if len(rest):
            def on(i, q):
                if self.all_through:
                    Z = self.places(np.repeat(i, 33), np.column_stack([np.repeat(q[:, 0], 33), np.tile(np.linspace(0, 1, 33), len(q))]))
                    m = self.chosen(where, Z, what).reshape(-1, 33).any(1)
                else:
                    m = self.chosen(where, self.places(i, q), what)
                if callable(traction) and m.any():          # where a function gives nothing, there is no load
                    P, A, _ = self.at(i[m], q[m])
                    m[m] = ~(abs(self.push(traction, P, A / np.linalg.norm(A, axis=1)[:, None])) <= least).all(1)
                return m
            tri = self.through is None
            x, y = (c.ravel() for c in np.meshgrid(self.along, np.r_[_LINE[:2], _LINE[2:-2:6], _LINE[-2:]] if tri else self.line, indexing="ij"))
            grid = np.column_stack([x * (1 - y), x * y]) if tri else np.column_stack([x, y])
            n = len(grid)
            step = max(1, 400_000 // n)
            hit = np.concatenate([on(np.repeat(rest[k:k + step], n), np.tile(grid, (len(rest[k:k + step]), 1))).reshape(-1, n) for k in range(0, len(rest), step)])
            every, near = hit.all(1), np.zeros(len(rest), bool)
            if hit.any():                                   # a neighbour of a chosen piece may hold a strip that the grid stepped over
                from scipy.spatial import cKDTree
                P = self.X[rest]
                d = cKDTree(P[hit.any(1)][:, :2 if self.through is not None else 3].reshape(-1, 3)).query(P[:, :2 if self.through is not None else 3].reshape(-1, 3))[0]
                near = (d.reshape(len(rest), -1) < 1e-9 * self.size).any(1)
            parts += [rule(rest[every]), self._lines(on, rest[near & ~every])]
        i, q, w = (np.concatenate(c) for c in zip(*parts))
        return i, q, w

    def _cut(self, e, box):
        """A flat piece cut by a box (Sutherland and Hodgman), as triangles with 6 points each."""
        P, Q = self.corner[e], self.unit
        for ax in range(3):
            for lim, s in ((box[0, ax], 1.0), (box[1, ax], -1.0)):
                if not np.isfinite(lim) or not len(P):
                    continue
                d = s * (P[:, ax] - lim)
                if (d >= 0).all():
                    continue
                a, b = [], []
                for k in range(len(P)):
                    m = (k + 1) % len(P)
                    if d[k] >= 0:
                        a.append(P[k])
                        b.append(Q[k])
                    if (d[k] >= 0) != (d[m] >= 0):
                        f = d[k] / (d[k] - d[m])
                        a.append(P[k] + f * (P[m] - P[k]))
                        b.append(Q[k] + f * (Q[m] - Q[k]))
                P, Q = np.array(a).reshape(-1, 3), np.array(b).reshape(-1, 2)
        q, w = [np.zeros((0, 2))], [np.zeros(0)]
        for k in range(1, len(Q) - 1):
            t = Q[[0, k, k + 1]]
            q.append(_plane._L6 @ t)
            w.append(0.5 * abs(_plane._cross(t[1] - t[0], t[2] - t[0])) * _plane._W6)
        q, w = np.concatenate(q), np.concatenate(w)
        return np.full(len(q), e), q, w

    def _lines(self, on, ids):
        """Pieces that are chosen in part: lines through the piece, on each the ends of the chosen stretches, and more lines wherever half the lines give another sum."""
        if not len(ids):
            return np.zeros(0, int), np.zeros((0, 2)), np.zeros(0)
        tri, line = self.through is None, self.line

        def put(s, r):
            return np.column_stack([s * (1 - r), s * r]) if tri else np.column_stack([s, r])

        def stretches(i, a, b):
            """For panels: the chosen stretches (panel, s, weight, from, to) on 4 lines each, and two sums."""
            out, tot = [], np.zeros((len(i), 2))
            for k in range(0, len(i), 1000):
                ii, wide = np.repeat(i[k:k + 1000], 4), np.repeat((b - a)[k:k + 1000], 4)
                s, g = np.repeat(a[k:k + 1000], 4) + wide * np.tile(_AE, len(ii) // 4), wide * np.tile(_BE, len(ii) // 4)
                m = on(np.repeat(ii, len(line)), put(np.repeat(s, len(line)), np.tile(line, len(s)))).reshape(len(s), -1)
                row, col = np.nonzero(m[:, 1:] != m[:, :-1])
                x, y, first = line[col], line[col + 1], m[row, col]
                for _ in range(36 if len(row) else 0):
                    c = 0.5 * (x + y)
                    same = on(ii[row], put(s[row], c)) == first
                    x, y = np.where(same, c, x), np.where(same, y, c)
                x = 0.5 * (x + y)
                start, end = np.flatnonzero(m[:, 0]), np.flatnonzero(m[:, -1])
                r0, r1 = np.r_[start, row[~first]], np.r_[row[first], end]
                v0, v1 = np.r_[np.zeros(len(start)), x[~first]], np.r_[x[first], np.ones(len(end))]
                o0, o1 = np.lexsort((v0, r0)), np.lexsort((v1, r1))
                r0, v0, v1 = r0[o0], v0[o0], v1[o1]
                jac = g[r0] * (s[r0] if tri else 1.0)
                out.append((k + r0 // 4, s[r0], jac, v0, v1))
                np.add.at(tot, k + r0 // 4, np.column_stack([jac * (v1 - v0), 0.5 * jac * (v1 ** 2 - v0 ** 2)]))
            return tuple(np.concatenate(c) for c in zip(*out)), tot

        i, done = np.repeat(ids, len(self.along) - 1), []         # the panels end where the grid had its lines: what the grid has found is found again
        a, b = np.tile(self.along[:-1], len(ids)), np.tile(self.along[1:], len(ids))
        _, whole = stretches(i, a, b)
        for depth in range(22):
            c = 0.5 * (a + b)
            i2, a2, b2 = np.repeat(i, 2), np.column_stack([a, c]).ravel(), np.column_stack([c, b]).ravel()
            piece, tot = stretches(i2, a2, b2)
            good = (abs(tot.reshape(-1, 2, 2).sum(1) - whole).max(1) < 1e-8) | (depth == 21 or len(i) > 40_000)          # a function that jumps everywhere is not followed for ever
            keep = np.repeat(good, 2)
            use = keep[piece[0]]
            done.append((i2[piece[0][use]],) + tuple(c[use] for c in piece[1:]))
            i, a, b, whole = i2[~keep], a2[~keep], b2[~keep], tot[~keep]
            if not len(i):
                break
        i, s, g, x, y = (np.concatenate(c) for c in zip(*done))
        few = 4                                             # panels along a stretch
        f, h = ((np.arange(few)[:, None] + _A) / few).ravel(), np.tile(_B / few, few)
        m = len(f)
        r = x[:, None] + (y - x)[:, None] * f
        return np.repeat(i, m), put(np.repeat(s, m), r.ravel()), ((g * (y - x))[:, None] * h).ravel()


def _sides(pairs, n):
    """Numbers of the smooth sides: pieces that are joined by ``pairs``."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    pairs = np.asarray(pairs, int).reshape(-1, 2)
    return connected_components(coo_matrix((np.ones(len(pairs)), pairs.T), shape=(n, n)), directed=False)[1]


def _loaded(skins, sides, ld, what, size):
    """One load on the surface: for every skin the pieces, parameters, positions, values of the node functions, and force of every point (N), and the largest stress.  None: nothing is selected.

    A strip of at most _SLIVER of the size, with under 1 % of the area of a chosen side, is left out: ``x > 99.999`` means the end of the part, not the edges beside it."""
    traction = ld.get("traction_mpa")
    parts, least = [], 1e-9 * max(skin.largest(traction) for skin in skins) if callable(traction) else 0.0        # against rounding: 1e-17 is nothing too
    for skin, side in zip(skins, sides):
        i, q, w = skin.cover(ld["where"], what, traction, least)
        if callable(traction) and not len(i):
            i, q, w = skin.cover(ld["where"], what)
        P, A, N = skin.at(i, q)
        parts.append([i, q, P, A * w[:, None], N, side[i]])
    da = [np.linalg.norm(p[3], axis=1) for p in parts]
    s, P, a = np.concatenate([p[5] for p in parts]), np.concatenate([p[2] for p in parts]), np.concatenate(da)
    if not a.sum() > 0:
        return None
    k, s = np.unique(s, return_inverse=True)
    area, lo, hi = np.bincount(s, a), np.full((len(k), 3), np.inf), np.full((len(k), 3), -np.inf)
    np.minimum.at(lo, s, P)
    np.maximum.at(hi, s, P)
    narrow = area / np.maximum(np.linalg.norm(hi - lo, axis=1), 1e-300)
    good = (narrow > _SLIVER * size) | (area > 0.01 * area.max())
    if narrow[good].max() < 1e-7 * size:
        return None
    out, total, use = [], area[good].sum(), np.split(good[s], np.cumsum([len(d) for d in da])[:-1])
    big = 0.0
    for skin, p, d, m in zip(skins, parts, da, use):
        i, q, P, A, N = (c[m] for c in p[:5])
        d = d[m]
        n = A / np.maximum(d, 1e-300)[:, None]
        if "force_n" in ld:
            F = np.broadcast_to(_triple(ld["force_n"], what + ".force_n") / total, P.shape)
        elif "pressure_mpa" in ld:
            F = -float(ld["pressure_mpa"]) * n
        elif callable(traction):
            F = skin.push(traction, P, n) if len(P) else np.zeros(P.shape)
        else:
            F = np.broadcast_to(_triple(traction, what + ".traction_mpa"), P.shape)
        if not np.isfinite(F).all():
            raise ValueError(f"{what} gives a value that is not finite")
        big = max(big, abs(F).max(initial=0))
        out.append((i, q, P, N, F * d[:, None], d))
    return out, big


def _patches(skin, where, what, nodes, on, i, q):
    """Which separate chosen place of the surface every chosen point (piece i, parameters q) belongs to, and for every place whether it holds a chosen node.

    Two places in one piece are two, also when one of them reaches a node: points belong together when everything on the way between neighbouring ones is chosen."""
    own = np.array([[0, 0], [1, 0], [0.5, 0]] if skin.through is not None else [[0, 0], [1, 0], [0, 1], [0.5, 0], [0.5, 0.5], [0, 0.5]], float)
    e, back = np.unique(i, return_inverse=True)
    order = np.argsort(back, kind="stable")
    ends = np.r_[0, np.cumsum(np.bincount(back))]
    pairs, n = [np.zeros((0, 2), int)], len(i)                         # numbers: the chosen points, then all nodes
    one = isinstance(where, dict) & skin.flat[e]                       # a box and a flat piece meet in one place
    asked, first, second = [], [], []
    for k, piece in enumerate(e):
        mine = order[ends[k]:ends[k + 1]]
        at = np.flatnonzero(on[nodes[piece]])
        who, Q = np.r_[mine, n + nodes[piece][at]], np.concatenate([q[mine], own[at]])
        if one[k]:
            pairs.append(np.column_stack([np.repeat(who[0], len(who)), who]))
            continue
        if skin.through is not None:                                   # a place reaches a node wherever it lies in the thickness: only the way along counts
            sort = np.argsort(Q[:, 0], kind="stable")
            near = np.column_stack([sort[:-1], sort[1:]])
        else:
            near = _near_pairs(Q)
        long = np.linalg.norm(Q[near[:, 0]] - Q[near[:, 1]], axis=1) if skin.through is None else abs(Q[near[:, 0], 0] - Q[near[:, 1], 0])
        same = long < 1e-9
        pairs.append(who[near[same]])
        near, long = near[~same], long[~same]
        for (u, v), m in zip(near, np.ceil(96 * long).astype(int) + 4):
            f = (np.arange(m)[:, None] + 0.5) / m
            way = Q[u] + f * (Q[v] - Q[u])
            if skin.through is not None:
                deep = np.unique(np.r_[Q[u, 1], Q[v, 1], skin.line])
                way = np.column_stack([np.repeat(way[:, 0], len(deep)), np.tile(deep, m)])
            asked.append((piece, way, m))
            first.append(who[u])
            second.append(who[v])
    if asked:
        m = skin.chosen(where, skin.places(np.repeat([c[0] for c in asked], [len(c[1]) for c in asked]), np.concatenate([c[1] for c in asked])), what)
        cuts = np.cumsum([len(c[1]) for c in asked])[:-1]
        good = np.array([part.reshape(c[2], -1).any(1).all() for part, c in zip(np.split(m, cuts), asked)])
        pairs.append(np.column_stack([first, second])[good])
    if skin.through is None:                                           # a place goes on across the edge between two triangles, where no node need lie
        from scipy.spatial import cKDTree
        P = skin.at(i, q)[0]
        across = {}
        for k, piece in enumerate(e):
            for u, v in ((0, 1), (1, 2), (2, 0)):
                across.setdefault(tuple(sorted((nodes[piece][u], nodes[piece][v]))), []).append(k)
        size = np.linalg.norm(skin.X[e, 0] - skin.X[e, 1], axis=1)
        for two in across.values():
            if len(two) == 2:
                u, v = (order[ends[k]:ends[k + 1]] for k in two)
                d, j = cKDTree(P[v]).query(P[u], distance_upper_bound=0.1 * size[two].max())
                ok = np.isfinite(d)
                pairs.append(np.column_stack([u[ok], v[j[ok]]]))
    group = _sides(np.concatenate(pairs), n + len(on))
    have = np.zeros(group.max() + 1, bool)
    have[group[n:][on]] = True
    return group[:n], have


def _near_pairs(Q):
    """Pairs of neighbours among points of the plane (the edges of Delaunay's triangles; points on one line in their order)."""
    from scipy.spatial import Delaunay, QhullError
    if len(Q) > 3:
        try:
            t = Delaunay(Q, qhull_options="QJ").simplices
            return np.unique(np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1), axis=0)
        except QhullError:
            pass
    c = Q - Q.mean(0)
    sort = np.argsort(c @ np.linalg.svd(c, full_matrices=False)[2][0], kind="stable")
    return np.column_stack([sort[:-1], sort[1:]])


def _missed(skin, where, what, nodes, on):
    """Nodes to hold where a support lies between the nodes: for every separate chosen place of the surface without a chosen node the nearest one.  Returns nodes and positions."""
    i, q, w = skin.cover(where, what)
    if not len(i):
        return np.zeros(0, int), np.zeros((0, 3))
    P = skin.at(i, q)[0]
    group, have = _patches(skin, where, what, nodes, on, i, q)
    lost = np.flatnonzero(~have[group])
    if not len(lost):
        return np.zeros(0, int), np.zeros((0, 3))
    d = np.linalg.norm(skin.X[i[lost]] - P[lost][:, None] + (0 if skin.through is None else q[lost, 1][:, None, None] * skin.through), axis=2)
    v = nodes[i[lost], d.argmin(1)]
    v, first = np.unique(v, return_index=True)
    return v, P[lost][first]


# --------------------------------------------------------------------------- #
# plate
# --------------------------------------------------------------------------- #
class _NotPlane(ValueError):
    """The supports or loads do something that a calculation in the plane cannot show."""


_BENDS = "that is bending, which the plate calculation does not do. method='solid' calculates it as a solid"


class _Plate:
    def __init__(self, g, supports, loads):
        self.g, self.supports, self.loads = g, supports, loads
        self.body = "V" in g                               # a real surface: a place may hold for one face or a part of the thickness only
        self.loops = _plane._loops(*g["loops"])
        self.lo = np.min(self.loops[0].P, axis=0)
        self.size2 = np.ptp(self.loops[0].P, axis=0)
        self.h0 = float(np.sqrt(np.prod(self.size2)) / 14)
        lim = [s["where"].get(key) for s in supports if isinstance(s["where"], dict) for key in ("low_mm", "high_mm")]
        z = np.array([float(v[g["axes"][2]]) for v in lim if v is not None and len(v) == 3 and v[g["axes"][2]] is not None])
        z = z[(z > g["z0"]) & (z < g["z0"] + g["t"])]                  # a support may be thinner than the levels are apart
        z = (z - g["z0"]) / g["t"]
        z = np.r_[z, 0.5 * (z[:, None] + z).ravel()]
        self.levels = np.sort(np.r_[_LINE, z, 1 - z])

    def place(self, P, levels=(0, 0.5, 1.0)):
        """2-D positions -> 3-D positions at parts of the thickness: on the lower face, in the middle and on the upper face."""
        out = np.empty((len(levels), len(P), 3))
        out[:, :, list(self.g["axes"][:2])] = P
        out[:, :, self.g["axes"][2]] = self.g["z0"] + self.g["t"] * np.asarray(levels, float)[:, None]
        return out

    def select(self, where, P, what):
        """(levels, points).  An outline or a picture has no faces above and below: what is chosen at one level is chosen through the thickness."""
        on = self.skin.chosen(where, self.place(P, self.levels).reshape(-1, 3), what).reshape(len(self.levels), -1)
        return on if self.body else np.broadcast_to(on.any(0), on.shape)

    def _forces(self, X, T, ends):
        """Loads at the nodes, their sum, and warnings.  Every load is added up on the real surface, through the thickness too.  What would bend the plate or press on its
        flat faces is not dropped but reported, and force and moment of the nodes are compared with those of the surface."""
        t, (i, j, k) = self.g["t"], self.g["axes"]
        skins, nodes, sides = [self.skin], [ends], [self._rim_sides(X, ends)]
        if self.body:
            low, up = self.place(X, (0.0, 1.0))
            flip = T[:, [0, 2, 1, 5, 4, 3]]
            skins.append(_Skin(np.concatenate([low[flip], up[T]]), self.size, self.ends3))
            nodes.append(np.concatenate([flip, T]))
            sides.append(sides[0].max() + 1 + np.repeat([0, 1], len(T)))
        mid = self.g["z0"] + 0.5 * t
        n, m = len(X), len(T)
        fe, big, bad, pushed, places = np.zeros((n, 2)), 1e-300, [], 0.0, []
        out_of, turn = np.zeros((2, n)), np.zeros((2, n, 2))        # at the nodes, for the rim and for the flat faces: force along the thickness, and moment about the middle
        size = np.zeros((2, n)) + 1e-300                             # area at the nodes
        press, total, moment, c = np.zeros((2, m)), np.zeros(3), np.zeros(3), self.place(X.mean(0)[None], (0.5,))[0, 0]
        for q, ld in enumerate(self.loads):
            what = f"loads[{q}]"
            got = _loaded(skins, sides, ld, what, self.size)
            wide = 0.0
            if got is not None and len(got[0][0][0]):            # length along the rim; through the thickness a strip may be as narrow as it likes
                z = got[0][0][1][:, 1]
                wide = got[0][0][5].sum() / (t * max(np.ptp(z), 1e-6))
            if got is None or (wide < 1e-5 * self.size and not (len(got[0]) > 1 and len(got[0][1][0]))):
                text = f"{what} selects no piece of the rim of the plate. A plate can only be loaded at its rim and in its holes; a load on one single point has no finite stress"
                if not self.select(ld["where"], X, what).any():
                    raise ValueError(f"{what}: 'where' selects nothing")
                raise (_NotPlane if self.body else ValueError)(text)
            parts, high = got
            big, reach = max(big, high), 1e-6 * high
            for r, (e, par, P, N, F, d) in enumerate(parts):
                at = nodes[r][e]
                one, two, a = np.zeros(n), np.zeros((n, 2)), np.zeros(n)
                np.add.at(one, at, N * F[:, k:k + 1])
                np.add.at(two, at, N[..., None] * (F[:, [i, j]] * (P[:, k] - mid)[:, None])[:, None])
                np.add.at(a, at, abs(N) * d[:, None])
                np.add.at(fe, at, N[..., None] * F[:, None][..., [i, j]])
                if (abs(one) > reach * np.maximum(a, 1e-300)).any():
                    bad.append(f"{what} pushes along {'xyz'[k]}, out of the plane of the plate")
                elif (abs(two).max(1) > reach * t * np.maximum(a, 1e-300)).any():
                    bad.append(f"{what} acts on one side of the middle of the thickness, or changes through it")
                out_of[r] += one
                turn[r] += two
                size[r] += a
                pushed += float(np.linalg.norm(F, axis=1).sum())
                total += F.sum(0)
                moment += np.cross(P - c, F).sum(0)
                if r:
                    np.add.at(press, (e // m, e % m), F[:, k])
                elif len(e):
                    few = np.linspace(0, len(e) - 1, min(len(e), 60)).astype(int)
                    places.append(np.column_stack([e[few], par[few, 0]]))
        # together the loads may balance through the thickness (one on the upper half, the same one on the lower half); what is left bends the plate
        if (abs(out_of) > 1e-6 * big * size).any() or (abs(turn).max(2) > 1e-6 * big * t * size).any():
            raise _NotPlane((bad[0] if bad else "the loads do not balance through the thickness") + ": " + _BENDS)
        have = np.zeros((n, 3))
        have[:, [i, j]] = fe
        P = self.place(X, (0.5,))[0]
        if abs(have.sum(0) - total).max() > 1e-6 * pushed or abs(np.cross(P - c, have).sum(0) - moment).max() > 1e-6 * pushed * self.size:
            raise _NotPlane("force or moment of the loads changed when they were put into the plane of the plate: " + _BENDS)
        area = 0.5 * abs(_plane._cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]))
        squeeze = float((0.5 * abs(press[1] - press[0]) / area).max())
        warn = []
        if squeeze > 1e-7 * big:
            text = f"a load presses on both flat faces of the plate with {squeeze:.3g} MPa"
            if self.body:
                raise _NotPlane(f"{text}, through the thickness; the plate calculation has no such stress. Choose the rim more narrowly, or use method='solid'")
            warn.append(text)
        if self.body and places:
            at = np.concatenate(places)
            Z = self.skin.at(np.repeat(at[:, 0].astype(int), len(_LINE)), np.column_stack([np.repeat(at[:, 1], len(_LINE)), np.tile(_LINE, len(at))]))[0]
            on = np.zeros(len(Z), bool)
            for q, ld in enumerate(self.loads):
                on |= self.skin.chosen(ld["where"], Z, f"loads[{q}]")
            share = on.reshape(len(at), -1).mean(1).min()
            if share < 0.97:
                warn.append(f"the loads cover only {100 * share:.2g} % of the thickness in places: the plate calculation gives the mean through the thickness. Within about one "
                            f"thickness ({t:.3g} mm) of the load the real stress is higher, at least the {big:.3g} MPa of the load itself; method='solid' with a fine mesh shows it")
        return fe, total, warn, pushed

    @staticmethod
    def _rim_sides(X, ends):
        """The rim from corner to corner."""
        a, b, m = X[ends].transpose(1, 0, 2)
        into, out = 4 * m - 3 * a - b, a + 3 * b - 4 * m           # directions at the start and at the end of an edge
        first = {int(v): e for e, v in enumerate(ends[:, 0])}
        pairs = []
        for e, v in enumerate(ends[:, 1]):
            f = first[int(v)]
            if out[e] @ into[f] > np.cos(_plane._CORNER) * np.linalg.norm(out[e]) * np.linalg.norm(into[f]):
                pairs.append((e, f))
        return _sides(pairs, len(ends))

    def solve(self, h, per_turn, refine, E, nu):
        X, T, edges = _plane.triangulate(self.loops, h, per_turn, refine)
        t, (i, j, k) = self.g["t"], self.g["axes"]
        ends = np.array([(a, b, m) for a, b, m, *_ in edges])
        rim = np.unique(ends)
        through = np.zeros(3)
        through[k] = t
        P0, P1 = self.place(X, (0.0, 1.0))
        P3 = np.concatenate([P0, P1])
        self.size, self.ends3 = float(np.ptp(P3, axis=0).max()), P3[np.r_[P3.argmin(0), P3.argmax(0)]]
        self.skin = _Skin(P0[ends], self.size, self.ends3, through, not self.body)
        held, value, owner = np.zeros((len(X), 2), bool), np.zeros((len(X), 2)), np.full((len(X), 2), -1)
        spots, both = [], np.zeros(len(X), bool)
        hold = np.zeros((len(self.levels), len(X), 2), bool)   # at which levels of the thickness
        for q, s in enumerate(self.supports):
            what = f"supports[{q}]"
            lay = np.array(self.select(s["where"], X, what))
            more, at = _missed(self.skin, s["where"], what, ends, lay.any(0))
            if len(more):                                  # a support between the nodes
                lay[:, more] |= self.select(s["where"], at[:, [i, j]], what)
                lay[:, more[~lay[:, more].any(0)]] = True
            if not lay.any():
                raise ValueError(f"{what}: 'where' selects nothing")
            mv = s["move_mm"]
            if callable(mv):
                A = np.full(lay.shape + (3,), np.nan)
                A[lay] = np.asarray(mv(self.place(X, self.levels)[lay]), float).reshape(-1, 3)
            else:
                A = np.where(lay[..., None], _triple(mv, what + ".move_mm", True), np.nan)
            if np.nanmax(np.abs(A[..., k]), initial=0) > 0:
                raise _NotPlane(f"{what} moves the plate along {'xyz'[k]}, out of its plane: {_BENDS}")
            on, known = lay.any(0), np.isfinite(A)
            hi, lo = np.where(known, A, -np.inf).max(0), np.where(known, A, np.inf).min(0)
            some = known.any(0)
            hi, lo = np.where(some, hi, np.nan), np.where(some, lo, np.nan)
            M, wide = 0.5 * (hi + lo), np.nan_to_num(hi - lo)[:, [i, j]]
            if wide.max() > 1e-12 + 1e-9 * np.nanmax(np.abs(A), initial=0):
                raise _NotPlane(f"{what} moves the two faces of the plate differently: {_BENDS}")
            for c, ax in enumerate((i, j)):
                new = known[..., ax].any(0)
                clash = new & held[:, c] & (abs(value[:, c] - np.nan_to_num(M[:, ax])) > 1e-12 + 1e-9 * np.nanmax(np.abs(A), initial=0))
                if clash.any():
                    same = (known[..., ax] & hold[..., c]).any(0)
                    if (clash & ~same).any() and not (clash & same).any():
                        raise _NotPlane(f"{what} and an earlier support move the two faces of the plate differently: {_BENDS}")
                    raise ValueError(f"{what} and an earlier support move the same place differently")
                first = new & ~held[:, c]
                held[:, c] |= new
                hold[..., c] |= known[..., ax]
                value[first, c], owner[first, c] = M[first, ax], q
            fixed = on & np.isfinite(M[:, [i, j]]).any(1)
            both |= on & np.isfinite(M[:, [i, j]]).all(1)
            for a, b, m, L, s0, s1 in edges:               # a support that ends in the middle of a straight or curved edge
                if fixed[a] != fixed[b]:
                    v = a if fixed[a] else b
                    c = self.loops[L].P[self.loops[L].corners]
                    if not len(c) or np.linalg.norm(c - X[v], axis=1).min() > 1e-9 * self.size2.max():
                        spots.append((X[v], "a support ends there"))
        # can it still move as a whole?
        c = X.mean(0)
        A = np.zeros((len(X), 2, 3))
        A[:, 0, 0] = A[:, 1, 1] = 1
        A[:, 0, 2], A[:, 1, 2] = -(X - c)[:, 1] / self.size2.max(), (X - c)[:, 0] / self.size2.max()
        sv, W = np.linalg.svd(A[held], full_matrices=True)[1:] if held.any() else (np.zeros(3), np.eye(3))
        sv = np.r_[sv, np.zeros(3 - len(sv))]
        if sv.min() < 1e-6 * max(1.0, sv.max()):
            w = W[sv < 1e-6 * max(1.0, sv.max())]
            free = [n for n, m in ((f"move along {'xyz'[i]}", abs(w[:, 0]).max()), (f"move along {'xyz'[j]}", abs(w[:, 1]).max()), ("turn in its plane", abs(w[:, 2]).max())) if m > 1e-3]
            raise ValueError(f"the supports leave the part free to {' and '.join(free)}; hold it there too")
        fe, total, warn, pushed = self._forces(X, T, ends)
        u, R, S, area = _plane.solve(X, T, t, E, nu, held, value, fe)
        lop = (hold != hold[::-1]).any(0)                  # held more on one side of the middle: harmless only while no force passes there
        if lop.any() and abs(R[lop]).max() > 1e-6 * max(abs(R[held]).sum(), abs(fe).sum()):
            q = int(owner[lop & (abs(R) > 1e-6 * abs(R[held]).sum())][0])
            raise _NotPlane(f"supports[{q}] holds the plate on one side of the middle of its thickness and carries force there: {_BENDS}")
        s, gap = _plane.nodal(T, S, area, len(X))
        P3 = self.place(X)[1]
        U3, s3 = np.zeros_like(P3), np.zeros((len(X), 3, 3))
        U3[:, [i, j]] = u
        for a, b, c in ((i, i, 0), (j, j, 1), (i, j, 2), (j, i, 2)):
            s3[:, a, b] = s[:, c]
        re = np.zeros((len(self.supports), 3))
        for c, ax in enumerate((i, j)):
            np.add.at(re[:, ax], owner[held[:, c], c], R[held[:, c], c])
        moment = float(_plane._cross(X - X.mean(0), R * held + fe).sum())
        for L in self.loops:
            for v in L.corners[L.turn[L.corners] < 0]:
                spots.append((L.P[v], "a sharp inner corner"))
        local = np.zeros(len(X))
        d = np.linalg.norm(X[T[:, 0]] - X[T[:, 1]], axis=1)
        for a in range(6):
            np.maximum.at(local, T[:, a], d)
        P2 = [(self.place(np.asarray(p)[None])[1][0], w) for p, w in spots]
        return dict(X=P3, U=U3, S=s3, gap=gap, T=T, reactions=re, load=total, moment=abs(moment), spots=P2, both=both, rim=rim, local=local, edge=_edge_length(T, X),
                    strain=float(abs(s).max() / E), warnings=warn, pushed=pushed)


# --------------------------------------------------------------------------- #
# solid
# --------------------------------------------------------------------------- #
class _Solid:
    def __init__(self, g, supports, loads):
        self.V, self.F, self.supports, self.loads = g["V"], g["F"], supports, loads
        V, F = self.V, self.F
        n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        area = 0.5 * np.linalg.norm(n, axis=1)
        vol = float(np.einsum("ij,ij->i", V[F[:, 0]], np.cross(V[F[:, 1]], V[F[:, 2]])).sum() / 6)
        if vol <= 0:
            raise ValueError("the surface is not closed, or its triangles are turned inside out; a stress calculation needs a closed solid")
        self.h0 = float(min((vol / 200) ** (1 / 3), 1.6 * vol / area.sum()))
        n = n / np.maximum(2 * area[:, None], 1e-300)
        side = {}
        for t, f in enumerate(F.tolist()):
            for a, b in zip(f, f[1:] + f[:1]):
                side[a, b] = t
        self.inner = []                                    # sharp inner edges of the surface
        for (a, b), t in side.items():
            o = side.get((b, a))
            if o is None:
                raise ValueError("the surface is open; a stress calculation needs a closed solid")
            if a < b and n[t] @ n[o] < np.cos(_plane._CORNER) and np.cross(n[t], n[o]) @ (V[b] - V[a]) < 0:
                self.inner.append((V[a], V[b]))

    def _on_faces(self, body):
        """Supports and loads for exactly this mesh.  ``softbody`` takes a load for whole outside triangles, by their centres; here the chosen part of every triangle is added up, and the
        triangle gets the stress that gives its six nodes the same forces."""
        P3 = np.array(body.X)
        for ax in range(3):                                # the mesh keeps flat sides to about 1e-9 of the size; a place may ask for x > 99.9999999
            v = np.unique(self.V[:, ax])
            k = np.clip(np.searchsorted(v, P3[:, ax]), 1, len(v) - 1)
            k -= P3[:, ax] - v[k - 1] < v[k] - P3[:, ax]
            P3[:, ax] = np.where(abs(v[k] - P3[:, ax]) < 1e-7 * np.ptp(self.V, axis=0).max(), v[k], P3[:, ax])
        size, ends = float(np.ptp(P3, axis=0).max()), P3[np.r_[P3.argmin(0), P3.argmax(0)]]
        F6 = np.asarray(body.F6)
        skin = _Skin(P3[F6], size, ends, grid=25)
        supports, held = [], []
        for q, s in enumerate(self.supports):
            what = f"supports[{q}]"
            on = np.array(skin.chosen(s["where"], P3, what))
            on[_missed(skin, s["where"], what, F6, on)[0]] = True
            if not on.any():
                raise ValueError(f"{what}: 'where' selects nothing")
            held.append(on)
            supports.append(dict(s, where=on))
        n = np.cross(P3[F6[:, 1]] - P3[F6[:, 0]], P3[F6[:, 2]] - P3[F6[:, 0]])
        n /= np.linalg.norm(n, axis=1)[:, None]
        e = np.sort(F6[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
        o = np.lexsort(e.T)
        same = (e[o[1:]] == e[o[:-1]]).all(1)
        pairs = np.column_stack([o[1:][same], o[:-1][same]]) // 3
        side = _sides(pairs[(n[pairs[:, 0]] * n[pairs[:, 1]]).sum(1) > np.cos(_plane._CORNER)], len(F6))
        dA = np.linalg.norm(body.face_geometry(body.X)[1], axis=2)
        G = np.einsum("fq,qa,qb->fab", dA, body.fN, body.fN)
        loads, total, pushed = [], np.zeros(3), 0.0
        for q, ld in enumerate(self.loads):
            what = f"loads[{q}]"
            got = _loaded([skin], [side], ld, what, size)
            if got is None:
                raise ValueError(f"{what}: 'where' selects nothing of the surface that has an area; a load on a line or a point has no finite stress")
            i, _, _, N, F, _ = got[0][0]
            f = np.zeros((len(F6), 6, 3))
            np.add.at(f, i, N[..., None] * F[:, None])
            on = np.zeros(len(F6), bool)
            on[i] = True
            v = np.einsum("qa,fai->fqi", body.fN, np.linalg.solve(G[on], f[on])).reshape(-1, 3)
            loads.append({"where": on, "traction_mpa": lambda P, m, v=v: v})
            total += F.sum(0)
            pushed += float(np.linalg.norm(F, axis=1).sum())
        return supports, held, loads, total, pushed

    def solve(self, h, per_turn, refine, E, nu):
        import softbody
        import softmesh
        spots = [{"center_mm": tuple(c), "radius_mm": r, "edge_mm": e} for c, r, e in refine]
        for seed in range(4):
            try:
                mesh = softmesh.soft_solid_mesh((self.V, self.F), h, refine=spots, seed=seed)
                break
            except ValueError as e:                        # a flat element is bad luck, another start often helps; everything else is a real refusal
                if seed == 3 or "another seed" not in str(e):
                    raise ValueError(f"{e}. As a solid, edge_mm was {h:.3g}") from None
        mat = softbody.soft_material("linear", young_mpa=E, poisson=nu, source="given by the caller")
        body = softbody._Body(mesh, mat)
        supports, held, loads, total, pushed = self._on_faces(body)
        r = softbody.soft_equilibrium(mesh, mat, supports, loads, max_stress_jump=1.0)
        z = np.concatenate([(r["nodes10_mm"] - r["nodes10_rest_mm"]).ravel(), r["pressure_unknown_mpa"]])
        S = body.stress(z, np.eye(4))[0]
        vm = _mises(S)
        X, T, m = r["nodes10_rest_mm"][:body.nc], r["tets10"][:, :4], body.nc
        vol, wsum, mean = body.w.sum(1), np.zeros(m), np.zeros((m, 3, 3))
        for a in range(4):
            np.add.at(wsum, T[:, a], vol)
            np.add.at(mean, T[:, a], S[:, a] * vol[:, None, None])
        mean /= wsum[:, None, None]
        hi, lo, local = np.full(m, -np.inf), np.full(m, np.inf), np.zeros(m)
        d = np.linalg.norm(X[T[:, 0]] - X[T[:, 1]], axis=1)
        for a in range(4):
            np.maximum.at(hi, T[:, a], vm[:, a])
            np.minimum.at(lo, T[:, a], vm[:, a])
            np.maximum.at(local, T[:, a], d)
        both, spots = np.zeros(m, bool), []
        for q, s in enumerate(self.supports):
            on = held[q][:m]
            if callable(s["move_mm"]):
                both |= on
            elif np.isfinite(_triple(s["move_mm"], f"supports[{q}].move_mm", True)).sum() > 1:
                both |= on
        for a, b in self.inner:
            for f in np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / h) + 2)):
                spots.append((a + f * (b - a), "a sharp inner edge"))
        re = np.asarray(r["reactions_n"], float).reshape(-1, 3)
        return dict(X=X, U=r["nodes10_mm"][:m] - X, S=mean, gap=hi - lo, T=T, reactions=re, load=total, pushed=pushed, spots=spots, both=both, rim=None, local=local, warnings=[],
                    moment=float(np.linalg.norm(r["torque_imbalance_nmm"])), imbalance=float(np.linalg.norm(r["force_imbalance_n"])), edge=float(mesh["quality"]["edge_mm"][0]) if "edge_mm" in mesh.get("quality", {}) else h, strain=0.0)


def _mises(S):
    d = S - np.trace(S, axis1=-2, axis2=-1)[..., None, None] / 3 * np.eye(3)
    return np.sqrt(1.5 * np.einsum("...ij,...ij->...", d, d))


def _peak(r, spots, keep_off):
    """Largest von Mises stress, and why it is not a number when it sits at a place without a finite value."""
    vm = _mises(r["S"])
    i = int(vm.argmax())
    why = None
    P = np.array([p for p, _ in spots]) if spots else np.empty((0, 3))
    if len(P):
        d = np.linalg.norm(P - r["X"][i], axis=1)
        if d.min() <= keep_off:
            why = spots[int(d.argmin())][1]
    if why is None and r["both"][i]:
        why = "it lies on a support that holds more than one direction"
    return vm, i, why


def _border(T):
    """Edges of triangles, or faces of tetrahedra, that belong to one element only."""
    d = T.shape[1]
    sides = [[a for a in range(d) if a != b] for b in range(d)]
    E = np.concatenate([T[:, s] for s in sides])
    _, first, cnt = np.unique(np.sort(E, axis=1), axis=0, return_index=True, return_counts=True)
    return E[first[cnt == 1]]


def _closest(A, q):
    """Weights of the corners of the point nearest to ``q`` in every segment (n, 2, d) or triangle (n, 3, d)."""
    if A.shape[1] == 2:
        d = A[:, 1] - A[:, 0]
        f = np.clip(np.einsum("ni,ni->n", q - A[:, 0], d) / np.einsum("ni,ni->n", d, d), 0, 1)
        return np.column_stack([1 - f, f])
    D = A[:, 1:] - A[:, :1]
    b = np.linalg.solve(D @ D.transpose(0, 2, 1), np.einsum("nai,ni->na", D, q - A[:, 0])[..., None])[..., 0]
    best = np.column_stack([1 - b.sum(1), b])
    out = best.min(1) < 0                                  # its foot is outside the triangle: the nearest point is on one of the edges
    far = np.where(out, np.inf, 0.0)
    for x, y in ((0, 1), (1, 2), (2, 0)):
        w = _closest(A[:, [x, y]], q)
        d = np.linalg.norm(w[:, :1] * A[:, x] + w[:, 1:] * A[:, y] - q, axis=1)
        use = out & (d < far)
        best[use] = 0
        best[use, x], best[use, y], far[use] = w[use, 0], w[use, 1], d[use]
    return best


def _read_at(r, q, axes, z):
    """Position, stress and disagreement at the point of the mesh that is nearest to ``q`` (linear between the corners of its element).

    ``axes``: the two directions of a plate, or all three.  ``z``: lower and upper face of a plate, in which the stress is the same through the thickness.
    """
    axes = list(axes)
    X, T, p = r["X"][:, axes], r["T"][:, :len(axes) + 1], q[axes]
    A = X[T]
    D = np.swapaxes(A[:, 1:] - A[:, :1], 1, 2)
    b = np.linalg.solve(D, (p - A[:, 0])[..., None])[..., 0]
    b = np.column_stack([1 - b.sum(1), b])
    m = int(b.min(1).argmax())
    if b[m].min() >= -1e-12:
        n, w = T[m], np.maximum(b[m], 0)
    else:
        E = _border(T)
        w = _closest(X[E], p)
        m = int(np.linalg.norm(np.einsum("na,nai->ni", w, X[E]) - p, axis=1).argmin())
        n, w = E[m], w[m]
    w = w / w.sum()
    at = q.copy()
    at[axes] = w @ X[n]
    if z is not None:
        k = 3 - sum(axes)
        at[k] = np.clip(q[k], *z)
    return at, np.einsum("a,aij->ij", w, r["S"][n]), float(w @ r["gap"][n])


def _calculate(g, supports, loads, flat, edge_mm, refine, E, nu):
    """The coarse and the fine calculation, as a plate or as a solid."""
    todo = (_Plate if flat else _Solid)(g, supports, loads)
    h = todo.h0 if edge_mm is None else _positive(edge_mm, "edge_mm")
    fine_at = []
    for k, q in enumerate(refine):
        if not isinstance(q, dict) or set(q) != {"center_mm", "radius_mm", "edge_mm"}:
            raise ValueError(f"refine[{k}] has the keys center_mm, radius_mm and edge_mm")
        c = _triple(q["center_mm"], f"refine[{k}].center_mm")
        fine_at.append((c[list(g["axes"][:2])] if flat else c, _positive(q["radius_mm"], "radius_mm"), _positive(q["edge_mm"], "edge_mm")))
    runs = []
    for f, turn in ((1.0, 36), (0.6, 72)):
        extra = [(c, r, e * f) for c, r, e in fine_at]
        if not flat and runs:                              # a solid is refined where the coarse answer has its peak
            i = int(_mises(runs[0]["S"]).argmax())
            extra.append((runs[0]["X"][i], 1.5 * h, 0.45 * min(h, float(runs[0]["local"][i]))))
        runs.append(todo.solve(h * (f if flat else 1.0), turn, extra, E, nu))
    return todo, runs, h


def cad_solve_stress(shape, *, young_mpa, poisson, supports, loads=(), thickness_mm=None, mm_per_px=None, method="auto", edge_mm=None, refine=(), read_at_mm=None) -> dict:
    """部品の形・固定・荷重から応力と変位を計算し、網の粗さの目安・反力・外形の寸法を必ず添えて返す(「安全」の判定はしない)。

    Calculate stress and displacement of an elastic part from its shape, supports and loads, with the numbers to judge the result by.

    A flat part of one thickness (up to a quarter of its width) that is loaded in its plane is calculated as a plate (plane stress); every other shape
    as a solid.  ``method`` and ``method_reason`` in the result say which.  A flat part whose loads or supports would bend it (a push out of its plane, a pull on
    one face, a moment across the thickness) is calculated as a solid too; an outline or a picture, which has no solid, is refused then.  The part is
    calculated twice, coarse and fine; the answer is the fine one, and ``change_percent`` says how far it moved.

    Args:
        shape: result of :func:`cad_read_step`; or ``(vertices, triangles)`` in mm of a closed surface; or ``{"outline_mm": (N, 2) points, "holes_mm":
            [points, ...], "thickness_mm": t}``; or a true/false picture of the part with ``mm_per_px`` and ``thickness_mm`` (then x runs to the
            right and y **down**, and the centre of the first pixel is 0, 0; an outline from pixels is known to about half a pixel).
        young_mpa: Young's modulus, MPa (steel about 210000, aluminium about 70000).
        poisson: Poisson's ratio, 0 to below 0.5.
        supports: a list of ``{"where": place, "move_mm": (x, y, z)}``; ``None`` leaves a direction free.  ``place`` is a box ``{"low_mm": (x, y, z),
            "high_mm": (x, y, z)}`` (``None`` = no limit) or a function of the positions ``(n, 3)`` that returns true or false.  A support holds the nodes
            of the mesh in its place (one between the nodes the nearest node), so its ends can lie half an edge off.
        loads: a list of ``{"where": place}`` with one of ``"force_n": (x, y, z)`` (total, spread evenly), ``"traction_mpa": (x, y, z)`` or
            ``"pressure_mpa": p`` (pushes against the surface).  A plate is loaded at its rim and in its holes; when a
            closed surface was given, also on its flat faces, if both are pulled alike.  A stress acts on exactly the chosen part of the surface, also where that ends in the
            middle of an element.  Beside a chosen side, strips narrower than 0.1 % of the part are taken as the tolerance of the limit and carry nothing.  A box may be as
            narrow as it likes; a function is asked at places 1/133 of the thickness (a solid: 1/24 of an edge of the mesh) apart, and what is smaller can be missed.
        thickness_mm: thickness, for an outline or a picture.
        mm_per_px: size of a pixel, for a picture.
        method: ``"auto"``, ``"plane"`` or ``"solid"``.
        edge_mm: edge length of the coarse mesh; the fine one has 0.6 of it (a plate) or is finer around the largest stress (a solid).  Default from the size of the part.
        refine: places with shorter edges, ``[{"center_mm": (x, y, z), "radius_mm": r, "edge_mm": e}]``.
        read_at_mm: ``(k, 3)`` points where the stress is wanted; a point outside the part is moved to the nearest place of the mesh
            (``at_mm``, ``distance_mm`` from the point that was asked for).

    Returns:
        ``method``, ``method_reason``; ``size_mm``, ``volume_mm3``, ``thickness_mm``; ``nodes_mm (n,3)``, ``elements``, ``displacement_mm (n,3)``, ``stress_mpa
        (n,3,3)``, ``von_mises_mpa (n)`` (means at the nodes), ``disagreement_mpa (n)`` (largest minus smallest von Mises stress among the elements that
        meet at the node: the sign of a coarse mesh); ``peak`` (``von_mises_mpa``, ``at_mm``, ``disagreement_percent``, ``change_percent``; at a
        sharp inner corner, an end of a support or a clamped place the value has no limit: it is ``None``, with ``undetermined`` = the reason and
        ``highest_away_mpa`` = the largest value more than ``away_mm`` from such places); ``read`` (one table for each point of ``read_at_mm``); ``largest_displacement_mm``;
        ``reactions_n`` (one row for each support), ``load_n``, ``force_imbalance_n``, ``torque_imbalance_nmm``; ``young_mpa``, ``poisson``; ``coarse``; ``warnings`` (also when the loads
        cover only a part of the thickness: a plate gives the mean through the thickness, the stress close to such a load is higher);
        ``not_checked`` (what this calculation cannot tell).

    Measured against the exact stress with the default edge length: as a plate, hole 0.8 %, thick cylinder 0.1 %, NAFEMS LE1 0.6 %, bending beam
    below 0.1 %, each in under a second.  As a solid, beam below 0.1 % (3 s); thin plate with a hole 5.8 % (60 s, with a warning), 2.5 % with ``refine``.

    Raises:
        ValueError: a part that can still move as a whole, separate parts, an open surface, a load or movement out of the plane of a plate, a place
            that selects nothing, strains above 5 %, or a wall that the mesh cannot fill.

    呼び出し例 / call example::

        import cadstress
        plate = {"outline_mm": [(0, 0), (100, 0), (100, 40), (0, 40)], "thickness_mm": 4}
        r = cadstress.cad_solve_stress(plate, young_mpa=70000, poisson=0.33,
                                       supports=[{"where": {"high_mm": (0, None, None)}, "move_mm": (0, None, None)},      # the left end slides
                                                 {"where": {"high_mm": (0, 0, None)}, "move_mm": (None, 0, None)}],
                                       loads=[{"where": {"low_mm": (100, None, None)}, "force_n": (16000, 0, 0)}])
        assert abs(r["peak"]["von_mises_mpa"] - 100) < 0.01 and r["method"] == "plane_stress"
    """
    E, nu = _positive(young_mpa, "young_mpa"), float(poisson)
    if not 0 <= nu < 0.5:
        raise ValueError(f"poisson must be from 0 to below 0.5, got {poisson!r}")
    if method not in ("auto", "plane", "solid"):
        raise ValueError(f"method must be 'auto', 'plane' or 'solid', got {method!r}")
    supports, loads = _check_lists(supports, loads)
    g = _read_shape(shape, thickness_mm, mm_per_px)
    if method == "plane" and "loops" not in g:
        raise ValueError(f"method='plane' needs a flat part along the axes: {g['why']}")
    flat = "loops" in g and method != "solid"
    if not flat and "V" not in g:
        raise ValueError("method='solid' needs a closed surface (vertices, triangles); an outline or a picture is calculated as a plate")
    if isinstance(shape, dict) and shape.get("bodies", 1) > 1:
        raise ValueError(f"the shape has {shape['bodies']} separate bodies; a stress calculation needs one connected part")
    try:
        todo, runs, h = _calculate(g, supports, loads, flat, edge_mm, refine, E, nu)
    except _NotPlane as e:
        if method != "auto" or "V" not in g:
            raise
        flat, why = False, str(e).split(": that is bending")[0].split("; the plate calculation")[0]
        g["why"] = f"{why}: calculated as a solid"
        try:
            own = _Solid(g, supports, loads).h0            # an edge length meant for the plane may be longer than the plate is thick
            if edge_mm is not None and float(edge_mm) > own:
                edge_mm = own
                g["why"] += f" (with edges of {own:.3g} mm, because the given ones do not fit into the thickness)"
            todo, runs, h = _calculate(g, supports, loads, flat, edge_mm, refine, E, nu)
        except ValueError as e2:
            raise ValueError(f"{e2}. It was calculated as a solid because {why}") from None
    a, b = runs
    if b["strain"] > 0.05:
        raise ValueError(f"the largest strain is {100 * b['strain']:.0f} %; this calculation holds up to about 5 %. Check the units of the size, the load and Young's modulus")
    j = np.linalg.norm(b["X"][:, None] - a["X"][None, [int(_mises(a["S"]).argmax())]], axis=2).argmin()
    away = float(max(2 * a["local"][int(_mises(a["S"]).argmax())], 2 * b["local"][j]))
    vm, i, why = _peak(b, b["spots"], away)
    vma, ia, _ = _peak(a, a["spots"], away)
    percent = lambda x, y: float(100 * (x - y) / max(abs(x), 1e-300))         # noqa: E731
    grow = percent(vm[i], vma[ia])
    if why is None and grow > 15 and np.linalg.norm(a["X"][ia] - b["X"][i]) < away:
        why = f"it grew by {grow:.0f} % on the finer mesh"
    peak = {"von_mises_mpa": None if why else float(vm[i]), "at_mm": b["X"][i], "disagreement_percent": float(100 * b["gap"][i] / max(vm[i], 1e-300)),
            "change_percent": grow, "undetermined": why, "away_mm": away}
    if why:
        P = np.array([p for p, _ in b["spots"]] + [x for x in b["X"][b["both"]]] + [b["X"][i]])
        from scipy.spatial import cKDTree
        ok = cKDTree(P).query(b["X"])[0] > away
        peak["highest_away_mpa"] = float(vm[ok].max()) if ok.any() else None
    read = []
    if read_at_mm is not None:
        Q = np.asarray(read_at_mm, float)
        if Q.ndim != 2 or Q.shape[1:] != (3,) or not np.isfinite(Q).all():
            raise ValueError("read_at_mm must be a (k, 3) table of points in mm")
        for q in Q:
            where = (g["axes"][:2], (g["z0"], g["z0"] + g["t"])) if flat else ((0, 1, 2), None)
            (p, s, gap), (_, sa, _) = _read_at(b, q, *where), _read_at(a, q, *where)
            m = float(_mises(s))
            read.append({"at_mm": p, "distance_mm": float(np.linalg.norm(p - q)), "stress_mpa": s, "von_mises_mpa": m, "disagreement_percent": 100 * gap / max(m, 1e-300),
                         "change_percent": percent(m, float(_mises(sa))), "coarse_stress_mpa": sa})
    load = b["load"]
    warn = list(shape.get("warnings", ())) if isinstance(shape, dict) else []
    warn += b["warnings"]
    if abs(a["pushed"] - b["pushed"]) > 0.02 * max(a["pushed"], b["pushed"]):
        warn.append(f"the loads add up to {a['pushed']:.4g} N on the coarse mesh and to {b['pushed']:.4g} N on the fine one: a chosen place is too small or too intricate to be found; use a smaller edge_mm or a box")
    if peak["undetermined"]:
        warn.append(f"the largest stress is not determined: {why}. A finer mesh makes it larger and larger; give the real radius there, or read the stress elsewhere")
    elif peak["disagreement_percent"] > 10 or abs(grow) > 5:
        warn.append(f"the mesh is coarse at the largest stress (elements differ by {peak['disagreement_percent']:.0f} %, change to the finer mesh {grow:+.0f} %); use a smaller edge_mm")
    if flat:
        size = np.zeros(3)
        size[list(g["axes"])] = (*todo.size2, g["t"])
        vol = g["t"] * (_plane._area(todo.loops[0].P) + sum(_plane._area(L.P) for L in todo.loops[1:]))
    else:
        size = g["size"]
        vol = float(np.einsum("ij,ij->i", g["V"][g["F"][:, 0]], np.cross(g["V"][g["F"][:, 1]], g["V"][g["F"][:, 2]])).sum() / 6)
    imb = float(np.linalg.norm(b["reactions"].sum(0) + load)) if flat else b["imbalance"]
    return {"method": "plane_stress" if flat else "solid", "method_reason": g["why"] if method == "auto" or flat else "method='solid' was asked for", "size_mm": size, "volume_mm3": float(vol),
            "thickness_mm": g["t"] if flat else None, "nodes_mm": b["X"], "elements": b["T"], "displacement_mm": b["U"], "stress_mpa": b["S"], "von_mises_mpa": vm, "disagreement_mpa": b["gap"],
            "peak": peak, "read": read, "largest_displacement_mm": float(np.linalg.norm(b["U"], axis=1).max()), "reactions_n": b["reactions"], "load_n": load, "force_imbalance_n": imb,
            "torque_imbalance_nmm": b["moment"], "young_mpa": E, "poisson": nu, "coarse": {"nodes": len(a["X"]), "peak_von_mises_mpa": float(vma[ia]), "at_mm": a["X"][ia]},
            "edge_mm": b["edge"], "warnings": warn, "not_checked": list(_NOT_CHECKED)}
