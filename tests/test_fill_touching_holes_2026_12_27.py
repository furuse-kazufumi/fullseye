# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""fill_holes closes holes that touch each other."""
import itertools
from collections import Counter
import numpy as np
import pytest
import meshrepair

N = 7


def slab():
    """Closed 6x6x1 block of a triangulated grid; returns V, F and the two top faces of each cell."""
    at = lambda i, j, k: k * N * N + i * N + j
    V = np.array([[i, j, k] for k in (0, 1) for i in range(N) for j in range(N)], float)
    F, top = [], {}
    for i in range(N - 1):
        for j in range(N - 1):
            a, b, c, d = at(i, j, 1), at(i + 1, j, 1), at(i + 1, j + 1, 1), at(i, j + 1, 1)
            top[i, j] = [(a, b, c), (a, c, d)]
            F += top[i, j]
            F += [tuple(x - N * N for x in f[::-1]) for f in top[i, j]]
    m = N - 1
    rim = ([(i, 0) for i in range(m)] + [(m, j) for j in range(m)]
           + [(i, m) for i in range(m, 0, -1)] + [(0, j) for j in range(m, 0, -1)])
    for (i, j), (p, q) in zip(rim, rim[1:] + rim[:1]):
        F += [(at(i, j, 0), at(p, q, 0), at(p, q, 1)), (at(i, j, 0), at(p, q, 1), at(i, j, 1))]
    return V, F, top


@pytest.mark.parametrize("cells", [
    [(1, 1)],                                            # one hole
    [(1, 1), (4, 4)],                                    # two holes apart
    [(1, 1), (2, 2)],                                    # touching at one vertex
    [(1, 1), (2, 2), (3, 3), (1, 3)],                    # a chain, three holes meet at two vertices
    [(1, 1), (1, 2), (2, 3), (3, 3)],
])
def test_closed_and_same_volume(cells):
    V, F, top = slab()
    drop = {f for c in cells for f in top[c]}
    V2, F2 = meshrepair.fill_holes(V, np.array([f for f in F if f not in drop]))
    directed = Counter((f[k], f[(k + 1) % 3]) for f in F2.tolist() for k in range(3))
    assert max(directed.values()) == 1 and all((b, a) in directed for a, b in directed)
    vol = np.einsum("ij,ij->i", V2[F2[:, 0]], np.cross(V2[F2[:, 1]], V2[F2[:, 2]])).sum() / 6
    assert abs(vol - 36) < 1e-9                          # flat lids in a flat top: 6 * 6 * 1 again


# Four holes round one cell: each hole gets its own lid, the cell is not covered twice.
@pytest.mark.parametrize("seed", range(12))
def test_ring_of_holes(seed):
    V, F, top = slab()
    cells = [(2, 1), (1, 2), (2, 3), (3, 2)]
    drop = {f for c in cells for f in top[c]}
    K = np.array([f for f in F if f not in drop])
    K = K[np.random.default_rng(seed).permutation(len(K))]
    V2, F2 = meshrepair.fill_holes(V, K)
    lids = {}
    for c, a, b in F2[len(K):].tolist():
        lids.setdefault(c, set()).update((a, b))
    assert sorted(map(sorted, lids.values())) == sorted(sorted(set(itertools.chain(*top[c]))) for c in cells)
    n = np.cross(V2[F2[:, 1]] - V2[F2[:, 0]], V2[F2[:, 2]] - V2[F2[:, 0]])
    assert abs(np.linalg.norm(n, axis=1).sum() / 2 - (36 + 36 + 24)) < 1e-9     # surface of a 6x6x1 block


def test_hole_that_touches_itself():
    V, F, top = slab()
    cells = [(2, 2), (1, 2), (1, 3), (1, 4), (2, 4), (3, 4), (3, 3)]       # runs round cell (2, 3), meets at (3, 3)
    drop = {f for c in cells for f in top[c]}
    _, F2 = meshrepair.fill_holes(V, np.array([f for f in F if f not in drop]))
    e = [(f[k], f[(k + 1) % 3]) for f in F2.tolist() for k in range(3)]
    assert len(set(e)) == len(e) and all((b, a) in set(e) for a, b in e)
