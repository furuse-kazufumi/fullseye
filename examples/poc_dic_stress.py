# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""穴あき板の合成写真対から表面応力の変化を推定し、Kirsch 解で照合する。

Recover a surface stress change from two synthetic speckle exposures, compare
it to Kirsch's solution, and show where the near-hole estimate fails.

    python examples/poc_dic_stress.py --verify --figure _cx/dic_stress.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

import fullseye as fs
from photoelastic import kirsch_plate_stress


SIDE, RADIUS = 800, 100
YOUNG_PA, POISSON, LOAD_PA, YIELD_PA = 70e9, 0.33, 100e6, 350e6
CAMERA_SIGMA = 0.01
FLOW_WINDOW, STRAIN_WINDOW = 21, 41
BANDS = ((0, 10), (10, 31), (31, 60), (60, 400))
COVERAGE = 0.95
CALIBRATION_SEEDS = range(100, 132)
VERIFICATION_SEEDS = range(200, 232)


def _kirsch_displacement(x, y):
    # 保守者の試行と同じ平面応力の変位式 / Plane-stress displacement from the maintainer's trial.
    mu = YOUNG_PA / (2 * (1 + POISSON))
    kappa = (3 - POISSON) / (1 + POISSON)
    r, theta = np.maximum(np.hypot(x, y), 0.6 * RADIUS), np.arctan2(y, x)
    q = RADIUS / r
    scale = LOAD_PA * RADIUS / (8 * mu)
    c, s, c3, s3 = np.cos(theta), np.sin(theta), np.cos(3 * theta), np.sin(3 * theta)
    u = scale * ((kappa + 1) * c / q + 2 * q * ((1 + kappa) * c + c3) - 2 * q**3 * c3)
    v = scale * ((kappa - 3) * s / q + 2 * q * ((1 - kappa) * s + s3) - 2 * q**3 * s3)
    return u, v


def _hooke(strain):
    return fs.stress_from_strain(*strain, YOUNG_PA, POISSON, "plane_stress", YIELD_PA)


class PlateTrial:
    """保守者の寸法・模様・雑音を再現 / Reproduce the maintainer's geometry, texture and noise."""

    def __init__(self):
        self.half = half = (SIDE - 1) / 2
        self.y, self.x = y, x = np.mgrid[:SIDE, :SIDE].astype(float) - half
        self.r = r = np.hypot(x, y)
        self.part = part = r >= RADIUS
        self.interior = np.maximum(np.abs(x), np.abs(y)) < half - 40
        self.bands = [self.interior & (r >= RADIUS + lo) & (r < RADIUS + hi) for lo, hi in BANDS]
        self.safe = self.interior & (r >= RADIUS + BANDS[1][0])
        self.truth = kirsch_plate_stress(
            1.0, LOAD_PA, 0.0, x=np.where(part, x, RADIUS) / RADIUS,
            y=np.where(part, y, 0) / RADIUS)
        sx, sy, txy = (self.truth[k] for k in ("sxx", "syy", "txy"))
        self.vm_true = np.where(part, np.sqrt(sx**2 - sx * sy + sy**2 + 3 * txy**2), np.nan)

        self.rng = np.random.default_rng(7)
        speckle = ndi.gaussian_filter(self.rng.standard_normal(x.shape), 1.8)
        self.texture = 0.5 + 0.45 * np.tanh(2.0 * speckle / speckle.std())
        self.ref_clean = np.where(part, self.texture, 0.05)
        px, py = x.copy(), y.copy()
        # 荷重像の逆座標写像 / Inverse coordinates of the loaded exposure.
        for _ in range(8):
            u, v = _kirsch_displacement(px, py)
            px, py = x - u, y - v
        self.loaded_part = np.hypot(px, py) >= RADIUS
        self.cur_clean = self.exposure(px, py, self.loaded_part)

        # 係数は未知として円孔の縁まで外挿 / Free coefficients extrapolate to the rim.
        self.fit = self.interior & (r >= RADIUS + 10) & (r < RADIUS + 90)
        q2 = (RADIUS / r[self.fit])**2 - 1
        c, s = x[self.fit] / r[self.fit], y[self.fit] / r[self.fit]
        direction = 2 * c**2
        basis = np.column_stack([np.ones_like(q2), q2, q2**2, direction,
                                 direction * q2, direction * q2**2])
        self.peak_weights = np.linalg.pinv(basis)[0]
        self.hoop_weights = s**2, c**2, -2 * s * c

    def exposure(self, px, py, part):
        moved = ndi.map_coordinates(
            self.texture, [py + self.half, px + self.half], order=5, mode="reflect")
        return np.where(part, moved, 0.05)

    def photos(self, rng):
        return tuple(pic + CAMERA_SIGMA * rng.standard_normal(pic.shape)
                     for pic in (self.ref_clean, self.cur_clean))

    def stress(self, photos, *, masked=True):
        regions = dict(region=self.part, next_region=self.loaded_part) if masked else {}
        u, v = fs.optical_flow_lk(*photos, window=FLOW_WINDOW, levels=2, iters=8, **regions)
        return _hooke(fs.strain_from_displacement(
            u, v, STRAIN_WINDOW, "green", region=regions.get("region")))

    def peak(self, stress):
        if not stress["valid"][self.fit].all():
            return np.nan
        hoop = sum(w * stress[k][self.fit] for w, k in zip(self.hoop_weights, ("sx", "sy", "txy")))
        return float(self.peak_weights @ hoop)

    def check_truth(self):
        u, v = _kirsch_displacement(self.x, self.y)
        uy, ux = np.gradient(u)
        vy, vx = np.gradient(v)
        check = _hooke((ux, vy, (uy + vx) / 2))
        good = self.interior & (self.r > RADIUS + 3)
        worst = max(np.max(np.abs(check[k][good] - self.truth[t][good])) / 1e6
                    for k, t in (("sx", "sxx"), ("sy", "syy"), ("txy", "txy")))
        assert worst < 0.1, worst
        edge = kirsch_plate_stress(1.0, LOAD_PA, 0.0, x=0.0, y=1.0)
        np.testing.assert_allclose(edge["stt"] / LOAD_PA, 3.0, atol=1e-12, rtol=0)
        np.testing.assert_allclose(self.peak_weights @ self.truth["stt"][self.fit],
                                   edge["stt"], atol=1e-5, rtol=0)
        print(f"Kirsch displacement/stress cross-check, max component error {worst:.3f} MPa")
        return float(edge["stt"])


