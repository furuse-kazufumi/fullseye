"""One table of kinds, one drawing type, and the way to them: names, search, one set of rules for all."""
import importlib
import re

import numpy as np
import pytest
from _view_desk import desk, empty_clipboard  # noqa: F401

import fullseye
import fullseye_view as view
import fullseye_view_words as words
from fullseye_view_kinds import KINDS


@pytest.mark.parametrize("question, first", [
    ("show a flow chart", "show drawing"), ("ブロック図を窓に出す", "show drawing"), ("動画を見せて", "show film"), ("display the light path", "show optics"),
    ("光路図を表示", "show optics"), ("疑似カラーで表示", "show colours"), ("show picture with a color bar", "show colours"), ("処理時間を表示", "show timing"),
    ("Falschfarben anzeigen", "show colours"), ("显示流程图", "show drawing"), ("동영상 보여줘", "show film")])
def test_the_search_knows_the_new_windows(question, first):
    assert words.doors(question)[0] == first
    for surface in ("python", "mcp", "cli"):
        row = words.rows(question, surface)[0]
        assert row["next_call"] and row["summary"]


@pytest.mark.parametrize("question", ["track the video background", "read the timing chart", "median processing time", "lens distortion correction", "color map gamma"])
def test_other_questions_stay_with_the_operators(question):
    assert not [d for d in words.doors(question) if d.startswith("show ")]


def test_every_sentence_has_seven_languages():
    for name, (_category, _source, _target, text, *_calls) in words.ABOUT.items():
        assert set(text) == {"en", "ja", "zh", "tw", "ko", "de", "hi"}, name


def test_public_names():
    for name in ("Drawing", "as_drawing", "Cycles", "show", "windows"):
        assert name in fullseye.__all__ and hasattr(fullseye, name)


def test_every_pane_obeys_the_same_rules():
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtCore, QtGui, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["tests"])
    for name, kind in KINDS.items():
        module = importlib.import_module(kind[1])
        pane = (getattr(module, name + "_pane", None) or module.pane_class)(QtWidgets, QtGui, QtCore)()
        assert pane.kind == name
        for method in ("set_content", "describe", "view", "set_view", "tool_actions", "menu_actions", "data", "marked", "copy", "save", "release"):
            assert callable(getattr(pane, method, None)), (name, method)
        for signal in ("painted", "status", "said", "view_changed"):
            assert hasattr(pane, signal), (name, signal)
        assert isinstance(pane.COPIES, tuple), name
        if hasattr(pane, "command"):                             # "do" and its help; a command never touches files
            assert isinstance(pane.COMMANDS, (str, dict, tuple, list)) and pane.COMMANDS, name
            assert not re.search(r"\b(save|report) (FILE|PATH)", str(pane.COMMANDS)), name
        pane.deleteLater()
    app.processEvents()


def test_drawings_of_all_kinds_are_one_type():
    import fullseye_view_colours as C
    from fullseye_view_chart_model import pack
    from fullseye_view_lens_model import LensModel
    h = np.hypot(*np.mgrid[-20:20, -30:30])
    how = C.settings(h, "viridis")
    bar = C.bar(how, C.span(h, how), C.histogram(h, C.span(h, how)), 300)
    for one in (bar, LensModel(), bar.to_dict() if hasattr(bar, "to_dict") else bar.to_json()):
        assert isinstance(fullseye.as_drawing(one), fullseye.Drawing)
    assert view.pack(bar)["kind"] == "diagram" and pack is not None


def test_the_same_verbs_for_every_kind(desk, tmp_path):
    from PIL import Image

    import fullseye_view_colours as C
    cycles = fullseye.Cycles(limit="20ms")
    for at in range(30):
        cycles.tick(at * 10_000_000)
    shown = {"a picture": (np.eye(40), {"lut": "viridis"}), "times": (cycles, {}), "words": ("# Text", {"kind": "text"}), "number": (3.02, {})}
    for name, (value, more) in shown.items():
        if name == "words":
            view.show(text=value, window=name)
        else:
            view.show(value, window=name, **more)
    view.windows("tile")
    for name in shown:
        view.windows("copy", name, what="picture")
        view.windows("save", name, path=str(tmp_path / (name + ".png")))
        with Image.open(tmp_path / (name + ".png")) as saved:
            assert np.ptp(np.asarray(saved.convert("RGB"))) > 0, name                  # not empty; the size of the file says nothing
    with Image.open(tmp_path / "a picture.png") as saved:        # the numbers, without the colours of the window
        assert saved.mode == "L" and np.array_equal(np.asarray(saved), np.eye(40, dtype=np.uint8) * 255)
    view.windows("save", "a picture", path=str(tmp_path / "a picture.shown.png"))
    with Image.open(tmp_path / "a picture.shown.png") as saved:  # as shown: each pixel 6 x 6, the bar at the right
        shown = np.asarray(saved)
    assert shown.shape == (240, 240 + C.WIDTH, 3)
    ends = np.round(C.table("viridis")[[0, -1]] * 255).astype(np.uint8)
    assert np.array_equal(shown[3::6, 3:240:6], ends[np.eye(40, dtype=int)])
    assert "4" in str(len(view.windows()["windows"]))
    with pytest.raises(ValueError, match="no commands of its own"):
        view.windows("do", "words", what="state")


def test_every_kind_from_the_command_line(desk, tmp_path):
    """The options of the other kinds, which are left out, do not disturb (they did for --text, --number and --graph)."""
    (tmp_path / "t.csv").write_text("a,b\n1,2\n")
    for words_, kind in ((["--text", "**x**"], "text"), (["--number", "3.02"], "number"), (["--graph", "3,5,4"], "graph"), ([str(tmp_path / "t.csv")], "table")):
        assert view.cli_show(words_ + ["--window", "cli " + kind]) == 0, kind
