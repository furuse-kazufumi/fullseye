# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""REV136B: what the MCP server answers is about the thing that it names.

An AI takes the answer as it is and chooses the next step from it: a handle, a type, a value and a picture in one answer must
belong to the same output, and what is dropped or refused must be said.
"""
from __future__ import annotations

import ast
import json

import numpy as np
import pytest

import fullseye
from fullseye.mcp import Catalog, server
from fullseye.mcp.handles import HandleStore
from fullseye.mcp.opworker import decode_tree, encode_tree
from fullseye.mcp.server import ArgError, call_tool, validate_pipeline


@pytest.fixture(scope="module")
def cat():
    return Catalog.load()


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("FULLSEYE_MCP_PROFILE", "full")
    monkeypatch.setenv("FULLSEYE_SHOW", "0")
    return HandleStore(roots=[str(tmp_path)], max_bytes=32 << 20, thumb_dir=str(tmp_path / "thumbs"))


def _spots(n=3, size=48):
    img = np.zeros((size, size))
    for k in range(n):
        img[4 + 12 * k:10 + 12 * k, 5:12 + k] = 1.0
    return img


def _ok(result):
    assert result["isError"] is False, result["content"][0]["text"]
    return result["structuredContent"]


def _links(result):
    return [c for c in result["content"] if c["type"] == "resource_link"]


# -- 23: one answer, one output ------------------------------------------------------------ #
@pytest.mark.parametrize("n", [1, 3])
def test_pipeline_handle_sort_ref_and_value_are_one_output(cat, store, n):
    h = store.put(_spots(n), sort="image", provenance=[])["handle"]
    sc = _ok(call_tool("fullseye_pipeline", {"handle": h, "stages": [{"op": "otsu"}, {"op": "count_obj"}]}, cat, store))
    meta, value = store.get(sc["handle"])
    assert sc["output_ref"] == "stage:2" and sc["outputs"] == [{"ref": "stage:2", "handle": sc["handle"], "sort": meta["sort"]}]
    assert meta["sort"] == sc["out_sort"] == "feature" and value == sc["value"] == n
    assert store.get(sc["last_array_handle"])[0]["sort"] == "region"      # the counted region is still named, as what it is
    looked = _ok(call_tool("fullseye_inspect", {"handle": sc["handle"], "vision": "none"}, cat, store))
    assert looked["sort"] == "feature"


def test_pipeline_that_ends_in_a_picture_keeps_its_handle(cat, store):
    h = store.put(_spots(), sort="image", provenance=[])["handle"]
    sc = _ok(call_tool("fullseye_pipeline", {"handle": h, "stages": [{"op": "gaussian"}, {"op": "otsu"}]}, cat, store))
    assert sc["handle"] == sc["stages"][-1]["handle"] and sc["out_sort"] == "region"
    assert "last_array_handle" not in sc and "value" not in sc


class _ServerThread:
    """Stands in for the server process of the demo: the same messages through pipes, served by a thread of this process."""

    def __init__(self, *_args, **_kwargs):
        import os
        import threading
        down, self.stdin = (os.fdopen(fd, mode) for fd, mode in zip(os.pipe(), ("rb", "wb")))
        self.stdout, up = (os.fdopen(fd, mode) for fd, mode in zip(os.pipe(), ("rb", "wb")))
        self.returncode = None

        def serve():
            self.returncode = server.run_stdio_server(down, up)
            up.close()

        self.thread = threading.Thread(target=serve, daemon=True)
        self.thread.start()

    def wait(self, timeout=None):
        self.thread.join(timeout)
        return self.returncode

    def poll(self):
        return self.returncode

    def kill(self):
        self.stdin.close()


def test_the_demo_looks_at_the_region_that_it_counted(monkeypatch, capsys):
    """The demo inspected the pipeline's ``handle``; that is the count now, and a count has no preview."""
    import subprocess
    monkeypatch.setenv("FULLSEYE_MCP_PROFILE", "full")
    monkeypatch.setenv("FULLSEYE_SHOW", "0")
    monkeypatch.setattr(subprocess, "Popen", _ServerThread)
    code = server.demo()
    out = capsys.readouterr().out
    assert code == 0, out[-1500:]
    looked = out.split("--- fullseye_inspect")[1].split("\n--- ")[0]
    assert "region" in looked and "resource_link:" in looked, looked


# -- 71: the picture that was asked for ---------------------------------------------------- #
@pytest.mark.parametrize("stages, named", [([{"op": "otsu"}], "otsu"), ([{"op": "gaussian"}, {"op": "otsu"}], "otsu"),
                                           ([{"op": "otsu"}, {"op": "count_obj"}], "otsu")])
