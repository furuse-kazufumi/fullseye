"""16-bit and float pictures are written with and without OpenCV, and another reader finds the same samples.

Without OpenCV, a 16-bit colour PNG ended in a TypeError of Pillow. The table is every extension that can hold deep samples,
1, 3 and 4 channels, uint16 and float input, each with OpenCV present and absent. PNG and TIFF are read by Qt and
PFM by hand, so no writer is checked by its own reader. / 深い標本の書き出しを、cv2 の有無の両方で別の読み手から確かめる。
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from lazy_optional import module_available

ROOT = Path(__file__).resolve().parents[1]
SHAPES = {"grey": (21, 34), "one": (21, 34, 1), "rgb": (21, 34, 3), "rgba": (21, 34, 4)}
KINDS = {"u16": None, "f16": 16, "float": "float"}                     # what goes in -> depth=

WRITER = """
import sys, json
if sys.argv[1] == "absent":
    sys.modules["cv2"] = None
import numpy as np, fullseye as fs
told = {}
for name in json.loads(sys.argv[2]):
    shape, kind, ext = name.split("-")
    try:
        fs.write_image(name + "." + ext, np.load(shape + "-" + kind + ".npy"), depth={"u16": None, "f16": 16, "float": "float"}[kind])
        told[name] = "written"
    except Exception as exc:
        told[name] = type(exc).__name__ + ": " + str(exc)
print(json.dumps(told))
"""


def _picture(shape, kind):
    a = np.random.default_rng(7).random(SHAPES[shape])
    a.reshape(-1)[:2] = 0.0, 1.0
    return np.round(a * 65535).astype(np.uint16) if kind == "u16" else a


def _read(path, kind, channels):
    """Samples of *path* scaled to 0..1, by a reader that shares no code with the writers."""
    if path.suffix == ".pfm":
        data = path.read_bytes()
        head = re.match(rb"(P[Ff])\s+(\d+)\s+(\d+)\s+-1(?:\.0*)?\n", data)
        a = np.frombuffer(data[head.end():], "<f4").reshape(int(head[3]), int(head[2]), 3 if head[1] == b"PF" else 1)[::-1]
    else:
        gui = pytest.importorskip("PySide6.QtGui")
        picture = gui.QImage(str(path))
        assert picture.depth() == {("u16", True): 16, ("u16", False): 64}.get((kind, channels == 1), 128)
        if kind == "u16":
            picture, dtype, scale = picture.convertToFormat(gui.QImage.Format.Format_RGBA64), "<u2", 65535
        else:
            picture, dtype, scale = picture.convertToFormat(gui.QImage.Format.Format_RGBA32FPx4), "<f4", 1
        a = np.frombuffer(picture.constBits(), dtype).reshape(picture.height(), -1, 4)[:, :picture.width(), :channels] / scale
    return a.reshape(a.shape[0], a.shape[1], -1)


@pytest.mark.parametrize("opencv", ["present", "absent"])
def test_every_deep_picture_is_written_and_read_by_another_program(tmp_path, opencv):
    if opencv == "present" and not module_available("cv2"):
        pytest.skip("OpenCV is not installed")
    names = [f"{shape}-{kind}-{ext}" for shape in SHAPES for kind in KINDS for ext in ("png", "tif", "pfm")
             if (kind == "float" and ext != "png") or (kind != "float" and ext != "pfm")]
    assert len(names) == 24
    for shape in SHAPES:
        for kind in KINDS:
            np.save(tmp_path / f"{shape}-{kind}.npy", _picture(shape, kind))
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONUTF8": "1"}
    done = subprocess.run([sys.executable, "-W", "ignore", "-c", WRITER, opencv, json.dumps(names)], cwd=tmp_path, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=300)
    assert done.returncode == 0, done.stderr[-1500:]
    told = json.loads(done.stdout.splitlines()[-1])
    alpha = told.pop("rgba-float-pfm")                                   # PFM has no fourth channel
    assert alpha.startswith("OSError: could not encode .pfm"), alpha
    assert set(told.values()) == {"written"}, told
    for name in told:
        shape, kind, ext = name.split("-")
        want = _picture(shape, kind)
        want = (want / 65535 if kind == "u16" else want).reshape(*SHAPES["grey"], -1)
        # OpenCV may store float RGB in a TIFF as LogLuv, which keeps about 0.3 % of a sample / LogLuv は値を約 0.3 % に丸める
        lossy = opencv == "present" and name == "rgb-float-tif"
        got = _read(tmp_path / f"{name}.{ext}", "float" if kind == "float" else "u16", want.shape[-1])
        assert got.shape == want.shape, name
        assert np.abs(got - want).max() <= (0.02 if lossy else 1e-7 if kind == "float" else 0.5000001 / 65535), name


def test_a_missing_writer_names_what_to_install(tmp_path, monkeypatch):
    import imgio

    monkeypatch.setattr(imgio, "_cv2", lambda: None)
    monkeypatch.setitem(sys.modules, "tifffile", None)
    with pytest.raises(RuntimeError, match=r"fullseye\[opencv\]"):
        imgio.save(str(tmp_path / "a.tif"), _picture("rgb", "u16"))
    assert not (tmp_path / "a.tif").exists()
