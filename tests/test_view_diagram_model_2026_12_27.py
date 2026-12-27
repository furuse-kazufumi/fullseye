"""The format and the model: no Qt here."""
import copy
import csv
import json
import math
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

import numpy as np
import pytest

import _demo_diagram as demo
import fullseye_diagram_format as fmt
import fullseye_diagram_model as dm
from fullseye_diagram_format import Axis, Drawing, DrawingError, Line, Shape, Signal, Step, Text
from clockkit import limit

ALL = {"flow": lambda: demo.flow(demo.FLOW, "a <b> & \"c\""), "sequence": lambda: demo.sequence(demo.TALK), "state": demo.states, "timing": demo.spi, "block": demo.blocks}


def model(kind="flow"):
    return dm.DiagramModel(ALL[kind]())


# -- format ------------------------------------------------------------------------------ #
def test_no_qt_is_loaded():
    code = "import sys; sys.path.append('tests'); import fullseye_diagram_model, _demo_diagram as d; m = fullseye_diagram_model.DiagramModel(d.spi()); m.svg(); m.picture(1); print('PySide6' in sys.modules)"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=os.path.dirname(dm.__file__))
    assert done.stdout.strip() == "False", done.stderr


@pytest.mark.parametrize("kind", ALL)
def test_json_there_and_back(kind):
    d = ALL[kind]()
    assert Drawing.from_json(d.to_json()) == d == Drawing.from_json(d.to_json(indent=2).encode("utf-8"))


@pytest.mark.parametrize("kind", ALL)
@pytest.mark.parametrize("theme", ["dark", "light"])
def test_svg_is_xml_with_every_identifier(kind, theme):
    d = ALL[kind]()
    root = ET.fromstring(d.to_svg(theme))
    assert [g.get("data-id") for g in root.iter("{http://www.w3.org/2000/svg}g")] == [e.id for e in d.elements]


def broken(change):
    d = json.loads(demo.spi().to_json())
    change(d)
    return d


@pytest.mark.parametrize("change, words", [
    (lambda d: d.update(format="x"), "format"),
    (lambda d: d.update(version=2), "version 1"),
    (lambda d: d.update(kind="pie"), "flow, sequence"),
    (lambda d: d.update(colour="red"), "unknown field"),
    (lambda d: d["elements"][0].update(type="circle"), "shape, line or text"),
    (lambda d: d["elements"][0].pop("id"), "\"id\" is missing"),
    (lambda d: d["elements"][1].update(id=d["elements"][0]["id"]), "used twice"),
    (lambda d: d["elements"][0].update(points=[[0, 0]]), "at least 2 points"),
    (lambda d: d["elements"][0].update(points=[[0, 0], [1]]), "a point is [x, y]"),
    (lambda d: d["elements"][0].update(points=[[0, 0], [1, math.nan]]), "must be a number"),
    (lambda d: d["elements"][0].update(points=[[0, 0], [1, 1e300]]), "from -1e+07 to 1e+07"),
    (lambda d: d["elements"][0].update(width="thick"), "got \"thick\""),
    (lambda d: d["elements"][0].update(stroke="red"), "#rrggbb"),
    (lambda d: d["elements"][0].update(source="nobody"), "\"nobody\", which is no element"),
    (lambda d: d["elements"][0].update(of=d["elements"][0]["id"]), "leads back"),
    (lambda d: d["elements"][1].update(text=None), "text of at most"),
    (lambda d: d["axis"].update(t1=-1), "t1 must be larger"),
    (lambda d: d.pop("axis"), "need an axis"),
    (lambda d: d["signals"][0]["times"].reverse(), "must not go back"),
    (lambda d: d["signals"][0]["levels"].pop(), "as many levels as times"),
    (lambda d: d.update(elements={}), "must be a list"),
    (lambda d: d.update(steps=[{"ids": ["ghost"]}]), "ghost"),
])
def test_wrong_input_says_what_was_expected(change, words):
    with pytest.raises(DrawingError) as error:
        Drawing.from_dict(broken(change))
    assert words in str(error.value) and "\n" not in str(error.value)


@pytest.mark.parametrize("text", ["", "{", "[]", "null", "[" * 100000, b"\xff\xfe\x00", '{"format": "fullseye-diagram", "version": 1, "elements": [1]}'])
def test_broken_json_is_one_error(text):
    with pytest.raises(DrawingError):
        Drawing.from_json(text)