def test_pipeline_gives_the_forced_preview(cat, store, stages, named):
    h = store.put(_spots(), sort="image", provenance=[])["handle"]
    forced = call_tool("fullseye_pipeline", {"handle": h, "stages": stages, "vision": "thumb"}, cat, store)
    assert {s["verdict"] for s in _ok(forced)["stages"]} <= {"ok", "value"} and _ok(forced)["completed"] == len(stages)
    assert len(_links(forced)) == 1 and named in _links(forced)[0]["description"]
    for vision in ("auto", "none"):
        assert not _links(call_tool("fullseye_pipeline", {"handle": h, "stages": stages, "vision": vision}, cat, store))


def test_forced_preview_shows_the_output_that_was_named(cat, store):
    h = store.put(_spots(), sort="image", provenance=[])["handle"]
    result = call_tool("fullseye_pipeline", {"handle": h, "stages": [{"op": "gaussian"}, {"op": "otsu"}], "outputs": ["stage:1"],
                                             "vision": "thumb"}, cat, store)
    assert _ok(result)["out_sort"] == "image" and "gaussian" in _links(result)[0]["description"]


# -- 43: a dry run refuses what the run refuses --------------------------------------------- #
@pytest.mark.parametrize("stages, reason", [
    ([{"op": "otsu"}, {"op": "count_obj", "inputs": ["stage:17"]}], "unknown_input_ref"),
    ([{"op": "gaussian"}, {"op": "count_obj"}], "sort_mismatch"),
    ([{"op": "gaussian", "params": {"no_such_name": 3}}], "unknown_parameter"),
    ([{"op": "gaussian", "inputs": ["stage:2"]}, {"op": "gaussian", "inputs": ["stage:1"]}], "dependency_cycle"),
])
def test_dry_run_refuses_what_the_run_refuses(cat, store, stages, reason):
    h = store.put(_spots(), sort="image", provenance=[])["handle"]
    dry = call_tool("fullseye_pipeline", {"handle": h, "stages": stages, "dry_run": True}, cat, store)
    assert dry["isError"] is True and dry["structuredContent"]["valid"] is False
    checked = validate_pipeline(stages, "image", cat)
    assert [e["reason"] for e in dry["structuredContent"]["errors"]] == [e["reason"] for e in checked["errors"]]
    assert reason in [e["reason"] for e in checked["errors"]] and reason in dry["content"][0]["text"] + str(dry["structuredContent"])


def test_dry_run_of_a_graph_reports_no_break_that_is_none(cat, store):
    h = store.put(_spots(), sort="image", provenance=[])["handle"]
    stages = [{"op": "otsu"}, {"op": "gaussian", "inputs": ["have:image"]}, {"op": "count_obj", "inputs": ["stage:1"]}]
    args = {"handle": h, "stages": stages, "outputs": ["stage:3"]}
    dry = _ok(call_tool("fullseye_pipeline", dict(args, dry_run=True), cat, store))
    assert dry["valid"] is True and dry["plan"]["type_breaks"] == [] and dry["errors"] == []
    assert _ok(call_tool("fullseye_pipeline", args, cat, store))["failed"] == 0


def test_dry_run_without_a_picture_says_what_it_assumed(cat, store):
    dry = _ok(call_tool("fullseye_pipeline", {"stages": [{"op": "gaussian"}, {"op": "otsu"}], "dry_run": True}, cat, store))
    assert dry["assumed_input"] == "image" and dry["valid"] is True


# -- 68: the order of a graph ----------------------------------------------------------------- #
def test_a_stage_without_inputs_waits_for_the_stage_before_it(cat, store):
    stages = [{"op": "gaussian", "inputs": ["stage:3"]}, {"op": "otsu"}, {"op": "invert", "inputs": ["have:image"]}]
    checked = validate_pipeline(stages, "image", cat)
    assert checked["valid"], checked["errors"]
    assert checked["execution_order"] == [3, 1, 2] and checked["out_sort"] == "image"
    h = store.put(_spots(), sort="image", provenance=[])["handle"]
    ran = _ok(call_tool("fullseye_pipeline", {"handle": h, "stages": stages, "outputs": ["stage:2"]}, cat, store))
    by_hand = fullseye.apply(fullseye.apply(fullseye.apply(_spots(), "invert"), "gaussian"), "otsu")
    np.testing.assert_array_equal(store.get(ran["handle"])[1], by_hand)


