# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The distance to nothing is not 0."""
import numpy as np
import pytest
import geometry2d
import objmodel3d


@pytest.mark.parametrize("fn, dim", [(objmodel3d.distance_object_model_3d, 3), (geometry2d.distance_cc_min, 2)])
def test_distance_to_nothing_is_infinite_and_3_4_5_is_right(fn, dim):
    full, empty = np.ones((5, dim)), np.zeros((0, dim))
    for a, b in ((empty, full), (full, empty), (empty, empty)):
        assert fn(a, b) == np.inf
    d = fn(np.zeros((1, dim)), np.array([[3.0, 4.0, 0.0][:dim]]))
    assert (d["distance"] if isinstance(d, dict) else d) == 5.0
