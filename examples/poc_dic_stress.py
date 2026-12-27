# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""穴あき板の写真対から応力を求め、Kirsch 解と無荷重校正で確かめる。

Measure a synthetic speckled plate against Kirsch's solution and quantify
repeatability from photographs of the same plate taken without load.

    python examples/poc_dic_stress.py --verify
    python examples/poc_dic_stress.py --figure docs/articles/assets/poc/poc_dic_stress/stress.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi

import examplefig as figs
import fullseye as fs
from photoelastic import kirsch_plate_stress


YOUNG_PA, POISSON, YIELD_PA = 70e9, 0.33, 350e6
FLOW_WINDOW, STRAIN_WINDOW = 21, 41
COVERAGE = 0.95
COMPONENTS = ("sx", "sy", "txy")
EDGE_GREY = (166, 171, 180)


def kirsch_displacement(x, y, radius, load_pa):
    """Kirsch の平面応力変位 [px] / Kirsch plane-stress displacement in px."""
    mu = YOUNG_PA / (2 * (1 + POISSON))
    kappa = (3 - POISSON) / (1 + POISSON)
    r, theta = np.maximum(np.hypot(x, y), 0.6 * radius), np.arctan2(y, x)
    q = radius / r
    scale = load_pa * radius / (8 * mu)
    c, s, c3, s3 = np.cos(theta), np.sin(theta), np.cos(3 * theta), np.sin(3 * theta)
    return (scale * ((kappa + 1) * c / q + 2 * q * ((1 + kappa) * c + c3) - 2 * q**3 * c3),
            scale * ((kappa - 3) * s / q + 2 * q * ((1 - kappa) * s + s3) - 2 * q**3 * s3))


class SpeckleTrial:
    """余白つき合成スペックル / Synthetic speckle with a padded source texture."""

    def __init__(self, side, *, seed=7, contrast=0.45):
        self.half = (side - 1) / 2
        self.pad = 48
        self.y, self.x = np.mgrid[:side, :side].astype(float) - self.half
        rng = np.random.default_rng(seed)
        texture = ndi.gaussian_filter(rng.standard_normal((side + 2 * self.pad,) * 2), 1.8)
        self.texture = ndi.spline_filter(0.5 + contrast * np.tanh(2 * texture / texture.std()), order=5)

    def exposure(self, x, y, part, blur):
        """撮影座標の輝度を補間する / Sample the texture in exposure coordinates."""
        offset = self.half + self.pad
        pixels = ndi.map_coordinates(self.texture, (y + offset, x + offset), order=5,
                                     prefilter=False, mode="nearest")
        picture = np.where(part, pixels, 0.05)
        return ndi.gaussian_filter(picture, blur) if blur else picture

    def pair(self, displacement, silhouette, *, angle=0.0, shift=(0.0, 0.0), blur=0.0):
        """剛体運動と変位を逆写像する / Invert the rigid pose and deformation for sampling."""
        x, y = self.x, self.y
        c, s = np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))
        xx, yy = x - shift[0], y - shift[1]
        xx, yy = c * xx + s * yy, -s * xx + c * yy
        px, py = xx, yy
        for _ in range(8):
            u, v = displacement(px, py)
            px, py = xx - u, yy - v
        a, b = silhouette(x, y), silhouette(px, py)
        return self.exposure(x, y, a, blur), self.exposure(px, py, b, blur), a, b


def _noisy_photos(photos, seed, noise):
    rng = np.random.default_rng(seed)
    return tuple(q + noise * rng.standard_normal(q.shape) for q in photos[:2])


def measure(photos, seed, noise):
    """同じ測定経路を全写真対に使う / Use the same measurement pipeline for every pair."""
    part, target = photos[2:]
    ref, cur = _noisy_photos(photos, seed, noise)
    flow = fs.dic_displacement(ref, cur, FLOW_WINDOW, region=part, next_region=target)
    strain = fs.strain_from_displacement(flow["u"], flow["v"], STRAIN_WINDOW, "green", region=part)
    return fs.stress_from_strain(*strain, YOUNG_PA, POISSON, "plane_stress", YIELD_PA,
                                 region=part, strain_window=STRAIN_WINDOW, displacement_window=FLOW_WINDOW)


