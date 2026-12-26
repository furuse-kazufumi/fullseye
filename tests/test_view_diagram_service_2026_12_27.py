"""Through the real window service in a process of its own (off screen)."""
import json
import os
import subprocess
import sys

import pytest

import _demo_diagram as demo
import fullseye_view as view
from _view_desk import ai, desk  # noqa: F401

pytestmark = pytest.mark.usefixtures("desk")


def test_show_mark_and_ask():
    answer = view.show(demo.flow(demo.FLOW, "how it goes"), window="flow")
    assert answer and answer["window"]
    answer = view.windows("do", "flow", what="select kind")
    assert answer["answer"]["selected"]["out"] == ["pack", "picture"] and "is selected" in str(answer)
    text = str(view.windows("list", "flow"))
    assert ".kind=diagram" in text and '.value=kind "a drawing?" <-> read, pack, picture' in text


def test_wrong_words_are_an_error_and_the_window_stays():
    with pytest.raises(ValueError, match="unknown command fly"):
        view.windows("do", "flow", what="fly")
    assert view.windows("do", "flow", what=["highlight", "pack"])["answer"]["highlighted"] == ["pack"]


def test_file_update_and_window_as_source(tmp_path):
    file = tmp_path / "states.json"
    file.write_text(demo.states().to_json(), "utf-8")
    assert view.show(str(file), window="states")
    view.windows("do", "states", what="step 3")
    assert view.show(demo.states("new title"), window="states")
    assert view.windows("do", "states", what="info")["answer"]["step"]["number"] == 3
    assert view.show("window:states", window="copy")
    with pytest.raises(ValueError, match="holds no picture"):
        view.window_image("states")


def test_picture_and_diagram_take_turns_in_one_window():
    import numpy as np
    assert view.show(np.zeros((20, 30), np.uint8), window="both")
    assert view.show(demo.spi(), window="both")
    assert view.show(np.ones((20, 30), np.uint8), window="both")
    with pytest.raises(ValueError, match="no commands of its own"):
        view.windows("do", "both", what="info")


def test_command_line(tmp_path):
    file = tmp_path / "spi.json"
    file.write_text(demo.spi().to_json(), "utf-8")

    def run(*words):
        return subprocess.run([sys.executable, "-m", "fullseye_view", *words], capture_output=True, text=True, encoding="utf-8",
                              env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTEST_CURRENT_TEST="", PYTHONPATH=os.pathsep.join(sys.path)))
    assert run("show", str(file), "--window", "spi").returncode == 0
    done = run("windows", "do", "spi", "cursor", "9.5", "25", "--json")
    assert done.returncode == 0 and json.loads(done.stdout)["answer"]["distance"] == 15.5
    done = run("windows", "do", "spi", "cursor", "99")
    assert done.returncode == 2 and "from 0 to 34" in done.stderr
    assert run("windows", "save", "spi", str(tmp_path / "a.pdf")).returncode == 0 and (tmp_path / "a.pdf").read_bytes()[:5] == b"%PDF-"


def test_commands_of_a_window_are_listed_and_checked():
    view.show(demo.spi(), window="spi")
    answer = view.windows("do", "spi", what="help")
    assert "cursor" in answer["answer"]["commands"]
    with pytest.raises(ValueError, match="needs a command"):
        view.windows("do", "spi")
    with pytest.raises(ValueError, match="longer than"):
        view.windows("do", "spi", what="x" * 20001)
    assert view.windows("command", "spi", what="fit")["answer"]


def test_ai_uses_the_same_words(ai):
    result, text = ai.call("fullseye_windows", action="do", window="spi", what="cursor 9.5 25")
    assert not result.get("isError") and result["structuredContent"]["answer"]["distance"] == 15.5, text
