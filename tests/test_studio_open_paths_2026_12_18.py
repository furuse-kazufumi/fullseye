"""Studio opens files named on the command line / Studio がコマンドラインのファイルを開く (2026-12-18).

``fullseye-studio image.png`` / ``pipeline.json`` / ``program.py`` used to stop with "unknown argument(s)".
Now the paths are checked before Qt exists (fail-closed: nothing opens, nothing runs) and then opened through the
Project panel's doors. A ``.py`` is opened in the Program box, never executed.
"""
import json
import os
import sys
import time

import numpy as np
import pytest

import studio
from clockkit import rounds_until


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
    """The program is shown in the Program box; importing/executing it would leave this marker behind.

    S2FIX B2 (2026-12-20): the return value ``[]`` alone stayed green when the program door opened nothing. The test
    now reads the Program box and compares it with the text written to the file (not with anything Studio computes).
    / 戻り値だけでは「何も開かない」変異が通った。編集欄の中身を、ファイルに書いた既知の文面と比べる。"""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    marker = tmp_path / "ran.txt"
    prog = tmp_path / "prog.py"
    line = "open(%r, 'w').write('ran')  # S2FIX-B2 known program text" % str(marker)
    prog.write_text(line + "\n", encoding="utf-8")
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda parent, title, text: None)
    win, model = studio.build_window(start_mode="auto")
    win.show()
    assert line not in win._pymode.edit.toPlainText()                   # control: not there before the door is used
    plan, err = studio._plan_startup_paths([str(prog), _png(tmp_path / "in.png")])
    assert err is None
    failed = studio._open_startup_paths(win, plan)
    end = time.time() + 0.3
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
    assert failed == []
    assert win._pymode.active and _same_file(win._pymode.file, str(prog)), win._pymode.file
    assert win._pymode.edit.toPlainText().splitlines() == [line]        # the file's text is in the Program box ...
    assert not marker.exists()                                          # ... and it was not run
    assert _same_file(model.input_path, str(tmp_path / "in.png")), model.input_path
    win.close()


def test_pipeline_json_is_opened(no_shortcut_side_effects, tmp_path, monkeypatch):
    """S2FIX B2 (2026-12-20): the file used to be the window's own pipeline written back, and only the return value
    ``[]`` was checked, so a pipeline door that opened nothing stayed green. The file now holds a known list of steps,
    written by hand, and the test reads the steps and the file name from the window.
    / 既知の段の列を手で書いたファイルを開き、窓のパイプラインに入ったことを読む。"""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "s.ini"))
    from PySide6 import QtWidgets
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda parent, title, text: None)
    win, model = studio.build_window(start_mode="pipeline")
    win.show()
    steps = ["median", "gaussian", "otsu"]
    assert [st[0] for st in model.stages] != steps                      # control: not the window's pipeline already
    saved = tmp_path / "pipe.json"
    saved.write_text(json.dumps({"fullseye_pipeline": 1, "stages": [[op, 0.5, 0.5] for op in steps]}),
                     encoding="utf-8")
    plan, err = studio._plan_startup_paths([str(saved)])
    assert err is None and set(plan) == {"pipeline"}
    assert studio._open_startup_paths(win, plan) == []
    assert [st[0] for st in model.stages] == steps
    assert _same_file(win._state.get("pipe_path"), str(saved)), win._state.get("pipe_path")
    win.close()


# ---- 1.3.1 review B-1 (2026-12-18): run main() itself and look at what the window holds ---------------------------- #
# The tests above check the sorting of the paths and the refusals. Every one of them stayed green when main() opened
# nothing at all, when main() refused a valid path as "unknown argument(s)", when a kind was taken out of the table of
# doors, and when the order of the doors was reversed. The tests below start Studio the way the command does
# (`studio.main(argv)`, the event loop replaced by a short pump) and read the result from the model and the window.
# main() を通しで回し、開いた結果をモデルと窓から読む(振り分けの関数だけを見る門にしない)。
def _pump(sec=0.3):
    from PySide6 import QtWidgets
    end = time.monotonic() + sec
    for _ in rounds_until(end):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def _png_sized(path, h, w, seed=0):
    from PIL import Image
    Image.fromarray(np.random.default_rng(seed).integers(0, 255, (h, w), dtype=np.uint8)).save(path)
    return str(path)


