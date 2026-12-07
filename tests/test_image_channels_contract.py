"""Fixed-arity contracts for image channel composition/decomposition."""
from __future__ import annotations

import numpy as np
import pytest

import image_channels as IC


@pytest.mark.parametrize("n", range(2, 8))
def test_decompose_n_returns_exactly_n_channels(n):
    image = np.arange(2 * 3 * n, dtype=np.float64).reshape(2, 3, n)
    parts = getattr(IC, "decompose%d" % n)(image)
    assert len(parts) == n
    for k, part in enumerate(parts):
        assert np.array_equal(part, image[..., k])


def test_decompose_n_keeps_the_1_2_5_channel_behaviour():
    """1.2.5 compatibility: decomposeN returns the image's own channels (measured on 1.2.5).

    1.2.5 互換: decomposeN は入力のチャンネルをそのまま返す(グレーは 1 枚、RGBA は 4 枚)。
    """
    assert len(IC.decompose3(np.zeros((2, 3)))) == 1
    assert len(IC.decompose3(np.zeros((2, 3, 4)))) == 4
    assert len(IC.decompose2(np.zeros((2, 3, 3)))) == 3


def test_compose6_and_compose7_accept_any_channel_count_like_1_2_5():
    """1.2.5 compatibility: compose6/compose7 take ``*channels`` (measured on 1.2.5)."""
    a = np.zeros((2, 3))
    assert IC.compose6(a, a, a, a, a).shape == (2, 3, 5)
    assert IC.compose7(a, a, a, a, a, a, a, a).shape == (2, 3, 8)


@pytest.mark.parametrize("n", range(2, 8))
def test_compose_n_and_decompose_n_round_trip(n):
    channels = [np.full((2, 3), k / 10.0) for k in range(n)]
    image = getattr(IC, "compose%d" % n)(*channels)
    rebuilt = getattr(IC, "compose%d" % n)(*getattr(IC, "decompose%d" % n)(image))
    assert np.array_equal(rebuilt, image)


@pytest.mark.parametrize("n", [1, 2, 5])
def test_generic_channel_helpers_keep_arbitrary_channel_counts(n):
    images = [np.full((2, 3), k / 10.0) for k in range(n)]
    image = IC.channels_to_image(images)
    assert len(IC.image_to_channels(image)) == n
    assert len(IC.decompose_channels(image)) == n
    assert np.array_equal(IC.tile_channels(image, num_columns=2),
                          IC.tile_images(images, num_columns=2))


def test_unified_image_namespace_accepts_rgb_unpacking():
    import unified as u

    image = np.random.default_rng(1206).random((2, 3, 3))
    r, g, b = u.image.decompose3(image)
    assert np.array_equal(r, image[..., 0])
    assert np.array_equal(g, image[..., 1])
    assert np.array_equal(b, image[..., 2])
