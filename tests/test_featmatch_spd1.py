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
        "octave": "e7ca19574a46ddaf23071d47bc8c39d4d295110a95004192ed19a5324052bfd5",
        "descriptors": "70fd7dc8112c79e4cc25a83d4400952cae9b7eb7b3dd338560d91e7eb7d25394",
    }),
}

_FLOAT_ATOL = {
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
_FLOAT_FIXTURE_PATH = Path(__file__).with_name("data") / "featmatch_windows_reference.npz"
with np.load(_FLOAT_FIXTURE_PATH, allow_pickle=False) as _fixture:
    _FROZEN_FLOATS = {
        detector: {
            name.removeprefix(f"spd1_{detector}_"): _fixture[name].copy()
            for name in _fixture.files
            if name.startswith(f"spd1_{detector}_")
        }
        for detector in _FROZEN_HASHES
    }


def _assert_float_field(actual, expected, *, name):
    """形・型・順序を保ち、OS 間の下位桁だけ許す / Allow only low-order OS drift."""
    actual = np.asarray(actual)
    assert actual.shape == expected.shape, name
    assert actual.dtype == expected.dtype, name
    np.testing.assert_allclose(
        actual,
        expected,
        rtol=0.0,
        atol=_FLOAT_ATOL[name],
        equal_nan=False,
    )


def test_spd1_feature_outputs_match_frozen_pre_change_values():
    image = fm.synthetic_scene((128, 128), seed=3)
    for detector, (n_expected, fields) in _FROZEN_HASHES.items():
        value = getattr(fm, "features_" + detector)(image)
        assert len(value["xy"]) == n_expected
        actual_float_fields = {
            name
            for name, column in value.items()
            if np.issubdtype(np.asarray(column).dtype, np.floating)
        }
        assert actual_float_fields == set(_FROZEN_FLOATS[detector]), detector
        for name, expected in _FROZEN_FLOATS[detector].items():
            _assert_float_field(value[name], expected, name=name)
        for name, expected in fields.items():
            assert not np.issubdtype(np.asarray(value[name]).dtype, np.floating)
            actual = _digest(value[name], normalize_integer=name == "octave")
            assert actual == expected, (detector, name)


@pytest.mark.parametrize(
    ("detector", "name"),
    [
        (detector, name)
        for detector, fields in _FROZEN_FLOATS.items()
        for name in fields
    ],
)
def test_spd1_float_tolerances_reject_a_two_tolerance_shift(detector, name):
    expected = _FROZEN_FLOATS[detector][name]
    mutated = expected.copy()
    mutated.flat[0] += 2 * _FLOAT_ATOL[name]

    with pytest.raises(AssertionError):
        _assert_float_field(mutated, expected, name=name)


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
