"""Truth: runs in one line (and in two equal lines) counted by hand."""
import numpy as np
import pytest
import fullseye as fs

LINE = np.full(60, 0.2); LINE[5:8] = 0.9; LINE[20:50] = 0.7      # a run of 3 and a run of 30 (limits 16 and 4)
OPENED = np.full(60, 0.2); OPENED[20:50] = 0.7


@pytest.mark.parametrize("op,dark", [("sk_area_opening", 0), ("xsk2_diameter_opening", 0),
                                     ("xsk3_area_closing", 1), ("xsk3_diameter_closing", 1)])
@pytest.mark.parametrize("shape", [(1, 60), (60, 1)])
def test_short_run_is_removed(op, dark, shape):
    x, want = (1 - LINE, 1 - OPENED) if dark else (LINE, OPENED)
    out = fs.apply(x.reshape(shape), op, 0.0, 0.5, on_error="raise")
    assert out.shape == shape and np.allclose(out.ravel(), want)


@pytest.mark.parametrize("op", ["sk_area_opening", "xsk2_diameter_opening", "xsk3_area_closing", "xsk3_diameter_closing"])
def test_plain_line_stays_and_one_pixel_is_accepted(op):
    assert (fs.apply(np.full((1, 60), 0.4), op, 0.0, 0.5, on_error="raise") == 0.4).all()
    for shape in [(1, 1), (2, 1), (1, 2), (2, 2), (5, 2)]:
        assert fs.apply(np.full(shape, 0.4), op, 0.0, 0.5, on_error="raise").shape == shape


@pytest.mark.parametrize("op", ["sk_area_opening", "xsk2_diameter_opening"])
def test_two_rows(op):
    out = fs.apply(np.tile(LINE, (2, 1)), op, 0.0, 0.5, on_error="raise")
    assert np.allclose(out, np.tile(OPENED, (2, 1)))
