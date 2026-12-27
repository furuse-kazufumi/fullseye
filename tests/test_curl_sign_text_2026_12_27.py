"""Text only. Truth: a rigid turn by the angular rate w has the curl 2 w; the text must say which turn is positive."""
import numpy as np
import filters_flow as ff
import pivops
import sceneflow


def test_sign_is_stated_and_true():
    r, c = np.mgrid[:9, :9] - 4.0
    row, col = -c, r                                        # the right side moves up: counter-clockwise on the screen
    assert np.allclose(ff.derivate_vector_field(row, col, "curl"), 2)
    assert np.allclose(pivops.piv_vorticity(np.stack([row, col])), 2)
    assert np.allclose(sceneflow.flow_curl(col, row), -2)
    text = ff.derivate_vector_field.__doc__
    assert "flow_curl" in text and "piv_vorticity" in text and "反時計回りが正" in text
