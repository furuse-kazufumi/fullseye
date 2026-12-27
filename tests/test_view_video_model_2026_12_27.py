"""The model without a window: everything the mouse can do, numbers, sentences, files."""
import csv
import io
import os
import time
import xml.etree.ElementTree as ET

import numpy as np
import pytest
from PIL import Image

import fullseye_view_video_model as M
import fullseye_view_video_source as src
from _view_video import coded, number, folder, make, stack, steady, variable  # noqa: E402, F401
from clockkit import limit


def until(ready, seconds=limit(20)):
    """Wait for ``ready``. The clock is that of this loop: a round counts at most 0.05 s, however long the machine did something else meanwhile."""
    spent, before = 0.0, time.monotonic()
    while not ready():
        now = time.monotonic()
        spent, before = spent + min(now - before, 0.05), now
        assert spent < seconds, "not in time"
        time.sleep(0.005)


def play(model, seconds, enough=lambda shown: True):
    """The frames shown in ``seconds``, and longer until there are ``enough``: a busy machine shows fewer."""
    end = time.monotonic() + seconds
    shown = []
    while time.monotonic() < end or not enough(shown) and time.monotonic() < end + 20:
        if model.tick():
            shown.append(model.frame.n)
        time.sleep(0.002)
    return shown


def test_jump_by_frame_and_time(make, variable):
    model = make(variable)
    model.wait()
    for ask, n in (("frame 77", 77), ("time 2.0", 46), ("time 0:01.0", 30), ("end", 119), ("start", 0), ("step 5", 5), ("step -2", 3), ("frame -1", 119)):
        model.command(ask)
        assert model.wait().n == n and number(model.frame.original) == n
    assert model.variable() and "variable" in model.sentence()


@pytest.mark.parametrize("text", ["", "fly", "frame 5000", "frame x", "time 9:99:99", "speed 9", "loop 3 3", "curve nose", "curve result", "show left", "op nosuch_op_x",
                                  "unmark 3", "next", "save /nowhere/x.png", "save x.docx"])
def test_wrong_commands_are_refused(make, stack, text):
    model = make(stack)
    model.wait()
    with pytest.raises((ValueError, OSError)) as told:
        model.command(text)
        if text.startswith("op"):                                # known only to the helper process: told on the frame
            until(lambda: model.frame.failed)
            raise ValueError(model.frame.failed)
    assert len(str(told.value)) > 10


def test_play_drops_frames_and_never_waits(make, stack):
    def slow(picture):
        time.sleep(0.15)
        return picture[..., 0]
    model = make(np.tile(stack, (20, 1, 1, 1)), **{"rate": 30}, function=slow)    # 40 seconds: a pause does not reach the end
    model.wait()
    start = time.monotonic()
    model.play()
    shown = play(model, 1.5, lambda shown: len(shown) >= 3)
    seconds = time.monotonic() - start
    behind = seconds * 30 - model.n
    assert shown == sorted(shown) and 3 <= len(shown) <= seconds / 0.15 + 2
    assert model.dropped_now() > 20 and behind < limit(12)              # late by one computation at most, not by all of them
    assert "dropped" in model.sentence() and model.describe()["dropped"] > 20
    model.pause()
    assert model.wait().n == model.n and model.frame.exact


@pytest.mark.parametrize("speed", [0.1, 1, 8])
def test_speed(make, stack, speed):
    model = make(stack, **{"rate": 10, "speed": speed, "loop": [0, 59]})
    model.wait()
    model.play()
    until(lambda: model.playing)
    play(model, 0.3)
    start = time.perf_counter()                                  # one reading for both: nothing can come between
    first = model._virtual(start)
    play(model, 0.5)
    now = time.perf_counter()
    assert (model._virtual(now) - first) / (now - start) == pytest.approx(speed, rel=0.05)


