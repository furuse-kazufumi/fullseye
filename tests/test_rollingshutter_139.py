"""rollingshutter: what an independent review found on 2026-12-28 (15 items). Truths come from this file's own geometry."""
import numpy as np
import pytest

import rollingshutter as R


def _source(r, c, t, *, v=(0.0, 0.0), turn=0.0, centre=(0.0, 0.0)):
    """Where the point seen at (r, c) at time t is at t = 0: the turn as a complex number, up = +i."""
    z = (c - v[1] * t - centre[1]) - 1j * (r - v[0] * t - centre[0])
    z = z * np.exp(-1j * np.radians(turn) * t)
    return centre[0] - z.imag, centre[1] + z.real


def _T(vr, vc):
    return {"kind": "translation", "velocity_px_s": (vr, vc)}


@pytest.mark.parametrize("turn, v", [(10000.0, (0.0, 0.0)), (-7300.0, (0.0, 0.0)), (4100.0, (900.0, -2500.0))])
def test_a_fast_turn_reads_the_right_pixels(turn, v):
    H, W, lt = 129, 161, 1e-4
    r, c = np.mgrid[0:H, 0:W].astype(float)
    er, ec = _source(r, c, r * lt, turn=turn, v=v, centre=(64, 80))
    motion = [{"kind": "rotation", "omega_deg_s": turn}, _T(*v)]
    got = R.rs_distort(np.stack([r, c], 2), motion, lt, reference_row=0)
    ok = (er >= 0) & (er <= H - 1) & (ec >= 0) & (ec <= W - 1)
    assert np.array_equal(np.isfinite(got[..., 0]), ok)
    assert np.abs(got[..., 0] - er)[ok].max() < 1e-9 and np.abs(got[..., 1] - ec)[ok].max() < 1e-9


@pytest.mark.parametrize("turn", [300.0, 3000.0])
def test_a_turn_is_undone_to_rounding(turn):
    # the picture as read holds each pixel's own source, so the corrected one must hold its own coordinates
    H, W, lt = 129, 161, 1e-4
    r, c = np.mgrid[0:H, 0:W].astype(float)
    out = R.rs_correct(np.stack([r, c], 2), {"kind": "rotation", "omega_deg_s": turn}, lt, reference_row=0)
    ok = out["flags"] == 0
    y, x = _source(out["image"][..., 0], out["image"][..., 1], out["image"][..., 0] * lt, turn=turn, centre=(64, 80))
    assert ok.mean() > 0.5 and max(np.abs(y - r)[ok].max(), np.abs(x - c)[ok].max()) < 1e-6


@pytest.mark.parametrize("beta", [-0.9, -1.05, -2.3, 0.4])
def test_a_fast_motion_against_the_reading_keeps_its_pixels(beta):
    # row read = (row - beta ref) / (1 - beta): strictly rising, so every pixel inside the frame was seen
    H, W, lt, ref = 101, 40, 1e-4, 50.0
    r, c = np.mgrid[0:H, 0:W].astype(float)
    out = R.rs_correct(np.stack([r - beta * (r - ref), c], 2), _T(beta / lt, 0.0), lt)
    at = (r - beta * ref) / (1 - beta)
    ok = (at >= 0) & (at <= H - 1)
    assert np.array_equal(out["flags"] == 0, ok)
    assert np.abs(out["image"][..., 0] - r)[ok].max() < 1e-9


def test_a_missing_pixel_does_not_spread():
    a = np.arange(17.0 * 19).reshape(17, 19)
    a[8, 9] = np.nan
    for shift, lost in ((0.0, [[8, 9]]), (0.5, [[8, 8], [8, 9]])):
        # half a pixel per row time from the reference row 7: at row 8 both neighbours have a share
        out = R.rs_correct(a, _T(0.0, shift / 1e-4), 1e-4, reference_row=7)
        assert np.argwhere(np.isnan(out["image"][:, 4:-6])).tolist() == [[r, c - 4] for r, c in lost]
    assert np.argwhere(np.isnan(R.rs_distort(a, _T(0.0, 0.0), 1e-4))).tolist() == [[8, 9]]


@pytest.mark.parametrize("parts", [(3500.0, 4500.0), (6000.0, -1000.0, 3000.0)])
def test_a_speed_given_in_parts_has_the_same_error(parts):
    r, c = np.mgrid[0:129, 0:120].astype(float)
    whole = R.rs_correct(c, _T(0.0, sum(parts)), 1e-4, reference_row=32, motion_error=0.05)
    split = R.rs_correct(c, [_T(0.0, v) for v in parts], 1e-4, reference_row=32, motion_error=0.05)
    assert np.allclose(split["position_error_px"], whole["position_error_px"], rtol=1e-9)
    assert whole["position_error_px"][112, 40] == pytest.approx(80 * 1e-4 * abs(sum(parts)) * 0.05, rel=1e-9)
    assert split["error_per_percent_px"]["motion"] == pytest.approx(whole["error_per_percent_px"]["motion"], rel=1e-9)


