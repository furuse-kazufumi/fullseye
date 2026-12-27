"""Films: what is written is what was shown, and a number belongs to the frame beside which it stands. Files are read by other programs, too."""
import io
import os
import re
import subprocess
import threading

import numpy as np
import pytest
from PIL import Image

import fullseye_view_video_model as M
import fullseye_view_video_source as src
import fullseye_view_video_work as work
from _view_video import coded, film, folder, make, number, variable  # noqa: E402, F401

STARTS = [0.0, 0.04, 0.24, 0.28]
SHADES = (15, 51, 105, 190)


def shades(values=SHADES, size=(32, 48), kind=np.uint8):
    return np.stack([np.full(size, v, kind) for v in values])


def export(reader, path, function=None, **more):
    host = work.Host(reader, function)
    try:
        return host.handle({"do": "export", "first": 0, "last": reader.count - 1, "path": str(path), "low": 0, "high": 255, "steps": bool(function), **more})[0]
    finally:
        host.close()


def packets(path):
    """Starts and end of the frames as ffmpeg finds them in a file."""
    program = src.ffmpeg_program()
    if not program:
        pytest.skip("no ffmpeg")
    text = subprocess.run([program, "-v", "error", "-i", str(path), "-map", "0:v:0", "-c", "copy", "-f", "framecrc", "-"], stdout=subprocess.PIPE).stdout.decode()
    up, down = map(int, re.search(r"#tb 0: (\d+)/(\d+)", text).groups())
    lines = [[int(v) for v in line.split(",")[1:4]] for line in text.splitlines() if line[:1] != "#"]
    return [pts * up / down for _dts, pts, _length in lines], (lines[-1][1] + lines[-1][2]) * up / down


# -- exports: numbers ------------------------------------------------------------------- #
@pytest.mark.parametrize("ending", ["npy", "tif"])
@pytest.mark.parametrize("kinds, values, expected", [
    ("u1 u2 u1", (10, 1000, 20), "u2"), ("u1 i2 u2", (200, -7, 60000), "i4"), ("? u1 f4", (1, 77, -0.25), "f4"), ("u4 f8 i8", (4000000000, 0.1, -2**52), "f8")])
def test_frames_of_several_types_keep_their_numbers(tmp_path, ending, kinds, values, expected):
    paths = []
    for n, (kind, value) in enumerate(zip(kinds.split(), values)):
        paths.append(tmp_path / ("in%d.npy" % n))
        np.save(paths[-1], np.full((9, 13), value, kind))
    path = tmp_path / ("out." + ending)
    export(src.FilesReader([str(p) for p in paths]), path)
    if ending == "tif":
        got = pytest.importorskip("tifffile").imread(path)
    else:
        got = np.load(path)
    assert got.shape == (3, 9, 13) and got.dtype == np.dtype(expected)
    assert [got[i, 4, 5] for i in range(3)] == [np.float32(v) if v == 0.1 and ending == "tif" else v for v in values]
    assert len(os.listdir(tmp_path)) == 4                        # nothing else is left behind


@pytest.mark.parametrize("ending", ["npy", "tif"])
def test_numbers_that_no_type_holds_are_refused_and_the_old_file_stays(tmp_path, ending):
    for n, frame in enumerate((np.full((4, 5), 2**63 + 1, np.uint64), np.full((4, 5), -1, np.int64))):
        np.save(tmp_path / ("%d.npy" % n), frame)
    path = tmp_path / ("out." + ending)
    path.write_bytes(b"before")
    with pytest.raises(ValueError, match="no type"):
        export(src.FilesReader([str(tmp_path / "0.npy"), str(tmp_path / "1.npy")]), path)
    assert path.read_bytes() == b"before" and len(os.listdir(tmp_path)) == 3


