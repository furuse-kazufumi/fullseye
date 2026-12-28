# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A jump to any frame gives the picture that reading in order gives, in every container / どの入れ物でも、飛んだ先の絵は順に読んだ絵と同じ。"""
import numpy as np
import pytest

import fullseye_view_video_source as src
from _view_video import film, folder  # noqa: F401 - fixture

cv2 = pytest.importorskip("cv2")
LOOSE = ("-strict", "unofficial")
#: Ending of the file and how ffmpeg writes it / 終わりの名前と作り方。
KINDS = {"a.mp4": ["-c:v", "libx264"], "fragments.mp4": ["-c:v", "libx264", "-movflags", "frag_keyframe+empty_moov"], "a.mov": ["-c:v", "mpeg4"],
         "a.avi": ["-c:v", "mpeg4"], "jpeg.avi": ["-c:v", "mjpeg", *LOOSE], "a.mkv": ["-c:v", "libx264"], "live.mkv": ["-c:v", "libx264", "-f", "matroska", "-live", "1"],
         "a.webm": ["-c:v", "libvpx"], "live.webm": ["-c:v", "libvpx", "-f", "webm", "-live", "1"], "a.mpg": ["-c:v", "mpeg1video"],
         "b.mpg": ["-c:v", "mpeg1video", "-bf", "2"], "a.mpeg": ["-c:v", "mpeg2video"], "b.mpeg": ["-c:v", "mpeg2video", "-bf", "2"],
         "a.ts": ["-c:v", "mpeg2video"], "h264.ts": ["-c:v", "libx264"], "raw.ts": ["-c:v", "libx264", "-f", "h264"], "a.wmv": ["-c:v", "wmv2"],
         "a.flv": ["-c:v", "flv"], "h264.flv": ["-c:v", "libx264"], "a.mjpeg": ["-c:v", "mjpeg", *LOOSE]}


def _in_order(path):
    """All pictures, by OpenCV alone from the first to the last / OpenCV だけで最初から順に読んだ絵。"""
    capture, pictures = cv2.VideoCapture(path, cv2.CAP_FFMPEG), []
    while True:
        good, picture = capture.read()
        if not good:
            return pictures
        pictures.append(cv2.cvtColor(picture, cv2.COLOR_BGR2RGB))


@pytest.mark.parametrize("index", [True, False], ids=["indexed", "quick"])
@pytest.mark.parametrize("count", [1, 6, 130])
@pytest.mark.parametrize("kind", sorted(KINDS))
def test_a_jump_gives_the_frame_that_reading_in_order_gives(folder, kind, count, index):  # noqa: F811
    path = film(str(folder / ("%d_%s" % (count, kind))), count, *KINDS[kind])
    true = _in_order(path)
    assert len(true) == count
    seen = src.CvReader(path, index)
    assert seen.count <= count or not index
    end = min(seen.count, count) - 1                             # the quick look may only estimate the number of frames
    for order in ([end, 0, end // 2], [end // 2, end, 0], [0, end, min(1, end), end // 2, end // 2, end]):
        reader = src.CvReader(path, index)
        for n in order:
            assert np.array_equal(reader.read(n), true[n]), (order, n)
        reader.close()
    seen.close()


@pytest.mark.parametrize("told", [0, -1, 1e18])
def test_a_file_that_does_not_tell_its_number_of_frames(folder, monkeypatch, told):  # noqa: F811
    """One frame is certain; it can be read again and again / 枚数が分からない時は 1 枚。何度読んでも同じ絵。"""
    path = film(str(folder / "untold.mpg"), 6, *KINDS["a.mpg"])
    true, real = _in_order(path), cv2.VideoCapture

    class Silent:
        def __init__(self, *args):
            self.film = real(*args)

        def get(self, what):
            return told if what == cv2.CAP_PROP_FRAME_COUNT else self.film.get(what)

        def __getattr__(self, name):
            return getattr(self.film, name)
    monkeypatch.setattr(cv2, "VideoCapture", Silent)
    reader = src.CvReader(path)
    assert reader.count == 1 and not reader.exact and "constant rate is assumed" in reader.note
    for _ in range(3):
        assert np.array_equal(reader.read(0), true[0])
    with pytest.raises(IndexError, match="frame 1 does not exist"):
        reader.read(1)


def test_going_on_far_does_not_begin_again(folder, monkeypatch):  # noqa: F811
    reader = src.CvReader(film(str(folder / "long.mpg"), 130, *KINDS["a.mpg"]))
    assert not reader.exact and reader.count > 110
    reader.read(0)
    monkeypatch.setattr(reader, "_open", lambda: pytest.fail("the file was opened again"))
    reader.read(reader.count - 1)
