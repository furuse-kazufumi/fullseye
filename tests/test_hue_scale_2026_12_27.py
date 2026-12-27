"""hue scale of trans_from_rgb is stated; the colour rule closes the hue circle on that scale"""
import warnings

import numpy as np
import pytest

import fullseye as fs


def ap(im, name, a=0.5, b=0.5):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.asarray(fs.apply(im, name, a, b, on_error="raise"))


def doc(name):
    import ops
    op = next(o for o in ops.REGISTRY if o.name == name)
    return op.doc or op.fn.__doc__ or ""


def test_text_states_the_scale():
    blue = ap(np.ones((4, 4, 3)) * (0.0, 0.0, 1.0), "trans_from_rgb", 0.0)[0, 0, 0]
    assert blue == 120 / 255                                                # 240 deg / 2 / 255: OpenCV scale
    assert "0〜180/255" in doc("trans_from_rgb") and "180 / 255" in doc("trans_to_rgb")


def test_hue_distance_wraps():
    # hue 358 deg is 2 deg away from a rule centred on 0 deg: 1 step of 10 -> score 0.9
    import colorsys
    import laneops
    rgb = np.ones((5, 5, 3)) * colorsys.hsv_to_rgb(358 / 360, 1.0, 1.0)
    out = laneops.color_rule_mask(rgb, {"yellow_hue_center": 0.0})
    assert np.allclose(out["yellow_score"], 0.9)
