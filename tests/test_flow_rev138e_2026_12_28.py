"""Second independent review of 1.3.8 (REV138E), liquids, air and grown surfaces: every truth here is made without the
formula of the product."""
import math
import warnings

import numpy as np
import pytest

import bos
import dropshape
import liquidvessel
import scalartransport
import shallowwater
import surfacegrow


# ---- shallowwater: the budget starts from the depth given ----------------------------------------------------------
@pytest.mark.parametrize("n_frames", [1, 2, 5])
def test_the_water_budget_does_not_depend_on_the_frames_asked_for(n_frames):
    h = np.full((3, 60), 0.02)
    h[:, :30] = 0.05
    r = shallowwater.shallow_water_2d(h, 0.02, 0.9, boundary="open", n_frames=n_frames)
    c = r["conserved"]
    left = float(r["depth_m"][-1].sum()) * 0.02 ** 2
    assert abs(c["out_m3"]) > 1e-6                                  # water did cross the border
    assert abs(left - float(h.sum()) * 0.02 ** 2 + c["out_m3"] - c["clipped_m3"]) < 1e-15
    assert abs(c["balance_m3"]) < 1e-15


def test_short_waves_at_the_start_are_reported_with_the_last_frame_only():
    x = np.arange(64) * 0.01
    h = np.tile(0.5 + 0.02 * np.cos(2 * np.pi * x / 0.16), (3, 1))   # waves a third as long as the water is deep
    got = []
    for n in (1, 2):
        with pytest.warns(RuntimeWarning, match="short against the depth"):
            got.append(shallowwater.shallow_water_2d(h, 0.01, 0.3, n_frames=n, order=1)["short_wave_error"])
    assert got[0] == pytest.approx(got[1], rel=1e-12)


# ---- dropshape: "determined" is about the interval that is returned ------------------------------------------------
def _noisy_drop(noise, seed, volume=5.0, angle=78.0, pix=0.0075):
    r = dropshape.drop_profile(volume, angle, surface_tension_mn_m=62.0)
    x, up = r["x_mm"] / pix, r["z_mm"] / pix
    pts = np.vstack([np.column_stack([400.0 - up, 300.0 + s * x]) for s in (1, -1)])[::12]
    return pts + np.random.default_rng(seed).normal(0.0, noise, pts.shape), pix


def test_a_determined_surface_tension_has_an_interval_within_its_promise():
    said = []
    for k in range(40):
        pts, pix = _noisy_drop(0.1 + 0.03 * k, k, 3.0)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            f = dropshape.drop_shape_fit(pts, 400.0, pix)
        lo, hi = f["surface_tension_interval_mn_m"]
        said.append(f["surface_tension_determined"])
        if said[-1]:
            assert 0.5 * (hi - lo) < 0.25 * f["surface_tension_mn_m"]
        else:
            assert f["surface_tension_mn_m"] is None and f["surface_tension_why"]
    assert any(said) and not all(said)                              # both sides of the limit were tried


# ---- scalartransport: a cell is judged by what it holds itself -----------------------------------------------------
@pytest.mark.parametrize("far", [0.0, 1.0, 1e4, 1e9])
@pytest.mark.parametrize("place", [(0, 0), (4, 5)])
def test_a_sink_that_empties_its_cell_is_refused_whatever_the_other_cells_hold(far, place):
    c = np.full((8, 8), 2e-6)
    c[place] = max(far, 2e-6)
    s = np.zeros_like(c)
    s[4, 4] = -5e-6                                                 # empty after 0.4 s
    with pytest.raises(ValueError, match="takes away more than there is"):
        scalartransport.scalar_transport_2d(c, (0, 0), 0.0, 0.1, 2.0, s, n_frames=2)
    r = scalartransport.scalar_transport_2d(c, (0, 0), 0.0, 0.1, 0.39, s, n_frames=2)
    assert r["frames"][-1][4, 4] == pytest.approx(2e-6 - 5e-6 * 0.39, rel=1e-6)


