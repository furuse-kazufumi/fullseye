# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A drawing keeps what others have written into it, its picture has room for all that is drawn, and a click finds what is seen."""
from __future__ import annotations

import csv
import json
import math
from xml.etree import ElementTree

import numpy as np
import pytest

import fullseye_diagram_format as fmt
from fullseye_diagram_format import Axis, Drawing, DrawingError, Line, Shape, Signal, Step, Text
from fullseye_diagram_model import DiagramModel, pack, unpack


def test_fields_of_your_own_stay_in_every_part_through_window_and_file(tmp_path):
    raw = {"format": "fullseye-diagram", "version": 1, "kind": "timing", "x-run-id": "fixture-7", "x-more": {"a": [1, None, {"b": "日本"}]},
           "elements": [{"type": "line", "id": "a", "points": [[0, 0], [9, 0]], "x-probe": {"channel": 1}},
                        {"type": "shape", "id": "b", "w": 5, "h": 5, "x-0": False}, {"type": "text", "id": "c", "text": "t", "x-t": 0}],
           "steps": [{"ids": ["a"], "x-s": 1.5}], "axis": {"t0": 0, "t1": 4, "x0": 0, "x1": 9, "y0": 0, "y1": 5, "x-clock": "GPS"},
           "signals": [{"id": "a", "name": "CLK", "times": [0], "levels": [1], "x-pin": 12}]}
    source, saved = tmp_path / "a.json", tmp_path / "b.json"
    source.write_text(json.dumps(raw), encoding="utf-8")
    drawing = unpack(pack(source))
    assert drawing.extra == {"x-run-id": "fixture-7", "x-more": raw["x-more"]} and drawing.elements[0].extra == {"x-probe": {"channel": 1}}
    DiagramModel(drawing).save(saved)
    assert json.loads(saved.read_text(encoding="utf-8")) == raw
    assert Drawing.from_json(saved.read_bytes()) == drawing
    drawing.elements[0].extra["x-probe"] = {"channel": 2}
    assert Drawing.from_json(drawing.to_json()).elements[0].extra == {"x-probe": {"channel": 2}}
    source.write_text(json.dumps({**raw, "x-gain": math.nan}), encoding="utf-8")     # Python writes NaN so; it could be opened before
    assert math.isnan(unpack(pack(source)).extra["x-gain"])


def test_what_is_no_field_of_your_own_is_still_refused():
    for wrong in ({"gain": 1}, {"X-gain": 1}):
        with pytest.raises(DrawingError, match="unknown field"):
            Drawing.from_dict({"format": "fullseye-diagram", "version": 1, **wrong})
        with pytest.raises(DrawingError, match="begin with x-"):
            Drawing(elements=[Shape("a", extra=wrong)]).to_json()
    with pytest.raises(DrawingError, match="cannot be written as JSON"):
        Drawing(extra={"x-a": np.zeros(3)}).to_json()


def reach(e):
    """Lowest and highest x and y of a cubic curve through the points, by many samples of the curve itself."""
    points = np.array(e.points, float)
    padded, out = np.concatenate([points[:1], points, points[-1:]]), []
    t = np.linspace(0, 1, 4001)[:, None]
    for p0, p1, p2, p3 in zip(padded, padded[1:], padded[2:], padded[3:]):
        out.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t ** 2 + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
    out = np.concatenate(out)
    return out, out.min(0), out.max(0)


@pytest.mark.parametrize("points", [[[0, 0], [1000, 1000], [2000, 1000], [3000, 0]], [[0, 0], [0, 1000], [10, 0], [900, -700], [905, 40]],
                                    *np.random.default_rng(1).uniform(-900, 900, (5, 6, 2)).tolist()])
def test_a_smooth_line_lies_wholly_in_its_box_and_can_be_clicked(points):
    e = Line("hill", points, curve="smooth")
    model = DiagramModel(Drawing(elements=[e, Shape("far", 5000, 5000, 1, 1)]))
    curve, low, high = reach(e)
    x, y, w, h = model.boxes[0]
    np.testing.assert_allclose([x, y, x + w, y + h], [*low, *high], atol=0.01)
    for u, v in curve[::1501]:
        assert model.hit(u, v, 2) == "hill"


