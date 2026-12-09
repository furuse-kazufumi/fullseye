# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""SPD1 の小画像で固定した出力と、空結果の一致門。"""
import hashlib
from pathlib import Path

import numpy as np
import pytest

import featmatch as fm


def _digest(value, *, normalize_integer=False):
    a = np.asarray(value)
    if normalize_integer:
        a = a.astype(np.int64, copy=False)
    h = hashlib.sha256()
    h.update(str(a.dtype).encode())
    h.update(repr(a.shape).encode())
    h.update(np.ascontiguousarray(a).tobytes())
    return h.hexdigest()


_FROZEN_HASHES = {
    "sift": (108, {
        "octave": "977d47b93f46b630d623ca6fac6d3888fc179521fa8f0e26259a1ba25bd00ab3",
    }),
    "orb": (129, {
        "xy": "cd224f6feb2e272287229017adc47d200bd49609a4fdcba6ca49a63a67cb459b",
        "scale": "f40d052572bcbcb3651d670ac6b0aa7169b70fa704e96303112bbd69d518e949",
        "angle": "4a2ea44c303777ded91e5e9ca64edba47c35580d927f2d9c0f60cc4edf3a8ec5",
        "response": "f1f0cbde34d48b9a4634d4c49141ac161a5d204fa5ad440396d756dfa1b9bcca",
        "octave": "e7ca19574a46ddaf23071d47bc8c39d4d295110a95004192ed19a5324052bfd5",
        "descriptors": "70fd7dc8112c79e4cc25a83d4400952cae9b7eb7b3dd338560d91e7eb7d25394",
    }),
}

_SIFT_FLOAT_FIELDS = ("xy", "scale", "angle", "response", "descriptors")
_SIFT_FLOAT_ATOL = {
    # 画素単位の副画素位置と尺度は 0.001 px 未満だけ許す / Allow subpixel drift below 0.001 px.
    "xy": 1e-3,
    "scale": 1e-3,
    # 向きの演算は OS 間で 0.01 度未満だけ許す / Allow orientation drift below 0.01 degree.
    "angle": 1e-2,
    # 応答は無次元 float64 なので小数 6 桁を保つ / Preserve six decimals of float64 response.
    "response": 1e-6,
    # 正規化 float32 ヒストグラムの下位演算ビットだけ許す / Allow low-order histogram drift.
    "descriptors": 1e-5,
}
_SIFT_FIXTURE_PATH = Path(__file__).with_name("data") / "featmatch_sift_windows_reference.npz"
with np.load(_SIFT_FIXTURE_PATH, allow_pickle=False) as _fixture:
    _SIFT_FROZEN = {
        name: _fixture["spd1_" + name].copy()
        for name in _SIFT_FLOAT_FIELDS
    }


def _assert_sift_float_field(actual, expected, *, name):
    """形・型・順序を保ち、OS 間の下位桁だけ許す / Allow only low-order OS drift."""
    actual = np.asarray(actual)
    assert actual.shape == expected.shape, name
    assert actual.dtype == expected.dtype, name
    np.testing.assert_allclose(
        actual,
        expected,
        rtol=0.0,
        atol=_SIFT_FLOAT_ATOL[name],
        equal_nan=False,
    )


def test_spd1_feature_outputs_match_frozen_pre_change_values():
    image = fm.synthetic_scene((128, 128), seed=3)
    for detector, (n_expected, fields) in _FROZEN_HASHES.items():
        value = getattr(fm, "features_" + detector)(image)
        assert len(value["xy"]) == n_expected
        if detector == "sift":
            for name in _SIFT_FLOAT_FIELDS:
                _assert_sift_float_field(value[name], _SIFT_FROZEN[name], name=name)
        for name, expected in fields.items():
            actual = _digest(value[name], normalize_integer=name == "octave")
            assert actual == expected, (detector, name)


def test_spd1_sift_tolerance_rejects_hundredth_pixel_coordinate_shift():
    mutated = _SIFT_FROZEN["xy"].copy()
    mutated[0, 0] += 0.01

    with pytest.raises(AssertionError):
        _assert_sift_float_field(mutated, _SIFT_FROZEN["xy"], name="xy")


def test_spd1_digest_normalizes_platform_integer_width():
    values = np.array([-3, 0, 4, 1024], dtype=np.int64)
    assert _digest(values, normalize_integer=True) == _digest(
        values.astype(np.int32), normalize_integer=True
    )


def test_spd1_empty_result_is_checked_with_a_nonempty_lower_bound():
    low_contrast = 0.5 + 1e-4 * np.indices((64, 64)).sum(axis=0)
    assert fm.features_sift(low_contrast)["xy"].shape == (0, 2)
    assert fm.features_orb(low_contrast)["xy"].shape == (0, 2)

    nonempty = fm.synthetic_scene((128, 128), seed=3)
    assert len(fm.features_sift(nonempty)["xy"]) >= 100
    assert len(fm.features_orb(nonempty)["xy"]) >= 100


def test_spd1_large_fast_corner_batch_keeps_pre_change_coordinates():
    image = fm.synthetic_scene((512, 512), seed=13)
    corners = fm._features.fast_corners(image, thresh=0.08, min_distance=2,
                                         max_n=None, n_contig=9)
    assert corners.shape == (75, 2)
    assert _digest(corners) == "e18059c7e1781356dfc4ae59be6d95808cd5a738a6cd0ceacfab1ed610ae379c"
