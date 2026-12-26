"""xsp_chamfer_dist is the city-block distance its text promises.

Truth: walk. The number of up/down/left/right steps to the nearest background pixel, by breadth-first search."""
from collections import deque

import numpy as np

import fullseye as fs


def steps(m):
    d = np.where(m, -1, 0)
    todo = deque(map(tuple, np.argwhere(~m)))
    while todo:
        y, x = todo.popleft()
        for v, u in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= v < m.shape[0] and 0 <= u < m.shape[1] and d[v, u] < 0:
                d[v, u] = d[y, x] + 1
                todo.append((v, u))
    return d


def test_city_block():
    y, x = np.mgrid[:40, :50]
    m = ((y - 18) ** 2 + (x - 22) ** 2 < 200) | ((abs(y - x + 5) < 6) & (y > 3))
    d = steps(m)
    assert np.abs(fs.apply(m * 1.0, "xsp_chamfer_dist", on_error="raise") - d / d.max()).max() < 1e-12


def test_degenerate_masks_unchanged():
    assert (fs.apply(np.ones((8, 8)), "xsp_chamfer_dist") == 1.0).all()
    assert (fs.apply(np.zeros((8, 8)), "xsp_chamfer_dist") == 0.0).all()
