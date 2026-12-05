"""SP3 回帰試験 / SP3 regression tests for Studio value and program safety."""

import time

import pytest
from PySide6 import QtCore, QtWidgets

import studio_program as sp
import studio_pyedit_values as V
import studio_pyedit_vars_qt as VQ


def _app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_value_menu_does_not_read_a_user_object_class(monkeypatch):
    """右クリックは利用者値の ``__class__`` を読まない / The menu must not read user ``__class__``."""
    class Hostile:
        reads = 0

        @property
        def __class__(self):
            type(self).reads += 1
            raise RuntimeError("hostile __class__ was read")

    _app()
    value = Hostile()
    tree = VQ.ValueTree(V.DictSource({"bad": value}))
    tree.set_roots([("bad", value, (("name", "bad"),))])
    item = tree.topLevelItem(0)
    tree.itemAt = lambda _pos: item

    class Menu:
        def __init__(self, *_args):
            pass

        def addAction(self, *_args):
            return Action()

        def addSeparator(self):
            return None

        def addMenu(self, *_args):
            return self

        def exec(self, *_args):
            return None

    class Action:
        def setData(self, *_args):
            return self

        def data(self):
            return None

    monkeypatch.setattr(VQ.QtWidgets, "QMenu", Menu)

    tree._menu(QtCore.QPoint(1, 1))

    assert Hostile.reads == 0


def test_watch_re_evaluation_is_single_flight_and_coalesced():
    """再評価要求は直列化する / A repeated request must not overlap or duplicate the queued run."""
    _app()
    state = {"active": 0, "maximum": 0, "count": 0}

    def effect():
        state["active"] += 1
        state["maximum"] = max(state["maximum"], state["active"])
        state["count"] += 1
        time.sleep(0.15)
        state["active"] -= 1
        return state["count"]

    panel = VQ.WatchPanel({"effect": effect}, async_eval=True, timeout_s=2.0)
    assert panel.add_expression("effect()")
    panel.table.setCurrentCell(0, 0)
    panel.evaluate_again()
    panel.evaluate_again()

    assert panel.wait_idle(3.0)
    assert state == {"active": 0, "maximum": 1, "count": 2}


@pytest.mark.parametrize("knob", ("a", "b"))
def test_python_to_hdev_rejects_a_positional_and_keyword_knob(knob):
    """変換も実行系と同じ重複拒否をする / Conversion must reject duplicate knobs like execution."""
    positional = "0.2" if knob == "a" else "0.2, 0.4"
    source = "img = gaussian(img, %s, %s=0.3)\n" % (positional, knob)

    converted, errors = sp.python_to_hdev(source)

    assert converted == ""
    assert errors and "%s given twice" % knob in errors[0]
    assert any(p.code == "duplicate_argument" and p.severity == "error"
               for p in sp.check_program(source, syntax=sp.SYNTAX_PYTHON))
    with pytest.raises(ValueError, match="given twice"):
        sp.export_python_script(source)


def test_python_to_hdev_rejects_more_than_two_positional_knobs():
    """変換は余分なつまみを捨てない / Conversion must not silently drop extra knobs."""
    converted, errors = sp.python_to_hdev("img = gaussian(img, 0.2, 0.3, 0.4)\n")

    assert converted == ""
    assert errors and "at most 2 knobs" in errors[0]