def test_svg_and_png_have_room_for_curves_and_thick_lines():
    hill = Line("hill", [[0, 0], [1000, 1000], [2000, 1000], [3000, 0]], curve="smooth")
    x, y, w, h = map(float, ElementTree.fromstring(Drawing(elements=[hill]).to_svg()).get("viewBox").split())
    assert y + h == pytest.approx(1125 + 24)
    for e in (Line("wire", [[0, 0], [300, 0]], width=200), Line("arrow", [[0, 0], [300, 0]], width=60, head="arrow", tail="cross"),
              Shape("box", 0, 0, 300, 100, width=150), hill):
        model = DiagramModel(Drawing(elements=[e]))
        assert model.bounds == pytest.approx(fmt.bounds(model.drawing))
        image = np.asarray(model.picture(0.5 if e is not hill else 0.2).convert("RGB")).astype(int)
        ground = np.array([255, 255, 255])
        assert (image != ground).any()
        for side in (image[0], image[-1], image[:, 0], image[:, -1]):
            assert (side == ground).all()
    plain = Drawing(elements=[Line("a", [[0, 0], [10, 5]]), Text("t", 0, 0, "x", back=True)])
    assert fmt.bounds(Drawing(elements=plain.elements[:1])) == (-24, -24, 58, 53)      # an ordinary drawing is as large as before


def test_a_click_on_the_ink_of_a_line_finds_it():
    model = DiagramModel(Drawing(elements=[Line("wire", [[0, 0], [100, 0]], width=20), Line("arrow", [[0, 200], [100, 200]], width=6, head="arrow"),
                                           Shape("box", 0, 300, 100, 50, width=20), Shape("bare", 0, 500, 100, 50, width=20, stroke="none")]))
    assert model.hit(50, 8) == model.hit(50, -9.9) == "wire" and model.hit(50, 10.5) is None and model.hit(50, 14, 5) == "wire"
    assert model.hit(98, 200) == model.hit(84, 205) == "arrow" and model.hit(98, 205) is None      # head: 19 long, 8 to each side
    assert model.hit(50, 291) == model.hit(50, 359) == "box" and model.hit(50, 289) is None
    assert model.hit(50, 501) == "bare" and model.hit(50, 495) is None


def clocks(ids=("left", "right"), names=("CLK", "CLK")):
    lines = [Line(i, [[10, 5 + 10 * n], [210, 5 + 10 * n]]) for n, i in enumerate(dict.fromkeys(ids))]
    return DiagramModel(Drawing(kind="timing", elements=lines, axis=Axis(0, 4, 10, 210, 0, 20, "ms"), signals=[
        Signal(ids[0], names[0], [0, 1, 3], [0, 1, 0]), Signal(ids[1], names[1], [0, 2], [1, 0])]))


def test_two_signals_of_one_name_are_told_apart(tmp_path):
    model = clocks()
    facts = model.command("cursor 0 3")
    assert facts["cursor A"] == {"time": 0, "levels": {"left": 0, "right": 1}, "names": {"left": "CLK", "right": "CLK"}}
    assert facts["cursor B"]["levels"] == {"left": 0, "right": 0}
    assert "CLK (left)=0, CLK (right)=1" in model.sentence()
    model.save(tmp_path / "a.csv")
    with open(tmp_path / "a.csv", encoding="utf-8-sig", newline="") as file:
        assert next(csv.reader(file)) == ["time (ms)", "CLK (left)", "CLK (right)"]
    model = clocks(names=("CLK", ""))
    assert model.signal_names() == ["CLK", "right"] and "CLK=0, right=1" in (model.command("cursor 0")["done"])
    model = clocks(ids=("one", "one"))                           # one element may draw both
    assert list(model.command("cursor 0")["cursor A"]["levels"].values()) == [0, 1] and len(set(model.signal_names())) == 2