def test_loop_stays_between_its_marks(make, stack):
    model = make(stack, **{"rate": 100, "loop": [20, 30], "play": True})
    until(lambda: model.playing)

    def rounds(shown):
        return sum(b < a for a, b in zip(shown, shown[1:]))

    shown = play(model, 0.6, lambda shown: rounds(shown) >= 2)
    assert set(shown) <= set(range(20, 31)) and rounds(shown) >= 2
    model.pause()
    model.go(25)
    model.loop_from()
    model.loop_to(28)
    assert model.loop == (25, 28) and model.looping
    model.clear_loop()
    assert model.loop is None


def test_end_of_the_sequence_stops(make, stack):
    model = make(stack, **{"rate": 200, "play": True})
    until(lambda: model.tick() and False or model.n == 59 and not model.playing)
    assert model.wait().n == 59
    model.play()                                                 # again from the beginning
    assert model.n < 59


def test_marks(make, stack):
    model = make(stack, **{"marks": {10: "first", 40: ""}})
    assert model.command("mark 25 door opens") and model.marks == {10: "first", 25: "door opens", 40: ""}
    model.command("next"), model.command("next")
    assert model.n == 25
    model.command("previous")
    assert model.n == 10
    model.command("unmark 10")
    model.command("unmark all")
    assert not model.marks


def test_curves_have_the_right_numbers(make, stack):
    model = make(stack, **{"curve": "mean"})
    until(lambda: model.coverage() == 60)
    assert model.curves["mean"][33] == pytest.approx(stack[33].mean(), rel=0.01)
    model.set_curve("difference")
    until(lambda: model.coverage() >= 59)
    assert model.curves["difference"][9] == pytest.approx(np.abs(stack[9].astype(float) - stack[8]).mean(), rel=0.02)


def test_objects_are_counted(make):
    stack = np.zeros((8, 60, 200), np.uint8)
    for n in range(8):
        for i in range(n):
            stack[n, 20:35, 10 + 25 * i:20 + 25 * i] = 220
    model = make(stack, **{"curve": "objects"})
    until(lambda: model.coverage() == 8)
    assert list(model.curves["objects"][1:]) == list(range(1, 8))


def test_processing_with_fullseye_is_applied_to_the_frame(make, stack):
    fullseye = pytest.importorskip("fullseye")
    model = make(stack, **{"op": "gaussian a=0.3 | threshold a=0.5", "curve": "result"})
    result = model.wait(60).result
    grey = src.grey(stack[0]).astype(float) / 255
    ours = fullseye.apply(fullseye.apply(grey, "gaussian", 0.3, 0.5), "threshold", 0.5, 0.5)
    assert result.shape == (96, 160) and np.mean((result > 0.5) == (np.asarray(ours) > 0.5)) > 0.99
    model.command("op none")
    assert model.wait().result is None and model.curve == "mean" and model.panels() == ["original"]


def test_a_processing_that_fails_or_returns_a_number(make, stack):
    def bad(picture):
        if number(picture) == 3:
            raise RuntimeError("no such luck")
        return float(picture.mean())
    model = make(stack, **{"curve": "value"}, function=bad)
    assert model.wait().number == pytest.approx(stack[0].mean()) and "returns" in model.sentence()
    model.go(3)
    assert "no such luck" in model.wait().failed and "fails" in model.sentence()
    with pytest.raises(ValueError, match="no such luck"):
        model.save("never.png")
    model.go(4)
    assert model.wait().failed in (None, "")


@pytest.mark.parametrize("array", [
    np.full((4, 20, 30), np.nan), np.zeros((4, 20, 30), bool), np.arange(2400, dtype=np.uint16).reshape(4, 20, 30) * 20,
    np.where(np.arange(2400).reshape(4, 20, 30) % 7, 1e30, np.inf), np.zeros((1, 1, 1)), np.zeros((3, 8, 8, 4), np.uint8), np.zeros((3, 8, 8, 1), np.float16), np.full((3, 8, 8), 1.7e308), np.array([-1.7e308, 1.7e308] * 6).reshape(3, 2, 2)],
    ids=["nan", "bool", "uint16", "huge", "one pixel", "rgba", "float16", "largest", "widest"])
