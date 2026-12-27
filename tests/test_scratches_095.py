"""scratch_regions: thin lines found against noise and texture, with the threshold from the false regions allowed."""
import math

import numpy as np
import pytest

import scratches as S

N = 192


def _blur(a, s=0.7):
    r = int(math.ceil(3 * s))
    x = np.arange(-r, r + 1)
    k = np.exp(-0.5 * (x / s) ** 2)
    k /= k.sum()
    a = np.apply_along_axis(lambda v: np.convolve(np.pad(v, r, mode="edge"), k, "valid"), 0, a)
    return np.apply_along_axis(lambda v: np.convolve(np.pad(v, r, mode="edge"), k, "valid"), 1, a)


def _line(angle_deg, length, width, contrast, centre=(N / 2, N / 2)):
    """Profile of a line (dark for contrast > 0); angle counter-clockwise from +col, rows down."""
    th = math.radians(angle_deg)
    t = np.array([-math.sin(th), math.cos(th)])                 # (row, col) along the line
    rr, cc = np.mgrid[0:N, 0:N].astype(float)
    pr, pc = rr - centre[0], cc - centre[1]
    s = pr * t[0] + pc * t[1]
    d = np.abs(-pr * t[1] + pc * t[0])
    cover = np.clip(width / 2 - d + 0.5, 0, 1) if width >= 1 else np.clip(1 - d, 0, 1) * width
    cover = cover * np.clip(length / 2 - np.abs(s) + 0.5, 0, 1)
    return -contrast * cover, (d <= max(width / 2, 0.5) + 0.5) & (np.abs(s) <= length / 2)


def _scene(seed, line=None, background=0.0):
    rng = np.random.default_rng(seed)
    img = 100.0 + background
    prof, truth = (0.0, None) if line is None else _line(*line)
    return _blur(np.broadcast_to(img + prof, (N, N)).astype(float)) + rng.normal(0, 1, (N, N)), truth


def _hits(res, truth):
    lab = res["labels"]
    near = np.zeros_like(truth)
    for dr in (-2, -1, 0, 1, 2):
        for dc in (-2, -1, 0, 1, 2):
            near |= np.roll(np.roll(truth, dr, 0), dc, 1)
    return sorted(set(np.unique(lab[near & (lab > 0)]).tolist()))


def test_thin_scratch_is_found_with_depth_and_no_width():
    img, truth = _scene(1, (30.0, 100, 1.0, 3.0))
    res = S.scratch_regions(img, 0.1)
    hit = _hits(res, truth)
    assert len(hit) == 1
    reg = res["regions"][hit[0] - 1]
    assert 80 <= reg["length_px"] <= 120
    assert abs((reg["angle_deg"] - 30.0 + 90) % 180 - 90) < 5
    assert 2.0 <= reg["depth_px"] <= 4.0                       # 1 px x 3 gray levels
    assert math.isnan(reg["width_px"]) and math.isnan(reg["contrast"])
    assert "width x contrast" in reg["note"]
    assert 0 < reg["confidence"] <= 1 and reg["score_z"] > res["threshold_z"]


def test_wide_scratch_gives_width_and_contrast():
    img, truth = _scene(2, (120.0, 110, 5.0, 3.0))
    res = S.scratch_regions(img, 0.1, widths_px=(1.0, 3.0, 6.0))
    hit = _hits(res, truth)
    assert hit
    reg = max((res["regions"][h - 1] for h in hit), key=lambda r: r["length_px"])
    assert 3.5 <= reg["width_px"] <= 7.0
    assert 2.0 <= reg["contrast"] <= 4.0
    assert 11.0 <= reg["depth_px"] <= 19.0


def test_noise_alone_gives_about_the_false_regions_asked():
    found = [len(S.scratch_regions(_scene(10 + i)[0], 0.1)["regions"]) for i in range(4)]
    assert sum(found) <= 2


def test_fewer_false_regions_raise_the_threshold():
    img = _scene(20)[0]
    t1 = S.scratch_regions(img, 1.0)["threshold_z"]
    t2 = S.scratch_regions(img, 0.01)["threshold_z"]
    assert t2 > t1 + 0.3


def test_steps_and_ramps_are_not_scratches():
    rng = np.random.default_rng(3)
    rr, cc = np.mgrid[0:N, 0:N].astype(float)
    step = 8.0 * (cc > 0.4 * N + 0.3 * rr) + 0.05 * rr          # a sharp edge on a lighting ramp
    img = _blur(100 + step) + rng.normal(0, 1, (N, N))
    res = S.scratch_regions(img, 0.1)
    assert len(res["regions"]) <= 1