@pytest.mark.parametrize("kind", ["?", "u1", "u2", "u4", "u8", "i1", "i2", "i4", "i8", "f2", "f4", "f8"])
@pytest.mark.parametrize("shape", [(3, 11, 21), (2, 11, 21, 3), (2, 11, 21, 4), (1, 5, 7)])
def test_tiff_holds_every_number(tmp_path, kind, shape):
    tifffile = pytest.importorskip("tifffile")
    rng = np.random.default_rng(3)
    if kind == "?":
        stack = rng.random(shape) > 0.5
    elif kind[0] == "f":
        stack = (rng.random(shape) * 100 - 50).astype(kind)
    else:
        limits = np.iinfo(kind)
        stack = rng.integers(limits.min, limits.max, shape, kind, endpoint=True)
    path = tmp_path / "a.tif"
    with open(path, "wb") as file:
        work._write_tiff(file, stack, len(stack))
    with tifffile.TiffFile(path) as file:
        got = np.stack([page.asarray() for page in file.pages])
    assert np.array_equal(got, stack) and (got.dtype == stack.dtype or kind == "?")
    if kind in ("?", "u1", "u2", "i4", "f4") and (len(shape) == 3 or kind == "u1"):
        with Image.open(path) as im:                             # Pillow, page by page
            assert im.n_frames == len(stack)
            im.seek(im.n_frames - 1)
            assert np.array_equal(np.asarray(im), stack[-1].astype(np.asarray(im).dtype))
    cv2 = pytest.importorskip("cv2")
    if kind in ("u1", "u2", "f4", "f8") and len(shape) == 3:
        _good, pages = cv2.imreadmulti(str(path), flags=cv2.IMREAD_UNCHANGED)
        assert np.array_equal(np.stack(pages), stack)


@pytest.mark.parametrize("stack", [
    np.arange(120, dtype=np.uint16).reshape(2, 4, 5, 3) * 500, np.arange(160, dtype=np.uint16).reshape(2, 4, 5, 4) * 400, np.arange(40, dtype=np.int64).reshape(2, 4, 5) - 9,
    np.arange(40, dtype=np.uint32).reshape(2, 4, 5) + 4294967200, np.linspace(-3, 5, 40).reshape(2, 4, 5), np.arange(40).reshape(2, 4, 5) % 3 == 0, np.arange(40, dtype=np.uint16).reshape(2, 4, 5) * 1600],
    ids=["colour", "transparent", "labels", "uint32", "float64", "bool", "uint16"])
def test_a_written_tiff_is_read_back_by_the_window(tmp_path, stack):
    if stack.ndim == 4:
        pytest.importorskip("cv2")
    note = export(src.ArrayReader(stack), tmp_path / "a.tif")["note"]
    reader = src.open_source(M.pack(str(tmp_path / "a.tif"))["meta"]["sequence"])
    for n in (1, 0):
        assert np.array_equal(reader.read(n), stack[n].astype(np.float32) if stack.dtype == np.float64 else stack[n])
    assert ("float32" in note) == (stack.dtype == np.float64)
    reader.close()


def test_a_large_tiff_is_written_with_wide_places():
    tifffile = pytest.importorskip("tifffile")
    space, picture = io.BytesIO(), np.arange(12, dtype=np.uint16).reshape(3, 4)
    work._write_tiff(space, [picture, picture + 1], 1 << 40)      # as if this many pages would follow
    with tifffile.TiffFile(io.BytesIO(space.getvalue())) as file:
        assert file.is_bigtiff and np.array_equal(file.asarray(), np.stack([picture, picture + 1]))


def test_depth_in_single_frames_and_numbered_files(make, tmp_path):
    tifffile = pytest.importorskip("tifffile")
    cv2 = pytest.importorskip("cv2")
    rng = np.random.default_rng(1)
    grey, colour, real = rng.integers(0, 65536, (2, 20, 30), np.uint16), rng.integers(0, 65536, (2, 20, 30, 3), np.uint16), rng.random((2, 20, 30))
    export(src.ArrayReader(grey), tmp_path / "g_%03d.png")
    assert np.array_equal(np.asarray(Image.open(tmp_path / "g_001.png")), grey[1])
    export(src.ArrayReader(colour), tmp_path / "c_%d.png")
    assert np.array_equal(cv2.imread(str(tmp_path / "c_1.png"), cv2.IMREAD_UNCHANGED)[..., ::-1], colour[1])
    for name, stack in (("c", colour), ("r", real.astype(np.float32)), ("i", grey.astype(np.int64) - 40000)):
        model = make(stack)
        model.wait()
        model.save(str(tmp_path / (name + ".tif")))
        assert np.array_equal(tifffile.imread(tmp_path / (name + ".tif")), stack[0])


