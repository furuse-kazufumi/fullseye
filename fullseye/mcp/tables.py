# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Read bounded numeric tables and geometry for MCP / MCP 用の数表と形状を上限付きで読む。"""

from __future__ import annotations

import io
import math
import os
import re
from contextlib import contextmanager
from functools import lru_cache

import numpy as np

from fssystem import get_system
from mesh import STEP_FORMATS, STEP_MESH_TOLERANCE_MM

from . import files
from .handles import HandleError, drive_hint

_MESH_FORMATS = (".stl", ".ply", ".obj", ".off", ".glb") + STEP_FORMATS
MESH_UNITS = {"m": 1.0, "cm": 0.01, "mm": 0.001, "um": 1e-6, "in": 0.0254, "ft": 0.3048}
MESH_UP_AXES = ("x", "y", "z")
_POINT_FORMATS = (".xyz", ".pts", ".asc", ".pcd")
GEOMETRY_FORMATS = _MESH_FORMATS + _POINT_FORMATS
_TABLE_SORTS = frozenset({"any", "matrix", "table"})
_FACE_OPERATORS = frozenset({"angle_defect", "geodesic_heat", "mesh_euler_characteristic", "mesh_cut_open", "mesh_unfold"})
# Optional tables sampled as None in the frozen probe / 凍結台帳の見本で None だった表。
_EXTERNAL_PARAMETERS = {
    **{(name, "faces"): ("int", (None, 3)) for name in _FACE_OPERATORS},
    ("groove_profile", "vertices"): ("number", (None, 2)),
    ("label_points", "labels"): ("int", (None,)),
    ("geodesic_heat", "source"): ("int", (None,)),
}
_MAX_RANK = 4
_NPY_HEADER_BYTES = 10000  # NumPy's default header limit / NumPy の既定の見出し上限


def _short(value) -> str:
    """Quote file-supplied text in at most 80 characters / ファイル由来の文字列は 80 文字までで示す。"""
    text = str(value)
    return text if len(text) <= 80 else text[:77] + "..."


_REFUSALS = {
    "invalid": "The file path is invalid.",
    "network": "UNC paths are refused.",
    "outside": "The file is outside the open roots. Use FULLSEYE_MCP_ROOT to add a root.",
    "link_outside": "The file link points outside the open roots.",
    "link_kind": "The file path has an unsupported kind of link.",
    "links": "The file path has too many links.",
    "missing": "The file was not found under an open root.",
    "unreadable": "The file could not be opened.",
    "not_file": "The path is not a regular file.",
    "moved": "The file moved outside the open roots while it was being opened.",
}


@contextmanager
def _opened(store, path: str):
    """``(stream, real path, label)`` of a file in the open folders / 開けてあるフォルダの中のファイル。"""
    try:
        stream, real = store.open_file(path)
    except files.Refused as exc:
        raise HandleError(_REFUSALS[exc.reason] + drive_hint(path)) from None
    with stream:
        yield stream, real, store.label(real)


# The native reader can follow external references / ネイティブリーダーは外部参照をたどることがある。
_STEP_REFERENCE = re.compile(
    rb"/\*.*?\*/|'(?:[^']|'')*'|\b(REFERENCE\s*;|EXTERNAL_SOURCE\s*\(|DOCUMENT_FILE\s*\(|"
    rb"EXTERNALLY_DEFINED_[A-Z_]+\s*\(|APPLIED_EXTERNAL_IDENTIFICATION_ASSIGNMENT\s*\(|"
    rb"PRODUCT_DEFINITION_WITH_ASSOCIATED_DOCUMENTS\s*\()", re.I | re.S,
)


def _check_size(count: int, nbytes: int, max_bytes: int) -> None:
    limit = int(get_system("mcp_stack_max_pixels"))
    if count > limit:
        raise HandleError(f"The table exceeds the element limit of {limit}.")
    if nbytes > max_bytes:
        raise HandleError(f"The table exceeds the byte limit of {max_bytes}.")


def _shape_text(shape: tuple) -> str:
    return "(" + ", ".join("N" if dim is None else str(dim) for dim in shape) + (",)" if len(shape) == 1 else ")")