def _rotation(trial, ref):
    theta = np.deg2rad(1)
    c, s = np.cos(theta), np.sin(theta)
    x, y = trial.x, trial.y
    exact_u = (c - 1) * x - s * y
    exact_v = s * x + (c - 1) * y
    region = dict(region=trial.part)
    exact_green = _hooke(fs.strain_from_displacement(
        exact_u, exact_v, STRAIN_WINDOW, "green", **region))
    exact_lin = _hooke(fs.strain_from_displacement(
        exact_u, exact_v, STRAIN_WINDOW, "infinitesimal", **region))
    exact_max = np.nanmax(exact_green["von_mises"]) / 1e6
    exact_false = np.nanmedian(exact_lin["von_mises"]) / 1e6
    assert exact_max < 3e-6 and 15 < exact_false < 17, (exact_max, exact_false)

    rotated = trial.exposure(c * x + s * y, -s * x + c * y, trial.part)
    rotated += CAMERA_SIGMA * np.random.default_rng(10).standard_normal(x.shape)
    u, v = fs.optical_flow_lk(
        ref, rotated, window=FLOW_WINDOW, levels=3, iters=12, **region)
    good = (trial.r > RADIUS + 31) & (np.maximum(np.abs(x), np.abs(y)) < trial.half - 60)
    good &= np.isfinite(u) & np.isfinite(v)
    # 回転を強制しないアフィン推定 / Fit a free affine map without imposing rigidity.
    design = np.column_stack([np.ones(good.sum()), x[good], y[good]])
    fit = np.linalg.lstsq(design, np.column_stack([u[good], v[good]]), rcond=None)[0]
    a, b = fit.T
    ua, va = a[0] + a[1] * x + a[2] * y, b[0] + b[1] * x + b[2] * y
    angle = np.degrees(np.arctan2(b[1] - a[2], 2 + a[1] + b[2]))
    local = _hooke(fs.strain_from_displacement(u, v, STRAIN_WINDOW, "green", **region))
    local_median = np.nanmedian(local["von_mises"][good]) / 1e6
    values = [np.nanmedian(_hooke(fs.strain_from_displacement(
        ua, va, STRAIN_WINDOW, method, **region))["von_mises"][good]) / 1e6
        for method in ("infinitesimal", "green")]
    assert abs(angle - 1) < 0.05 and values[1] < 2 and values[0] > 10, (angle, values)
    print(f"Rotation 1 degree, exact Green max {exact_max:.2g} MPa, infinitesimal {exact_false:.2f} MPa")
    print(f"Rotation photos, affine angle {angle:.3f} deg, infinitesimal {values[0]:.2f} MPa, "
          f"Green {values[1]:.2f} MPa, local Green median {local_median:.2f} MPa")
    return values, local_median, rotated


