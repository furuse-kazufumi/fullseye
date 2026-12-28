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
    # flagged from the step to where the nearer side was moved to, and a pixel or two more; nowhere else
    rows, cols = np.nonzero(f2)
    most = 1.25 * 3000.0 * LT * np.abs(rows - (H - 1) / 2)
    assert f2.any() and np.all(np.abs(cols - (W / 2 - 0.5)) <= most + 2.0)
    loose = R.rs_correct(img, m, LT, depth=z, depth_ref=1.25, depth_tolerance_px=3.0)["flags"] == 2
    assert loose.sum() < f2.sum()
    plain = R.rs_correct(img, m, LT)
    assert "every point is taken to move alike" in " ".join(plain["notes"])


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
    assert "repeating pattern" in " ".join(est["notes"])


def test_a_bent_edge_gives_the_vibration_and_the_angle_gives_the_speed():
    r = np.arange(0, 200, 2.0)
    t = (r - 99.5) * 2e-5
    c = 50 + 1.5 * np.sin(2 * np.pi * 700 * t)
    est = R.rs_estimate_from_line(np.column_stack([r, c]), 2e-5, height=200)
    vib = [m for m in est["motion"] if m["kind"] == "vibration"][0]
    assert vib["frequency_hz"] == pytest.approx(700, rel=0.05) and vib["amplitude_px"][1] == pytest.approx(1.5, rel=0.1)
    assert "true_angle_deg" in " ".join(est["notes"])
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
    (lambda: R.rs_estimate_from_line(np.zeros((9, 2)), LT, angle_error_deg=0.1), "true_angle_deg"),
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
    rate = R._rate(m, 1e-3, r, c, 1.0)
    assert len(rate) == len(lo) == len(hi) == 2
    for v, p, q in zip(rate, lo, hi):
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
        assert c["error_per_percent_px"][key] == pytest.approx(told[both].max() / 3, rel=1e-2)
    assert "does not show in the result" in " ".join(R.rs_correct(img, motion, LT)["notes"])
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
    assert "background that stands still" in " ".join(alike["notes"])
    assert "background that stands still" not in " ".join(c["notes"])
    for bad, why in ((on.astype(float), "bool"), (on[1:], "bool"), (np.zeros_like(on), "False everywhere")):
        with pytest.raises(ValueError, match=why):
            R.rs_correct(read, m, LT, moving=bad)


def _cosines(seed, r, c, n=120, fmax=0.11):
    """A texture that can be drawn at any point without resampling: a sum of cosines."""
    g = np.random.default_rng(seed)
    th, f = g.uniform(0, np.pi, n), fmax * np.sqrt(g.uniform(0.01, 1, n))
    ph = g.uniform(0, 2 * np.pi, n)
    out = np.zeros(r.shape)
    for a, b, p in zip(2 * np.pi * f * np.cos(th), 2 * np.pi * f * np.sin(th), ph):
        out += np.cos(a * c + b * r + p)
    return 0.5 + 0.18 * out / np.sqrt(n / 2)


def _read(seed, t0, *, v=(0.0, 0.0), turn=0.0, acc=0.0, shape=(140, 180), lt=3e-5, noise=0.01, up=False, scale=1.0):
    """The picture as read, drawn with this file's own geometry (a turn of a complex number, up = +i)."""
    n, m = shape
    r, c = np.mgrid[0:n, 0:m].astype(float)
    cy, cx = (n - 1) / 2, (m - 1) / 2
    t = t0 + (cy - r if up else r - cy) * lt
    z = (c - v[1] * scale * t - 0.5 * acc * t * t - cx) - 1j * (r - v[0] * scale * t - cy)
    z = z * np.exp(-1j * np.radians(turn) * t)
    return _cosines(seed, cy - z.imag, cx + z.real) + np.random.default_rng([seed, int(t0 * 1e6)]).normal(0, noise, shape)


@pytest.mark.parametrize("v, turn, up", [((-1500.0, 0.0), 0.0, False), ((800.0, 2500.0), 0.0, False),
                                         ((800.0, 2500.0), 0.0, True), ((0.0, 0.0), 300.0, False),
                                         ((0.0, 1500.0), -120.0, False)])
