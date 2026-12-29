"""粗面接触の収束・流路・標本化の門。 / Check equilibrium and sampled leak resolution."""

import math
from collections import Counter
from sys import float_info

import numpy as np
import pytest

from roughcontact import rough_contact


def _scratch_gap(x, y, vertices, width, depth):
    """Distance to a polyline of straight segments. / 折れ線までの距離。"""
    distance = np.full_like(x + y, np.inf, dtype=float)
    for (ax, ay), (bx, by) in zip(vertices, vertices[1:]):
        dx, dy = bx - ax, by - ay
        t = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy), 0, 1)
        np.minimum(distance, np.hypot(x - ax - t * dx, y - ay - t * dy), out=distance)
    return depth * np.maximum(0, 1 - 2 * distance / width)


def test_open_scratches_over_width_phase_and_direction():
    pixel, depth = 0.01, 4e-5
    y, x = np.ogrid[:15, :21]
    widths = (0.2, 0.32, 0.5, 0.75, 1.0, 1.35, 1.75, 2.0, 2.7, 4.0)
    paths = (
        ((-1, 7), (21, 7)),
        ((-1, 3.5), (21, 10.5)),
        ((-1, 4), (5, 9), (11, 5), (17, 10), (21, 7)),
    )
    below, at_or_above = Counter(), Counter()
    loaded_errors = []
    for path in paths:
        for width in widths:
            for phase_index, phase in enumerate(np.arange(8) / 8):
                vertices = [(col, row + phase) for col, row in path]
                # The centreline crosses the land at the declared depth along its entire length.
                # 中心線は全長で指定の深さを保ってシール面を横切る。
                truth = _scratch_gap(x, y, vertices, width, depth)
                if phase_index % 2:
                    # Manufacture a loaded surface from compatible pressure and gap.
                    # 相補性を満たす圧力とすき間から、荷重下の表面を逆に作る。
                    pressure = np.where(truth == 0, 0.2 + 0.03 * np.cos(2 * np.pi * x / x.size), 0.0)
                    height = _periodic_displacement(pressure, pixel, 80) - truth
                    result = rough_contact(height, pixel, E1_MPa=80, nu1=0, periodic=True,
                                           force_N=pressure.sum() * pixel ** 2)
                    loaded_errors.append(float(np.max(np.abs(result["gap_mm"] - truth))))
                else:
                    result = rough_contact(-truth, pixel, E1_MPa=80, nu1=0, approach_mm=0)
                    np.testing.assert_allclose(result["gap_mm"], truth, atol=1e-19, rtol=0)
                assert result["converged"]
                leak = result["leak"]
                limit = leak["resolution_limit_px"]
                if width >= limit:
                    at_or_above[leak["status"]] += 1
                else:
                    below[leak["status"]] += 1
                if leak["status"] == "no path wider than limit":
                    assert width < limit
                    assert leak["resolution_limit_mm"] == limit * pixel
                if width == widths[-1]:
                    assert leak["status"] == "path found"
                if leak["status"] == "not resolved":
                    weak = leak["weakest_spot"]
                    assert -0.5 <= weak["rc_px"][0] < y.size - 0.5
                    assert -0.5 <= weak["rc_px"][1] < x.size - 0.5
                    assert weak["rc_mm"] == pytest.approx(np.array(weak["rc_px"]) * pixel)
                    assert weak["width_mm"] == pytest.approx(weak["width_px"] * pixel)
                    if weak["required_pixel_mm"] is not None:
                        assert 0 < weak["required_pixel_mm"] <= min(pixel / 2, weak["width_mm"] / limit)
                        assert "may still be unresolved" in leak["advice"]
    assert below.total() + at_or_above.total() >= 200
    assert len(loaded_errors) == (below.total() + at_or_above.total()) // 2
    assert max(loaded_errors) < 3e-12
    assert below["not resolved"] > 0
    assert at_or_above["path found"] > 0
    print(f"Open scratches below the limit {dict(below)}, at or above {dict(at_or_above)}. "
          f"Maximum loaded gap error ({len(loaded_errors)} cases) {max(loaded_errors):.3g} mm.")


