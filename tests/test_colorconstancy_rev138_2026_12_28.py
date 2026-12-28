"""colorconstancy, second independent review (1.3.8): black cards, clipped parts, fine shadows, low caps, dim 16 bit."""
import itertools
import warnings

import numpy as np
import pytest

import colorconstancy as C

WARM, COOL = np.array([1.6, 1.0, 0.55]), np.array([0.65, 1.0, 1.5])


def _enc(x):                                             # the sRGB curve, written here on its own
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - 0.055)


def _angle(a, b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b)), np.dot(a, b)))


def _balance(*a, **k):
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        out = C.white_balance(*a, **k)
    return out, " ".join(str(v.message) for v in w)


def _scene(seed, light, level=0.4, noise=0.004, size=40):
    """Coloured squares and a grey card, linear, no channel above *level* on the card."""
    rng = np.random.default_rng(seed)
    refl = np.repeat(np.repeat(rng.uniform(0.05, 0.6, (6, 6, 3)), 16, 0), 16, 1)
    card = np.zeros((96, 96), bool)
    card[20:20 + size, 30:30 + size] = True
    refl[card] = 0.5
    lin = refl * light * level / (0.5 * np.max(light))
    return lin + rng.normal(0, noise, lin.shape), card


# ---- cards that cannot be read

@pytest.mark.parametrize("dark", [0.0, "noise"])
def test_the_order_of_the_cards_does_not_matter(dark):
    rng = np.random.default_rng(0)
    seen = []
    for order in itertools.permutations((1, 2, 3, 4)):
        img, lab = np.full((30, 100, 3), 0.2), np.zeros((30, 100), int)
        for j, (v, lit) in enumerate(zip(order, (0.2 * WARM, 0.2 * COOL, None, None))):
            at = np.s_[8:22, 4 + 24 * j:18 + 24 * j]
            lab[at] = v
            img[at] = lit if lit is not None else 0.0 if dark == 0.0 else np.maximum(rng.normal(0, 0.002, (14, 14, 3)), 0)
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            r = C.illuminant_estimate(img, reference=lab, encoding="linear")
        assert r["mixed"]["detected"] and not r["for_pass_fail"]
        assert r["card"]["unreadable"] == sorted(order[2:])
        assert np.isnan(r["mixed"]["lights"]).all(1).sum() == 2
        assert np.allclose(r["card"]["level"], 0.1 * (WARM + COOL))      # the black cards do not dilute it
        with pytest.raises(ValueError, match="mixed light"):
            C.white_balance(img, r)
        seen.append(r["mixed"]["spread_deg"])
    assert len(seen) == 24 and np.allclose(seen, _angle(WARM, COOL))


def test_a_black_card_next_to_a_good_one_is_said_and_the_good_one_answers():
    lin, card = _scene(1, WARM, noise=0)
    lab = card.astype(int) * 2
    lab[:8, :8], lin[:8, :8] = 1, 0
    r = C.illuminant_estimate(lin, reference=lab, encoding="linear")
    assert not r["for_pass_fail"] and "card 1 is too dark" in r["notes"][0]
    assert _angle(r["illuminant"], WARM) < 1e-6 and not r["mixed"]["detected"]
    out, _ = _balance(lin, r, card_value=0.5)
    assert np.allclose(out[card], 0.5)


def test_a_card_with_one_dark_channel_is_still_compared():
    img, lab = np.full((30, 60, 3), 0.2), np.zeros((30, 60), int)
    lab[8:22, 4:18], lab[8:22, 34:48] = 1, 2
    img[lab == 1] = (0.3, 0.2, 0.0)
    r = C.illuminant_estimate(img, reference=lab, encoding="linear")
    assert r["mixed"]["detected"] and "too dark in channel B" in " ".join(r["notes"])


# ---- clipped parts

def _parts():
    card = np.zeros((36, 48), bool)
    card[:24, :24] = True
    return np.full((36, 48, 3), 0.18), card


def test_parts_clipped_in_the_picture_are_counted_and_placed():
    refl, card = _parts()
    refl[:18, 24:], refl[18:, 24:] = (0.6, 0.2, 0.25), (0.8, 0.2, 0.25)
    img = np.minimum(refl * (2, 1, 0.75), 1)
    r = C.illuminant_estimate(img, reference=card, encoding="linear")
    assert r["for_pass_fail"]                            # the light is right; the parts are what is lost
    assert r["clipped"]["input"] == {"count": 864, "share": 0.5, "by_channel": [864, 0, 0], "box": (0, 24, 36, 48)}
    assert "clipped" in " ".join(r["not_checked"])
    (out, info), said = _balance(img, r, card_value=0.18, return_info=True)
    assert "864 in the picture" in said and "rows 0 to 35, columns 24 to 47" in said
    assert info["clipped_mask"][:, 24:].all() and not info["clipped_mask"][:, :24].any()
    assert np.allclose(out[~info["clipped_mask"]], refl[~info["clipped_mask"]])


