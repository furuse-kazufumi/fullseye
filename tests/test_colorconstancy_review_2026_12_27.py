"""colorconstancy, independent review: what used to come out wrong without a word."""
import os
import sys
import warnings

import numpy as np
import pytest

import colorconstancy as C
import gfx2d

A = (2.2, 1.0, 0.28)                                     # an incandescent lamp in linear sRGB, green = 1
D50 = (1.19, 1.0, 0.72)


def _picture(seed=0, light=A, level=0.35, noise=0.003):
    """Linear picture of coloured squares with a 24 px card (reflectance as *level*), and the card's mask."""
    rng = np.random.default_rng(seed)
    refl = np.repeat(np.repeat(rng.uniform(0.05, 0.9, (6, 6, 3)), 16, 0), 16, 1)
    card = np.zeros((96, 96), bool)
    card[36:60, 36:60] = True
    refl[card] = 0.5
    lin = refl * np.array(light) * level / 0.5
    return np.clip(lin + rng.normal(0, noise, lin.shape), 0, 1), card


def _est(lin, card, **kw):
    return C.illuminant_estimate(gfx2d.linear_to_srgb(lin), reference=card, **kw)


def test_a_good_card_is_fit_for_pass_fail_and_says_what_it_cannot_see():
    for seed in range(20):
        lin, card = _picture(seed)
        r = _est(lin, card)
        assert r["method"] == "reference"                # reference= alone is enough
        assert r["for_pass_fail"] is True and r["notes"] == []
        assert r["card"]["uncertainty_deg"] < 0.1
    said = " ".join(r["not_checked"])
    assert "mixed light" in said and "spectrum" in said and "encoding" in said


@pytest.mark.parametrize("method", ["gray_world", "shades_of_gray", "gray_edge", "white_patch"])
def test_a_card_free_light_is_not_for_pass_fail_and_white_balance_says_it(method):
    img = gfx2d.linear_to_srgb(_picture(1)[0])
    r = C.illuminant_estimate(img, method, tiles=1)
    assert r["for_pass_fail"] is False
    assert r["notes"][0].startswith("for looks only, not for a pass / fail")
    with pytest.warns(UserWarning, match="not for a pass / fail"):
        C.white_balance(img, r)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        warnings.filterwarnings("ignore", message=".*are clipped")   # true of this picture, and another matter
        C.white_balance(img, r["illuminant"])            # three values by hand: no word about the light


def test_a_second_light_on_part_of_the_card_is_said():
    lin, card = _picture(2)
    lin[:, :43] *= np.array(D50) / np.array(A)
    r = _est(lin, card)
    assert not r["for_pass_fail"] and "does not see one light" in r["notes"][0]
    assert r["card"]["spread_deg"] > 10


def test_a_mask_half_off_the_card_is_said():
    n = 0
    for seed in range(20):
        lin, card = _picture(seed, level=0.2)
        n += not _est(lin, np.roll(card, 12, 1))["for_pass_fail"]
    assert n == 20


def test_an_uneven_but_one_coloured_card_is_not_said():
    lin, card = _picture(3)
    lin = np.clip(lin * np.linspace(0.6, 1.2, 96)[None, :, None], 0, 1)
    assert _est(lin, card)["for_pass_fail"]


def test_a_small_noisy_card_says_its_uncertainty():
    lin, card = _picture(4, level=0.03, noise=0.006)
    tiny = np.zeros_like(card)
    tiny[46:49, 46:49] = True
    r = _est(lin, tiny)
    assert not r["for_pass_fail"] and "small or noisy" in r["notes"][0]
    assert 0.5 < r["card"]["uncertainty_deg"] < 10


def test_a_flat_top_below_saturation_is_said():
    lin, card = _picture(5, level=0.62)
    img = np.minimum(gfx2d.linear_to_srgb(lin), 235 / 255)
    r = C.illuminant_estimate(img, reference=card)
    assert not r["for_pass_fail"] and "channel R stops at one value" in r["notes"][0]
    with pytest.raises(ValueError, match="saturated"):   # and the way out that the note names works
        C.illuminant_estimate(img, reference=card, saturation=0.92)


