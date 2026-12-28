# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Industrial surfaces and their defects grown from how they are made: one op, the kinds are recipes (data).

``grow_surface(recipe, shape, um_per_px, seed)`` runs a recipe -- a list of steps, each a part and its numbers --
on a grid and returns the height (µm), the colour (normal-incidence reflectance, RGB), the microfacet roughness,
whether each pixel is metal, and the truth for every defect (mask, length, width, depth). A recipe is a name from
:func:`surface_recipes` or a list of steps (names of recipes may be mixed in); it is plain data and can be saved as
JSON. ``surface_image`` lights the result with the existing shading ops (``terrain.surface_normals``,
``specularity.brdf_microfacet``).

The parts change height, colour and roughness in turn:

* ``material``: base colour, metal or not, roughness (typical normal-incidence reflectances of metals; look only);
* ``waviness``: waviness and fine roughness, a self-affine spectrum with a roll-off (checked: Sq);
* ``grooves``: a family of abrasive grooves, each a smooth groove with tapered ends (checked: their direction);
* ``tool_marks``: the crests and troughs of a cutting edge of nose radius ``r`` at feed ``f``, straight
  (turning), arcs (face milling) or concentric (facing), with the disorder of real cutting: a height offset per pass,
  chatter along the marks, a wear profile of the edge repeated in every pass (checked: the crest height,
  ``r - sqrt(r^2 - f^2/4)``, about ``f^2 / (8 r)``);
* ``impacts``: spherical dents (shot blasting, peening) or spherical bumps (grains of a sand mould), one after the
  other: a later one cuts the older ones; ``pile_up``, ``ball_sigma`` and ``round_um`` are set by look only; with
  the number set by the coverage asked (checked: coverage ``1 - exp(-sum of dent areas / area)``);
* ``spread``: patches growing from points with a ragged edge (rust, stains, where a coating lets go); look only;
* ``weave``: two crossing families of cusps (knurling, crosshatch); look only;
* ``weld_ripples``: a weld bead with its crescent ripples and heat tint beside it; look only;
* ``pores``: spherical pits (gas pores in castings); look only;
* ``crack``: a branching crack, narrow and deep; look only;
* ``film``: a coating that smooths what is under it, its colour, drips; look only;
* ``plateau``: the peaks cut off at a height (plateau honing, lapping) (checked: the share of the area cut).

The defects are steps too: ``scratch`` (one long groove), ``dent`` (one large impact), ``crack``, ``rust`` (a
spread with pits, rust colour and rough), ``peel`` (the coating of an earlier ``film`` gone in patches; with no
film before it, a coating of its own colour with the patches gone). Their truth is drawn from the geometry, pixel
for pixel.