def _noise_run(trial, seed):
    stress = trial.stress(trial.photos(np.random.default_rng(seed)))
    return np.where(stress["valid"], stress["von_mises"], np.nan), trial.peak(stress)


def _coverage_check(trial, width, peak_width, peak_truth):
    totals = np.zeros(len(BANDS), dtype=np.int64)
    scored = np.zeros_like(totals)
    peaks_covered = 0
    for seed in VERIFICATION_SEEDS:
        vm, peak = _noise_run(trial, seed)
        error_mpa = np.abs(vm - trial.vm_true) / 1e6
        hit = error_mpa <= width
        eligible = np.isfinite(width) & np.isfinite(error_mpa)
        for i, band in enumerate(trial.bands):
            totals[i] += np.count_nonzero(hit & band)
            scored[i] += np.count_nonzero(eligible & band)
        peaks_covered += abs(peak - peak_truth) / 1e6 <= peak_width
    rates = totals / scored
    for (lo, hi), hits, n, rate in zip(BANDS, totals, scored, rates):
        print(f"Coverage {lo:3d}–{hi:<3d} px  {hits}/{n} = {rate:.2%}")
    print(f"Kt coverage {peaks_covered}/{len(VERIFICATION_SEEDS)}")
    assert np.all(rates[1:] >= COVERAGE), rates
    assert peaks_covered >= COVERAGE * len(VERIFICATION_SEEDS), peaks_covered