def _saved_pipeline(path, ops, input_path=None):
    """A pipeline file as Studio writes it; with *input_path* it remembers that image as its input."""
    model = studio.PipelineModel(np.zeros((8, 8)))
    model.load_dict({"fullseye_pipeline": 1, "stages": [[op, 0.5, 0.5] for op in ops]})
    if input_path is not None:
        import fullseye
        model.set_image(np.asarray(fullseye.read_image(input_path), dtype=float))
        model.input_path = os.path.abspath(input_path)
    data = model.to_dict()
    assert [st[0] for st in data["stages"]] == list(ops)
    assert (input_path is None) == ("input" not in data), data.keys()
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


@pytest.fixture()
def run_main(no_shortcut_side_effects, tmp_path, monkeypatch):
    """``run(argv) -> (rc, win, model)``: ``studio.main(argv)`` from the first line to ``app.exec()``.

    Only the things that would reach outside the test are replaced: the event loop (a short pump), the error dialog
    (recorded), the crash log (tmp_path) and the process-wide handlers main() installs."""
    import faulthandler
    from PySide6 import QtWidgets
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("FULLSEYE_STUDIO_SETTINGS", str(tmp_path / "main.ini"))
    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    seen = {"wins": [], "errors": [], "exec": 0}
    monkeypatch.setattr(studio, "ERROR_HOOK", lambda parent, title, text: seen["errors"].append(str(title)))
    monkeypatch.setattr(studio, "_crash_log_path", lambda: str(tmp_path / "studio_crash.log"))
    monkeypatch.setattr(faulthandler, "enable", lambda *a, **k: None)
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(studio, "_install_qt_message_handler", lambda _qtcore: None)
    real_build = studio.build_window

    def _build(*a, **k):
        win, model = real_build(*a, **k)
        seen["wins"].append(win)
        seen["model"] = model
        return win, model

    def _exec(*_a):
        seen["exec"] += 1
        _pump(0.3)
        return 0

    monkeypatch.setattr(studio, "build_window", _build)
    monkeypatch.setattr(QtWidgets.QApplication, "exec", staticmethod(_exec))

    def _run(argv):
        rc = studio.main([str(a) for a in argv])
        return rc, (seen["wins"][-1] if seen["wins"] else None), seen.get("model")

    yield _run, seen
    for win in seen["wins"]:
        win.close_guard = lambda: True
        win.quiesce()
        win.close()
    _pump(0.1)


def _same_file(a, b):
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


@pytest.mark.parametrize("order", [(0, 1, 2), (2, 1, 0), (1, 0, 2)])
def test_main_opens_an_image_a_pipeline_and_a_program(run_main, tmp_path, order):
    """`fullseye-studio a.png pipe.json prog.py`, in any order: all three are open when the event loop starts.
    The pipeline remembers another image (b.png); the image named on the command line is the one shown."""
    run, seen = run_main
    img = _png_sized(tmp_path / "a.png", 48, 64, seed=1)
    other = _png_sized(tmp_path / "b.png", 40, 56, seed=2)
    pipe = _saved_pipeline(tmp_path / "pipe.json", ["gaussian", "otsu"], input_path=other)
    marker = tmp_path / "ran.txt"
    prog = tmp_path / "prog.py"
    prog.write_text("open(%r, 'w').write('ran')\n" % str(marker), encoding="utf-8")
    files = [img, pipe, str(prog)]
    rc, win, model = run([files[i] for i in order])
    assert rc == 0 and seen["exec"] == 1, "main() did not reach the event loop (rc=%r)" % rc
    assert seen["errors"] == []
    assert _same_file(model.input_path, img), model.input_path          # not b.png, not the first-launch sample
    assert model.image.shape[:2] == (48, 64)
    assert [st[0] for st in model.stages] == ["gaussian", "otsu"]
    assert win._pymode.active and _same_file(win._pymode.file, str(prog))
    assert "ran.txt" in win._pymode.edit.toPlainText()                  # the text is shown ...
    assert not marker.exists()                                          # ... and was not run