def test_numbered_files_are_replaced_together_or_not_at_all(tmp_path):
    def last_fails(picture):
        if picture[0, 0] == SHADES[-1]:
            raise RuntimeError("no such luck")
        return picture
    folder = tmp_path / "100%d here"                             # a sign in the folder is no number
    folder.mkdir()
    (folder / "a_0000.png").write_bytes(b"before")
    with pytest.raises(RuntimeError):
        export(src.ArrayReader(shades()), folder / "a_%04d.png", last_fails)
    assert os.listdir(folder) == ["a_0000.png"] and (folder / "a_0000.png").read_bytes() == b"before"
    export(src.ArrayReader(shades()), folder / "a_%04d.png")
    assert [int(np.asarray(Image.open(folder / ("a_%04d.png" % n)))[0, 0]) for n in range(4)] == list(SHADES)


def test_a_result_that_changes_its_size_is_refused(tmp_path):
    def shrinking(picture):
        return picture[:4] if picture[0, 0] == SHADES[2] else picture
    for ending in ("npy", "mp4"):
        if ending == "mp4":
            pytest.importorskip("cv2")
        with pytest.raises(ValueError, match="holds one size"):
            export(src.ArrayReader(shades()), tmp_path / ("a." + ending), shrinking)
    assert not os.listdir(tmp_path)


# -- exports: times ---------------------------------------------------------------------- #
THIRTIETH = 1001 / 30000


@pytest.mark.parametrize("starts, end", [
    (STARTS, 0.32), ([0, 0.5, 0.51, 2.0], None), ([0, THIRTIETH, 5 * THIRTIETH, 6 * THIRTIETH], 7 * THIRTIETH), ([0, 1 / 30, 2 / 30, 3 / 30], 4 / 30),
    ([0, 1 / 7, 2 / 3, 5000.1], None), ([0, 0.001, 0.002, 0.003], 0.004)],
    ids=["variable", "long", "ntsc", "constant", "hours", "fast"])
def test_mp4_keeps_the_times(tmp_path, starts, end):
    pytest.importorskip("cv2")
    path, given = tmp_path / "a.mp4", src.ArrayReader(shades(), times=starts)
    if end:
        assert given.duration == pytest.approx(end)
    export(given, path)
    found = src.mp4_index(str(path))
    assert found["times"] == pytest.approx(starts, abs=5e-4) and found["duration"] == pytest.approx(given.duration, abs=5e-4)
    pts, last = packets(path)
    assert pts == pytest.approx(starts, abs=5e-4) and last == pytest.approx(given.duration, abs=5e-4)
    reader = src.open_source({"sort": "video", "path": str(path)})
    assert [reader.read(n).mean() for n in (3, 0, 2, 1)] == pytest.approx([SHADES[n] for n in (3, 0, 2, 1)], abs=4)
    reader.close()


@pytest.mark.parametrize("ending, unit", [("gif", 0.01), ("webp", 0.001)])
def test_gif_and_webp_keep_the_times_without_growing_error(tmp_path, ending, unit):
    path, count = tmp_path / ("a." + ending), 61
    note = export(src.ArrayReader(np.stack([coded(n) for n in range(count)]), rate=30), path)["note"]
    ends = []
    with Image.open(path) as im:
        for n in range(im.n_frames):
            im.seek(n)
            im.load()
            ends.append(im.info["duration"] / 1000)
    assert len(ends) == count and np.cumsum(ends) == pytest.approx(np.arange(1, count + 1) / 30, abs=0.51 * unit) and not note


def test_a_gif_says_when_it_cannot_be_fast_enough(tmp_path):
    assert "10 times slower" in export(src.ArrayReader(np.stack([coded(n) for n in range(40)]), rate=1000), tmp_path / "a.gif")["note"]


