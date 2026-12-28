# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""File-backed MCP table inputs and mesh handles / MCP のファイル入力とメッシュのハンドル。"""

import json
import os
import stat
import struct
from pathlib import Path

import numpy as np
import pytest

import mesh
import meshunfold
from mathgeometry import angle_defect, mesh_euler_characteristic
from fullseye.mcp import Catalog, server
from fullseye.mcp.handles import HandleStore
from match3d import project_points


@pytest.fixture(scope="module")
def cat():
    from fullseye.mcp.opworker import close_worker

    yield Catalog.load()
    close_worker()


@pytest.fixture
def store(tmp_path):
    root = tmp_path / "open"
    root.mkdir()
    return HandleStore(roots=[str(root)], thumb_dir=str(tmp_path / "thumbs"))


def _path(store, name):
    return Path(store.roots[0]) / name


def _call(cat, store, tool, **arguments):
    reply = server.dispatch(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "fullseye_" + tool, "arguments": arguments}},
        cat, store,
    )
    assert "error" not in reply, reply
    result = reply["result"]
    assert not result["isError"], result["content"]
    return result["structuredContent"]


def _refused(cat, store, tool, expected, **arguments):
    reply = server.dispatch(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "fullseye_" + tool, "arguments": arguments}},
        cat, store,
    )
    if "error" in reply:
        assert reply["error"]["code"] == -32602, reply
        message = reply["error"]["message"]
    else:
        assert reply["result"]["isError"], reply
        message = reply["result"]["content"][0]["text"]
    assert expected in message, message
    assert store.roots[0] not in message, message


def _curved_part(strips, rows):
    angle, height = np.meshgrid(np.linspace(-0.7, 0.9, strips + 1), np.linspace(-2, 3, rows + 1))
    v = np.c_[3 * np.cos(angle.ravel()), 3 * np.sin(angle.ravel()), height.ravel()]
    a = np.arange(len(v)).reshape(angle.shape)[:-1, :-1].ravel()
    b, c = a + 1, a + strips + 1
    f = np.stack([np.c_[a, b, c], np.c_[b, c + 1, c]], axis=1).reshape(-1, 3)
    return v, f


@pytest.mark.parametrize(("fmt", "strips", "rows"), [("ply", 100, 100), ("obj", 25, 32)])
def test_load_curved_part_and_unfold_through_mcp(cat, store, fmt, strips, rows):
    v, f = _curved_part(strips, rows)
    path = _path(store, "part." + fmt)
    mesh.write_mesh(str(path), v, f, binary=fmt == "ply")
    loaded = _call(cat, store, "load_image", path=path.name)
    vhandle, fhandle = (loaded[key]["handle"] for key in ("vertices", "faces"))
    vr, fr = mesh.read_mesh(str(path))
    np.testing.assert_array_equal(store.get(vhandle)[1], vr)
    np.testing.assert_array_equal(store.get(fhandle)[1], fr)
    assert store.get(fhandle)[1].dtype == np.int64
    np.save(_path(store, "faces.npy"), fr.astype(np.int32))
    opts = {"up": [0, 0, 1], "noise_mm": 0.0}
    out = _call(cat, store, "apply", op="mesh_unfold", handle=vhandle,
                params={"faces": fhandle if fmt == "ply" else "faces.npy", **opts}, vision="none")
    actual = store.get(out["handle"])[1]
    expected = meshunfold.mesh_unfold(vr, fr, **opts)
    assert actual.keys() == expected.keys()
    assert actual["ok"], actual["notes"]
    assert len(actual["faces"]) == 2 * strips * rows
    for key, want in expected.items():
        if isinstance(want, np.ndarray) and want.dtype.kind == "f":
            np.testing.assert_allclose(actual[key], want, rtol=2.3e-10, atol=0)
        elif isinstance(want, np.ndarray):
            np.testing.assert_array_equal(actual[key], want)
        else:
            assert actual[key] == want, key