@pytest.mark.parametrize("f, a, e", [(1250.0, 6.0, 0.05), (910.0, 3.0, 0.03)])
def test_a_line_time_error_is_told_where_a_vibration_turns_round(f, a, e):
    r, c = np.mgrid[0:121, 0:100].astype(float)
    lt = 4e-5
    w = 2 * np.pi * f * (r - 60) * lt
    out = R.rs_correct(c, {"kind": "vibration", "amplitude_px": (0.0, a), "frequency_hz": f}, lt, line_time_error=e)
    for sign in (-1, 1):
        true = a * np.abs(np.sin(w * (1 + sign * e)) - np.sin(w))
        assert np.all(out["position_error_px"] >= true - 1e-9)
    assert out["position_error_px"].max() < 1.05 * 2 * a


@pytest.mark.parametrize("v, lt, left, right, side", [(5000.0, 1e-4, 95, 117, 1), (-4200.0, 1e-4, 9, 40, -1),
                                                     (6500.0, 8e-5, 88, 120, 1)])
def test_a_part_cut_by_the_border_is_not_taken_for_background(v, lt, left, right, side):
    r, c = np.mgrid[0:121, 0:128].astype(float)
    dx = (r - 60) * lt * v
    rows = (85 <= r) & (r <= 111)
    part = rows & (left <= c) & (c <= right)
    on = rows & (left <= c - dx) & (c - dx <= right)
    assert on[:, -1 if side > 0 else 0].any()
    out = R.rs_correct(np.where(on, 180.0, 20.0), _T(0.0, v), lt, moving=on)
    good = out["flags"] == 0
    seen = part & (c + dx >= 0) & (c + dx <= 127)
    inner = rows & (left < c) & (c < right)                      # the rim of one pixel is mixed when read
    assert not np.any(inner & good & (out["image"] == 20.0))
    assert np.mean(out["image"][seen & good] == 180.0) > 0.9 and good[seen].mean() > 0.95
    assert good[:80].all() and good[:, 27:80][~on[:, 27:80] & ~part[:, 27:80]].all()     # the background is kept


@pytest.mark.parametrize("near, far, v", [(1.0, 2.0, -2500.0), (1.0, 4.0, 1500.0)])
def test_a_gap_behind_a_depth_step_is_not_filled(near, far, v):
    # the row's two layers move by whole pixels; where neither lands nothing was seen, where both do the near one hides
    r, c = np.mgrid[0:101, 0:101].astype(float)
    z = np.where(c < 50, near, far)
    got = R.rs_distort(c + 1000, _T(0.0, v), 1e-4, reference_row=40, depth=z, depth_ref=1.0)[80]
    want = np.full(101, np.nan)
    for lo, hi, d in ((50, 100, v * 40e-4 / far), (0, 49, v * 40e-4 / near)):
        for x in range(lo, hi + 1):
            if 0 <= x + d <= 100 and float(x + d).is_integer():
                want[int(x + d)] = x + 1000
    whole = np.isfinite(want) | (np.arange(101) >= 0) if float(v * 40e-4 / far).is_integer() else np.arange(101) < 40
    assert np.array_equal(np.isnan(got[whole]), np.isnan(want[whole]))
    assert np.allclose(got[whole], want[whole], equal_nan=True, atol=1e-6)


def test_a_sloping_scene_has_no_gaps():
    r, c = np.mgrid[0:60, 0:80].astype(float)
    z = 1.0 + 0.01 * c
    got = R.rs_distort(c, _T(0.0, 2000.0), 1e-4, depth=z, depth_ref=1.0)
    x = got[50]
    assert np.isfinite(x[10:70]).all()
    ok = np.isfinite(x)
    assert np.allclose(x[ok] + 2000.0 * (50 - 29.5) * 1e-4 / (1 + 0.01 * x[ok]), np.arange(80.0)[ok], atol=1e-3)


@pytest.mark.parametrize("n, f, a, ph", [(8, 1250.0, 3.4, 0.63), (9, 1250.0, 3.4, 0.63), (9, 2100.0, 0.8, 1.9),
                                         (11, 700.0, 2.0, -0.4)])
def test_a_few_exact_points_give_the_vibration(n, f, a, ph):
    r = 30 + 2.0 * np.arange(n)
    t = (r - 38) * 5e-5
    d = a * (np.sin(2 * np.pi * f * t + ph) - np.sin(ph))
    e = R.rs_estimate_from_line(np.column_stack([r, 55 + d]), 5e-5, true_angle_deg=90, frequencies_hz=[f],
                                reference_row=38)
    back = R._disp(R._motions(e["motion"], (99, 99), "t"), t, r, 0 * r, 1.0)[1]
    assert np.abs(back - d).max() < 1e-6


