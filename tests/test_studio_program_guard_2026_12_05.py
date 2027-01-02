# -*- coding: utf-8 -*-
"""Studio Program の worker-side ``sys.modules`` GUI escape の回帰試験。"""

import os
from pathlib import Path
import json
import subprocess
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


def _fresh_process(script):
    """Run a probe before this test process can preload the target package; fresh process で初期状態を確かめる。"""
    repo = str(Path(__file__).resolve().parents[1])
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": repo + os.pathsep + env.get("PYTHONPATH", ""),
        "QT_QPA_PLATFORM": "offscreen",
        "FULLSEYE_NO_SHORTCUTS": "1",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMBA_NUM_THREADS": "1",
    })
    completed = subprocess.run(
        [sys.executable, "-c", script], cwd=repo, env=env,
        capture_output=True, text=True, timeout=60,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    assert lines, completed.stderr
    return json.loads(lines[-1])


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

    result = sp.run_program("# python\n" + _SYS_MODULE_DOORS[door], IMG, time_limit_s=10.0)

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
        "marker_seen = vars(sys)['sp1_marker']\n"
        "del sys.sp1_marker\n"
        "m = types.ModuleType('sp1_temp_module')\n"
        "sys.modules['sp1_temp_module'] = m\n"
        "del sys.modules['sp1_temp_module']\n"
        "try:\n    sys.modules = {}\nexcept AttributeError:\n    replacement_refused = True\n",
        IMG,
        time_limit_s=10.0,
    )

    assert result.ok, result.errors
    assert result.values["stdout_type"] == "StringIO"
    assert result.values["marker_seen"] == 1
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


def test_worker_exec_with_fresh_globals_gets_real_sys(monkeypatch):
    """A fresh ``exec`` globals dict is outside the proxy boundary; 新しい exec dict は本物の sys を得る。"""
    monkeypatch.setattr(sp, "GUI_BRIDGE", None)
    _app()
    result = sp.run_program(
        "# python\n"
        "d = {}\n"
        "exec('import sys\\nm = sys.modules\\nsys_type = type(sys).__name__\\nmodules_type = type(m).__name__', d)\n"
        "exec_sys_type = d['sys_type']\n"
        "exec_modules_type = d['modules_type']\n"
        "g = dict(globals())\n"
        "exec('import sys\\nexec_sys_type_2 = type(sys).__name__', g)\n"
        "exec_sys_type_2 = g['exec_sys_type_2']\n",
        IMG,
        time_limit_s=1.0,
    )

    assert result.ok, result.errors
    assert result.values["exec_sys_type"] == "module"
    assert result.values["exec_modules_type"] == "dict"
    assert result.values["exec_sys_type_2"] == "module"


@pytest.mark.parametrize(
    "source",
    [
        "import io, sys\nsys.stdout = io.StringIO()\nbad = sys.modules['PySide6.QtWidgets'].QLabel('worker-created')\n",
        "import sys\nsys.modules = dict(sys.modules)\n",
        "import sys\ndel sys.modules\n",
        "import sys\nbad = vars(sys)['modules']['PySide6.QtWidgets'].QLabel('worker-created')\n",
        "import sys\nbad = sys.__dict__['modules']['PySide6.QtWidgets'].QLabel('worker-created')\n",
        "import sys\nbad = sys.modules.get('PySide6.QtWidgets').QLabel('worker-created')\n",
    ],
    ids=["after-stdout", "replace-modules", "delete-modules", "vars", "dict", "get"],
)
def test_worker_sys_proxy_still_blocks_qt_and_modules_replacement(source, monkeypatch):
    """The narrowed proxy still blocks the unsafe routes; 狭めた代理でも危険な戸は断る。"""
    monkeypatch.setattr(sp, "GUI_BRIDGE", None)
    app = _app()
    before = set(app.allWidgets())

    result = sp.run_program("# python\n" + source, IMG, time_limit_s=10.0)

    assert not result.ok
    assert len(result.errors) == 1
    assert "sys.modules" in result.errors[0] or "Studio does not let a running program import" in result.errors[0]
    assert not (set(app.allWidgets()) - before)


