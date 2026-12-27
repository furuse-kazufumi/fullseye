"""The SimpleITK operators survive pictures without pixels, of one pixel and of one row. Run in another process: a fault ends it."""
from __future__ import annotations

import json
import os
import subprocess
import sys

import pytest

pytest.importorskip("SimpleITK")

import ops  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMES = sorted(name for name in ops.RT if name.startswith("xsitk_"))
CODE = """
import json, sys, warnings
import numpy as np
import api
warnings.simplefilter("ignore")
shape = tuple(json.loads(sys.argv[1]))
picture = np.random.default_rng(0).random(shape)
for name in sys.argv[2:]:
    for a in (0.0, 0.5, 1.0):
        for b in (0.0, 1.0):
            assert np.shape(api.apply(picture, name, a, b)) == shape, name
    if 0 in shape:
        try:
            api.apply(picture, name, on_error="raise")
        except ValueError as e:
            assert "empty input" in str(e)
        else:
            raise AssertionError(name + " took an empty picture")
    print("done", name, flush=True)
"""


def test_the_family_is_there():
    assert len(NAMES) >= 14


@pytest.mark.parametrize("shape", [(0, 0), (0, 5), (5, 0), (1, 1), (1, 40), (40, 1), (2, 2)], ids=str)
def test_no_process_ends(shape):
    env = dict(os.environ, PYTHONPATH=ROOT + os.pathsep + os.environ.get("PYTHONPATH", ""))
    for _ in range(3 if 0 in shape else 1):                      # the fault came in two of three runs
        run = subprocess.run([sys.executable, "-c", CODE, json.dumps(shape), *NAMES], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", env=env, cwd=ROOT, timeout=300)
        assert run.returncode == 0, (run.returncode, run.stdout[-200:], run.stderr[-800:])
        assert run.stdout.count("done") == len(NAMES)