def test_unusual_arrays(make, array):
    model = make(array)
    model.wait()
    model.set_panel(300, 200)
    assert model.sentence() and model.values(0, 0)["original"] and model.describe()["frames"] == len(array)


def test_numbers_of_the_original_are_kept(make):
    stack = (np.arange(4 * 20 * 30) * 20).astype(np.uint16).reshape(4, 20, 30)
    model = make(stack, **{"frame": 2})
    model.wait()
    assert model.values(7, 5) == {"original": str(stack[2, 5, 7])} and model.values(99, 0) == {}


def test_zoom_and_drag(make, stack):
    model = make(stack)
    model.set_panel(320, 240)
    assert model.view()["mode"] == "fit" and model.pixel_scale() == 2
    before = model.picture_point(200, 90)
    model.zoom(3, (200, 90))
    assert model.picture_point(200, 90) == pytest.approx(before)
    x = model.visible()[0]
    model.drag(-30, 0)
    assert model.visible()[0] == pytest.approx(x + 5)
    model.set_view(area=(10, 10, 40, 30))
    assert model.view()["area"] == [10, 10, 40, 30]
    model.set_view("1:1", at=(80, 40))
    assert model.pixel_scale() == 1
    with pytest.raises(ValueError):
        model.set_view(area=(500, 500, 10, 10))


def test_zoom_of_the_time(make, stack):
    model = make(stack, **{"rate": 10})
    model.wait()
    model.zoom_time(4, 3.0)
    start, end = model.axis()
    assert end - start == pytest.approx(1.5) and start == pytest.approx(3 - 3 / 4)
    model.move_time(100)
    assert model.axis()[1] == pytest.approx(6.0)
    model.go(0)
    model.follow()
    assert model.axis()[0] == 0


def test_new_content_keeps_what_makes_sense(make, stack):
    model = make(stack, **{"marks": [10, 50], "loop": [5, 20], "frame": 12})
    model.wait()
    model.set_panel(320, 240)
    model.set_view(area=(10, 10, 40, 30))
    model.load(M.pack(255 - stack[:30], kind="video"))
    model.wait()
    assert model.n == 12 and list(model.marks) == [10] and model.loop == (5, 20) and model.view()["area"] == [10, 10, 40, 30]
    assert number(255 - model.frame.original) == 12
    model.load(M.pack(np.zeros((5, 20, 20), np.uint8), kind="video"))
    assert (model.n, model.marks, model.loop, model.mode) == (0, {}, None, "fit")


def test_the_same_file_written_anew(make, tmp_path):
    path = str(tmp_path / "stack.npy")
    np.save(path, np.stack([coded(i) for i in range(20)]))
    model = make(path)
    model.go(7)
    assert number(model.wait().original) == 7
    np.save(path, np.stack([coded(i + 100) for i in range(20)]))
    os.utime(path, ns=(1, 1))
    model.load(M.pack(path))
    assert number(model.wait().original) == 107


def test_save_a_frame_and_a_part_of_it(make, stack, tmp_path):
    model = make(stack, **{"frame": 9})
    model.wait()
    model.save(str(tmp_path / "a.png"))
    assert np.array_equal(np.asarray(Image.open(tmp_path / "a.png")), stack[9])
    model.set_point((16, 8, 40, 20))
    model.save(str(tmp_path / "b.tif"))
    assert np.array_equal(np.asarray(Image.open(tmp_path / "b.tif")), stack[9, 8:28, 16:56])


def test_sixteen_bits_are_saved_as_they_are(make, tmp_path):
    stack = (np.arange(3 * 20 * 30) * 30).astype(np.uint16).reshape(3, 20, 30)
    model = make(stack, **{"frame": 1})
    model.wait()
    model.save(str(tmp_path / "a.png"))
    assert np.array_equal(np.asarray(Image.open(tmp_path / "a.png")), stack[1])


