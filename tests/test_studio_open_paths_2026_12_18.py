"""Studio opens files named on the command line / Studio がコマンドラインのファイルを開く (2026-12-18).

``fullseye-studio image.png`` / ``pipeline.json`` / ``program.py`` used to stop with "unknown argument(s)".
Now the paths are checked before Qt exists (fail-closed: nothing opens, nothing runs) and then opened through the
Project panel's doors. A ``.py`` is opened in the Program box, never executed.
"""
import json
import time

import numpy as np
import pytest

import studio


@pytest.fixture()
def no_shortcut_side_effects(monkeypatch):
    """main() would register Start-menu entries on a first run; a test must not touch the machine."""
    from fullseye import shortcuts
    monkeypatch.setattr(shortcuts, "auto_register_on_first_command", lambda: None, raising=False)


def _png(path):
    from PIL import Image
    Image.fromarray((np.arange(64 * 64).reshape(64, 64) % 251).astype(np.uint8)).save(path)
    return str(path)


def test_plan_sorts_files_by_kind(tmp_path):
    img, prog = _png(tmp_path / "a.png"), tmp_path / "p.py"
    prog.write_text("x = 1\n", encoding="utf-8")
    plan, err = studio._plan_startup_paths([img, str(prog)])
    assert err is None
    assert set(plan) == {"image", "python"}
    assert plan["image"].endswith("a.png") and plan["python"].endswith("p.py")


@pytest.mark.parametrize("make,needle", [
    (lambda d: str(d / "missing.png"), "no such file"),
    (lambda d: str(d), "is a folder"),
    (lambda d: (d / "n.txt").write_text("x") and str(d / "n.txt") or str(d / "n.txt"), "cannot open"),
])
def test_plan_refuses_bad_paths(tmp_path, make, needle):
    plan, err = studio._plan_startup_paths([make(tmp_path)])
    assert plan is None and needle in err


def test_plan_refuses_two_files_of_one_kind(tmp_path):
    a, b = _png(tmp_path / "a.png"), _png(tmp_path / "b.png")
    plan, err = studio._plan_startup_paths([a, b])
    assert plan is None and "two image files" in err


def test_plan_is_all_or_nothing(tmp_path):
    plan, err = studio._plan_startup_paths([_png(tmp_path / "a.png"), str(tmp_path / "gone.py")])
    assert plan is None and "no such file" in err


@pytest.mark.parametrize("argv,needle", [
    (["no_such_image.png"], "no such file"),
    (["--bogus"], "unknown argument"),
    (["--install-shortcuts", "x.png"], "cannot be combined"),
])
def test_main_stops_before_the_window(no_shortcut_side_effects, capsys, argv, needle):
    assert studio.main(argv) == 2
    assert needle in capsys.readouterr().err


def test_python_file_is_opened_not_run(no_shortcut_side_effects, tmp_path, monkeypatch, capsys):
    """The program is shown in the Program box; importing/executing it would leave this marker behind."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    marker = tmp_path / "ran.txt"
    prog = tmp_path / "prog.py"
    prog.write_text("open(%r, 'w').write('ran')\n" % str(marker), encoding="utf-8")
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda parent, title, text: None)
    win, _model = studio.build_window(start_mode="auto")
    win.show()
    plan, err = studio._plan_startup_paths([str(prog), _png(tmp_path / "in.png")])
    assert err is None
    failed = studio._open_startup_paths(win, plan)
    end = time.time() + 0.3
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
    assert failed == []
    assert not marker.exists()
    win.close()


def test_pipeline_json_is_opened(no_shortcut_side_effects, tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda parent, title, text: None)
    win, model = studio.build_window(start_mode="pipeline")
    win.show()
    saved = tmp_path / "pipe.json"
    saved.write_text(json.dumps(model.to_dict()), encoding="utf-8")
    plan, err = studio._plan_startup_paths([str(saved)])
    assert err is None and set(plan) == {"pipeline"}
    assert studio._open_startup_paths(win, plan) == []
    win.close()