def test_refinement_can_locate_a_crossing_without_measured_width():
    depth = 4e-5
    gap = depth * np.eye(8)
    # No cell shares an open horizontal edge on the measured grid.
    # 測定格子では開口セル同士が横方向の辺を共有しない。
    assert not np.any((gap[:, :-1] > 0) & (gap[:, 1:] > 0))
    result = rough_contact(-gap, 0.01, E1_MPa=80, nu1=0, approach_mm=0)
    leak = result["leak"]
    # The two diagonal corners of a cell contribute equally at (1/4, 3/4).
    # セルの対角二隅が (1/4, 3/4) で同じ重みを持つ。
    assert leak["status"] == "not resolved" and not leak["connected"]
    assert leak["refined_pixel_mm"] == 0.005
    assert leak["throat_mm"] == pytest.approx(2 * (1 / 4) * (3 / 4) * depth, rel=1e-12)
    assert "measured width" in leak["reason"]
    assert leak["weakest_spot"]["required_pixel_mm"] == pytest.approx(0.005)
    assert "may still be unresolved" in leak["advice"]


def test_opening_checks_width_along_the_whole_crossing():
    pixel, depth = 0.02, 2e-4
    gap = np.zeros((6, 9))
    gap[2:4, :] = depth
    options = dict(E1_MPa=182, nu1=0, approach_mm=0)
    wide = rough_contact(-gap, pixel, **options)["leak"]
    assert wide["status"] == "path found"
    assert wide["throat_mm"] == pytest.approx(depth, abs=0)

    gap[2, 1] = 0
    narrow = rough_contact(-gap, pixel, **options)["leak"]
    assert narrow["status"] == "not resolved" and not narrow["connected"]
    assert narrow["throat_mm"] == pytest.approx(depth, abs=0)
    assert narrow["weakest_spot"]["rc_mm"] == pytest.approx((2 * pixel, pixel))
    assert "two samples wide" in narrow["reason"]
    assert "may still be unresolved" in narrow["advice"]


def test_padded_crossing_with_only_edge_contact_is_unresolved():
    pixel, depth, approach = 0.02, 2e-4, 1e-6
    # A ridge between columns is invisible in this measured map.
    # 列の間にある稜線はこの実測格子には写らない。
    height = np.full((4, 4), -depth)
    height[0, 0] = 0
    result = rough_contact(height, pixel, E1_MPa=182, nu1=0, approach_mm=approach)
    assert result["converged"]
    np.testing.assert_array_equal(result["contact"], height == 0)
    leak = result["leak"]
    assert depth - approach < leak["throat_mm"] < depth
    assert leak["status"] == "not resolved" and not leak["connected"]
    assert "padded edge" in leak["reason"] and leak["advice"] is None
    assert leak["weakest_spot"]["required_pixel_mm"] is None


def test_positive_margin_seals_with_full_and_partial_contact():
    rows, cols, pixel, modulus, amplitude = 12, 20, 0.01, 75, 3e-4
    wavelength = cols * pixel
    p_full = math.pi * modulus * amplitude / wavelength
    statuses = Counter()
    ratios = (0.35, 0.55, 0.75, 1.15, 1.30)
    for phase in np.arange(8) / 8:
        theta = 2 * np.pi * (np.arange(cols) + phase) / cols
        height = np.tile(amplitude * np.cos(theta), (rows, 1))
        for ratio in ratios:
            # Westergaard: crests form a transverse contact band, even below full contact.
            # Westergaard 解は全面接触の前から稜線に沿う横断接触帯を持つ。
            noise = 1e-9
            crest = 2 * p_full * math.sqrt(ratio) if ratio < 1 else p_full * (1 + ratio)
            lower = (pixel / 2) / (math.pi * modulus * math.sqrt(0.5))
            truth_reserve = crest * lower / math.sqrt(4 * height.size)
            assert truth_reserve > 3 * noise
            result = rough_contact(height, pixel, E1_MPa=modulus, nu1=0, periodic=True,
                                   force_N=ratio * p_full * height.size * pixel ** 2, height_noise_mm=noise)
            assert result["converged"]
            assert (result["area_fraction"] < 1) == (ratio < 1)
            assert truth_reserve > 3 * (noise + result["gap_error_mm"])
            leak = result["leak"]
            statuses[leak["status"]] += 1
            if leak["status"] == "no path wider than limit":
                assert leak["refined_pixel_mm"] == pixel / 2
                assert leak["seal_margin_mm"] > max(leak["sampled_margin_required_mm"],
                                                      leak["refined_margin_required_mm"])
    assert statuses["no path wider than limit"] >= 0.8 * statuses.total()
    print(f"Known transverse seals {dict(statuses)}")