def test_main_opens_an_image_alone(run_main, tmp_path):
    """The one-argument form in the README. 1.3.0 answered "unknown argument(s)" and exit code 2."""
    run, seen = run_main
    img = _png_sized(tmp_path / "photo.png", 48, 64, seed=3)
    rc, win, model = run([img])
    assert rc == 0 and seen["exec"] == 1 and seen["errors"] == []
    assert _same_file(model.input_path, img) and model.image.shape[:2] == (48, 64)
    assert "photo.png" in win.windowTitle()
    assert not win._pymode.file and not win._state.get("pipe_path")     # nothing else was opened


def test_main_opens_a_pipeline_alone_with_the_input_it_remembers(run_main, tmp_path):
    run, seen = run_main
    other = _png_sized(tmp_path / "b.png", 40, 56, seed=2)
    pipe = _saved_pipeline(tmp_path / "pipe.json", ["median", "gaussian", "otsu"], input_path=other)
    rc, win, model = run([pipe])
    assert rc == 0 and seen["exec"] == 1 and seen["errors"] == []
    assert [st[0] for st in model.stages] == ["median", "gaussian", "otsu"]
    assert _same_file(model.input_path, other) and model.image.shape[:2] == (40, 56)
    assert _same_file(win._state["pipe_path"], pipe)
    assert not win._pymode.active and not win._pymode.file              # a pipeline file is shown in pipeline mode


def test_main_opens_a_program_alone_and_does_not_run_it(run_main, tmp_path):
    run, seen = run_main
    marker = tmp_path / "ran.txt"
    prog = tmp_path / "prog.py"
    prog.write_text("open(%r, 'w').write('ran')\n" % str(marker), encoding="utf-8")
    rc, win, model = run([prog])
    assert rc == 0 and seen["exec"] == 1 and seen["errors"] == []
    assert win._pymode.active and _same_file(win._pymode.file, str(prog))
    assert "ran.txt" in win._pymode.edit.toPlainText()
    _pump(1.0)
    assert not marker.exists()


def test_main_without_arguments_opens_no_file(run_main):
    """The control for the tests above: what they read is not there when no file is named."""
    run, seen = run_main
    rc, win, model = run([])
    assert rc == 0 and seen["exec"] == 1 and seen["errors"] == []
    assert not model.input_path and not win._pymode.file and not win._state.get("pipe_path")
    assert model.stages == []


def test_a_file_that_passes_the_check_but_cannot_be_read_is_reported_in_the_window(run_main, tmp_path):
    """The check before the window does not open the image (b-5): a damaged image passes it and is reported in the
    window. The usage text says so. (Only a `.json` is read before the window, to tell its kind; see below.)"""
    run, seen = run_main
    bad = tmp_path / "corrupt.png"
    bad.write_bytes(b"this is not a picture")
    rc, win, model = run([bad])
    assert rc == 0 and seen["exec"] == 1
    assert seen["errors"] == ["Could not open image"]
    assert not _same_file(model.input_path, str(bad))
    assert "exists, is a file" in studio._USAGE and "cannot be read is reported in the window" in studio._USAGE


@pytest.mark.parametrize("body", ['{"stages": [ {"op": "gaussian"', "[1, 2, 3]"])
def test_a_json_that_is_not_a_saved_pipeline_is_refused_before_the_window(no_shortcut_side_effects, tmp_path,
                                                                          capsys, body):
    """The check reads a `.json` (and only a `.json`) to tell a saved pipeline from other JSON, so a damaged `.json`
    or one of another shape stops the start with exit 2 (CHANGELOG 1.3.1; R131 R2-docs-3).
    / .json だけは窓の前に中身を読み、壊れた物・形の違う物は窓を開かずに断る。"""
    bad = tmp_path / "broken.json"
    bad.write_text(body, encoding="utf-8")
    plan, err = studio._plan_startup_paths([str(bad)])
    assert plan is None and "cannot open" in err
    assert studio.main([str(bad)]) == 2
    err = capsys.readouterr().err
    assert "cannot open" in err and "broken.json" in err


