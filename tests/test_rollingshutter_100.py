"""rollingshutter: distort and correct for translation, rotation and vibration, flags, estimates, refusals."""
import math

import numpy as np
import pytest

import rollingshutter as R

H = W = 96
LT = 4e-5


def _texture(seed=0, n=H):
    rng = np.random.default_rng(seed)
    k = np.hypot(*np.meshgrid(np.fft.fftfreq(n), np.fft.fftfreq(n), indexing="ij"))
    z = np.real(np.fft.ifft2(np.fft.fft2(rng.normal(size=(n, n))) * np.exp(-(k / 0.08) ** 2)))
    return (z - z.min()) / np.ptp(z)


MOTIONS = [{"kind": "translation", "velocity_px_s": (0.0, 1500.0)},
           {"kind": "translation", "velocity_px_s": (800.0, 0.0)},
           {"kind": "rotation", "omega_deg_s": 400.0},
           {"kind": "vibration", "amplitude_px": (0.5, 1.5), "frequency_hz": 300.0, "phase_deg": 20.0}]


@pytest.mark.parametrize("motion", MOTIONS)
def test_correct_undoes_distort(motion):
    img = _texture()
    d = R.rs_distort(img, motion, LT)
    assert np.nanmax(np.abs(d - img)) > 0.02                      # it did distort
    c = R.rs_correct(np.nan_to_num(d), motion, LT)
    ok = (c["flags"] == 0)
    ok[:6], ok[-6:], ok[:, :6], ok[:, -6:] = False, False, False, False
    assert np.max(np.abs(c["image"] - img)[ok]) < 0.03
    assert np.all(np.isnan(c["image"][c["flags"] == 1]))


def test_the_reference_row_does_not_move():
    img = _texture(1)
    m = {"kind": "translation", "velocity_px_s": (0.0, 2000.0)}
    d = R.rs_distort(img, m, LT, reference_row=40)
    assert np.allclose(d[40, 10:-10], img[40, 10:-10], atol=1e-9)
    assert not np.allclose(d[80, 10:-10], img[80, 10:-10], atol=1e-3)


def test_a_dot_moves_back_to_where_it_was():
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    img = np.exp(-((yy - 70) ** 2 + (xx - 40) ** 2) / 8.0)
    m = {"kind": "translation", "velocity_px_s": (0.0, 3000.0)}
    d = R.rs_distort(img, m, LT)
    shift = 3000.0 * (70 - (H - 1) / 2) * LT
    cen = lambda a: ((a * xx).sum() / a.sum())
    assert cen(np.nan_to_num(d)) == pytest.approx(40 + shift, abs=0.05)
    assert cen(np.nan_to_num(R.rs_correct(np.nan_to_num(d), m, LT)["image"])) == pytest.approx(40, abs=0.05)


def test_rows_that_fold_are_not_seen():
    img = _texture(2)
    m = {"kind": "translation", "velocity_px_s": (0.97 / LT, 0.0)}      # near one row per row time
    c = R.rs_correct(img, m, LT)
    assert (c["flags"] == 1).mean() > 0.5 and c["notes"]