def _periodic_displacement(pressure, pixel, modulus):
    """Independent full complex FFT of the half-space law. / 独立な複素 FFT の半空間応答。"""
    ky = np.fft.fftfreq(pressure.shape[0], d=pixel)[:, None]
    kx = np.fft.fftfreq(pressure.shape[1], d=pixel)[None, :]
    k = np.hypot(ky, kx)
    compliance = np.zeros_like(k)
    np.divide(1, math.pi * modulus * k, out=compliance, where=k != 0)
    return np.fft.ifft2(np.fft.fft2(pressure) * compliance).real


def test_height_noise_can_close_a_two_sample_crossing():
    pixel, modulus, noise = 0.02, 182, 1e-6
    slit = np.zeros((4, 4), dtype=bool)
    slit[1:3] = True
    pressure = np.where(slit, 0, 0.25)
    gap = np.where(slit, 1.5 * noise, 0)
    height = _periodic_displacement(pressure, pixel, modulus) - gap
    options = dict(E1_MPa=modulus, nu1=0, periodic=True, force_N=pressure.sum() * pixel ** 2)
    assert rough_contact(height, pixel, **options)["leak"]["status"] == "path found"
    allowed = rough_contact(height + np.where(slit, noise, -noise), pixel, **options)
    assert allowed["contact"].all() and allowed["pressure_MPa"].min() > 0

    result = rough_contact(height, pixel, height_noise_mm=noise, **options)
    np.testing.assert_allclose(result["gap_mm"], gap, rtol=0, atol=1e-17)
    leak = result["leak"]
    assert leak["status"] == "not resolved" and not leak["connected"]
    assert leak["throat_mm"] == pytest.approx(1.5 * noise, rel=1e-10, abs=0)
    assert "height-noise" in leak["reason"] and "lower height noise" in leak["advice"]
    assert leak["weakest_spot"]["required_pixel_mm"] is None


def test_signed_gap_and_complementarity_on_spike_and_cutoff():
    pixel, modulus = 0.005, 80
    impulse = np.zeros((8, 8))
    impulse[4, 4] = 1
    unit = _periodic_displacement(impulse, pixel, modulus)
    height = 1e-4 * impulse
    load_limit = height.max() / (unit.max() - unit.min())
    collapse = height.max() * (1 - 1 / unit.size) / unit.max()
    force = (load_limit + collapse) * pixel ** 2 / 2
    options = dict(E1_MPa=modulus, nu1=0, periodic=True, force_N=force)

    for cap in (1, 200):
        result = rough_contact(height, pixel, max_iter=cap, **options)
        p = result["pressure_MPa"]
        signed = height.max() - result["approach_mm"] - height + _periodic_displacement(p, pixel, modulus)
        np.testing.assert_allclose(result["gap_mm"], signed, rtol=0, atol=2e-19)
        assert result["min_gap_mm"] == pytest.approx(signed.min(), rel=0, abs=2e-19)
        assert result["force_N"] == pytest.approx(force, rel=5e-16)
        assert p.min() == 0
        if cap == 1:
            assert not result["converged"]
            assert result["min_gap_mm"] < -1e-6
            assert result["leak"]["status"] == "not resolved"
            assert "Increase max_iter" in result["leak"]["advice"]
            assert result["leak"]["weakest_spot"]["required_pixel_mm"] is None
        else:
            assert result["converged"]
            assert signed.min() >= -result["gap_tolerance_mm"]
            assert abs(signed[p > 0]).max() <= result["gap_tolerance_mm"]
            assert result["complementarity_MPa_mm"] <= p.max() * result["gap_tolerance_mm"]
            assert np.count_nonzero(p) > 1