def _padded_pipeline(path, n):
    """A valid saved pipeline of exactly *n* bytes / ちょうど n バイトの正しいパイプライン。"""
    head, tail = '{"stages":[{"op":"gaussian","params":{}}],"pad":"', '"}'
    path.write_bytes((head + "a" * (n - len(head) - len(tail)) + tail).encode("ascii"))
    assert path.stat().st_size == n
    return str(path)


@pytest.mark.parametrize("body, reason", [
    ('{"stages":[{"op":"gaussian"}],"stages":[{"op":"gaussian"}]}', "duplicate key 'stages'"),
    ('{"stages":[{"op":"gaussian","params":{"x":' + "[" * 70 + "]" * 70 + '}}]}',
     "nested deeper than the limit of 64 levels"),
    ('{"stages":[{"op":"gaussian","params":{"x":NaN}}]}', "the constant NaN is not allowed"),
])
def test_a_pipeline_json_refused_by_the_bounded_reader_names_the_real_reason(tmp_path, body, reason):
    """F1 (2026-12-21): the classifier reads a `.json` through json_safety (duplicate keys, depth 64, NaN), but the
    reason used plain json.loads and said "JSON without a 'stages' list" for all of them.
    / 分類が断った本当の理由(重複キー・深さ・NaN)を言う。"""
    bad = tmp_path / "p.json"
    bad.write_text(body, encoding="utf-8")
    plan, err = studio._plan_startup_paths([str(bad)])
    assert plan is None and reason in err, err
    assert "without a 'stages' list" not in err


def test_a_pipeline_json_over_2_mib_is_refused_with_the_2_mib_limit(tmp_path):
    """F1 (2026-12-21): 2,097,153..4,000,000 bytes was refused as "JSON without a 'stages' list", and a larger file
    was refused with a 4,000,000-byte "limit for a pipeline file" that is not the limit Studio opens.
    / 2 MiB を超えたら、実際の上限 2,097,152 バイトを理由に断る(境界のすぐ下は通る)。"""
    ok = _padded_pipeline(tmp_path / "ok.json", 2_097_152)
    plan, err = studio._plan_startup_paths([ok])
    assert err is None and set(plan) == {"pipeline"}
    for i, n in enumerate((2_097_153, 4_000_000, 4_000_001)):
        plan, err = studio._plan_startup_paths([_padded_pipeline(tmp_path / ("big_%s.json" % "abc"[i]), n)])
        assert plan is None and "larger than the 2,097,152-byte limit for a pipeline file" in err, (n, err)
        assert "4000000" not in err and "4,000,000" not in err


def test_open_startup_paths_reports_a_pipeline_that_could_not_be_opened(run_main, tmp_path):
    """b-1: the pipeline door returned None for success and for failure, so a refused pipeline was never in the list
    that `_open_startup_paths` promises ("returns the kinds that failed")."""
    run, seen = run_main
    rc, win, model = run([])
    before = [st[0] for st in model.stages]
    good = _saved_pipeline(tmp_path / "good.json", ["gaussian", "otsu"])
    bad = tmp_path / "badop.json"
    bad.write_text(json.dumps({"fullseye_pipeline": 1, "stages": [["no_such_op_xyz", 0.5, 0.5]]}), encoding="utf-8")
    plan, err = studio._plan_startup_paths([str(bad)])
    assert err is None and set(plan) == {"pipeline"}        # the check before the window does not look up op names
    assert studio._open_startup_paths(win, plan) == ["pipeline"]
    assert seen["errors"] == ["Could not open pipeline"]
    assert [st[0] for st in model.stages] == before         # the pipeline on screen is untouched
    plan, err = studio._plan_startup_paths([good])
    assert studio._open_startup_paths(win, plan) == []
    assert [st[0] for st in model.stages] == ["gaussian", "otsu"]


def test_a_file_whose_name_starts_with_a_tilde_is_found(tmp_path, monkeypatch):
    """b-2: on Windows `~tilde.png` in the current folder was expanded to a path under the users' folder and refused
    as "no such file" although it exists."""
    _png(tmp_path / "~tilde.png")
    monkeypatch.chdir(tmp_path)
    # ntpath.expanduser() rewrites `~name` only when the home folder is named after the user, as it is for a real user
    # (the test session points USERPROFILE at a temporary folder with another name).
    monkeypatch.setenv("USERNAME", "tester")
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "Users" / "tester"))
    plan, err = studio._plan_startup_paths(["~tilde.png"])
    assert err is None, err
    assert _same_file(plan["image"], str(tmp_path / "~tilde.png"))


