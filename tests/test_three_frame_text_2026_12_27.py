"""Truth: Collins et al. 2000: both differences are taken against the current frame. Only the text was wrong."""
import re

import numpy as np
import videostream as vs


def test_text_and_code_give_the_same_mask():
    m = re.search(r"``\(\|f_t.f_\{t.1\}\|>T\) AND \(\|f_(t|\{t.1\}).f_\{t.2\}\|>T\)``", vs.three_frame_difference.__doc__)
    v = np.random.default_rng(0).random((6, 5, 5))
    first = {"t": v[2:]}.get(m.group(1), v[1:-1])     # the frame the text names in the second difference
    want = np.zeros(v.shape)
    want[2:] = (np.abs(v[2:] - v[1:-1]) > 0.3) & (np.abs(first - v[:-2]) > 0.3)
    assert np.array_equal(vs.three_frame_difference(v, 0.3), want)
