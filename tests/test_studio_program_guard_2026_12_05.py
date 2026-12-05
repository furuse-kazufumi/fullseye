# -*- coding: utf-8 -*-
"""Studio Program の worker-side ``sys.modules`` GUI escape の回帰試験。"""

import os
import sys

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


def test_worker_sys_attributes_delegate_and_are_restored(monkeypatch):
    """Worker ``sys`` attributes remain usable and the process state is restored."""
    monkeypatch.setattr(sp, "GUI_BRIDGE", None)
    _app()
    before_stdout = sys.stdout
    result = sp.run_program(
        "# python\nimport io, sys, types\n"
        "sys.stdout = io.StringIO()\n"
        "stdout_type = type(sys.stdout).__name__\n"
        "sys.sp1_marker = 1\n"
        "del sys.sp1_marker\n"
        "m = types.ModuleType('sp1_temp_module')\n"
        "sys.modules['sp1_temp_module'] = m\n"
        "del sys.modules['sp1_temp_module']\n"
        "try:\n    sys.modules = {}\nexcept AttributeError:\n    replacement_refused = True\n",
        IMG,
        time_limit_s=1.0,
    )

    assert result.ok, result.errors
    assert result.values["stdout_type"] == "StringIO"
    assert result.values["replacement_refused"] is True
    assert result.namespace["sys"] is sys
    assert sys.stdout is before_stdout
    assert not hasattr(sys, "sp1_marker")


def test_program_imported_library_keeps_real_sys(tmp_path, monkeypatch):
    """A library imported by a Program gets real ``sys`` and can update its module table."""
    monkeypatch.setattr(sp, "GUI_BRIDGE", None)
    _app()
    marker = "sp1_library_marker"
    (tmp_path / "sp1_probe_library.py").write_text(
        "import sys\n"
        "MODULE_SYS_TYPE = type(sys).__name__\n"
        "def register():\n"
        "    sys.modules['sp1_library_marker'] = object()\n",
        encoding="utf-8",
    )
    try:
        result = sp.run_program(
            "# python\nimport sp1_probe_library as lib\n"
            "library_sys_type = lib.MODULE_SYS_TYPE\n"
            "library_sys_is_real = lib.sys is __import__('os').sys\n"
            "lib.register()\n",
            IMG,
            filename=str(tmp_path / "main.py"),
            time_limit_s=1.0,
        )
        assert result.ok, result.errors
        assert result.values["library_sys_type"] == "module"
        assert result.values["library_sys_is_real"] is True
        assert result.namespace["lib"].sys is sys
    finally:
        sys.modules.pop(marker, None)