def _figure(path, photographs, part, estimate, truth, coverage, counts, load_mpa):
    """写真・推定・解析解・縁での被覆 / Photos, estimate, analytic truth and edge coverage."""
    from PIL import Image

    sx, sy, shear = truth / 1e6
    vm = np.sqrt(sx**2 - sx * sy + sy**2 + 3 * shear**2)
    limits = (0, 3 * load_mpa)
    ref, loaded = (figs._to_rgb8(q, False, gray=True, vrange=(0, 1)) for q in photographs)
    measured, exact = (figs._to_rgb8(np.nan_to_num(q), False, cmap="viridis", vrange=limits)
                       for q in (estimate["von_mises"] / 1e6, vm))
    exact[~part] = (246, 247, 248)
    measured[~part] = exact[~part]
    measured[part & ~estimate["valid"]] = (30, 34, 43)
    measured[estimate["near_edge"]] = EDGE_GREY

    scale = np.broadcast_to(np.linspace(*limits, measured.shape[1]), (12, measured.shape[1]))
    bar = figs._to_rgb8(scale, False, cmap="viridis", vrange=limits)
    spacer = np.full((8, measured.shape[1], 3), 255, np.uint8)
    blank = np.full_like(bar, 255)
    panels = [np.concatenate((ref, spacer, blank)), np.concatenate((loaded, spacer, blank)),
              np.concatenate((measured, spacer, bar)),
              np.concatenate((exact, spacer, bar))]
    captions = ["基準写真 / Reference", "荷重写真 / Loaded",
                "推定 / Estimate", "解析解 / Kirsch"]
    font = 26
    pad = 18
    assert all(fs.measure_text(title, font_size=font)["width"] < ref.shape[1] for title in captions)
    grid = fs.annotate_figure_grid(panels, captions, ncols=4, pad=pad, caption_h=54, letters=False,
                                   title="穴あき板の相当応力 / von Mises stress around a hole",
                                   font_size=font, min_font_size=font, border=0)
    interior, edge = (100 * q for q in coverage)
    lines = (
        f"遠方荷重 / Remote tension  {load_mpa:g} MPa     "
        f"共通尺度 / Shared scale  {limits[0]}–{limits[1]} MPa",
        f"灰色 / Grey  縁から窓の半幅 / Within half the strain window ({STRAIN_WINDOW // 2} px)"
        "     濃灰 / Dark grey  欠測 / Missing",
        f"内側の被覆率 / Interior coverage  {interior.min():.1f}–{interior.max():.1f}%"
        f"     縁の最初の 10 px / First 10 px at rim  {edge.min():.1f}–{edge.max():.1f}%",
        f"無荷重半幅 / No-load half-widths  公称 / Nominal {COVERAGE:.0%}"
        "     灰色帯には適用外 / Use outside the grey band",
    )
    line_height = 58
    footer = np.ones((line_height * len(lines), grid.shape[1], 3))
    for i, line in enumerate(lines):
        size = fs.measure_text(line, font_size=font)
        assert size["width"] <= footer.shape[1] - 2 * pad and size["height"] <= line_height, size
        footer = fs.text_box(footer, line, (pad, line_height * i), anchor="lt",
                             font_size=font, pad=0, text_color=(0.07, 0.09, 0.13),
                             box_color=(1., 1., 1.))
    out = np.concatenate((grid, footer))
    figs.save("stress", np.clip(out, 0, 1), "穴あき板の写真から求めた相当応力と解析解 / von Mises stress from photographs and by Kirsch")
    if path is not None:
        Image.fromarray(np.rint(np.clip(out, 0, 1) * 255).astype(np.uint8)).save(path)
        print(f"Figure {out.shape[1]}x{out.shape[0]}, text {font} px, "
              f"grey {estimate['near_edge'].sum()} px, interior/rim trials {counts.tolist()}: {path}")