def test_own_fields_begin_with_x():
    d = broken(lambda d: d["elements"][0].update({"x-origin": "line 3"}))
    assert len(Drawing.from_dict(d).elements) == len(d["elements"])


def test_too_many_elements():
    with pytest.raises(DrawingError, match="too many"):
        Drawing(elements=[Text("t")] * (fmt.MAX_ELEMENTS + 1)).to_json()


def test_control_characters_do_not_break_svg():
    d = Drawing(elements=[Text("a\x01<", 0, 0, "x\x00\x0b\ud800 & <b>")])
    ET.fromstring(d.to_svg())


def test_long_text_gets_smaller_to_fit():
    e = Text("t", 0, 0, "a very long label for a small box", 14, width=60)
    assert fmt.text_box(e)[2] == pytest.approx(60) and fmt.text_fit(e) < 14


@pytest.mark.parametrize("form", fmt.FORMS)
def test_every_form_stays_in_its_box(form):
    e = Shape("s", 10, 20, 90, 50, form, points=[[10, 20], [100, 30], [40, 70]] if form == "polygon" else [])
    Drawing(elements=[e]).to_json()
    xy = np.array([p for _s, c in fmt.shape_paths(e) for line in fmt.flat(c) for p in line])
    assert (xy.min(0) >= (10 - 1e-6, 20 - 1e-6)).all() and (xy.max(0) <= (100 + 1e-6, 70 + 1e-6)).all()


@pytest.mark.parametrize("end", fmt.ENDS)
@pytest.mark.parametrize("points", [[[0, 0], [0, 0]], [[0, 0], [2, 0]], [[0, 0], [50, 0], [50, 0], [50, 40]]])
def test_ends_of_lines_with_little_room(end, points):
    paths = fmt.line_paths(Line("l", points, head=end, tail=end))
    numbers = [v for _s, c in paths for step in c for v in step[1:]]
    assert len(numbers) >= 4
    assert all(math.isfinite(v) for v in numbers)


# -- pack -------------------------------------------------------------------------------- #
def test_pack_takes_drawing_dict_json_file_and_bytes(tmp_path):
    d = demo.states()
    file = tmp_path / "図 1.json"
    file.write_text(d.to_json(indent=1), "utf-8")
    items = [dm.pack(v) for v in (d, d.to_dict(), d.to_json(), str(file), file)]
    items.append(dm.pack(items[0]["arrays"][0]))
    assert all(dm.unpack(i) == d for i in items) and items[3]["meta"]["path"] == str(file)


@pytest.mark.parametrize("value", [None, 3, "out.png", "{}", {"a": 1}, np.zeros((4, 4), np.uint8), np.zeros(9, np.uint8), b"abc", [1, 2]])
def test_pack_leaves_other_things_to_other_kinds(value):
    assert dm.pack(value) is None


def test_pack_says_why_a_json_file_is_no_drawing(tmp_path):
    (tmp_path / "a.json").write_text("{}")
    with pytest.raises(ValueError, match="holds no drawing"):
        dm.pack(str(tmp_path / "a.json"), kind="diagram")
    with pytest.raises(FileNotFoundError):
        dm.pack(str(tmp_path / "b.json"))


def test_follow_shows_again_when_the_text_changes(tmp_path):
    file, seen = tmp_path / "a.txt", []
    file.write_text("a --> b")

    def show(d):
        seen.append(len(d.elements))
        if len(seen) == 1:
            file.write_text("a --> b\nb --> c")
        elif len(seen) == 2:
            file.write_text("a --> b --> --> [")
    count, error = dm.follow(str(file), demo.flow, show, seconds=0.5, pause=0.02)
    assert seen == [5, 8] and count == 2 and error


# -- marks --------------------------------------------------------------------------------- #
def test_hit_names_the_owner_of_a_word():
    m = model()
    x, y, w, h = m.boxes[m.index["kind.text"]]
    assert m.hit(x + w / 2, y + h / 2) == "kind"
    x, y, w, _h = m.boxes[m.index["kind"]]
    assert m.hit(x + 1, y + 1) is None                           # the corner of the box around a diamond is not the diamond


def test_hit_line_and_group():
    m = model("block")
    assert m.hit(515, 293) == "pc" and m.hit(515, 60) == "find"
    e = m.elements[m.index["encoder-trigger"]]
    (ax, ay), (bx, _by) = e.points
    assert m.hit(ax + 8, ay + 4, 5) == "encoder-trigger" and m.hit(ax + 8, ay + 9, 5) is None
    assert bx > ax