def test_few_points_of_noise_give_no_vibration():
    r = 10 + 2.0 * np.arange(9)
    hits = 0
    for seed in range(60):
        c = 40 + np.random.default_rng(seed).normal(0, 0.2, 9)
        hits += any(m["kind"] == "vibration" for m in R.rs_estimate_from_line(np.column_stack([r, c]), 5e-5)["motion"])
    assert hits <= 1


@pytest.mark.parametrize("f, a, rows, v", [(950.0, 2.4, (75, 155), None), (610.0, 3.0, (700, 820), None),
                                           (1400.0, 1.5, (400, 500), 2000.0)])
def test_the_error_of_a_vibration_is_told_away_from_the_edge(f, a, rows, v):
    H, lt = 1080, 2e-5
    t = (np.arange(H) - (H - 1) / 2) * lt
    d = a * (np.sin(2 * np.pi * f * t + 0.67) - np.sin(0.67)) + (v or 0.0) * t
    y = np.arange(*rows)
    inside = []
    for seed in range(12):
        pts = np.column_stack([y, 55 + d[y] + np.random.default_rng(seed).normal(0, 0.1, len(y))])
        e = R.rs_estimate_from_line(pts, lt, height=H, true_angle_deg=None if v is None else 90.0)
        out = R.rs_correct(np.zeros((H, 60)), e["motion"], lt)
        err = np.abs(out["displacement_px"][1][:, 30] - d)
        inside.append(np.mean(err <= 2 * out["position_error_px"][:, 30]))
        assert any("cover rows" in q for q in e["notes"]) and any("outside them" in q for q in out["notes"])
    assert np.mean(inside) > 0.88


def _cosines(seed, n=60, fmax=0.15):
    g = np.random.default_rng(seed)
    th, f, ph = g.uniform(0, 2 * np.pi, n), fmax * np.sqrt(g.uniform(0.05, 1, n)), g.uniform(0, 2 * np.pi, n)

    def draw(r, c):
        return 0.5 + 0.16 * sum(np.cos(2 * np.pi * q * (np.sin(a) * r + np.cos(a) * c) + p)
                                for a, q, p in zip(th, f, ph)) / np.sqrt(n / 2)
    return draw


def _two(draw, shape, v, T, lt, turn=0.0, noise=0.0, ref=None):
    r, c = np.mgrid[0:shape[0], 0:shape[1]].astype(float)
    mid = ((shape[0] - 1) / 2, (shape[1] - 1) / 2)
    out = []
    for k, t0 in enumerate((0.0, T)):
        t = t0 + (r - (mid[0] if ref is None else ref)) * lt
        out.append(draw(*_source(r, c, t, v=v, turn=turn, centre=mid)) + np.random.default_rng(k).normal(0, noise, shape))
    return out


@pytest.mark.parametrize("period, shift, mark", [(24, 30, 0.18), (24, 30, 0.0), (19, 27, 0.3), (31, -40, 0.0)])
def test_a_pattern_that_repeats_is_told(period, shift, mark):
    g = np.random.default_rng(9)
    a, b, p = g.integers(-5, 6, 55), g.integers(-5, 6, 55), g.uniform(0, 6.28, 55)

    def draw(y, x):
        z = sum(np.cos(2 * np.pi * (i * y / 37 + j * x / period) + q) for i, j, q in zip(a, b, p))
        return 0.5 + 0.16 * z / 5.2 + mark * np.exp(-((y - 48) ** 2 + (x - 80) ** 2) / 6.5)
    e = R.rs_estimate_motion(*_two(draw, (128, 168), (0.0, shift / 0.01), 0.01, 3e-5), 0.01, 3e-5, block_px=24)
    got = [e["motion"][0]["velocity_px_s"]] + [q["velocity_px_s"] for q in e["other_motions"]]
    assert len(got) > 1 and any("repeating pattern" in q for q in e["notes"])
    if mark:                                                    # one mark breaks the tie: the true one comes first
        assert got[0] == pytest.approx((0.0, shift / 0.01), abs=5)
    else:
        assert min(abs(v[1] * 0.01 - shift) for v in got) < 0.2


@pytest.mark.parametrize("shift, noise", [((27, 55), 0.0), ((-31, 48), 0.01), ((22, -70), 0.02)])
@pytest.mark.parametrize("seed", [4, 19])
def test_a_large_shift_is_found_from_what_is_left(shift, noise, seed):
    T, lt = 0.014, 35e-6
    v = np.array(shift) / (T + shift[0] * lt)
    e = R.rs_estimate_motion(*_two(_cosines(seed), (112, 152), v, T, lt, noise=noise), T, lt, block_px=24)
    assert e["motion"][0]["velocity_px_s"] == pytest.approx(tuple(v), abs=0.08 / T)
    assert not e["other_motions"]