def test_the_motion_from_two_pictures_has_no_pull(v, turn, up):
    # the rows move between the pictures, so a point is not read frame_interval_s apart (-1500 came out as -1430),
    # and blocks matched in place pull a turn towards 0 (300 came out as 252)
    model = "translation+rotation" if turn else "translation"
    e = R.rs_estimate_motion(_read(1, 0.0, v=v, turn=turn, up=up), _read(1, 0.01, v=v, turn=turn, up=up), 0.01, 3e-5,
                             model=model, read_from="bottom" if up else "top")
    m = e["motion"][0]
    for got, sd, true in zip(m["velocity_px_s"], m["velocity_sd_px_s"], v):
        assert 0 < sd < 15 and abs(got - true) < 4 * sd
    if turn:
        assert abs(e["motion"][1]["omega_deg_s"] - turn) < 4 * e["motion"][1]["omega_sd_deg_s"] < 0.15 * abs(turn)
    c = R.rs_correct(_read(1, 0.0, v=v, turn=turn, up=up), e["motion"], 3e-5, read_from="bottom" if up else "top")
    assert c["position_error_px"][c["flags"] == 0].max() < 0.1       # the deviation goes along


def test_fine_texture_does_not_shift_the_answer():
    # resampled by straight lines the second picture came out 0.026 px off for every texture alike
    n, m, lt, T = 140, 180, 3e-5, 0.01
    r, c = np.mgrid[0:n, 0:m].astype(float)
    for seed in range(3):
        a, b = (_cosines(seed, r - 600.0 * t, c - 2500.0 * t, fmax=0.3)
                for t in ((r - (n - 1) / 2) * lt, T + (r - (n - 1) / 2) * lt))
        v = R.rs_estimate_motion(a, b, T, lt)["motion"][0]["velocity_px_s"]
        assert abs(v[0] - 600.0) * T < 0.015 and abs(v[1] - 2500.0) * T < 0.015


def test_a_speed_that_changes_is_told_from_noise():
    acc = _read(2, 0.0, v=(0, 2000), acc=5e5), _read(2, 0.006, v=(0, 2000), acc=5e5)
    e = R.rs_estimate_motion(*acc, 0.006, 3e-5)
    assert "not constant" in " ".join(e["notes"])
    noisy = _read(2, 0.0, v=(0, 2000), noise=0.09), _read(2, 0.006, v=(0, 2000), noise=0.09)
    e = R.rs_estimate_motion(*noisy, 0.006, 3e-5)
    assert "not constant" not in " ".join(e["notes"])


def test_noise_alone_is_refused():
    g = np.random.default_rng(3)
    for _ in range(12):
        with pytest.raises(ValueError, match="agree on no motion|fix a shift"):
            R.rs_estimate_motion(0.5 + g.normal(0, 0.01, (140, 180)), 0.5 + g.normal(0, 0.01, (140, 180)), 0.01, 3e-5)


def test_a_part_in_front_of_a_still_background():
    v = 2500.0
    r, c = np.mgrid[0:140, 0:180].astype(float)

    def scene(t0):
        x = c - v * (t0 + (r - 69.5) * 3e-5)
        on = (np.abs(r - 69.5) < 50) & (np.abs(x - 60) < 45)
        return np.where(on, _read(4, t0, v=(0, v)), _read(5, 0.0, lt=1e-12)), on
    (a, on), (b, _) = scene(0.0), scene(0.01)
    e = R.rs_estimate_motion(a, b, 0.01, 3e-5, moving=on, block_px=24)
    assert e["motion"][0]["velocity_px_s"] == pytest.approx((0, v), abs=15)
    assert any("moving=" in n for n in R.rs_estimate_motion(a, b, 0.01, 3e-5, block_px=24)["notes"])
    with pytest.raises(ValueError, match="too small for block_px"):
        R.rs_estimate_motion(a, b, 0.01, 3e-5, moving=on, block_px=90)


def _edge(seed, a=1.0, f=1230.0, v=0.0, noise=0.1, n=1080, lt=2e-5, phase=0.6):
    r = np.arange(0.0, n, 2.0)
    t = (r - (n - 1) / 2) * lt
    d = a * (np.sin(2 * np.pi * f * t + phase) - np.sin(phase)) + v * t
    return r, d, np.column_stack([r, 300 + d + np.random.default_rng(seed).normal(0, noise, r.size)])


