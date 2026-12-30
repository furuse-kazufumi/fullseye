"""Four plain warnings of 1.4.3: silent on ordinary input, one per call, outside the ledger, never a refusal.
1.4.3 の 4 つの警告: ふつうの入力では出ない・1 回の呼び出しで 1 回・台帳の外・strict でも断らない。"""
import warnings

import numpy as np
import pytest

import camera
import deformreg
import final_genuine2
import fullseye as fs
import pcseg
import pose_quat

_K = np.array([[800, 0, 320], [0, 800, 240], [0, 0, 1.0]])
_RNG = np.random.default_rng(1)
_A = _RNG.random((24, 30))
_CLOUD = _RNG.normal(size=(20, 3))
_BOARD = np.c_[np.stack(np.meshgrid(range(6), range(5)), -1).reshape(-1, 2) * 0.3, np.zeros(30)]
_LINE = np.c_[np.linspace(-1, 1, 8), _RNG.normal(size=(8, 2)) * 1e-7]


def _pose(points, noise=0.0):
    c, s = np.cos(0.3), np.sin(0.3)
    seen = (points @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]).T + [0.1, -0.1, 6.0]) @ _K.T
    uv = seen[:, :2] / seen[:, 2:] + np.random.default_rng(3).normal(size=(len(points), 2)) * noise
    return camera.solve_pnp(points, uv, _K)


ORDINARY = {
    "a pose from a cloud": lambda: _pose(_CLOUD[:8], 0.5),
    "a pose from a board": lambda: _pose(_BOARD, 0.3),
    "all the points": lambda: pcseg.farthest_point_sampling(_CLOUD, 20),
    "a small quaternion": lambda: pose_quat.quat_rotate_point_3d([1e-200, 0, 0, 0], 1, 2, 3),
    "two pictures": lambda: deformreg.residual_ssd(_A, _A[::-1]),
    "a rounding step over 1": lambda: deformreg.residual_ssd(_A * 0 + np.nextafter(1, 2), _A),
    "three exposures": lambda: final_genuine2.radiometric_self_calibration([_A / 4, _A / 2, _A], [1, 2, 4]),
}
UNUSUAL = {
    "nearly a line": (lambda: _pose(_LINE), "poorly determined"),
    "more points than there are": (lambda: pcseg.farthest_point_sampling(_CLOUD, 21), "requested 21 points from 20"),
    "a zero quaternion": (lambda: pose_quat.quat_rotate_point_3d([0, 0, 0, 0], 1, 2, 3), "changes in 2.0.0"),
    "two bright pictures": (lambda: deformreg.residual_ssd(_A * 1.5, _A * 1.5), "clipped"),
}


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("name", [*ORDINARY, *UNUSUAL])
def test_when_the_warnings_come(name, strict, monkeypatch):
    if strict:
        monkeypatch.setenv("FULLSEYE_ON_ERROR", "raise")
    call, text = UNUSUAL.get(name) or (ORDINARY[name], None)
    before = fs.fallback_counts()
    with warnings.catch_warnings(record=True) as told:
        warnings.simplefilter("always")
        assert call() is not None
    assert [text in str(w.message) for w in told] == ([True] if text else [])
    assert fs.fallback_counts() == before
