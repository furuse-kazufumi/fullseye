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


def test_camera_refuses_transpose_and_keeps_legacy_projection(cat, store):
    points = np.array([[-1, 2, 5], [1, -3, 4]], float)
    k = np.array([[6, 0.25, 2], [0, 8, -2], [0, 0, 2]], np.float32)
    handle = store.put(points, sort="points", provenance=[])["handle"]
    path = _path(store, "camera.npy")
    np.save(path, k)
    stage = {"op": "project_points", "inputs": [handle], "params": {"K": path.name}}
    result = _call(cat, store, "pipeline", stages=[stage])
    np.testing.assert_allclose(store.get(result["handle"])[1], [[0.8, 1.2], [3.5, -8.]])
    np.save(path, k.T)
    _refused(cat, store, "pipeline", "camera matrix was transposed", stages=[stage])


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

    def check_labels(edge, args, params, **_context):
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
    assert (actual["unit"], actual["up"]) == ("m", "y")
    vr, fr = read_gltf_merged(path)
    np.testing.assert_allclose(store.get(actual["vertices"]["handle"])[1], vr, rtol=2.3e-10, atol=0)
    np.testing.assert_array_equal(store.get(actual["faces"]["handle"])[1], fr)
    converted = _call(cat, store, "load_image", path=path.name, target_unit="mm", target_up="z")
    assert (converted["unit"], converted["up"]) == ("mm", "z")
    np.testing.assert_array_equal(store.get(converted["vertices"]["handle"])[1], vr[:, [0, 2, 1]] * [1000, -1000, 1000])


def test_unitless_mesh_requires_declaration_before_conversion(cat, store):
    path = _path(store, "part.off")
    vertices, faces = _curved_part(4, 3)
    mesh.write_mesh(str(path), vertices, faces)
    raw = _call(cat, store, "load_image", path=path.name)
    declared = _call(cat, store, "load_image", path=path.name, unit="mm", up="z")
    assert (raw["unit"], raw["up"]) == ("unknown", "unknown")
    assert (declared["unit"], declared["up"]) == ("mm", "z")
    assert raw["handle"] != declared["handle"]
    np.testing.assert_array_equal(store.get(raw["vertices"]["handle"])[1], vertices)
    np.testing.assert_array_equal(store.get(declared["vertices"]["handle"])[1], vertices)
    _refused(cat, store, "load_image", "Declare unit", path=path.name, target_unit="mm")