@pytest.mark.parametrize("f", [310.0, 1230.0, 1925.0, 4100.0])
def test_a_vibration_on_a_tall_picture_is_not_stepped_over(f):
    # 1080 rows of 20 us: a peak is 46 Hz wide; the first version stopped at 2000 Hz and missed the last one
    for seed in range(3):
        r, d, pts = _edge(seed, a=0.4, f=f)
        e = R.rs_estimate_from_line(pts, 2e-5, height=1080)
        m = e["motion"][0]
        assert m["frequency_hz"] == pytest.approx(f, abs=5) and m["amplitude_px"][1] == pytest.approx(0.4, abs=0.04)


def test_no_vibration_is_read_from_noise():
    assert sum(bool(R.rs_estimate_from_line(_edge(s, a=0.0, n=300)[2], 2e-5, height=300)["motion"])
               for s in range(40)) <= 1


def test_the_reference_row_goes_along():
    r, d, pts = _edge(1, noise=0.0)
    pts = pts[100:400]                                           # the edge covers part of the picture only
    e = R.rs_estimate_from_line(pts, 2e-5)
    assert e["reference_row"] == pytest.approx((200 + 798) / 2) and any("reference_row=" in n for n in e["notes"])
    assert R.rs_estimate_from_line(pts, 2e-5, height=1080)["reference_row"] == pytest.approx(539.5)


def test_the_deviation_of_the_speed_holds_the_angle():
    hits = 0
    for seed in range(20):
        r, d, pts = _edge(seed, a=0.5, v=3000.0)
        off = np.random.default_rng(100 + seed).normal(0, 0.2)
        m = R.rs_estimate_from_line(pts, 2e-5, height=1080, true_angle_deg=90 + off, angle_error_deg=0.2)["motion"][1]
        hits += abs(m["velocity_px_s"][1] - 3000.0) < 2 * m["velocity_sd_px_s"][1]
    assert hits >= 17 and m["velocity_sd_px_s"][1] == pytest.approx(np.radians(0.2) / 2e-5, rel=0.05)
    up = R.rs_estimate_from_line(_edge(1, a=0.0, v=-3000.0, noise=0)[2], 2e-5, height=1080, true_angle_deg=90,
                                 read_from="bottom")
    assert up["motion"][0]["velocity_px_s"][1] == pytest.approx(3000.0, rel=1e-6)


def test_a_clear_sky_does_not_stop_the_estimate():
    # real pictures (BS-RSC, a panning camera) were refused: half their blocks are sky, sensor noise only
    n, m, lt, T = 200, 300, 3e-5, 0.01
    r, c = np.mgrid[0:n, 0:m].astype(float)
    g = np.random.default_rng(4)

    def read(t0):
        t = t0 + (r - (n - 1) / 2) * lt
        return np.where(r < 130, 0.8 + 0.1 * r / n, _cosines(7, r, c - 4000.0 * t)) + g.normal(0, 0.004, (n, m))

    e = R.rs_estimate_motion(read(0.0), read(T), T, lt)
    assert e["blocks_skipped"]["blank"] > 40
    assert e["motion"][0]["velocity_px_s"] == pytest.approx((0.0, 4000.0), abs=12)


@pytest.mark.parametrize("dtype, top", [(np.uint8, 255), (np.uint16, 65535), (np.float32, 1.0)])
def test_types_and_colour_give_the_same_picture(dtype, top):
    img = np.stack([_texture(k) for k in range(3)], axis=2)
    a = (img * top).astype(dtype) if top > 1 else img.astype(dtype)
    for m in MOTIONS:
        whole = R.rs_correct(a, m, LT)
        ref = R.rs_correct(img, m, LT)
        assert whole["image"].shape == img.shape and np.array_equal(whole["flags"], ref["flags"])
        ok = ref["flags"] == 0
        assert np.max(np.abs(whole["image"][ok] / top - ref["image"][ok])) < 1.1 / min(top, 255) + 1e-6
        one = R.rs_correct(a[:, :, 1], m, LT)["image"]
        assert np.allclose(whole["image"][:, :, 1], one, equal_nan=True, rtol=1e-12)


def test_the_smallest_picture_works():
    c = R.rs_correct(np.arange(16.0).reshape(4, 4), {"kind": "translation", "velocity_px_s": (0.0, 0.0)}, LT)
    assert np.array_equal(c["image"], np.arange(16.0).reshape(4, 4)) and not c["flags"].any()
