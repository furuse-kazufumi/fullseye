"""Qt の描画スコープとエラー通知。 / Qt paint scopes and error reporting."""

import ast
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]


def _unscoped_painters(path):
    source = path.read_text(encoding="utf-8")
    if "QPainter" not in source:
        return []
    tree = ast.parse(source, filename=str(path))
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    names = {"QPainter"}
    names.update(node.asname for node in ast.walk(tree)
                 if isinstance(node, ast.alias) and node.name == "QPainter" and node.asname)
    unsafe = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        if not (isinstance(fn, ast.Name) and fn.id in names
                or isinstance(fn, ast.Attribute) and fn.attr == "QPainter"):
            continue
        holder = parents[node]
        if isinstance(holder, ast.withitem) and holder.context_expr is node:
            if isinstance(parents[holder], ast.With):
                continue
        if isinstance(holder, ast.Tuple):
            assign = parents[holder]
        else:
            assign = holder
        if isinstance(assign, ast.Assign) and len(assign.targets) == 1:
            target = assign.targets[0]
            if isinstance(holder, ast.Tuple) and isinstance(target, ast.Tuple):
                target = target.elts[holder.elts.index(node)]
            if isinstance(target, ast.Name):
                if _ends_in_finally(assign, target.id, parents[assign]):
                    continue
        unsafe.append(node.lineno)
    return unsafe


def _ends_in_finally(assign, name, parent):
    block = next(value for _, value in ast.iter_fields(parent)
                 if isinstance(value, list) and assign in value)
    following = block[block.index(assign) + 1:]
    if not following or not isinstance(following[0], ast.Try):
        return False
    cleanup = following[0].finalbody
    return bool(cleanup and ast.unparse(cleanup[0]) == f"{name}.end()")


def test_product_qpainters_have_a_scope():
    packages = [path.parent for path in ROOT.glob("*/__init__.py")]
    sources = [*ROOT.glob("*.py"), *(file for pkg in packages for file in pkg.rglob("*.py"))]
    unsafe = [f"{path.relative_to(ROOT)}:{line}" for path in sorted(sources)
              for line in _unscoped_painters(path)]
    assert not unsafe, "Use with QPainter or immediately protect it with finally:\n" + "\n".join(unsafe)


def test_failed_sign_restores_the_borrowed_painter():
    pytest.importorskip("PySide6.QtGui")
    from PySide6 import QtCore, QtGui
    from fullseye_view_text import GOOD, draw_sign

    image = QtGui.QImage(32, 32, QtGui.QImage.Format.Format_RGBA8888)
    image.fill(QtCore.Qt.GlobalColor.transparent)
    hint = QtGui.QPainter.RenderHint.Antialiasing
    with QtGui.QPainter(image) as painter:
        painter.setRenderHint(hint, False)
        with pytest.raises(KeyError) as failed:
            draw_sign(painter, QtGui, QtCore, 1, 1, 16, GOOD, SimpleNamespace(states={}))
        assert failed.value.args == (GOOD,)
        assert painter.isActive()
        assert not painter.testRenderHint(hint)


def test_completion_paint_reports_each_error_once_per_view(monkeypatch):
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtCore
    from studio_pyedit_complete import Completion
    from studio_pyedit_qt import _ItemDelegate
    from studio_pyedit_syntax import theme_by_name

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    reports = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, error, _tb: reports.append((kind, str(error))))
    views = [QtWidgets.QListWidget(), QtWidgets.QListWidget()]
    delegate = _ItemDelegate(views[0], lambda: theme_by_name("dark"), 24)
    try:
        for view in views:
            view.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
            view.resize(250, 200)
            view.setItemDelegate(delegate)
            for data in (None, Completion("a", "function"), "invalid", Completion("b", "function")):
                item = QtWidgets.QListWidgetItem(view)
                item.setData(QtCore.Qt.ItemDataRole.UserRole, data)
            view.show()
            app.processEvents()
            for _ in range(3):
                view.viewport().repaint()
        assert reports == [
            (AttributeError, "'NoneType' object has no attribute 'kind'"),
            (AttributeError, "'str' object has no attribute 'kind'"),
        ] * len(views)
    finally:
        for view in views:
            view.close()


