"""do_ocv_simple: characters that differ by a little ink in another place (0 / O, 1 / I / l, 8 / B, 5 / S, 6 / G)."""
import numpy as np
import pytest
from scipy import ndimage as ndi

from final_genuine import create_ocv_proj, do_ocv_simple

Y, X = np.ogrid[:102, :94]


def _line(a, b, width):
    dy, dx = b[0] - a[0], b[1] - a[1]
    f = np.clip(((Y - a[0]) * dy + (X - a[1]) * dx) / (dy * dy + dx * dx), 0, 1)
    return (Y - a[0] - f * dy) ** 2 + (X - a[1] - f * dx) ** 2 <= (width / 2) ** 2


def _ring(width=8.0):
    outer = ((Y - 48) / 32) ** 2 + ((X - 45) / 24) ** 2 <= 1
    return outer & ~(((Y - 48) / (32 - width)) ** 2 + ((X - 45) / (24 - width)) ** 2 <= 1)


BAR = _line((20, 45), (76, 45), 9)
GLYPHS = {
    "O": _ring(), "0 with a dot": _ring() | ((Y - 48) ** 2 + (X - 45) ** 2 <= 2.5 ** 2),
    "0 with a stroke": _ring() | _line((40, 48), (56, 42), 3),
    "l": BAR, "1": BAR | _line((20, 45), (29, 34), 6), "I": BAR | _line((19, 36), (19, 54), 5) | _line((77, 36), (77, 54), 5),
    "C": _ring() & ~((X > 45) & (abs(Y - 48) < 12)),
    "G": (_ring() & ~((X > 45) & (Y < 48) & (Y > 36))) | _line((48, 52), (48, 65), 6),
}


def _print(name, seed, turn=0.0, gain=1.0, shift=(0, 0)):
    a = ndi.gaussian_filter(ndi.rotate(GLYPHS[name].astype(float), turn, reshape=False, order=1), 0.6)
    return 0.125 + 0.75 * gain * ndi.shift(a, shift, order=1) + np.random.default_rng(seed).normal(0, 0.02, a.shape)


@pytest.fixture(scope="module", params=[1, 5], ids=["one print", "five prints"])
def models(request):
    turns = [0.0] if request.param == 1 else [0.0, 1.0, -1.0, 0.5, -0.5]
    return {g: create_ocv_proj([_print(g, i, t) for i, t in enumerate(turns)]) for g in GLYPHS}


@pytest.mark.parametrize("printed, asked", [
    ("O", "0 with a dot"), ("0 with a dot", "O"), ("O", "0 with a stroke"), ("0 with a stroke", "O"),
    ("1", "l"), ("l", "1"), ("I", "l"), ("l", "I"), ("1", "I"), ("C", "G"), ("G", "C")])
def test_the_other_character_is_not_ok(models, printed, asked):
    r = do_ocv_simple(_print(printed, 30, 1.0), models[asked])
    assert not r["ok"], r["measures"]


@pytest.mark.parametrize("name", sorted(GLYPHS))
def test_the_right_character_stays_ok(models, name):
    for seed, turn, gain, shift in ((40, 0.0, 1.0, (0, 0)), (41, 1.5, 0.85, (3, -4)), (42, -1.5, 1.1, (-2.4, 1.3))):
        r = do_ocv_simple(_print(name, seed, turn, gain, shift), models[name])
        assert r["ok"], (r["reason"], r["measures"])
        assert r["measures"]["apart"] < 0.04


@pytest.mark.parametrize("row, col, half", [(70, 130, 3), (12, 75, 3), (148, 75, 4), (75, 15, 2)])
def test_ink_far_from_the_character_is_not_ok(row, col, half):
    """Beyond the frame in which the two characters are compared: not compared, so not ok."""
    def wide(a):
        return np.pad(a, 30, constant_values=0.125)
    model = create_ocv_proj([wide(_print("l", 1))])
    clean = wide(_print("l", 2))
    r = do_ocv_simple(clean, model)
    assert r["ok"] and r["measures"]["outside"] == 0.0
    clean[row - half:row + half + 1, col - half:col + half + 1] = 0.875
    r = do_ocv_simple(clean, model)
    assert r["verdict"] == "unsure" and r["reason"] == "outside", r["measures"]