def coverage_trial(*, seed=7, contrast=0.45, blur=0.0, noise=0.01, load_mpa=100,
                   angle=0.0, shift=(0.0, 0.0), figure=None, picture=False):
    """独立な荷重写真で被覆を数える / Count coverage on independently noisy loaded pairs."""
    trial = SpeckleTrial(400, seed=seed, contrast=contrast)
    x, y = trial.x, trial.y
    radius = 65
    load_pa = load_mpa * 1e6
    r = np.hypot(x, y)

    def silhouette(x, y):
        return np.hypot(x, y) >= radius

    def loaded(x, y):
        return kirsch_displacement(x, y, radius, load_pa)

    def unloaded(x, y):
        return 0.0, 0.0

    pose = dict(angle=angle, shift=shift, blur=blur)
    calibration = trial.pair(unloaded, silhouette, **pose)
    photos = trial.pair(loaded, silhouette, **pose)
    interior = (r > radius + 31) & (np.maximum(np.abs(x), np.abs(y)) < trial.half - 45)
    edge = (r >= radius) & (r < radius + 10)
    truth = kirsch_plate_stress(1.0, load_pa, 0.0,
                                x=np.where(photos[2], x / radius, 1.0),
                                y=np.where(photos[2], y / radius, 0.0))
    expected = np.asarray([truth[k] for k in ("sxx", "syy", "txy")])

    runs = [measure(calibration, i, noise) for i in (100, 101)]
    fields = [np.stack([np.where(m["valid"], m[k], np.nan) for m in runs]) for k in COMPONENTS]
    result = fs.stress_uncertainty(*fields, COVERAGE, region=interior)
    widths = np.asarray([result["half_width_mpa"][k] for k in COMPONENTS])

    hits = np.zeros((2, 3), dtype=int)
    signed_bias = []
    support = []
    for noise_seed in (200, 201):
        measured = measure(photos, noise_seed, noise)
        if noise_seed == 200:
            first_estimate = measured
        error = (np.asarray([measured[k] for k in COMPONENTS]) - expected) / 1e6
        hit = (np.abs(error) <= widths[:, None, None]) & measured["valid"]
        hits += [hit[:, interior].sum(axis=1), hit[:, edge].sum(axis=1)]
        good = interior & measured["valid"]
        support.append(good.sum() / interior.sum())
        signed_bias.append(error[:, good].mean(axis=1))
    counts = 2 * np.array([interior.sum(), edge.sum()])
    assert counts.min() > 0
    coverage = hits / counts[:, None]
    if figure is not None or (picture and figs.enabled()):
        assert not (first_estimate["near_edge"] & interior).any()
        assert first_estimate["near_edge"][edge].all()
        assert coverage[1].max() < coverage[0].min()
        _figure(figure, _noisy_photos(photos, 200, noise), photos[2], first_estimate,
                expected, coverage, counts, load_mpa)
    return widths, coverage, np.mean(signed_bias, axis=0), min(support)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Also check altered imaging and load conditions")
    parser.add_argument("--figure", type=Path, help="Write the baseline comparison to this PNG")
    args = parser.parse_args()
    cases = [("Base", {"figure": args.figure, "picture": True})]
    if args.verify:
        cases.extend((
            ("Blur 1.5 px", dict(seed=8, blur=1.5)),
            ("Contrast /3", dict(seed=8, contrast=0.15)),
            ("Noise 3%", dict(seed=9, noise=0.03)),
            ("Load 150 MPa", dict(seed=8, load_mpa=150)),
            ("1 deg + 5 px", dict(seed=8, angle=1, shift=(3, -4))),
        ))
    print("Components sx/sy/txy; coverages include invalid estimates as misses")
    for label, params in cases:
        widths, coverage, bias, support = coverage_trial(**params)
        assert np.isfinite(widths).all() and np.min(widths) > 0
        assert support > 0.97 and np.max(np.abs(bias)) < 12, (label, support, bias)
        assert coverage[0].min() > 0.87, (label, coverage)
        print(f"{label:16} half-width MPa {widths.round(1)}  "
              f"interior % {(100 * coverage[0]).round(1)}  edge % {(100 * coverage[1]).round(1)}  "
              f"signed interior bias MPa {bias.round(1)}")
    if figs.errors():
        print("図の書き出しで失敗 / figures not written:", "; ".join(figs.errors()))
    print("PASS")


if __name__ == "__main__":
    main()