def test_12_bit_data_in_a_16_bit_image_is_said():
    lin, card = _picture(6)
    img = np.round(gfx2d.linear_to_srgb(lin) * 4095).astype(np.uint16)
    r = C.illuminant_estimate(img, reference=card)
    assert not r["for_pass_fail"] and "divide by 4095" in r["notes"][0]
    ok = C.illuminant_estimate(img / 4095.0, reference=card)
    assert ok["for_pass_fail"] and C._angle_deg(ok["illuminant"], A) < 0.1


def test_the_encoding_goes_along_with_the_estimate():
    lin, card = _picture(7)
    r = C.illuminant_estimate(lin, reference=card, encoding="linear")
    out = C.white_balance(lin, r)
    assert np.allclose(out, np.clip(lin / r["illuminant"], 0, 1), atol=1e-12)
    with pytest.raises(ValueError, match="estimated with encoding='linear'"):
        C.white_balance(lin, r, encoding="srgb")


def test_a_0_255_mask_is_one_card():
    lin, card = _picture(8)
    r = _est(lin, card.astype(np.uint8) * 255)
    assert r["mixed"] is None and r["card"]["labels"] == [255]


def test_one_clipped_card_of_two_is_refused():
    lin, card = _picture(9)
    lab = card.astype(int)
    lab[4:12, 4:12] = 2
    lin[lab == 2] = 1.0
    with pytest.raises(ValueError, match=r"card 2\) is saturated"):
        _est(lin, lab)


def test_card_value_takes_the_exposure_out():
    lin, card = _picture(10, level=0.3, noise=0.0)
    want = C.white_balance(lin, C.illuminant_estimate(lin, reference=card, encoding="linear"), card_value=0.3)
    assert np.allclose(want[card], 0.3, atol=1e-12)
    dim = lin * 0.6
    r = C.illuminant_estimate(dim, reference=card, encoding="linear")
    assert np.allclose(C.white_balance(dim, r, card_value=0.3), want, atol=1e-12)
    assert np.max(np.abs(C.white_balance(dim, r) - want)) > 0.1          # without it the exposure stays


def test_card_value_refusals_and_the_clipping_warning():
    lin, card = _picture(11)
    r = C.illuminant_estimate(lin, reference=card, encoding="linear")
    with pytest.raises(ValueError, match="needs an estimate from a card"):
        C.white_balance(lin, A, card_value=0.5)
    for v in (0.0, 1.5, True):
        with pytest.raises(ValueError, match="card_value must be"):
            C.white_balance(lin, r, card_value=v)
    with pytest.warns(UserWarning, match="are clipped"):
        C.white_balance(lin, r, card_value=0.9)


def test_gray_edge_leaves_the_edge_of_a_clipped_highlight_out():
    rng = np.random.default_rng(12)
    lin = rng.uniform(0.1, 0.4, (64, 64, 3)) * np.array(D50)
    base = C.illuminant_estimate(lin, "gray_edge", encoding="linear", tiles=1)["illuminant"]
    hot = lin.copy()
    hot[20:30, 20:30] = (1.0, 1.0, 0.3)                  # clipped in R and G: its edge is not the light's colour
    got = C.illuminant_estimate(hot, "gray_edge", encoding="linear", tiles=1)["illuminant"]
    assert C._angle_deg(base, got) < 1.5


def test_the_example_shows_why_a_card_is_not_enough_across_lamps():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(here, "examples"))
    try:
        import color_inspection_under_changing_light as ex
    finally:
        sys.path.pop(0)
    rows = {(r["light"].split()[0] + r["light"].split()[1], r["part"]): r for r in ex.run()}
    assert len(rows) == 6
    for (light, part), r in rows.items():
        assert (r["same_light"] <= ex.LIMIT) == (part == "good"), (light, part)      # card + good part: right 6 of 6
        assert r["verdict"] in (("pass", "second look") if part == "good" else ("fail", "second look"))
    assert rows[("incandescent2856", "wrong")]["card"] < ex.LIMIT                    # the card alone would pass it
    assert rows[("incandescent2856", "wrong")]["verdict"] == "second look"
    assert rows[("daylight5000", "good")]["plain"] > ex.LIMIT > rows[("daylight5000", "good")]["card"]