def test_the_type_comes_from_the_stage_before_not_from_the_stage_that_ran_before(cat):
    """Stage 3 can run first, and its region is not what stage 2 receives."""
    stages = [{"op": "gaussian"}, {"op": "otsu"}, {"op": "otsu", "inputs": ["have:image"]}, {"op": "count_obj"}]
    checked = validate_pipeline(stages, "image", cat)
    assert checked["valid"], checked["errors"]
    assert {s["stage"]: s["inputs"] for s in checked["stages"]} == {1: ["have:image"], 2: ["stage:1"], 3: ["have:image"], 4: ["stage:3"]}


def test_an_operator_without_inputs_waits_for_nothing(cat):
    stages = [{"op": "gaussian", "inputs": ["have:image"]}, {"op": "grid_coords"}]
    assert "dependency_cycle" not in [e["reason"] for e in validate_pipeline(stages, "image", cat)["errors"]]
    turned = [{"op": "count_obj", "inputs": ["stage:2"]}, {"op": "geodesic_dome"}]
    assert "dependency_cycle" not in [e["reason"] for e in validate_pipeline(turned, "image", cat)["errors"]]


# -- 62, 63: pictures from files ---------------------------------------------------------------- #
@pytest.mark.parametrize("sort", ["seq<image>", "images", "polsweep"])
@pytest.mark.parametrize("shape", [(8, 9, 3), (8, 9, 1), (8,)])
def test_a_stack_of_grey_frames_holds_only_grey_frames(cat, store, tmp_path, sort, shape):
    np.save(tmp_path / "f.npy", np.zeros(shape))
    before = len(store._meta)
    with pytest.raises(ArgError, match=r"one grey picture \(H,W\)"):
        call_tool("fullseye_load_stack", {"paths": ["f.npy", "f.npy"], "sort": sort}, cat, store)
    assert len(store._meta) == before


def test_a_stack_of_colour_files_is_read_grey_or_refused(cat, store, tmp_path):
    import imgio
    rgb = np.zeros((8, 9, 3), np.uint8)
    rgb[..., 0] = np.arange(9) * 20
    imgio.save(str(tmp_path / "c.png"), rgb)
    sc = _ok(call_tool("fullseye_load_stack", {"paths": ["c.png"] * 3, "sort": "seq<image>"}, cat, store))
    assert sc["shape"] == [3, 8, 9]
    with pytest.raises(ArgError, match="leave out color"):
        call_tool("fullseye_load_stack", {"paths": ["c.png"], "sort": "seq<image>", "color": True}, cat, store)


@pytest.mark.parametrize("shape", [(5, 7), (5, 7, 1)])
def test_force_color_of_a_grey_npy_gives_colour(cat, store, tmp_path, shape):
    grey = np.linspace(0, 1, 35).reshape(shape)
    np.save(tmp_path / "g.npy", grey)
    sc = _ok(call_tool("fullseye_load_image", {"path": "g.npy", "force_color": True}, cat, store))
    value = store.get(sc["handle"])[1]
    assert sc["sort"] == "color" and value.shape == (5, 7, 3)
    assert all(np.array_equal(value[..., k], grey.reshape(5, 7)) for k in range(3))
    if len(shape) == 2:
        plain = _ok(call_tool("fullseye_load_image", {"path": "g.npy", "color": True}, cat, store))
        assert plain["sort"] == "image" and "灰色" in plain["note"]          # the same as for a picture file


def test_force_color_refuses_what_has_no_colour(cat, store, tmp_path):
    np.save(tmp_path / "v.npy", np.zeros((4, 5, 6)))
    np.save(tmp_path / "rgb.npy", np.ones((4, 5, 3)))
    with pytest.raises((ArgError, ValueError), match="without force_color"):
        call_tool("fullseye_load_image", {"path": "v.npy", "force_color": True}, cat, store)
    assert _ok(call_tool("fullseye_load_image", {"path": "v.npy"}, cat, store))["shape"] == [4, 5, 6]
    assert _ok(call_tool("fullseye_load_image", {"path": "rgb.npy", "force_color": True}, cat, store))["sort"] == "color"


# -- 64: shapes across the worker boundary ------------------------------------------------------- #
@pytest.mark.parametrize("value", [np.array(-3.5), np.array(7, np.uint8), np.array([-3.5]), np.zeros((0, 3)), np.array(1 + 2j),
                                   np.asfortranarray(np.arange(12.0).reshape(3, 4)), np.arange(12.0)[::-2],
                                   np.asfortranarray(np.arange(90000.0).reshape(300, 300))])
def test_an_array_keeps_shape_type_and_numbers_in_the_worker(tmp_path, value):
    back = decode_tree(encode_tree({"x": [value]}, str(tmp_path)), str(tmp_path))["x"][0]
    assert back.shape == value.shape and back.dtype == value.dtype
    np.testing.assert_array_equal(back, value)