@pytest.mark.parametrize("by_hand", [False, True])
def test_parts_that_go_above_1_are_counted_without_card_value(by_hand):
    refl, card = _parts()
    refl[:] = 0.27
    refl[:18, 24:], refl[18:, 24:] = (0.3, 0.4, 1.2), (0.3, 0.4, 1.35)
    img = refl * (1, 1, 0.4)
    r = C.illuminant_estimate(img, reference=card, encoding="linear")
    assert r["clipped"]["input"]["count"] == 0 and r["clipped"]["output"]["by_channel"] == [0, 0, 864]
    _, said = _balance(img, r["illuminant"] if by_hand else r, encoding="linear")
    assert "864 go above 1" in said


def test_a_part_capped_below_full_scale_is_counted():
    lin, card = _scene(2, WARM, level=0.4)
    cap = 206
    img = np.minimum(np.rint(255 * _enc(lin * 1.4)), cap).astype(np.uint8)
    r = C.illuminant_estimate(img, reference=card)
    assert (img[..., 0] == cap).mean() > 0.05            # the red of the bright squares, not of the card
    assert r["clip_levels"][0] == cap / 255 and r["clipped"]["input"]["by_channel"][0] == (img[..., 0] == cap).sum()


def test_a_few_clipped_pixels_are_in_the_result_without_a_warning():
    lin, card = _scene(3, WARM, noise=0)
    lin[90, 90] = 1.0
    r = C.illuminant_estimate(lin, reference=card, encoding="linear")
    (_, info), said = _balance(lin, r, return_info=True)
    assert said == "" and info["clipped"]["input"]["count"] == 1 and info["clipped_mask"][90, 90]


# ---- a second light in a fine pattern