@pytest.mark.parametrize("via_handle", [True, False])
def test_camera_matrix_from_a_file_or_handle(cat, store, via_handle):
    p = np.array([[-1, 2, 5], [1, -3, 4]], float)
    k = np.array([[3, 0, 1], [0, 4, -1], [0, 0, 1]], np.int16)
    np.save(_path(store, "camera.npy"), k)
    np.save(_path(store, "points.npy"), p)
    h = _call(cat, store, "load_image", path="points.npy", kind="points")["handle"]
    ref = (_call(cat, store, "load_image", path="camera.npy", kind="table")["handle"]
           if via_handle else "camera.npy")
    r = _call(cat, store, "pipeline", stages=[{"op": "project_points", "inputs": [h], "params": {"K": ref}}])
    np.testing.assert_allclose(store.get(r["handle"])[1], project_points(p, k.astype(float))[0], rtol=2.3e-10, atol=0)


@pytest.mark.parametrize("name, direct", [("angle_defect", angle_defect), ("mesh_euler_characteristic", mesh_euler_characteristic)])
def test_existing_mesh_operators_accept_face_tables(cat, store, name, direct):
    v, f = _curved_part(35, 22)
    np.save(_path(store, "faces.npy"), f)
    vertex = store.put(v, sort="points", provenance=[])["handle"]
    result = _call(cat, store, "apply", op=name, handle=vertex, params={"faces": "faces.npy"})
    actual = store.get(result["handle"])[1]
    expected = direct(v, f)
    for key, want in expected.items():
        if isinstance(want, np.ndarray) and want.dtype.kind == "f":
            np.testing.assert_allclose(actual[key], want, rtol=2.3e-10, atol=0)
        elif isinstance(want, np.ndarray):
            np.testing.assert_array_equal(actual[key], want)
        else:
            assert actual[key] == want


@pytest.mark.parametrize("dtype", [np.int64, np.uint64])
def test_integer_labels_reach_the_worker_boundary_exactly(cat, store, monkeypatch, dtype):
    labels = np.array([2**53 + 1, 2**53 + 3], dtype=dtype)
    np.save(_path(store, "labels.npy"), labels)
    image = store.put(np.zeros((80, 180)), sort="image", provenance=[])["handle"]
    points = store.put(np.array([[40., 20.], [40., 60.]]), sort="pairs", provenance=[])["handle"]
    called = []

    def check_labels(edge, args, params):
        assert edge["op"] == "label_points"
        assert params["labels"].dtype == dtype
        np.testing.assert_array_equal(params["labels"], labels)
        called.append(edge["op"])
        return args[0], {"elapsed_s": 0.0, **server._isolated_limits()}

    monkeypatch.setattr(server, "_run_isolated_stage", check_labels)
    _call(cat, store, "pipeline", stages=[{"op": "label_points", "inputs": [image, points],
                                          "params": {"labels": "labels.npy"}}], vision="none")
    assert called == ["label_points"]


@pytest.mark.parametrize("fmt", ["stl", "off"])
def test_mesh_parts_can_be_passed_as_named_parameters(cat, store, fmt):
    v, f = _curved_part(9, 5)
    path = _path(store, "part." + fmt)
    mesh.write_mesh(str(path), v, f, binary=fmt == "stl")
    loaded = _call(cat, store, "load_image", path=path.name)
    vr, fr = mesh.read_mesh(str(path))
    np.save(_path(store, "vertices.npy"), vr)
    vertices = "vertices.npy" if fmt == "stl" else {"ref": loaded["vertices"]["handle"]}
    stages = [{"op": "mesh_cut_open", "params": {"vertices": vertices, "faces": loaded["faces"]["handle"]}},
              {"op": "mesh_unfold", "params": {"up": [0, 0, 1], "noise_mm": 0.0}}]
    cut_and_flat = _call(cat, store, "pipeline", stages=stages, outputs=["stage:1", "stage:2"], vision="none")
    cut, flat = [store.get(row["handle"])[1] for row in cut_and_flat["outputs"]]
    expected_cut = meshunfold.mesh_cut_open(vr, fr)
    for got, want in zip(cut, expected_cut, strict=True):
        np.testing.assert_array_equal(got, want)
    expected_flat = meshunfold.mesh_unfold(*expected_cut, up=[0, 0, 1], noise_mm=0.0)
    np.testing.assert_allclose(flat["uv"], expected_flat["uv"], rtol=2.3e-10, atol=0)