def test_periodic_crossing_wraps_transverse_seam_without_axial_shortcut():
    gap = np.zeros((16, 24))
    gap[:2, :14] = 4e-5
    gap[-2:, 10:] = 4e-5
    pixel, modulus = 0.01, 80
    pressure = np.where(gap == 0, 0.2, 0.0)
    height = _periodic_displacement(pressure, pixel, modulus) - gap
    force = pressure.sum() * pixel ** 2
    kwargs = dict(E1_MPa=modulus, nu1=0, periodic=True, force_N=force)
    across = rough_contact(height, pixel, **kwargs)
    vertical = rough_contact(np.roll(height, 3, axis=0).T, pixel, leak_from="bottom", **kwargs)
    perpendicular = rough_contact(height, pixel, leak_from="top", **kwargs)
    assert across["leak"]["status"] == vertical["leak"]["status"] == "path found"
    assert across["leak"]["throat_mm"] == pytest.approx(4e-5, rel=1e-7)
    assert vertical["leak"]["throat_mm"] == pytest.approx(4e-5, rel=1e-7)
    assert perpendicular["leak"]["status"] == "no path wider than limit"


def test_height_noise_advice_matches_barrier_failure():
    flat = np.zeros((8, 12))
    keywords = dict(E1_MPa=80, nu1=0, periodic=True, force_N=0.1, max_iter=1)
    exact = rough_contact(flat, 0.01, **keywords)
    assert exact["converged"] and exact["leak"]["status"] == "no path wider than limit"
    noisy = rough_contact(flat, 0.01, height_noise_mm=2 * exact["leak"]["seal_margin_mm"], **keywords)
    assert noisy["converged"] and noisy["leak"]["status"] == "not resolved"
    assert noisy["leak"]["weakest_spot"]["width_mm"] == pytest.approx(0.08)
    assert noisy["leak"]["weakest_spot"]["required_pixel_mm"] is None
    assert "lower height noise" in noisy["leak"]["advice"]
    touch = rough_contact(flat, 0.01, E1_MPa=80, nu1=0, approach_mm=0)["leak"]
    assert touch["status"] == "not resolved" and touch["advice"] is None
    assert touch["weakest_spot"]["required_pixel_mm"] is None
    with pytest.raises(ValueError, match="square pixels"):
        rough_contact(flat, (0.01, 0.02), **keywords)
    with pytest.raises(ValueError, match="height_noise_mm"):
        rough_contact(flat, 0.01, height_noise_mm=float("nan"), **keywords)


def test_no_path_result_carries_sampling_limit_and_caveat_together():
    pixel = 0.02
    solver = rough_contact(np.zeros((4, 4)), pixel, E1_MPa=182, nu1=0, periodic=True, force_N=0.0011)
    leak = solver["leak"]
    assert leak["status"] == "no path wider than limit" and not leak["connected"]
    assert leak["resolution_limit_mm"] == 2 * pixel
    assert leak["reason"] == ("No path wider than 0.04 mm was found at 0.02 mm measured spacing on the measured "
                              "and half-pitch bilinear grids, and a path narrower than two measured samples may still exist.")
    assert leak["weakest_spot"] is None and leak["advice"] is None


def test_refuse_subnormal_force_or_mean_pressure():
    flat = np.zeros((4, 4))
    options = dict(E1_MPa=182, nu1=0, periodic=True)
    with pytest.raises(ValueError, match="force_N is too small"):
        rough_contact(flat, 1.0, force_N=1e-322, **options)
    with pytest.raises(ValueError, match="applied pressure exceeds the numeric range"):
        rough_contact(flat, 1.0, force_N=float_info.min, **options)
    result = rough_contact(flat, 1.0, force_N=1e-300, **options)
    assert result["converged"] and result["force_N"] == pytest.approx(1e-300, rel=1e-14, abs=0)


def test_rough_contact_facade_and_ledger():
    import fullseye as fs

    assert {"rough_contact", "love_kernel"} <= set(fs.__all__)
    kw = dict(E1_MPa=80, nu1=0, periodic=True, force_N=0.1)
    a = fs.rough_contact(np.zeros((5, 8)), 0.01, **kw)
    b = fs.ledger.rough_contact(np.zeros((5, 8)), 0.01, **kw)
    assert a["leak"]["status"] == b["leak"]["status"] == "no path wider than limit"
    assert np.array_equal(a["pressure_MPa"], b["pressure_MPa"])
    assert [r["name"] for r in fs.list_ops(search="rough_contact", include_ledger=True)] == ["rough_contact"]
    np.testing.assert_array_equal(fs.love_kernel(5, 8, 0.01, 80), fs.ledger.love_kernel(5, 8, 0.01, 80))