def test_avi_has_one_rate(tmp_path):
    pytest.importorskip("cv2")
    with pytest.raises(ValueError, match="constant rate.*mp4"):
        export(src.ArrayReader(shades(), times=STARTS), tmp_path / "a.avi")
    assert not os.listdir(tmp_path)
    export(src.ArrayReader(shades(), times=[0, 0.033, 0.067, 0.1]), tmp_path / "a.avi")      # 30 per second in whole milliseconds
    assert packets(tmp_path / "a.avi")[0] == pytest.approx([0, 1 / 30, 2 / 30, 3 / 30], abs=2e-3)


def test_the_marked_part_of_a_result_of_another_size(make, tmp_path):
    picture = np.arange(2 * 40 * 60).reshape(2, 40, 60).astype(np.uint16)
    model = make(picture, function=lambda p: p.repeat(2, 0).repeat(2, 1))
    model.set_point((10, 4, 20, 8))
    model.wait()
    model.save(str(tmp_path / "one.tif"))
    export(src.ArrayReader(picture), tmp_path / "all.npy", lambda p: p.repeat(2, 0).repeat(2, 1), area=(10, 4, 20, 8))
    right = picture[:, 4:12, 10:30].repeat(2, 1).repeat(2, 2)
    assert np.array_equal(np.load(tmp_path / "all.npy"), right)
    assert np.array_equal(pytest.importorskip("tifffile").imread(tmp_path / "one.tif"), right[0])


# -- readers ----------------------------------------------------------------------------- #
@pytest.mark.parametrize("poster", [True, False])
def test_the_poster_of_an_animated_png_is_no_frame(tmp_path, poster):
    path, pictures = tmp_path / "a.png", [Image.fromarray(coded(n)) for n in (9, 1, 2, 3)]
    pictures[0].save(path, save_all=True, append_images=pictures[1:], default_image=poster, duration=[40, 200, 80] if poster else [10, 40, 200, 80])
    reader = src.open_source(M.pack(str(path))["meta"]["sequence"])
    first = [] if poster else [9]
    assert [number(reader.read(n)) for n in range(reader.count)] == first + [1, 2, 3]
    assert number(reader.read(0)) == (first + [1])[0] and number(reader.read(reader.count - 1)) == 3
    assert reader.times == pytest.approx([0, 0.04, 0.24] if poster else [0, 0.01, 0.05, 0.25]) and reader.duration == pytest.approx(0.32 if poster else 0.33)
    reader.close()


@pytest.mark.parametrize("name", ["opencv", "ffmpeg"])
@pytest.mark.parametrize("more", [(), ("-bf", "2"), ("-bf", "0", "-use_editlist", "0")], ids=["plain", "reordered", "no edit list"])
def test_the_last_frame_of_an_mp4_may_be_long(monkeypatch, tmp_path, name, more):
    """Three frames of 0.1 s; the last one stays for 0.7 s."""
    if name == "opencv":
        pytest.importorskip("cv2")
    monkeypatch.setenv("FULLSEYE_VIDEO_READER", name)
    path = film(str(tmp_path / "a.mp4"), 4, "-c:v", "libx264", *more, rate=10)
    data = bytearray(open(path, "rb").read())
    if "0" not in more:
        assert src.mp4_index(path)["duration"] == pytest.approx(0.4, abs=2e-3)
        return
    steps = src._child(data, (0, len(data)), b"moov", b"trak", b"mdia", b"minf", b"stbl", b"stts")
    assert int.from_bytes(data[steps[0] + 4:steps[0] + 8], "big") == 1
    data = bytes(data)
    starts = np.array([0, 0.1, 0.2, 0.3, 1.0])
    table = src._movie_table(path)
    if not data.endswith(table):
        pytest.skip("this ffmpeg writes the table elsewhere")
    work._set_times(path, starts)
    reader = src.open_source({"sort": "video", "path": path})
    assert reader.times == pytest.approx(starts[:4]) and reader.duration == pytest.approx(1.0)
    reader.close()