def _figure(path, trial, photos, before, after, truth, width, rows, kt, kt_width, rotation):
    import examplefig as figs
    from PIL import Image

    # 固定尺度で縮小 / Fixed scales and area downsampling preserve the comparison.
    def panel(data, limits, *, gray=False, signed=False, excluded=None):
        cmap = None if gray or signed else "viridis"
        data = np.where(np.isfinite(data), data, 0)
        rgb = figs._to_rgb8(data, signed, gray=gray, vrange=limits, cmap=cmap)
        if excluded is not None:
            rgb[excluded] = (169, 174, 181)
        reduced = Image.fromarray(rgb).resize((400, 400), Image.Resampling.BOX)
        scale = np.broadcast_to(np.linspace(*limits, 400), (10, 400))
        bar = figs._to_rgb8(scale, signed, gray=gray, vrange=limits, cmap=cmap)
        return np.concatenate([np.asarray(reduced), np.full((8, 400, 3), 255, np.uint8), bar])

    err_before = np.where(trial.interior, before - truth, np.nan)
    err_after = np.where(trial.safe, after - truth, np.nan)
    missing = ~trial.safe | ~np.isfinite(after)
    values, local_median, rotated = rotation
    panels = [
        panel(photos[0], (0, 1), gray=True),
        panel(photos[1], (0, 1), gray=True),
        panel(after, (0, 300), excluded=missing),
        panel(truth, (0, 300), excluded=~trial.part),
        panel(err_before, (-80, 80), signed=True, excluded=~np.isfinite(err_before)),
        panel(err_after, (-80, 80), signed=True, excluded=~np.isfinite(err_after)),
        panel(width, (0, 80), excluded=missing | ~np.isfinite(width)),
        panel(rotated, (0, 1), gray=True),
    ]
    captions = [
        "基準像 / Reference",
        "荷重像 / Loaded",
        "推定 / Estimate  0–300 MPa",
        "真値 / Kirsch  0–300 MPa",
        "領域なし / Raw error ±80 MPa",
        "領域あり / Error ±80 MPa",
        "半幅 / Half-width 0–80 MPa",
        "無荷重回転像 / Rotated photo",
    ]
    title = "穴あき板のデジタル画像相関 / Digital image correlation on a plate with a hole"
    grid = fs.annotate_figure_grid(
        panels, captions, ncols=4, pad=18, caption_h=50, letters=False,
        title=title, font_size=26, min_font_size=26, border=0)
    lines = [
        f"応力集中 / Kt  {kt:.2f} ± {kt_width:.2f} ({COVERAGE:.0%})   "
        "真値 / Truth  3.00",
        "推定の灰色 / Excluded from estimate  0–10 px, missing, outer margin",
        f"10–31 px 平均誤差 / Mean error  {rows[1][0]:+.1f} → {rows[1][2]:+.1f} MPa",
        f"剛体回転 / 1° rigid rotation  微小 / Linear {values[0]:.2f} MPa, "
        f"Green {values[1]:.2f} MPa  (局所 / Local {local_median:.1f} MPa)",
    ]
    footer = np.ones((52 * len(lines) + 12, grid.shape[1], 3))
    for i, line in enumerate(lines):
        size = fs.measure_text(line, font_size=26)
        assert size["width"] <= footer.shape[1] - 36 and size["height"] <= 48, size
        footer = fs.text_box(footer, line, (18, 3 + 52 * i), anchor="lt",
                             font_size=26, text_color=(0.07, 0.09, 0.13),
                             box_color=(1.0, 1.0, 1.0))
    out = np.concatenate([grid, footer])
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.rint(np.clip(out, 0, 1) * 255).astype(np.uint8)).save(path)
    print(f"Figure {out.shape[1]}x{out.shape[0]}, {len(panels)} panels, font 26 px: {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Run held-out noise trials")
    parser.add_argument("--figure", type=Path, help="Write the bilingual figure to this PNG")
    args = parser.parse_args()
    trial = PlateTrial()
    peak_truth = trial.check_truth()
    photos = trial.photos(trial.rng)
    before, after = (trial.stress(photos, masked=masked) for masked in (False, True))
    raw_before = before["von_mises"] / 1e6
    masked_vm = np.where(after["valid"], after["von_mises"], np.nan) / 1e6
    true_vm = trial.vm_true / 1e6
    rows = []
    for (lo, hi), band in zip(BANDS, trial.bands):
        eb, ea = (raw_before - true_vm)[band], (masked_vm - true_vm)[band]
        rows.append((eb.mean(), eb.std(), np.nanmean(ea), np.nanstd(ea), np.nanmean(np.abs(ea))))
        mb, sb, ma, sa, aa = rows[-1]
        print(f"{lo:3d}–{hi:<3d} px  before {mb:+.2f} ± {sb:.2f} MPa  "
              f"after {ma:+.2f} ± {sa:.2f} MPa  MAE {aa:.2f} MPa  "
              f"valid {np.isfinite(ea).sum()}/{ea.size}")
    assert abs(rows[1][2]) < 10 and rows[0][0] > 100, rows

    n_cal = len(CALIBRATION_SEEDS)
    samples = np.empty((n_cal, SIDE, SIDE))
    peaks = np.empty(n_cal)
    for i, seed in enumerate(CALIBRATION_SEEDS):
        samples[i], peaks[i] = _noise_run(trial, seed)
    width = fs.stress_uncertainty(samples, trial.vm_true, COVERAGE)
    peak_width = fs.stress_uncertainty(peaks, peak_truth, COVERAGE).item()
    kt = trial.peak(after) / LOAD_PA
    kt_width = peak_width * 1e6 / LOAD_PA
    assert abs(kt - 3.0) <= kt_width and 0 < kt_width < 1.0, (kt, kt_width)
    print(f"Kt = {kt:.3f} ± {kt_width:.3f} ({COVERAGE:.0%}, true {peak_truth / LOAD_PA:.3f})")
    print(f"Median half-width 10–31 px {np.nanmedian(width[trial.bands[1]]):.2f} MPa")
    rotation = _rotation(trial, photos[0])
    if args.verify:
        _coverage_check(trial, width, peak_width, peak_truth)
    if args.figure:
        _figure(args.figure, trial, photos, raw_before, masked_vm, true_vm, width,
                rows, kt, kt_width, rotation)
    print("PASS")


if __name__ == "__main__":
    main()