def _check_shape(actual: tuple, expected: tuple | None, name: str) -> None:
    if expected is not None:
        if len(actual) != len(expected) or any(w is not None and a != w for a, w in zip(actual, expected)):
            raise HandleError(f"{name} expects shape {_shape_text(expected)}. Received {_short(actual)}.")
    elif not 1 <= len(actual) <= _MAX_RANK:
        raise HandleError(f"{name} expects an array of rank 1 through {_MAX_RANK}. Received shape {_short(actual)}.")


def _check_dtype(dtype: np.dtype, kind: str | None, name: str) -> None:
    if kind == "int" and dtype.kind not in "iu":
        raise HandleError(f"{name} requires an integer dtype. Received dtype {_short(dtype)}.")
    if dtype.kind not in "iuf":
        raise HandleError(f"{name} requires a real numeric dtype. Received dtype {_short(dtype)}.")


def _read_npy(stream, max_bytes: int, name: str, kind=None, shape=None) -> np.ndarray:
    # Read a bounded prefix even if the advertised header size is huge / 宣言が巨大でも先頭だけ読む。
    header = io.BytesIO(stream.read(_NPY_HEADER_BYTES + 12))
    try:
        version = np.lib.format.read_magic(header)
        if version == (1, 0):
            dims, fortran, dtype = np.lib.format.read_array_header_1_0(header)
        elif version in ((2, 0), (3, 0)):
            dims, fortran, dtype = np.lib.format.read_array_header_2_0(header)
        else:
            raise ValueError("unknown NPY format version")
    except Exception:                                           # noqa: BLE001 - the header is untrusted text
        raise HandleError(f"{name} has an invalid or oversized NPY header.") from None
    _check_dtype(dtype, kind, name)
    count = math.prod(dims)
    if any(type(d) is not int or d < 0 or d > np.iinfo(np.intp).max for d in dims):
        raise HandleError(f"{name} has an invalid NPY shape.")
    nbytes = count * dtype.itemsize
    _check_size(count, nbytes, max_bytes)
    _check_shape(dims, shape, name)
    if os.fstat(stream.fileno()).st_size - header.tell() != nbytes:
        raise HandleError(f"{name} has an NPY payload size that disagrees with the header.")
    stream.seek(header.tell())
    values = np.fromfile(stream, dtype=dtype, count=count)
    if values.size != count:
        raise HandleError(f"{name} has a truncated NPY payload.")
    return values.reshape(dims, order="F" if fortran else "C")


def _check_array(value, *, max_bytes: int, name: str, kind=None, shape=None) -> np.ndarray:
    if not isinstance(value, np.ndarray):
        raise HandleError(f"{name} requires a numeric array.")
    _check_dtype(value.dtype, kind, name)
    _check_shape(value.shape, shape, name)
    _check_size(value.size, value.nbytes, max_bytes)
    if not np.isfinite(value).all():
        raise HandleError(f"{name} requires finite values.")
    if kind == "number":
        _check_size(value.size, value.size * np.dtype(np.float64).itemsize, max_bytes)
        with np.errstate(invalid="ignore", over="ignore"):
            converted = value.astype(np.float64, copy=False)
            if not np.isfinite(converted).all() or not np.array_equal(value, converted.astype(value.dtype, copy=False)):
                raise HandleError(f"{name} has values that cannot be represented exactly as float64.")
        value = converted
    return value


def read_table(store, path: str, name: str, *, kind=None, shape=None) -> tuple[np.ndarray, str]:
    """Read a local NPY and validate its header and array / ローカル NPY の見出しと配列を検査して読む。"""
    try:
        with _opened(store, path) as (stream, real, label):
            if not real.lower().endswith(".npy"):
                raise HandleError(f"{name} expects a .npy table file.")
            return _check_array(_read_npy(stream, store.max_bytes, name, kind, shape),
                                max_bytes=store.max_bytes, name=name, kind=kind, shape=shape), label
    except (OSError, OverflowError, ValueError) as exc:
        if isinstance(exc, HandleError):
            raise
        raise HandleError(f"{name} could not be read as an NPY table.") from None


