# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Standard-install colour and first-run gates / OpenCV 無しの色 op・入門例の門。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

import backends_color as color


ROOT = Path(__file__).resolve().parents[1]


def _isolated_env(tmp_path: Path) -> dict[str, str]:
    """Keep example/CLI state inside the test directory / 利用者 profile に触れない。"""
    env = os.environ.copy()
    env.update({
        "PYTHONPATH": str(ROOT),
        "USERPROFILE": str(tmp_path / "profile"),
        "HOME": str(tmp_path / "profile"),
        "APPDATA": str(tmp_path / "appdata"),
        "LOCALAPPDATA": str(tmp_path / "localappdata"),
        "FULLSEYE_NO_SHORTCUTS": "1",
        "FULLSEYE_FIGURE_DIR": str(tmp_path / "figures"),
        "MPLBACKEND": "Agg",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMBA_NUM_THREADS": "1",
    })
    return env


def test_numpy_colour_conversions_match_the_opencv_reference(monkeypatch):
    """HSV is exact; other OpenCV 8-bit transforms agree to measured quantisation / HSV は完全一致。"""
    cv2 = pytest.importorskip("cv2")
    rgb_u8 = np.random.default_rng(0).integers(0, 256, size=(64, 65, 3), dtype=np.uint8)
    rgb = rgb_u8.astype(np.float64) / 255.0
    cases = [
        (0.0, cv2.COLOR_RGB2HSV, 0),
        (0.25, cv2.COLOR_RGB2Lab, 2),
        (0.5, cv2.COLOR_RGB2YUV, 1),
        (0.75, cv2.COLOR_RGB2XYZ, 1),
    ]
    for knob, code, max_lsb in cases:
        expected = cv2.cvtColor(rgb_u8, code).astype(np.float64) / 255.0
        monkeypatch.setattr(color, "_HAS_CV", False)
        got = color._trans_from_rgb(rgb, knob, 0.5)
        difference_lsb = np.abs(np.rint(got * 255.0).astype(int)
                                - np.rint(expected * 255.0).astype(int))
        assert int(difference_lsb.max()) <= max_lsb
        if knob == 0.0:
            assert np.array_equal(got, expected)


def test_numpy_only_colour_ops_register_and_match_channel_ground_truth(tmp_path):
    code = r'''
import json, sys
import numpy as np
sys.modules["cv2"] = None
import fullseye as fs
names = set(fs.op_names())
rgb = np.arange(24, dtype=float).reshape(2, 4, 3) / 23.0
green = np.asarray(fs.apply(rgb, "access_channel", a=0.5, on_error="raise"))
hsv = np.asarray(fs.apply(rgb, "trans_from_rgb", a=0.0, on_error="raise"))
print(json.dumps({"access": "access_channel" in names,
                  "transform": "trans_from_rgb" in names,
                  "cfa": "cfa_to_rgb" in names,
                  "green": green.tolist(), "hsv_finite": bool(np.isfinite(hsv).all())}))
'''
    done = subprocess.run([sys.executable, "-c", code], cwd=tmp_path,
                          env=_isolated_env(tmp_path), capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout.strip().splitlines()[-1])
    expected = (np.arange(24, dtype=float).reshape(2, 4, 3) / 23.0)[..., 1]
    assert result["access"] and result["transform"] and not result["cfa"]
    np.testing.assert_array_equal(result["green"], expected)
    assert result["hsv_finite"]


@pytest.mark.parametrize("module", [
    "examples.poc_solder_fillet_aoi",
    "examples.poc_leaf_disease_area",
])
def test_documented_first_run_examples_finish_without_opencv(tmp_path, module):
    """The two public colour examples run in the standard install / 入門の 2 例を完走する。"""
    code = ("import runpy, sys; sys.modules['cv2'] = None; "
            "runpy.run_module(%r, run_name='__main__')" % module)
    done = subprocess.run([sys.executable, "-u", "-c", code], cwd=tmp_path,
                          env=_isolated_env(tmp_path), capture_output=True, text=True, timeout=240)
    assert done.returncode == 0, done.stderr[-2000:]
    assert "PASS" in done.stdout