def test_an_edit_list_that_ends_before_the_last_frame_does(tmp_path):
    path = film(str(tmp_path / "a.mp4"), 30, "-c:v", "libx264", "-bf", "2")
    whole = src.mp4_index(path)
    assert whole["duration"] == pytest.approx(1.0, abs=2e-3) and len(whole["times"]) == 30
    data = bytearray(open(path, "rb").read())
    edits = src._child(data, (0, len(data)), b"moov", b"trak", b"edts", b"elst")
    data[edits[0] + 8:edits[0] + 12] = (980).to_bytes(4, "big")  # milliseconds: the last frame is cut to 13
    open(path, "wb").write(data)
    assert src.mp4_index(path)["duration"] == pytest.approx(0.98, abs=1e-3)


def test_files_and_pages_take_the_given_times(make, tmp_path):
    paths = []
    for n in range(3):
        paths.append(str(tmp_path / ("f%d.png" % n)))
        Image.fromarray(coded(n)).save(paths[-1])
    pages = str(tmp_path / "pages.tif")
    Image.open(paths[0]).save(pages, save_all=True, append_images=[Image.open(p) for p in paths[1:]])
    for value in (paths, pages):
        model = make(value, times=[5, 5.04, 5.24], frame="0.1s", marks={"0.25s": "late"})
        assert model.wait().n == 1 and model.times == pytest.approx([0, 0.04, 0.24]) and model.marks == {2: "late"}
        for wrong in ([0, 1], [0, 2, 1], [0, 1, np.nan]):
            with pytest.raises(ValueError, match="times needs 3 rising"):
                M.pack(value, kind="video", times=wrong)


def test_a_film_has_its_own_times(variable):
    with pytest.raises(ValueError, match="its own times"):
        M.pack(variable, kind="video", times=[0, 1, 2])


def test_a_mask_made_smaller_is_as_grey_as_its_white_part():
    mask = np.zeros((40, 60), bool)
    mask[::2, ::2] = True
    host = work.Host(src.ArrayReader(mask[None]))
    small = host.handle({"do": "frame", "n": 0, "low": 0.0, "high": 1.0, "sizes": [(30, 20), (60, 40)]})[1]
    host.close()
    assert np.all(small[0] == 64) and np.array_equal(small[1], mask * np.uint8(255))
    assert np.all(src.eight_bit(src.resized(mask, (30, 20)), *src.value_range(mask)) == 64)


@pytest.mark.parametrize("kind", ["u1", "u2", "u4", "u8", "i1", "i2", "i4", "i8"])
def test_difference_of_whole_numbers(kind):
    limits = np.iinfo(kind)
    a, b = np.full((4, 6), limits.max, kind), np.full((4, 6), limits.min, kind)
    b[0] = limits.max - 1                                        # small beside huge: float64 alone would lose it
    exact = (18 * (int(limits.max) - int(limits.min)) + 6) / 24
    assert src.difference(a, b) == src.difference(b, a) == pytest.approx(exact, rel=1e-15)
    assert src.difference(b[:1], a[:1]) == 1


def test_difference_of_other_types():
    assert src.difference(np.array([[True, False]]), np.array([[False, False]])) == 0.5
    assert src.difference(np.full((2, 2), 1000, np.uint16), np.full((2, 2), 10, np.uint8)) == 990
    assert src.difference(np.full((2, 2), 10, np.uint8), np.full((2, 2), 1000, np.uint16)) == 990
    assert src.difference(np.full((2, 2), 0.5), np.full((2, 2), 2.0)) == 1.5


# -- the window --------------------------------------------------------------------------- #
class Gated(M.Model):
    """Frame *held* is read only when the test says so."""

    def __init__(self, held, function=None):
        self.held, self.asked, self.go_on = held, threading.Event(), threading.Event()
        super().__init__(function=function)

    def _scout_loop(self):
        return None

    def _read(self, host, job):
        if job["n"] == self.held and job["exact"]:
            self.asked.set()
            assert self.go_on.wait(60)
        return super()._read(host, job)


@pytest.fixture
def gated():
    models = []

    def gated(held, function=None, **options):
        models.append(Gated(held, function))
        models[0].load(M.pack(shades(), kind="video", **options))
        models[0].wait()
        return models[0]
    yield gated
    for model in models:
        model.go_on.set()
        model.close()