def test_a_number_and_a_list_of_one_number_get_two_handles(store):
    one = store.put({"x": np.array(3.0)}, sort="table", provenance=[])
    other = store.put({"x": np.array([3.0])}, sort="table", provenance=[])
    assert one["handle"] != other["handle"]
    assert store.get(other["handle"])[1]["x"].shape == (1,) and store.get(one["handle"])[1]["x"].shape == ()


# -- 69: the examples can be run ------------------------------------------------------------------ #
def test_every_function_that_the_search_proposes_runs_as_written(tmp_path, monkeypatch):
    from PIL import Image

    from fullseye.taskwords import FUNCTIONS
    monkeypatch.chdir(tmp_path)
    (tmp_path / "folder").mkdir()
    Image.fromarray((_spots() * 255).astype(np.uint8)).save(tmp_path / "folder" / "a.png")
    names = {"fullseye": fullseye, "img": _spots(), "golden": _spots(), "dist": np.zeros(5),
             "K": np.array([[60.0, 0, 24], [0, 60.0, 24], [0, 0, 1]])}
    got = {}
    for name, row in FUNCTIONS.items():
        code = row[4]
        if name == "inspect_batch":                              # the report needs an optional package
            tree = ast.parse(code, mode="eval")
            tree.body.keywords = [k for k in tree.body.keywords if k.arg != "report_path"]
            code = ast.unparse(tree)
        got[name] = eval(code, dict(names))                       # noqa: S307 - the examples of this package
    assert got["inspect_batch"]["rows"][0]["measurements"] == {"count": 3}
    assert got["judge"].status == "ok"


# -- windows as a source: 24, 65, 11 ---------------------------------------------------------------- #
@pytest.fixture
def windows(monkeypatch):
    import fullseye_view as view
    shown = {}

    def request(header, **options):
        assert header["do"] == "data" and not options.get("start")
        arrays, kind, sort = shown[header["window"]][:3]
        return {"arrays": [[a.dtype.str, list(a.shape)] for a in arrays], "bytes": sum(a.nbytes for a in arrays), "kind": kind,
                "sort": sort, "bool": False, "window": "W1", "name": header["window"], "file": None, "stamp": None, "labels": False,
                "source": shown[header["window"]][3] if len(shown[header["window"]]) > 3 else None,
                "body": b"".join(a.tobytes() for a in arrays)}

    monkeypatch.setattr(view, "request", request)
    monkeypatch.setattr(view, "why_not", lambda: "")
    monkeypatch.setattr(view, "_owner", lambda: {})
    monkeypatch.setattr(server, "_myself", lambda: {})
    return shown


RGB = np.stack([np.full((6, 8), 0.1), np.linspace(0, 1, 48).reshape(6, 8), np.full((6, 8), 0.9)], axis=2)


@pytest.mark.parametrize("op", ["intensity", "gaussian", "invert"])
def test_split_channels_of_a_window_are_those_of_the_handle(cat, store, windows, op):
    windows["rgb"] = ([RGB], "picture", None)
    handle = store.put(RGB.copy(), sort="color", provenance=[])["handle"]
    args = {"op": op, "channel_mode": "split", "vision": "none"}
    results = [call_tool("fullseye_apply", dict(args, handle=h), cat, store) for h in (handle, "window:rgb")]
    direct, window = map(_ok, results)
    assert "input_note" not in window
    if op == "intensity":
        assert window["value"] == direct["value"] == pytest.approx(RGB.mean(axis=(0, 1)).tolist(), rel=2.3e-10)
    else:
        assert window["out_sort"] == direct["out_sort"] == "color"
        np.testing.assert_array_equal(store.get(window["handle"])[1], store.get(direct["handle"])[1])


def test_split_takes_the_colours_when_the_result_behind_the_window_is_grey(cat, store, windows):
    grey = store.put(RGB.mean(axis=2), sort="image", provenance=[])["handle"]
    windows["rgb"] = ([RGB], "picture", None, grey)
    sc = _ok(call_tool("fullseye_apply", {"handle": "window:rgb", "op": "intensity", "channel_mode": "split"}, cat, store))
    assert len(sc["value"]) == 3


