"""Readers: the exact frame, its time, and clear words when something is missing."""
import numpy as np
import pytest
from PIL import Image

import fullseye_view_video_model as M
import fullseye_view_video_source as src
from _view_video import VARIABLE, coded, film, number, folder, make, steady, variable  # noqa: E402, F401

ORDER = (0, 1, 2, 119, 60, 59, 61, 100, 3, 41, 40, 39, 118)


def readers(monkeypatch, name):
    if name == "opencv":
        pytest.importorskip("cv2")
        monkeypatch.delenv("FULLSEYE_VIDEO_READER", raising=False)
    else:
        if not src.ffmpeg_program():
            pytest.skip("no ffmpeg")
        monkeypatch.setenv("FULLSEYE_VIDEO_READER", "ffmpeg")


@pytest.mark.parametrize("name", ["opencv", "ffmpeg"])
def test_exact_frames_at_constant_rate(monkeypatch, steady, name):
    readers(monkeypatch, name)
    reader = src.open_source({"sort": "video", "path": steady})
    assert (reader.count, reader.size) == (120, (160, 96)) and [number(reader.read(n)) for n in ORDER] == list(ORDER)
    reader.close()


@pytest.mark.parametrize("name", ["opencv", "ffmpeg"])
def test_exact_frames_and_times_at_variable_rate(monkeypatch, variable, name):
    readers(monkeypatch, name)
    reader = src.open_source({"sort": "video", "path": variable})
    assert reader.count == 120 and [number(reader.read(n)) for n in ORDER] == list(ORDER)
    assert reader.times[60] == pytest.approx((40 + 20 * 3) / 30, abs=1e-3) and reader.times[100] == pytest.approx((160 + 20 * 1.37) / 30, abs=1e-3)
    reader.close()


def test_exact_frames_in_a_file_without_time_table(folder):
    path = film(str(folder / "variable.mkv"), 120, "-vf", VARIABLE, "-fps_mode", "passthrough", "-c:v", "libx264", "-g", "50", "-enc_time_base", "1/90000")
    reader = src.open_source({"sort": "video", "path": path})
    assert reader.count == 120 and [number(reader.read(n)) for n in ORDER] == list(ORDER)
    reader.close()


@pytest.mark.parametrize("name", ["opencv", "ffmpeg"])
def test_rotation_flag(monkeypatch, folder, steady, name):
    import subprocess
    path = str(folder / "phone.mp4")
    if subprocess.run([src.ffmpeg_program() or "false", "-y", "-v", "error", "-display_rotation", "90", "-i", steady, "-c", "copy", path]).returncode:
        pytest.skip("this ffmpeg cannot write the flag")
    readers(monkeypatch, name)
    reader = src.open_source({"sort": "video", "path": path})
    picture = reader.read(37)
    assert reader.size == (96, 160) and picture.shape == (160, 96, 3)
    assert number(np.rot90(picture, -1)) == 37                   # shown 90 degrees counter-clockwise
    reader.close()


@pytest.mark.parametrize("ending", ["gif", "webp", "tif", "png"])
def test_moving_pictures_with_pillow(tmp_path, ending):
    path = str(tmp_path / ("moving." + ending))
    pictures = [Image.fromarray(coded(i)) for i in range(12)]
    more = {} if ending == "tif" else {"duration": [40 * (1 + i % 3) for i in range(12)]}
    pictures[0].save(path, save_all=True, append_images=pictures[1:], **more, **({"lossless": True} if ending == "webp" else {}))
    item = M.pack(path)
    assert item["kind"] == "video" and item["meta"]["frames"] == 12
    reader = src.open_source(item["meta"]["sequence"])
    assert [number(reader.read(n)) for n in (0, 11, 5, 6, 1)] == [0, 11, 5, 6, 1]
    if more:
        assert reader.times[:4] == pytest.approx([0, 0.04, 0.12, 0.24], abs=1e-3)
    reader.close()


def test_folder_in_natural_order(tmp_path):
    for i in range(12):
        Image.fromarray(coded(i)).save(tmp_path / ("shot%d.png" % i))
    reader = src.open_source(M.pack(str(tmp_path))["meta"]["sequence"])
    assert [number(reader.read(n)) for n in range(12)] == list(range(12))
    assert M.pack(str(tmp_path / "shot1*.png"))["meta"]["frames"] == 3


def test_says_what_is_missing(monkeypatch, tmp_path):
    monkeypatch.setenv("FULLSEYE_VIDEO_READER", "none")
    path = tmp_path / "film.mp4"
    path.write_bytes(b"0" * 100)
    with pytest.raises(ValueError, match="opencv"):
        M.pack(str(path))


@pytest.mark.parametrize("value, video, words", [
    ("gone.mp4", None, "no file"), (np.zeros((0, 4, 4)), True, "empty"), (np.zeros((3, 4)), True, "time, height, width"),
    (np.zeros((3, 4, 4, 7)), True, "channels"), (np.array([["a"]]), True, "numbers"), ({"a": 1}, True, "sequence"),
    (np.zeros((3, 4, 4, 3)), {"speed": 20}, "0.1 to 8"), (np.zeros((3, 4, 4, 3)), {"zoom": 2}, "does not know"),
    (np.zeros((3, 4, 4, 3)), {"op": "gaussian a=3"}, "0 to 1"), (np.zeros((3, 4, 4, 3)), {"times": [0, 2, 1]}, "rising"),
    ([np.zeros((3, 4)), np.zeros((4, 4))], True, "one size")])
def test_wrong_input_says_what_was_expected(value, video, words):
    with pytest.raises((ValueError, OSError), match=words):
        M.pack(value, kind="video" if video else None, **(video if isinstance(video, dict) else {}))


def test_damaged_and_empty_files(tmp_path):
    for name, data in (("empty.mp4", b""), ("noise.mp4", bytes(range(256)) * 40), ("text.avi", b"no film")):
        (tmp_path / name).write_bytes(data)
        with pytest.raises(ValueError):
            M.pack(str(tmp_path / name))


def test_one_picture_is_left_to_the_other_kind(tmp_path):
    Image.fromarray(coded(1)).save(tmp_path / "one.png")
    assert M.pack(str(tmp_path / "one.png")) is None and M.pack(np.zeros((5, 5))) is None
    assert M.pack(np.zeros((5, 6, 7))) is None                   # could be a volume; taken with kind="video"
    assert M.pack(np.zeros((5, 6, 7)), kind="video")["meta"]["frames"] == 5