@pytest.mark.parametrize("mix", [((1, 0, 0), (-1, 0, 0), (0, 0, 0)), ((1, 0.2, 0), (-0.5, 0.4, 0), (-0.5, -0.6, 0)),
                                 ((1, 0, 0), (0, 1, 0), (0, 0, 1))])
@pytest.mark.parametrize("dtype", [np.uint8, np.uint16])
def test_a_texture_in_colour_alone_is_matched(mix, dtype):
    top, draws = np.iinfo(dtype).max, [_cosines(s) for s in (22, 23, 24)]
    two = [np.stack(q, 2) - 0.5 for q in zip(*[_two(d, (112, 144), (300.0, 500.0), 0.01, 4e-5) for d in draws])]
    a, b = (np.rint(np.clip(0.5 + p @ np.array(mix, float).T, 0, 1) * top).astype(dtype) for p in two)
    e = R.rs_estimate_motion(a, b, 0.01, 4e-5, block_px=24)
    assert e["motion"][0]["velocity_px_s"] == pytest.approx((300.0, 500.0), abs=3)


@pytest.mark.parametrize("turn, noise", [(800.0, 0.0), (-430.0, 0.0), (800.0, 0.02), (1900.0, 0.0), (-2600.0, 0.02)])
def test_a_turn_lies_within_its_deviation(turn, noise):
    # 800 deg/s came out as 795.8 +- 0.8; 1900 (9.5 degrees between the pictures) as -2551 for two textures of six
    for seed in (0, 4):
        two = _two(_cosines(seed), (140, 190), (200.0, -900.0), 0.005, 4e-5, turn=turn, noise=noise)
        m = R.rs_estimate_motion(*two, 0.005, 4e-5, model="translation+rotation", block_px=24)["motion"]
        assert abs(m[1]["omega_deg_s"] - turn) < 2.5 * m[1]["omega_sd_deg_s"] < 6
        assert abs(m[0]["velocity_px_s"][1] + 900.0) < 2.5 * m[0]["velocity_sd_px_s"][1]


@pytest.mark.parametrize("v2, box, seed", [(-1300.0, (34, 35), 15), (-700.0, (40, 32), 16), (-1500.0, (34, 40), 17)])
def test_a_smaller_part_with_its_own_speed_is_named(v2, box, seed):
    H, W, lt, T, v1 = 144, 192, 1e-4, 0.006, -1000.0
    r, c = np.mgrid[0:H, 0:W].astype(float)
    d1, d2, d0 = _cosines(32), _cosines(seed), _cosines(21)

    def read(t0):
        t = t0 + (r - 71.5) * lt
        x1, x2 = c - v1 * t, c - v2 * t
        one = (22 <= r) & (r <= 122) & (19 <= x1) & (x1 <= 103)
        two = (138 - box[1] <= r) & (r <= 138) & (128 <= x2) & (x2 <= 128 + box[0])
        return np.where(one, d1(r, x1), np.where(two, d2(r, x2), d0(r, c))), one, two
    (a, one, two), (b, _, _) = read(0.0), read(T)
    e = R.rs_estimate_motion(a, b, T, lt, block_px=16, moving=one | two)
    assert e["motion"][0]["velocity_px_s"][1] == pytest.approx(v1, abs=10)
    g = e["blocks_apart"][0]
    assert two[int(g["centre_rc"][0]), int(g["centre_rc"][1])] and g["shift_px"][1] == pytest.approx((v2 - v1) * T, abs=0.2)
    assert any("next to each other" in q for q in e["notes"])


@pytest.mark.parametrize("f, a, T", [(200.0, 4.0, 0.0101), (320.0, 3.0, 0.0126)])
def test_a_vibration_nearly_in_step_is_noted(f, a, T):
    lt, shape = 5e-5, (120, 160)
    r, c = np.mgrid[0:120, 0:160].astype(float)
    draw = _cosines(10)
    two = [draw(r, c - a * np.sin(2 * np.pi * f * (t0 + (r - 59.5) * lt))) for t0 in (0.0, T)]
    assert any("up and down with the row" in q for q in R.rs_estimate_motion(*two, T, lt, block_px=24)["notes"])


def test_what_two_pictures_never_show_is_always_said_and_ordinary_pictures_get_no_notes():
    noted = 0
    for seed in range(12):
        g = np.random.default_rng(seed)
        v = (g.uniform(-1200, 1200), g.uniform(-2500, 2500))
        e = R.rs_estimate_motion(*_two(_cosines(seed), (140, 180), v, 0.01, 3e-5, noise=0.01), 0.01, 3e-5)
        assert any("vibration at a multiple of 100 Hz" in q for q in e["cannot_tell"])
        noted += bool(e["notes"])
    assert noted <= 1
