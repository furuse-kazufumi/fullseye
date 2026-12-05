# -*- coding: utf-8 -*-
"""Studio Program の worker-side ``sys.modules`` GUI escape の回帰試験。"""

import os

import numpy as np
import pytest

import studio_program as sp


IMG = np.zeros((8, 8), dtype=np.float32)


def _app():
    """Create the offscreen Qt application used by the worker tests; worker 試験用の Qt を用意する。"""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6 import QtWidgets

    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


_SYS_MODULE_DOORS = {
    "sys.modules": "import sys\nm = sys.modules\nbad = m['PySide6.QtWidgets'].QLabel('worker-created')\n",
    "importlib.import_module": "import importlib\nm = importlib.import_module('sys').modules\n"
                                 "bad = m['PySide6.QtWidgets'].QLabel('worker-created')\n",
    "__import__": "m = __import__('sys').modules\n"
                  "bad = m['PySide6.QtWidgets'].QLabel('worker-created')\n",
    "builtins.__import__": "import builtins\nm = builtins.__import__('sys').modules\n"
                          "bad = m['PySide6.QtWidgets'].QLabel('worker-created')\n",
    "globals().__builtins__": "m = globals()['__builtins__'].__import__('sys').modules\n"
                              "bad = m['PySide6.QtWidgets'].QLabel('worker-created')\n",
}


@pytest.mark.parametrize("door", sorted(_SYS_MODULE_DOORS))
def test_worker_sys_module_routes_reject_loaded_qt(door, monkeypatch):
    """Every reachable sys import route rejects a loaded Qt module before QLabel creation."""
    monkeypatch.setattr(sp, "GUI_BRIDGE", None)
    app = _app()
    before = set(app.allWidgets())

    result = sp.run_program("# python\n" + _SYS_MODULE_DOORS[door], IMG, time_limit_s=1.0)

    assert not result.ok
    assert len(result.errors) == 1
    assert "ImportError: Studio does not let a running program import PySide6.QtWidgets" in result.errors[0]
    assert result.namespace is not None and "bad" not in result.namespace
    assert not (set(app.allWidgets()) - before)


def test_worker_sys_module_still_allows_ordinary_modules(monkeypatch):
    """The restricted mapping preserves ordinary preloaded modules; 普通の module は従来どおり読める。"""
    monkeypatch.setattr(sp, "GUI_BRIDGE", None)
    _app()
    result = sp.run_program("# python\nimport json\nimport sys\n"
                            "same = sys.modules['json'] is json\nvalue = json.loads('{\"ok\": true}')['ok']\n",
                            IMG, time_limit_s=1.0)

    assert result.ok, result.errors
    assert result.values["same"] is True and result.values["value"] is True


def test_gui_thread_sys_module_route_is_unchanged(monkeypatch):
    """A direct Qt program on the GUI thread still receives the real sys module."""
    monkeypatch.setattr(sp, "GUI_BRIDGE", None)
    _app()
    result = sp.run_program("# python\nfrom PySide6 import QtWidgets\nimport sys\n"
                            "bad = sys.modules['PySide6.QtWidgets'].QLabel('gui-thread')\n"
                            "same = bad.thread() is QtWidgets.QApplication.instance().thread()\n",
                            IMG, time_limit_s=1.0)

    try:
        assert result.ok, result.errors
        assert result.values["same"] is True
    finally:
        widget = result.namespace.get("bad") if result.namespace else None
        if widget is not None:
            widget.deleteLater()
