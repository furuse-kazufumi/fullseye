# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 1. Truth: the distances the noiseless phasors are made of, and the phasors rebuilt from the answer."""
import numpy as np
import pytest
import itof

C = 299792458.0


@pytest.mark.parametrize("n_freq", [4, 5, 6, 7, 8, 12])
@pytest.mark.parametrize("paths", [[(9.0, 1.0)], [(3.0, 1.0)], [(4.0, 1.0), (11.0, 0.4)], [(8.5, 0.7), (13.0, 1.0)]])
def test_depth_over_the_whole_coarse_range(n_freq, paths):
    f = 20e6 + 10e6 * np.arange(n_freq)                    # coarse range c / (2 df) = 15 m
    m = sum(a * np.exp(4j * np.pi * f * d / C) for d, a in paths)
    r = itof.itof_multipath_separate(m, f, n_paths=len(paths))
    d, a = np.ravel(r["depth"]), np.ravel(r["amplitude"])
    assert np.allclose(d, [p[0] for p in paths], atol=1e-6)
    assert np.allclose(a, [p[1] for p in paths], atol=1e-6)
    assert np.allclose(sum(q * np.exp(4j * np.pi * f * z / C) for z, q in zip(d, a)), m, atol=1e-5)


def test_image_with_near_and_far_pixels():
    f = 20e6 + 10e6 * np.arange(8)
    d = np.linspace(0.5, 14.5, 63).reshape(7, 9)
    r = itof.itof_multipath_separate(np.exp(4j * np.pi * f[:, None, None] * d / C), f, n_paths=1)
    assert np.allclose(r["depth"][0], d, atol=1e-6)

