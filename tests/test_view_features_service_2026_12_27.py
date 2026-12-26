"""The feature window through the real service, the command line and the MCP server."""
import json

import numpy as np
import pytest
from _view_desk import ai, desk  # noqa: F401
from PIL import Image

import fullseye_view as view
import fullseye_view_kinds as kinds

pytestmark = pytest.mark.usefixtures("desk")


def two():
    m = np.zeros((90, 120), np.int32)
    m[10:30, 10:40], m[50:60, 50:60] = 1, 2
    return m


def test_show_do_and_look(desk):
    answer = view.show(two(), window="t", where="area > 200")    # an option that only this kind has says which kind it is
    assert answer and "2 regions; 1 of 2 meet area > 200" in str(answer)
    assert "selected: 1" in view.windows("do", "t", what="select 1")["done"]
    listed = str(view.windows("list", "t"))
    assert ".kind=features" in listed
    assert (view.windows("t") == two()).all()
    assert (desk.look("t")[0] == (224, 64, 251)).all(2).sum() > 100      # the outline of the selected region
    assert "circularity" in view.windows("do", "t", what="help")["answer"]["commands"]


def test_wrong_words_leave_the_window():
    view.show(two(), window="t", kind="features")
    view.show((two() * 100).astype(np.uint8), window="p")
    for name, what, why in (("t", "where aera > 2", "did you mean area"), ("p", "select 1", "is no command here")):
        with pytest.raises(ValueError, match=why):
            view.windows("do", name, what=what)
    with pytest.raises(ValueError):
        view.show(two(), kind="features", where="area >")
    assert len(view.windows("list")["windows"]) >= 2


def test_command_line(tmp_path, capsys):
    file = tmp_path / "labels.png"
    Image.fromarray(np.uint8(two() == 1) * 255).save(file)
    assert view.cli(["show", str(file), "--kind", "features", "--set", "scale=0.1", "--set", "unit=mm", "--set", "where=area > 1", "--window", "c"]) == 0
    assert view.cli(["windows", "do", "c", "sort", "area", "desc", "--json"]) == 0
    out = capsys.readouterr().out
    assert "6.000 mm" in out and '"done"' in out
    assert view.cli(["windows", "save", "c", str(tmp_path / "c.csv")]) == 0 and "6" in (tmp_path / "c.csv").read_text("utf-8-sig")
    assert view.cli(["show", str(file), "--window", "plain"]) == 0
    assert view.windows("list", "plain")["windows"][0]["kind"] == "picture"


def test_shared_options_do_not_choose_this_kind():
    assert kinds.pack(two().astype(np.uint8), unit="mm")["kind"] == "picture"      # the unit of its colour bar


def test_ai_names_the_kind(ai):
    Image.fromarray(np.uint8(two() > 0) * 255).save(ai.root / "m.png")
    result, text = ai.call("fullseye_show", path="m.png", kind="features", options={"where": "area > 200"}, window="ai")
    assert not result.get("isError") and "1 of 2 meet" in text, text
    result, text = ai.call("fullseye_windows", action="do", window="ai", what="limits area 0..200")
    assert not result.get("isError") and json.dumps(result["structuredContent"]), text


def test_mcp_shows_the_regions_with_these_numbers(ai):
    Image.fromarray(two().astype(np.uint8)).save(ai.root / "l.png")
    for i, words in enumerate(({"labels": [2]}, {"options": {"labels": "2"}})):      # beside the options, too
        result, text = ai.call("fullseye_show", path="l.png", window="n%d" % i, **words)
        assert not result.get("isError") and "2 regions" in text, text
        result, text = ai.call("fullseye_windows", action="do", window="n%d" % i, what="only selected")
        assert not result.get("isError") and "selected: 2" in text, text
    result, text = ai.call("fullseye_load_image", path="l.png")
    handle = result["structuredContent"]["handle"]
    with pytest.raises(Exception, match="label image"):          # a grey picture has no numbers; the two do not collide
        ai.call("fullseye_show", handle=handle, labels=[9])
