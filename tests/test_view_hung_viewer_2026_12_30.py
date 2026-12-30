"""A viewer that stands still is ended by the next picture, and a new one shows it."""
import os
import time

import pytest

pytest.importorskip("PySide6")

import fullseye_view as view  # noqa: E402
from test_show_review_2026_12_25 import _halt, _viewer, alone, picture, wait_until  # noqa: E402,F401 - alone is a fixture


@pytest.mark.skipif(os.name != "nt", reason="the pipe with all instances busy belongs to Windows")
def test_the_next_picture_ends_a_viewer_that_stands_still(alone):  # noqa: F811
    assert view.show(picture(), "before.png")["shown"] is True

    def recorded():
        state = view.read_state(view.endpoint())
        epoch = state.get("window_epoch")
        return epoch and any(t["open"] for t in state.get("talks", ())) and view._window_clock(state)[1] == epoch

    assert wait_until(recorded)
    old = _viewer()
    _halt(old, True)
    ended = False
    try:
        with pytest.raises(view.ViewError, match="does not answer"):
            view.windows("main")                                 # takes the free place of the pipe: from now on no call gets through
        start = time.monotonic()
        answer = view.show(picture(), "after.png")
        assert answer["shown"] is True, answer
        ended = True
        assert wait_until(lambda: view.read_state(view.endpoint()).get("pid") not in (None, old))
        assert "after" in str(view.windows()["windows"])
        assert view.ANSWER_SECONDS <= time.monotonic() - start < 90
    finally:
        if not ended:
            _halt(old, False)