def test_connections_have_a_direction():
    c = model().connections("kind")
    assert c["in"] == ["read"] and c["out"] == ["pack", "picture"] and c["lines"] == ["read-kind", "kind-pack", "kind-picture"]
    c = model().connections("kind-pack")
    assert c["neighbours"] == ["kind", "pack"]


def test_resolve_by_id_words_and_pattern():
    m = model()
    assert m.resolve("a drawing?") == ["kind"] and m.resolve("KIND") == ["kind"] and m.resolve("pack*") == ["pack-screen", "pack"]
    with pytest.raises(ValueError, match="near: .*window"):
        m.resolve("windw")


def test_highlight_grey_only_clear():
    m = model()
    m.command("highlight pack #ff0000")
    m.command("grey screen")
    assert m.look()("pack") == (False, "#ff0000") and m.look()("screen.text")[0]
    m.command("only kind")
    assert not m.is_grey("read") and m.is_grey("start")
    m.command("clear")
    assert not m.greyed and not m.highlighted
    with pytest.raises(ValueError, match="#rrggbb"):
        m.highlight("pack", "red")


def test_find_order_and_next():
    m = model()
    assert m.find("VIEWER") == ["run", "start"]
    assert m.at_found == 0
    m.find("VIEWER", 1)
    assert m.at_found == 1
    m.command("find next")
    assert m.at_found == 0
    assert "not found" in m.command("find zebra")["done"] and m.found == []


def test_find_ignores_width_of_letters():
    m = dm.DiagramModel(Drawing(elements=[Text("t", 0, 0, "ＡＢＣ カメラ")]))
    assert m.find("abc") == ["t"] and m.find("カメラ") == ["t"]


def test_walk():
    m = model()
    m.select("read")
    assert m.walk("down") == "kind" and m.walk("up") == "read"
    with pytest.raises(ValueError):
        m.walk("north")


# -- view -------------------------------------------------------------------------------- #
def test_zoom_keeps_the_point_under_the_mouse():
    v = model().view
    v.resize(800, 600)
    v.zoom(2, (400, 300))                                        # near the middle, or the edge of the drawing would hold it
    before = v.to_drawing(420, 310)
    v.zoom(1.5, (420, 310))
    assert v.to_drawing(420, 310) == pytest.approx(before)


def test_pan_never_loses_the_drawing():
    v = model().view
    v.pan(1e9, -1e9)
    x, y, w, h = v.bounds
    assert x <= v.x <= x + w and y <= v.y <= y + h


@pytest.mark.parametrize("words", ["zoom -1", "zoom nan", "zoom big", "pan 1", "pan a b", "center nowhere", "fit now", "", "walk", "step 99", "cursor 1", "'open", "fly", "highlight"])
def test_wrong_commands_change_nothing(words):
    m = model()
    before = m.facts()
    if words == "":
        assert m.command(words)["done"] == m.sentence()
    else:
        with pytest.raises(ValueError):
            m.command(words)
    assert m.facts() == before


# -- steps --------------------------------------------------------------------------------- #
@pytest.mark.parametrize("kind", ["sequence", "state"])
def test_steps_forwards_and_backwards(kind):
    m = model(kind)
    count = len(m.drawing.steps)
    assert [m.go("next") for _i in range(count + 1)] == [*range(1, count + 1), count]
    assert [m.go("previous") for _i in range(count)] == [*range(count - 1, 0, -1), None]


def test_step_greys_what_is_still_to_come():
    m = model("sequence")
    m.go(3)
    assert not m.is_grey("m3") and m.is_grey("m4") and m.is_grey("m4.text") and not m.is_grey("viewer")
    s = model("state")
    s.go(4)
    assert s.is_grey("kept>end") and not s.is_grey("off")        # in no step itself, but where it leads is still to come
    assert m.step_ids() == {"m3", "m3.text"} and "step 3 of 11" in m.sentence()


# -- time ---------------------------------------------------------------------------------- #
def test_levels_and_distance():
    m = model("timing")
    answer = m.command("cursor 9.5 25")
    assert dict(m.levels(9.5)) == {"CS#": 0, "SCLK": 1, "MOSI": 0, "MISO": 1, "byte": "0xEF"}
    assert m.distance() == 15.5 and "64.52 kHz" in answer["done"]
    assert m.levels(-5)[0] == ("CS#", None)                      # before the first change nothing is known
    with pytest.raises(ValueError, match="from 0 to 34"):
        m.command("cursor 5 99")
    assert m.cursors == [9.5, 25.0]