def _case(name, QtWidgets, QtGui, QtCore):
    qt = QtWidgets, QtGui, QtCore
    if name == "cube":
        import numpy as np
        from fullseye_view_cube import cube_class

        cube = cube_class(*qt, lambda *_: np.eye(3), lambda _: "#446688", str, str)(None)
        return cube, cube, "_seen"
    if name == "time":
        from fullseye_time_widget import row_class

        row = row_class(*qt)()
        row.resize(240, row.height())
        return row, row, "_places"
    if name == "tour":
        from fullseye_view_tour import tour_class

        window = QtWidgets.QMainWindow()
        window.setCentralWidget(QtWidgets.QWidget())
        window.pane = SimpleNamespace(serial=0, kind="image")
        cls = tour_class(*qt)
        cls.lay = lambda self, redraw=True: True
        tour = cls(window, [("zoom", "Zoom", "Zoom in", "Zoom")], "zoom")
        tour.timer.stop()
        tour.place = [QtCore.QPointF(30, 30)]
        tour.label = QtCore.QRectF(55, 10, 80, 25)
        tour.drawing.resize(160, 80)
        tour.hide()
        return window, tour.drawing, "shadow"
    if name == "studio":
        import numpy as np
        from studio_pyedit_vars_qt import histogram_view_class

        class Counts:
            max = staticmethod(lambda: 3)

            def __len__(self):
                return 3

            def __iter__(self):
                return iter((2, 3, 1))

        histogram = histogram_view_class()(Counts(), np.arange(4), str)
        return histogram, histogram.counts, "max"
    raise ValueError(f"Unknown paint case {name}")


def _child(name):
    import ctypes
    from PySide6 import QtCore, QtGui, QtWidgets
    from fullseye_view_paint import _grab_picture

    if os.name == "nt":
        ctypes.windll.kernel32.SetErrorMode(0x0002)
    app = QtWidgets.QApplication([])
    widget, target, helper = _case(name, QtWidgets, QtGui, QtCore)
    widget.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
    reports, calls = [], []

    def report(kind, error, tb):
        painters = []
        while tb is not None:
            painters.extend(p.isActive() for p in tb.tb_frame.f_locals.values()
                            if isinstance(p, QtGui.QPainter))
            tb = tb.tb_next
        reports.append((kind, str(error), painters))
        print("Reported", kind.__name__, str(error), painters, flush=True)

    def broken(*_args):
        calls.append(None)
        raise RuntimeError("injected paint failure")

    original = getattr(target, helper)
    sys.excepthook = report
    setattr(target, helper, broken)
    widget.show()
    try:
        surface = target if isinstance(target, QtWidgets.QWidget) else widget
        for _ in range(4):
            surface.update()
            app.processEvents()
        assert len(calls) >= 2, calls
        assert reports == [(RuntimeError, "injected paint failure", [False])], reports
        with pytest.raises(RuntimeError, match="injected paint failure") as failure:
            _grab_picture(surface)
        tb = failure.value.__traceback__
        active = []
        while tb is not None:
            active.extend(p.isActive() for p in tb.tb_frame.f_locals.values() if isinstance(p, QtGui.QPainter))
            tb = tb.tb_next
        assert active == [False], active
        assert len(reports) == 1, reports

        setattr(target, helper, original)
        assert not surface.grab().isNull()
        assert len(reports) == 1, reports
        setattr(target, helper, broken)
        surface.grab()
        assert reports == [(RuntimeError, "injected paint failure", [False])] * 2, reports
    finally:
        widget.close()
        widget.deleteLater()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
    print("Closed after paint recovery", flush=True)


