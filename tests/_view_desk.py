"""A viewer process of its own for a test file: ``from _view_desk import desk`` and use the fixture. Nothing appears on a screen."""
import os
import shutil
import time

import pytest
from test_show_2026_12_25 import Desk


def until(ready, seconds=10):
    """Let the windows of this process work until ``ready()`` is true: what a timer does has no fixed time on a busy machine."""
    from PySide6 import QtWidgets
    end = time.monotonic() + seconds
    while not ready() and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.002)
    return bool(ready())


@pytest.fixture(scope="module")
def desk():
    pytest.importorskip("PySide6.QtWidgets")
    one = Desk()
    yield one
    gone, left = one.close()
    assert gone, "the viewer process still runs after its owner has ended"
    assert left == [], left


@pytest.fixture(scope="module", autouse=True)
def empty_clipboard():
    """English words; and PySide 6.11 crashes at its end when the clipboard of the platform "offscreen" is full (that of the desktop is
    never touched)."""
    pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtGui

    import fullseye_view_widget
    before, fullseye_view_widget._language = fullseye_view_widget._language, "en"
    yield
    fullseye_view_widget._language = before
    app = QtGui.QGuiApplication.instance()
    if app is not None and app.platformName() == "offscreen":
        app.clipboard().clear()


@pytest.fixture(scope="module")
def ai(desk):
    """The MCP server as an AI client meets it: ``ai.call(tool, **arguments) -> (result, text)``; ``ai.root`` is the open folder."""
    import tempfile
    from pathlib import Path
    from types import SimpleNamespace

    import fullseye_view
    from fullseye.mcp import server
    from fullseye.mcp.catalog import Catalog
    from fullseye.mcp.handles import HandleStore
    catalog, root = Catalog.load(), tempfile.mkdtemp(prefix="fsr")
    server._CLIENT_INFO.clear()
    store = HandleStore(roots=[root])

    def call(tool, **args):
        result = server.call_tool(tool, args, catalog, store)
        return result, result["content"][0]["text"]
    yield SimpleNamespace(server=server, call=call, root=Path(root))
    fullseye_view.bye(server._myself())                          # as at the end of the server
    for name in os.listdir(desk.folder):                         # what the server has put into the folder of this test
        if name.startswith(("fsr", "fullseye-mcp-")):
            shutil.rmtree(os.path.join(desk.folder, name), ignore_errors=True)