def test_a_path_under_the_home_folder_is_still_expanded(tmp_path, monkeypatch):
    """`~/x.png` keeps meaning the home folder when no file of that literal name exists here."""
    home = tmp_path / "home"
    home.mkdir()
    _png(home / "x.png")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.chdir(tmp_path)
    plan, err = studio._plan_startup_paths(["~/x.png"])
    assert err is None, err
    assert _same_file(plan["image"], str(home / "x.png"))


def test_an_empty_argument_is_refused_by_name(tmp_path, monkeypatch):
    """b-4: `fullseye-studio ""` (an unset shell variable) said " is a folder; ..." with nothing before "is"."""
    monkeypatch.chdir(tmp_path)
    for empty in ("", "   "):
        plan, err = studio._plan_startup_paths([empty])
        assert plan is None and err == "an empty file name was given"


# ---- REL131 review (2026-12-20): FC-1, FC-2, HO-1 ------------------------------------------------------------------ #
@pytest.mark.parametrize("body,reason", [
    ('{"stages": [ {"op": "gaussian"}  ', "not valid JSON"),
    ('{"stages": 5}', "'stages' is not a list"),
    ('{"threshold": 0.5}', "without a 'stages' list"),
    ("[1, 2, 3]", "JSON array"),
])
def test_a_json_refused_before_the_window_says_why(tmp_path, body, reason):
    """FC-1: a pipeline .json with a syntax error was refused as "(params file)", which hid the cause. The message
    names it: invalid JSON (with line and column), JSON of another shape. / 断る理由を言う。"""
    bad = tmp_path / "pipe.json"
    bad.write_text(body, encoding="utf-8")
    plan, err = studio._plan_startup_paths([str(bad)])
    assert plan is None and "cannot open" in err and reason in err, err
    assert "params file" not in err
    if reason == "not valid JSON":
        assert "line 1, column" in err


def test_a_json_over_the_size_limit_says_so(tmp_path, monkeypatch):
    import studio_project
    # Over the head size (read whole below it) and over a lowered limit: the check refuses without parsing.
    limit = studio_project.HEAD_BYTES + 1000
    monkeypatch.setattr(studio_project, "JSON_CLASSIFICATION_MAX_BYTES", limit)
    big = tmp_path / "big.json"
    big.write_text(json.dumps({"fullseye_pipeline": 1, "stages": [["gaussian", 0.5, 0.5]] * 4000}), encoding="utf-8")
    assert big.stat().st_size > limit
    plan, err = studio._plan_startup_paths([str(big)])
    assert plan is None and "larger than the {:,}-byte limit".format(limit) in err, err


def test_other_refused_kinds_keep_their_wording(tmp_path):
    """Only a .json gets the new reason; a .toml is still named as a params file (1.3.1 wording)."""
    t = tmp_path / "p.toml"
    t.write_text("a = 1\n", encoding="utf-8")
    plan, err = studio._plan_startup_paths([str(t)])
    assert plan is None and "(params file)" in err


def test_a_file_whose_name_starts_with_a_dash_needs_dash_dash(no_shortcut_side_effects, tmp_path, monkeypatch,
                                                                 capsys):
    """FC-2: `fullseye-studio -weird.png` said only "unknown argument(s)". It now says how to open such a file."""
    _png(tmp_path / "-weird.png")
    monkeypatch.chdir(tmp_path)
    assert studio.main(["-weird.png"]) == 2
    err = capsys.readouterr().err
    assert "unknown argument(s): -weird.png" in err and "./-weird.png" in err and "put -- before it" in err
    # A real unknown option gets no file hint.
    assert studio.main(["--bogus"]) == 2
    assert "put -- before it" not in capsys.readouterr().err
    assert "[--] [FILE ...]" in studio._USAGE


