"""tm_radon_forward with few views: row i is the view at i*180/H degrees, as the inverse operators read it.

Truth: geometry. The projection of a small object at angle t lies at x*cos(t) - y*sin(t) from the rotation axis."""
import numpy as np
import pytest

from backends_tomo import tm_fbp_reconstruct, tm_radon_forward

N = 97
Y, X = np.mgrid[:N, :N] - N // 2


def test_every_row_has_its_angle():
    dy, dx = -20, 25
    im = np.exp(-((Y - dy) ** 2 + (X - dx) ** 2) / 8.0)
    s = tm_radon_forward(im, 0.25, 0.5)                          # 24 views for 97 rows
    t = np.pi * np.arange(N) / N
    centre = (s * (np.arange(N) - N // 2)).sum(1) / s.sum(1)
    truth = dx * np.cos(t) - dy * np.sin(t)
    # linear interpolation between two views may cut the arc by r*step^2/8, not more
    assert np.abs(centre - truth).max() < np.hypot(dy, dx) * (np.pi / 24) ** 2 / 8 + 0.1


@pytest.mark.parametrize("b,span", [(0.0, 90.0), (0.25, 135.0)])
def test_limited_angle_rows(b, span):
    im = np.exp(-((Y - 10) ** 2 + (X - 25) ** 2) / 8.0)
    s = tm_radon_forward(im, 0.5, b)                             # 48 views
    i = np.arange(0, 90, 10)
    t = np.deg2rad(span) * i / N
    centre = (s * (np.arange(N) - N // 2)).sum(1) / s.sum(1)
    assert np.abs(centre[i] - (25 * np.cos(t) - 10 * np.sin(t))).max() < 0.15


@pytest.mark.parametrize("a", [0.15, 0.3, 0.5])
def test_object_stays_in_place(a):
    im = ((np.abs(Y + 22) <= 4) & (np.abs(X - 18) <= 4)).astype(float)
    r = tm_fbp_reconstruct(tm_radon_forward(im, a, 0.5), 0.5, 0.5)
    m = r * (r > 0.6 * r.max())
    assert abs((m * Y).sum() / m.sum() + 22) < 0.5 and abs((m * X).sum() / m.sum() - 18) < 0.5