@pytest.mark.parametrize("period", [4, 7, 12])
@pytest.mark.parametrize("axis", [0, 1])
def test_slat_shadows_under_a_second_light_are_said(period, axis):
    n = 0
    for seed in range(10):
        lin, card = _scene(seed, WARM, noise=0)
        shade = card & (np.indices(card.shape)[axis] % period < max(1, period // 4))
        lin[shade] = lin[shade] / WARM * COOL * 0.3
        lin += np.random.default_rng(seed).normal(0, 0.004, lin.shape)
        r = C.illuminant_estimate(np.rint(255 * _enc(lin)).astype(np.uint8), reference=card)
        n += not r["for_pass_fail"] and "does not see one light" in " ".join(r["notes"])
    assert n == 10


def test_slat_shadows_of_the_same_light_are_not_said():
    for seed in range(20):
        lin, card = _scene(seed, WARM, noise=0)
        lin[np.indices(card.shape)[1] % 9 < 3] *= 0.15
        lin += np.random.default_rng(seed).normal(0, 0.003, lin.shape)
        r = C.illuminant_estimate(np.rint(255 * _enc(lin)).astype(np.uint8), reference=card)
        assert r["for_pass_fail"], r["notes"]
        assert _angle(r["illuminant"], WARM) < 0.5


# ---- a cap below full scale

@pytest.mark.parametrize("levels", [1, 3, 6])
@pytest.mark.parametrize("light", [(2.0, 1.0, 0.65), (1.02, 1.0, 0.6)])          # red alone, red and green
def test_a_low_cap_is_said_however_few_codes_the_others_have(levels, light):
    card = np.zeros((36, 48), bool)
    card[:24, :24] = True
    lin = np.full((36, 48, 3), (0.16, 0.24, 0.17)) * light
    value = (0.47 if light[0] == 2 else 0.9) * (1 + 0.017 * (np.indices(card.shape)[1] % levels))
    lin[card] = value[card, None] * light
    if levels == 1:                                      # flat but for the sensor's noise
        lin += np.random.default_rng(0).normal(0, 0.004, lin.shape)
    img = np.minimum(np.rint(255 * _enc(lin)), 235).astype(np.uint8)
    r = C.illuminant_estimate(img, reference=card)
    assert not r["for_pass_fail"] and "stops at one value" in r["notes"][0]


def test_a_white_card_that_is_the_brightest_thing_is_not_taken_for_clipped():
    ok = 0
    for seed in range(200):
        rng = np.random.default_rng(seed)
        lin, card = _scene(seed, np.array([1.0, 1.0, rng.uniform(0.9, 1.0)]), rng.uniform(0.6, 0.85),
                           rng.uniform(0.0003, 0.003), int(rng.integers(5, 60)))
        ok += C.illuminant_estimate(np.rint(255 * _enc(lin)).astype(np.uint8), reference=card)["for_pass_fail"]
    assert ok >= 198


def test_an_all_flat_card_at_the_top_says_that_clipping_cannot_be_seen():
    img, card = np.full((20, 20, 3), 60, np.uint8), np.zeros((20, 20), bool)
    card[:9, :9] = True
    img[card] = 235
    r = C.illuminant_estimate(img, reference=card)
    assert "clipped below saturation" in " ".join(r["not_checked"])


# ---- the full scale

def test_a_dim_linear_16_bit_picture_is_fit_and_says_what_is_open():
    img, card = np.full((36, 48, 3), (4800, 7200, 4800), np.uint16), np.zeros((36, 48), bool)
    card[:24, :24] = True
    img[card] = (12240, 8160, 4080)
    r = C.illuminant_estimate(img, reference=card, encoding="linear")
    assert r["for_pass_fail"] and np.allclose(r["illuminant"], (1.5, 1, 0.5))
    assert "full_scale=16383" in " ".join(r["not_checked"])
    told = C.illuminant_estimate(img, reference=card, encoding="linear", full_scale=65535)
    assert told["for_pass_fail"] and "full scale" not in " ".join(told["not_checked"])


def test_full_scale_settles_a_dim_srgb_picture_both_ways():
    lin, card = _scene(4, WARM, level=0.035, noise=0.0002)
    dim = np.rint(65535 * _enc(lin)).astype(np.uint16)
    assert dim.max() <= 16383
    r = C.illuminant_estimate(dim, reference=card)
    assert not r["for_pass_fail"] and "cannot tell" in r["notes"][0]
    r = C.illuminant_estimate(dim, reference=card, full_scale=65535)
    assert r["for_pass_fail"] and _angle(r["illuminant"], WARM) < 0.2
    lin, card = _scene(5, WARM)
    packed = np.rint(4095 * _enc(lin)).astype(np.uint16)
    r = C.illuminant_estimate(packed, reference=card, full_scale=4095)
    assert r["for_pass_fail"] and _angle(r["illuminant"], WARM) < 0.2
    out, _ = _balance(packed, r)                         # the scale goes along with the estimate
    assert np.allclose(out, _balance(packed / 4095.0, C.illuminant_estimate(packed / 4095.0, reference=card))[0])
    with pytest.raises(ValueError, match="estimated with full_scale"):
        C.white_balance(packed, r, full_scale=65535)


def test_packed_linear_data_with_the_card_at_the_sensor_end_is_not_fit():
    lin, card = _scene(6, WARM, level=1.2)
    img = np.rint(4095 * np.clip(lin, 0, 1)).astype(np.uint16)
    r = C.illuminant_estimate(img, reference=card, encoding="linear")
    assert not r["for_pass_fail"]
    with pytest.raises(ValueError, match="saturated"):
        C.illuminant_estimate(img, reference=card, encoding="linear", full_scale=4095)


def test_16_bit_data_in_a_32_bit_image_is_said():
    lin, card = _scene(7, WARM)
    img = np.rint(65535 * _enc(lin)).astype(np.int32)
    assert "65535" in C.illuminant_estimate(img, reference=card)["notes"][0]
    assert C.illuminant_estimate(img, reference=card, full_scale=65535)["for_pass_fail"]


@pytest.mark.parametrize("bad", [0, -1, True, float("nan"), "4095", 100])
def test_full_scale_refusals(bad):
    lin, card = _scene(8, WARM)
    with pytest.raises(ValueError, match="full_scale"):
        C.illuminant_estimate(np.rint(255 * _enc(lin)).astype(np.uint8), reference=card, full_scale=bad)


# ---- one even surface is not a clipped one

@pytest.mark.parametrize("red, seed", [(0.61, 1), (0.73, 2), (0.56, 3)])
def test_a_surface_of_one_even_red_is_not_taken_for_clipped(red, seed):
    rng = np.random.default_rng(seed)
    refl, card = rng.uniform(0.11, 0.27, (38, 62, 3)), np.zeros((38, 62), int)
    card[1:11, 2:19], card[2:12, 29:51] = 1, 2
    refl[card > 0] = rng.uniform(0.13, 0.22, (np.count_nonzero(card), 1))
    refl[16:, 9:51, 0] = red
    light = np.array([1.14, 1.0, 0.94])
    r = C.illuminant_estimate(refl * light, reference=card, encoding="linear")
    (out, info), said = _balance(refl * light, r, return_info=True)
    assert r["for_pass_fail"] and r["clipped"]["count"] == 0 and not info["clipped_mask"].any() and said == ""
    assert np.allclose(out, refl, rtol=0, atol=1e-12)
    open_ = " ".join(r["not_checked"])                    # what cannot be told is said
    assert "one even surface" in open_ and "924 pixels" in open_


def test_the_same_surface_clipped_with_its_noise_is_still_counted():
    rng = np.random.default_rng(4)
    refl, card = rng.uniform(0.11, 0.27, (38, 62, 3)), np.zeros((38, 62), bool)
    card[1:11, 2:19] = True
    refl[card] = 0.18
    refl[16:, 9:51, 0] = 0.7 + rng.normal(0, 0.01, (22, 42))
    img = np.minimum(refl, 0.695)
    r = C.illuminant_estimate(img, reference=card, encoding="linear")
    assert r["clip_levels"][0] == 0.695 and r["clipped"]["input"]["by_channel"][0] == (img[..., 0] == 0.695).sum() > 400


def test_all_channels_that_stop_at_one_value_are_counted():
    refl, card = _parts()
    refl[:, 24:] = (0.7, 0.7, 0.7)
    low = np.random.default_rng(6).uniform(0.2, 0.5, (36, 24))
    for c in range(3):                                   # in each third another channel is below the cap
        refl[c::3, 24:, c] = low[c::3]
    r = C.illuminant_estimate(refl, reference=card, encoding="linear")
    assert (r["clip_levels"] == 0.7).all()