def test_a_sink_that_takes_exactly_what_there_is_is_still_answered():
    rng = np.random.default_rng(5)
    for _ in range(20):
        c = 10.0 ** rng.uniform(-6, 3, (6, 7))
        t = float(rng.uniform(0.5, 9.0))
        r = scalartransport.scalar_transport_2d(c, (0, 0), 0.0, 0.1, t, -c / t, n_frames=3, dt_s=t / 37)
        assert np.abs(r["frames"][-1]).max() < 1e-12 * c.max()


# ---- liquidvessel: draining a vessel whose cross-section bends or steps ---------------------------------------------
def _drain_truth(hh, aa, h0, c, h):
    """Time for the level to fall from h0 to h and the volume out, by antiderivatives over the rows of the table (exact)."""
    t = v = 0.0
    for h1, h2, a1, a2 in zip(hh[:-1], hh[1:], aa[:-1], aa[1:]):
        lo, hi = max(h1, h), min(h2, h0)
        if hi > lo:
            m = (a2 - a1) / (h2 - h1)
            k = a1 - m * h1                                         # A = k + m h;  dt = A / (c sqrt(h)) dh
            t += (2 * k * (math.sqrt(hi) - math.sqrt(lo)) + 2 * m / 3 * (hi ** 1.5 - lo ** 1.5)) / c
            v += k * (hi - lo) + m / 2 * (hi * hi - lo * lo)
    return t, v


@pytest.mark.parametrize("as_function", [False, True])
def test_a_shoulder_in_the_table_drains_on_time_and_the_level_never_rises(as_function):
    rng = np.random.default_rng(11)
    for _ in range(12):
        n = int(rng.integers(2, 8))
        hh = np.concatenate([[0.0], np.cumsum(10.0 ** rng.uniform(-3, -0.5, n))])
        aa = 10.0 ** rng.uniform(-2.5, 0, n + 1)
        h0 = hh[-1]
        c = 0.61 * 1e-4 * math.sqrt(2 * 9.80665)
        levels = np.sort(rng.uniform(0, h0, 20))[::-1]
        ts, vs = np.transpose([_drain_truth(hh, aa, h0, c, h) for h in levels])
        area = (lambda h, x=hh, y=aa: np.interp(h, x, y)) if as_function else (hh, aa)
        r = liquidvessel.tank_drain(ts, h0, 1e-4, area)
        assert r["drain_time_s"] == pytest.approx(_drain_truth(hh, aa, h0, c, 0.0)[0], rel=1e-8 if as_function else 1e-12)
        assert np.abs(r["height_m"] - levels).max() < (1e-8 if as_function else 1e-12) * h0
        assert np.allclose(r["volume_out_m3"], vs, rtol=1e-8, atol=1e-8 * vs.max())
        many = liquidvessel.tank_drain(np.linspace(0, 1.1 * ts[-1], 3000), h0, 1e-4, area)
        assert abs(many["height_m"][0] - h0) < 1e-15 and np.all(np.diff(many["height_m"]) <= 0) and np.all(np.diff(many["volume_out_m3"]) >= 0)


def test_a_stepped_vessel_given_as_a_function():
    f = lambda h: np.where(h > 0.137, 0.2, 0.01)                    # a wide tank on a narrow pipe
    c = 0.61 * 1e-4 * math.sqrt(2 * 9.80665)
    t_wide = 2 * 0.2 * (math.sqrt(0.3) - math.sqrt(0.137)) / c
    t_all = t_wide + 2 * 0.01 * math.sqrt(0.137) / c
    r = liquidvessel.tank_drain([t_wide], 0.3, 1e-4, f)
    assert r["drain_time_s"] == pytest.approx(t_all, rel=1e-10) and r["height_m"][0] == pytest.approx(0.137, rel=1e-9)
    assert r["volume_out_m3"][0] == pytest.approx(0.2 * (0.3 - 0.137), rel=1e-9)


@pytest.mark.parametrize("step", [0.2, 0.01])
def test_the_first_pour_is_the_moment_the_surface_meets_the_lip(step):
    onset = math.degrees(math.atan((0.09 - 0.07) / 0.15)) / 5.0
    for t in ([onset + 0.015], [0.0, 1.0, 8.0]):
        r = liquidvessel.pour_from_tilt(t, 0.30, 0.12, 0.09, 0.07, 5.0, max_step_s=step)
        assert r["first_pour_s"] == pytest.approx(onset, abs=1e-9)


