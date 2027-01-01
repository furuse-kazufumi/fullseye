"""The typeface a window test draws with (2027-01-01).

Without fonts Qt draws a box for every letter; with the fonts of a computer the offscreen platform takes the first
family in the alphabet (Agency FB, a very narrow one), which no user sees. A test about the size of words therefore
runs twice: with the boxes, and with Segoe UI, the typeface of Windows."""
import contextlib
import os
import pathlib

import pytest

SEGOE = pathlib.Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "segoeui.ttf"
BOTH = ("boxes", "Segoe UI")


@contextlib.contextmanager
def typeface(app, name):
    from PySide6 import QtGui
    if name == "boxes":
        if QtGui.QFontDatabase.families():
            pytest.skip("this platform has fonts: the letters are not the boxes this case is about")
        yield
        return
    if not SEGOE.is_file():
        pytest.skip("Segoe UI is not installed here (%s)" % SEGOE)
    before, number = app.font(), QtGui.QFontDatabase.addApplicationFont(str(SEGOE))
    try:
        app.setFont(QtGui.QFont("Segoe UI", 9))
        assert QtGui.QFontInfo(app.font()).family() == "Segoe UI"
        yield
    finally:
        app.setFont(before)
        QtGui.QFontDatabase.removeApplicationFont(number)
