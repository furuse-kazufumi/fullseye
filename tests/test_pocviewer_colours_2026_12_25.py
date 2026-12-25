# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""pocviewer の boxes / series の色は、ページの style に入る前に形を確かめる。

The colours of boxes and series reach a style attribute, so any other CSS (``url(...)``) could make the page contact a
computer named in the spec. Only hex colours, colour names and rgb() / hsl() pass.
"""
from __future__ import annotations

import numpy as np
import pytest

import pocviewer as pv

GOOD = ["#4fc3f7", "#fff", "#4fc3f780", "red", "rebeccapurple", "rgb(1, 2, 3)", "rgba(1,2,3,0.5)", "hsl(120 50% 40%)"]
BAD = ["red;background:url(//host.invalid/a)", "url(//host.invalid/a)", "red;", "#12", "#4fc3f7\n", "", "var(--x)",
       "rgb(1,2,3);x:url(a)", "\\75rl(a)", None, 7]


@pytest.mark.parametrize("color", GOOD)
def test_ordinary_colours_pass_unchanged(color):
    assert pv._csscolor(color, "x") == color


@pytest.mark.parametrize("color", BAD)
def test_other_css_is_refused(color):
    with pytest.raises(ValueError, match="x: 色は"):
        pv._csscolor(color, "x")


def _spec(**colours):
    box = {"label": pv.viewer_text("箱", "Box"), "xy": [[0, 0], [1, 1]], "size": [1, 1], "flag": [0, 1]}
    series = {"label": pv.viewer_text("値", "Value"), "values": [0.0, 1.0]}
    box.update({k: v for k, v in colours.items() if k != "series"})
    if "series" in colours:
        series["color"] = colours["series"]
    tab = pv.viewer_frames_tab("a", pv.viewer_text("絵", "Picture"), "passed", pv.viewer_text("説明", "Text"),
                               np.zeros((2, 8, 8), np.uint8), boxes=[box], series=[series])
    return {"id": "colours", "title": pv.viewer_text("題", "Title"),
            "subtitle": pv.viewer_text("副題", "Subtitle"), "hint": pv.viewer_text("手がかり", "Hint"), "tabs": [tab]}


@pytest.mark.parametrize("field, name", [("color", "boxes.color"), ("flag_color", "boxes.flag_color"),
                                         ("series", "series.color")])
def test_the_page_refuses_css_in_every_colour_field(tmp_path, field, name):
    with pytest.raises(ValueError, match=name.replace(".", r"\.")):
        pv.write_viewer(_spec(**{field: "red;background:url(//host.invalid/a)"}), str(tmp_path / "bad.html"))
    pv.write_viewer(_spec(**{field: "rebeccapurple"}), str(tmp_path / "good.html"))
    assert "rebeccapurple" in (tmp_path / "good.html").read_text(encoding="utf-8")