def test_depth_steps_are_flagged_and_without_depth_it_is_said():
    img = _texture(3)
    z = np.where(np.arange(W)[None, :] < W // 2, 1.0, 1.5) * np.ones((H, 1))
    m = {"kind": "translation", "velocity_px_s": (0.0, 3000.0)}
    c = R.rs_correct(img, m, LT, depth=z, depth_ref=1.25)
    f2 = c["flags"] == 2
    assert f2.any() and np.all(np.abs(np.nonzero(f2)[1] - W // 2) < 8)    # the step moved by up to 6 px
    plain = R.rs_correct(img, m, LT)
    assert any("every point is taken to move alike" in n for n in plain["notes"])


def test_two_pictures_give_the_translation():
    S = _texture(4, 320)
    m = R._motions({"kind": "translation", "velocity_px_s": (500.0, 2500.0)}, (H, W), "t")
    T = 0.004

    def frame(t0):
        rr, cc = np.mgrid[0:H, 0:W].astype(float)
        t = t0 + (rr - (H - 1) / 2) * LT
        dr, dc = R._disp(m, t, rr, cc, 1.0)
        return R._sample(S, rr - dr + 100, cc - dc + 100)[0]

    est = R.rs_estimate_motion(frame(0.0), frame(T), T, LT, block_px=24)
    v = est["motion"][0]["velocity_px_s"]
    assert v[0] == pytest.approx(500.0, abs=40) and v[1] == pytest.approx(2500.0, abs=60)
    assert est["residual_px"] < 0.3


@pytest.mark.parametrize("kind", ["blank", "stripes"])
def test_no_clue_is_refused(kind):
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    img = np.full((H, W), 0.5) if kind == "blank" else 0.5 + 0.4 * np.sin(2 * np.pi * xx / 9.0)
    with pytest.raises(ValueError, match="blank picture or from stripes"):
        R.rs_estimate_motion(img, np.roll(img, 3, axis=1), 0.01, LT, block_px=24)


def test_a_grid_is_noted():
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    img = 0.5 + 0.2 * np.sin(2 * np.pi * xx / 12.0) + 0.2 * np.sin(2 * np.pi * yy / 12.0)
    est = R.rs_estimate_motion(img, np.roll(img, (2, 5), axis=(0, 1)), 0.01, LT, block_px=24)
    assert any("repeating pattern" in n for n in est["notes"])


def test_a_bent_edge_gives_the_vibration_and_the_angle_gives_the_speed():
    r = np.arange(0, 200, 2.0)
    t = (r - 99.5) * 2e-5
    c = 50 + 1.5 * np.sin(2 * np.pi * 700 * t)
    est = R.rs_estimate_from_line(np.column_stack([r, c]), 2e-5, height=200)
    vib = [m for m in est["motion"] if m["kind"] == "vibration"][0]
    assert vib["frequency_hz"] == pytest.approx(700, rel=0.05) and vib["amplitude_px"][1] == pytest.approx(1.5, rel=0.1)
    assert any("true_angle_deg" in n for n in est["notes"])
    c2 = 50 + 3000 * t
    est2 = R.rs_estimate_from_line(np.column_stack([r, c2]), 2e-5, true_angle_deg=90.0, height=200)
    tr = [m for m in est2["motion"] if m["kind"] == "translation"][0]
    assert tr["velocity_px_s"][1] == pytest.approx(3000, rel=1e-6)


@pytest.mark.parametrize("call, msg", [
    (lambda: R.rs_correct(np.zeros((3, 3)), MOTIONS[0], LT), "must be"),
    (lambda: R.rs_correct(np.zeros((8, 8)), MOTIONS[0], 0.0), "line_time_s"),
    (lambda: R.rs_correct(np.zeros((8, 8)), {"kind": "spin"}, LT), "kind"),
    (lambda: R.rs_correct(np.zeros((8, 8)), {"kind": "translation"}, LT), "takes"),
    (lambda: R.rs_correct(np.zeros((8, 8)), {"kind": "translation", "velocity_px_s": (1, 2), "x": 1}, LT), "takes"),
    (lambda: R.rs_correct(np.zeros((8, 8)), MOTIONS[0], LT, depth=np.zeros((8, 8))), "depth"),
    (lambda: R.rs_correct(np.full((8, 8), np.nan), MOTIONS[0], LT), "finite"),
    (lambda: R.rs_correct(np.full((8, 8), np.inf), MOTIONS[0], LT), "finite"),
    (lambda: R.rs_estimate_motion(np.zeros((8, 8)), np.zeros((9, 9)), 0.01, LT), "same shape"),
    (lambda: R.rs_estimate_motion(np.zeros((32, 32)), np.zeros((32, 32)), 0.01, LT, model="affine"), "model"),
    (lambda: R.rs_estimate_from_line(np.zeros((5, 2)), LT), "8 or more"),
    (lambda: R.rs_estimate_from_line(np.column_stack([np.zeros(10), np.arange(10)]), LT), "8 rows"),
])
def test_refusals(call, msg):
    with pytest.raises(ValueError, match=msg):
        call()


def test_the_output_of_distort_goes_into_correct_as_it_is():
    img = _texture(5)
    d = R.rs_distort(img, MOTIONS[0], LT)
    assert np.isnan(d).any()                                      # its unread pixels are NaN
    c = R.rs_correct(d, MOTIONS[0], LT)
    assert np.all(np.isnan(c["image"]) == (c["flags"] == 1))
    assert np.max(np.abs(c["image"] - img)[c["flags"] == 0]) < 0.03


def test_rows_that_fold_under_a_fast_vibration_are_flagged():
    # 1000 Hz: a difference over 1 ms spans one whole period and sees no speed at all
    f, a = 1000.0, 4.5
    m = {"kind": "vibration", "amplitude_px": (a, 0.0), "frequency_hz": f}
    c = R.rs_correct(_texture(6), m, 3e-5)
    r = c["row_read"]
    stretch = 1.0 - a * 2 * np.pi * f * np.cos(2 * np.pi * f * (r - (H - 1) / 2) * 3e-5) * 3e-5
    seen = c["flags"] == 0
    assert seen.any() and stretch[seen].min() >= 0.2 - 1e-6 and (c["flags"] == 1).sum() > W


@pytest.mark.parametrize("motion", MOTIONS)
def test_the_speed_is_the_derivative_of_the_displacement(motion):
    m = R._motions(motion, (H, W), "t")
    r, c = np.array([3.0, 50.0]), np.array([80.0, 10.0])
    h = 1e-7
    lo, hi = R._disp(m, 1e-3 - h, r, c, 1.0), R._disp(m, 1e-3 + h, r, c, 1.0)
    for v, p, q in zip(R._rate(m, 1e-3, r, c, 1.0), lo, hi):
        assert v == pytest.approx((q - p) / (2 * h), rel=1e-5, abs=1e-3)


@pytest.mark.parametrize("motion", MOTIONS)
def test_a_picture_read_from_the_bottom_is_the_mirrored_case(motion):
    # own geometry: read from the bottom, the dot at row 70 is met before the reference row, at -(70 - ref) * LT
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    img = np.exp(-((yy - 70) ** 2 + (xx - 40) ** 2) / 8.0)
    d = R.rs_distort(img, motion, LT, read_from="bottom")
    c = R.rs_correct(d, motion, LT, read_from="bottom")
    wrong = R.rs_correct(d, motion, LT)
    cen = lambda a: np.array([(np.nan_to_num(a) * yy).sum(), (np.nan_to_num(a) * xx).sum()]) / np.nansum(a)
    assert np.abs(cen(c["image"]) - (70, 40)).max() < 0.05
    assert np.abs(cen(wrong["image"]) - (70, 40)).max() > 0.2
    if motion["kind"] == "translation":
        v = np.array(motion["velocity_px_s"])
        rate = 1.0 + v[0] * LT                                    # row read: 70 - v (row - ref) LT = row
        row = (70 + v[0] * LT * (H - 1) / 2) / rate
        assert cen(d) == pytest.approx((row, 40 - v[1] * (row - (H - 1) / 2) * LT), abs=0.05)
    with pytest.raises(ValueError, match="read_from"):
        R.rs_correct(img, motion, LT, read_from="left")


@pytest.mark.parametrize("motion", MOTIONS)
def test_the_error_of_a_wrong_motion_or_line_time_is_told(motion):
    # move the dots' grid of the frame by the motion as given and as it really was; the difference is the truth
    img = _texture(7)
    e = 0.03                                                      # first order: a vibration bends at 10 %
    wrong = dict(motion)
    for k in ("velocity_px_s", "omega_deg_s", "amplitude_px"):
        if k in wrong:
            wrong[k] = tuple((1 + e) * np.array(wrong[k])) if k != "omega_deg_s" else (1 + e) * wrong[k]
    c = R.rs_correct(img, motion, LT, motion_error=e)
    both = (c["flags"] == 0)
    for other, told, key in ((R.rs_correct(img, wrong, LT), c["position_error_px"], "motion"),
                             (R.rs_correct(img, motion, LT * (1 + e)),
                              R.rs_correct(img, motion, LT, line_time_error=e)["position_error_px"], "line_time")):
        ok = both & (other["flags"] == 0)
        true = np.hypot(*(other["displacement_px"] - c["displacement_px"]))
        assert np.max(np.abs(true - told)[ok]) < 0.12 * told[ok].max() + 1e-6
        assert told[ok].max() == pytest.approx(true[ok].max(), rel=0.12)
        assert c["error_per_percent_px"][key] == pytest.approx(told[both].max() / 3, rel=1e-6)
    assert any("does not show in the picture" in n for n in R.rs_correct(img, motion, LT)["notes"])
    assert R.rs_correct(img, motion, LT)["position_error_px"] is None


def test_the_deviation_written_in_a_motion_becomes_a_position_error():
    c = R.rs_correct(_texture(8), {"kind": "translation", "velocity_px_s": (0.0, 1500.0), "velocity_sd_px_s": (0.0, 30.0)}, LT)
    assert c["position_error_px"][0, 40] == pytest.approx(30.0 * (H - 1) / 2 * LT, rel=1e-9)
    with pytest.raises(ValueError, match="negative"):
        R.rs_correct(_texture(8), {"kind": "rotation", "omega_deg_s": 3.0, "omega_sd_deg_s": -1.0}, LT)


def test_a_part_moving_over_a_still_background():
    # drawn with its own geometry: a textured part 40 wide moves along the columns, the background stands still
    back, part = _texture(9), _texture(10)
    rr, cc = np.mgrid[0:H, 0:W].astype(float)
    v = 3000.0
    dx = v * (rr - (H - 1) / 2) * LT
    on = (cc - dx >= 28) & (cc - dx <= 68) & (rr >= 20) & (rr <= 75)
    read = np.where(on, R._sample(part, rr, np.clip(cc - dx, 0, W - 1))[0], back)
    at_once = np.where((cc >= 28) & (cc <= 68) & (rr >= 20) & (rr <= 75), part, back)
    m = {"kind": "translation", "velocity_px_s": (0.0, v)}
    c = R.rs_correct(read, m, LT, moving=on)
    ok = c["flags"] == 0
    assert ok.mean() > 0.95
    assert np.mean(np.abs(c["image"] - at_once)[ok] > 0.05) < 0.02       # the part's one-pixel rim is mixed
    alike = R.rs_correct(read, m, LT)
    assert np.abs(alike["image"] - at_once)[:15, 20:-20].max() > 0.1      # the background was sheared
    assert any("background that stands still" in n for n in alike["notes"])
    assert not any("background that stands still" in n for n in c["notes"])
    for bad, why in ((on.astype(float), "bool"), (on[1:], "bool"), (np.zeros_like(on), "False everywhere")):
        with pytest.raises(ValueError, match=why):
            R.rs_correct(read, m, LT, moving=bad)
