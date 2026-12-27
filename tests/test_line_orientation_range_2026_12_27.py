# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Truth: undirected line, HALCON range (-pi/2, pi/2]."""
import numpy as np
import tools_geom as T



def test_ends_do_not_matter_in_any_dtype():
    g = np.random.default_rng(0)
    for dt in (float, np.float32, int):
        for i in range(300):
            q = np.round(g.uniform(-99, 99, 4)).astype(dt)
            if i % 3 == 0:
                q[3] = q[1]
            if (q[0], q[1]) == (q[2], q[3]):
                continue
            a, b = (T.line_orientation(*q), T.line_orientation(*q[2:], *q[:2]))
            w = np.pi / 2 if q[1] == q[3] else np.arctan((float(q[2]) - q[0]) / (float(q[3]) - q[1]))
            assert abs(a - w) < 1e-06 and abs(b - w) < 1e-06 and (-np.pi / 2 < a <= np.pi / 2)



def test_edges():
    assert T.line_orientation(0, 0, 0.0, -5.0) == 0 and T.line_orientation(0, 0, 0, 0) == 0 and np.isnan(T.line_orientation(np.nan, 0, 1, 0))