def test_numbers_of_the_frame_before_a_jump_are_not_given_for_the_new_one(gated, tmp_path):
    model = gated(2, lambda picture: float(picture.mean()), curve="value")
    assert model.describe()["number"] == 15 and "picture_of" not in model.describe() and model.values(3, 3)
    model.go(2)
    assert model.asked.wait(60)
    facts = model.describe()
    assert facts["frame"] == 2 and "number" not in facts and "curve" not in facts and facts["picture_of"] == 0
    assert "returns" not in model.sentence() and "still that of frame 0" in model.sentence() and model.values(3, 3) == {}
    for name in ("a.svg", "a.report.png", "a.png"):
        with pytest.raises(ValueError, match="not ready"):
            model.save(str(tmp_path / name))
    assert model.mark(text="here") == 2                          # the position: where the jump ends
    model.go_on.set()
    model.wait()
    facts = model.describe()
    assert facts["number"] == 105 and "picture_of" not in facts and model.values(3, 3) == {"original": "105"} and "returns 105" in model.sentence()


def test_a_failure_belongs_to_its_frame(gated):
    def bad(picture):
        if picture[0, 0] == SHADES[0]:
            raise RuntimeError("no such luck")
        return picture
    model = gated(2, bad)
    assert "failed" in model.describe()
    model.go(2)
    assert model.asked.wait(60) and "failed" not in model.describe() and "fails" not in model.sentence()


def test_play_from_the_end_shows_the_first_frame(gated):
    model = gated(-1, rate=1)
    model.go(-1)
    model.wait()
    with model.c:
        model.play()
        assert (model.n, model.frame.n, model.dropped_now()) == (0, 3, 0) and "picture_of" in model.describe()
        assert model._next_job()["n"] == 0
    model.pause()
    model.go(1)
    model.wait()
    with model.c:                                                # the picture is there: it is not read again
        model.play()
        assert model._next_job()["n"] == 2


def test_every_frame_is_shown_or_counted_after_a_jump_while_playing(gated):
    model = gated(-1, rate=2, speed=8)
    for start in (-1, 0):
        model.go(start)
        model.wait()
        model.play()
        shown = []
        while model.playing:
            if model.tick() and model.playing:
                shown.append(model.frame.n)
        first = 0 if start else 1                                # frame 0 was on the screen before
        model.wait()
        assert shown == sorted(set(shown)) and set(shown) <= set(range(first, 4))
        assert len(set(shown) | {3}) + model.dropped == 4 - first
        assert shown[:1] == [first] or model.dropped


def test_places_given_as_times_wait_for_the_times_of_the_file(make, variable):
    model = make(variable, frame="2.0s", marks={"2.0s": "event", 7: "seven", "1.4s": ""}, loop=["1.0s", "3s"])
    assert not model.ready_file or model.n == 46
    assert model.wait().n == 46 and number(model.frame.original) == 46
    assert model.marks == {46: "event", 7: "seven", 40: ""} and model.loop == (30, 56)


def test_commands_before_the_file_is_open(make, variable):
    class Slow(M.Model):
        go_on = threading.Event()

        def _read_loop(self):
            assert self.go_on.wait(60)
            return super()._read_loop()
    model = Slow()
    try:
        model.load(M.pack(variable, kind="video"))
        model.command("time 2.0")
        model.command("mark there")
        model.command("mark 1.4s")
        model.command("mark 3s")
        model.command("unmark 3s")
        with pytest.raises(ValueError, match="time goes from"):
            model.command("time 5000")
        model.go_on.set()
        assert model.wait().n == 46 and model.marks == {46: "there", 40: ""}
        model.go(3)
        assert model.wait().n == 3
    finally:
        model.go_on.set()
        model.close()


