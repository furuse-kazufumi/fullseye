"""Calculation against simulated photographs with movement, changed light and other patterns: how often a right one is blamed, how large an error must be to be seen.

    python join_check.py right FIRST LAST [small]     right calculation, one pair of photographs for each number
    python join_check.py turn                         right calculation and a wrong even stretch, -5 to 5 degrees
    python join_check.py wrong FIRST LAST [names]     wrong calculations

The photographs are drawn from the series solution of the plate (examples_3d/cad_stress_photo.py), not from the calculation.  The pattern of the loaded photograph is
looked up at the place the material came from, so nothing is warped twice.
"""
import sys
import time

import numpy as np
from scipy import ndimage as ndi

sys.path[:0] = [".", "examples_3d"]
import cad_stress_photo as ex    # noqa: E402

LG, MM = ex.LG, ex.MM
CIRCLE = np.linspace(0, 2 * np.pi, 73)[:-1]


def calculation(radius=5.0, at=(0.0, 0.0), young=70e3, poisson=0.33, thick=4.0, force=16000.0, angle=0.0, held=-20.0, clamp=False):
    """Default: like the real part.  ``held``: the left end is held from this y upwards; ``clamp``: it cannot slide either."""
    plate = {"outline_mm": [(-50, -20), (50, -20), (50, 20), (-50, 20)], "holes_mm": [radius * np.column_stack([np.cos(CIRCLE), np.sin(CIRCLE)]) + at], "thickness_mm": thick}
    a = np.radians(angle)
    left = {"where": {"low_mm": (None, held, None), "high_mm": (-50, None, None)}, "move_mm": (0, 0 if clamp else None, None)}
    pin = {"where": {"high_mm": (-50, -20, None)}, "move_mm": (None, 0, None)}
    return LG.cad_solve_stress(plate, young_mpa=young, poisson=poisson, supports=[left, pin], loads=[{"where": {"low_mm": (50, None, None)}, "force_n": (force * np.cos(a), force * np.sin(a), 0)}])


def photographs(move, seed, shape=(800, 1000), turn=None, plain=False):
    """Two photographs and what was done to the second.  Pattern, noise, movement and light change with the seed."""
    rng = np.random.default_rng(seed)
    grain, noise = rng.uniform(1.6, 2.4), rng.uniform(0.005, 0.015)
    deg = rng.uniform(-5, 5) if turn is None else turn
    shift = rng.uniform(-12, 12, 2)
    gain, slope, gamma = rng.uniform(0.8, 1.2), rng.uniform(-0.15, 0.15, 2), rng.uniform(0.95, 1.08)
    if plain:
        gain, slope, gamma = 1.0, (0, 0), 1.0
    pad = 16
    s = ndi.gaussian_filter(rng.standard_normal((2 * (shape[0] + 2 * pad), 2 * (shape[1] + 2 * pad))), 2 * grain)
    if seed % 2:                                           # dark dots on a light ground instead of an even mixture
        s = np.tanh(3 * (s / s.std() - 0.6))
    s = ndi.spline_filter(0.45 + 0.32 * np.tanh(2 * s / s.std()), 5)
    gx, gy = np.meshgrid(np.linspace(-29, 29, 581), np.linspace(-24, 24, 481))
    r = np.maximum(np.hypot(gx, gy), 1e-3)
    k = np.maximum(0.8 * ex.RADIUS / r, 1)
    table = [ndi.spline_filter(t / MM, 3) for t in move(np.where(r > 1e-3, gx, 1e-3) * k, gy * k)]
    cy, cx = (shape[0] - 1) / 2, (shape[1] - 1) / 2
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]].astype(float)
    c, w = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    out = [np.zeros(shape), np.zeros(shape)]
    for dy in (-0.25, 0.25):
        for dx in (-0.25, 0.25):
            for img, loaded in zip(out, (False, True)):
                X, Y = xx + dx - cx, yy + dy - cy
                if loaded:                                 # undo shift and turn, then the deformation
                    a, b = X - shift[0], Y - shift[1]
                    a, b = c * a + w * b, -w * a + c * b
                    X, Y = a, b
                    for _ in range(8):
                        u, v = (ndi.map_coordinates(t, [(Y * MM + 24) / 0.1, (X * MM + 29) / 0.1], order=3, prefilter=False, mode="nearest") for t in table)
                        X, Y = a - u, b - v
                img += np.where(np.hypot(X, Y) * MM >= ex.RADIUS, ndi.map_coordinates(s, [(Y + cy + pad + 0.5) * 2 - 0.5, (X + cx + pad + 0.5) * 2 - 0.5], order=5, prefilter=False, mode="mirror"), 0.05) / 4
    a, b = out
    b = gain * (1 + slope[0] * (xx - cx) / shape[1] + slope[1] * (yy - cy) / shape[0]) * np.clip(b, 0, 1) ** gamma
    a, b = (q + noise * rng.standard_normal(shape) for q in (a, b))
    region = np.hypot(xx - cx, yy - cy) * MM >= ex.RADIUS
    return a, b, region, (cx, cy), "grain %.1f noise %.1f %% turn %+.1f shift %+.0f %+.0f light x%.2f slope %+.2f %+.2f gamma %.2f" % (grain, 100 * noise, deg, *shift, gain, *slope, gamma)