def test_without_split_the_grey_version_is_used_and_said(cat, store, windows):
    windows["rgb"] = ([RGB], "picture", None)
    sc = _ok(call_tool("fullseye_apply", {"handle": "window:rgb", "op": "intensity"}, cat, store))
    assert isinstance(sc["value"], float) and "grey" in sc["input_note"]
    loaded = _ok(call_tool("fullseye_load_image", {"path": "window:rgb"}, cat, store))
    assert loaded["sort"] == "image" and "grey" in loaded["note"]
    assert _ok(call_tool("fullseye_load_image", {"path": "window:rgb", "color": True}, cat, store))["shape"] == [6, 8, 3]


def test_split_of_a_grey_window_stays_one_channel(cat, store, windows):
    windows["g"] = ([RGB[:, :, 1].copy()], "picture", None)
    sc = _ok(call_tool("fullseye_apply", {"handle": "window:g", "op": "intensity", "channel_mode": "split"}, cat, store))
    assert np.size(sc["value"]) == 1


V = np.array([[0, 0, 0], [2, 0, 0], [0, 3, 0], [0, 0, 4]], np.float64)
F = np.array([[0, 1, 2], [0, 1, 3]], np.int64)
C = np.array([[255, 0, 0], [0, 255, 0], [0, 0, 255], [9, 8, 7]], np.uint8)


@pytest.mark.parametrize("arrays, sort", [([V, F], "mesh"), ([V, F, C], "mesh"), ([V, C], "points"), ([V], "points"),
                                          ([V, np.arange(4.0)], "points")])
def test_a_3d_window_is_a_source(cat, store, windows, arrays, sort):
    windows["body"] = (arrays, "3-D", sort)
    result = call_tool("fullseye_inspect", {"handle": "window:body", "vision": "none"}, cat, store)
    sc = _ok(result)
    assert sc["sort"] == sort
    value = store.get(sc["handle"])[1]
    np.testing.assert_array_equal(value[0] if sort == "mesh" else value, V)
    extra = arrays[2 if sort == "mesh" else 1:]
    assert bool(extra) == ("coordinates only" in sc.get("input_note", ""))
    if extra:
        named = json.loads(sc["input_note"].split("options=")[1].rstrip(")."))
        (key, handle), = named.items()
        assert key == ("values" if extra[0].ndim == 1 else "colors")
        np.testing.assert_array_equal(store.get(handle)[1], extra[0])


@pytest.mark.parametrize("arrays, sort", [([V, F], "mesh"), ([V], "points"), ([V, C], "points")])
def test_an_operator_on_pictures_refuses_a_3d_window(cat, store, windows, arrays, sort):
    windows["body"] = (arrays, "3-D", sort)
    with pytest.raises(ArgError, match=sort):
        call_tool("fullseye_apply", {"handle": "window:body", "op": "gaussian"}, cat, store)
    with pytest.raises(ArgError, match="shows no picture"):
        call_tool("fullseye_load_image", {"path": "window:body"}, cat, store)


def test_a_table_window_is_no_picture_for_an_operator(cat, store, windows):
    windows["t"] = ([np.arange(12.0).reshape(3, 4)], "table", None)
    with pytest.raises(ArgError, match="matrix"):
        call_tool("fullseye_apply", {"handle": "window:t", "op": "gaussian"}, cat, store)


def _written(tmp_path, colours):
    rows = ["%g %g %g" % tuple(p) + (" %d %d %d" % tuple(c) if colours else "") for p, c in zip(V, C)]
    path = tmp_path / ("c.xyz" if colours else "p.xyz")
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path.name


def test_a_coloured_cloud_keeps_its_colours_beside_the_handle(cat, store, tmp_path, monkeypatch):
    import fullseye_view as view
    monkeypatch.setattr(server, "_myself", lambda: {})
    sc = _ok(call_tool("fullseye_show", {"path": _written(tmp_path, True)}, cat, store))
    meta, points = store.get(sc["handle"])
    assert meta["sort"] == "points"
    np.testing.assert_array_equal(points, V)                       # what the operators on points take
    np.testing.assert_array_equal(store.get(sc["attributes"]["colors"])[1], C)
    assert sc["attributes"]["colors"] in sc["note"]
    seen = {}
    real = view.show

    def spy(value, **words):
        seen.update(words, value=value)
        return real(value, **words)

    monkeypatch.setattr(view, "show", spy)                         # the call in the note shows points and colours together
    call_tool("fullseye_show", {"handle": sc["handle"], "options": sc["attributes"]}, cat, store)
    np.testing.assert_array_equal(seen["colors"], C)
    np.testing.assert_array_equal(seen["value"], V)


def test_a_cloud_without_colours_says_nothing(cat, store, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "_myself", lambda: {})
    sc = _ok(call_tool("fullseye_show", {"path": _written(tmp_path, False)}, cat, store))
    assert "attributes" not in sc and "note" not in sc