def test_edges_snap_and_go():
    m = model("timing")
    assert m.time_at(m.x_of(1.5) + 2, 6) == 1.5 and m.time_at(-1e6) == 0
    m.select("CS#")
    assert m.edge(1) == 0 and m.edge(1) == 0.5 and m.edge(1) == 33.5 and m.edge(1) == 33.5 and m.edge(-1) == 0.5


# -- new data ---------------------------------------------------------------------------------- #
def test_new_drawing_keeps_what_makes_sense():
    m = model("sequence")
    m.view.resize(700, 500)
    m.command("zoom 1.5")
    m.command("select viewer")
    m.command("highlight m2 m11")
    m.command("find window")
    m.command("step 5")
    text = m.drawing.steps[4].text
    scale = m.view.scale
    change = m.set_drawing(demo.sequence("Person > clock: what time\n" + "\n".join(demo.TALK.strip().splitlines()[:-1])))
    assert change["same"] and m.view.scale == scale and m.selected == "viewer" and list(m.highlighted) == ["m2", "m11"] and m.query == "window"
    assert m.drawing.steps[m.step].text == text and m.step == 5


def test_another_drawing_starts_anew():
    m = model("sequence")
    m.command("zoom 3")
    m.command("step 5")
    m.set_drawing(demo.spi())
    assert m.view.mode == "fit" and m.step is None and m.selected is None
    m.command("cursor 30")
    m.set_drawing(demo.spi(sent=(1,), answered=(None,)))
    assert m.cursors == [None, None]                             # this time is not in the shorter chart


def test_empty_drawing():
    m = dm.DiagramModel(Drawing())
    assert "empty" in m.sentence() and m.hit(0, 0) is None and m.walk("left") is None and m.marked() is None
    ET.fromstring(m.svg())
    assert m.picture(1).size == (320, 200) and "空" in m.status("ja")


def test_element_without_size_and_huge_one():
    d = Drawing(elements=[Shape("p", 5, 5, 0, 0), Shape("h", -1e7, -1e7, 1e7, 1e7), Text("e", 0, 0, "")])
    m = dm.DiagramModel(d)
    assert m.picture().size[0] <= 30000 and m.hit(5, 5, 1) == "p"
    m.view.fit()
    assert math.isfinite(m.view.scale) and m.view.scale > 0


# -- facts and files ------------------------------------------------------------------------------- #
def test_facts_are_json_and_name_the_identifier():
    m = model()
    m.select("kind")
    assert json.loads(json.dumps(m.facts()))["selected"]["id"] == "kind"
    marked = json.loads(json.dumps(m.marked()))
    assert marked["id"] == "kind" and marked["value"].startswith('kind "a drawing?"') and len(marked["area"]) == 4
    assert m.sentence().count("\n") == 0


def test_save_png_svg_csv_json(tmp_path):
    m = model("timing")
    m.command("cursor 3 5")
    for ending in ("png", "svg", "csv", "json"):
        m.save(tmp_path / ("a." + ending))
    rows = list(csv.reader(open(tmp_path / "a.csv", encoding="utf-8-sig")))
    assert rows[0] == ["time (µs)", "CS#", "SCLK", "MOSI", "MISO", "byte"] and len({len(r) for r in rows}) == 1
    assert "A 3 µs" in (tmp_path / "a.svg").read_text("utf-8")
    assert Drawing.from_json((tmp_path / "a.json").read_bytes()) == m.drawing
    with pytest.raises(ValueError, match=".png, .svg"):
        m.save(tmp_path / "a.xyz")
    with pytest.raises(FileNotFoundError):
        m.save(tmp_path / "none" / "a.png")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.csv", "a.json", "a.png", "a.svg"]


def test_words_are_complete():
    for text, row in dm.WORDS.items():
        assert set(row) == set(dm.LANGUAGES) and all(row.values())
        assert {word.count("%") for word in row.values()} == {text.count("%")}, text
        if text.count("%"):
            sample = (1,) * text.count("%d") or ("a",)
            assert all(word % sample for word in row.values())
    assert dm.TRANSLATIONS == "unreviewed"


