"""colorconstancy: the light's colour from a grey card or from the scene, white balance, saturation, mixed light."""
import numpy as np
import pytest

import colorconstancy as C
import gfx2d

WARM = (1.45, 1.0, 0.55)
COOL = (0.8, 1.0, 1.35)


def _scene(seed, light, split=None, size=96, glare=0.0):
    rng = np.random.default_rng(seed)
    k = 6
    cell = size // k
    refl = np.repeat(np.repeat(rng.uniform(0.05, 0.9, (k, k, 3)), cell, 0), cell, 1)
    card = np.zeros((size, size), bool)
    card[size // 2 - 8:size // 2 + 8, size // 2 - 8:size // 2 + 8] = True
    refl[card] = 0.5
    L = np.ones((size, size, 3)) * np.array(light)
    if split is not None:
        L[:, size // 2:] = np.array(split)
    lin = refl * L * 0.7
    if glare:
        rr, cc = np.mgrid[0:size, 0:size]
        lin = lin + glare * np.exp(-((rr - 20) ** 2 + (cc - 70) ** 2) / 200.0)[..., None] * np.array(light)
    lin = np.clip(lin + rng.normal(0, 0.003, lin.shape), 0, 1)
    return gfx2d.linear_to_srgb(lin), gfx2d.linear_to_srgb(np.clip(refl * 0.7, 0, 1)), card


def test_a_grey_card_gives_the_light():
    img, _, card = _scene(1, WARM)
    r = C.illuminant_estimate(img, "reference", reference=card)
    assert C._angle_deg(r["illuminant"], WARM) < 0.2
    assert abs(r["illuminant"][1] - 1) < 1e-12 and np.allclose(r["gains"] * r["illuminant"], 1)
    assert r["mixed"] is None and r["notes"] == [] and r["for_pass_fail"]


def test_white_balance_with_the_card_gives_back_the_colours():
    img, truth, card = _scene(2, COOL)
    wb = C.white_balance(img, C.illuminant_estimate(img, "reference", reference=card))
    assert np.max(np.abs(wb[card] - truth[card])) < 0.02


def test_white_balance_is_exact_on_a_noise_free_linear_image():
    rng = np.random.default_rng(3)
    refl = rng.uniform(0.05, 0.6, (20, 20, 3))
    lin = refl * np.array(WARM)
    out = C.white_balance(lin, np.array(WARM) * 2.0, encoding="linear")
    assert np.max(np.abs(out - refl)) < 1e-12


@pytest.mark.parametrize("method", ["gray_world", "shades_of_gray", "gray_edge", "white_patch"])
def test_card_free_methods_find_a_strong_cast_and_say_what_they_assume(method):
    img, _, _ = _scene(4, WARM)
    r = C.illuminant_estimate(img, method)
    assert C._angle_deg(r["illuminant"], WARM) < 15
    assert C._angle_deg(r["illuminant"], (1, 1, 1)) > 15
    assert "assumes" in r["notes"][0]


def test_gray_world_on_a_linear_image_is_the_channel_means():
    rng = np.random.default_rng(5)
    lin = rng.uniform(0.1, 0.9, (30, 30, 3))
    r = C.illuminant_estimate(lin, "gray_world", encoding="linear", tiles=1)
    m = lin.reshape(-1, 3).mean(0)
    assert np.allclose(r["illuminant"], m / m[1], atol=1e-12)


def test_shades_of_gray_with_p_1_is_gray_world():
    img, _, _ = _scene(6, COOL)
    a = C.illuminant_estimate(img, "gray_world", tiles=1)["illuminant"]
    b = C.illuminant_estimate(img, "shades_of_gray", p=1.0, tiles=1)["illuminant"]
    assert np.allclose(a, b, atol=1e-12)


def test_saturated_pixels_are_left_out_and_said():
    img, _, _ = _scene(7, WARM, glare=3.0)
    r = C.illuminant_estimate(img, "white_patch")
    assert r["saturated_share"] > 0.05 and any("saturated" in n for n in r["notes"])


def test_a_saturated_card_is_refused():
    img, _, card = _scene(8, WARM)
    img = img.copy()
    img[card] = 1.0
    with pytest.raises(ValueError, match="saturated"):
        C.illuminant_estimate(img, "reference", reference=card)


def test_two_cards_under_two_lights_say_mixed_and_white_balance_refuses():
    img, _, _ = _scene(9, WARM, split=COOL)
    lab = np.zeros(img.shape[:2], int)
    lab[40:52, 10:22] = 1
    lab[40:52, 74:86] = 2
    lin = gfx2d.srgb_to_linear(img)
    L = np.where((np.arange(96) >= 48)[None, :, None], np.array(COOL), np.array(WARM))
    lin = np.where(lab[..., None] > 0, 0.35 * L, lin)
    img = gfx2d.linear_to_srgb(lin)
    r = C.illuminant_estimate(img, "reference", reference=lab)
    assert r["mixed"]["detected"] and r["mixed"]["spread_deg"] > 20
    assert C._angle_deg(r["mixed"]["lights"][0], WARM) < 0.5 and C._angle_deg(r["mixed"]["lights"][1], COOL) < 0.5
    with pytest.raises(ValueError, match="mixed light"):
        C.white_balance(img, r)
    C.white_balance(img, r["mixed"]["lights"][0])                       # a light given by hand is taken


def test_two_cards_under_one_light_are_not_mixed():
    img, _, _ = _scene(10, WARM)
    lab = np.zeros(img.shape[:2], int)
    lab[40:52, 10:22] = 1
    lab[40:52, 74:86] = 2
    lin = np.where(lab[..., None] > 0, 0.35 * np.array(WARM), gfx2d.srgb_to_linear(img))
    r = C.illuminant_estimate(gfx2d.linear_to_srgb(lin), "reference", reference=lab)
    assert not r["mixed"]["detected"]


def test_a_strong_trend_of_the_light_is_found_without_a_card():
    rng = np.random.default_rng(11)
    refl = rng.uniform(0.2, 0.8, (96, 96, 3))                           # fine grain: each piece averages to grey
    t = np.linspace(0, 1, 96)[None, :, None]
    lin = refl * ((1 - t) * np.array(WARM) + t * np.array(COOL)) * 0.6
    r = C.illuminant_estimate(lin, "gray_world", encoding="linear")
    assert r["mixed"]["detected"] and r["mixed"]["p_value"] <= 0.002
    with pytest.warns(UserWarning, match="mixed light"):                # one light on a coloured scene looks the same
        C.white_balance(lin, r, encoding="linear")


def test_one_light_on_a_fine_grained_scene_is_not_mixed():
    rng = np.random.default_rng(12)
    lin = rng.uniform(0.2, 0.8, (96, 96, 3)) * np.array(WARM) * 0.6
    r = C.illuminant_estimate(lin, "gray_world", encoding="linear")
    assert not r["mixed"]["detected"]


def test_the_mixed_test_is_repeatable():
    img, _, _ = _scene(13, WARM, split=COOL)
    a = C.illuminant_estimate(img, "shades_of_gray")["mixed"]
    b = C.illuminant_estimate(img, "shades_of_gray")["mixed"]
    assert a["p_value"] == b["p_value"] and a["detected"] == b["detected"]


def test_uint8_input_is_scaled():
    img, _, card = _scene(14, WARM)
    a = C.illuminant_estimate(np.round(img * 255).astype(np.uint8), "reference", reference=card)["illuminant"]
    assert C._angle_deg(a, WARM) < 0.5


@pytest.mark.parametrize("kw, msg", [
    (dict(method="sharpest"), "method must be"),
    (dict(method="reference"), "needs reference"),
    (dict(method="gray_world", reference=np.ones((8, 8), bool)), "is for method 'reference'"),
    (dict(method="reference", reference=np.ones((7, 8), bool)), "reference must be"),
    (dict(method="reference", reference=np.zeros((8, 8), bool)), "9 or more"),
    (dict(p=0.5), "p must be"),
    (dict(sigma=0.0), "sigma must be"),
    (dict(percentile=20), "percentile must be"),
    (dict(tiles=0), "tiles must be"),
    (dict(mask=np.zeros((8, 8), bool)), "mask must be"),
    (dict(encoding="gamma"), "encoding must be"),
])
def test_refusals(kw, msg):
    img = np.full((8, 8, 3), 0.4)
    with pytest.raises(ValueError, match=msg):
        C.illuminant_estimate(img, **kw)


def test_bad_images_and_lights_are_refused():
    with pytest.raises(ValueError, match="must be an"):
        C.illuminant_estimate(np.zeros((8, 8)))
    with pytest.raises(ValueError, match="finite and in"):
        C.illuminant_estimate(np.full((8, 8, 3), 1.5))
    with pytest.raises(ValueError, match="no unsaturated"):
        C.illuminant_estimate(np.ones((8, 8, 3)))
    with pytest.raises(ValueError, match="3 positive"):
        C.white_balance(np.full((8, 8, 3), 0.4), (1.0, 0.0, 1.0))