def read_geometry(store, path: str) -> tuple[dict, str]:
    """Send only a bounded file body to the geometry reader / 上限内のファイル本体だけを形状の読み手に渡す。"""
    from .opworker import OpWorkerError, run_isolated

    try:
        with _opened(store, path) as (stream, real, label):
            ext = os.path.splitext(real)[1].lower()
            if ext not in GEOMETRY_FORMATS:
                raise HandleError("The geometry file has an unsupported extension.")
            size = os.fstat(stream.fileno()).st_size
            if size > store.max_bytes:
                raise HandleError(f"The geometry file exceeds the byte limit of {store.max_bytes}.")
            body = stream.read(size + 1)
    except OSError:
        raise HandleError("The geometry file could not be read.") from None
    if len(body) != size:
        raise HandleError("The geometry file changed size while it was being read.")
    try:
        result, _ = run_isolated(
            {"geometry_reader": ext, "max_elements": int(get_system("mcp_stack_max_pixels")),
             "max_result_bytes": min(store.max_bytes, int(get_system("mcp_pipeline_max_intermediate_bytes")))},
            [np.frombuffer(body, dtype=np.uint8)], {},
            time_limit_s=float(get_system("mcp_op_time_limit_s")),
            max_rss=int(get_system("mcp_op_memory_limit_bytes")),
        )
    except OpWorkerError as exc:
        raise HandleError(f"The geometry file could not be read. {exc}") from None
    return result, label


def decode_geometry(ext: str, body: np.ndarray, scratch: str) -> dict:
    """Use existing readers inside the worker / ワーカー内で既存の読み手を使う。"""
    import fileio

    raw = body.tobytes()
    omitted = []
    step = None
    if ext in STEP_FORMATS:
        from cadstress import cad_read_step

        if any(part[1] for part in _STEP_REFERENCE.finditer(raw)):
            raise ValueError("The STEP file must be self-contained. Export the assembly with all parts embedded.")
        path = os.path.join(scratch, "part" + ext)
        with open(path, "wb") as stream:
            stream.write(raw)
        part = cad_read_step(path, tolerance_mm=STEP_MESH_TOLERANCE_MM)
        vertices, faces = part["vertices_mm"], part["faces"]
        step = {key: part[key] for key in ("backend", "bodies", "part_count", "solids", "warnings", "parts", "surfaces",
                                           "tolerance_mm", "sampled_chord_error_mm", "volume_mm3", "mass_properties_reason")}
        centroid = part["centroid_mm"]
        step["centroid_mm"] = None if centroid is None else centroid.tolist()
    elif ext == ".glb":
        from meshio_opt import _gltf_raw_document, read_gltf_merged

        if not raw.startswith(b"glTF"):
            raise ValueError("A GLB mesh must have a binary glTF header.")
        path = os.path.join(scratch, "part" + ext)
        with open(path, "wb") as stream:
            stream.write(raw)
        document = _gltf_raw_document(path, "GLB file")
        if any(buffer.get("uri") for buffer in document.get("buffers", [])):
            raise ValueError("A GLB mesh must contain its buffers in the binary chunk.")
        vertices, faces = read_gltf_merged(path, external=False)
    elif ext == ".ply":
        from mesh import _read_ply_mesh

        vertices, faces = _read_ply_mesh(raw, "PLY file", omitted=omitted)
    elif ext in _MESH_FORMATS:
        reader = {".obj": fileio.mesh_read_obj, ".stl": fileio.mesh_read_stl, ".off": fileio.mesh_read_off}[ext]
        vertices, faces = reader(raw)
    elif ext == ".pcd":
        from mesh import _finite_points, _read_pcd

        points, _ = _read_pcd(raw, "PCD file")
        return {"points": _finite_points(points, "points", "PCD file")}
    elif ext in _POINT_FORMATS:
        return {"points": fileio.points_read_xyz(raw)}
    else:
        raise ValueError("Unsupported geometry format.")
    from mesh_props import _boundary_edge_keys

    result = {"vertices": vertices, "faces": faces, "boundary_edges": len(_boundary_edge_keys(faces, len(vertices)))}
    if omitted:
        result["omitted_attributes"] = omitted
    if step is not None:
        result["step"] = step
    return result


