# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""REV136B: a window of the real window service (off screen) as the source of an MCP call."""
import numpy as np
import pytest

import fullseye_view as view
from _view_desk import desk  # noqa: F401
from fullseye.mcp import Catalog, server
from fullseye.mcp.handles import HandleStore
from fullseye.mcp.server import ArgError, call_tool


@pytest.fixture(scope="module", autouse=True)
def served(desk):  # noqa: F811
    yield
    view.bye(server._myself())                                   # as at the end of the server: its windows close

V = np.array([[0, 0, 0], [2, 0, 0], [0, 3, 0], [0, 0, 4]], np.float64)
F = np.array([[0, 1, 2], [0, 1, 3]], np.int64)
C = np.array([[255, 0, 0], [0, 255, 0], [0, 0, 255], [9, 8, 7]], np.uint8)


def _ask(store, tool, **args):
    result = call_tool("fullseye_" + tool, args, Catalog.load(), store)
    assert result["isError"] is False, result["content"][0]["text"]
    return result["structuredContent"]


def test_mesh_points_and_colours_come_back_from_a_window(tmp_path):
    store = HandleStore(roots=[str(tmp_path)])
    assert view.show((V, F), window="body", kind="mesh")
    got = _ask(store, "inspect", handle="window:body", vision="none")
    vertices, faces = store.get(got["handle"])[1]
    assert got["sort"] == "mesh" and np.array_equal(faces, F) and np.allclose(vertices, V, rtol=0, atol=1e-6)
    with pytest.raises(ArgError, match="mesh"):
        call_tool("fullseye_apply", {"handle": "window:body", "op": "gaussian"}, Catalog.load(), store)

    assert view.show((V, C), window="cloud", kind="points")
    got = _ask(store, "inspect", handle="window:cloud", vision="none")
    assert got["sort"] == "points" and np.allclose(store.get(got["handle"])[1], V, rtol=0, atol=1e-6)
    colours = got["input_note"].split('{"colors": "')[1].split('"')[0]
    np.testing.assert_array_equal(store.get(colours)[1], C)


def test_split_of_a_colour_window_is_split_of_the_picture(tmp_path):
    store = HandleStore(roots=[str(tmp_path)])
    rgb = np.random.default_rng(5).integers(0, 256, (9, 14, 3)).astype(np.uint8)
    assert view.show(rgb, window="rgb")
    got = _ask(store, "apply", handle="window:rgb", op="intensity", channel_mode="split", vision="none")
    assert got["value"] == pytest.approx((rgb / 255.0).mean(axis=(0, 1)).tolist(), rel=2.3e-10)
