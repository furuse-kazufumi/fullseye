"""Truth: two lines through one centre, turned by a known angle; the verdict cannot depend on the direction."""
import numpy as np
import mosaic as mo


def line(deg):
    a = np.radians(deg)
    return (50 - 20 * np.sin(a), 50 - 20 * np.cos(a), 50 + 20 * np.sin(a), 50 + 20 * np.cos(a))


def test_all_directions():
    for deg in range(0, 180, 3):
        assert mo.select_matching_lines([line(deg - 1)], [line(deg + 1)]) == [(0, 0)]        # 2 deg < 5.7
        assert mo.select_matching_lines([line(deg - 5)], [line(deg + 5)]) == []              # 10 deg
