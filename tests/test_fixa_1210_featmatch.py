# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License (see LICENSE).
"""featmatch の画像尺度を 1.2.9 と照合する回帰試験 / 1.2.9 image-scale regression gates."""

import hashlib
from pathlib import Path

import numpy as np
import pytest

import featmatch as fm


def _xy_fingerprint(table):
    """座標の完全一致を短い固定値で照合する / Fingerprint exact feature coordinates."""
    return hashlib.sha256(table["xy"].tobytes()).hexdigest()


_SIFT_FLOAT_ATOL = {
    # 画素単位の副画素位置は 0.001 px 未満だけ許す / Allow subpixel drift below 0.001 px.
    "xy": 1e-3,
    # 正規化 float32 ヒストグラムの下位演算ビットだけ許す / Allow low-order histogram drift.
    "descriptors": 1e-5,
}
_SIFT_FIXTURE_PATH = Path(__file__).with_name("data") / "featmatch_sift_windows_reference.npz"
with np.load(_SIFT_FIXTURE_PATH, allow_pickle=False) as _fixture:
    _SIFT_FROZEN = {
        name: _fixture[name].copy()
        for name in ("fixa_uint8_xy", "fixa_float_xy", "fixa_float_descriptors")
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


@pytest.mark.parametrize(
    ("detector", "expected_count", "expected_xy_fingerprint"),
    [
        (fm.features_sift, 206, None),
        (
            fm.features_orb,
            243,
            "ee3a1d287e8e0a8a9e49659cd0d691d64e1ee7e1356000ad324ca3f399e96c6c",
        ),
    ],
    ids=("sift", "orb"),
)
def test_same_0255_values_match_129_for_all_integer_and_float_dtypes(
    detector, expected_count, expected_xy_fingerprint
):
    """同じ 0..255 値は型によらず 1.2.9 と一致する / Match 1.2.9 across dtypes."""
    scene = fm.synthetic_scene((128, 128), seed=3)
    uint8_image = (scene * 255).astype(np.uint8)
    tables = [
        detector(uint8_image.astype(dtype))
        for dtype in (np.uint8, np.uint16, np.int64, np.float64)
    ]

    reference_xy = tables[0]["xy"]
    for table in tables:
        assert len(table["xy"]) == expected_count
        if detector is fm.features_sift:
            _assert_sift_float_field(
                table["xy"], _SIFT_FROZEN["fixa_uint8_xy"], name="xy"
            )
        else:
            assert _xy_fingerprint(table) == expected_xy_fingerprint
        assert np.array_equal(table["xy"], reference_xy)


def test_float_featmatch_output_remains_bit_stable():
    """SPD1 後の float 結果を許容差つきで保つ / Preserve post-SPD1 float values."""
    scene = fm.synthetic_scene((256, 256), seed=3)
    table = fm.features_sift(scene)
    assert len(table["xy"]) == 139
    _assert_sift_float_field(table["xy"], _SIFT_FROZEN["fixa_float_xy"], name="xy")
    _assert_sift_float_field(
        table["descriptors"],
        _SIFT_FROZEN["fixa_float_descriptors"],
        name="descriptors",
    )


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