def test_times_beyond_the_estimate_of_a_slow_gif(make, tmp_path):
    path = str(tmp_path / "a.gif")
    pictures = [Image.fromarray(coded(n)) for n in range(4)]
    pictures[0].save(path, save_all=True, append_images=pictures[1:], duration=[1000, 1000, 1000, 1000])
    model = make(path, frame="2.5s", marks=["3.5s", "9s"])       # until the file is read a picture is taken to last 0.1 s
    assert model.wait().n == 2 and model.marks == {3: ""} and "no mark at 9 s" in model.said[0][1]
    with pytest.raises(ValueError, match="time goes from"):
        model.go("9s")


@pytest.mark.parametrize("shape", [(4, 8), (8, 4), (20, 20), (10, 10), (30, 10), (7, 3)])
def test_a_result_is_read_where_it_is_drawn(make, shape):
    result = np.arange(shape[0] * shape[1], dtype=np.uint16).reshape(shape)
    model = make(np.zeros((2, 10, 10), np.uint8), function=lambda picture: result.copy())
    model.wait()
    left, top, wide, high = src._fitted((10, 10), shape)
    assert (left, top) == pytest.approx(((10 - wide) / 2, (10 - high) / 2)) and max(wide, high) == pytest.approx(10)
    for y in range(10):
        for x in range(10):
            row, column = np.floor(((y + 0.5 - top) / high * shape[0], (x + 0.5 - left) / wide * shape[1]) + np.full(2, 1e-9)).astype(int)
            inside = 0 <= row < shape[0] and 0 <= column < shape[1]
            assert model.values(x, y).get("result") == (str(result[row, column]) if inside else None), (x, y)
    if shape == (20, 20):                                        # four pixels of the result under one of the original
        assert [model.values(3, 4, at)["result"] for at in ((3.2, 4.2), (3.7, 4.2), (3.2, 4.7))] == [str(result[8, 6]), str(result[8, 7]), str(result[9, 6])]


@pytest.mark.parametrize("shape", [(4, 8), (9, 3), (16, 16)])
def test_the_drawn_result_and_the_number_under_the_mouse_agree(shape):
    """Every place of the panel: the grey that is drawn there is the number that is read there; beside the result there is neither."""
    pytest.importorskip("PySide6")
    pytest.importorskip("studio_theme")
    from PySide6 import QtCore, QtGui, QtWidgets
    import time

    import fullseye_view_video_pane as P
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    values = np.random.default_rng(5).permutation(256)[:shape[0] * shape[1]].reshape(shape).astype(np.uint8)
    pane = P.pane_class(QtWidgets, QtGui, QtCore)()
    try:
        pane.model.function = lambda picture: values.copy()
        pane.resize(700, 620)
        pane.show()
        pane.set_content(M.pack(np.zeros((2, 8, 8), np.uint8), kind="video", show="result"), 1)
        end = time.monotonic() + 60
        while not pane.model.complete() and time.monotonic() < end:
            app.processEvents()
            time.sleep(0.002)
        canvas, room = pane.canvas, pane.canvas.rooms()[0][1]
        picture, seen, ground, beside = canvas.grab().toImage(), set(), set(), 0
        scale = pane.model.pixel_scale() / canvas.devicePixelRatioF()
        step = scale * 8 / max(shape) / 4                        # a quarter of a pixel of the result
        for y in np.arange(room.y() + step / 2, room.bottom(), step):
            for x in np.arange(room.x() + step / 2, room.right(), step):
                canvas.point_at(QtCore.QPointF(x, y))
                if canvas.cursor is None:
                    continue
                ratio = canvas.devicePixelRatioF()
                read = pane.model.values(*canvas.cursor, canvas.exact).get("result")
                around = {picture.pixelColor(int((x + dx) * ratio), int((y + dy) * ratio)).getRgb()[:3] for dx in (-1.5, 1.5) for dy in (-1.5, 1.5)}
                if len(around) > 1:                              # on an edge between two pixels
                    continue
                colour = around.pop()
                if read is None:
                    beside += 1
                    ground.add(colour)
                else:
                    seen.add(int(read))
                    assert colour == (int(read),) * 3, (x, y)
        assert seen == set(values.ravel().tolist()) and bool(beside) == (shape[0] != shape[1]) and len(ground) <= 1
    finally:
        pane.release()
        pane.close()
        pane.deleteLater()
        app.processEvents()
