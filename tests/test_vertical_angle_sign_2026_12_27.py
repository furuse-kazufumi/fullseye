# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""fit_line, fit_ellipse, fit_curve_principal_axis. Truth: the documented range (-90, 90]; a vertical axis is +90
whichever way the points run."""
import numpy as np
import measure as me


def ellipse(deg, n=40):
    t, a = np.linspace(0, 2 * np.pi, n, endpoint=False), np.radians(deg)
    x, y = 30 * np.cos(t), 10 * np.sin(t)
    return np.c_[50 + x * np.sin(a) + y * np.cos(a), 50 + x * np.cos(a) - y * np.sin(a)]


def vertical():
    p = np.array([[0.0, 5], [10, 5], [20, 5], [30, 5]])
    q = np.c_[np.arange(12.0), 7 + 1e-14 * (-1.0) ** np.arange(12)]          # vertical up to rounding
    return [me.fit_line(p)["angle_deg"], me.fit_line(p[::-1])["angle_deg"], me.fit_line(q)["angle_deg"],
            me.fit_line(q[::-1])["angle_deg"], me.fit_curve_principal_axis(p, 1)["angle_deg"],
            me.fit_ellipse(ellipse(90))["angle_deg"], me.fit_ellipse(ellipse(-90))["angle_deg"]]


def test_vertical_is_plus_90():
    assert np.allclose(vertical(), 90.0, atol=1e-9)


def test_other_angles_are_not_moved():
    for deg in (-89.9, -45.0, 0.0, 30.0, 89.9):
        a = np.radians(deg)
        p = np.outer(np.arange(6.0), [np.sin(a), np.cos(a)])
        assert abs(me.fit_line(p)["angle_deg"] - deg) < 1e-9 and abs(me.fit_ellipse(ellipse(deg))["angle_deg"] - deg) < 1e-6