Rules: every number is in µm or degrees (angles counter-clockwise from the +column axis); ``seed`` gives the same
answer; each step draws from its own stream (``seed`` and the step's place), so changing one step does not change
the others. ``tileable=True`` makes the result wrap at its edges; the parts that cannot (arcs and concentric marks,
a weld bead) are refused then. Unknown names and parameters that a part does not take are refused with the names it
does take. ``overrides`` changes parameters without rewriting the recipe: ``{"part.param": value}`` for every step
of that part, or ``{"param": value}`` where exactly one part takes it.

What this is not: a model of the material or of the light inside it. The parts make shapes; how they shine comes
from the shading ops. A part with no formula above is defined by its look only.
"""
from __future__ import annotations

import copy
import functools
import json
import math
import operator
import warnings

import numpy as np

__all__ = ["grow_surface", "surface_image", "surface_parts", "surface_recipes"]


# ---- data ----------------------------------------------------------------------------------------------------------
#: Typical normal-incidence reflectances (linear RGB) used for the look of metals; not measured constants.
MATERIALS = {
    "steel": {"reflectance": (0.56, 0.57, 0.58), "metal": True, "roughness": 0.30},
    "stainless": {"reflectance": (0.62, 0.61, 0.58), "metal": True, "roughness": 0.25},
    "aluminium": {"reflectance": (0.91, 0.92, 0.92), "metal": True, "roughness": 0.30},
    "copper": {"reflectance": (0.95, 0.64, 0.54), "metal": True, "roughness": 0.30},
    "brass": {"reflectance": (0.91, 0.78, 0.42), "metal": True, "roughness": 0.30},
    "cast_iron": {"reflectance": (0.45, 0.45, 0.46), "metal": True, "roughness": 0.45},
    "paint": {"reflectance": (0.50, 0.50, 0.50), "metal": False, "roughness": 0.45},
    "rust": {"reflectance": (0.32, 0.15, 0.07), "metal": False, "roughness": 0.85},
}

PARTS = {
    "material": {"name": "steel"},
    "waviness": {"sq_um": 0.1, "corr_um": 150.0, "hurst": 0.8, "aspect": 1.0, "angle_deg": 0.0},
    "grooves": {"count_per_mm2": 50.0, "length_um": 400.0, "length_sigma": 0.5, "width_um": 4.0, "width_sigma": 0.0,
                "depth_um": 0.3, "depth_sigma": 0.5, "angle_deg": 0.0, "spread_deg": 3.0, "wander": 0.0,
                "roughen": 0.0},
    "tool_marks": {"pattern": "straight", "feed_um": 100.0, "nose_radius_um": 800.0, "angle_deg": 0.0,
                   "cutter_radius_um": 5000.0, "center_frac": (0.5, -0.5), "pass_jitter_um": 0.15,
                   "chatter_um": 0.05, "chatter_wavelength_um": 300.0, "wear_um": 0.08, "chips": 1},
    "impacts": {"coverage": 0.98, "ball_radius_um": 200.0, "depth_um": 3.0, "depth_sigma": 0.3, "bumps": False,
                "roughen": 0.1, "ball_sigma": 0.3, "pile_up": 0.5, "round_um": 0.0},
    "spread": {"name": "patch", "count": 3, "radius_um": 150.0, "ragged": 0.4},
    "weave": {"pitch_um": 400.0, "depth_um": 40.0, "angle_deg": 30.0, "flat": 0.3, "round_um": 0.0, "crush": 0.0},
    "weld_ripples": {"width_um": 1200.0, "height_um": 300.0, "ripple_pitch_um": 250.0, "ripple_um": 20.0,
                     "angle_deg": 0.0, "offset_frac": 0.0, "tint": 1.0, "irregular": 0.0},
    "pores": {"count_per_mm2": 2.0, "radius_um": 20.0, "radius_sigma": 0.5, "depth_frac": 0.8, "defect": False},
    "crack": {"length_um": 600.0, "width_um": 3.0, "depth_um": 15.0, "angle_deg": 60.0, "wander": 0.06,
              "branches": 2, "defect": True},
    "film": {"thickness_um": 20.0, "smooth_um": 30.0, "colour": (0.30, 0.38, 0.55), "roughness": 0.35,
             "drips": 0, "hole": "", "orange_peel_um": 0.0, "orange_peel_wavelength_um": 800.0, "grain_um": 0.0},
    "plateau": {"cut_frac": 0.4},
    # defects
    "scratch": {"length_um": 800.0, "width_um": 8.0, "depth_um": 1.0, "angle_deg": 20.0, "wander": 0.05},
    "dent": {"ball_radius_um": 1500.0, "depth_um": 15.0, "center_frac": (0.5, 0.5), "flatten": 0.5, "rim": 0.1},
    "rust": {"count": 2, "radius_um": 200.0, "ragged": 0.5, "pit_depth_um": 3.0, "grain_um": 3.0, "rim_um": 1.0,
             "bleed_um": 40.0},
    "peel": {"count": 1, "radius_um": 250.0, "ragged": 0.4, "thickness_um": 20.0,
             "colour": (0.55, 0.12, 0.10)},
}

DEFECT_PARTS = ("scratch", "dent", "crack", "rust", "peel")
_NOT_TILEABLE = {("tool_marks", "arc"), ("tool_marks", "concentric"), ("weld_ripples", None)}

RECIPES = {
    "polish": [{"part": "material", "name": "stainless"}, {"part": "waviness", "sq_um": 0.02, "corr_um": 300.0},
               {"part": "grooves", "count_per_mm2": 400.0, "length_um": 120.0, "width_um": 2.0, "depth_um": 0.05,
                "angle_deg": 0.0, "spread_deg": 90.0},
               {"part": "plateau", "cut_frac": 0.3}],
    "hairline": [{"part": "material", "name": "stainless"}, {"part": "waviness", "sq_um": 0.15, "corr_um": 40.0,
                                                            "hurst": 0.75, "aspect": 40.0, "angle_deg": 0.0},
                 {"part": "grooves", "count_per_mm2": 300.0, "length_um": 1500.0, "width_um": 10.0,
                  "width_sigma": 1.2, "depth_um": 0.08, "angle_deg": 0.0, "spread_deg": 1.0}],
    "turning": [{"part": "material", "name": "steel"}, {"part": "waviness", "sq_um": 0.05, "corr_um": 300.0},
                {"part": "tool_marks", "pattern": "straight", "feed_um": 100.0, "nose_radius_um": 800.0,
                 "angle_deg": 90.0}],
    "milling": [{"part": "material", "name": "aluminium"}, {"part": "waviness", "sq_um": 0.05, "corr_um": 300.0},
                {"part": "tool_marks", "pattern": "arc", "feed_um": 150.0, "nose_radius_um": 400.0,
                 "angle_deg": 0.0, "cutter_radius_um": 6000.0}],
    "shot_blast": [{"part": "material", "name": "steel"}, {"part": "waviness", "sq_um": 0.3, "corr_um": 300.0},
                   {"part": "impacts", "coverage": 0.98, "ball_radius_um": 150.0, "depth_um": 4.0,
                    "round_um": 4.0}],
    "rolled": [{"part": "material", "name": "steel"},
               {"part": "waviness", "sq_um": 0.15, "corr_um": 200.0, "aspect": 6.0, "angle_deg": 0.0},
               {"part": "grooves", "count_per_mm2": 80.0, "length_um": 3000.0, "width_um": 6.0, "depth_um": 0.2,
                "angle_deg": 0.0, "spread_deg": 0.5},
               {"part": "pores", "count_per_mm2": 5.0, "radius_um": 8.0, "depth_frac": 0.3}],
    "cast": [{"part": "material", "name": "cast_iron"}, {"part": "waviness", "sq_um": 2.0, "corr_um": 600.0},
             {"part": "impacts", "coverage": 0.95, "ball_radius_um": 30.0, "depth_um": 5.0, "bumps": True,
              "roughen": 0.3, "ball_sigma": 0.4, "pile_up": 0.0, "round_um": 8.0},
             {"part": "pores", "count_per_mm2": 1.0, "radius_um": 40.0, "depth_frac": 0.9}],
    "weld": [{"part": "material", "name": "steel"}, {"part": "waviness", "sq_um": 0.4, "corr_um": 300.0},
             {"part": "grooves", "count_per_mm2": 60.0, "length_um": 600.0, "width_um": 5.0, "depth_um": 0.5,
              "angle_deg": 90.0, "spread_deg": 25.0},
             {"part": "weld_ripples", "irregular": 1.0}],
    "knurl": [{"part": "material", "name": "brass"},
              {"part": "weave", "pitch_um": 400.0, "depth_um": 40.0, "flat": 0.1, "round_um": 15.0, "crush": 0.2}],
    "painted": [{"part": "material", "name": "steel"}, {"part": "waviness", "sq_um": 0.3, "corr_um": 200.0},
                {"part": "film", "thickness_um": 30.0, "smooth_um": 40.0, "orange_peel_um": 0.6,
                 "orange_peel_wavelength_um": 800.0, "grain_um": 0.04}],
}


#: What each parameter means (units in the name; angles counter-clockwise from +col).
PARAM_HELP = {
    "material": {"name": "a name of MATERIALS: its colour, metal or not, roughness"},
    "waviness": {"sq_um": "root-mean-square height of the waviness",
                 "corr_um": "where the spectrum rolls off: longer waves than this are flat, shorter ones fall",
                 "hurst": "0..1, how fast the short waves fall: 1 smooth, 0 rough at every scale",
                 "aspect": "1 round; above 1 stretched along angle_deg (rolled sheet)",
                 "angle_deg": "the direction of the stretch"},
    "grooves": {"count_per_mm2": "grooves whose middle is on one mm2", "length_um": "median length",
                "length_sigma": "spread of the length (log-normal sigma)",
                "width_um": "median full width at the foot", "width_sigma": "spread of the width (log-normal "
                "sigma); a groove's depth goes with its width", "depth_um": "mean depth (of a median-width groove)",
                "depth_sigma": "spread of the depth (log-normal sigma)", "angle_deg": "mean direction",
                "spread_deg": "directions are uniform within +- this", "wander": "how much a groove bends "
                "(radians per sqrt px of its length, a random walk of the direction)",
                "roughen": "0..1, how much rougher (microfacet) the inside of the grooves is"},
    "tool_marks": {"pattern": "straight (turning), arc (face milling), concentric (facing)",
                   "feed_um": "distance between passes", "nose_radius_um": "radius of the cutting edge's nose",
                   "angle_deg": "direction of the marks (straight) or of the feed (arc)",
                   "cutter_radius_um": "radius of the milling cutter (arc)",
                   "center_frac": "(row, col) of the centre as a share of the shape (arc, concentric)",
                   "pass_jitter_um": "standard deviation of each pass's height", "chatter_um": "amplitude of "
                   "the vibration along a mark", "chatter_wavelength_um": "its wavelength",
                   "wear_um": "largest height of the worn edge's profile, the same in every pass",
                   "chips": "number of short scratches from chips"},
    "impacts": {"coverage": "share of the area hit, asked (0..0.9999)", "ball_radius_um": "radius of the ball",
                "depth_um": "mean depth of one dent (or height of one bump)", "depth_sigma": "spread of the depth "
                "(log-normal sigma)", "bumps": "False: dents (shot); True: bumps (grains of a sand mould)",
                "roughen": "0..1, rougher where hit", "ball_sigma": "0..1, spread of the ball radius (log-normal sigma); "
                "a dent's depth goes with it", "pile_up": "0..1, the share of the metal pressed out that rises as a "
                "ridge around the dent", "round_um": "the ridges and creases between the dents are rounded over this"},
    "spread": {"name": "the name of the patches, for film's hole", "count": "number of patches",
               "radius_um": "radius of a patch", "ragged": "0..2, how ragged the edge is (0 round)"},
    "weave": {"pitch_um": "distance between grooves of one family", "depth_um": "depth of the grooves",
              "angle_deg": "each family is at +- this", "flat": "0..0.9, the share of the pitch left flat on top",
              "round_um": "corners, edges and groove bottoms rounded over this (a worn wheel)",
              "crush": "0..1, how much the tops are pressed down, unevenly"},
    "weld_ripples": {"width_um": "width of the bead", "height_um": "its height", "ripple_pitch_um": "distance "
                     "between ripples", "ripple_um": "their height", "angle_deg": "direction of the bead",
                     "offset_frac": "-0.5..0.5, where across the shape the bead runs", "tint": "0..1, heat tint",
                     "irregular": "0 a straight, even bead; 1 typical of hand welding: the bead wanders and "
                     "swells, the toes are ragged, the ripples come unevenly"},
    "pores": {"count_per_mm2": "pores per mm2", "radius_um": "median radius", "radius_sigma": "spread of the "
              "radius (log-normal sigma)", "depth_frac": "0..1, how deep the sphere is sunk, as a share of its "
              "radius", "defect": "report them as defects (with truth)"},
    "crack": {"length_um": "length of the main crack", "width_um": "its width", "depth_um": "its depth",
              "angle_deg": "its direction", "wander": "how much it bends (as grooves)", "branches": "number of "
              "branches", "defect": "report it as a defect"},
    "film": {"thickness_um": "thickness of the coating", "smooth_um": "how far the coating levels what is "
             "under it", "colour": "its colour (linear RGB)", "roughness": "its microfacet roughness",
             "drips": "number of runs", "hole": "the name of a spread where the coating is missing",
             "orange_peel_um": "height of the orange peel", "orange_peel_wavelength_um": "distance between its "
             "bumps", "grain_um": "height of the pigment grains (they show a little in the colour too)"},
    "plateau": {"cut_frac": "share of the area cut flat at the top"},
    "scratch": {"length_um": "length", "width_um": "full width at the foot", "depth_um": "depth",
                "angle_deg": "direction", "wander": "how much it bends (as grooves)"},
    "dent": {"ball_radius_um": "radius of what pressed it", "depth_um": "depth", "center_frac": "(row, col) as a "
             "share of the shape", "flatten": "0..1, how much the marks at the bottom are squashed",
             "rim": "0..1, height of the raised edge as a share of the depth"},
    "rust": {"count": "number of patches", "radius_um": "radius of a patch", "ragged": "0..2, how ragged the "
             "edge is", "pit_depth_um": "depth of the pits", "grain_um": "size of the rust grains",
             "rim_um": "height of the swollen rim along the edge", "bleed_um": "how far the brown stain runs out "
             "of the patch (colour only; not in the defect's mask)"},
    "peel": {"count": "number of patches", "radius_um": "radius of a patch", "ragged": "0..2, how ragged the "
             "edge is", "thickness_um": "thickness of the coating (when there is no film before it)",
             "colour": "colour of that coating"},
}


def surface_parts(explain=False) -> dict:
    """The parts with their default parameters (a copy) -> dict.

    With *explain*, each parameter is ``{"default": value, "meaning": text}``."""
    if not explain:
        return copy.deepcopy(PARTS)
    return {part: {k: {"default": copy.deepcopy(v), "meaning": PARAM_HELP[part][k]} for k, v in params.items()}
            for part, params in PARTS.items()}


def surface_recipes() -> dict:
    """The named recipes (a copy; each is JSON) -> dict."""
    return copy.deepcopy(RECIPES)


# ---- helpers -------------------------------------------------------------------------------------------------------
#: No length, count or angle of a surface comes near this; larger numbers are mistakes and overflow later.
_BIG = 1e9
#: The most samples of groove centre lines one step may draw (2 per pixel of length).
_MAX_SAMPLES = 100_000_000


def _num(v, name, op, lo=None, hi=None, lo_open=False):
    lo, hi = -_BIG if lo is None else lo, _BIG if hi is None else hi
    try:
        if isinstance(v, (bool, np.bool_, str)):
            raise TypeError
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("%s: %s must be a number (got %r)" % (op, name, v)) from None
    if not math.isfinite(x) or x < lo or (lo_open and x == lo) or x > hi:
        raise ValueError("%s: %s must be finite%s%s (got %r)" % (
            op, name, (" and > %g" if lo_open else " and >= %g") % lo, " and <= %g" % hi, v))
    return x


def _count(v, name, op):
    x = _num(v, name, op, 0, 1e6)
    if x != int(x):
        raise ValueError("%s: %s must be a whole number (got %r)" % (op, name, v))
    return int(x)


def _flag(v, name, op):
    if not isinstance(v, (bool, np.bool_)):
        raise ValueError("%s: %s must be True or False (got %r)" % (op, name, v))
    return bool(v)


def _vec(v, n, name, op, lo=None, hi=None):
    try:
        items = list(v)
    except TypeError:
        items = []
    if isinstance(v, str) or len(items) != n:
        raise ValueError("%s: %s must be %d numbers (got %r)" % (op, name, n, v))
    return [_num(x, name, op, lo, hi) for x in items]


def _plain(v):
    """Numpy numbers and arrays as plain Python, so that the recipe that ran is JSON."""
    if isinstance(v, (np.generic, np.ndarray)):
        return v.tolist()
    if isinstance(v, (tuple, list)):
        return [_plain(x) for x in v]
    return v


class _Ctx:
    def __init__(self, shape, um, tileable):
        self.H, self.W = shape
        self.um = um
        self.tileable = tileable
        self.y = np.arange(self.H) * um          # µm, along rows (down)
        self.x = np.arange(self.W) * um          # µm, along columns

    def kgrid(self):
        ky = 2 * np.pi * np.fft.fftfreq(self.H, d=self.um)
        kx = 2 * np.pi * np.fft.fftfreq(self.W, d=self.um)
        return np.meshgrid(ky, kx, indexing="ij")


def _blur_fft(a, sigma_px):
    if sigma_px <= 0:
        return a
    H, W = a.shape
    ky = np.fft.fftfreq(H)[:, None]
    kx = np.fft.rfftfreq(W)[None, :]
    g = np.exp(-2 * (np.pi * sigma_px) ** 2 * (ky * ky + kx * kx))
    return np.fft.irfft2(np.fft.rfft2(a) * g, s=a.shape)


def _smooth(ctx, a, sigma_px):
    """Gaussian blur; around the edges only when the surface is tileable, else with the edge values continued."""
    if ctx.tileable or sigma_px <= 0:
        return _blur_fft(a, sigma_px)
    m = int(math.ceil(4 * sigma_px)) + 1
    my, mx = min(m, a.shape[0]), min(m, a.shape[1])
    return _blur_fft(np.pad(a, ((my, my), (mx, mx)), mode="edge"), sigma_px)[my:-my, mx:-mx]


def _splat(H, W, r, c, w):
    """Bilinear splat of weights at (r, c) px onto a periodic grid."""
    r0 = np.floor(r).astype(np.int64)
    c0 = np.floor(c).astype(np.int64)
    fr, fc = r - r0, c - c0
    out = np.zeros(H * W)
    for dr, dc, ww in ((0, 0, (1 - fr) * (1 - fc)), (1, 0, fr * (1 - fc)), (0, 1, (1 - fr) * fc), (1, 1, fr * fc)):
        idx = ((r0 + dr) % H) * W + (c0 + dc) % W
        out += np.bincount(idx, weights=w * ww, minlength=H * W)
    return out.reshape(H, W)


def _groove_kernel_fft(shape, width_px):
    """FFT of a smooth groove cross-section (raised cosine of full width *width_px*), unit peak, radially."""
    H, W = shape
    half = max(0.5 * width_px, 0.5)
    rr = np.minimum(np.arange(H), H - np.arange(H))[:, None].astype(float)
    cc = np.minimum(np.arange(W), W - np.arange(W))[None, :].astype(float)
    d = np.hypot(rr, cc)
    k = np.where(d < half, 0.5 * (1 + np.cos(np.pi * d / half)), 0.0)
    return np.fft.rfft2(k)


#: Samples of groove centre lines held at a time while drawing.
_BATCH = 1 << 20


def _draw_paths(ctx, paths, kernel_width_px):
    """Sum of grooves along *paths* ((rows, cols, depth along) each, any iterable) -> (H, W) depth field,
    peak-normalised."""
    H, W = ctx.H, ctx.W
    # a border as wide as the groove, cut off at the end: what leaves on one side must not come back on the other
    m = 0 if ctx.tileable else int(math.ceil(kernel_width_px)) + 2
    H, W = H + 2 * m, W + 2 * m
    imp = np.zeros((H, W))
    held, count = [], 0

    def put():
        imp[...] += _splat(H, W, *(np.concatenate([q[i] for q in held]) for i in range(3)))
        held.clear()

    for r, c, w in paths:
        if m:
            keep = (r > 1 - m) & (r < H - m - 2) & (c > 1 - m) & (c < W - m - 2)
            r, c, w = r[keep] + m, c[keep] + m, w[keep]
        held.append((r, c, w))
        count += r.size
        if count >= max(_BATCH, H * W // 2):                      # a splat walks over the whole grid too
            put()
            count = 0
    if held:
        put()
    K = _groove_kernel_fft((H, W), kernel_width_px)
    # samples every 0.5 px: a straight run of unit weights sums to 2 per px of the kernel's centre line;
    # divide by the kernel's integral across the line so the groove depth is the weight
    half = max(0.5 * kernel_width_px, 0.5)
    s = np.arange(-math.ceil(half), math.ceil(half) + 1, dtype=float)
    across = np.sum(np.where(np.abs(s) < half, 0.5 * (1 + np.cos(np.pi * s / half)), 0.0))
    K *= np.fft.rfft2(imp)
    imp = None                                                       # free its memory; put() is done
    g = np.fft.irfft2(K, s=(H, W))
    g /= 2.0 * max(across, 1e-12)
    return g[m:H - m, m:W - m]


def _length_in_image(ctx, paths, lengths_px, keep=None):
    """µm of the centre lines that lie on the grid (all of it when the surface wraps): each piece between two samples
    cut at the edges of the image, the outer edges of its pixels. *keep*: what is left of each path, 0 or 1 per piece."""
    px = 0.0
    for i, ((r, c, _), length) in enumerate(zip(paths, lengths_px)):
        if ctx.tileable and keep is None:
            px += length
            continue
        # _walk steps by 0.5 px; its last sample is up to a step short of the end, or beyond it
        step = np.full(r.size - 1, 0.5)
        step[-1] = length - 0.5 * (r.size - 2)
        lo, hi = np.zeros(step.size), np.ones(step.size)
        for x, n in () if ctx.tileable else ((r, ctx.H), (c, ctx.W)):
            x0, dx = x[:-1], np.diff(x) * step / 0.5
            with np.errstate(divide="ignore", invalid="ignore"):
                a, b = (-0.5 - x0) / dx, (n - 0.5 - x0) / dx
            still = dx == 0
            on = (x0 >= -0.5) & (x0 < n - 0.5)
            a, b = np.where(still, np.where(on, 0.0, 1.0), np.minimum(a, b)), np.where(still, on, np.maximum(a, b))
            lo, hi = np.maximum(lo, a), np.minimum(hi, b)
        part = np.clip(hi - lo, 0.0, None)
        if keep is not None:
            part = part * keep[i]
        px += length if np.all(part == 1.0) else float(np.sum(part * step))
    return px * ctx.um


def _on_image(mask, op, why):
    if not mask.any():
        raise ValueError("%s: no pixel of the defect is on the surface (%s), so there is no truth to return; %s"
                         % (op, "%d x %d px" % mask.shape, why))


def _pieces(mask, tileable):
    """Connected pieces (8 neighbours) of *mask* -> (labels, their number, row and column shift in px that puts each
    pixel next to the rest of its piece); on a surface that wraps, across the edges and the corners too."""
    from scipy import ndimage
    lab, n = ndimage.label(mask, np.ones((3, 3)))
    H, W = mask.shape
    zero = np.zeros((n + 1, 2), dtype=np.int64)
    if not tileable or n == 0:
        return lab, n, zero
    ways = [[] for _ in range(n + 1)]                              # label -> (neighbour, tiles between the two)
    r, c = np.nonzero(mask)
    for dr, dc in ((1, -1), (1, 0), (1, 1), (0, 1)):
        r2, c2 = r + dr, c + dc
        over = (r2 >= H) | (c2 >= W) | (c2 < 0)
        tr, tc = r2[over] // H, c2[over] // W
        to = lab[r2[over] % H, c2[over] % W]
        link = np.column_stack([lab[r[over], c[over]], to, tr, tc])[to > 0]
        for i, j, a, b in np.unique(link, axis=0).tolist():
            ways[i].append((j, a, b))
            ways[j].append((i, -a, -b))
    root, place, count = np.zeros(n + 1, dtype=np.int64), zero.copy(), 0
    for first in range(1, n + 1):
        if root[first]:
            continue
        count += 1
        root[first] = count
        todo, members, round_it = [first], [first], [False, False]
        while todo:
            i = todo.pop()
            for j, a, b in ways[i]:
                there = place[i] + (a, b)
                if not root[j]:
                    root[j] = count
                    place[j] = there
                    todo.append(j)
                    members.append(j)
                else:                                             # back at the start from the other side: it goes round
                    round_it = [x or y for x, y in zip(round_it, (place[j] != there).tolist())]
        place[np.ix_(members, np.nonzero(round_it)[0])] = 0        # endless that way: as wide as the tile
    return root[lab], count, (place * (H, W))[lab] if n else zero


def _patch_size(ctx, mask):
    """Length and width (µm) of the largest piece of *mask* along its own axes, and the number of pieces."""
    lab, pieces, place = _pieces(mask, ctx.tileable)
    size = np.bincount(lab.ravel())
    size[0] = 0
    rr, cc = np.nonzero(lab == int(size.argmax()))
    if ctx.tileable:                              # unroll a piece cut by the edge
        by = place[rr, cc]
        rr, cc = rr + by[:, 0], cc + by[:, 1]
    p = np.stack([cc - cc.mean(), rr - rr.mean()])
    _, axes = np.linalg.eigh(p @ p.T)
    e = np.sort(np.ptp(axes.T @ p, axis=1) + 1.0) * ctx.um
    return float(e[1]), float(e[0]), pieces


def _walk(rng, r0, c0, angle, length_px, wander, step=0.5):
    n = max(2, int(math.ceil(length_px / step)))
    th = angle + np.cumsum(rng.normal(0.0, wander * math.sqrt(step), n)) if wander > 0 else np.full(n, angle)
    # angle CCW from +col with rows down: d(row) = -sin, d(col) = cos
    r = r0 + np.concatenate([[0.0], np.cumsum(-np.sin(th[:-1]) * step)])
    c = c0 + np.concatenate([[0.0], np.cumsum(np.cos(th[:-1]) * step)])
    return r, c


def _taper(n, ends):
    """Weights 1 along a path of *n* samples, falling as cos^2 to 0 over *ends* samples at each end."""
    w = np.ones(n)
    m = int(min(ends, n // 2))
    if m > 0:
        t = 0.5 * (1 - np.cos(np.pi * (np.arange(m) + 0.5) / m))
        w[:m] = t
        w[-m:] = t[::-1]
    return w


def _periodic_dist(ctx, r0, c0):
    dr = np.abs(np.arange(ctx.H)[:, None] - r0)
    dc = np.abs(np.arange(ctx.W)[None, :] - c0)
    if ctx.tileable:
        dr = np.minimum(dr, ctx.H - dr)
        dc = np.minimum(dc, ctx.W - dc)
    return np.hypot(dr, dc)


def _noise(ctx, rng, corr_px):
    """Smooth noise of mean 0 and variance 1 on the grid. The mean goes before the scaling: with a correlation length
    near the grid's size it is thousands of times what is left of the variation."""
    n = _blur_fft(rng.normal(size=(ctx.H, ctx.W)), corr_px)
    n = n - n.mean()
    sd = n.std()
    return n / sd if sd > 1e-9 else np.zeros_like(n)     # longer than the grid: no change within it


# ---- parts ---------------------------------------------------------------------------------------------------------
def _snap(ctx, th, f):
    """Direction and spacing of stripes ``u = x sin(th) + y cos(th)`` (period *f*) changed to the nearest ones that
    repeat over the grid: whole stripes across its width and its height. -> (th, f, stripes over the grid)."""
    Wu, Hu = ctx.W * ctx.um, ctx.H * ctx.um
    m = round(Wu * math.sin(th) / f)
    n = round(Hu * math.cos(th) / f)
    if m == 0 and n == 0:
        n = 1
    th2 = math.atan2(m / Wu, n / Hu)
    f2 = 1.0 / math.hypot(m / Wu, n / Hu)
    return th2, f2, max(1, math.gcd(abs(m), abs(n)))


def _bezout(m, n):
    """Whole numbers (a, b) with ``a m + b n = gcd(|m|, |n|)``."""
    a0, b0, r0, a1, b1, r1 = 1, 0, m, 0, 1, n
    while r1:
        q = r0 // r1
        a0, b0, r0, a1, b1, r1 = a1, b1, r1, a0 - q * a1, b0 - q * b1, r0 - q * r1
    return (a0, b0) if r0 >= 0 else (-a0, -b0)


def _p_material(S, ctx, rng, p):
    name = p["name"]
    if not isinstance(name, str) or name not in MATERIALS:
        raise ValueError("material: unknown name %r; known: %s" % (name, ", ".join(sorted(MATERIALS))))
    m = MATERIALS[name]
    S["reflectance"][:] = m["reflectance"]
    S["metal"][:] = m["metal"]
    S["roughness"][:] = m["roughness"]


def _p_waviness(S, ctx, rng, p):
    sq = _num(p["sq_um"], "sq_um", "waviness", 0)
    corr = _num(p["corr_um"], "corr_um", "waviness", 0, lo_open=True)
    hurst = _num(p["hurst"], "hurst", "waviness", 0, 1)
    asp = _num(p["aspect"], "aspect", "waviness", 1)
    th = math.radians(_num(p["angle_deg"], "angle_deg", "waviness"))
    ky, kx = ctx.kgrid()
    # stretched along the angle: the wavenumber along it is scaled by the aspect
    ka = kx * math.cos(th) - ky * math.sin(th)
    kb = kx * math.sin(th) + ky * math.cos(th)
    q2 = (ka * asp) ** 2 + kb * kb
    q0 = 2 * math.pi / corr
    amp = (1.0 + q2 / (q0 * q0)) ** (-(1.0 + hurst) / 2.0)
    amp[0, 0] = 0.0
    z = np.real(np.fft.ifft2(np.fft.fft2(rng.normal(size=(ctx.H, ctx.W))) * amp))
    z = z - z.mean()
    sd = z.std()
    before = S["height"].copy()
    if sd > 0 and sq > 0:
        S["height"] += z * (sq / sd)
    got = float((S["height"] - before).std())
    S["checks"].append({"part": "waviness", "quantity": "Sq_um", "formula": sq, "measured": got,
                        "measured_on": "the change this step made"})


def _groove_paths(ctx, rng, n, length_um, length_sigma, depth_um, depth_sigma, angle_deg, spread_deg, wander,
                  width_px, margin=0.0, width_sigma=0.0):
    """-> (paths, angles, widths px); a path is a function that gives its samples (rows, cols, depth along). With *width_sigma* each groove's width is log-normal about *width_px* (kept
    within 1/6 and 4 times it) and its depth scales with its width (the same cross-section, larger or smaller);
    drawn after the other draws, so a recipe with width_sigma 0 gives the grooves it gave before."""
    paths, angles = [], []
    for _ in range(n):
        L = length_um * math.exp(rng.normal(0, length_sigma)) / ctx.um if length_sigma > 0 else length_um / ctx.um
        a = math.radians(angle_deg + rng.uniform(-spread_deg, spread_deg))
        d = depth_um * math.exp(rng.normal(0, depth_sigma) - 0.5 * depth_sigma ** 2) if depth_sigma > 0 else depth_um
        rm, cm = rng.uniform(-margin, ctx.H + margin), rng.uniform(-margin, ctx.W + margin)
        r0 = rm + 0.5 * L * math.sin(a)
        c0 = cm - 0.5 * L * math.cos(a)
        # a straight groove draws no numbers: its samples are made when it is drawn, not all kept until then
        paths.append((_walk(rng, r0, c0, a, L, wander) if wander > 0 else (r0, c0, a, L), d))
        angles.append(a)
    widths = np.full(n, float(width_px))
    if width_sigma > 0 and n:
        # kept within 1/6 and 4 times the median: the far tail is not grooves of the same process
        widths = width_px * np.clip(np.exp(rng.normal(0, width_sigma, n) - 0.5 * width_sigma ** 2), 1 / 6, 4.0)

    def samples(line, d, w):
        r, c = line if wander > 0 else _walk(None, *line, 0.0)
        return r, c, d * (w / width_px) * _taper(r.size, 4 * max(w, 4.0))         # as drawn: 4 px at least

    return [functools.partial(samples, line, d, w) for (line, d), w in zip(paths, widths)], np.array(angles), widths


def _draw_mixed(ctx, paths, widths):
    """Grooves of different widths: drawn in up to 8 classes of width (equal steps of log width), each class with
    its median width; and never narrower than 4 px: a groove narrower than that is drawn as what the pixels see of
    it, the same cross-section area over 4 px. Normals from central differences need about 4 samples across a
    groove; a narrower groove lights as single steep pixels, white and black dots under grazing light."""
    if not paths:
        return np.zeros((ctx.H, ctx.W))
    widths = np.asarray(widths, float)
    lw = np.log(widths)
    nb = 1 if np.ptp(lw) < 1e-9 else 8
    edges = np.linspace(lw.min(), lw.max() + 1e-9, nb + 1)
    cls = np.clip(np.searchsorted(edges, lw, side="right") - 1, 0, nb - 1)
    g = np.zeros((ctx.H, ctx.W))
    for k in range(nb):
        idx = np.nonzero(cls == k)[0]
        if idx.size == 0:
            continue
        w = float(np.median(widths[idx]))
        drawn = max(w, 4.0)
        g += _draw_paths(ctx, ((r, c, d * (widths[i] / drawn)) for i in idx for r, c, d in (paths[i](),)), drawn)
    return g


def _p_grooves(S, ctx, rng, p):
    op = "grooves"
    dens = _num(p["count_per_mm2"], "count_per_mm2", op, 0)
    w_px = _num(p["width_um"], "width_um", op, 0, lo_open=True) / ctx.um
    length, lsig = _num(p["length_um"], "length_um", op, 0, lo_open=True), _num(p["length_sigma"], "length_sigma", op, 0, 3)
    # grooves whose middle is outside still reach in: without them the density falls towards the edges
    margin = 0.0 if ctx.tileable else 0.5 * length * math.exp(lsig) / ctx.um
    expect = dens * (ctx.H + 2 * margin) * (ctx.W + 2 * margin) * (ctx.um * 1e-3) ** 2
    samples = expect * (2 * length * math.exp(0.5 * lsig ** 2) / ctx.um + 2)
    if samples > _MAX_SAMPLES:
        raise ValueError("%s: about %.3g grooves of %g um on this grid are more than can be drawn; lower count_per_mm2, "
                         "length_um or the shape" % (op, expect, length))
    n = int(rng.poisson(expect))
    paths, ang, widths = _groove_paths(ctx, rng, n, length, lsig, _num(p["depth_um"], "depth_um", op, 0),
                                       _num(p["depth_sigma"], "depth_sigma", op, 0),
                                       _num(p["angle_deg"], "angle_deg", op),
                                       _num(p["spread_deg"], "spread_deg", op, 0, 90),
                                       _num(p["wander"], "wander", op, 0), w_px, margin,
                                       _num(p["width_sigma"], "width_sigma", op, 0, 2))
    g = _draw_mixed(ctx, paths, widths)
    S["height"] -= g
    rough = _num(p["roughen"], "roughen", op, 0, 1)
    if rough > 0 and g.max() > 0:
        S["roughness"] = np.clip(S["roughness"] + rough * np.clip(g / g.max(), 0, 1), 0.02, 1.0)
    if n and float(p["spread_deg"]) < 45.0:
        # direction of the grooves from the structure tensor of the groove field (doubled angles)
        # measured on the surface as it is after this step (what came before included), smoothed: central
        # differences on 2 px grooves lean to 45 deg. Off from the drawn mean by about 1 deg (median), 2 deg at
        # most, and up to 13 deg when strong waviness came before (0.3 um at 2 to 4 um/px)
        gr, gc = np.gradient(_smooth(ctx, S["height"], 1.5))
        jrr, jcc, jrc = float(np.mean(gr * gr)), float(np.mean(gc * gc)), float(np.mean(gr * gc))
        grad_dir = 0.5 * math.atan2(2 * jrc, jcc - jrr)               # gradient angle, rows down
        groove_dir = math.degrees(-(grad_dir + 0.5 * math.pi)) % 180.0  # CCW
        if not g.max() > 0:
            groove_dir = float("nan")                                # nothing was cut: there is no direction to read
        drawn = math.degrees(0.5 * math.atan2(np.mean(np.sin(2 * ang)), np.mean(np.cos(2 * ang)))) % 180.0
        S["checks"].append({"part": op, "quantity": "direction_deg", "formula": drawn, "measured": groove_dir,
                            "count": n, "measured_on": "surface after the step"})


def _sagitta(d, r):
    """Height of a circle of radius *r* above its lowest point, *d* aside: r - sqrt(r^2 - d^2) without cancellation."""
    return d * d / (r + np.sqrt(np.maximum(r * r - d * d, 0.0)))


def _cusp_field(u, f, r, jitter, chatter, t, wear_fn, lowest=0.0):
    """Lowest of all passes at *u*: each pass leaves a circle of radius *r* at u = k f. *lowest*: no pass is offset
    further down than this. The passes are taken from the nearest outwards, until none can come below what is there."""
    u = np.asarray(u, float)
    shape, u = u.shape, u.ravel()
    t = np.broadcast_to(np.asarray(t, float), shape).ravel()
    k = np.floor(u / f)
    best = np.full(u.size, np.inf)
    n = 0
    while n * f < r:
        bound = _sagitta(n * f, r) + lowest                       # passes k - n and k + 1 + n are at least n f away
        at = np.flatnonzero(best > bound)
        if at.size == 0:
            break
        every = at.size > 0.7 * u.size
        for dk in (-n, 1 + n):
            kk = (k if every else k[at]) + dk
            d = (u if every else u[at]) - kk * f
            z = _sagitta(d, r) + wear_fn(d) + jitter(kk) + chatter(kk, t if every else t[at])
            z = np.where(np.abs(d) < r, z, np.inf)                 # beyond its circle a pass cuts nothing
            if every:
                np.minimum(best, z, out=best)
            else:
                best[at] = np.minimum(best[at], z)
        n += 1
    return best.reshape(shape)


def _p_tool_marks(S, ctx, rng, p):
    op = "tool_marks"
    pat = p["pattern"]
    if pat not in ("straight", "arc", "concentric"):
        raise ValueError("%s: pattern must be 'straight', 'arc' or 'concentric' (got %r)" % (op, pat))
    f = _num(p["feed_um"], "feed_um", op, 0, lo_open=True)
    r = _num(p["nose_radius_um"], "nose_radius_um", op, 0, lo_open=True)
    if f >= 2 * r:
        raise ValueError("%s: feed_um %g must be below twice nose_radius_um %g" % (op, f, r))
    th = math.radians(_num(p["angle_deg"], "angle_deg", op))
    js = _num(p["pass_jitter_um"], "pass_jitter_um", op, 0)
    ca = _num(p["chatter_um"], "chatter_um", op, 0)
    cl = _num(p["chatter_wavelength_um"], "chatter_wavelength_um", op, 0, lo_open=True)
    wa = _num(p["wear_um"], "wear_um", op, 0)
    Y, X = np.meshgrid(ctx.y, ctx.x, indexing="ij")
    if pat == "straight":
        # marks run along angle th; the feed is across them
        if ctx.tileable:
            th, f, _ = _snap(ctx, th, f)
            if f >= 2 * r:
                raise ValueError("%s: the feed snapped for tileable, %g, is not below twice nose_radius_um %g"
                                 % (op, f, r))
        t = X * math.cos(th) - Y * math.sin(th)
        u = X * math.sin(th) + Y * math.cos(th)
    else:
        cy, cx = _vec(p["center_frac"], 2, "center_frac", op)
        y0, x0 = float(cy) * ctx.H * ctx.um, float(cx) * ctx.W * ctx.um
        if pat == "concentric":
            u = np.hypot(Y - y0, X - x0)
            t = np.arctan2(Y - y0, X - x0) * np.maximum(u, 1e-9)
        else:
            R = _num(p["cutter_radius_um"], "cutter_radius_um", op, 0, lo_open=True)
            # feed along th; each tooth leaves an arc of radius R bulging forward
            s = (X - x0) * math.cos(th) - (Y - y0) * math.sin(th)
            t = (X - x0) * math.sin(th) + (Y - y0) * math.cos(th)
            u = s - (np.sqrt(np.maximum(R * R - t * t, 0.0)) - R)
    if f < 2 * ctx.um:
        warnings.warn("tool_marks: the feed %g um is below 2 pixels of %g um; the grid cannot show the marks and what it "
                      "shows is a false pattern" % (f, ctx.um), UserWarning, stacklevel=4)
    npass, shift = 100000, 0.0
    if ctx.tileable and pat == "straight":
        # the passes over one period of the grid, so pass k and pass k + npass are the same pass
        Wu, Hu = ctx.W * ctx.um, ctx.H * ctx.um
        m, n = round(Wu * math.sin(th) / f), round(Hu * math.cos(th) / f)        # passes over the width and the height
        npass = max(1, math.gcd(abs(m), abs(n)))
        if ca > 0:
            # a mark comes back to itself after Wu Hu / (f npass) along it (the width or the height for marks along the
            # rows or the columns): whole waves fit in that. Pass k + npass is pass k moved over by a widths and b heights
            Lt = Wu * Hu / (f * npass)
            cl = Lt / max(1, round(Lt / cl))
            a, b = _bezout(m, n)
            shift = round((a * Wu * math.cos(th) - b * Hu * math.sin(th)) / cl, 9)
    jit = rng.normal(0, js, npass) if js > 0 else np.zeros(npass)
    pha = rng.uniform(0, 2 * np.pi, npass)
    wear_x = np.linspace(-1.5 * f, 1.5 * f, 257)
    wear_y = _blur_fft(rng.normal(size=(1, 257)), 3.0)[0]
    wear_y = wa * wear_y / (np.abs(wear_y).max() + 1e-300)

    def jitter(kk):
        return jit[(kk.astype(np.int64)) % jit.size]

    def chatter(kk, tt):
        if ca == 0:
            return 0.0
        phase = pha[(kk.astype(np.int64)) % pha.size]
        if shift:
            phase = phase - 2 * np.pi * ((shift * np.floor(kk / npass)) % 1.0)
        return ca * np.sin(2 * np.pi * tt / cl + phase)

    def wear(d):
        return np.interp(d, wear_x, wear_y)

    first, last = math.floor((u.min() - r) / f), math.ceil((u.max() + r) / f)
    used = jit if last - first >= jit.size else jit[np.arange(first, last + 1) % jit.size]
    z = _cusp_field(u, f, r, jitter, chatter, t, wear, float(used.min()) - ca - wa)
    z0 = z - z.mean()
    nch = _count(p["chips"], "chips", op)
    if nch:
        crest = float(_sagitta(0.5 * f, r))
        w_px = max(1.0, 2.0 / ctx.um)                 # a chip scratch is about 2 µm wide
        paths, _, widths = _groove_paths(ctx, rng, nch, 6 * f, 0.5, 0.1 * crest, 0.5, math.degrees(th), 20.0, 0.01,
                                         w_px)
        z0 = z0 - _draw_mixed(ctx, paths, widths)
    S["height"] += z0
    clean = _cusp_field(np.linspace(0, 3 * f, 3001), f, r, lambda k: 0.0, lambda k, tt: 0.0, 0.0, lambda d: 0.0)
    # on the marks as cut (pass offsets, chatter, wear, chips): peak to valley within each feed, the median over the feeds
    kk = np.floor(u / f).astype(np.int64).ravel()
    kk -= kk.min()
    zz = z0.ravel()
    cnt = np.bincount(kk)
    hi = np.full(cnt.size, -np.inf)
    lo = np.full(cnt.size, np.inf)
    np.maximum.at(hi, kk, zz)
    np.minimum.at(lo, kk, zz)
    full = cnt >= max(4, int(0.5 * np.median(cnt[cnt > 0])))
    cut = float(np.median((hi - lo)[full])) if full.any() else float("nan")
    S["checks"].append({"part": op, "quantity": "crest_height_um", "formula": float(_sagitta(0.5 * f, r)),
                        "measured": cut, "measured_clean": float(clean.max() - clean.min()),
                        "approx_f2_8r": f * f / (8 * r), "feed_um": f, "measured_on": "the marks as cut"})


def _reach(ctx, at, m, n):
    """Pixels within *m* px of *at* along an axis of *n* px, each once, and how far each centre is from *at* (px, with
    sign); on a surface that wraps, the short way round."""
    i = np.arange(math.floor(at) - m, math.floor(at) + m + 1)
    if not ctx.tileable:
        i = i[(i >= 0) & (i < n)]
    elif i.size > n:
        i = np.arange(n)
        d = i + 0.5 - at
        return i, d - n * np.round(d / n)
    return i % n, i + 0.5 - at


def _caps(S, ctx, rng, n, R, depth, depth_sigma, bumps, margin=0.0, strike=False, ball_sigma=0.0, pile_up=0.0):
    """Spherical dents (or bumps) of a ball of radius R, *depth* deep, at random places, one after the other.

    ``strike=False``: the ball's profile is added to the surface it meets (one pore). ``strike=True``: what a stream
    of balls leaves. Each ball goes *depth* below (bumps: above) a level halfway between the surface it meets, as the
    balls before it left it, and the surface before the first ball (what was hit gives less at the next hit), and
    inside its contact the surface becomes the ball's: a later dent wipes out what was under it and cuts the older
    ones, so the depth stays near *depth* as the coverage goes to 1. The share *pile_up* of the volume pressed out rises as a
    ridge around the dent. *ball_sigma* spreads the radii (log-normal, same mean square); the depth goes with it."""
    H, W = ctx.H, ctx.W
    h = S["height"]
    sg = -1.0 if bumps else 1.0
    base = h.copy() if strike else None
    covered, cut = np.zeros((H, W), bool), np.zeros((H, W), bool)
    area_sum = 0.0
    for _ in range(n):
        d = depth * math.exp(rng.normal(0, depth_sigma) - 0.5 * depth_sigma ** 2) if depth_sigma > 0 else depth
        size = math.exp(rng.normal(0, ball_sigma) - ball_sigma ** 2) if ball_sigma > 0 else 1.0
        Rb = R * size
        d = min(d * size, Rb)
        a = math.sqrt(max(2 * Rb * d - d * d, 0.0))
        a_px = a / ctx.um
        area_sum += math.pi * a * a
        rc, cc = rng.uniform(-margin, H + margin), rng.uniform(-margin, W + margin)
        m = int(math.ceil((2.0 if strike else 1.0) * a_px)) + 1
        (ri, dr), (ci, dc) = _reach(ctx, rc, m, H), _reach(ctx, cc, m, W)
        if ri.size == 0 or ci.size == 0:
            continue
        dr, dc = dr[:, None] * ctx.um, dc[None, :] * ctx.um
        dist2 = dr * dr + dc * dc
        inside = dist2 < a * a
        cap = dist2 / (Rb + np.sqrt(np.maximum(Rb * Rb - dist2, 0.0)))       # 0 at the centre, d at the rim
        at = np.ix_(ri, ci)
        if strike:
            if not inside.any():
                continue
            blk = sg * h[at]
            # the ball goes on beyond its nominal contact until it leaves the surface: no step at the rim
            lvl = 0.5 * float(blk[inside].mean()) + 0.5 * sg * float(base[at][inside].mean())
            ball = np.where(dist2 < Rb * Rb, lvl - d + cap, np.inf)
            if pile_up > 0:
                out = float(np.maximum(blk - ball, 0.0).sum())
                ridge = np.exp(-(np.maximum(np.sqrt(dist2) - a, 0.0) / (0.3 * a)) ** 2)
                around = float(ridge[ball >= blk].sum())
                if around > 0:
                    # at a corner of the image little of the ridge is in it: never higher than the dent is deep
                    blk = blk + min(pile_up * out / around, 0.5 * d) * ridge
            new = np.minimum(blk, ball)
            cut[at] |= ball < blk                  # on a slope the ball also cuts beyond its contact circle
            inside &= ball < blk
            h[at] = sg * new
        else:
            # the ball's profile is added to the surface it meets: continuous at the rim (no step where dents overlap)
            dz = np.where(inside, d - cap, 0.0)
            h[at] += -sg * dz
        covered[at] |= inside
    return covered, area_sum, cut


def _p_impacts(S, ctx, rng, p):
    op = "impacts"
    cov = _num(p["coverage"], "coverage", op, 0, 0.9999)
    R = _num(p["ball_radius_um"], "ball_radius_um", op, 0, lo_open=True)
    d = _num(p["depth_um"], "depth_um", op, 0, lo_open=True)
    ds = _num(p["depth_sigma"], "depth_sigma", op, 0)
    bs = _num(p["ball_sigma"], "ball_sigma", op, 0, 1)
    pile = _num(p["pile_up"], "pile_up", op, 0, 1)
    bumps = _flag(p["bumps"], "bumps", op)
    d = min(d, R)
    a2 = 2 * R * d - d * d
    a_px = math.sqrt(a2) / ctx.um
    if a_px < 1.0:
        warnings.warn("impacts: a dent of radius %.3g um is below one pixel of %g um; the grid cannot show its shape"
                      % (math.sqrt(a2), ctx.um), UserWarning, stacklevel=4)
    # balls that land outside still reach in: without them the edges are hit less
    margin = 0.0 if ctx.tileable else 1.5 * a_px
    A = (ctx.H + 2 * margin) * (ctx.W + 2 * margin) * ctx.um ** 2
    expect = -math.log(1 - cov) * A / (math.pi * a2)
    if expect > 5e6:
        raise ValueError("%s: %.3g impacts are needed for this coverage, more than can be drawn; use larger balls, deeper "
                         "dents or a smaller surface" % (op, expect))
    n = int(rng.poisson(expect)) if cov > 0 else 0
    rnd = _num(p["round_um"], "round_um", op, 0)
    before = S["height"].copy()
    covered, area_sum, cut = _caps(S, ctx, rng, n, R, d, ds, bumps, margin, True, bs, pile)
    if rnd > 0:
        S["height"] = before + _smooth(ctx, S["height"] - before, rnd / ctx.um / 2.0)
    ro = _num(p["roughen"], "roughen", op, 0, 1)
    S["roughness"] = np.clip(S["roughness"] + ro * covered, 0.02, 1.0)
    S["checks"].append({"part": op, "quantity": "coverage", "formula": 1 - math.exp(-area_sum / A),
                        "measured": float(covered.mean()), "count": n, "asked": cov,
                        "measured_on": "contact: pixels cut inside a dent's own circle, as the formula counts",
                        "cut_share": float(cut.mean())})      # all pixels a ball cut, on slopes beyond its circle


def _spread_mask(ctx, rng, count, radius_um, ragged):
    """(mask, margin): the patches, and how far inside each pixel is (px, negative outside), a smooth field."""
    rad = radius_um / ctx.um
    noise = _noise(ctx, rng, max(rad / 6.0, 1.0))
    margin = np.full((ctx.H, ctx.W), -np.inf)
    for _ in range(int(count)):
        d = _periodic_dist(ctx, rng.uniform(0, ctx.H), rng.uniform(0, ctx.W))
        margin = np.maximum(margin, rad * (1.0 + ragged * noise) - d)
    return margin > 0, margin


def _soft_edge(margin, edge_px=2.0):
    """0 outside, 1 inside, a smoothstep over *edge_px* across the edge (no ringing, no pixel steps)."""
    t = np.clip(margin / edge_px + 0.5, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _p_spread(S, ctx, rng, p):
    op = "spread"
    m, margin = _spread_mask(ctx, rng, _count(p["count"], "count", op), _num(p["radius_um"], "radius_um", op, 0),
                             _num(p["ragged"], "ragged", op, 0, 2))
    if not isinstance(p["name"], str):
        raise ValueError("%s: name must be text (got %r)" % (op, p["name"]))
    S["masks"][p["name"]] = m
    S["margins"][p["name"]] = margin


def _p_weave(S, ctx, rng, p):
    op = "weave"
    pitch = _num(p["pitch_um"], "pitch_um", op, 0, lo_open=True)
    depth = _num(p["depth_um"], "depth_um", op, 0)
    a = math.radians(_num(p["angle_deg"], "angle_deg", op))
    flat = _num(p["flat"], "flat", op, 0, 0.9)
    rnd = _num(p["round_um"], "round_um", op, 0)
    crush = _num(p["crush"], "crush", op, 0, 1)
    Y, X = np.meshgrid(ctx.y, ctx.x, indexing="ij")
    z = np.full((ctx.H, ctx.W), np.inf)
    for s in (1, -1):
        th, pt = (s * a, pitch) if not ctx.tileable else _snap(ctx, s * a, pitch)[:2]
        u = X * math.sin(th) + Y * math.cos(th) + rng.uniform(0, pt)     # where the part sits: random
        pitch_s = pt
        ph = np.abs((u / pitch_s) % 1.0 - 0.5) * 2               # 0 at the groove centre line, 1 halfway between
        z = np.minimum(z, depth * np.minimum(ph / (1 - flat), 1.0))
    if crush > 0:
        # the tops pressed down unevenly as the wheel rolls: a level that wanders over a few pitches
        lvl = depth * (1.0 - crush * np.clip(0.5 + 0.35 * _noise(ctx, rng, 1.5 * pitch / ctx.um), 0.0, 1.0))
        z = np.minimum(z, lvl)
    if rnd > 0:
        # a worn wheel: corners, edges and groove bottoms rounded over round_um
        z = _smooth(ctx, z, rnd / ctx.um / 2.0)
    S["height"] += z - z.mean()


def _p_weld_ripples(S, ctx, rng, p):
    op = "weld_ripples"
    W_ = _num(p["width_um"], "width_um", op, 0, lo_open=True)
    hb = _num(p["height_um"], "height_um", op, 0)
    pitch = _num(p["ripple_pitch_um"], "ripple_pitch_um", op, 0, lo_open=True)
    ra = _num(p["ripple_um"], "ripple_um", op, 0)
    th = math.radians(_num(p["angle_deg"], "angle_deg", op))
    off = _num(p["offset_frac"], "offset_frac", op, -0.5, 0.5)
    tint = _num(p["tint"], "tint", op, 0, 1)
    irr = _num(p["irregular"], "irregular", op, 0, 3)
    Y, X = np.meshgrid(ctx.y, ctx.x, indexing="ij")
    cy, cx = (0.5 + off) * ctx.H * ctx.um, 0.5 * ctx.W * ctx.um
    s = (X - cx) * math.cos(th) - (Y - cy) * math.sin(th)          # along the bead
    a = (X - cx) * math.sin(th) + (Y - cy) * math.cos(th)          # across
    jitter = _blur_fft(rng.normal(size=(1, 512)), 4.0)[0]
    jitter = 0.15 * pitch * jitter / (np.abs(jitter).max() + 1e-300)
    grid = np.linspace(s.min(), s.max(), 512)
    sj = s + np.interp(s, grid, jitter)
    amp = 1.0
    if irr > 0:
        # a hand or a wandering torch: the bead wanders and swells, its toes are ragged, ripples come unevenly
        def along(corr_um, scale):
            n = _blur_fft(rng.normal(size=(1, 512)), max(corr_um / max(np.ptp(grid), 1e-9) * 512, 1.0))[0]
            n = n - n.mean()
            sd = n.std()
            if sd < 1e-9:                     # a wander longer than the view: none within it
                return np.zeros_like(s)
            return np.interp(s, grid, scale * n / sd)
        a = a - along(1.5 * W_, irr * 0.06 * W_)
        width = W_ * (1.0 + along(1.0 * W_, irr * 0.07))
        sj = sj + along(2.0 * pitch, irr * 0.25 * pitch)
        amp = np.clip(1.0 + along(3.0 * pitch, irr * 0.3), 0.2, None)
        toe = _noise(ctx, rng, max(0.05 * W_ / ctx.um, 1.0)) * irr * 0.03 * W_
        W_eff = np.maximum(width + toe, 0.2 * W_)
    else:
        W_eff = W_
    q = np.clip(1 - (2 * a / W_eff) ** 2, 0, None)
    phase = (sj + 2.0 * a * a / W_) / pitch                        # crescents pointing along the bead
    S["height"] += hb * np.sqrt(q) + amp * ra * np.sqrt(q) * np.cos(2 * np.pi * phase)
    if tint > 0:
        band = np.exp(-((np.abs(a) - 0.75 * W_) / (0.35 * W_)) ** 2) * tint
        straw = np.array([0.75, 0.60, 0.30])
        blue = np.array([0.25, 0.30, 0.55])
        mix = np.clip((np.abs(a) - 0.5 * W_) / W_, 0, 1)[..., None]
        col = straw * (1 - mix) + blue * mix
        S["reflectance"] = S["reflectance"] * (1 - band[..., None]) + col * band[..., None]
    S["roughness"] = np.where(q > 0, np.clip(S["roughness"] + 0.15, 0.02, 1.0), S["roughness"])


def _p_pores(S, ctx, rng, p):
    op = "pores"
    dens = _num(p["count_per_mm2"], "count_per_mm2", op, 0)
    rad = _num(p["radius_um"], "radius_um", op, 0, lo_open=True)
    rs = _num(p["radius_sigma"], "radius_sigma", op, 0)
    df = _num(p["depth_frac"], "depth_frac", op, 0, 1)
    expect = dens * ctx.H * ctx.W * (ctx.um * 1e-3) ** 2
    if expect > 5e6:
        raise ValueError("%s: %.3g pores are more than can be drawn; lower count_per_mm2" % (op, expect))
    n = int(rng.poisson(expect))
    mask = np.zeros((ctx.H, ctx.W), bool)
    for _ in range(n):
        R = rad * math.exp(rng.normal(0, rs)) if rs > 0 else rad
        cov = _caps(S, ctx, rng, 1, R, max(df * R, 1e-6), 0.0, False)[0]
        mask |= cov
    if _flag(p["defect"], "defect", op) and mask.any():
        # the opening of a sphere of radius rad sunk df * rad deep (the median pore; radii vary with radius_sigma)
        wid = 2 * rad * math.sqrt(2 * df - df * df)
        S["defects"].append({"kind": "pore", "mask": mask, "count": n, "width_um": wid, "length_um": wid,
                             "depth_um": df * rad})


def _path_px(length_um, um, op):
    if 2 * length_um / um > _MAX_SAMPLES:
        raise ValueError("%s: length_um %g is more pixels than can be drawn" % (op, length_um))
    return length_um / um


def _crack_paths(ctx, rng, length_um, angle_deg, wander, branches, depth_um):
    L = _path_px(length_um, ctx.um, "crack")
    a = math.radians(angle_deg)
    r0 = 0.5 * ctx.H + 0.5 * L * math.sin(a)
    c0 = 0.5 * ctx.W - 0.5 * L * math.cos(a)
    r, c = _walk(rng, r0, c0, a, L, wander)
    paths = [(r, c, depth_um * _taper(r.size, 6))]
    lengths = [L]
    for _ in range(branches):
        i = int(rng.integers(r.size // 5, max(r.size // 5 + 1, 4 * r.size // 5)))
        la = L * rng.uniform(0.15, 0.4)
        aa = a + rng.choice([-1, 1]) * rng.uniform(0.3, 0.8)
        br, bc = _walk(rng, r[i], c[i], aa, la, wander)
        paths.append((br, bc, 0.6 * depth_um * _taper(br.size, 6)[::-1] * np.linspace(1, 0.2, br.size)))
        lengths.append(la)
    return paths, lengths


def _p_crack(S, ctx, rng, p):
    op = "crack"
    w_px = _num(p["width_um"], "width_um", op, 0, lo_open=True) / ctx.um
    depth = _num(p["depth_um"], "depth_um", op, 0, lo_open=True)
    paths, lengths = _crack_paths(ctx, rng, _num(p["length_um"], "length_um", op, 0, lo_open=True),
                                _num(p["angle_deg"], "angle_deg", op), _num(p["wander"], "wander", op, 0),
                                _count(p["branches"], "branches", op), depth)
    g = _draw_paths(ctx, paths, max(w_px, 1.0))
    S["height"] -= g
    if _flag(p["defect"], "defect", op):
        mask = g > 0.05 * depth
        _on_image(mask, op, "change length_um or the shape")
        S["defects"].append({"kind": "crack", "mask": mask, "length_um": sum(lengths) * ctx.um,
                             "length_in_image_um": _length_in_image(ctx, paths, lengths),
                             "width_um": max(w_px, 1.0) * ctx.um, "depth_um": depth})
        S["lines"][len(S["defects"]) - 1] = paths, lengths


def _p_film(S, ctx, rng, p):
    op = "film"
    th = _num(p["thickness_um"], "thickness_um", op, 0)
    sm = _num(p["smooth_um"], "smooth_um", op, 0)
    col = np.array(_vec(p["colour"], 3, "colour", op, 0, 1))
    rough = _num(p["roughness"], "roughness", op, 0.02, 1)
    hole = p["hole"]
    if not isinstance(hole, str):
        raise ValueError("%s: hole must be the name of a spread, or '' (got %r)" % (op, hole))
    under = S["height"].copy()
    S["under"] = {"height": under, "reflectance": S["reflectance"].copy(), "roughness": S["roughness"].copy(),
                  "metal": S["metal"].copy(), "left": None}
    coat = _smooth(ctx, under, sm / ctx.um) + th
    soft = np.ones((ctx.H, ctx.W))
    if hole:
        if hole not in S["masks"]:
            raise ValueError("%s: hole %r is not a mask made by an earlier spread (have: %s)"
                             % (op, hole, ", ".join(sorted(S["masks"])) or "none"))
        soft = 1.0 - _soft_edge(S["margins"][hole])
    S["under"]["left"] = soft                     # how much of the coating is there: a peel takes it away
    op_um = _num(p["orange_peel_um"], "orange_peel_um", op, 0)
    op_wl = _num(p["orange_peel_wavelength_um"], "orange_peel_wavelength_um", op, 0, lo_open=True)
    gr_um = _num(p["grain_um"], "grain_um", op, 0)
    tex = 0.0
    if op_um > 0:
        # orange peel: the spray drops levelled only part way, a bumpy skin about op_wl between bumps
        tex = tex + op_um * _noise(ctx, rng, max(op_wl / ctx.um / 4.0, 1.0))
    if gr_um > 0:
        # pigment and filler grains just under the skin
        tex = tex + gr_um * _noise(ctx, rng, max(1.5 / ctx.um, 0.6))
    coat = coat + tex
    S["height"] = under + (coat - under) * soft
    if gr_um > 0:
        # the grains show a little in the colour too (a few % in brightness)
        col = col[None, None, :] * (1.0 + 0.04 * np.clip(tex / (gr_um + op_um), -3, 3))[..., None]
    S["reflectance"] = S["reflectance"] * (1 - soft[..., None]) + col * soft[..., None]
    S["metal"] = S["metal"] & (soft < 0.5)
    S["roughness"] = S["roughness"] * (1 - soft) + rough * soft
    nd = _count(p["drips"], "drips", op)
    for _ in range(nd):
        rc, cc = rng.uniform(0, ctx.H * 0.6), rng.uniform(0, ctx.W)
        L = rng.uniform(0.1, 0.3) * ctx.H
        rr = np.arange(ctx.H)[:, None]
        cc_ = np.arange(ctx.W)[None, :]
        side = np.abs(cc_ - cc)
        if ctx.tileable:
            side = np.minimum(side, ctx.W - side)
        wdt = 0.01 * ctx.W * (1 + 0.5 * np.clip((rr - rc) / L, 0, 1))
        d = np.where((rr >= rc) & (rr <= rc + L), side / wdt, np.inf)
        S["height"] += th * 0.6 * np.clip(1 - d * d, 0, None) * soft


def _p_plateau(S, ctx, rng, p):
    cut = _num(p["cut_frac"], "cut_frac", "plateau", 0, 0.99)
    h = S["height"]
    if cut == 0:                                   # the soft minimum below would still press the highest points down
        S["checks"].append({"part": "plateau", "quantity": "cut_share", "formula": 0.0, "measured": 0.0,
                            "measured_on": "surface"})
        return
    lvl = float(np.quantile(h, 1 - cut))
    k = 0.02 * (h.std() + 1e-12)
    S["height"] = lvl - k * np.logaddexp(0.0, (lvl - h) / k)      # a soft minimum of h and lvl, below both
    # on the surface: the share left on the plateau (within 0.7 k of it; a cut point sits ln 2 k below the level)
    S["checks"].append({"part": "plateau", "quantity": "cut_share", "formula": cut,
                        "measured": float(np.mean(S["height"] > lvl - 0.7 * k)), "measured_on": "surface"})


def _p_scratch(S, ctx, rng, p):
    op = "scratch"
    w_px = _num(p["width_um"], "width_um", op, 0, lo_open=True) / ctx.um
    depth = _num(p["depth_um"], "depth_um", op, 0, lo_open=True)
    L = _path_px(_num(p["length_um"], "length_um", op, 0, lo_open=True), ctx.um, op)
    a = math.radians(_num(p["angle_deg"], "angle_deg", op))
    r0 = 0.5 * ctx.H + 0.5 * L * math.sin(a) + rng.uniform(-0.1, 0.1) * ctx.H
    c0 = 0.5 * ctx.W - 0.5 * L * math.cos(a) + rng.uniform(-0.1, 0.1) * ctx.W
    r, c = _walk(rng, r0, c0, a, L, _num(p["wander"], "wander", op, 0))
    paths = [(r, c, depth * _taper(r.size, 4 * max(w_px, 1.0)))]
    g = _draw_paths(ctx, paths, max(w_px, 1.0))
    S["height"] -= g
    mask = g > 0.05 * depth
    _on_image(mask, op, "change length_um or the shape")
    S["defects"].append({"kind": "scratch", "mask": mask, "length_um": L * ctx.um,
                         "length_in_image_um": _length_in_image(ctx, paths, [L]),
                         "width_um": max(w_px, 1.0) * ctx.um, "depth_um": depth, "angle_deg": math.degrees(a)})
    S["lines"][len(S["defects"]) - 1] = paths, [L]


def _p_dent(S, ctx, rng, p):
    """A dent pressed into the surface: the marks stay (pressed down, squashed by *flatten* at the bottom), the
    edge bends smoothly and rises a little (*rim* of the depth)."""
    op = "dent"
    R = _num(p["ball_radius_um"], "ball_radius_um", op, 0, lo_open=True)
    d = min(_num(p["depth_um"], "depth_um", op, 0, lo_open=True), R)
    fl = _num(p["flatten"], "flatten", op, 0, 1)
    rim = _num(p["rim"], "rim", op, 0, 1)
    cy, cx = _vec(p["center_frac"], 2, "center_frac", op)
    a = math.sqrt(2 * R * d - d * d)
    rc, cc = float(cy) * ctx.H, float(cx) * ctx.W
    dist = _periodic_dist(ctx, rc - 0.5, cc - 0.5) * ctx.um
    u = np.clip(dist / a, 0.0, None)
    inside = u < 1
    _on_image(inside, op, "center_frac is (row, column) as a share of the shape, and the dent is %.3g um wide" % (2 * a))
    bowl = np.where(inside, (1 - u * u) ** 2, 0.0)                  # smooth, flat at the rim
    lip = rim * d * np.exp(-((u - 1.0) / 0.25) ** 2)                # the raised edge
    h = S["height"]
    detail = h - _smooth(ctx, h, max(a / ctx.um / 4.0, 1.0))
    S["height"] = h - fl * bowl * detail - d * bowl + lip
    S["defects"].append({"kind": "dent", "mask": inside, "length_um": 2 * a, "width_um": 2 * a, "depth_um": d})


def _p_rust(S, ctx, rng, p):
    op = "rust"
    rad = _num(p["radius_um"], "radius_um", op, 0, lo_open=True)
    m, margin = _spread_mask(ctx, rng, _count(p["count"], "count", op), rad, _num(p["ragged"], "ragged", op, 0, 2))
    pit = _num(p["pit_depth_um"], "pit_depth_um", op, 0)
    _on_image(m, op, "give a larger radius_um or count, or another seed")
    gr = _num(p["grain_um"], "grain_um", op, 0, lo_open=True)
    rim = _num(p["rim_um"], "rim_um", op, 0)
    bleed = _num(p["bleed_um"], "bleed_um", op, 0)
    before = S["height"].copy()
    soft = _soft_edge(margin, 2.0)
    from scipy import ndimage
    pr, pc = (min(int(math.ceil(rad / ctx.um)) + 1, n) for n in m.shape) if ctx.tileable else (1, 1)
    around = np.pad(m, ((pr, pr), (pc, pc)), mode="wrap" if ctx.tileable else "edge")
    # px from the edge; 1 on the outermost pixels of the patch, far from it everywhere when the edge is not in the image
    into = np.full(m.shape, 1e6 * max(rad / ctx.um, 1.0)) if m.all() else ndimage.distance_transform_edt(around)[pr:-pr, pc:-pc]
    # pits and rim leave the outermost pixels of the patch at the height of the metal: a step there tilts the last
    # metal pixels (by about 40 deg), and they mirror a grazing light, 1000 times brighter than the metal
    deep = np.minimum(soft, _soft_edge(into - 2.0, 2.0))
    rough = _noise(ctx, rng, max(0.5 * gr / ctx.um, 0.5))
    S["height"] += deep * pit * (0.5 * rough - 0.5)
    # from orange where the patch is young (its edge, high grains) to dark brown where it is old
    old = np.minimum(into * ctx.um / rad, 1.0)
    shade = np.clip(0.25 + 0.6 * old + 0.16 * _noise(ctx, rng, 6.0) - 0.05 * rough, 0.0, 1.0)[..., None]
    col = np.array([0.52, 0.22, 0.06]) * (1 - shade) + np.array([0.13, 0.05, 0.03]) * shade
    if rim > 0:
        # the oxide swells where it grows into the metal: a raised, broken rim along the edge, inside the patch
        w = max(0.06 * rad, 2.0 * ctx.um) / ctx.um
        x = np.maximum(into - 1.0, 0.0) / w
        S["height"] += rim * x * x * np.exp(2.0 - 2.0 * x) * np.clip(0.7 + 0.5 * _noise(ctx, rng, w), 0, None)
    stain = soft
    if bleed > 0:
        # brown run-off and stain around the patch, fading over bleed_um; colour only, not part of the defect
        b = bleed / ctx.um
        halo = np.where(m, 1.0, np.exp(np.minimum(margin, 0.0) / b) * np.clip(0.6 + 0.4 * _noise(ctx, rng, b / 3),
                                                                              0.0, 1.0))
        stain = np.maximum(soft, 0.6 * halo)
    stain = np.where(m, 1.0, stain)              # no metal colour left where the pixel is no longer metal
    S["reflectance"] = S["reflectance"] * (1 - stain[..., None]) + col * stain[..., None]
    S["metal"] = S["metal"] & (soft < 0.5)
    S["roughness"] = np.where(m, S["roughness"] * (1 - soft) + MATERIALS["rust"]["roughness"] * soft, S["roughness"])
    lng, wid, pieces = _patch_size(ctx, m)
    deepest = float((before - S["height"])[m].max())
    S["defects"].append({"kind": "rust", "mask": m, "length_um": lng, "width_um": wid, "depth_um": deepest,
                         "pieces": pieces})


def _p_peel(S, ctx, rng, p):
    op = "peel"
    th = _num(p["thickness_um"], "thickness_um", op, 0)
    m, margin = _spread_mask(ctx, rng, _count(p["count"], "count", op), _num(p["radius_um"], "radius_um", op, 0,
                                                                                 lo_open=True),
                             _num(p["ragged"], "ragged", op, 0, 2))
    _on_image(m, op, "give a larger radius_um or count, or another seed")
    S["masks"]["peel"] = m
    S["margins"]["peel"] = margin
    if "under" in S:
        # take the coating of the earlier film off inside the patch, with a smooth edge 2 px wide
        U = S["under"]
        soft = _soft_edge(margin)
        m = m & (U["left"] >= 0.5)                # what an earlier peel or a hole left bare cannot come off again
        if not m.any():
            raise ValueError("%s: no coating is left where this patch falls, so nothing comes off; give another seed or a "
                             "larger radius_um, or put a film before it" % op)
        th = float(np.median((S["height"] - U["height"])[m]))
        left = np.minimum(U["left"], 1 - soft)
        soft = 1 - np.divide(left, U["left"], out=np.ones_like(left), where=U["left"] > 0)   # the share that comes off
        U["left"] = left
        S["height"] = S["height"] * (1 - soft) + U["height"] * soft
        S["reflectance"] = S["reflectance"] * (1 - soft[..., None]) + U["reflectance"] * soft[..., None]
        S["roughness"] = S["roughness"] * (1 - soft) + U["roughness"] * soft
        S["metal"] = np.where(m, U["metal"], S["metal"])
    else:
        _p_film(S, ctx, rng, dict(PARTS["film"], thickness_um=th, smooth_um=20.0, colour=p["colour"], roughness=0.4,
                                  drips=0, hole="peel"))
    lng, wid, pieces = _patch_size(ctx, m)
    S["defects"].append({"kind": "peel", "mask": m, "length_um": lng, "width_um": wid, "depth_um": th,
                         "pieces": pieces})


_FN = {"material": _p_material, "waviness": _p_waviness, "grooves": _p_grooves, "tool_marks": _p_tool_marks,
       "impacts": _p_impacts, "spread": _p_spread, "weave": _p_weave, "weld_ripples": _p_weld_ripples,
       "pores": _p_pores, "crack": _p_crack, "film": _p_film, "plateau": _p_plateau, "scratch": _p_scratch,
       "dent": _p_dent, "rust": _p_rust, "peel": _p_peel}


# ---- what is left of a defect ----
def _snapshot(S):
    """A copy of the state that later steps can go on from."""
    T = {k: S[k].copy() for k in ("height", "reflectance", "roughness", "metal")}
    T.update(masks=dict(S["masks"]), margins=dict(S["margins"]), defects=[], checks=[], lines={})
    if "under" in S:
        T["under"] = dict(S["under"])
    return T


def _skip(T, S, ctx, part, p):
    """Make *T*, the state before a defect's step, the state after it had the step left no defect."""
    T["masks"], T["margins"] = dict(S["masks"]), dict(S["margins"])
    if part == "peel" and "under" not in T:       # a peel with no film before it brings its coating: here all of it
        _p_film(T, ctx, None, dict(PARTS["film"], thickness_um=p["thickness_um"], smooth_um=20.0, colour=p["colour"],
                                   roughness=0.4, drips=0, hole=""))


def _effect(T, S):
    """What a defect does to the surface: (how much lower each pixel is, how different its look) with it (S) and
    without it (T)."""
    look = np.abs(T["reflectance"] - S["reflectance"]).max(axis=2)
    look = np.maximum(look, np.abs(T["roughness"] - S["roughness"]))
    return T["height"] - S["height"], np.maximum(look, T["metal"] != S["metal"])


def _what_is_left(ctx, d, line, first, last):
    """Bring the truth of defect *d* to the finished surface. *first*, *last*: its effect right after its step and at
    the end. A pixel stays in the mask while it shows 5 % of the defect's depth (or half of what it showed at first,
    where that was less), or its look; one that a later step lowered because of the defect joins."""
    from scipy import ndimage
    m = d["mask"]
    (low0, look0), (low, look) = first, last
    top = float(np.abs(low0[m]).max())
    tiny = max(1e-6 * top, 1e-9)
    in_height, in_look = np.abs(low0) > tiny, look0 > 1e-6
    stays = (in_height & (np.abs(low) >= np.minimum(0.05 * top, 0.5 * np.abs(low0)))
             | in_look & (look >= np.minimum(0.05, 0.5 * look0)))
    does = m & (in_height | in_look)
    if does.any() and not does[m].all():           # a pixel that showed nothing (the very rim) goes with its neighbour
        near = ndimage.distance_transform_edt(~does, return_distances=False, return_indices=True)
        stays = np.where(does, stays, stays[tuple(near)])
    new = m & stays
    if top > 1e-9 and d["kind"] != "peel":         # the edge of another peel is not this one's
        new |= ~m & (low > 0.05 * top) & (low > 1.0001 * low0 + tiny)
    if np.array_equal(new, m):
        return
    d["mask"] = new
    if line is not None:
        keep = []
        for r, c, _ in line[0]:
            at = tuple(np.floor(0.5 * (x[:-1] + x[1:]) + 0.5).astype(np.int64) for x in (r, c))
            if ctx.tileable:
                on, at = np.ones(at[0].size, bool), (at[0] % ctx.H, at[1] % ctx.W)
            else:
                on = (at[0] >= 0) & (at[0] < ctx.H) & (at[1] >= 0) & (at[1] < ctx.W)
                at = tuple(np.where(on, x, 0) for x in at)
            was = np.flatnonzero(on & m[at])       # the tapered ends are in no mask: they go with the nearest that is
            if was.size == 0:
                keep.append(np.full(on.size, float(new.any())))
                continue
            i = np.arange(on.size)
            j = np.clip(np.searchsorted(was, i), 1, was.size - 1) if was.size > 1 else np.zeros(i.size, np.int64)
            near = np.where(i - was[j - 1] <= was[j] - i, was[j - 1], was[j]) if was.size > 1 else np.full(i.size, was[0])
            keep.append(new[at][near].astype(float))
        d["length_in_image_um"] = _length_in_image(ctx, *line, keep=keep)
    if d["kind"] in ("rust", "peel"):
        d["length_um"], d["width_um"], d["pieces"] = _patch_size(ctx, new) if new.any() else (0.0, 0.0, 0)


# ---- the op --------------------------------------------------------------------------------------------------------
def _expand(recipe, op):
    if isinstance(recipe, (str, dict)):
        recipe = [recipe]
    try:
        items = list(recipe)
    except TypeError:
        raise ValueError("%s: recipe must be a name, a step (dict) or a list of them (got %r)"
                         % (op, recipe)) from None
    if not items:
        raise ValueError("%s: the recipe has no steps; give a name (%s) or steps" % (op, ", ".join(sorted(RECIPES))))
    steps = []
    for it in items:
        if isinstance(it, str):
            if it in RECIPES:
                steps.extend(copy.deepcopy(RECIPES[it]))
            elif it in PARTS:
                steps.append({"part": it})
            else:
                raise ValueError("%s: unknown recipe or part %r; recipes: %s; parts: %s"
                                 % (op, it, ", ".join(sorted(RECIPES)), ", ".join(sorted(PARTS))))
        elif isinstance(it, dict) and "part" in it:
            steps.append(copy.deepcopy(dict(it)))
        else:
            raise ValueError("%s: each step must be a recipe name, a part name or a dict with 'part' (got %r)"
                             % (op, it))
    for s in steps:
        part = s["part"]
        if not isinstance(part, str) or part not in PARTS:
            raise ValueError("%s: unknown part %r; parts: %s" % (op, part, ", ".join(sorted(PARTS))))
        bad = sorted(str(k) for k in set(s) - {"part"} - set(PARTS[part]))
        if bad:
            raise ValueError("%s: part %r does not take %s; it takes: %s"
                             % (op, part, ", ".join(bad), ", ".join(sorted(PARTS[part]))))
    return steps


def _apply_overrides(steps, overrides, op):
    if not isinstance(overrides, dict) or not all(isinstance(k, str) for k in overrides):
        raise ValueError("%s: overrides must be a dict {'part.param': value} (got %r)" % (op, overrides))
    for key, val in overrides.items():
        if "." in key:
            part, name = key.split(".", 1)
            hit = [s for s in steps if s["part"] == part]
            if not hit:
                raise ValueError("%s: override %r: no step of part %r in this recipe (parts here: %s)"
                                 % (op, key, part, ", ".join(sorted({s['part'] for s in steps}))))
            if name not in PARTS[part]:
                raise ValueError("%s: override %r: part %r does not take %r; it takes: %s"
                                 % (op, key, part, name, ", ".join(sorted(PARTS[part]))))
            for s in hit:
                s[name] = val
        else:
            parts = sorted({s["part"] for s in steps if key in PARTS[s["part"]]})
            if len(parts) != 1:
                usable = sorted({"%s.%s" % (s["part"], k) for s in steps for k in PARTS[s["part"]]})
                raise ValueError("%s: override %r fits %s; name it as part.param, one of: %s"
                                 % (op, key, "no step" if not parts else "the parts " + ", ".join(parts),
                                    ", ".join(usable)))
            for s in steps:
                if s["part"] == parts[0]:
                    s[key] = val
    return steps


def grow_surface(recipe, shape=(512, 512), um_per_px=2.0, seed=0, overrides=None, tileable=False):
    """Grow an industrial surface and its defects, with their truth, from a recipe of how it is made -> dict.

    ``recipe``: a recipe name (:func:`surface_recipes`), a part name, a step ``{"part": name, param: value, ...}``
    or a list of these (applied in order; recipes and defects mix freely, e.g. ``["turning", {"part": "scratch"}]``).
    ``shape``: (rows, cols). ``um_per_px``: the pixel size in µm. ``seed``: an integer; the same seed gives the same
    surface. ``overrides``: ``{"part.param": value}`` or ``{"param": value}`` (see the module). ``tileable``: wrap
    at the edges.

    Returns ``height_um`` (H, W), ``reflectance`` (H, W, 3, normal-incidence, linear), ``roughness`` (H, W,
    microfacet roughness in (0, 1]), ``metal`` (H, W, bool), ``defects`` (list of dicts: ``kind``, ``mask``,
    ``length_um``, ``width_um``, ``depth_um``, see below), ``masks`` (named patches from ``spread``), ``checks``
    (formula against measurement, per part that has one), ``recipe`` (the steps as run, JSON), ``um_per_px``,
    ``seed`` and ``tileable``.

    The truth of a defect: for ``scratch`` and ``crack`` the whole length drawn (branches included), and
    ``length_in_image_um``, the part of it that is on the surface; the width is the full width of the groove at its
    foot (at half depth it is about half of that, and never drawn narrower than one pixel). For ``dent`` the diameter
    of the rim, also when it reaches over the edge. For ``rust`` and ``peel`` the size of the largest piece along its
    own axes, with ``pieces``; the depth of ``rust`` is the deepest pit. For ``scratch``, ``crack`` and ``dent``
    ``depth_um`` is the depth asked.
    A standalone ``peel`` creates a coating with a bare patch. With a prior film, it reports the thickness removed
    and refuses a patch with no coating left. ``peel`` 単独では剥離部のある塗膜を作る。先に塗膜があれば除去した厚さを返し、
    パッチに塗膜が残っていなければエラーになる。

    Every defect reports ``mask``, ``area_in_image_um2`` and ``depth_in_image_um`` on the finished surface, against
    the same surface grown without the defect. ``scratch`` and ``crack`` also report ``length_in_image_um``. The
    size of rust and peel also reflects the finished surface. 仕上げ後のマスク・面積・深さは全欠陥に付き、
    ``length_in_image_um`` は傷と割れに付く。
    A pixel is in the mask while it shows 5 % of the defect's depth, or its look
    (for ``peel``: where at least half of the coating is gone, and that still shows).
    ``depth_in_image_um`` is the largest drop of a pixel in the mask: less than asked where the bottom of a narrow
    groove falls between pixels or a coating fills it, more for a dent that flattens a rough surface. ``remains`` is
    False when nothing is left (peeled off with the coating, covered, blasted away): the mask is empty, the values in
    the image are 0. A defect with no pixel on the surface is refused.

    A kind of your own is a list of steps; save it as JSON and pass it back as the recipe::

        mine = [{"part": "material", "name": "brass"},
                {"part": "grooves", "count_per_mm2": 200, "length_um": 900, "angle_deg": 45, "spread_deg": 2},
                {"part": "impacts", "coverage": 0.1, "ball_radius_um": 60, "depth_um": 1}]
        text = json.dumps(mine)
        s = grow_surface(json.loads(text), (512, 512), 2.0, seed=1)
        s = grow_surface(json.loads(text) + ["scratch"], (512, 512), 2.0, seed=1, overrides={"scratch.depth_um": 3})

    ``surface_parts()`` gives every part with its parameters and their defaults.
    """
    op = "grow_surface"
    try:
        H, W = (operator.index(v) for v in shape)
    except (TypeError, ValueError):
        raise ValueError("%s: shape must be two integers (got %r)" % (op, shape)) from None
    if H < 8 or W < 8 or H * W > 64_000_000:
        raise ValueError("%s: shape %r must be at least 8 x 8 and at most 64 Mpx" % (op, shape))
    um = _num(um_per_px, "um_per_px", op, 0, lo_open=True)
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or seed < 0:
        raise ValueError("%s: seed must be a non-negative integer (got %r)" % (op, seed))
    steps = _expand(recipe, op)
    if overrides is not None:
        steps = _apply_overrides(steps, overrides, op)
    full = []
    for s in steps:
        p = copy.deepcopy(PARTS[s["part"]])
        p.update({k: _plain(v) for k, v in s.items() if k != "part"})
        full.append((s["part"], p))
    if tileable:
        for part, p in full:
            key = (part, p.get("pattern")) if part == "tool_marks" else (part, None)
            if key in _NOT_TILEABLE:
                raise ValueError("%s: %s%s cannot wrap at the edges; drop tileable or the step (tileable parts: "
                                 "all but tool_marks arc and concentric, weld_ripples)"
                                 % (op, part, "" if p.get("pattern") is None else " " + p["pattern"]))
    ctx = _Ctx((H, W), um, bool(tileable))
    S = {"height": np.zeros((H, W)), "reflectance": np.empty((H, W, 3)), "roughness": np.empty((H, W)),
         "metal": np.empty((H, W), bool), "defects": [], "masks": {}, "margins": {}, "checks": [],
         "lines": {}}
    m = MATERIALS["steel"]
    S["reflectance"][:] = m["reflectance"]
    S["metal"][:] = True
    S["roughness"][:] = m["roughness"]
    follow, lows = [], {}
    for i, (part, p) in enumerate(full):
        rng = np.random.default_rng([int(seed), i])
        defect = part in DEFECT_PARTS or p.get("defect") is True
        before = None
        if defect:                                 # with steps to come, the whole state; at the end the height will do
            before = _snapshot(S) if i + 1 < len(full) or part == "peel" else {"height": S["height"].copy()}
        have = len(S["defects"])
        _FN[part](S, ctx, rng, p)
        if len(S["defects"]) == have:
            continue
        if "masks" in before:
            _skip(before, S, ctx, part, p)
        if i + 1 < len(full):
            follow.append((have, i, before, _effect(before, S)))
        else:
            lows[have] = before["height"] - S["height"]
    for n, i, T, first in follow:
        # what the later steps left of the defect: the same steps, with the same numbers, on the surface without it
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for j in range(i + 1, len(full)):
                if full[i][0] == full[j][0] == "peel":
                    continue                       # what the first peel took off, the second did not
                _FN[full[j][0]](T, ctx, np.random.default_rng([int(seed), j]), full[j][1])
        last = _effect(T, S)
        _what_is_left(ctx, S["defects"][n], S["lines"].get(n), first, last)
        lows[n] = last[0]
    for n, d in enumerate(S["defects"]):
        m = d["mask"]
        d["remains"] = bool(m.any())
        d["area_in_image_um2"] = float(np.count_nonzero(m)) * um * um
        d["depth_in_image_um"] = max(float(lows[n][m].max()), 0.0) if m.any() else 0.0
    run = [dict({"part": part}, **p) for part, p in full]
    run = json.loads(json.dumps(run))      # the recipe as run is plain data
    return {"height_um": S["height"], "reflectance": np.clip(S["reflectance"], 0.0, 1.0),
            "roughness": np.clip(S["roughness"], 0.02, 1.0), "metal": S["metal"], "defects": S["defects"],
            "masks": S["masks"], "checks": S["checks"], "recipe": run, "um_per_px": um, "seed": int(seed),
            "tileable": bool(tileable)}


def surface_image(surface, light_zenith_deg=75.0, light_azimuth_deg=0.0, view_zenith_deg=0.0, diffuse=0.05,
                  levels=8):
    """Light a grown surface -> (H, W, 3) radiance-like image (not tone-mapped).

    Normals from ``terrain.surface_normals``; the specular lobe from ``specularity.brdf_microfacet`` with the
    surface's reflectance as ``f0`` (per channel) and its roughness (taken in *levels* steps); plus a small diffuse
    part. Where the surface is not metal (paint, rust) the colour is the diffuse one, and the gloss is the white one of
    a dielectric (``f0`` 0.04). ``light_zenith_deg`` is measured from the surface normal: shallow ridges and troughs show only with the
    light at 70 to 80 degrees from it. Azimuth counter-clockwise from +col.
    """
    import specularity
    import terrain
    op = "surface_image"
    need = ("height_um", "um_per_px", "roughness", "reflectance", "metal")
    if not isinstance(surface, dict) or any(k not in surface for k in need):
        raise ValueError("%s: surface must be what grow_surface returns (a dict with %s)" % (op, ", ".join(need)))
    h = np.asarray(surface["height_um"], float)
    um = float(surface["um_per_px"])
    lz = math.radians(_num(light_zenith_deg, "light_zenith_deg", op, 0, 89.9))
    la = math.radians(_num(light_azimuth_deg, "light_azimuth_deg", op))
    vz = math.radians(_num(view_zenith_deg, "view_zenith_deg", op, 0, 89.9))
    # the normals' frame: x along columns, y along rows (down), z up
    light = (math.sin(lz) * math.cos(la), -math.sin(lz) * math.sin(la), math.cos(lz))
    view = (math.sin(vz), 0.0, math.cos(vz))
    if surface.get("tileable"):                   # the slope at an edge is towards the pixel on the other side
        n = terrain.surface_normals(np.pad(h, 1, mode="wrap"), cell=um)[1:-1, 1:-1]
    else:
        n = terrain.surface_normals(h, cell=um)
    rough = np.asarray(surface["roughness"], float)
    refl = np.asarray(surface["reflectance"], float)
    diffuse = _num(diffuse, "diffuse", op, 0, 1)
    lv = _count(levels, "levels", op)
    if lv < 1:
        raise ValueError("%s: levels must be at least 1 (got %r)" % (op, levels))
    edges = np.quantile(rough, np.linspace(0, 1, lv + 1))
    which = np.clip(np.searchsorted(edges[1:-1], rough, side="right"), 0, lv - 1)
    metal = np.asarray(surface["metal"], bool)
    ndl = np.clip(n @ np.asarray(light) / np.linalg.norm(light), 0.0, 1.0)
    out = np.zeros(h.shape + (3,))
    for k in range(lv):
        sel = which == k
        if not sel.any():
            continue
        rk = float(np.clip(np.median(rough[sel]), 0.02, 1.0))
        # Schlick's F is linear in f0, so the lobe at f0 is s0 + f0 (s1 - s0) from the lobes at 0 and 1
        s0 = specularity.brdf_microfacet(n, light=light, view=view, roughness=rk, f0=0.0)
        s1 = specularity.brdf_microfacet(n, light=light, view=view, roughness=rk, f0=1.0)
        for ch in range(3):
            f0 = np.where(metal, refl[..., ch], 0.04)
            body = np.where(metal, diffuse, 1.0) * refl[..., ch]
            val = (s0 + f0 * (s1 - s0)) * ndl + body * ndl / math.pi
            out[..., ch] = np.where(sel, val, out[..., ch])
    return out
