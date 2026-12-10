"""FIXBH2 matching/registration regressions with accepted-use controls."""

from __future__ import annotations

import numpy as np
import pytest

import featmatch
import intensityreg
import shapematch


def test_register_mi_rejects_oversized_joint_histogram_before_bincount(monkeypatch):
    image = featmatch.synthetic_scene((32, 32), seed=2)
    calls = []

    def forbidden_bincount(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("np.bincount must not run for rejected bins")

    monkeypatch.setattr(intensityreg.np, "bincount", forbidden_bincount)
    with pytest.raises(ValueError, match="safe limit 32"):
        intensityreg.register_mi(image, image, bins=1_000_000, max_iter=1, levels=1)
    assert calls == []


def test_register_mi_keeps_default_bins():
    image = featmatch.synthetic_scene((32, 32), seed=2)
    result = intensityreg.register_mi(image, image, bins=32, max_iter=1, levels=1)
    assert result["bins"] == 32
    assert 1.0 <= result["nmi"] <= 2.0


def test_features_orb_rejects_impossible_level_count_before_arange(monkeypatch):
    image = featmatch.synthetic_scene((64, 64), seed=1)
    original = featmatch.np.arange
    calls = []

    def guarded_arange(*args, **kwargs):
        calls.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(featmatch.np, "arange", guarded_arange)
    with pytest.raises(ValueError, match="n_levels=1000000000 exceeds the safe limit"):
        featmatch.features_orb(image, n_levels=1_000_000_000)
    assert calls == []


def test_features_orb_keeps_default_levels():
    image = featmatch.synthetic_scene((64, 64), seed=1)
    result = featmatch.features_orb(image)
    assert result["detector"] == "orb"
    assert result["descriptors"].shape[1] == 32


def _shape_case():
    template = np.zeros((9, 9), dtype=np.float64)
    template[2:7, 4] = 1.0
    template[4, 2:7] = 1.0
    model = shapematch.create_shape_model(template)
    image = np.zeros((11, 11), dtype=np.float64)
    image[1:10, 1:10] = template
    return model, image


@pytest.mark.parametrize(
    "call",
    [
        lambda model, image, score: shapematch.find_shape_models(
            model, image, num_levels=0, min_score=score, max_matches=3
        ),
        lambda model, image, score: shapematch.find_scaled_shape_models(
            model, image, scales=(1.0,), min_score=score, max_matches=3
        ),
        lambda model, image, score: shapematch.find_aniso_shape_models(
            model, image, scale_r=(1.0,), scale_c=(1.0,),
            min_score=score, max_matches=3
        ),
    ],
)
def test_negative_shape_threshold_never_returns_internal_sentinels(call):
    model, image = _shape_case()
    negative = call(model, image, -1.0)
    ordinary = call(model, image, 0.0)
    assert negative["matches"] == ordinary["matches"]
    assert negative["num"] == len(negative["matches"])
    assert all(0.0 <= match["score"] <= 1.0 for match in negative["matches"])
    assert len({(m["row"], m["col"]) for m in negative["matches"]}) == negative["num"]


def test_translation_ecc_rejects_affine_initial_warp_and_keeps_translation():
    image = featmatch.synthetic_scene((64, 64), seed=3)
    affine_init = np.array(
        [[0.95, 0.0, 0.0], [0.0, 0.95, 0.0], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    with pytest.raises(ValueError, match="linear part must be the identity"):
        intensityreg.register_ecc(
            image, image, motion="translation", warp_init=affine_init,
            n_iter=1, levels=1, smooth_sigma=0.0,
        )

    result = intensityreg.register_ecc(
        image, image, motion="translation", warp_init=np.eye(3),
        n_iter=1, levels=1, smooth_sigma=0.0,
    )
    np.testing.assert_array_equal(result["warp"][:2, :2], np.eye(2))
    assert np.ptp(result["flow2d"][0]) == 0.0
    assert np.ptp(result["flow2d"][1]) == 0.0
