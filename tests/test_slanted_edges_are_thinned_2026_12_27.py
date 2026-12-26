"""Truth: a blurred straight edge has its largest slope on the line itself, in any direction."""
import numpy as np
import pytest
import fullseye as fs

r, c = np.mgrid[:64, :64]


@pytest.mark.parametrize("d", [c - 31.5, r - 31.5, (r + c - 63) / 2 ** .5, (r - c) / 2 ** .5])
def test_edge_is_thin_and_on_the_line(d):
    out = fs.apply(1 / (1 + np.exp(-d / 2)), "hx_nonmax_dir", 0.0, 0.5, on_error="raise")[8:-8, 8:-8]
    kept = out > 0
    assert np.abs(d[8:-8, 8:-8][kept]).max() <= 1.0
    assert 48 <= kept.sum() <= 144


def test_diagonal_segment_is_found():
    d = (r + c - 63) / 2 ** .5
    s = fs.apply(1 / (1 + np.exp(-d / 2)), "hx_detect_edge_segments", 0.3, 1.0, on_error="raise")
    assert (s[8:-8, 8:-8] > 0).any()