def test_loaded_mesh_supports_volume_and_both_sections(cat, store):
    vertices = np.array([[0, 0, 0], [2, 0, 0], [0, 3, 0], [0, 0, 4]], float)
    faces = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
    path = _path(store, "tetra.stl")
    mesh.write_mesh(str(path), vertices, faces)
    loaded = _call(cat, store, "load_image", path=path.name, unit="mm", up="z")
    handle = loaded["mesh"]["handle"]
    assert loaded["handle"] == handle and loaded["boundary_edges"] == 0
    parts = store.get(handle)[1]
    assert all(array is store.get(loaded[key]["handle"])[1]
               for array, key in zip(parts, ("vertices", "faces"), strict=True))
    volume = _call(cat, store, "apply", op="mesh_volume", handle=handle)
    assert volume["value"] == pytest.approx(4)
    assert "warnings" not in volume and volume["stages"][0]["units"]["value"] == "mm³"
    section = _call(cat, store, "apply", op="mesh_slice_contours", handle=handle, params={"z": 2})
    table = store.get(section["handle"])[1]
    x, y = table["x"], table["y"]
    assert np.unique(table["ring"]).size == 1
    assert (x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2 == pytest.approx(0.75)
    plane = store.put(np.array([[0., 0., 2.], [1., 0., 2.], [0., 1., 2.]]), sort="points", provenance=[])["handle"]
    cut = _call(cat, store, "pipeline", stages=[{"op": "plane_frame", "inputs": [plane]},
                                                {"op": "mesh_cut_by_plane", "inputs": [handle, "stage:1"]}])
    cross_section = store.get(cut["handle"])[1]
    assert cross_section["area"] == pytest.approx(0.75)
    assert len(cross_section["rings"]) == 1 and cross_section["lines"] == []


def test_mcp_reports_open_stl_edges_and_preserves_volume_warning(cat, store):
    vertices = np.array([[0, 0, 0], [2, 0, 0], [0, 3, 0], [0, 0, 4]], float)
    faces = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
    corners = vertices[faces]
    gap = 1 / 1024
    corners[0, :, 2] -= gap
    path = _path(store, "open.stl")
    mesh.write_mesh(str(path), corners.reshape(-1, 3), np.arange(faces.size).reshape(faces.shape))
    loaded = _call(cat, store, "load_image", path=path.name)
    assert loaded["boundary_edges"] == 6
    result = _call(cat, store, "apply", op="mesh_volume", handle=loaded["handle"])
    assert result["value"] == pytest.approx(4 + gap)
    assert "6 edges belong to one triangle only" in result["warnings"][0]
    assert "the number depends on the origin" in result["warnings"][0]


def test_whole_mesh_unfold_raster_and_view_use_flat_coordinates(cat, store):
    import fullseye_view3d

    v, f = _curved_part(8, 5)
    path = _path(store, "part.off")
    mesh.write_mesh(str(path), v, f)
    loaded = _call(cat, store, "load_image", path=path.name, unit="mm", up="z")
    out = _call(cat, store, "pipeline", handle=loaded["handle"], vision="none", stages=[
        {"op": "mesh_unfold", "params": {"up": [0, 0, 1], "noise_mm": 0}},
        {"op": "mesh_unfold_raster", "params": {"mm_per_px": 0.25}},
    ], outputs=["stage:1", "stage:2"])
    flat, raster = [store.get(row["handle"])[1] for row in out["outputs"]]
    width = 8 * 6 * np.sin(1.6 / 16)
    assert flat["ok"]
    np.testing.assert_allclose(np.ptp(flat["uv"], axis=0), [width, 5], atol=1e-8)
    packed = fullseye_view3d.pack(flat)
    assert packed["meta"]["view"]["pitch"] == 90
    points, triangles = fullseye_view3d.unpack(packed)[:2]
    np.testing.assert_allclose(np.ptp(points, axis=0), [width, 5, 0], atol=1e-8)
    np.testing.assert_array_equal(triangles, f)
    assert raster["mask"].shape == (20, 20)
    assert raster["px_area_mm2"].sum() == pytest.approx(width * 5)
    metres = _call(cat, store, "load_image", path=path.name, unit="m")
    unfolded = _call(cat, store, "apply", op="mesh_unfold", handle=metres["handle"], params={"up": [0, 0, 1]})
    _refused(cat, store, "apply", 'Reload with target_unit="mm"', op="mesh_unfold_raster",
             handle=unfolded["handle"], params={"mm_per_px": 0.25})


@pytest.mark.parametrize("container", ["ascii", "binary_big_endian"])
def test_ply_skips_attributes_and_keeps_concave_face(cat, store, container):
    vertices = [(0, 0, 0), (4, 0, 0), (4, 1, 0), (1, 1, 0), (1, 4, 0), (0, 4, 0)]
    head = (f"ply\nformat {container} 1.0\nelement vertex 6\nproperty float x\nproperty float y\n"
            "property float z\nproperty uint label\nelement face 1\nproperty int material_index\n"
            "property list uchar int vertex_indices\nproperty list uchar float texcoord\nend_header\n").encode("ascii")
    if container == "ascii":
        body = ("".join(f"{x} {y} {z} 4294967295\n" for x, y, z in vertices)
                + "7 6 0 1 2 3 4 5 2 0.25 0.75\n").encode("ascii")
    else:
        body = b"".join(struct.pack(">fffI", *v, 4294967295) for v in vertices)
        body += struct.pack(">iB6iBff", 7, 6, *range(6), 2, 0.25, 0.75)
    path = _path(store, "annotated.ply")
    path.write_bytes(head + body)
    result = _call(cat, store, "load_image", path=path.name)
    assert result["omitted_attributes"] == ["vertex.label", "face.material_index", "face.texcoord"]
    v, f = store.get(result["handle"])[1]
    np.testing.assert_array_equal(v, vertices)
    a, b, c = v[f].transpose(1, 0, 2)
    signed_area = np.cross(b - a, c - a)[:, 2] / 2
    assert np.all(signed_area > 0) and signed_area.sum() == pytest.approx(7)


@pytest.mark.parametrize("uri", ["//stand-in/share/vertices.bin", "../outside.bin"])
def test_glb_refuses_sidecar_buffers(cat, store, uri):
    document = json.dumps({"asset": {"version": "2.0"}, "buffers": [{"uri": uri, "byteLength": 12}]}).encode("ascii")
    document += b" " * (-len(document) % 4)
    glb = struct.pack("<4sIII4s", b"glTF", 2, 20 + len(document), len(document), b"JSON")
    _path(store, "sidecar.glb").write_bytes(glb + document)
    _refused(cat, store, "load_image", "must contain its buffers in the binary chunk", path="sidecar.glb")


def test_step_load_has_mesh_handles_and_reports_the_reader(cat, store):
    from spikes.cad_stress.step_write import plate_step

    path = _path(store, "part.STP")
    plate_step(path, size=(20., 10., 2.), radius=2.)
    loaded = _call(cat, store, "load_image", path=path.name, target_unit="cm")
    assert loaded["sort"] == "mesh" and loaded["unit"] == "cm" and loaded["boundary_edges"] == 0
    step = loaded["step"]
    assert step["backend"] in {"cascadio", "stepmesh"} and step["part_count"] == step["solids"] == 1
    assert step["tolerance_mm"] == 0.05
    assert step["volume_mm3"] == pytest.approx((200 - 4 * np.pi) * 2, abs=1)
    assert step["centroid_mm"] == pytest.approx([0, 0, 1], abs=1e-3)
    assert step["mass_properties_reason"] is None
    assert loaded["handle"] == loaded["mesh"]["handle"]
    V, F = store.get(loaded["handle"])[1]
    assert np.ptp(V, axis=0) == pytest.approx([2, 1, 0.2])
    np.testing.assert_array_equal(store.get(loaded["vertices"]["handle"])[1], V)
    np.testing.assert_array_equal(store.get(loaded["faces"]["handle"])[1], F)
    _refused(cat, store, "load_image", "STEP geometry is read in millimetres", path=path.name, unit="in")


def test_step_load_reports_why_mass_properties_are_unavailable(cat, store, monkeypatch):
    from fullseye.mcp import opworker
    from spikes.cad_stress.step_write import plate_step

    path = _path(store, "open.step")
    plate_step(path, size=(20., 10., 2.), radius=2.)
    # Simulate a missing mesh triangle at the reader boundary / 読み手が返すメッシュの三角形の欠落を模擬する。
    reader = """
import cadstress
read = cadstress._step_mass_properties
def missing_face(vertices, faces, name):
    return read(vertices, faces[:-1], name)
cadstress._step_mass_properties = missing_face
"""
    hook = f"exec({reader!r}); sys.exit(_child_main"
    monkeypatch.setattr(opworker, "_BOOT", opworker._BOOT.replace("sys.exit(_child_main", hook))
    opworker.close_worker()
    try:
        reply = server.dispatch(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": "fullseye_load_image", "arguments": {"path": path.name}}},
            cat, store,
        )["result"]
    finally:
        opworker.close_worker()
    step = reply["structuredContent"]["step"]
    assert step["volume_mm3"] is step["centroid_mm"] is None
    assert "open edges" in step["mass_properties_reason"]
    assert step["mass_properties_reason"] in reply["content"][0]["text"]


def test_step_checks_open_folders_bytes_and_self_contained_input(cat, store, tmp_path):
    from spikes.cad_stress.step_write import plate_step

    outside = tmp_path / "outside.step"
    plate_step(outside, size=(20., 10., 2.), radius=2.)
    _refused(cat, store, "load_image", "outside the open roots", path=str(outside))
    path = _path(store, "part.step")
    plate_step(path, size=(20., 10., 2.), radius=2.)
    with path.open("a", encoding="ascii") as f:
        f.write("\nREFERENCE;\nENDSEC;\n")
    _refused(cat, store, "load_image", "STEP file must be self-contained", path=path.name)
    store.max_bytes = path.stat().st_size - 1
    _refused(cat, store, "load_image", "exceeds the byte limit", path=path.name)
    assert not store._meta


@pytest.mark.parametrize(("limit", "value", "message"), [
    ("mcp_op_time_limit_s", 0.0001, "ran longer"),
    ("mcp_op_memory_limit_bytes", 1, "memory by more than"),
])
def test_step_worker_uses_time_and_memory_limits(cat, store, monkeypatch, limit, value, message):
    from fullseye.mcp import tables
    from fullseye.mcp.opworker import close_worker
    from spikes.cad_stress.step_write import plate_step

    path = _path(store, "limited.step")
    plate_step(path, size=(20., 10., 2.), radius=2.)
    get_setting = tables.get_system
    monkeypatch.setattr(tables, "get_system", lambda key: value if key == limit else get_setting(key))
    close_worker()
    _refused(cat, store, "load_image", message, path=path.name)
    assert not store._meta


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
    if os.name == "nt":                                                # the strict open reads links from their handle
        import _winapi

        from fullseye.mcp import files

        _winapi.CreateJunction(str(link.parent), str(link))
        monkeypatch.setattr(files._Handles, "target", lambda self, handle: target)
        under = files._Handles.under

        def recorded(self, folder, parts, how):
            assert "outside" not in str(parts) and "stand-in" not in str(parts)
            return under(self, folder, parts, how)

        monkeypatch.setattr(files._Handles, "under", recorded)

    def lstat(path, *args, **kwargs):
        assert "outside" not in str(path) and "stand-in" not in str(path)
        if os.name != "nt" and os.path.normcase(path) == os.path.normcase(str(link)):
            return os.stat_result([stat.S_IFLNK] + [0] * 9)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(os, "lstat", lstat)
    monkeypatch.setattr(os, "readlink", lambda path, **kw: target)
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
