"""do_ocv_simple: a printed character against the training images of create_ocv_proj."""
import numpy as np
import pytest

import final_genuine as F

pytest.importorskip("skimage")
ndi = pytest.importorskip("scipy.ndimage")

STROKES = {"E": [(20, 20, 90, 28), (20, 20, 28, 64), (51, 20, 59, 58), (82, 20, 90, 64)],       # r0, c0, r1, c1
           "F": [(20, 20, 90, 28), (20, 20, 28, 64), (51, 20, 59, 58)],
           "H": [(20, 20, 90, 28), (20, 56, 90, 64), (51, 20, 59, 64)]}


def _char(ch, angle=0.0, seed=None, noise=0.02):
    a = np.zeros((111, 85))
    for r0, c0, r1, c1 in STROKES[ch]:
        a[r0:r1, c0:c1] = 1.0
    a = ndi.gaussian_filter(ndi.rotate(a, angle, reshape=False, order=1), 0.7)
    return a if seed is None else a + np.random.default_rng(seed).normal(0, noise, a.shape)


@pytest.fixture(scope="module", params=[1, 5], ids=["one training image", "five"])
def model(request):
    rng = np.random.default_rng(3)
    return F.create_ocv_proj([_char("E", rng.uniform(-1.5, 1.5) if request.param > 1 else 0.0, seed=s)
                              for s in range(request.param)])


def test_good_prints_are_ok(model):
    for angle, gain, seed in ((0, 1.0, 11), (1.5, 0.85, 12), (-1.5, 1.1, 13)):
        r = F.do_ocv_simple(gain * _char("E", angle, seed), model)
        assert r["ok"] and r["verdict"] == "ok", (r["reason"], r["measures"])
    shifted = np.roll(_char("E", 0, 14), (5, -4), (0, 1))
    assert F.do_ocv_simple(shifted, model)["ok"]


def _missing(a):
    a = a.copy()
    a[45:65, 36:60] = 0.0
    return a


@pytest.mark.parametrize("name, image, reason", [
    ("F", _char("F"), None), ("H", _char("H"), None), ("missing", _missing(_char("E")), "piece"),
    ("faint", 0.4 * _char("E"), "contrast"), ("thin", ndi.grey_erosion(_char("E"), size=5), None),
    ("fat", ndi.grey_dilation(_char("E"), size=7), None), ("smeared", ndi.gaussian_filter(_char("E"), 4), None),
    ("blank", np.zeros((111, 85)), "no ink")], ids=lambda v: v if isinstance(v, str) else "")
def test_defects_are_never_ok(model, name, image, reason):
    r = F.do_ocv_simple(image + np.random.default_rng(5).normal(0, 0.02, image.shape), model)
    assert not r["ok"] and r["verdict"] in ("defect", "unsure"), (name, r["measures"])
    if reason:
        assert r["reason"] == reason


def test_dark_ink_gives_the_same_answer(model):
    dark = {"images": 1.0 - model["images"]}
    for im in (_char("E", 1.0, 21), _char("F", 0.0, 22)):
        a, b = F.do_ocv_simple(im, model), F.do_ocv_simple(1.0 - im, dark, polarity="dark")
        assert a["verdict"] == b["verdict"] and a["reason"] == b["reason"]
        assert b["quality"] == pytest.approx(a["quality"], abs=1e-6)


def test_the_answers_of_create_ocv_proj_and_bad_input():
    ims = [_char("E", 0, s) for s in range(4)]
    m = F.create_ocv_proj(ims)
    assert np.array_equal(m["mean"], np.mean(ims, axis=0)) and np.array_equal(m["std"], np.std(ims, axis=0) + 1e-6)
    odd = F.do_ocv_simple(ims[0], F.create_ocv_proj(ims + [_char("H", 0, 9)]))
    assert len(odd["notes"]) > 0
    assert any("training image 4" in n for n in odd["notes"])
    for args, text in ((((ims[0]), {"mean": 0}), "training images"), ((np.zeros(5), m), "2-D"),
                       ((ims[0], F.create_ocv_proj([np.zeros((30, 30))])), "no ink")):
        with pytest.raises(ValueError, match=text):
            F.do_ocv_simple(*args)
    with pytest.raises(ValueError, match="polarity"):
        F.do_ocv_simple(ims[0], m, polarity="grey")