def compare(calc, photo, seed=0, **k):
    a, b, region, origin, _ = photo
    return LG.cad_compare_photo(a, b, calc, mm_per_px=MM, origin_px=origin, region=region, seed=seed, **k)


def line(r):
    return "largest %.2f limit %.2f %s ratio %.4f +- %.4f measured %.3f turn %+.3f" % (r["largest_difference"], r["limit"], "SEEN" if r["difference_seen"] else "-   ", r["strain_ratio"], r["strain_ratio_noise"], r["measured_share"], r["turn_deg"])


WRONG = {
    "right": {}, "left end clamped": dict(clamp=True), "held on 90 % of the end": dict(held=-16), "held on 80 %": dict(held=-12), "held on 70 %": dict(held=-8), "held on 50 %": dict(held=0),
    "load turned 0.25 deg": dict(angle=0.25), "load turned 0.5 deg": dict(angle=0.5), "load turned 1 deg": dict(angle=1), "load turned 2 deg": dict(angle=2),
    "thickness +2 %": dict(thick=4.08), "thickness +3 %": dict(thick=4.12), "thickness +5 %": dict(thick=4.2), "thickness +10 %": dict(thick=4.4), "thickness -5 %": dict(thick=3.8),
    "Young's modulus +2 %": dict(young=71.4e3), "Young's modulus +3 %": dict(young=72.1e3), "Young's modulus +5 %": dict(young=73.5e3), "Young's modulus +10 %": dict(young=77e3),
    "Poisson 0.33 -> 0.30": dict(poisson=0.30), "Poisson 0.33 -> 0.25": dict(poisson=0.25),
    "hole +4 % (0.4 mm)": dict(radius=5.2), "hole +10 % (1 mm)": dict(radius=5.5), "hole +20 % (2 mm)": dict(radius=6.0), "hole -10 % (1 mm)": dict(radius=4.5), "hole -20 % (2 mm)": dict(radius=4.0),
    "hole 0.25 mm aside": dict(at=(0, 0.25)), "hole 0.5 mm aside": dict(at=(0, 0.5)), "hole 1 mm aside": dict(at=(0, 1.0)), "hole 0.5 mm along": dict(at=(0.5, 0)), "hole 1 mm along": dict(at=(1.0, 0)),
    "load +10 % and Young's modulus +10 %": dict(force=17600.0, young=77e3), "load +10 % and thickness +10 %": dict(force=17600.0, thick=4.4),
}


def main(what, *a):
    move = ex.real_part()
    if what == "right":
        calc, seen, first, last = calculation(), 0, int(a[0]), int(a[1])
        shape = (520, 640) if "small" in a else (800, 1000)
        for k in range(first, last):
            t0, photo = time.time(), photographs(move, k, shape)
            r = compare(calc, photo, k)
            seen += r["difference_seen"]
            print(k, line(r), "|", photo[4], "| %.0f s" % (time.time() - t0), flush=True)
        print("blamed %d of %d" % (seen, last - first))
    elif what == "turn":
        x, y = np.meshgrid(np.linspace(-29, 29, 30), np.linspace(-24, 24, 25))
        P = np.column_stack([x.ravel(), y.ravel()])
        for deg in (-5, -2.5, -1, -0.5, 0, 0.5, 1, 2.5, 5):
            a, b, region, origin, _ = photographs(lambda X, Y: (0 * X, 0 * Y), 11, (520, 640), turn=deg, plain=True)
            text = "%+.1f deg" % deg
            c = np.cos(np.radians(deg)) - 1
            for g in (0.0, c):
                r = LG.cad_compare_photo(a, b, {"nodes_mm": P, "displacement_mm": g * P}, mm_per_px=MM, origin_px=origin, region=region)
                text += "  | stretch %+.6f: %s" % (g, line(r))
            print(text, flush=True)
    elif what == "wrong":
        names = [n for n in WRONG if len(a) < 3 or any(q in n for q in a[2:])]
        calcs = {n: calculation(**WRONG[n]) for n in names}
        for k in range(int(a[0]), int(a[1])):
            photo = photographs(move, k)
            for n in names:
                r = compare(calcs[n], photo, k)
                print(k, "%-38s" % n, line(r), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
