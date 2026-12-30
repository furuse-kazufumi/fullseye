"""The Python blocks of README.md run as they are written. / README の Python の囲みは、書いてあるとおりに動く。

A block that begins with nothing but its imports is copied into a file and run in a new process, with every warning an
error. A block that works on the reader's own data (a stereo pair, a clip, a parameter file) cannot make that data in a
few lines; ``NEEDS`` names it, says why, and gives the test a small stand-in. A new block that is in neither state fails.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

#: first line of code after the imports -> (why the block does not stand alone, code that gives it its data)
NEEDS = {
    'p   = fullseye.load_params("rig.toml")': (
        "reads the parameter file and the picture of the reader's own camera",
        """
import fullseye, numpy as np
from pathlib import Path
Path("rig.toml").write_text("[camera]\\nfx = 800.0\\nfy = 800.0\\ncx = 32.0\\ncy = 24.0\\ndist = [-0.1, 0.0, 0.0, 0.0, 0.0]\\n")
img = np.random.default_rng(0).random((48, 64))
"""),
    "disp  = fs.disparity_map(left, right, max_disp=16)": (
        "works on a stereo pair, the calibration of the two cameras and a cloud in world coordinates",
        """
import numpy as np
rng = np.random.default_rng(0)
left = rng.random((48, 96)); right = np.roll(left, -6, axis=1)
f, B = 100.0, 0.1
world_pts = np.c_[rng.random((4000, 2)) * 2.0, rng.random(4000) * 0.02]
frame = np.full((48, 96), 0.1); frame[10:30, 20:50] = 0.9
"""),
    'frames = fs.read_frames("clip.mp4", gray=True, step=2)': (
        "reads a clip of the reader; the stand-in is a GIF, so that no video codec is needed",
        """
import fullseye as fs, numpy as np
from PIL import Image
rng = np.random.default_rng(0); still = (rng.random((32, 40)) * 255).astype(np.uint8)
Image.fromarray(still).save("clip.gif", save_all=True, append_images=[Image.fromarray(np.roll(still, k, 1)) for k in range(1, 5)])
"""),
}


def _blocks():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    return re.findall(r"^```python\n(.*?)^```", text, re.M | re.S)


def _first(block):
    """The first line of code that is not an import, without its comment. / import でない最初の行(注を除く)。"""
    lines = (line.split("  #")[0].rstrip() for line in block.splitlines())
    return next(line for line in lines if line and not line.startswith(("import ", "from ", "#")))


def _run(code, folder):
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONUTF8": "1", "OPENBLAS_NUM_THREADS": "1", "QT_QPA_PLATFORM": "offscreen"}
    (folder / "block.py").write_text(code + "\nimport fullseye\nassert not fullseye.fallbacks(), fullseye.fallbacks()\n", encoding="utf-8")
    return subprocess.run([sys.executable, "-W", "error", "block.py"], cwd=folder, env=env, capture_output=True, text=True,
                          encoding="utf-8", timeout=300)


def test_the_blocks_are_found_and_every_exception_is_still_there():
    firsts = [_first(b) for b in _blocks()]
    assert len(firsts) >= 4 and len(set(firsts)) == len(firsts)
    assert set(NEEDS) < set(firsts), "NEEDS names a block that README.md does not have"
    alone = [b for b in _blocks() if _first(b) not in NEEDS]
    assert len(alone) == 1 and "fullseye.apply(frame" in alone[0], "the quickstart no longer stands alone"


@pytest.mark.parametrize("number", range(len(_blocks())))
def test_a_block_runs_without_a_warning(number, tmp_path):
    block = _blocks()[number]
    why, data = NEEDS.get(_first(block), ("", ""))
    if "clip" in why:
        pytest.importorskip("PIL")
        block = block.replace("clip.mp4", "clip.gif")
    done = _run(data + block, tmp_path)
    assert done.returncode == 0, "%s\n%s" % (block, done.stderr[-1500:])
    assert done.stderr == "", done.stderr[-1500:]
