"""The lens window through the real service, the command line and the MCP server."""
import time

import numpy as np
import pytest
from _view_desk import ai, desk  # noqa: F401

import fullseye_view as view
from fullseye_view_lens_model import LensModel
from clockkit import limit

pytestmark = pytest.mark.usefixtures("desk")


def test_show_change_look(desk, tmp_path):
    path = tmp_path / "triplet.zmx"
    LensModel().save(path)
    answer = view.show(str(path), window="lens", place=(0, 0, 780, 700))
    assert answer["shown"] is True
    done = view.windows("do", "lens", what="set S1 radius 23; select S3")
    assert "S1 radius 22.0136 -> 23" in done["done"]
    facts = view.windows("list", "lens")["windows"][0]
    assert facts["kind"] == "lens" and facts["marked"]["surface"] == "S3" and "changed" in facts["note"]
    assert len(np.unique(desk.look("lens")[0].reshape(-1, 3), axis=0)) > 100
    view.windows("save", "lens", path=str(tmp_path / "out.svg"))
    assert (tmp_path / "out.svg").stat().st_size > 10000
    with pytest.raises(ValueError, match="S1 to S6"):
        view.windows("do", "lens", what="set S9 radius 1")
    with pytest.raises(ValueError, match="original"):
        view.windows("save", "lens", path=str(path))


def test_pictures_still_work_beside_it():
    assert view.show(np.zeros((40, 60), np.uint8), window="picture")["shown"] is True
    with pytest.raises(ValueError, match="is no command here"):
        view.windows("do", "picture", what="undo")
    assert view.show(np.zeros((40, 60), np.uint8), window="lens")["shown"] is True       # another kind in the same window


def test_opens_quickly():
    view.show(LensModel(), window="warm")
    start = time.perf_counter()
    assert view.show(LensModel(), window="fresh")["shown"] is True
    assert time.perf_counter() - start < limit(1.0)


def test_ai_changes_the_lens_but_writes_only_where_it_may(ai):
    LensModel().save(ai.root / "triplet.zmx")
    result, text = ai.call("fullseye_show", path="triplet.zmx")
    assert not result.get("isError") and result["structuredContent"]["window"], text
    result, text = ai.call("fullseye_windows", action="do", window="lens", what="set S1 radius 23")
    assert "22.0136 -> 23" in text
    with pytest.raises(ai.server.ArgError, match="action save"):
        ai.call("fullseye_windows", action="do", window="lens", what="save %s" % (ai.root.parent / "x.zmx"))
    assert not (ai.root.parent / "x.zmx").exists()