# ---- liquidvessel: the period of a damped slosh ---------------------------------------------------------------------
def _slosh(n, dt, period, zeta, phase):
    w = 2 * math.pi / period / math.sqrt(1 - zeta ** 2)
    t = np.arange(n) * dt
    return 0.2 + 3e-3 * np.exp(-zeta * w * t) * np.cos(2 * math.pi / period * t + phase)


@pytest.mark.parametrize("zeta", [0.02, 0.4, 0.6])
def test_the_period_scatters_as_much_as_it_says(zeta):
    rng = np.random.default_rng(3)
    clean = _slosh(180, 0.025, 1.0, zeta, 5.76)
    got = [liquidvessel.slosh_period_fit(clean + rng.normal(0, 2e-5, clean.size), 0.025) for _ in range(150)]
    pulls = [(g["period_s"] - 1.0) / g["period_std_s"] for g in got]
    assert 0.85 < np.std(pulls) < 1.15 and abs(np.mean(pulls)) < 0.3


@pytest.mark.parametrize("zeta", [0.0, 0.1, 0.4, 0.6])
def test_a_clean_damped_record_of_more_than_one_period_is_read(zeta):
    for k in range(12):
        f = liquidvessel.slosh_period_fit(_slosh(180, 0.025, 1.0, zeta, k * math.pi / 6), 0.025)
        assert f["period_s"] == pytest.approx(1.0, rel=1e-6) and f["damping_ratio"] == pytest.approx(zeta, abs=1e-6)


def test_less_than_one_period_is_still_refused():
    for k in range(12):
        with pytest.raises(ValueError, match="less than one period"):
            liquidvessel.slosh_period_fit(_slosh(180, 0.025, 6.0, 0.05, k * math.pi / 6), 0.025)


# ---- surfacegrow: marks as deep as their circles, chatter that wraps at any angle, pieces across the edges ----------
_CLEAN = {"part": "tool_marks", "pattern": "straight", "pass_jitter_um": 0.0, "chatter_um": 0.0, "wear_um": 0.0, "chips": 0}


@pytest.mark.parametrize("ratio", [0.1, 0.9, 1.5, 1.98, 1.999])
def test_a_cutting_profile_is_the_envelope_of_its_circles(ratio):
    r = 100.0
    s = surfacegrow.grow_surface([dict(_CLEAN, angle_deg=90.0, feed_um=ratio * r, nose_radius_um=r)], (8, 1600), 0.5)
    x = np.arange(1600) * 0.5
    want = np.full(x.size, np.inf)                                  # the lowest circle of radius r at each place
    for k in range(-3, int(x[-1] / (ratio * r)) + 4):
        inside = np.abs(x - k * ratio * r) < r
        want[inside] = np.minimum(want[inside], r - np.sqrt(r * r - (x[inside] - k * ratio * r) ** 2))
    got = s["height_um"][1]
    assert np.abs((got - got.min()) - (want - want.min())).max() < 1e-9
    check = [c for c in s["checks"] if c["part"] == "tool_marks"][0]
    assert check["measured_clean"] == pytest.approx(check["formula"], rel=1e-6)
    # "measured" is read from the pixels: never above the circles, and less where a crest falls between two pixels
    assert 0.95 * check["formula"] < check["measured"] <= check["formula"] * (1 + 1e-9)


@pytest.mark.parametrize("angle", [0.0, 90.0, 30.0, 45.0, -20.0, 117.0, 200.0])
def test_chatter_wraps_at_any_angle(angle):
    """The seam is as smooth as the inside: the step over it is the one a smooth surface makes."""
    step = dict(_CLEAN, angle_deg=angle, feed_um=60.0, nose_radius_um=400.0, chatter_um=2.0, chatter_wavelength_um=90.0,
                pass_jitter_um=0.4)
    s = surfacegrow.grow_surface([step], (150, 210), 2.0, seed=4, tileable=True)["height_um"]
    for ax in (0, 1):
        z = np.moveaxis(s, ax, 0)
        inner = np.abs(np.diff(z, axis=0)).max()
        assert np.abs(z[0] - z[-1]).max() <= 1.05 * inner


