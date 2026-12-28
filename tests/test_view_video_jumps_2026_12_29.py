# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""A jump to any frame gives the picture that reading in order gives, in every container / どの入れ物でも、飛んだ先の絵は順に読んだ絵と同じ。"""
import numpy as np
import pytest

import fullseye_view_video_source as src
from _view_video import VARIABLE, film, folder, number  # noqa: F401 - fixture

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


#: Films whose frames come at uneven times, or whose first frame is not at 0 / 間隔が不ぞろいの動画と、0 から始まらない動画。
UNEVEN = ["-vf", VARIABLE, "-fps_mode", "passthrough", "-enc_time_base", "1/90000"]
TIMED = {**{"uneven." + name: [*UNEVEN, *KINDS[name]] for name in ("a.mp4", "fragments.mp4", "a.mkv", "a.webm", "h264.ts", "h264.flv")},
         "uneven.a.mov": [*UNEVEN, *KINDS["a.mp4"]],
         **{"late." + name: ["-output_ts_offset", "7.5", *KINDS[name]] for name in ("a.mp4", "a.mov", "a.mkv", "a.webm", "live.mkv", "h264.ts", "a.mpg", "h264.flv")},
         **{"long." + name: ["-g", "120", "-bf", "3", *KINDS[name]] for name in ("a.mp4", "a.mov", "a.mkv", "h264.ts", "b.mpeg", "a.avi")}}
READERS = {"opencv": src.CvReader, "ffmpeg": src.FfmpegReader}


@pytest.mark.parametrize("reader, index", [("opencv", True), ("opencv", False), ("ffmpeg", True)], ids=["opencv", "opencv, quick", "ffmpeg"])
@pytest.mark.parametrize("count", [1, 6, 130])
@pytest.mark.parametrize("kind", sorted({**KINDS, **TIMED}))
def test_a_jump_gives_the_frame_that_reading_in_order_gives(folder, kind, count, reader, index):  # noqa: F811
    """Every frame carries its own number / どのコマにも、その番号が絵で書いてある。"""
    path = folder / ("%d_%s" % (count, kind))
    if not path.exists():
        film(str(path), count, *{**KINDS, **TIMED}[kind])
    true = _in_order(str(path))
    assert [number(p) for p in true] == list(range(count))
    seen = READERS[reader](str(path), index)
    seen.close()
    assert seen.count <= count or not index
    end = min(seen.count, count) - 1                             # the quick look may only estimate the number of frames
    for order in ([end, 0, end // 2], [end // 2, end, 0], [0, end, min(1, end), end // 2, end // 2, end], [end * 3 // 4, end // 4, end]):
        one = READERS[reader](str(path), index)
        for n in order:
            picture = one.read(n)
            assert number(picture) == n, (order, n)
            assert reader == "ffmpeg" or np.array_equal(picture, true[n])
        one.close()


#: Containers in which ffmpeg jumps / ffmpeg が飛んで読む入れ物。
JUMPS = {**{k: KINDS[k] for k in ("a.mp4", "a.mov", "a.mkv", "a.webm", "fragments.mp4")}, "uneven.mp4": [*UNEVEN, *KINDS["a.mp4"]], "uneven.mkv": [*UNEVEN, *KINDS["a.mkv"]],
         "no_edit_list.mp4": [*KINDS["a.mp4"], "-use_editlist", "0"], "open.mkv": [*KINDS["a.mkv"], "-x264-params", "keyint=20:open-gop=1:bframes=3"]}


@pytest.mark.parametrize("kind", sorted(JUMPS))
def test_ffmpeg_jumps_to_the_frames_around_a_key_frame(folder, kind):  # noqa: F811
    reader = src.FfmpegReader(film(str(folder / ("quick_" + kind)), 130, "-g", "20", *JUMPS[kind]))
    for n in (*range(121, 117, -1), 101, 100, 99, 61, 60, 59, 58, 41, 40, 39, 38, 19, 18, 17, 1, 0):
        assert number(reader.read(n)) == n
        reader.close()
    reader.read(120)
    assert reader.jumped                                         # not all the frames from the beginning
    reader.close()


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


@pytest.mark.parametrize("reader", sorted(READERS))
def test_after_a_stop_on_the_way_the_picture_is_the_right_one(folder, reader):  # noqa: F811
    one = READERS[reader](film(str(folder / ("stop_%s.ts" % reader)), 60, *KINDS["h264.ts"]))
    assert number(one.read(5)) == 5
    asked = iter([False, False, True])
    with pytest.raises(src.Cancelled):
        one.read(20, lambda: next(asked))
    for n in (6, 7, 8, 5, 20):
        assert number(one.read(n)) == n
    one.close()