def mesh_coordinates(vertices, ext, *, unit=None, up=None, target_unit=None, target_up=None):
    """Declare or explicitly convert mesh coordinates / メッシュの座標系を申告または明示的に変換する。"""
    if ext == ".glb":
        if unit not in (None, "m") or up not in (None, "y"):
            raise HandleError("GLB uses metres and Y-up. Use target_unit or target_up to convert.")
        unit, up = "m", "y"
    if ext in STEP_FORMATS:
        if unit not in (None, "mm"):
            raise HandleError("STEP geometry is read in millimetres. Use target_unit to convert.")
        unit = "mm"
    if target_unit is not None:
        if unit is None:
            raise HandleError("The mesh unit is unknown. Declare unit before converting to target_unit.")
        if target_unit != unit:
            with np.errstate(over="ignore", under="ignore"):
                converted = vertices * (MESH_UNITS[unit] / MESH_UNITS[target_unit])
            if not np.isfinite(converted).all() or np.any((vertices != 0) & (converted == 0)):
                raise HandleError("The converted mesh coordinates are outside the representable range.")
            vertices = converted
        unit = target_unit
    if target_up is not None:
        if up is None:
            raise HandleError("The mesh up axis is unknown. Declare up before converting to target_up.")
        if target_up != up:
            # Rotate by a quarter turn and preserve handedness / 直角に回転して座標系の向きを保つ。
            source, destination = MESH_UP_AXES.index(up), MESH_UP_AXES.index(target_up)
            converted = vertices.copy()
            converted[:, destination], converted[:, source] = vertices[:, source], -vertices[:, destination]
            vertices = converted
        up = target_up
    return vertices, {"unit": unit or "unknown", "up": up or "unknown"}


@lru_cache(maxsize=None)
def _declared_shapes(op: str) -> dict:
    """Numeric container shapes from the operator ledger / 演算子台帳が示す数値コンテナの形。"""
    from opassist import param_spec

    return {row["name"]: row["container"]["shape"] for row in param_spec(op)
            if row["kind"] in ("int", "number") and len(row.get("container", {}).get("shape", ())) >= 2}


def table_parameter(edge: dict, row: dict) -> tuple[str, tuple | None] | None:
    """Return the element kind and optional shape / 表の要素型と形を返す。"""
    if row.get("kind") not in ("int", "number"):
        return None
    name, executor = row["name"], edge["executor"]
    special = _EXTERNAL_PARAMETERS.get((edge["op"], name))
    if special is not None:
        return special
    if name in executor.get("table_shapes", {}):
        return row["kind"], tuple(executor["table_shapes"][name])
    shape = _declared_shapes(edge["op"]).get(name)
    return (row["kind"], shape) if shape or name in executor.get("array_params", ()) else None


def resolve_table(store, value: str, name: str, kind: str, shape: tuple | None) -> np.ndarray:
    """Resolve a table handle or NPY file to a numeric array / 表のハンドルか NPY を配列に解決する。"""
    if value.startswith("fullseye://"):
        meta, array = store.get(value)
        param = name.rsplit(".", 1)[-1]
        allowed = _TABLE_SORTS
        if param in ("vertices", "rim_points") and kind == "number":
            allowed = allowed | {"points", "keypoints"}
        elif param == "labels":
            allowed = allowed | {"labels", "labels2d"}
        elif shape is not None and len(shape) == 1:
            allowed = allowed | {"signal"}
        if meta["sort"] not in allowed:
            raise HandleError(f"{name} cannot use a handle of sort {meta['sort']}. Use a numeric table handle.")
        return _check_array(array, name=name, max_bytes=store.max_bytes, kind=kind, shape=shape)
    return read_table(store, value, name, kind=kind, shape=shape)[0]