def test_dash_dash_opens_a_file_whose_name_starts_with_a_dash(run_main, tmp_path, monkeypatch):
    run, seen = run_main
    img = _png_sized(tmp_path / "-weird.png", 37, 41, seed=4)
    monkeypatch.chdir(tmp_path)
    rc, win, model = run(["--", "-weird.png"])
    assert rc == 0 and seen["exec"] == 1 and seen["errors"] == []
    assert _same_file(model.input_path, img)


def test_dash_dash_alone_starts_like_no_arguments(run_main):
    run, seen = run_main
    rc, win, model = run(["--"])
    assert rc == 0 and seen["exec"] == 1
    assert not model.input_path and not win._pymode.file


def _no_modal_dialogs(monkeypatch):
    """A modal box offscreen blocks for ever (HO-1); make one fail the test at once instead."""
    from PySide6 import QtWidgets

    def _boom(*_a, **_k):
        raise AssertionError("a modal dialog was opened in an offscreen run")
    monkeypatch.setattr(QtWidgets.QMessageBox, "question", staticmethod(_boom))
    monkeypatch.setattr(QtWidgets.QMessageBox, "exec", _boom)


def test_the_unsaved_program_question_does_not_block_offscreen(monkeypatch):
    """HO-1: `_default_save` had no offscreen escape (unlike `_default_trust`). Offscreen it keeps the program.
    (The pipeline's discard question is left as it was: offscreen it did not block in the Studio tests.)"""
    import studio_pymode
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    _no_modal_dialogs(monkeypatch)
    assert studio_pymode._default_save(None, "Open Python program", "unsaved") == "cancel"


def test_main_says_which_named_file_was_not_opened(run_main, tmp_path, monkeypatch, capsys):
    """HO-1: with an unsaved program left from the last session, `fullseye-studio other.py` stopped for ever offscreen
    on the Save/Discard/Cancel box; on Cancel the named file was dropped without a word (main() threw away the list
    of kinds that failed). Offscreen the box is not shown, the unsaved program stays, and main() says what it did not
    open."""
    import studio_pymode
    from PySide6 import QtCore
    prog = tmp_path / "prog.py"
    prog.write_text("x = 1\n", encoding="utf-8")
    other = tmp_path / "other.py"
    other.write_text("y = 2\n", encoding="utf-8")
    ini = QtCore.QSettings(str(tmp_path / "main.ini"), QtCore.QSettings.IniFormat)
    for k, v in {"start": "last", "mode": "python", "file": str(prog), "buffer": "x = 1\n# edited, not saved\n",
                 "origin": "file"}.items():
        ini.setValue(studio_pymode.SETTINGS_PREFIX + k, v)
    ini.sync()
    del ini
    monkeypatch.setattr(studio_pymode, "SAVE_HOOK", studio_pymode._default_save)
    _no_modal_dialogs(monkeypatch)
    run, seen = run_main
    rc, win, model = run([other])
    assert rc == 0 and seen["exec"] == 1
    if not win._pymode.unsaved():
        pytest.skip("the saved settings did not restore an unsaved program here")
    assert _same_file(win._pymode.file, str(prog))          # the unsaved work is kept on screen
    err = capsys.readouterr().err
    assert "not opened: other.py" in err, err


def test_main_still_opens_a_program_when_nothing_is_unsaved(run_main, tmp_path):
    """The 1.3.1 use that worked must keep working: no unsaved program, the named .py is opened (not run)."""
    run, seen = run_main
    other = tmp_path / "other.py"
    other.write_text("y = 2\n", encoding="utf-8")
    rc, win, model = run([other])
    assert rc == 0 and seen["errors"] == []
    assert _same_file(win._pymode.file, str(other))


def test_open_startup_paths_counts_kept_work_as_not_opened():
    """HO-1: the pipeline door returns None when the user keeps unsaved work; that file was not opened either."""
    class _Win:
        def _open_pipe_path(self, _p):
            return None            # the user kept the unsaved pipeline

        def _open_python_file(self, _p):
            return True

        def _load_image_path(self, _p):
            return False           # refused (the door shows the error)
    plan = {"pipeline": "p.json", "python": "p.py", "image": "i.png"}
    assert studio._open_startup_paths(_Win(), plan) == ["pipeline", "image"]
