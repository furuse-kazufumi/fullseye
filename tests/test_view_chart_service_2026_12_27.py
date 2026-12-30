"""The chart through the real service, the command line and the MCP server; and as the drawing type of the package."""
import json

import numpy as np
import pytest
from _view_desk import ai, desk  # noqa: F401
from PIL import Image

import fullseye_diagram_format as fmt
import fullseye_view as view
import fullseye_view_chart_model as charts
import fullseye_view_kinds as kinds

pytestmark = pytest.mark.usefixtures("desk")
RAMP = np.tile(np.arange(256, dtype=np.uint8), (100, 1))


def test_chart_of_a_window_is_linked(desk, tmp_path):
    assert view.show(RAMP, window="main")
    answer = view.show("window:main", kind="chart")              # a window of its own: the picture stays where it is
    assert answer["window"] == "W2"
    before = desk.look("main")[0]
    done = view.windows("do", "chart", what="range 100 149")["done"]
    assert "19.5 %" in done and "5000 pixels in 1 region" in done, done
    assert (desk.look("main")[0] != before).any()                # the chosen pixels carry a colour in the picture window
    assert (view.windows("main") == RAMP).all()                  # and the numbers are as they were
    for name in ("out.csv", "out.svg", "out.png", "out.json"):
        view.windows("save", "chart", path=str(tmp_path / name))
        assert (tmp_path / name).stat().st_size > 1000
    view.windows("zoom", "chart", area="50,200")
    with pytest.raises(ValueError, match="unknown word"):
        view.windows("do", "chart", what="nonsense")
    assert view.show(RAMP[::-1], window="main") and "100" in str(view.windows("list", "chart"))
    drawing = fmt.Drawing.from_json((tmp_path / "out.json").read_bytes())
    assert len(drawing.elements) > 10
    assert view.show(str(tmp_path / "out.json"), window="kept") and view.windows("list", "kept")["windows"][0]["kind"] == "diagram"


@pytest.mark.parametrize("image", [np.full((3, 4), np.nan), np.full((8, 9, 3), np.inf, np.float32)], ids=["grey", "colour"])
def test_chart_of_a_picture_without_a_finite_number_is_a_window_that_says_so(desk, image):
    assert view.show(image, window="w", kind="chart")
    assert "no finite number" in str(view.windows("list", "w"))
    with pytest.raises(ValueError, match="finite"):
        view.windows("do", "w", what="range 0 1")
    assert view.show(RAMP, window="w", kind="chart") and "no finite number" not in str(view.windows("list", "w"))


def test_name_of_the_view_is_enough():
    assert kinds.pack(RAMP, kind="histogram")["meta"]["options"] == {"view": "histogram"}
    assert kinds.pack(RAMP, edge_share=0.5)["kind"] == "chart"   # an option that only this kind has
    with pytest.raises(ValueError, match="takes no option"):
        kinds.pack(RAMP, kind="chart", lens=3)
    with pytest.raises(ValueError):
        kinds.pack(RAMP, kind="chart", view="cake")


def test_command_line_without_a_window(tmp_path, capsys):
    Image.fromarray(RAMP).save(tmp_path / "ramp.png")
    assert view.cli(["chart", str(tmp_path / "ramp.png"), "--save", str(tmp_path / "x.png")]) == 0 and (tmp_path / "x.png").exists()
    assert view.cli(["chart", "threshold", str(tmp_path / "ramp.png"), str(tmp_path / "m.png"), "--low", "100", "--high", "149"]) == 0
    assert "5000 of 25600" in capsys.readouterr().out
    assert np.count_nonzero(np.asarray(Image.open(tmp_path / "m.png"))) == 5000


def test_ai_gets_the_sentence(ai):
    Image.fromarray(RAMP).save(ai.root / "ramp.png")
    result, text = ai.call("fullseye_show", path="ramp.png", kind="histogram", options={"range": [100, 149]})
    assert not result.get("isError") and json.dumps(result["structuredContent"]), text
    result, text = ai.call("fullseye_windows", action="do", window="histogram" if "histogram" in text else "chart", what="numbers")
    assert not result.get("isError"), text


def test_foreign_drawing_of_the_package_becomes_a_view():
    def plan(data, width, height, dark, lang):
        return fmt.Drawing(kind="block", elements=[fmt.Shape("a", 0, 0, 100, 50, fill="#ff0000"), fmt.Text("t", 50, 25, "%d" % len(data["images"]))])
    charts.register_drawing("plan", plan)
    try:
        model = charts.Model([RAMP], view="plan")
        picture = np.asarray(model.picture_file(400, 300).convert("RGB")).astype(int)
        assert (picture[..., 0] - picture[..., 1] > 200).sum() > 5000
    finally:
        charts.DRAWINGS.pop("plan")


def test_scene_and_drawing_look_alike():
    """The chart drawn by itself, and as the drawing type of the package by the drawing window: the same picture but for the letters."""
    from fullseye_diagram_model import DiagramModel
    model = charts.Model([RAMP], view="histogram")
    model.select_range(100, 149)
    own = np.asarray(model.picture_file(600, 400).convert("RGB")).astype(int)
    drawing = model.to_drawing(600, 400)
    diagram = DiagramModel(drawing)
    x, y = (round(-v) for v in diagram.bounds[:2])
    other = np.asarray(diagram.picture(1.0, "light").convert("RGB")).astype(int)[y:y + 400, x:x + 600]
    assert other.shape == own.shape
    assert (np.abs(own - other).max(axis=2) > 60).mean() < 0.02