def test_oblique_chatter_that_fits_the_tile_keeps_its_wavelength_and_its_size():
    p = 64.0 / math.sqrt(2.0)                                       # both translations of the tile move it by whole periods
    step = dict(_CLEAN, angle_deg=45.0, feed_um=p, nose_radius_um=300.0, chatter_um=0.7, chatter_wavelength_um=p)
    s = surfacegrow.grow_surface([step], (64, 64), 1.0, seed=2, tileable=True)["height_um"]
    y, x = np.mgrid[0:64, 0:64].astype(float)
    t, u = (x - y) / math.sqrt(2.0), (x + y) / math.sqrt(2.0)
    d = u - p * np.round(u / p)
    left = s - (300.0 - np.sqrt(300.0 ** 2 - d * d))                # what is left is the wave along the marks (one phase)
    M = np.column_stack([np.ones(t.size), np.cos(2 * math.pi * t / p).ravel(), np.sin(2 * math.pi * t / p).ravel()])
    keep = np.abs(d).ravel() < 0.4 * p                              # away from the crests, where the neighbour is lower
    coef, *_ = np.linalg.lstsq(M[keep], left.ravel()[keep], rcond=None)
    assert np.abs(M[keep] @ coef - left.ravel()[keep]).max() < 1e-9 and math.hypot(*coef[1:]) == pytest.approx(0.7, rel=1e-9)


def _flood(mask):
    """Pieces of a mask on a torus by flooding pixel by pixel -> sorted sizes."""
    H, W = mask.shape
    left, sizes = set(map(tuple, np.argwhere(mask))), []
    while left:
        todo, n = [left.pop()], 1
        while todo:
            r, c = todo.pop()
            for q in [((r + i) % H, (c + j) % W) for i in (-1, 0, 1) for j in (-1, 0, 1)]:
                if q in left:
                    left.remove(q)
                    todo.append(q)
                    n += 1
        sizes.append(n)
    return sorted(sizes)


def test_pieces_on_a_surface_that_wraps_are_counted_across_edges_and_corners():
    rng = np.random.default_rng(8)
    for _ in range(60):
        m = rng.uniform(size=(int(rng.integers(5, 16)), int(rng.integers(5, 16)))) < rng.uniform(0.1, 0.5)
        lab, n, _ = surfacegrow._pieces(m, True)
        assert sorted(np.bincount(lab[m]).tolist()[1:] if m.any() else []) == _flood(m) and n == len(_flood(m))


def test_a_rust_patch_has_the_same_size_wherever_the_edge_cuts_it():
    y, x = np.mgrid[0:60, 0:80]
    m = (((x - 40) * 0.8 + (y - 30) * 0.6) / 20) ** 2 + (((y - 30) * 0.8 - (x - 40) * 0.6) / 6) ** 2 < 1
    ctx = surfacegrow._Ctx((60, 80), 2.0, True)
    whole = surfacegrow._patch_size(ctx, m)
    for dr, dc in ((30, 0), (0, 40), (30, 40), (22, 33), (25, 55), (47, 12)):
        assert surfacegrow._patch_size(ctx, np.roll(m, (dr, dc), (0, 1))) == pytest.approx(whole, rel=1e-9)


@pytest.mark.parametrize("part", ["crack", "scratch"])
@pytest.mark.parametrize("length", [320.0, 333.3])
def test_a_line_defect_that_wraps_is_all_in_the_image(part, length):
    step = {"part": part, "length_um": length, "angle_deg": 30.0}
    if part == "crack":
        step["branches"] = 2
    d = surfacegrow.grow_surface([step], (64, 64), 2.0, seed=3, tileable=True)["defects"][0]
    assert d["length_in_image_um"] == pytest.approx(d["length_um"], rel=1e-12)
    whole = surfacegrow.grow_surface([step], (512, 512), 2.0, seed=3)["defects"][0]        # not cut by an edge either
    assert whole["length_in_image_um"] == pytest.approx(whole["length_um"], rel=1e-12)


