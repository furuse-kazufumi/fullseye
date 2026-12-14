# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License (see LICENSE).
"""featmatch の画像尺度を 1.2.9 と照合する回帰試験 / 1.2.9 image-scale regression gates."""

from pathlib import Path

import numpy as np
import pytest

import featmatch as fm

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
        case: {
            detector: {
                name.removeprefix(f"{case}_{detector}_"): _fixture[name].copy()
                for name in _fixture.files
                if name.startswith(f"{case}_{detector}_")
            }
            for detector in ("sift", "orb")
        }
        for case in ("fixa_uint8", "fixa_float")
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


@pytest.mark.parametrize(
    ("detector", "expected_count"),
    [
        (fm.features_sift, 206),
        (fm.features_orb, 243),
    ],
    ids=("sift", "orb"),
)
def test_same_0255_values_match_129_for_all_integer_and_float_dtypes(
    detector, expected_count
):
    """同じ 0..255 値は型によらず 1.2.9 と一致する / Match 1.2.9 across dtypes."""
    scene = fm.synthetic_scene((128, 128), seed=3)
    uint8_image = (scene * 255).astype(np.uint8)
    tables = [
        detector(uint8_image.astype(dtype))
        for dtype in (np.uint8, np.uint16, np.int64, np.float64)
    ]

    reference_xy = tables[0]["xy"]
    detector_name = detector.__name__.removeprefix("features_")
    expected_fields = _FROZEN_FLOATS["fixa_uint8"][detector_name]
    for table in tables:
        assert len(table["xy"]) == expected_count
        actual_float_fields = {
            name
            for name, column in table.items()
            if np.issubdtype(np.asarray(column).dtype, np.floating)
        }
        assert actual_float_fields == set(expected_fields), detector_name
        for name, expected in expected_fields.items():
            _assert_float_field(table[name], expected, name=name)
        assert np.array_equal(table["xy"], reference_xy)


def test_float_featmatch_output_remains_within_frozen_tolerances():
    """SPD1 後の float 結果を許容差つきで保つ / Preserve post-SPD1 float values."""
    scene = fm.synthetic_scene((256, 256), seed=3)
    table = fm.features_sift(scene)
    assert len(table["xy"]) == 139
    expected_fields = _FROZEN_FLOATS["fixa_float"]["sift"]
    actual_float_fields = {
        name
        for name, column in table.items()
        if np.issubdtype(np.asarray(column).dtype, np.floating)
    }
    assert actual_float_fields == set(expected_fields)
    for name, expected in expected_fields.items():
        _assert_float_field(table[name], expected, name=name)


@pytest.mark.parametrize(
    ("case", "detector", "name"),
    [
        (case, detector, name)
        for case, detectors in _FROZEN_FLOATS.items()
        for detector, fields in detectors.items()
        for name in fields
    ],
)
def test_frozen_float_tolerances_reject_a_two_tolerance_shift(case, detector, name):
    expected = _FROZEN_FLOATS[case][detector][name]
    mutated = expected.copy()
    mutated.flat[0] += 2 * _FLOAT_ATOL[name]

    with pytest.raises(AssertionError):
        _assert_float_field(mutated, expected, name=name)


def test_bool_image_handling_matches_129():
    """bool は 1.2.9 と同じ 0/1 float にする / Keep the 1.2.9 bool conversion."""
    image = np.zeros((32, 32), dtype=bool)
    image[8:24, 8:24] = True
    converted = fm._image(image, "image", "test")
    assert converted.dtype == np.float64
    assert np.array_equal(converted, image.astype(np.float64))


@pytest.mark.parametrize(
    ("image", "message"),
    [
        pytest.param(
            np.zeros((32, 32)),
            "test: image is constant — a flat image has no features",
            id="constant",
        ),
        pytest.param(
            np.empty((0, 0)),
            "test: image must be at least 16 px on each side, got (0, 0)",
            id="empty",
        ),
    ],
)
def test_constant_and_empty_image_errors_match_129(image, message):
    """定数・空画像の失敗も 1.2.9 と合わせる / Keep 1.2.9 constant and empty failures."""
    with pytest.raises(ValueError) as caught:
        fm._image(image, "image", "test")
    assert str(caught.value) == message