def test_retained_worker_sys_proxy_is_transparent_after_run(monkeypatch):
    """A proxy retained by user code cannot poison the GUI thread after uninstall; 実行後の代理は透明になる。"""
    monkeypatch.setattr(sp, "GUI_BRIDGE", None)
    _app()
    result = sp.run_program("# python\nimport sys\nholder_box = [sys]\n", IMG, time_limit_s=1.0)

    assert result.ok, result.errors
    holder = result.namespace["holder_box"][0]
    assert holder is not sys
    assert holder.modules is sys.modules
    assert holder.modules["PySide6.QtWidgets"] is sys.modules["PySide6.QtWidgets"]


def test_fresh_process_imports_keep_real_sys_for_library_code():
    """Fresh imports of normal packages keep real ``sys``; 未ロードの標準・外部 library import が通る。"""
    payload = _fresh_process(
        "import json, os, sys\n"
        "os.environ['QT_QPA_PLATFORM'] = 'offscreen'\n"
        "import numpy as np\n"
        "import studio_program as sp\n"
        "from PySide6 import QtWidgets\n"
        "sp.GUI_BRIDGE = None\n"
        "QtWidgets.QApplication.instance() or QtWidgets.QApplication([])\n"
        "before = 'multiprocessing' not in sys.modules\n"
        "r = sp.run_program(\"# python\\nimport multiprocessing\\nvalue = multiprocessing.__name__\\n\", np.zeros((4, 4), dtype=np.float32), time_limit_s=2.0)\n"
        "print(json.dumps({'before': before, 'ok': r.ok, 'value': r.values.get('value'), 'errors': r.errors}))\n"
    )
    assert payload["before"] is True
    assert payload["ok"] is True, payload["errors"]
    assert payload["value"] == "multiprocessing"


def test_fresh_process_sklearn_import_keeps_real_sys():
    """A fresh sklearn import is accepted when installed; 未ロード時の sklearn import を確認する。"""
    pytest.importorskip("sklearn")
    payload = _fresh_process(
        "import json, os, sys\n"
        "os.environ['QT_QPA_PLATFORM'] = 'offscreen'\n"
        "import numpy as np\n"
        "import studio_program as sp\n"
        "from PySide6 import QtWidgets\n"
        "sp.GUI_BRIDGE = None\n"
        "QtWidgets.QApplication.instance() or QtWidgets.QApplication([])\n"
        "before = 'multiprocessing' not in sys.modules\n"
        "r = sp.run_program(\"# python\\nfrom sklearn.cluster import KMeans\\nvalue = KMeans.__name__\\n\", np.zeros((4, 4), dtype=np.float32), time_limit_s=20.0)\n"
        "print(json.dumps({'before': before, 'ok': r.ok, 'value': r.values.get('value'), 'errors': r.errors}))\n"
    )
    assert payload["before"] is True
    assert payload["ok"] is True, payload["errors"]
    assert payload["value"] == "KMeans"


def test_fresh_process_matplotlib_library_sys_is_real():
    """Matplotlib loaded by the worker remains usable on the GUI thread; worker import 後も本物の sys を保つ。"""
    pytest.importorskip("matplotlib")
    payload = _fresh_process(
        "import json, os, sys\n"
        "os.environ['QT_QPA_PLATFORM'] = 'offscreen'\n"
        "import numpy as np\n"
        "import studio_program as sp\n"
        "from PySide6 import QtWidgets\n"
        "sp.GUI_BRIDGE = None\n"
        "QtWidgets.QApplication.instance() or QtWidgets.QApplication([])\n"
        "before = 'matplotlib' not in sys.modules\n"
        "r = sp.run_program(\"# python\\nimport matplotlib.pyplot as plt\\nvalue = plt.__name__\\n\", np.zeros((4, 4), dtype=np.float32), time_limit_s=20.0)\n"
        "import matplotlib, matplotlib.cbook as cbook, matplotlib.pyplot as plt\n"
        "framework = cbook._get_running_interactive_framework()\n"
        "cbook_is_real = cbook.sys is sys\n"
        "plt.switch_backend('QtAgg')\n"
        "print(json.dumps({'before': before, 'ok': r.ok, 'value': r.values.get('value'), 'errors': r.errors, 'cbook_is_real': cbook_is_real, 'framework': framework}))\n"
    )
    assert payload["before"] is True
    assert payload["ok"] is True, payload["errors"]
    assert payload["value"] == "matplotlib.pyplot"
    assert payload["cbook_is_real"] is True
