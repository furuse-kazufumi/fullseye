"""Moving pictures through the real service, the command line and the MCP server."""
import time

import pytest
from _view_desk import ai, desk  # noqa: F401
from _view_video import folder, number, steady  # noqa: F401

import fullseye_view as V
from clockkit import limit

pytestmark = pytest.mark.usefixtures("desk")


def test_show_command_save_and_close(steady, tmp_path):
    V.show(steady, window="film")
    V.windows("do", "film", what="frame 77")
    V.windows("save", "film", path=str(tmp_path / "x.png"))
    from PIL import Image
    assert number(Image.open(tmp_path / "x.png")) == 77 and number(V.windows("film")) == 77
    with pytest.raises(ValueError, match="does not exist"):
        V.windows("do", "film", what="frame 9999")


def test_new_content_keeps_the_frame(steady):
    V.show(steady, window="film")
    V.windows("do", "film", what="frame 50")
    V.show(steady, window="film", op="sobel_amp")
    told = V.windows("do", "film", what="state")
    assert "Frame 50 " in str(told) and "sobel_amp" in str(told)


def test_a_picture_is_still_a_picture():
    import numpy as np
    V.show(np.zeros((40, 50), np.uint8), window="pic")
    with pytest.raises(ValueError, match="is no command here"):
        V.windows("do", "pic", what="play")


def test_opens_quickly(steady):
    time.sleep(2)                                                # the helper of the warm-up has ended
    start = time.monotonic()
    V.show(steady, window="quick")
    assert time.monotonic() - start < limit(5)


def test_film_as_a_file_and_the_folder_rule(ai):
    import numpy as np
    from _view_video import coded
    np.save(ai.root / "s.npy", np.stack([coded(i) for i in range(12)]))
    result, text = ai.call("fullseye_show", path="s.npy", kind="video", options={"rate": 10})
    assert not result.get("isError") and result["structuredContent"]["window"], text
    result, text = ai.call("fullseye_windows", action="do", window="video", what="loop 2 5")
    assert not result.get("isError"), text
    with pytest.raises(ai.server.ArgError, match="action save"):
        ai.call("fullseye_windows", action="do", window="video", what="save %s" % (ai.root.parent / "x.gif"))
    for name in ("a_%04d.png", "../x.gif"):
        with pytest.raises(ai.server.ArgError):
            ai.call("fullseye_windows", action="save", window="video", path=name)
    ai.call("fullseye_windows", action="save", window="video", path="part.gif")
    end = time.monotonic() + 20
    while True:                                                  # Windows refuses to open a file for some ms after it got its name
        try:
            (ai.root / "part.gif").open("rb").close()
            break
        except (FileNotFoundError, PermissionError):
            if time.monotonic() >= end:
                raise
            time.sleep(0.05)
    from PIL import Image
    with Image.open(ai.root / "part.gif") as film:
        assert film.n_frames == 4