# ---- bos: a pattern of lines shows a shift across them only ---------------------------------------------------------
_BOS = dict(object_pixel_size_m=8e-4, depth_m=0.06, background_distance_m=1.65, background_pixel_size_m=1.1e-3,
            gladstone_dale_m3_kg=2.25e-4)


def _dip(shape=(112, 128), amplitude=-0.2, widths=(24.0, 50.0)):
    """A compact dip, cos^2 in rows and columns, and the shift it makes, both in closed form."""
    r, c = np.indices(shape, float)
    parts = []
    for x, n, w in ((r, shape[0], widths[0]), (c, shape[1], widths[1])):
        p = math.pi * (x - n // 2) / (2 * w)
        on = np.abs(p) < math.pi / 2
        parts.append((np.where(on, np.cos(p) ** 2, 0.0), np.where(on, -math.pi / (2 * w) * np.sin(2 * p), 0.0)))
    k = amplitude * 0.06 * 2.25e-4 * 1.65 / (8e-4 * 1.1e-3)
    (f, df), (q, dq) = parts
    return r, c, amplitude * f * q, k * df * q, k * f * dq


def _pattern(kind, r, c, lines_deg=90.0):
    rng = np.random.default_rng(27)
    out = np.zeros(r.shape)
    for _ in range(160):                                            # a sum of waves can be read anywhere without resampling
        k, turn = rng.uniform(0.15, 1.1), rng.uniform(0, 2 * math.pi) if kind == "dots" else math.radians(lines_deg)
        out += np.cos(k * (r * math.cos(turn) + c * math.sin(turn)) + rng.uniform(0, 2 * math.pi))
    return out / 160 ** 0.5


@pytest.mark.parametrize("method,within", [("lk", 0.2), ("hs", 0.25)])
@pytest.mark.parametrize("lines_deg", [90.0, 0.0, 35.0, 120.0])
def test_a_dip_in_front_of_stripes_is_read_and_the_unseen_direction_is_named(method, within, lines_deg):
    r, c, rho, dr, dc = _dip(widths=(34.0, 44.0))
    with pytest.warns(UserWarning, match="along them cannot be seen"):
        m = bos.bos_measure(_pattern("lines", r, c, lines_deg), _pattern("lines", r + dr, c + dc, lines_deg), method=method, **_BOS)
    turn = (m["unseen_direction_deg"] - lines_deg + 90.0) % 180.0 - 90.0
    assert m["unseen_share"] > 0.6 and abs(turn) < 2.0
    assert m["density_change_kg_m3"].min() == pytest.approx(-0.2, rel=within)


def test_dots_have_no_unseen_direction_and_no_new_warning():
    r, c, rho, dr, dc = _dip()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        m = bos.bos_measure(_pattern("dots", r, c), _pattern("dots", r + dr, c + dc), **_BOS)
    assert m["unseen_share"] == 0.0 and m["unseen_direction_deg"] is None
    assert m["density_change_kg_m3"].min() == pytest.approx(-0.2, rel=0.1)


def test_a_picture_half_of_stripes_uses_what_each_half_shows():
    r, c, rho, dr, dc = _dip(widths=(34.0, 44.0))

    def both(r, c):
        s = 1.0 / (1.0 + np.exp(-(c - 64.0)))
        return s * _pattern("lines", r, c, 90.0) + (1 - s) * _pattern("dots", r, c)
    with pytest.warns(UserWarning, match="along them cannot be seen"):
        m = bos.bos_measure(both(r, c), both(r + dr, c + dc), **_BOS)
    assert 0.25 < m["unseen_share"] < 0.6
    assert m["density_change_kg_m3"].min() == pytest.approx(-0.2, rel=0.15)


def test_a_direction_read_too_small_is_not_hidden_by_the_other():
    r, c, rho, dr, dc = _dip(widths=(34.0, 44.0))

    def faint(r, c):
        return _pattern("lines", r, c, 90.0) + 0.25 * _pattern("dots", r, c)
    with pytest.warns(UserWarning, match="known shift"):
        m = bos.bos_measure(faint(r, c), faint(r + dr, c + dc), method="hs", **_BOS)
    assert m["density_change_kg_m3"].min() > -0.2 * 0.75              # it is off, and it says so