@pytest.mark.parametrize("name", ["mesh_cut_open", "mesh_unfold"])
def test_discoverable_mesh_example_runs(cat, store, name):
    from fullseye.opsearch import _graph

    edge = next(row for row in _graph()["edges"] if row["op"] == name)
    assert edge["verified_executable"]
    stages = edge["example"]["stages"]
    faces = stages[0]["params"]["faces"]
    out = _call(cat, store, "pipeline", stages=stages, vision="none")
    value = store.get(out["handle"])[1]
    np.testing.assert_array_equal(value["faces"] if name == "mesh_unfold" else value[1], faces)
    if name == "mesh_unfold":
        np.testing.assert_allclose(value["area_ratio"], np.ones(len(faces)), rtol=2.3e-10, atol=0)


@pytest.mark.parametrize("strips", [4, 7])
def test_binary_gltf_handles_match_existing_reader(cat, store, strips):
    trimesh = pytest.importorskip("trimesh")
    pytest.importorskip("pygltflib")
    from meshio_opt import read_gltf_merged

    path = _path(store, "part.glb")
    v, f = _curved_part(strips, 5)
    path.write_bytes(trimesh.Trimesh(vertices=v, faces=f, process=False).export(file_type="glb"))
    actual = _call(cat, store, "load_image", path=path.name)
    vr, fr = read_gltf_merged(path)
    np.testing.assert_allclose(store.get(actual["vertices"]["handle"])[1], vr, rtol=2.3e-10, atol=0)
    np.testing.assert_array_equal(store.get(actual["faces"]["handle"])[1], fr)


@pytest.mark.parametrize("uri", ["//stand-in/share/vertices.bin", "../outside.bin"])
def test_glb_refuses_sidecar_buffers(cat, store, uri):
    document = json.dumps({"asset": {"version": "2.0"}, "buffers": [{"uri": uri, "byteLength": 12}]}).encode("ascii")
    document += b" " * (-len(document) % 4)
    glb = struct.pack("<4sIII4s", b"glTF", 2, 20 + len(document), len(document), b"JSON")
    _path(store, "sidecar.glb").write_bytes(glb + document)
    _refused(cat, store, "load_image", "must contain its buffers in the binary chunk", path="sidecar.glb")


@pytest.mark.parametrize("suffix", ["xyz", "pts"])
def test_xyz_point_files_produce_a_typed_handle(cat, store, suffix):
    import fileio

    points = np.array([[0.5, -2.0, 3.0], [1.0, 0.0, -5.0]])
    path = _path(store, "cloud." + suffix)
    path.write_text(fileio.points_write_xyz(points), encoding="ascii")
    out = _call(cat, store, "load_image", path=path.name)
    assert out["sort"] == "points"
    np.testing.assert_array_equal(store.get(out["handle"])[1], points)


@pytest.mark.parametrize("bad", [np.zeros((3, 2)), np.zeros((2, 3, 3))], ids=["columns", "rank"])
def test_matrix_file_reports_required_and_actual_shape(cat, store, bad):
    np.save(_path(store, "camera.npy"), bad)
    h = store.put(np.array([[0., 0., 1.]]), sort="points", provenance=[])["handle"]
    stage = {"op": "project_points", "inputs": [h], "params": {"K": "camera.npy"}}
    for tool in ("validate_pipeline", "pipeline"):
        _refused(cat, store, tool, "project_points.K expects shape (3, 3)", stages=[stage])


@pytest.mark.parametrize("bad", [np.ones((1, 3), bool), np.array([[0., 1., 2.5]])], ids=["bool", "fraction"])
def test_face_files_require_an_integer_dtype(cat, store, bad):
    np.save(_path(store, "faces.npy"), bad)
    h = store.put(np.eye(3), sort="points", provenance=[])["handle"]
    _refused(cat, store, "apply", "mesh_cut_open.faces requires an integer dtype", op="mesh_cut_open",
             handle=h, params={"faces": "faces.npy"})


@pytest.mark.parametrize("sort", ["image", "color", "points", "labels"])
def test_handles_of_another_kind_are_refused_as_camera_matrices(cat, store, sort):
    h = store.put(np.array([[0., 0., 1.]]), sort="points", provenance=[])["handle"]
    bad = store.put(np.eye(3), sort=sort, provenance=[])["handle"]
    _refused(cat, store, "apply", "project_points.K cannot use a handle of sort %s" % sort,
             op="project_points", handle=h, params={"K": bad})


