# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 10. Truth: the height of the surface itself, read from where parallel rays meet a flat face."""
import math
import numpy as np
import pytest
import lenstol as LT
import raytrace as RT


@pytest.mark.parametrize("fringes,wl", [(1.0, 0.6328), (-0.5, 0.5), (3.0, 0.58756)])
def test_peak_to_valley_sag(fringes, wl):
    s = RT.lens_system([{"R": math.inf, "t": 5.0, "n": 1.5, "ap": 10.0}, {"R": math.inf, "t": 50.0, "n": 1.0}], stop=0, wavelength_um=wl)
    q = LT._apply_row(s, {"kind": "irregularity_fringes", "surface": 0}, fringes)
    a = np.linspace(0, 2 * np.pi, 73)
    P = np.concatenate([np.stack([r * np.cos(a), r * np.sin(a), 0 * a - 5.0], 1) for r in (0.0, 5.0, 10.0 * (1 - 1e-9))])
    z = RT.trace_rays(q, P, np.tile([0.0, 0.0, 1.0], (len(P), 1)))["points"][:, 1, 2]
    assert np.ptp(z) == pytest.approx(abs(fringes) * wl * 1e-3 / 2.0, rel=1e-6)       # one fringe = half a wavelength


def test_default_material_scale_of_the_wavefront():
    s = RT.lens_system([{"R": 51.68, "t": 5.0, "n": 1.5168, "ap": 5.0}, {"R": math.inf, "t": None, "n": 1.0}], stop=0)
    q = LT._apply_row(s, {"kind": "irregularity_fringes", "surface": 0}, 1.0)
    a, b = RT.opd_samples(s, size=65), RT.opd_samples(q, size=65)
    v = a[3] & b[3]
    assert float(np.std((b[2] - a[2])[v])) == pytest.approx(0.5168 / (4 * math.sqrt(6)), rel=0.02)

