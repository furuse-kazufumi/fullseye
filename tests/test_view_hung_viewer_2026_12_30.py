"""A viewer that stands still is ended by the next picture, and a new one shows it."""
import os
import time

import pytest

pytest.importorskip("PySide6")

import fullseye_view as view  # noqa: E402
from test_show_review_2026_12_25 import _halt, _viewer, alone, picture  # noqa: E402,F401 - alone is a fixture


@pytest.mark.skipif(os.name != "nt", reason="the pipe with all instances busy belongs to Windows")
def test_the_next_picture_ends_a_viewer_that_stands_still(alone):  # noqa: F811
    view.show(picture(), "before.png")
    old = _viewer()
    _halt(old, True)
    ended = False
    try:
        with pytest.raises(view.ViewError, match="does not answer"):
            view.windows("main")                                 # takes the free place of the pipe: from now on no call gets through
        start = time.monotonic()
        view.show(picture(), "after.png")
        ended = True
        assert _viewer() != old
        assert "after" in str(view.windows()["windows"])
        assert time.monotonic() - start < 90
    finally:
        if not ended:
            _halt(old, False)
