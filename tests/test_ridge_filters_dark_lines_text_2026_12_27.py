"""xsk_meijering / xsk_sato: dark lines only, and the text says so"""
import warnings

import numpy as np
import pytest

pytest.importorskip("skimage")
import fullseye as fs


def ap(im, name, a=0.5, b=0.5):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.asarray(fs.apply(im, name, a, b, on_error="raise"))


def doc(name):
    import ops
    op = next(o for o in ops.REGISTRY if o.name == name)
    return op.doc or op.fn.__doc__ or ""


@pytest.mark.parametrize("name", ["xsk_meijering", "xsk_sato"])
def test_polarity_and_text(name):
    br = np.full((64, 64), 0.2); br[:, 31:33] = 0.8
    assert ap(br, name)[32, 31] < 0.01 and ap(1 - br, name)[32, 31] > 0.9
    assert "暗い線だけ" in doc(name)