@pytest.mark.parametrize("kind", ["object", "huge"])
def test_bad_npy_header_is_refused_before_loading(cat, store, monkeypatch, kind):
    path = _path(store, "bad.npy")
    if kind == "object":
        np.save(path, np.array([object()]))
        expected = "dtype object"
    else:
        with path.open("wb") as stream:
            np.lib.format.write_array_header_2_0(stream, {"descr": "<f8", "fortran_order": False, "shape": (10**9, 3)})
        expected = "element limit"
    monkeypatch.setattr(np, "fromfile", lambda *a, **kw: pytest.fail("The NPY payload must not be loaded"))
    _refused(cat, store, "load_image", expected, path=path.name, kind="table")


@pytest.mark.parametrize("spelling", ["//stand-in/share/table.npy", r"\\stand-in\share\table.npy"])
def test_unc_is_refused_without_probing(cat, store, monkeypatch, spelling):
    def no_unc(fn):
        def guard(path, *args, **kwargs):
            assert not isinstance(path, str) or "stand-in" not in path
            return fn(path, *args, **kwargs)
        return guard

    for fn in ("stat", "lstat", "readlink"):
        monkeypatch.setattr(os, fn, no_unc(getattr(os, fn)))
    _refused(cat, store, "load_image", "UNC paths are refused", path=spelling, kind="table")


@pytest.mark.parametrize("absolute", [False, True])
def test_paths_outside_open_roots_are_refused_before_probing(cat, store, tmp_path, monkeypatch, absolute):
    outside = tmp_path / "private.npy"
    np.save(outside, np.eye(3))
    source = str(outside) if absolute else "../private.npy"
    real_lstat = os.lstat

    def lstat(path, *args, **kwargs):
        assert os.path.normcase(path) != os.path.normcase(str(outside))
        return real_lstat(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", lstat)
    _refused(cat, store, "load_image", "outside the open roots", path=source, kind="table")


@pytest.mark.parametrize("target", ["../outside", "//stand-in/share"])
def test_link_targets_are_checked_before_following_them(cat, store, monkeypatch, target):
    original = os.lstat
    link = _path(store, "link")

    def lstat(path, *args, **kwargs):
        assert "outside" not in str(path) and "stand-in" not in str(path)
        if os.path.normcase(path) == os.path.normcase(str(link)):
            return os.stat_result([stat.S_IFLNK] + [0] * 9)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", lstat)
    monkeypatch.setattr(os, "readlink", lambda path: target)
    _refused(cat, store, "load_image", "UNC paths are refused" if target.startswith("//") else "link points outside",
             path="link/table.npy", kind="table")


@pytest.mark.parametrize("fmt", ["stl", "ply"])
def test_mesh_headers_with_impossible_counts_are_refused(cat, store, fmt):
    path = _path(store, "oversized." + fmt)
    if fmt == "stl":
        path.write_bytes(b"binary STL".ljust(80, b"\0") + b"\xff" * 4)
    else:
        path.write_bytes(b"ply\nformat binary_little_endian 1.0\nelement vertex 1000000000\nproperty double x\nend_header\n")
    _refused(cat, store, "load_image", "The geometry file could not be read.", path=path.name)


@pytest.mark.parametrize("bad_field", [b"float int", b"uchar float"])
def test_ply_face_lengths_and_indices_must_be_integer_types(cat, store, bad_field):
    import fileio

    path = _path(store, "wrong-field.ply")
    v, f = _curved_part(3, 2)
    valid = fileio.mesh_write_ply({"vertices": v, "faces": f}, binary=True)
    path.write_bytes(valid.replace(b"uchar int vertex_indices", bad_field + b" vertex_indices", 1))
    _refused(cat, store, "load_image", "PLY face list lengths and indices require integer types", path=path.name)


@pytest.mark.parametrize("length", [2**31 - 1, 2**32 - 1])
def test_ply_list_size_is_checked_before_building_a_dtype(cat, store, length):
    path = _path(store, "wrong-length.ply")
    header = (b"ply\nformat binary_little_endian 1.0\nelement vertex 3\n"
              b"property double x\nproperty double y\nproperty double z\nelement face 1\n"
              b"property list uint int vertex_indices\nend_header\n")
    path.write_bytes(header + np.eye(3, dtype="<f8").tobytes() + struct.pack("<I", length))
    _refused(cat, store, "load_image", f"PLY list of length {length}", path=path.name)