def test_polarity():
    img, truth = _scene(4, (75.0, 100, 1.0, -3.0))                # a light line
    assert _hits(S.scratch_regions(img, 0.1, polarity="light"), truth)
    assert not _hits(S.scratch_regions(img, 0.1, polarity="dark"), truth)
    both = S.scratch_regions(img, 0.1, polarity="both")
    hit = _hits(both, truth)
    assert hit and both["regions"][hit[0] - 1]["polarity"] == "light"


def test_streaks_give_a_note_with_their_angle():
    rng = np.random.default_rng(5)
    rr, cc = np.mgrid[0:N, 0:N].astype(float)
    th = math.radians(60.0)
    across = -rr * math.cos(th) - cc * math.sin(th)             # distance across lines at 60 deg CCW
    streaks = np.interp(across, np.arange(-400, 400), rng.normal(0, 2.0, 800))
    img = _blur(100 + streaks) + rng.normal(0, 1, (N, N))
    res = S.scratch_regions(img, 0.1)
    assert res["notes"]
    note = res["notes"][0]
    assert "streaks" in note
    ang = float(note.split("streaks at ")[1].split(" deg")[0])
    assert abs((ang - 60.0 + 90) % 180 - 90) < 8


@pytest.mark.parametrize("kw", [
    {"image": np.full((N, N), np.nan)},
    {"image": np.zeros((4, N, N))},
    {"image": np.zeros((20, 20))},
    {"false_per_image": 0},
    {"false_per_image": float("inf")},
    {"polarity": "grey"},
    {"lengths_px": (2,)},
    {"widths_px": (-1.0,)},
    {"background_px": 0},
    {"segments": 1},
    {"kth": 5},
    {"reference": np.zeros((10, 10))},
])
def test_refusals(kw):
    args = {"image": _scene(6)[0], "false_per_image": 0.1}
    args.update(kw)
    with pytest.raises(ValueError):
        S.scratch_regions(**args)


def test_a_strong_spot_is_not_a_scratch():
    rng = np.random.default_rng(7)
    img = _blur(np.full((N, N), 100.0)) + rng.normal(0, 1, (N, N))
    rr, cc = np.mgrid[0:N, 0:N]
    for r0, c0 in ((50, 60), (120, 140), (150, 40)):
        img -= 40.0 * np.exp(-((rr - r0) ** 2 + (cc - c0) ** 2) / (2 * 2.0 ** 2))      # deep dark spots
    res = S.scratch_regions(img, 0.1, lengths_px=(32, 64),
                            reference=S.scratch_reference([_scene(30 + i)[0] for i in range(3)], lengths_px=(32, 64)))
    assert len(res["regions"]) == 0


def test_a_deep_scratch_keeps_its_strength():
    img, truth = _scene(8, (45.0, 100, 2.0, 30.0))                 # 30 gray levels deep: far above the noise
    res = S.scratch_regions(img, 0.1, reference=[_scene(40 + i)[0] for i in range(3)])
    hit = _hits(res, truth)
    assert hit
    reg = res["regions"][hit[0] - 1]
    assert reg["score_z"] > 3 * res["threshold_z"] and reg["strength_vs_background"] > 3


def test_reference_learnt_once_gives_the_same_answer():
    goods = [_scene(50 + i)[0] for i in range(3)]
    img, truth = _scene(9, (10.0, 100, 1.0, 3.0))
    ref = S.scratch_reference(goods)
    a = S.scratch_regions(img, 0.1, reference=goods)
    b = S.scratch_regions(img, 0.1, reference=ref)
    assert a["threshold_z"] == b["threshold_z"] and np.array_equal(a["labels"], b["labels"])
    assert _hits(b, truth)
    with pytest.raises(ValueError, match="other settings"):
        S.scratch_regions(img, 0.1, reference=ref, segments=6)
    with pytest.raises(ValueError, match="learnt on images"):
        S.scratch_regions(img[:150, :150], 0.1, reference=ref)


def test_good_images_keep_the_false_count():
    ref = S.scratch_reference([_scene(60 + i)[0] for i in range(4)])
    found = [len(S.scratch_regions(_scene(70 + i)[0], 0.1, reference=ref)["regions"]) for i in range(4)]
    assert sum(found) <= 2


def test_glints_without_good_images_give_a_note():
    surfacegrow = pytest.importorskip("surfacegrow")          # comes with the grown surfaces
    surf = surfacegrow.grow_surface("shot_blast", (192, 192), 2.0, seed=1)
    im = surfacegrow.surface_image(surf, light_zenith_deg=75.0, light_azimuth_deg=30.0).mean(-1)
    img = 128 * im / np.median(im) + np.random.default_rng(1).normal(0, 2, im.shape)
    res = S.scratch_regions(img, 0.1, polarity="dark")
    notes = res["notes"]
    assert notes
    assert any("light and dark sides" in n for n in notes)
