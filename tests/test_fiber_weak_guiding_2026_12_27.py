# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Outside review of 2026-12-25, optics item 14. Truth: LP01 solved in log w, and the zero of d(overlap)/d(w0) with adaptive integrals to infinity."""
import math
import numpy as np
import pytest
from scipy import integrate, optimize, special as sp
import fiberoptics as F


def truth(V):
    def eig(lw):
        w = math.exp(lw); u = math.sqrt(V * V - w * w)
        return u * sp.j1(u) * sp.k0(w) - w * sp.k1(w) * sp.j0(u)
    w = math.exp(optimize.brentq(eig, math.log(1e-7), math.log(V * (1 - 1e-9)), xtol=1e-13))
    u = math.sqrt(V * V - w * w)

    def part(s, p):                                              # int E r^p exp(-r^2/s^2) dr, in t = ln r outside the core
        a = integrate.quad(lambda r: sp.j0(u * r) / sp.j0(u) * r ** p * math.exp(-(r / s) ** 2), 0, 1, epsabs=0, epsrel=1e-10)[0]
        b = integrate.quad(lambda t: sp.k0(w * math.exp(t)) / sp.k0(w) * math.exp((p + 1) * t - math.exp(2 * t) / s ** 2), 0,
                           math.log(8 * s), epsabs=0, epsrel=1e-10, limit=200)[0]
        return a + b
    # overlap ~ I1(s)^2 / s^2 with I1' = 2 I3 / s^3: stationary where 2 I3 = s^2 I1
    s = optimize.brentq(lambda s: 2 * part(s, 3) - s * s * part(s, 1), 0.5, 4.0 / w + 5)
    return 2 * s


@pytest.mark.parametrize("V", [0.46, 0.5, 0.6, 0.7, 0.76, 0.8, 1.2, 2.2, 2.4])
def test_mode_field_diameter(V):
    assert F.fiber_mode_field_diameter(1.0, V)["mfd_um"] == pytest.approx(truth(V), rel=2e-5)


@pytest.mark.parametrize("V", [0.2, 0.3, 0.4])
def test_too_weak_guiding_is_refused(V):
    with pytest.raises(ValueError, match="too weakly"):
        F.fiber_mode_field_diameter(1.0, V)

