"""Small sequences in which every frame carries its own number as bits, so that a test can read which frame it really got."""
import subprocess

import numpy as np
import pytest

import fullseye_view_video_model as M
import fullseye_view_video_source as src


def coded(n, height=96, width=160):
    """A picture with the bits of *n* as white and black fields in the upper half."""
    picture, side = np.full((height, width, 3), 60, np.uint8), width // 16
    for i in range(16):
        picture[:height // 2, i * side:(i + 1) * side] = 255 if n >> i & 1 else 0
    return picture


def number(picture):
    """The number in a picture of :func:`coded`."""
    grey = np.asarray(picture)
    grey = grey[..., :3].mean(-1) if grey.ndim == 3 else grey
    height, width = grey.shape
    return sum(1 << i for i in range(16) if grey[height // 4, int((i + 0.5) * width / 16)] > 127)


def film(path, count, *more, rate=30, size=(96, 160), before=()):
    program = src.ffmpeg_program()
    if not program:
        pytest.skip("this test makes its film with ffmpeg")
    run = subprocess.Popen([program, "-y", "-v", "error", *before, "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % size[::-1], "-r", str(rate), "-i", "-",
                            *more, "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)
    for i in range(count):
        run.stdin.write(coded(i, *size).tobytes())
    run.stdin.close()
    if run.wait():
        pytest.skip("this ffmpeg cannot make the film")
    return path


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    return tmp_path_factory.mktemp("films")


@pytest.fixture(scope="module")
def steady(folder):
    return film(str(folder / "steady.mp4"), 120, "-c:v", "libx264", "-g", "40")


VARIABLE = "settb=1/90000,setpts='if(lt(N,40),N,if(lt(N,80),40+(N-40)*3,160+(N-80)*1.37))/30/TB'"


@pytest.fixture(scope="module")
def variable(folder):
    return film(str(folder / "variable.mp4"), 120, "-vf", VARIABLE, "-fps_mode", "passthrough", "-c:v", "libx264", "-g", "50", "-video_track_timescale", "90000",
                "-enc_time_base", "1/90000")


@pytest.fixture
def stack():
    """60 frames (time, height, width, 3)."""
    return np.stack([coded(i) for i in range(60)])


@pytest.fixture
def make():
    """Model from anything that pack() takes; everything is closed after the test."""
    models = []

    def make(value, function=None, **options):
        model = M.Model(function=function)
        models.append(model)
        model.load(M.pack(value, kind="video", **options))
        return model
    yield make
    for model in models:
        model.close()
