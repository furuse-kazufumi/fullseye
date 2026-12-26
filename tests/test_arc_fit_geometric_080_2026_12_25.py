"""Review 080 ARC-FIT: circle and sphere fits on a short, noisy arc or cap keep the radius (geometric fit)."""
import numpy as np

import measure3d as M
import metrology as mt


def _arc(rng, R, span_deg, noise, n=100):
    t = np.radians(rng.uniform(0, 360) + np.linspace(0, span_deg, n))
    return R * np.cos(t) + rng.normal(0, noise, n), R * np.sin(t) + rng.normal(0, noise, n)


def test_circle3_on_a_quarter_arc_has_no_bias():
    rng = np.random.default_rng(1)
    err = []
    for _ in range(100):
        x, y = _arc(rng, 162.6, 91, 1.0)
        err.append(2 * M.fit_circle3(np.column_stack([rng.normal(0, 1.0, len(x)), x, y]))["r"] - 325.2)
    assert abs(np.mean(err)) < 0.4            # the algebraic fit alone: about -1.2


def test_sphere3_on_a_cap_has_no_bias():
    rng = np.random.default_rng(2)
    err = []
    for _ in range(100):
        u = rng.uniform(np.cos(np.radians(30)), 1, 300)
        ph = rng.uniform(0, 2 * np.pi, 300)
        s = np.sqrt(1 - u * u)
        p = 13.5 * np.column_stack([u, s * np.cos(ph), s * np.sin(ph)]) + rng.normal(0, 0.05, (300, 3))
        err.append(2 * M.fit_sphere3(p)["r"] - 27.0)
    assert abs(np.mean(err)) < 0.05           # the algebraic fit alone: about -0.2


def test_metrology_circle_on_a_quarter_arc_has_no_bias():
    rng = np.random.default_rng(3)
    err = []
    for _ in range(100):
        x, y = _arc(rng, 162.6, 91, 1.0)
        params, rms = mt._fit("circle", np.column_stack([y + 300.0, x + 300.0]), None, None)
        err.append(2 * params["radius"] - 325.2)
        assert rms < 1.5
    assert abs(np.mean(err)) < 0.4


def test_points_on_a_circle_or_sphere_stay_exact():
    t = np.linspace(0.3, 1.9, 40)
    p = np.column_stack([np.full(40, 2.0), 5 + 7 * np.cos(t), -3 + 7 * np.sin(t)])
    f = M.fit_circle3(p)
    assert abs(f["r"] - 7) < 1e-9 and f["rms"] < 1e-9
    g = np.random.default_rng(4).normal(size=(50, 3))
    q = 4 * g / np.linalg.norm(g, axis=1)[:, None] + [1.0, 2.0, 3.0]
    f = M.fit_sphere3(q)
    assert abs(f["r"] - 4) < 1e-9 and abs(f["cd"] - 1) < 1e-9 and f["rms"] < 1e-9