def mesh_edges(graph: dict) -> list[dict]:
    """Expose the runtime mesh bridge against the frozen graph / 凍結グラフへメッシュの実行口を足す。"""
    kinds = {
        "mesh_cut_open": {"near": "number", "holes": "bool"},
        "mesh_unfold": {"up": "number", "noise_mm": "number", "iters": "int", "tol": "number"},
    }
    worker_mesh_ops = {
        "mesh_cut_by_plane": ("opssolidconv", "OPSSOLIDCONV", ["mesh", "frame"],
                              {"side": ("above", "below")}, {}, []),
        "mesh_unfold_raster": ("ops3d", "OPS3D", ["flat"],
                               {"values_per": ("auto", "vertex", "face"), "side": ("front", "back")},
                               {"mm_per_px": "number", "values": "number", "fill": "number"}, ["values"]),
    }
    usage = {
        "mesh_cut_open": "Input: fullseye_load_image.mesh.handle. Pass the returned handle to mesh_unfold.",
        "mesh_unfold": "Input: mesh_cut_open's handle, or an already open mesh. For Z-up pass up=[0,0,1]. "
                       "Show the output handle with fullseye_show(window='Flat'), then "
                       "fullseye_windows(action='save', window='Flat', path='flat.png').",
        "mesh_unfold_raster": "Input: mesh_unfold's handle. Load or convert mesh coordinates to mm for mm_per_px. "
                              "Show this handle for the image or coverage mask.",
        "mesh_cut_by_plane": "Inputs in order: loaded mesh.handle and the table handle returned by plane_frame.",
        "mesh_volume": "Input: loaded mesh.handle. Check warnings about open edges before using the signed volume.",
        "mesh_slice_contours": "Input: loaded mesh.handle. Pass z in the mesh coordinate units.",
    }
    # Two triangles hinged at a shared edge / 共通辺で折れた二つの三角形。
    hinge = {"vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 1]], "faces": [[0, 1, 2], [1, 3, 2]]}
    examples = {
        "mesh_cut_by_plane": [{"op": "alpha_shape_mesh", "inputs": ["have:points"], "params": {"alpha": 1.0}},
                              {"op": "plane_frame", "inputs": ["have:points"]},
                              {"op": "mesh_cut_by_plane", "inputs": ["stage:1", "stage:2"]}],
        "mesh_unfold_raster": [{"op": "mesh_unfold", "params": hinge},
                               {"op": "mesh_unfold_raster", "inputs": ["stage:1"], "params": {"mm_per_px": 0.1}}],
    }
    split_meshes = _FACE_OPERATORS - kinds.keys()
    edges = []
    for edge in graph["edges"]:
        name = edge["op"]
        if name in usage:
            edge = dict(edge, mcp_usage=usage[name])
        if name in worker_mesh_ops and not edge.get("verified_executable"):
            module, table, data_names, choices, numbers, arrays = worker_mesh_ops[name]
            params = []
            for row in edge["parameter_schema"]:
                key = row["name"]
                if key in choices:
                    params.append(dict(row, kind="choice", type="choice", choices=list(choices[key])))
                else:
                    params.append(dict(row, kind=numbers[key], type=numbers[key]))
            enabled = dict(edge, verified_executable=True, parameter_schema=params, executor=dict(
                edge["executor"], isolation="worker", ledger_module=module, ledger_table=table,
                key=name, data_names=data_names, literal_inputs=[], array_params=arrays),
                example={"stages": examples[name]}, verification={"source": "tests/test_mcp_large_tables.py", "status": "ok"})
            enabled.pop("not_executable_in_mcp", None)
            enabled.pop("mcp_probe", None)
            edges.append(enabled)
            continue
        if name in split_meshes and edge.get("verified_executable"):
            edges.append(dict(edge, executor=dict(edge["executor"], mesh_parts=True)))
            continue
        # The probe may have verified these two with points and faces apart; a mesh handle and named parts need the bridge all the same
        # 点と面を別に渡す形だけが確かめ済みでも、メッシュのハンドルと名前つきの部品にはこの口が要る
        if name not in kinds or edge.get("inputs") != ["mesh"]:
            edges.append(edge)
            continue
        vector = "near" if name == "mesh_cut_open" else "up"
        params = [dict(row, kind=kinds[name][row["name"]], type=kinds[name][row["name"]])
                  for row in edge["parameter_schema"] if row["name"] in kinds[name]]
        params[:0] = [{"name": param, "kind": kind, "type": kind, "required": False}
                      for param, kind in (("vertices", "number"), ("faces", "int"))]
        example = {"stages": [{"op": name, "params": hinge}]}
        enabled = dict(edge, verified_executable=True, parameter_schema=params, executor=dict(
            edge["executor"], isolation="worker", ledger_module="ops3d", ledger_table="OPS3D",
            key=name, data_names=["vertices"], table_shapes={"vertices": (None, 3), vector: (3,)},
            literal_inputs=["vertices"], array_params=["faces", "vertices"], mesh_parts=True),
            example=example, verification={"source": "tests/test_mcp_large_tables.py", "status": "ok"})
        enabled.pop("not_executable_in_mcp", None)
        enabled.pop("mcp_probe", None)
        edges.append(enabled)
    return edges
