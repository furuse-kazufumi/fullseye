"""FI3 file-I/O regressions: fail-closed paths, forms, glTF, and CSV."""

import base64
import json
import os
import struct
import subprocess
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pytest

import defs_io
import engine
import fileio
import imgio
import meshio_opt
import mesh
from fullseye import jsonio, parambundle, xlsxio


META = {"source": "fi3", "generated_at": "2026-12-05T00:00:00+09:00",
        "coordinate_meaning": "text"}


def _linked_parent(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    linked_parent = tmp_path / "linked-parent"
    try:
        linked_parent.symlink_to(outside, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            pytest.skip("the test environment cannot create directory symlinks")
        junction = subprocess.run(
            ["cmd", "/c", "mklink", "/J", os.fspath(linked_parent), os.fspath(outside)],
            capture_output=True, text=True, check=False,
        )
        if junction.returncode != 0:
            pytest.skip("the test environment cannot create directory links or junctions")
    return outside, linked_parent


def test_archive_accepts_user_selected_destination_parent_link(tmp_path):
    """展開先の親 link は利用者の選択として受け入れる。

    Archive extraction still resolves the destination and validates every
    member immediately before writing; accepting this parent is safe because
    the archive does not control that path choice. / The old FI3 expectation
    was changed because rejecting it broke valid extraction into the chosen
    real directory.
    """
    outside, linked_parent = _linked_parent(tmp_path)

    payload = fileio.archive_create({"secret-area.txt": b"ARCHIVE_DATA"}, "zip")
    requested = linked_parent / "new-destination"
    assert fileio.archive_extract(payload, requested) == ["secret-area.txt"]
    assert (outside / "new-destination" / "secret-area.txt").read_bytes() == b"ARCHIVE_DATA"


def test_general_writers_accept_ancestor_link(tmp_path):
    """利用者が選んだ ancestor link の下で全ての一般 writer が保存できる。

    Every ordinary writer must follow a user-selected symlink/junction
    ancestor; archive extraction has the separate untrusted-member gate.
    """
    physical, linked_parent = _linked_parent(tmp_path)
    output_dir = linked_parent / "outputs"
    output_dir.mkdir()
    points = np.array([[0.0, 0.0, 0.0], [1.0, 2.0, 3.0]])
    vertices = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    faces = np.array([[0, 1, 2]], dtype=np.int64)

    def write_text(path, text):
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def atomic_writer(path):
        return defs_io.atomic_write(path, lambda temporary: write_text(temporary, "ok"))

    def pair_writer(path):
        first, second = path.with_suffix(".a"), path.with_suffix(".b")
        defs_io.atomic_write_pair(
            first, second,
            lambda a, b: (write_text(a, "a"), write_text(b, "b")),
        )
        return first, second

    cases = [
        ("atomic_write", "atomic.txt", atomic_writer),
        ("atomic_write_pair", "pair.txt", pair_writer),
        ("imgio.save", "image.png", lambda p: imgio.save(p, np.zeros((3, 3)))),
        ("imgio.save_ply", "cloud.ply", lambda p: imgio.save_ply(p, points)),
        ("save_json", "value.json", lambda p: jsonio.save_json({"value": 1}, "table", p)),
        ("save_params", "params.json", lambda p: parambundle.save_params(parambundle.ParamBundle({"value": 1}), p)),
        ("save_xlsx_report", "report.xlsx",
         lambda p: xlsxio.save_xlsx_report([("Value", 1.0, "feature")], p, thumbnails=False)),
        ("write_mesh", "triangle.obj", lambda p: mesh.write_mesh(p, vertices, faces)),
        ("write_points", "points.xyz", lambda p: mesh.write_points(p, points)),
        ("FullseyeEngine.save", "pipeline.json", lambda p: engine.FullseyeEngine().save(p)),
    ]
    pytest.importorskip("openpyxl")
    for label, name, writer in cases:
        path = output_dir / name
        result = writer(path)
        written = result if isinstance(result, tuple) else (path,)
        assert all(Path(item).exists() for item in written), label
        assert all((physical / "outputs" / Path(item).name).exists() for item in written), label


@pytest.mark.parametrize("mutate,match", [
    (lambda payload: struct.pack_into("<f", payload, 256, float("nan")), "finite"),
    (lambda payload: struct.pack_into("<3f", payload, 256, 1.0, 1.0, 1.0), "norm"),
])
def test_nifti_rejects_malformed_qform(mutate, match):
    payload = bytearray(fileio.nifti_write(
        np.zeros((1, 1, 1), dtype=np.float32),
        meta={"affine": np.eye(4), "spatial_unit": "mm"}, compressed=False))
    struct.pack_into("<h", payload, 254, 0)  # Disable sform so qform is selected.
    mutate(payload)
    with pytest.raises(ValueError, match=match):
        fileio.nifti_read(bytes(payload))


def test_nifti_records_the_selected_affine_source():
    payload = bytearray(fileio.nifti_write(
        np.zeros((1, 1, 1), dtype=np.float32),
        meta={"affine": np.eye(4), "spatial_unit": "mm"}, compressed=False))
    _, qform_meta = fileio.nifti_read(bytes(payload))
    assert qform_meta["affine_source"] == "sform"
    struct.pack_into("<h", payload, 254, 0)
    _, sform_meta = fileio.nifti_read(bytes(payload))
    assert sform_meta["affine_source"] == "qform"


def _write_gltf(tmp_path, document, name):
    path = tmp_path / name
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def _gltf_document(*, scene=0, declared_length=None):
    positions = struct.pack("<9f", 1.0, 2.0, 3.0, 10.0, 20.0, 30.0, 100.0, 200.0, 300.0)
    indices = struct.pack("<3H", 0, 1, 2)
    data = positions + indices
    return {
        "asset": {"version": "2.0"},
        "buffers": [{
            "uri": "data:application/octet-stream;base64," + base64.b64encode(data).decode("ascii"),
            "byteLength": len(data) if declared_length is None else declared_length,
        }],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": 36},
            {"buffer": 0, "byteOffset": 36, "byteLength": 6},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 1, "componentType": 5123, "count": 3, "type": "SCALAR"},
        ],
        "meshes": [
            {"name": "first", "primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]},
            {"name": "second", "primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]},
        ],
        "nodes": [{"mesh": 0}, {"mesh": 1}],
        "scenes": [{"nodes": [0]}, {"nodes": [1]}],
        "scene": scene,
    }


def test_gltf_rejects_scene_index_out_of_range(tmp_path):
    path = _write_gltf(tmp_path, _gltf_document(scene=9), "scene.gltf")
    with pytest.raises(ValueError, match="scene index.*out of range"):
        meshio_opt.read_gltf(path)


def test_gltf_rejects_accessor_outside_declared_buffer(tmp_path):
    path = _write_gltf(tmp_path, _gltf_document(declared_length=36), "buffer.gltf")
    with pytest.raises(ValueError, match="declared buffer|bufferView"):
        meshio_opt.read_gltf(path)


def test_gltf_rejects_invalid_scene_graph_node_references():
    node = NS(mesh=None, children=[4], matrix=None, scale=None, rotation=None, translation=None)
    gltf = NS(nodes=[node], scenes=[NS(nodes=[0])], scene=0)
    with pytest.raises(ValueError, match="child node index"):
        list(meshio_opt._iter_mesh_nodes(gltf, "scene.gltf"))


def test_csv_roundtrip_preserves_quoted_multiline_cells():
    value = 'line one\nline "two",;'
    table = {"columns": {"name": [value], "tag": ["quoted, delimiter"]},
             "units": {"name": "text", "tag": "text"}, "meta": META}
    encoded = fileio.table_write_csv(table, units=table["units"], meta=META)
    decoded = fileio.table_read_csv(encoded)
    assert decoded["columns"]["name"].tolist() == [value]
    assert decoded["columns"]["tag"].tolist() == ["quoted, delimiter"]

    crlf_decoded = fileio.table_read_csv(encoded.replace("\n", "\r\n"))
    assert crlf_decoded["columns"]["name"].tolist() == [value.replace("\n", "\r\n")]
    assert '"line one\nline ""two"",;","quoted, delimiter"\n' in encoded