@pytest.mark.parametrize("name", ["part.gif", "part.npy", "part_%04d.png", "part.tif", "part.webp", "part.mp4"])
def test_save_a_part_of_the_sequence(make, stack, tmp_path, name):
    if name.endswith("mp4"):
        pytest.importorskip("cv2")
    model = make(stack, **{"loop": [10, 19], "rate": 20})
    model.wait()
    if name.endswith((".tif", ".webp")):
        model.save_part(str(tmp_path / name))
    else:
        model.save(str(tmp_path / name))
    until(lambda: not model.saving)
    assert model.said[-1][0] == "saved: %s", model.said
    paths = sorted(tmp_path.iterdir())
    item = M.pack([str(p) for p in paths]) if "%" in name else M.pack(str(paths[0]))
    reader = src.open_source(item["meta"]["sequence"])
    assert reader.count == 10 and [number(reader.read(n)) for n in (0, 4, 9)] == [10, 14, 19]
    reader.close()


def test_csv_svg_and_png(make, stack, tmp_path):
    model = make(stack, **{"curve": "mean", "marks": {4: "event, <big>"}, "rate": 10})
    until(lambda: model.coverage() == 60)
    model.wait()
    rows = list(csv.reader(io.StringIO(model.to_csv())))
    assert rows[0] == ["frame", "seconds", "mean", "mark"] and len(rows) == 61 and rows[5][3] == "event, <big>" and float(rows[11][1]) == 1.0
    model.report(str(tmp_path / "r.svg"))
    model.report(str(tmp_path / "r.png"))
    model.save(str(tmp_path / "c.csv"))
    assert ET.parse(tmp_path / "r.svg").getroot().tag.endswith("svg") and Image.open(tmp_path / "r.png").size[0] >= 1200
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".fullseye")]


def test_close_ends_everything_while_a_frame_is_computed(make, steady):
    model = make(steady, **{"op": "median a=1", "curve": "mean"})
    until(lambda: model.ready_file)
    model.play()
    play(model, 0.3)
    threads, helpers = list(model.threads), [h.process for h in model.hosts if hasattr(h, "process")]
    assert helpers
    start = time.monotonic()
    model.close()
    assert time.monotonic() - start < limit(0.5)
    until(lambda: not any(t.is_alive() for t in threads) and all(p.poll() is not None for p in helpers), 2)


def test_the_helper_dies_and_the_window_lives(make, steady):
    model = make(steady)
    model.wait()
    for host in list(model.hosts):
        host.process.kill()
    time.sleep(0.1)
    for n in (50, 51, 90):
        model.go(n)
        try:
            model.wait()
        except ValueError:
            pytest.fail(model.error)
    assert number(model.frame.original) == 90


def test_empty_model():
    model = M.Model()
    assert model.sentence() == "The window is empty." and model.describe() == {} and model.tick() is False
    with pytest.raises(ValueError):
        model.play()
    model.close()


def test_times_as_text():
    assert M.clock_text(3723.4567) == "1:02:03.457" and M.clock_text(59.9996) == "1:00.000"
    assert (M.seconds_of("1:02.5"), M.seconds_of("12.5s"), M.seconds_of("1:00:01"), M.seconds_of("x")) == (62.5, 12.5, 3601, None)


def test_something_is_always_shown_also_when_frames_take_longer_than_they_last(make, stack):
    def slow(picture):
        time.sleep(0.2)
        return picture
    model = make(stack, **{"rate": 30, "speed": 8, "loop": [0, 59]}, function=slow)
    model.wait()
    model.play()
    assert len(play(model, 3.0, lambda shown: len(shown) >= 5)) >= 5 and model.dropped_now() > 500


def test_the_plan_for_high_speed_does_not_run_away_to_the_end():
    model = M.Model()                                            # two hours at 30 per second, key frames every 60, decoding slower than speed 8
    model.count, model.times, model.duration, model.keys = 216000, np.arange(216000) / 30, 7200.0, np.arange(0, 216000, 60)
    model.speed, model.next_seq, model.read_last = 8.0, 3001, 3000
    model.costs["read"].append(0.03), model.costs["pass"].append((10, 0.1)), model.costs["jump"].append(0.4)
    assert 3096 <= model._reachable(100.0) <= 3240
    model.close()
