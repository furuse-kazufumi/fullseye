# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""SPD1 の小画像で固定した出力と、空結果の一致門。"""
import hashlib

import numpy as np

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


_FROZEN = {
    "sift": (108, {
        # Windows と GitHub Actions Linux の同じ 108 点 / The same 108 points on both runners.
        "xy": (
            "eb77e31eda89243c6ba7c87beb3ac2015c536d597b9e1974acbf585afbc6a70d",
            "56568487b99e800ec1e7981ca047ba807877fe2fcede452d6b317620c0f8dbf9",
        ),
        "scale": "6fa198bf928335944c133217dcee78193daa000a48d8276bda707f8df390bcf8",
        "angle": "961f4a52e09ac1643e2d3c64210e3cfafa81c738abfde8762c440c869525a6f2",
        "response": "db44558aa704fae0152e590c468149f0e329401af8e01b2a4b2ae68849b2cb3b",
        "octave": "977d47b93f46b630d623ca6fac6d3888fc179521fa8f0e26259a1ba25bd00ab3",
        "descriptors": "a3a7ee1bc1712711113db5e8007ff7dcc7e38276f238773b2cce0ed47e5cec6d",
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


def test_spd1_feature_outputs_match_frozen_pre_change_values():
    image = fm.synthetic_scene((128, 128), seed=3)
    for detector, (n_expected, fields) in _FROZEN.items():
        value = getattr(fm, "features_" + detector)(image)
        assert len(value["xy"]) == n_expected
        for name, expected in fields.items():
            actual = _digest(value[name], normalize_integer=name == "octave")
            accepted = expected if isinstance(expected, tuple) else (expected,)
            assert actual in accepted, (detector, name)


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