def test_the_drawing_given_is_not_changed_by_marks():
    d = demo.blocks()
    before = copy.deepcopy(d)
    m = dm.DiagramModel(d)
    m.command("only measure")
    m.svg()
    assert d == before


def test_largest_drawing_is_quick_enough_without_a_window():
    import time
    big = demo.imports()
    assert 4000 < len(big.elements) <= 5000
    m = dm.DiagramModel(big)
    start = time.perf_counter()
    for i in range(30):
        m.hit(i * 100.0, i * 90.0, 20)
    assert (time.perf_counter() - start) / 30 < limit(0.03)


# -- one type for every drawing ------------------------------------------------------------------- #
def test_lens_drawing_becomes_the_same_type():
    import optdraw
    import raytrace
    system = raytrace.lens_system([{"R": 50.0, "t": 6.0, "n": 1.5168, "ap": 10.0}, {"R": -50.0, "t": 45.0, "n": 1.0}], stop=0, wavelength_um=0.55, field=5.0)
    drawing = fmt.as_drawing(optdraw.lens_section_drawing(system, rays=3))
    assert isinstance(drawing, fmt.Drawing) and len(drawing.elements) > 10
    assert fmt.Drawing.from_json(drawing.to_json()) == drawing and "<svg" in drawing.to_svg()


def optical():
    return {"kind": "optdraw", "name": "one lens", "scale": 1.0, "frame": (0.0, 0.0, 100.0, 50.0), "entities": [
        {"type": "line", "layer": "AXIS", "points": [(0.0, 25.0), (100.0, 25.0)], "tag": "axis"},
        {"type": "polyline", "layer": "OUTLINE", "points": [(10.0, 10.0), (20.0, 10.0), (20.0, 40.0)], "closed": True, "tag": "glass"},
        {"type": "polyline", "layer": "RAY_F1", "points": [(0.0, 30.0), (50.0, 25.0)], "tag": "ray"},
        {"type": "polyline", "layer": "RAY_F1", "points": [(0.0, 20.0), (50.0, 25.0)], "tag": "ray"},
        {"type": "circle", "layer": "THIN", "center": (50.0, 25.0), "r": 5.0, "tag": "spot"},
        {"type": "arc", "layer": "THIN", "center": (50.0, 25.0), "r": 10.0, "start_deg": 0.0, "end_deg": 90.0, "tag": ""},
        {"type": "text", "layer": "TEXT", "at": (50.0, 45.0), "text": "N-BK7", "height": 3.0, "align": "center", "tag": "label:glass"},
        {"type": "text", "layer": "DIM", "at": (80.0, 25.0), "text": "50", "height": 3.0, "angle": 90.0, "align": "left", "tag": "dim"}]}


def test_optical_drawing_keeps_places_and_names():
    d = fmt.as_drawing(optical())
    at = {e.id: e for e in d.elements}
    assert d.title == "one lens" and "ray #2" in at
    assert at["axis"].points == [[0.0, 250.0], [1000.0, 250.0]] and at["axis"].dash == "dash" and at["axis"].role == "muted"
    assert at["ray"].stroke == "#1f4fd8" and at["ray"].points[1] == [500.0, 250.0]
    assert (at["spot"].x, at["spot"].y, at["spot"].w) == (450.0, 200.0, 100.0)
    arc = at["arc"].points                                       # from the right to the top: y grows downwards here
    assert arc[0] == pytest.approx([600.0, 250.0], rel=2.3e-10) and arc[-1] == pytest.approx([500.0, 150.0], rel=2.3e-10)
    assert at["dim"].y < 250.0 and at["dim"].back                # upright words stand level beside their line
    assert dm.pack(optical())["kind"] == "diagram"


def test_what_is_no_drawing_is_left_to_other_kinds(tmp_path):
    table = tmp_path / "table.json"
    table.write_text('[{"a": 1}, {"a": 2}]', "utf-8")
    assert dm.pack(str(table)) is None
    with pytest.raises(fmt.DrawingError, match="holds no drawing"):
        dm.pack(str(table), kind="diagram")
    for other in ({"kind": "number"}, "a --> b", 3.0, np.zeros((4, 4)), None):
        assert fmt.as_drawing(other) is None

    class Own:
        def to_drawing(self):
            return fmt.Drawing(kind="block", elements=[fmt.Shape("a", 0, 0, 10, 10)])
    assert fmt.as_drawing(Own()).elements[0].id == "a" and dm.pack(Own())["meta"]
