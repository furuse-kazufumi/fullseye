"""surfacegrow: the truth that comes with a surface is what the surface shows (review REV139C, 18 findings)."""
import math

import numpy as np
import pytest

import surfacegrow as G


@pytest.mark.parametrize("tileable", [False, True])
def test_rust_over_the_whole_image_has_no_rim(tileable):
    s = G.grow_surface({"part": "rust", "radius_um": 5000.0, "ragged": 0, "pit_depth_um": 0, "rim_um": 1.0}, (48, 64), 2.0, 1,
                       tileable=tileable)
    assert s["defects"][0]["mask"].all() and np.abs(s["height_um"]).max() == 0


@pytest.mark.parametrize("grain", [3.0, 48.0, 64.0, 96.0])
def test_rust_grains_vary_around_half_the_pit_depth(grain):
    s = G.grow_surface({"part": "rust", "count": 1, "radius_um": 1e4, "ragged": 0, "pit_depth_um": 3.0, "grain_um": grain,
                        "rim_um": 0}, (24, 32), 2.0, 0)
    h = s["height_um"]
    assert h.mean() == pytest.approx(-1.5, abs=1e-9) and h.std() == pytest.approx(1.5, rel=1e-6)
    assert s["defects"][0]["depth_um"] == pytest.approx(-h.min(), rel=1e-12)


@pytest.mark.parametrize("recipe", [["turning", "rust"], ["painted", "peel"]])
def test_a_close_up_of_a_patch_has_the_patch(recipe):
    for seed in range(6):
        assert G.grow_surface(recipe, (48, 64), 1.0, seed)["defects"][-1]["mask"].any()
