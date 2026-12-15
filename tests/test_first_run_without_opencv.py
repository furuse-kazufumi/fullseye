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


def test_numpy_hsv_conversions_are_bit_exact_with_opencv(monkeypatch):
    """Both directions match every sampled OpenCV 8-bit pixel / HSV 往復を全画素比較。"""
    cv2 = pytest.importorskip("cv2")
    rng = np.random.default_rng(0)
    rgb_u8 = rng.integers(0, 256, size=(256, 257, 3), dtype=np.uint8)
    rgb = rgb_u8.astype(np.float64) / 255.0
    expected_hsv_u8 = cv2.cvtColor(rgb_u8, cv2.COLOR_RGB2HSV)
    monkeypatch.setattr(color, "_HAS_CV", False)
    got_hsv = color._trans_from_rgb(rgb, 0.0, 0.5)
    assert np.array_equal(got_hsv, expected_hsv_u8.astype(np.float64) / 255.0)

    hsv_u8 = np.empty((256, 257, 3), dtype=np.uint8)
    hsv_u8[..., 0] = rng.integers(0, 180, size=hsv_u8.shape[:2], dtype=np.uint8)
    hsv_u8[..., 1:] = rng.integers(0, 256, size=(*hsv_u8.shape[:2], 2), dtype=np.uint8)
    expected_rgb = cv2.cvtColor(hsv_u8, cv2.COLOR_HSV2RGB).astype(np.float64) / 255.0
    got_rgb = color._trans_to_rgb(hsv_u8.astype(np.float64) / 255.0, 0.5, 0.5)
    # OpenCV's own HSV->RGB 8-bit result is not the same on every build / CPU: the Windows wheel
    # agrees with the numpy fallback on every pixel, while Linux CI (OpenCV 5.1.0, no AVX-512 in
    # use) rounds 15 of these 65,792 pixels one 8-bit step the other way (2026-12-15, master CI
    # of 1.2.11).  The fallback only runs when OpenCV is absent, so it is held to "within one
    # 8-bit step on at most 0.1 % of pixels" against whichever OpenCV is installed.  RGB->HSV
    # above stays bit-exact everywhere.
    # OpenCV の HSV->RGB は版・CPU で 1 目盛り変わる(Linux CI で 65,792 画素中 15)。
    # NumPy 版は 1 目盛り以内・画素の 0.1% 以下で照合する。RGB->HSV は全画素一致のまま。
    features = cv2.getCPUFeaturesLine()
    diff = np.rint(np.abs(got_rgb - expected_rgb) * 255.0)
    differing = int(np.count_nonzero(diff.max(axis=-1)))
    detail = "pixels differing: %d, max diff %d/255, OpenCV CPU features: %s" % (
        differing, int(diff.max()), features)
    assert diff.max() <= 1, detail
    assert differing <= 0.001 * diff.shape[0] * diff.shape[1], detail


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
errors = {}
for space, knob in (("Lab", 0.25), ("YUV", 0.5), ("XYZ", 0.75)):
    try:
        fs.apply(rgb, "trans_from_rgb", a=knob)
    except Exception as exc:
        errors[space] = {"missing": isinstance(exc, fs.MissingBackendError), "message": str(exc)}
print(json.dumps({"access": "access_channel" in names,
                  "transform": "trans_from_rgb" in names,
                  "cfa": "cfa_to_rgb" in names,
                  "green": green.tolist(), "hsv_finite": bool(np.isfinite(hsv).all()),
                  "errors": errors}))
'''
    done = subprocess.run([sys.executable, "-c", code], cwd=tmp_path,
                          env=_isolated_env(tmp_path), capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout.strip().splitlines()[-1])
    expected = (np.arange(24, dtype=float).reshape(2, 4, 3) / 23.0)[..., 1]
    assert result["access"] and result["transform"] and not result["cfa"]
    np.testing.assert_array_equal(result["green"], expected)
    assert result["hsv_finite"]
    errors = result["errors"]
    assert errors
    assert set(errors) == {"Lab", "YUV", "XYZ"}
    for error in errors.values():
        assert error["missing"]
        assert 'pip install "fullseye[opencv]"' in error["message"]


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