@pytest.mark.parametrize("name", ["cube", "time", "tour", "studio"])
def test_failed_paint_cleans_up_and_reports_once_in_a_child(name):
    pytest.importorskip("PySide6.QtWidgets")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(ROOT), "PYTHONUTF8": "1"}
    result = subprocess.run([sys.executable, "-X", "faulthandler", __file__, name],
                            cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, (result.returncode, result.stdout, result.stderr)
    assert "Closed after paint recovery" in result.stdout


def _service_child(endpoint):
    from PySide6 import QtGui
    import fullseye_view_service as service
    import fullseye_view_widget as raster

    original = raster.pane_class

    def make_pane(*qt):
        class FailingRaster(original(*qt)):
            def __init__(self, *args):
                super().__init__(*args)
                self.canvas._draw_background = self._fail

            def _fail(self, *_args):
                kind, message = self.called.split(": ", 1)
                raise {"memory": MemoryError, "key": KeyError, "value": ValueError}[kind](message)

        return FailingRaster

    raster.pane_class = make_pane
    raster.to_clipboard = lambda *_args: print("Wrote clipboard", flush=True)
    QtGui.QGuiApplication.clipboard = staticmethod(lambda: SimpleNamespace(clear=lambda: None))
    service.HIDDEN_SECONDS, service.FIRST_SECONDS = 0.05, 2
    sys.__excepthook__ = lambda kind, error, _tb: print("Paint", kind.__name__, str(error), flush=True)
    return service.serve(endpoint)


@pytest.fixture
def paint_desk(tmp_path):
    pytest.importorskip("PySide6.QtWidgets")
    from test_show_2026_12_25 import Desk
    import fullseye_view as view

    desk = Desk()
    log = tmp_path / "viewer.log"

    def start(endpoint):
        with log.open("w", encoding="utf-8") as stream:
            child = subprocess.Popen([sys.executable, "-X", "faulthandler", __file__, "service", endpoint],
                                     cwd=ROOT, stdout=stream, stderr=stream)
        return desk.watched(child)

    desk.patch.setattr(view, "_start", start)
    yield view, log
    gone, left = desk.close()
    assert gone and not left
    assert desk.codes == [0]


def test_repeated_show_returns_the_paint_failure(paint_desk):
    import numpy as np

    view, log = paint_desk
    image = np.arange(80, dtype=np.uint8).reshape(8, 10)
    for _ in range(2):
        answer = view.show(image, "value: broken picture")
        assert answer["shown"] is False
        assert "picture could not be drawn (ValueError: broken picture)" in str(answer)
    assert log.read_text(encoding="utf-8").count("Paint ValueError broken picture") == 1


def test_visible_copy_save_and_grab_return_the_paint_failure(paint_desk, tmp_path):
    import numpy as np

    view, log = paint_desk
    view.show(np.zeros((8, 10), np.uint8), "value: broken capture")
    with pytest.raises(ValueError, match="broken capture"):
        view.windows("copy", "main", what="visible")
    for path in (tmp_path / "broken.seen.png", tmp_path / "broken.svg"):
        with pytest.raises(ValueError, match="broken capture"):
            view.windows("save", "main", path=str(path))
        assert not path.exists()
    with pytest.raises(ValueError, match="broken capture"):
        view.request({"do": "grab", "owner": view._owner(), "whole": True}, start=False)
    assert "Wrote clipboard" not in log.read_text(encoding="utf-8")


def test_different_paint_errors_each_reach_the_viewer(paint_desk):
    import numpy as np

    view, log = paint_desk
    image = np.arange(80, dtype=np.uint8).reshape(8, 10)
    for kind, error, reason in [
        ("memory", "MemoryError", "same message"),
        ("key", "KeyError", "same message"),
        ("key", "KeyError", "another message"),
        ("memory", "MemoryError", "same message"),
    ]:
        answer = view.show(image, f"{kind}: {reason}")
        assert answer["shown"] is False
        assert f"picture could not be drawn ({error}:" in str(answer) and reason in str(answer)
    assert [line for line in log.read_text(encoding="utf-8").splitlines() if line.startswith("Paint ")] == [
        "Paint MemoryError same message",
        "Paint KeyError 'same message'",
        "Paint KeyError 'another message'",
    ]


if __name__ == "__main__":
    if sys.argv[1] == "service":
        sys.exit(_service_child(sys.argv[2]))
    _child(sys.argv[1])
