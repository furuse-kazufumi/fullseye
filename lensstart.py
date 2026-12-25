# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""lensstart — from "I need a lens" to the numbers, and to whether a lens has to be designed at all.

``raytrace`` / ``lensopt`` / ``lensglobal`` work on a prescription. Somebody who starts with a camera, a part and
a distance has none, and most of the time needs none: an ordinary machine-vision lens does the job.
:func:`lens_design_start` takes the requirements in the words of a machine-vision user and answers in three steps:

1. **check** — what is missing or contradicts itself is a ``ValueError`` that names the values and what to give;
2. **paraxial answer** — magnification, focal length, angles, image circle, working f-number, diffraction, depth;
3. **is a stock lens enough** — the usual focal lengths next to the computed one, with the field and the distance
   each of them gives, and a list of reasons with numbers behind the verdict.

Choosing a design type and scaling a starting prescription are not done here; ``next_steps`` names the ops that
work on a prescription.

The optics is not written a second time: the conjugates come from ``optics.thin_lens``, the diffraction / sampling
limits and the depth of field from the formulas ``visiondesign`` shares with ``optscene.optical_budget``, the
contrast from ``optics.mtf_diffraction``, the corner light from ``optics.relative_illumination``.

The ranges of ordinary lenses (:data:`STOCK_FOCAL_MM`, :data:`MOUNTS`, ...) are general ranges read from the
published guides in :data:`SOURCES`. They say nothing about a particular product.
"""
from __future__ import annotations

import math
import re

import numpy as np

import optics
import visiondesign

__all__ = ["lens_design_start", "STOCK_FOCAL_MM", "F_STOPS", "MOUNTS", "SOURCES", "VERDICTS"]

#: Usual focal lengths (mm) of fixed-focal-length machine-vision lenses. 6 .. 75 is the list in "how to choose a
#: lens"; 4, 5 and 100 lie inside the range 3.5 .. 100 mm that one maker's C-mount series spans ("fixed focal").
STOCK_FOCAL_MM = (4.0, 5.0, 6.0, 8.0, 12.0, 16.0, 25.0, 35.0, 50.0, 75.0, 100.0)
#: Full f-stops. Such lenses usually open to about f/1.4 .. f/2 and close to f/11 .. f/22 ("fixed focal").
F_STOPS = (1.4, 2.0, 2.8, 4.0, 5.6, 8.0, 11.0, 16.0, 22.0)
#: mount: (flange focal distance mm, usual largest image circle mm, note). None = not fixed by the mount.
MOUNTS = {
    "S": (None, 8.0, "M12 x 0.5 thread, the flange distance depends on the lens"),
    "CS": (12.526, 11.0, "1 inch thread with 32 turns per inch"),
    "C": (17.526, 17.6, "1 inch thread with 32 turns per inch"),
    "F": (46.5, 43.3, "bayonet, for large area sensors and line sensors"),
    "M42": (None, 43.3, "the thread does not fix the flange distance; used up to the 35 mm format"),
    "M58": (None, 58.0, "the thread does not fix the flange distance; the limit is only the thread diameter"),
    "M72": (None, 72.0, "the thread does not fix the flange distance; the limit is only the thread diameter"),
}
#: Where the general ranges and rules come from (key used in the reasons -> text).
SOURCES = {
    "how to choose a lens": "The Imaging Source, 'How to Choose a Lens for Machine Vision' (glossary): f = sensor x "
                            "distance / field; focal lengths 6, 8, 12, 16, 25, 35, 50, 75 mm; C-mount up to 1.1 inch, "
                            "CS-mount up to 2/3 inch, S-mount up to 1/2 inch",
    "fixed focal": "Edmund Optics, catalogue text of a 2/3 inch C-mount fixed-focal-length series: 3.5 to 100 mm, "
                   "most models open to between f/1.4 and f/2.8 and close to f/16",
    "lens mounts": "Edmund Optics, application note 'Lens Mounts': flange distances 17.526 mm (C), 12.526 mm (CS), "
                   "46.5 mm (F)",
    "focal length and field": "Edmund Optics, application note 'Understanding Focal Length and Field of View': the "
                              "working distance is measured from the mechanical front of the lens, where the vertex "
                              "of the viewing angle is rarely located",
    "two pixels": "National Instruments, 'Calculating Camera Sensor Resolution and Lens Focal Length': at least two "
                  "pixels on the smallest feature",
    "close-up rings": "1stVision, article on close-up rings: a 12 mm lens without a ring reaches 0.111x at 100 mm, "
                      "with a 5 mm ring 0.414x at 13.5 mm",
    "telecentric size": "Vision Systems Design, 'Lens choices abound for vision system designers': a telecentric lens "
                        "has to be as large as the object",
    "bands": "Edmund Optics, application note 'What is SWIR?': silicon sensors end near 1000 nm; short-wave infrared "
             "lenses are made for about 900 to 1700 nm",
    "line-scan close-up": "Edmund Optics, LS series line-scan lenses: 1.65x to 2.65x for sensors up to 82 mm (16k pixels "
                          "of 5 micrometres), focal lengths 99 and 117 mm",
    "large telecentric": "Edmund Optics, telecentric lens catalogue: fixed magnifications such as 1x for C-mount, models "
                         "for the 35 mm format; fields up to 242 mm in the TitanTL brochure of 2017",
}
#: Sensor format names (the diagonals are in ``optscene``; a trailing inch sign or "inch" is accepted, too).
SENSOR_FORMATS = ("1/3", "1/2.5", "1/2", "1/1.8", "2/3", "1", "1.1", "4/3", "APS-C", "35mm")
#: Where the working distance may start.
DISTANCE_FROM = ("lens_front", "principal_plane")
#: The possible verdicts.
VERDICTS = ("stock_lens", "stock_lens_other_distance", "special_stock_lens", "custom_design_likely",
            "change_requirements", "cannot_tell")

#: The rules of this function: name -> (value, unit, reason). They are choices, not data of a maker; where one of them
#: decides, the text of the reason says so.
RULES = {
    "macro_from": (0.5, "x", "from here lenses are usually ordered by magnification; makers draw the line differently"),
    "close_from": (0.12, "x", "a published 12 mm lens reaches 0.111x without a spacer ring"),
    "macro_to": (2.0, "x", "above it microscope-type objectives are usual, ordered by numerical aperture"),
    "distance_allowance": (30.0, "mm", "the front principal plane may lie this far (or one focal length) behind the front"),
    "macro_focal_most": (200.0, "mm", "close-up lenses for photography end near this focal length"),
    "focal_most": (800.0, "mm", "long photographic lenses end near this focal length"),
    "large_focal_most": (300.0, "mm", "lenses for large and line sensors are often longer than 100 mm"),
    "angle_usual": (116.0, "deg", "3.5 mm on a 2/3 inch sensor, the widest lens of the cited series, spans 115 degrees"),
    "angle_most": (130.0, "deg", "a wider picture with straight lines has very dark, stretched corners"),
    "telecentric_field_most": (250.0, "mm", "the widest field in the cited brochure is 242 mm"),
    "telecentric_sensor_most": (43.3, "mm", "the cited catalogue has telecentric lenses up to the 35 mm format"),
    "line_macro_most": (2.65, "x", "the cited close-up lenses for line sensors end here"),
    "fast_most": (0.85, "f-number", "lenses of about f/0.95 are sold, faster ones hardly"),
    "objective_na_per_x": (0.05, "NA per x", "generous for objectives: 0.25 at 5x, 0.5 at 10x"),
    "objective_na_most": (0.95, "NA", "the largest aperture of objectives that work in air"),
    "contrast_least": (0.1, "contrast", "below it a detail hardly stands out from noise, even with a perfect lens"),
}
(_MACRO_FROM, _CLOSE_FROM, _MACRO_TO, _DISTANCE_ALLOWANCE, _MACRO_FOCAL_MOST, _FOCAL_MOST, _LARGE_FOCAL_MOST, _ANGLE_USUAL,
 _ANGLE_MOST, _TELECENTRIC_FIELD_MOST, _TELECENTRIC_SENSOR_MOST, _LINE_MACRO_MOST, _FAST_MOST, _OBJECTIVE_NA_PER_X,
 _OBJECTIVE_NA_MOST, _CONTRAST_LEAST) = (v[0] for v in RULES.values())
_CONSISTENT = 0.02           # relative difference still accepted between two ways of saying the same thing


def _err(text):
    return ValueError("lens_design_start: " + text)


def _num(value, name, lo=None, hi=None, hint=""):
    """A positive finite real number inside [lo, hi], or a ValueError that names it."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise _err("%s must be a positive number, got %r" % (name, value))
    v = float(value)
    if not math.isfinite(v) or v <= 0.0:
        raise _err("%s must be positive and finite, got %r" % (name, value))
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise _err("%s = %g is outside %g .. %g%s" % (name, v, lo, hi, hint))
    return v


def _pair(value, name, whole=False, one_ok=False, **kw):
    """(width, height) as floats; with *one_ok* a single number is (width, None)."""
    if isinstance(value, np.ndarray):
        value = value.tolist()
    if one_ok and not isinstance(value, (list, tuple)):
        return _num(value, name, **kw), None
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise _err("%s must be two numbers (width, height)%s, got %r"
                   % (name, " or one number (the width)" if one_ok else "", value))
    w, h = (_num(v, "%s[%d]" % (name, i), **kw) for i, v in enumerate(value))
    if whole and (w != int(w) or h != int(h)):
        raise _err("%s must be whole numbers of pixels, got %r" % (name, value))
    return w, h


def _differs(a, b, tol=_CONSISTENT):
    return abs(a - b) > tol * max(abs(a), abs(b))


def _g(x):
    """A number for a sentence: four significant digits, no exponent for ordinary sizes."""
    x = float(x)
    if x == 0.0 or not math.isfinite(x):
        return "%g" % x
    return "%.0f" % x if 1e4 <= abs(x) < 1e9 else "%.4g" % x


# ---- step 1: the requirements -------------------------------------------------------------------------------------
def _format_diagonal(text):
    import optscene
    if not isinstance(text, str):
        raise _err("sensor_format must be text such as '2/3', got %r" % (text,))
    key = re.sub(r'\s*(inches|inch|in|type|"|\'\'|″|”)\.?$', "", text.strip().lower().replace("-inch", " inch")).strip()
    table = {k.lower().rstrip('"'): v for k, v in optscene._FORMATS.items()}
    if key not in table:
        raise _err("sensor_format %r is not in the table (%s); give sensor_mm=(width, height), or sensor_px with "
                   "pixel_um, from the data sheet of the camera" % (text, ", ".join(sorted(table))))
    return table[key]


def _sensor(sensor_mm, sensor_px, pixel_um, sensor_format, assumptions):
    """-> (width mm, height mm, (px, px) or None, pitch um or None)."""
    size = None if sensor_mm is None else _pair(sensor_mm, "sensor_mm", lo=0.1, hi=500.0, hint=" mm; is it in mm?")
    px = None if sensor_px is None else _pair(sensor_px, "sensor_px", whole=True)
    pitch = None if pixel_um is None else _num(pixel_um, "pixel_um", 0.3, 200.0, " micrometres; is it in micrometres?")
    diag = None if sensor_format is None else _format_diagonal(sensor_format)
    if size is None and px and pitch:
        size = (px[0] * pitch * 1e-3, px[1] * pitch * 1e-3)
    if size is None and diag is not None:
        ratio = px if px else (4.0, 3.0)
        k = diag / math.hypot(*ratio)
        size = (ratio[0] * k, ratio[1] * k)
        assumptions.append("The sensor size comes from the format name (diagonal %s mm%s). The name is a class, not a "
                           "measurement: the data sheet of the camera can differ by some percent."
                           % (_g(diag), "" if px else ", 4:3 assumed"))
    if size is None:
        have = [n for n, v in (("sensor_px", px), ("pixel_um", pitch)) if v]
        raise _err("the sensor size is missing%s. Give sensor_mm=(width, height), or sensor_px=(columns, rows) with "
                   "pixel_um, or sensor_format such as '2/3'" % (" (%s alone does not fix it)" % have[0] if have else ""))
    if px and pitch and (_differs(size[0], px[0] * pitch * 1e-3) or _differs(size[1], px[1] * pitch * 1e-3)):
        raise _err("sensor_mm %s x %s contradicts sensor_px with pixel_um, which give %s x %s mm; drop one of them"
                   % (_g(size[0]), _g(size[1]), _g(px[0] * pitch * 1e-3), _g(px[1] * pitch * 1e-3)))
    if diag is not None and _differs(math.hypot(*size), diag, 0.12):
        raise _err("sensor_format says a diagonal of about %s mm, but the other values give %s mm; drop sensor_format "
                   "(it is only a class name)" % (_g(diag), _g(math.hypot(*size))))
    if px and pitch is None:
        a, b = size[0] / px[0] * 1e3, size[1] / px[1] * 1e3
        if _differs(a, b, 0.03):
            raise _err("sensor_mm and sensor_px contradict each other: the pixels would be %s x %s micrometres; check "
                       "that both are (width, height)" % (_g(a), _g(b)))
        pitch = _num(0.5 * (a + b), "the pixel pitch from sensor size / sensor_px", 0.3, 200.0, " micrometres")
    if px is None and pitch:
        px = (float(round(size[0] / pitch * 1e3)), float(round(size[1] / pitch * 1e3)))
    return size[0], size[1], px, pitch


def _band(wavelength_nm, assumptions):
    hint = " nm; give nanometres, 0.55 micrometres is 550"
    if wavelength_nm is None:
        assumptions.append("Visible light, calculated at 550 nm. Give wavelength_nm for another light.")
        return 550.0, 550.0
    if isinstance(wavelength_nm, (list, tuple, np.ndarray)):
        lo, hi = _pair(wavelength_nm, "wavelength_nm", lo=150.0, hi=15000.0, hint=hint)
        if lo > hi:
            raise _err("wavelength_nm must be (shortest, longest), got %s before %s" % (_g(lo), _g(hi)))
        return lo, hi
    v = _num(wavelength_nm, "wavelength_nm", 150.0, 15000.0, hint)
    return v, v


def _allowance(f, reference):
    return max(f, _DISTANCE_ALLOWANCE) if reference == "lens_front" else 0.0


def _solve(sw, sh, pitch, field, mag, wd, f, detail, ppd, reference):
    """Two of (magnification or field, distance, focal length) give the third. -> (m, wd, f, how)."""
    m_field = None
    if field is not None:
        m_field = sw / field[0] if field[1] is None else min(sw / field[0], sh / field[1])
    if mag is not None and m_field is not None and mag > m_field * (1.0 + _CONSISTENT):
        raise _err("magnification %s and field_mm contradict each other: at this magnification the sensor sees %s x %s "
                   "mm. Drop magnification, or give a field of that size" % (_g(mag), _g(sw / mag), _g(sh / mag)))
    m, how = (mag, "given") if mag is not None else (m_field, "sensor size / field")
    if wd is not None and f is not None:
        if wd <= f:
            raise _err("working_distance_mm %s and focal_mm %s contradict each other: a lens forms no real image of a "
                       "part at or inside its focal length. Give a longer distance or a shorter focal length"
                       % (_g(wd), _g(f)))
        seen = f / (wd - f)
        if m is not None:
            far = wd + _allowance(f, reference)
            least = f / (far - f)
            if least > m * (1.0 + _CONSISTENT):
                raise _err("focal_mm %s and working_distance_mm %s contradict %s: that lens sees %s x %s mm there, not "
                           "enough. For this field give focal_mm=%s or working_distance_mm=%s, and drop the other"
                           % (_g(f), _g(wd), "magnification" if mag is not None else "field_mm", _g(sw / seen),
                              _g(sh / seen), _g(wd * m / (1.0 + m)), _g(f * (1.0 + 1.0 / m))))
            if mag is not None and _differs(seen, m) and not least <= m <= seen:
                raise _err("focal_mm %s and working_distance_mm %s give the magnification %s, which contradicts "
                           "magnification %s. Drop one of the three" % (_g(f), _g(wd), _g(seen), _g(mag)))
            if mag is not None or m <= seen:             # inside the uncertainty of the distance: the distance gives way
                return m, f * (1.0 + 1.0 / m), f, how
        return seen, wd, f, "focal length and distance"
    if m is None and detail is not None and pitch is not None:
        m, how = ppd * pitch * 1e-3 / detail, "smallest detail and pixel pitch"
    missing = []
    if m is None:
        missing.append("field_mm (the width that must be visible; or magnification, or detail_mm together with the "
                       "pixel size)")
    if wd is None and f is None:
        missing.append("working_distance_mm (or focal_mm, if the lens is already there)")
    if m is None and (wd is None) == (f is None):
        raise _err("missing: " + " and ".join(missing))
    if missing:
        raise _err("missing: " + " and ".join(missing))
    if f is None:
        return m, wd, wd * m / (1.0 + m), how
    return m, f * (1.0 + 1.0 / m), f, how


# ---- step 2: numbers -----------------------------------------------------------------------------------------------
def _limits(pitch, n, m, lam_um):
    return visiondesign._diffraction_limits(pitch, n, m, lam_um)


def _depth(f, wd, n, coc_um, lam_um):
    """Geometric depth (mm) on the object, or None when it reaches to infinity."""
    d = visiondesign._depth_of_field(f, wd, n, coc_um, lam_um)
    return (None, d["near_mm"], None) if d["far_is_infinite"] else (d["geometric_mm"], d["near_mm"], d["far_mm"])


def _n_for_depth(f, wd, depth, coc_um, lam_um):
    """Smallest f-number whose geometric depth reaches *depth* (bisection on the shared formula)."""
    def enough(n):
        d = _depth(f, wd, n, coc_um, lam_um)[0]
        return d is None or d >= depth
    lo, hi = 1e-3, 1e4
    if enough(lo):
        return lo
    if not enough(hi):
        return None
    for _ in range(80):
        mid = math.sqrt(lo * hi)
        lo, hi = (lo, mid) if enough(mid) else (mid, hi)
    return hi


def _contrast(freq_cpmm, n_working, lam_um):
    """Diffraction-limited contrast at one image frequency; 0 beyond the cutoff."""
    curve = optics.mtf_diffraction(f_number=n_working, wavelength_um=lam_um, samples=2049)
    return float(np.interp(freq_cpmm, curve[:, 0], curve[:, 1], right=0.0))


def _edge_contrast(freq_cpmm, n_working, lam_um, depth_mm, m):
    """Contrast of a perfect lens at the near / far end of *depth_mm*: the defocused circular pupil, exact integral.

    With x the frequency over the cutoff and W the defocus in waves the OTF is the integral of cos(8 pi W x u) over
    the overlap of two unit circles 2x apart, divided by pi. Negative values (reversed contrast) count as 0.
    """
    x = freq_cpmm * 1e-3 * lam_um * n_working
    if x >= 1.0:
        return 0.0
    w = optics.defocus_from_shift(0.5 * depth_mm * m * m * 1e3, lam_um, n_working)
    w = float(w["defocus_waves"] if isinstance(w, dict) else w)
    steps = 2001 + 40 * int(min(abs(w), 500.0))
    t = (np.arange(steps) + 0.5) / steps * 0.5 * np.pi               # u = (1-x) sin t removes the root at the ends
    u = (1.0 - x) * np.sin(t)
    g = 4.0 * np.sqrt(np.clip(1.0 - (u + x) ** 2, 0.0, None)) * np.cos(8.0 * np.pi * w * x * u) * (1.0 - x) * np.cos(t)
    return max(0.0, float(g.sum() * 0.5 / steps))


def _visible_from():
    """Largest frequency over cutoff at which a perfect focused lens still has the contrast _CONTRAST_LEAST (0.806)."""
    lo, hi = 0.0, 1.0
    for _ in range(60):
        x = 0.5 * (lo + hi)
        c = 2.0 / math.pi * (math.acos(x) - x * math.sqrt(1.0 - x * x))
        lo, hi = (x, hi) if c > _CONTRAST_LEAST else (lo, x)
    return lo


def _one_class(special, m, f, diag):
    """The special needs that are left when needs served by one and the same class of lenses count once."""
    left = list(dict.fromkeys(special))
    if "telecentric" in left:                                        # always ordered by magnification
        if "wavelength" in left:                                     # telecentric lenses made for ultraviolet or infrared
            return [k for k in left if k not in ("magnification", "telecentric")]
        gone = {"magnification"} | ({"large sensor"} if diag <= _TELECENTRIC_SENSOR_MOST * 1.03 else set())
    elif "large sensor" in left:                                     # line-scan and large-format lenses
        gone = ({"magnification"} if m <= _LINE_MACRO_MOST else set()) | (
            {"focal length"} if 110.0 < f <= _LARGE_FOCAL_MOST else set())
    elif "wavelength" in left:                                       # close-up lenses made for ultraviolet or infrared
        gone = {"magnification"}
    else:
        gone = set()
    return [k for k in left if k not in gone]


def _reason(check, status, value, limit, unit, text, source=None, rule=None):
    """One entry of "reasons"; *rule* names the entry of RULES that decided it, which the text then says."""
    if rule:
        text += " (The limit of %s %s is a rule of this function: %s.)" % (_g(RULES[rule][0]), RULES[rule][1], RULES[rule][2])
    return {"check": check, "status": status, "value": value, "limit": limit, "unit": unit, "text": text,
            "source": SOURCES[source] if source else None}


# ---- step 3: ordinary lenses ---------------------------------------------------------------------------------------
def _stock_rows(sw, sh, pitch, m, wd, f, detail, ppd):
    """The usual focal lengths around *f*: at the asked distance, and at the distance that gives the asked field."""
    below = [x for x in STOCK_FOCAL_MM if x <= f * (1.0 + 1e-9)][-2:]
    above = [x for x in STOCK_FOCAL_MM if x > f * (1.0 + 1e-9)][:2]
    rows = []
    for x in below + above:
        row = {"focal_mm": x, "at_this_distance": None, "for_this_field": None}
        moved = x * (1.0 + 1.0 / m)
        row["for_this_field"] = {"working_distance_mm": moved, "change_mm": moved - wd}
        if wd > x:
            mx = abs(optics.thin_lens(focal_mm=x, object_mm=wd)["magnification"])
            pd = None if (detail is None or pitch is None) else detail * mx / (pitch * 1e-3)
            row["at_this_distance"] = {
                "magnification": mx, "field_mm": [sw / mx, sh / mx],
                "um_per_pixel": None if pitch is None else pitch / mx, "pixels_per_detail": pd,
                "whole_field_visible": bool(mx <= m * (1.0 + _CONSISTENT)),
                "detail_sampled": None if pd is None else bool(pd >= ppd * (1.0 - 1e-9))}
        rows.append(row)
    return rows


def _pick(rows, f, wd, need_field, m=None, max_len=None):
    """The longest usual focal length that works at the asked distance, else the nearest one at another distance.

    Without a wanted field only the detail counts: then the shortest one that shows it.
    """
    if not need_field:
        good = [r for r in rows if r["at_this_distance"] and r["at_this_distance"]["detail_sampled"]]
        if good:
            return good[0], False
    good = [r for r in rows if r["at_this_distance"] and r["at_this_distance"]["whole_field_visible"]
            and r["at_this_distance"]["detail_sampled"] is not False]
    if good:
        return good[-1], False
    fits = [r for r in rows if max_len is None or r["focal_mm"] * (2.0 + m + 1.0 / m) <= max_len * (1.0 + _CONSISTENT)]
    return min(fits or rows, key=lambda r: abs(math.log(r["focal_mm"] / f))), True


def lens_design_start(sensor_mm: tuple[float, float] | None = None, sensor_px: tuple[int, int] | None = None,
                      pixel_um: float | None = None, sensor_format: str | None = None,
                      field_mm: float | tuple[float, float] | None = None, magnification: float | None = None,
                      working_distance_mm: float | None = None, focal_mm: float | None = None,
                      detail_mm: float | None = None, pixels_per_detail: float | None = None,
                      wavelength_nm: float | tuple[float, float] | None = None, f_number: float | None = None,
                      depth_mm: float | None = None, max_length_mm: float | None = None, mount: str | None = None,
                      telecentric: bool = False, distance_from: str = "lens_front") -> dict:
    """カメラのレンズを選ぶとき・光学設計を始めるときの入口: センサ・視野・作動距離・見たい細部から焦点距離と F 値を出し、設計が要るか市販で足りるかを返す(``table``)。

    Start here when a camera and a part are given but no lens. The function checks the requirements, works out the
    paraxial numbers and says whether an ordinary machine-vision lens is enough. It does not design a lens.

    What to give (every length in the unit of its name):

    - the sensor: *sensor_mm* (width, height), or *sensor_px* (columns, rows) with *pixel_um*, or *sensor_format*
      such as ``"2/3"`` (a class name, so only approximate; best together with *sensor_px*);
    - two of these three: the field (*field_mm*, the width or (width, height) that must be visible at the object; or
      *magnification*, image / object), *working_distance_mm*, *focal_mm*. Without a field, *detail_mm* and the pixel
      size give the magnification;
    - if known: *detail_mm* (smallest detail to be seen) and *pixels_per_detail* (default 2, the least that sampling
      allows), *wavelength_nm* (one value or (shortest, longest)), *f_number* or *depth_mm* (the depth that must be
      sharp at once), *max_length_mm* (object to sensor), *mount* (``"C" "CS" "S" "F" "M42" "M58" "M72"``),
      *telecentric* (``True`` when the size of the image must not depend on the distance).

    *distance_from* says where the working distance starts: ``"lens_front"`` (what one measures) or
    ``"principal_plane"`` (what the thin-lens formula needs). Where the principal plane lies is known only for a
    particular lens. For ``"lens_front"`` the numbers treat the two as equal, and ``paraxial["focal_range_mm"]`` shows
    what follows if the plane lies up to 30 mm, or one focal length, behind the front.

    Returns ``{"verdict", "design_needed", "summary", "reasons", "requirements", "paraxial", "stock", "assumptions",
    "cannot_tell", "next_steps", "sources"}``. ``verdict`` is one of

    - ``stock_lens`` - an ordinary lens does it at the asked distance;
    - ``stock_lens_other_distance`` - an ordinary lens does it when the camera moves by the stated amount;
    - ``special_stock_lens`` - a class made for the purpose (macro, telecentric, infrared, large sensor);
    - ``custom_design_likely`` - outside the usual ranges, or two special needs at once;
    - ``change_requirements`` - no lens can do it, designed or bought: the camera or a requirement has to change;
    - ``cannot_tell`` - a deciding fact lies outside what this function knows.

    ``design_needed`` is ``True``, ``False`` or ``None`` (cannot tell). ``reasons`` starts with what decides; each entry has ``check``,
    ``status`` (``ok``, ``attention``, ``special``, ``outside``, ``impossible``, ``unknown``), ``value``, ``limit``,
    ``unit``, ``text`` and ``source``. ``stock["focal_lengths"]`` lists the usual focal lengths around the computed one
    with the field at the asked distance and the distance for the asked field. ``next_steps`` names ops with arguments
    that can be used as they are. Quantities that do not exist are ``None``, never infinite.

    **Raises** ``ValueError``: missing essentials, two values that contradict each other (both are named), numbers that
    are not positive and finite, and numbers outside the range of their unit.

    Limits: thin lens, pupil magnification 1, no aberrations and no distortion. Whether a particular lens is sharp
    enough, how close it focuses and how long it is are in its data sheet, not here.

    Example::

        r = lens_design_start(sensor_format="2/3", sensor_px=(2448, 2048), field_mm=100.0,
                              working_distance_mm=300.0, detail_mm=0.1)
        r["verdict"], r["paraxial"]["focal_mm"], r["stock"]["recommended"]
    """
    assumptions, reasons, unknown = [], [], []
    # --- 1. requirements
    if not isinstance(telecentric, (bool, np.bool_)):
        raise _err("telecentric must be True or False, got %r" % (telecentric,))
    if not isinstance(distance_from, str) or distance_from not in DISTANCE_FROM:
        raise _err("distance_from must be 'lens_front' or 'principal_plane', got %r" % (distance_from,))
    if mount is not None:
        key = mount.strip().upper().replace("-MOUNT", "").replace("MOUNT", "").strip() if isinstance(mount, str) else None
        key = "S" if key == "M12" else key
        if key not in MOUNTS:
            raise _err("mount must be one of %s, got %r" % (", ".join(MOUNTS), mount))
        mount = key
    sw, sh, px, pitch = _sensor(sensor_mm, sensor_px, pixel_um, sensor_format, assumptions)
    field = None if field_mm is None else _pair(field_mm, "field_mm", one_ok=True)
    mag = None if magnification is None else _num(magnification, "magnification")
    wd = None if working_distance_mm is None else _num(working_distance_mm, "working_distance_mm")
    f = None if focal_mm is None else _num(focal_mm, "focal_mm")
    detail = None if detail_mm is None else _num(detail_mm, "detail_mm")
    if pixels_per_detail is not None:
        ppd = _num(pixels_per_detail, "pixels_per_detail")
        if ppd < 2.0:
            raise _err("pixels_per_detail must be at least 2 (sampling limit), got %s" % _g(ppd))
    else:
        ppd = 2.0
    lo_nm, hi_nm = _band(wavelength_nm, assumptions)
    lam = 0.5 * (lo_nm + hi_nm)
    lam_um = lam * 1e-3
    fno = None if f_number is None else _num(f_number, "f_number", 0.5, 128.0)
    depth = None if depth_mm is None else _num(depth_mm, "depth_mm")
    max_len = None if max_length_mm is None else _num(max_length_mm, "max_length_mm")
    if field and detail and detail > max(v for v in field if v):
        raise _err("detail_mm %s is larger than field_mm; is one of them in another unit?" % _g(detail))
    wd_asked = wd
    m, wd, f, how = _solve(sw, sh, pitch, field, mag, wd, f, detail, ppd, distance_from)
    if depth is not None and depth >= 2.0 * wd:
        raise _err("depth_mm %s contradicts working_distance_mm %s: the depth would reach into the lens. Give a smaller "
                   "depth or a longer distance" % (_g(depth), _g(wd)))
    if max_len is not None and max_len <= wd:
        raise _err("max_length_mm %s (object to sensor) contradicts the working distance %s mm: the lens and the camera "
                   "need room behind it. Give a longer max_length_mm or a shorter working_distance_mm"
                   % (_g(max_len), _g(wd)))

    # --- 2. paraxial
    conj = optics.thin_lens(focal_mm=f, object_mm=wd)
    image = float(conj["image_mm"])
    diag = math.hypot(sw, sh)
    fov = (sw / m, sh / m)

    def angle(x):
        return 2.0 * math.degrees(math.atan2(0.5 * x, image))

    allow = _allowance(f, distance_from)
    f_range = [f, (wd + allow) * m / (1.0 + m)] if focal_mm is None else [f, f]
    # blur allowed on the sensor: one pixel (as system_feasibility / optical_budget); without pixels the detail / ppd
    coc = pitch if pitch is not None else (None if detail is None else detail * m / ppd * 1e3)
    if coc is None:
        unknown.append("Depth of field and the f-number: they need the pixel size (pixel_um) or detail_mm.")
    compromise = False
    n_depth = None if (depth is None or coc is None) else _n_for_depth(f, wd, depth, coc, lam_um)
    n_diff = None if coc is None else 2.0 * coc / (2.44 * lam_um * (1.0 + m))       # Airy diameter = two pixels
    if fno is not None:
        n, n_from = fno, "given"
        if n_depth is not None and depth is not None:
            loose = 2.0 * max(coc, 0.0 if detail is None else detail * m * 1e3)
            need = _n_for_depth(f, wd, depth, loose, lam_um)
            if need is None or need > fno * (1.0 + _CONSISTENT):
                got = _depth(f, wd, fno, coc, lam_um)[0]
                raise _err("f_number %s and depth_mm %s contradict each other: this lens is sharp over about %s mm. Give "
                           "only one of them; the depth needs about f/%s"
                           % (_g(fno), _g(depth), _g(got), "?" if n_depth is None else _g(n_depth)))
    elif depth is not None and coc is not None:
        # stop where the blur at the ends of the depth equals the Airy disc: closing further only makes it worse
        n_even = math.sqrt(depth * 1e3 * m * m / (4.88 * lam_um)) / (1.0 + m)
        reach = n_depth is not None and n_depth <= F_STOPS[-1] * (1.0 + 1e-6)
        if reach and (detail is None or n_depth <= max(n_diff, n_even)):
            n = next((s for s in F_STOPS if s >= n_depth * (1.0 - 1e-6)), n_depth)
            n_from = "smallest usual stop that reaches depth_mm"
        else:
            compromise = True
            if detail is None:
                n = F_STOPS[-1]
            else:
                n = max(F_STOPS, key=lambda s: _edge_contrast(0.5 / (detail * m), s * (1.0 + m), lam_um, depth, m))
            n_from = ("smallest usual stop, still short of depth_mm" if detail is None
                      else "best compromise between depth and diffraction")
    elif n_diff is not None:
        n = ([s for s in F_STOPS if s <= n_diff * (1.0 + 1e-6)] or [F_STOPS[0]])[-1]
        n_from = "largest usual stop that keeps the diffraction spot within two pixels"
        assumptions.append("Neither f_number nor depth_mm was given, so f/%s is the %s." % (_g(n), n_from))
    else:
        n, n_from = None, None
    par = {"magnification": m, "magnification_from": how, "focal_mm": f, "focal_range_mm": f_range,
           "working_distance_mm": wd, "image_distance_mm": image, "object_to_sensor_mm": wd + image,
           "focus_shift_mm": m * f, "field_mm": [fov[0], fov[1]], "sensor_mm": [sw, sh],
           "angle_horizontal_deg": angle(sw), "angle_vertical_deg": angle(sh), "angle_diagonal_deg": angle(diag),
           "image_circle_mm": diag, "um_per_pixel": None if pitch is None else pitch / m,
           "f_number": n, "f_number_from": n_from, "working_f_number": None, "airy_diameter_um": None,
           "airy_over_pixel": None, "resolution_object_mm": None, "limited_by": None, "depth_of_field_mm": None,
           "depth_near_mm": None, "depth_far_mm": None, "blur_allowed_um": coc,
           "corner_light": float(optics.relative_illumination(half_angle_deg=0.5 * angle(diag))[-1, 1])}
    if n is not None:
        lim = _limits(coc if pitch is None else pitch, n, m, lam_um)
        d, near, far = _depth(f, wd, n, coc, lam_um)
        par.update(working_f_number=lim["working_f_number"], airy_diameter_um=lim["airy_diameter_um"],
                   depth_of_field_mm=d, depth_near_mm=near, depth_far_mm=far)
        if pitch is not None:
            par.update(airy_over_pixel=lim["airy_over_pixel"], limited_by=lim["limited_by"],
                       resolution_object_mm=lim["resolution_object_um"] * 1e-3)
    if distance_from == "lens_front":
        assumptions.append("The working distance is measured from the front of the lens, the formula counts from the "
                           "principal plane. They are treated as equal; if the plane lies up to %s mm behind the front, "
                           "the focal length is %s to %s mm."
                           % (_g(allow), _g((wd * m / (1 + m))), _g((wd + allow) * m / (1 + m))))

    # --- 3. reasons
    special, custom, impossible = [], [], []
    as_given = False                 # the values exclude each other, but a lens for the task may well exist
    if field and field[1] is not None:
        turned = min(sh / field[0], sw / field[1])
        if turned > m * 1.05 and mag is None:
            reasons.append(_reason("orientation", "attention", turned, m, "x",
                                   "Turned by 90 degrees the camera could use a magnification of %s instead of %s for the "
                                   "same field, so more pixels on the part." % (_g(turned), _g(m))))
    # sampling
    if detail is None:
        unknown.append("Whether the smallest detail is seen: give detail_mm.")
    elif pitch is None:
        need = [math.ceil(v / detail * ppd - 1e-9) for v in fov]
        reasons.append(_reason("pixels_per_detail", "unknown", None, ppd, "pixels",
                               "The pixel size is not given. For %s pixels on %s mm the camera needs at least %d x %d pixels."
                               % (_g(ppd), _g(detail), need[0], need[1]), "two pixels"))
        unknown.append("Whether the camera has enough pixels: give sensor_px or pixel_um.")
    else:
        have = detail * m / (pitch * 1e-3)
        need = [math.ceil(v / detail * ppd - 1e-9) for v in fov]
        if have < ppd * (1.0 - 1e-6):
            impossible.append("pixels")
            text = ("The detail of %s mm covers %s pixels, at least %s are needed. No lens changes that for this field: use "
                    "a camera with at least %d x %d pixels, or a field of at most %s x %s mm."
                    % (_g(detail), _g(have), _g(ppd), need[0], need[1], _g(px[0] * detail / ppd), _g(px[1] * detail / ppd)))
            status = "impossible"
            turned = 0.0 if not field or field[1] is None or mag is not None else min(sh / field[0], sw / field[1])
            if field is None and mag is None:                        # focal length and distance were given, no field
                as_given = True
                text = ("With this focal length and distance the detail of %s mm covers %s pixels, at least %s are needed. A "
                        "focal length of about %s mm shows it, but then only %s x %s mm are visible; to see %s x %s mm "
                        "the camera needs at least %d x %d pixels."
                        % (_g(detail), _g(have), _g(ppd), _g(wd * (ppd / have * m) / (1.0 + ppd / have * m)),
                           _g(px[0] * detail / ppd), _g(px[1] * detail / ppd), _g(fov[0]), _g(fov[1]), need[0], need[1]))
            elif turned * detail / (pitch * 1e-3) >= ppd:
                as_given = True
                text = ("The detail of %s mm covers %s pixels, at least %s are needed. Turn the camera by 90 degrees: then it "
                        "covers %s pixels and the whole field is still visible. Call again with the sensor values swapped."
                        % (_g(detail), _g(have), _g(ppd), _g(turned * detail / (pitch * 1e-3))))
        elif pixels_per_detail is None and have < 3.0:
            status, text = "attention", ("The detail of %s mm covers %s pixels. Two are the least that sampling allows; "
                                         "there is little margin for blur or low contrast." % (_g(detail), _g(have)))
        else:
            status, text = "ok", "The detail of %s mm covers %s pixels (at least %s needed)." % (_g(detail), _g(have), _g(ppd))
        reasons.append(_reason("pixels_per_detail", status, have, ppd, "pixels", text, "two pixels"))
    # f-number, diffraction, depth
    if n is not None:
        spot = lim["airy_diameter_um"]
        if compromise:
            as_given = True
            # magnification whose depth 2 N c (1 + m) / m^2 at the smallest usual stop is the depth asked for
            k = 2.0 * F_STOPS[-1] * coc * 1e-3
            way = (" Taking several pictures at different focus and combining them works, too; so does a smaller magnification "
                   "(%s). Stopping down beyond f/22 costs light and sharpness by diffraction, and a telecentric lens does not "
                   "add depth." % ("a wider field on the same sensor" if detail is not None else
                                   "about %sx" % ("%.2g" % (0.93 * (k + math.sqrt(k * k + 4.0 * depth * k)) / (2.0 * depth)))))
        if detail is None and compromise:
            impossible.append("depth")
            reasons.append(_reason(
                "depth_of_field", "impossible", par["depth_of_field_mm"], depth, "mm",
                "%s mm of depth are asked, but even at f/%s, the smallest usual stop, only about %s mm are sharp to one pixel "
                "(%s um). If a coarser detail is enough, give detail_mm and ask again; otherwise accept less depth."
                % (_g(depth), _g(n), _g(par["depth_of_field_mm"]), _g(coc)) + way))
        if detail is not None and compromise:
            best = max(_edge_contrast(0.5 / (detail * m), k * (1.0 + m), lam_um, depth, m) for k in F_STOPS)
            if best < _CONTRAST_LEAST:
                impossible.append("depth")
                deep = depth
                while deep > 1e-6 * depth and max(_edge_contrast(0.5 / (detail * m), k * (1.0 + m), lam_um, deep, m)
                                                  for k in F_STOPS) < 2.0 * _CONTRAST_LEAST:
                    deep *= 0.9
                reasons.append(_reason(
                    "depth_against_detail", "impossible", best, _CONTRAST_LEAST, "contrast",
                    "Over a depth of %s mm even a perfect lens at the best usual f-number shows a detail of %s mm with a contrast of "
                    "only %.2f at the top and the bottom: opening blurs by defocus, closing by diffraction. Accept a depth of "
                    "about %s mm or a larger detail."
                    % (_g(depth), _g(detail), best, "%.2g" % deep) + way, rule="contrast_least"))
            else:
                at_n = _edge_contrast(0.5 / (detail * m), lim["working_f_number"], lam_um, depth, m)
                reasons.append(_reason(
                    "depth_against_detail", "attention", at_n, None, "contrast",
                    "The depth and the detail pull the f-number in opposite directions; f/%s is the best usual stop. A perfect "
                    "lens shows the detail there with a contrast of %.2f at the top and the bottom of the depth."
                    % (_g(n), at_n)))
        elif detail is not None:
            spot_obj = spot / m * 1e-3
            na = 0.61 * lam_um / (detail * 1e3)              # object-side aperture that separates two points
            open_n = m / (2.0 * na * (1.0 + m))
            # the least aperture that shows lines of this width at all (line pair = two details)
            na_least = lam_um / (4.0 * detail * 1e3 * _visible_from())
            open_least = m / (2.0 * na_least * (1.0 + m))
            blind = n > open_least * (1.0 + 1e-6)
            if na_least >= 1.0:
                impossible.append("detail")
                reasons.append(_reason("diffraction", "impossible", na_least, 1.0, "NA",
                                       "A detail of %s mm is smaller than light of %s nm can show in air. Use a shorter "
                                       "wavelength or accept a larger detail." % (_g(detail), _g(lam))))
            elif na_least > (min(_OBJECTIVE_NA_MOST, _OBJECTIVE_NA_PER_X * m) if m > _MACRO_TO else 0.5 * m / ((1.0 + m) * F_STOPS[0])):
                custom.append("aperture")
                assumptions.append("Largest usual numerical aperture at the object: that of an f/1.4 lens up to 2x, 0.05 times "
                                   "the magnification (at most 0.95) for objectives. A choice of this function.")
                reasons.append(_reason("diffraction", "outside", na_least, None, "NA",
                                       "A detail of %s mm needs a numerical aperture of at least %s at the object, more than "
                                       "lenses for %sx usually have. A larger magnification, a shorter wavelength or a larger "
                                       "detail helps." % (_g(detail), "%.2g" % na_least, _g(m)),
                                       rule="objective_na_per_x" if m > _MACRO_TO else None))
            elif blind and fno is not None:
                impossible.append("f_number")
                as_given = True
                reasons.append(_reason("diffraction", "impossible", n, open_least, "",
                                       "At f/%s even a perfect lens blurs a detail of %s mm away by diffraction. Open the lens to "
                                       "about f/%s or wider, or accept a larger detail."
                                       % (_g(n), _g(detail), "%.2g" % min(open_least, open_n))))
            elif 0.5 * spot_obj > detail:
                reasons.append(_reason("diffraction", "attention", spot_obj, detail, "mm",
                                       "At f/%s the diffraction spot is %s mm wide at the object, too large for a detail of %s "
                                       "mm. It needs about f/%s or wider (numerical aperture %s at the object)."
                                       % (_g(n), _g(spot_obj), _g(detail), "%.2g" % open_n, "%.2g" % na)))
            elif spot_obj > detail:
                reasons.append(_reason("diffraction", "attention", spot_obj, detail, "mm",
                                       "At f/%s the diffraction spot (%s mm at the object) is wider than the detail; it is seen "
                                       "with low contrast. Open the lens if the depth allows it." % (_g(n), _g(spot_obj))))
        if pitch is not None:
            over = spot > 2.0 * pitch * (1.0 + 1e-6)
            reasons.append(_reason(
                "diffraction_against_pixel", "attention" if over else "ok", spot, 2.0 * pitch, "um",
                "The diffraction spot is %s um wide at f/%s (working f/%s), the pixel %s um: %s."
                % (_g(spot), _g(n), _g(lim["working_f_number"]), _g(pitch),
                   "diffraction, not the pixel, limits the picture; more pixels would not help" if over
                   else "the pixel limits the picture")))
        if depth is None:
            reasons.append(_reason("depth_of_field", "ok", par["depth_of_field_mm"], None, "mm",
                                   "Sharp over %s at f/%s (blur up to %s um on the sensor). Give depth_mm if the part is "
                                   "deeper or its height varies."
                                   % ("everything beyond %s mm" % _g(par["depth_near_mm"]) if par["depth_of_field_mm"] is None
                                      else "about %s mm" % _g(par["depth_of_field_mm"]), _g(n), _g(coc))))
        elif not (compromise and detail is None):
            got = par["depth_of_field_mm"]
            short = got is not None and got < depth * (1.0 - 1e-3)
            reasons.append(_reason("depth_of_field", "attention" if short else "ok", got, depth, "mm",
                                   "%s mm of depth are asked, f/%s gives %s with a blur up to %s um on the sensor."
                                   % (_g(depth), _g(n), "more than enough" if got is None else "about %s mm" % _g(got), _g(coc))))
        if n < F_STOPS[0] * (1.0 - 1e-6):
            (custom if n < _FAST_MOST else special).append("aperture")
            reasons.append(_reason("f_number", "outside" if n < _FAST_MOST else "special", n, F_STOPS[0], "", "f/%s is wider than ordinary lenses open "
                                   "(about f/1.4)." % _g(n), "fixed focal", "fast_most" if n < _FAST_MOST else None))
        elif n > 16.0 * (1.0 + 1e-6):
            reasons.append(_reason("f_number", "attention", n, 16.0, "", "f/%s: many ordinary lenses close only to f/16, and "
                                   "little light is left." % _g(n), "fixed focal"))
    no_blur = depth is not None and coc is None
    if no_blur:
        reasons.append(_reason("depth_of_field", "unknown", None, depth, "mm",
                               "%s mm of depth are asked. Whether a lens reaches that depends on the smallest detail: give "
                               "detail_mm, and the pixel size (pixel_um or sensor_px) if it is known." % _g(depth)))
    # perspective
    if depth is not None and not telecentric:
        shift = 0.5 * fov[0] * depth / wd
        limit = detail
        reasons.append(_reason("perspective", "ok" if limit is not None and shift <= limit else "attention", shift, limit, "mm",
                               "Between the nearest and the farthest %s mm the edge of the picture moves by %s mm at the object. "
                               "This does not matter for finding things; for measuring sizes give telecentric=True."
                               % (_g(depth), _g(shift))))
    # wavelength
    if hi_nm > 1700.0:
        special.append("wavelength")
        unknown.append("Lenses beyond 1700 nm: this function has no data for them (other materials, other sensors).")
        reasons.append(_reason("wavelength", "unknown", hi_nm, 1700.0, "nm",
                               "Light beyond 1700 nm needs other lens materials and sensors; not covered here.", "bands"))
    elif hi_nm > 1000.0:
        special.append("wavelength")
        reasons.append(_reason("wavelength", "special", hi_nm, 1000.0, "nm",
                               "Silicon sensors end near 1000 nm, so this needs a short-wave infrared camera and a lens made "
                               "or at least coated for that band.", "bands"))
    elif lo_nm < 400.0:
        special.append("wavelength")
        reasons.append(_reason("wavelength", "special", lo_nm, 400.0, "nm",
                               "Ordinary glass and coatings lose ultraviolet light; use a lens made for %s nm and check the "
                               "sensor, too." % _g(lo_nm)))
    elif hi_nm > 700.0:
        reasons.append(_reason("wavelength", "attention", hi_nm, 700.0, "nm",
                               "Near infrared: ask for a lens corrected and coated for the visible and the near infrared; "
                               "others focus elsewhere at %s nm. Focus with the light that will be used." % _g(hi_nm)))
    if "wavelength" in special and hi_nm <= 1700.0 and (telecentric or m >= _MACRO_FROM):
        reasons.append(_reason("wavelength_telecentric" if telecentric else "wavelength_close_up", "special", m,
                               None if telecentric else _MACRO_FROM, "x",
                               "Ordinary " + ("telecentric" if telecentric else "close-up") + " lenses do not fit this light. Look first for special stock lenses made for this "
                               "band at %sx; think of a design only if none fits. That such lenses should be looked for first is "
                               "a rule of this function, not a statement of a maker." % _g(m)))
    # sensor / image circle / mount
    big = diag > 17.6 * 1.03
    if diag > 43.3 * 1.03:
        special.append("large sensor")
        reasons.append(_reason("image_circle", "special", diag, 43.3, "mm",
                               "The lens must cover %s mm, more than the 35 mm format: a large-format or line-scan lens."
                               % _g(diag), "lens mounts"))
    elif big:
        special.append("large sensor")
        reasons.append(_reason("image_circle", "special", diag, 17.6, "mm",
                               "The lens must cover %s mm. C-mount lenses usually end at 1.1 inch (17.6 mm); larger ones exist "
                               "in smaller number, otherwise F, M42 or M58." % _g(diag), "how to choose a lens"))
    else:
        reasons.append(_reason("image_circle", "ok", diag, 17.6, "mm",
                               "The lens must cover %s mm (its image circle or sensor format in the data sheet)." % _g(diag),
                               "how to choose a lens"))
    fitting = [k for k in ("S", "CS", "C", "F", "M58", "M72") if diag <= MOUNTS[k][1] * 1.03]
    if mount is not None and diag > MOUNTS[mount][1] * 1.03:
        if "large sensor" not in special:
            special.append("mount")
        reasons.append(_reason("mount", "special", diag, MOUNTS[mount][1], "mm",
                               "The %s mount usually serves sensors up to %s mm, this one has %s mm. Look for a lens with a larger image circle, or "
                               "change the mount: %s."
                               % (mount, _g(MOUNTS[mount][1]), _g(diag), ", ".join(fitting) or "none in the table fits")))
    # magnification class
    if m > _MACRO_TO:
        special.append("magnification")
        reasons.append(_reason("magnification", "special", m, _MACRO_TO, "x",
                               "%sx is the range of microscope-type objectives, ordered by magnification and numerical "
                               "aperture." % _g(m), rule="macro_to"))
        if wd > 60.0 and not telecentric:
            unknown.append("Whether an objective works from %s mm: most of them work from a few millimetres to a few "
                           "centimetres. Ask for the working distance first." % _g(wd))
    elif m >= _MACRO_FROM:
        special.append("magnification")
        reasons.append(_reason("magnification", "special", m, _MACRO_FROM, "x",
                               "%sx is close-up work: a macro lens, ordered by magnification and working distance, not by "
                               "focal length." % _g(m), rule="macro_from"))
    elif m > _CLOSE_FROM and not telecentric:
        reasons.append(_reason("magnification", "attention", m, _CLOSE_FROM, "x",
                               "%sx is closer than many ordinary lenses focus. The lens has to move %s mm out from its infinity "
                               "setting; what its own focus does not reach is added as a spacer ring."
                               % (_g(m), _g(m * f)), "close-up rings"))
    else:
        reasons.append(_reason("magnification", "ok", m, _CLOSE_FROM, "x", "%sx is in the range of ordinary lenses." % _g(m),
                               "close-up rings"))
    if telecentric:
        special.append("telecentric")
        fd = math.hypot(*fov)
        if fd > _TELECENTRIC_FIELD_MOST:
            custom.append("telecentric field")
            reasons.append(_reason("telecentric_field", "outside", fd, _TELECENTRIC_FIELD_MOST, "mm",
                                   "The field is %s mm across and the front of a telecentric lens must be larger than that; "
                                   "catalogue lenses end near 250 mm. Take several pictures, or measure with an ordinary lens "
                                   "at a long distance." % _g(fd), "large telecentric", "telecentric_field_most"))
        reasons.append(_reason("telecentric", "special", fd, None, "mm",
                               "A telecentric lens is ordered by magnification (%s) and sensor size; its working distance is "
                               "fixed. Its front must be larger than the field, %s mm across." % (_g(m), _g(fd)),
                               "telecentric size"))
    # focal length (meaningless for lenses that are ordered by magnification)
    by_mag = telecentric or m >= _MACRO_FROM
    ask = " Check the units, too: every length is in mm."
    if not telecentric and angle(diag) > _ANGLE_MOST:
        custom.append("field angle")
        reasons.append(_reason("field_angle", "outside", angle(diag), _ANGLE_MOST, "deg",
                               "The picture would span %s degrees; no usual lens shows that with straight lines. Move the camera "
                               "back, take several pictures, or accept a fisheye picture.%s" % (_g(angle(diag)), ask), rule="angle_most"))
    elif not telecentric and angle(diag) > _ANGLE_USUAL:
        special.append("focal length")
        reasons.append(_reason("field_angle", "special", angle(diag), _ANGLE_USUAL, "deg",
                               "The picture spans %s degrees, wider than ordinary lenses for this sensor. Expect distortion and "
                               "corners at %s of the light in the centre (cos^4 law). Move the camera back if you can."
                               % (_g(angle(diag)), "%.2g" % par["corner_light"]), rule="angle_usual"))
    if not telecentric and f > (_MACRO_FOCAL_MOST if by_mag else _FOCAL_MOST):
        custom.append("focal length")
        reasons.append(_reason("focal_length", "outside", f, _MACRO_FOCAL_MOST if by_mag else _FOCAL_MOST, "mm",
                               "%s mm is far longer than usual lenses for %sx. Move the camera closer.%s" % (_g(f), _g(m), ask),
                               rule="macro_focal_most" if by_mag else "focal_most"))
    elif not by_mag:
        if f < 3.5 or f > 110.0:
            special.append("focal length")
            reasons.append(_reason("focal_length", "special", f, 3.5 if f < 3.5 else 100.0, "mm",
                                   "%s mm is %s the usual 3.5 to 100 mm. %s"
                                   % (_g(f), "below" if f < 3.5 else "above",
                                      "Move the camera back, or look for a wide-angle lens for small sensors." if f < 3.5 else
                                      "Move the camera closer, or look for a photographic or telescope-type lens."),
                                   "fixed focal"))
        else:
            reasons.append(_reason("focal_length", "ok", f, None, "mm", "%s mm is inside the usual 3.5 to 100 mm." % _g(f),
                                   "fixed focal"))
    if not by_mag:
        if 70.0 < angle(diag) <= _ANGLE_USUAL:
            reasons.append(_reason("field_angle", "attention", angle(diag), 70.0, "deg",
                                   "A wide view of %s degrees: expect distortion and corners at %s of the light in the centre "
                                   "(cos^4 law). A longer distance helps." % (_g(angle(diag)), "%.2g" % par["corner_light"])))
    # length
    if max_len is not None:
        flange = (MOUNTS[mount][0] if mount else None) or 0.0
        if max_len < wd + max(flange, 0.0):
            impossible.append("length")
            reasons.append(_reason("length", "impossible", max_len, wd + flange, "mm",
                                   "Object to sensor is limited to %s mm, but the distance and the flange of the %s mount alone "
                                   "need %s mm. Shorten the working distance, or fold the path with a mirror."
                                   % (_g(max_len), mount, _g(wd + flange))))
        elif max_len < (wd + image) * (1.0 - _CONSISTENT):
            custom.append("length")
            reasons.append(_reason("length", "outside", max_len, wd + image, "mm",
                                   "Object to sensor is limited to %s mm, a thin lens needs %s mm. Only a telephoto-type lens is "
                                   "shorter; a shorter working distance with a shorter focal length is easier."
                                   % (_g(max_len), _g(wd + image))))
        else:
            reasons.append(_reason("length", "ok", wd + image, max_len, "mm",
                                   "A thin lens needs %s mm from object to sensor, %s mm are allowed. Check the length of the "
                                   "lens body." % (_g(wd + image), _g(max_len))))
    # contrast of the actual lens: never known here
    if pitch is not None and n is not None:
        nyq = 500.0 / pitch
        freq = nyq if detail is None else min(nyq, 0.5 / (detail * m))
        best = _contrast(freq, par["working_f_number"], lam_um)
        reasons.append(_reason("lens_sharpness", "unknown", freq, None, "line pairs/mm",
                               "Whether a particular lens is sharp enough is only in its MTF chart. Read it at %s line pairs/mm "
                               "on the sensor, f/%s, up to %s mm from the centre; a perfect lens has a contrast of %s there."
                               % (_g(freq), _g(n), _g(0.5 * diag), "%.2f" % best)))
        unknown.append("Sharpness of a particular lens (MTF chart at %s line pairs/mm)." % _g(freq))
    unknown.append("Distortion, closest focus and body length of a particular lens (data sheet).")

    # --- stock lenses and verdict
    rows = [] if by_mag else _stock_rows(sw, sh, pitch, m, wd, f, detail, ppd)
    rec, moved = None, False
    if not impossible and not by_mag and "field angle" not in custom and (focal_mm is not None or 3.5 <= f <= 110.0):
        if focal_mm is not None:
            x, rwd, rm = f, wd, m
            moved = wd_asked is not None and _differs(wd, wd_asked, 1e-3)
            wd = wd_asked if moved else wd
        else:
            row, moved = _pick(rows, f, wd, field is not None or mag is not None, m, max_len)
            x = row["focal_mm"]
            if moved and max_len is not None and x * (2.0 + m + 1.0 / m) > max_len * (1.0 + _CONSISTENT):
                custom.append("length")
                reasons.append(_reason("length", "outside", max_len, x * (2.0 + m + 1.0 / m), "mm",
                                       "No usual focal length gives this field with enough pixels within %s mm from object to "
                                       "sensor." % _g(max_len)))
            rwd = row["for_this_field"]["working_distance_mm"] if moved else wd
            rm = m if moved else row["at_this_distance"]["magnification"]
        rec = {"focal_mm": x, "working_distance_mm": rwd, "move_mm": rwd - wd if moved else 0.0, "magnification": rm,
               "field_mm": [sw / rm, sh / rm], "um_per_pixel": None if pitch is None else pitch / rm,
               "pixels_per_detail": None if (pitch is None or detail is None) else detail * rm / (pitch * 1e-3),
               "within_uncertainty": bool(moved and distance_from == "lens_front" and 0.0 <= rwd - wd <= allow),
               "f_number": n, "image_circle_at_least_mm": diag, "mounts": [mount] if mount else fitting,
               "depth_of_field_mm": None if n is None else _depth(x, rwd, n, coc, lam_um)[0]}
        if moved:
            reasons.append(_reason("usual_focal_length", "attention", x, f, "mm",
                                   "Counted from the principal plane, the %s mm lens gives this field at %s mm, not at %s mm "
                                   "(%+.0f mm); the plane may lie that far behind the front of the lens."
                                   % (_g(x), _g(rwd), _g(wd), rwd - wd) if focal_mm is not None else
                                   "No usual focal length gives this field with enough pixels at %s mm. %s mm does at %s mm (%+.0f mm)%s."
                                   % (_g(wd), _g(x), _g(rwd), rwd - wd,
                                      "; that is within the uncertainty of the principal plane, so it may even fit as it is"
                                      if rec["within_uncertainty"] else "")))
        elif focal_mm is None:
            reasons.append(_reason("usual_focal_length", "ok", x, f, "mm",
                                   "The usual focal length %s mm sees %s x %s mm at %s mm."
                                   % (_g(x), _g(rec["field_mm"][0]), _g(rec["field_mm"][1]), _g(wd))))
    special, custom = _one_class(special, m, f, diag), list(dict.fromkeys(custom))
    if impossible:
        verdict, needed = "change_requirements", False
    elif hi_nm > 1700.0 or no_blur:
        verdict, needed = "cannot_tell", None
    elif custom or len(special) >= 2:
        verdict, needed = "custom_design_likely", True
    elif special:
        verdict, needed = "special_stock_lens", False
    elif moved:
        verdict, needed = "stock_lens_other_distance", False
    else:
        verdict, needed = "stock_lens", False
    if len(special) >= 2 and verdict == "custom_design_likely":
        reasons.append(_reason("combination", "outside", len(special), 1, "",
                               "Several special needs at once (%s). Each has its own class of lenses; one lens for all of them "
                               "is rare. Ask suppliers first, and see which need can be dropped." % ", ".join(special)))
    if verdict == "custom_design_likely":
        unknown.append("Whether some supplier has a lens for this after all: the verdict only says that it is outside the "
                       "usual ranges.")

    order = ("impossible", "outside", "special", "attention", "unknown", "ok")       # what decides comes first
    reasons.sort(key=lambda q: order.index(q["status"]))
    summary = _summary(verdict, rec, reasons, m, wd, f, n, fov, diag, special, custom, telecentric, as_given)
    out = {
        "verdict": verdict, "design_needed": needed, "summary": summary, "reasons": reasons,
        "requirements": {
            "sensor_mm": [sw, sh], "sensor_px": None if px is None else [int(px[0]), int(px[1])], "pixel_um": pitch,
            "field_mm": None if field is None else [field[0], field[1]], "working_distance_mm": wd if wd_asked is None else wd_asked,
            "distance_from": distance_from, "detail_mm": detail, "pixels_per_detail": ppd,
            "wavelength_nm": [lo_nm, hi_nm], "wavelength_used_nm": lam, "f_number": fno, "depth_mm": depth,
            "max_length_mm": max_len, "mount": mount, "telecentric": bool(telecentric)},
        "paraxial": par,
        "stock": {"ordered_by": "magnification" if by_mag else "focal length", "recommended": rec, "focal_lengths": rows},
        "assumptions": assumptions, "cannot_tell": unknown,
        "next_steps": _next_steps(verdict, rec, impossible, par, pitch, lam, wd, f, n, m),
        "sources": sorted({r["source"] for r in reasons if r["source"]} | {SOURCES["focal length and field"]})}
    return out


def _summary(verdict, rec, reasons, m, wd, f, n, fov, diag, special, custom, telecentric, as_given=False):
    # an objective is ordered by numerical aperture, not by f-number
    stop = "" if n is None or (m > _MACRO_TO and not telecentric) else " at f/%s" % _g(n)
    note = "".join(" Note: " + r["text"] for r in reasons
                   if r["status"] == "attention" and r["check"] in ("depth_against_detail", "pixels_per_detail", "depth_of_field"))
    if verdict == "change_requirements":
        why = " ".join(r["text"] for r in reasons if r["status"] == "impossible")
        return ("This does not work as given. " if as_given else "No lens can meet this, bought or designed. ") + why
    if verdict in ("stock_lens", "stock_lens_other_distance"):
        head = "No lens design is needed. "
        if rec is None:
            return head + "Look for a lens of about %s mm%s that covers %s mm." % (_g(f), stop, _g(diag))
        shift = " (%+.0f mm)" % rec["move_mm"] if verdict == "stock_lens_other_distance" else ""
        text = head + ("Take a lens of %s mm%s, %s mm from the part%s: it sees %s x %s mm. It must cover a sensor diagonal "
                       "of %s mm." % (_g(rec["focal_mm"]), stop, _g(rec["working_distance_mm"]), shift,
                                      _g(rec["field_mm"][0]), _g(rec["field_mm"][1]), _g(diag)))
        if verdict == "stock_lens_other_distance" and rec["within_uncertainty"]:
            text += (" The move is smaller than the uncertainty of where the lens counts the distance from: allow for that "
                     "much adjustment.")
        elif verdict == "stock_lens_other_distance":
            text += (" If the camera cannot move, use a camera with more pixels and a shorter focal length, or a lens with "
                     "adjustable focal length.")
        return text + note
    if verdict == "special_stock_lens":
        kind = {"telecentric": "a telecentric lens", "magnification": "a microscope-type objective" if m > _MACRO_TO
                else "a macro lens", "wavelength": ("a telecentric lens" if telecentric else "a lens" if m < _MACRO_FROM else "a macro lens" if m <= _MACRO_TO else
                               "a microscope-type objective") + " made for this light", "large sensor": "a lens for large sensors", "aperture": "a very fast lens",
                "mount": "a lens with a larger image circle than usual for this mount",
                "focal length": "a wide-angle lens" if f < 3.5 else "a long lens"}[special[0]]
        spec = "%sx" % _g(m) if (telecentric or m >= _MACRO_FROM) else "about %s mm" % _g((rec or {}).get("focal_mm", f))
        return ("No lens design is needed at first, but an ordinary lens is not enough: look for %s, %s%s, covering a sensor "
                "diagonal of %s mm, for a distance of about %s mm. Design one only if none is offered.%s"
                % (kind, spec, stop, _g(diag), _g((rec or {}).get("working_distance_mm", wd)), note))
    if verdict == "custom_design_likely":
        why = " ".join(r["text"] for r in reasons if r["status"] == "outside")
        return ("Outside the usual lenses because of: %s. %s First check whether a requirement can give way; otherwise a design "
                "is likely the way, starting from focal length %s mm%s, field %s x %s mm, image circle %s mm."
                % (", ".join(custom or special), why, _g(f), stop, _g(fov[0]), _g(fov[1]), _g(diag)))
    return ("Cannot tell: %s The paraxial numbers hold (focal length %s mm, magnification %s)."
            % (" ".join(r["text"] for r in reasons if r["status"] == "unknown" and
                       r["check"] in ("wavelength", "depth_of_field")), _g(f), _g(m)))


def _step(action, op, args, why):
    return {"action": action, "op": op, "args": args, "why": why}


def _next_steps(verdict, rec, impossible, par, pitch, lam, wd, f, n, m):
    steps = []
    if verdict == "change_requirements":
        what = {"pixels": "Change the camera or the field", "depth": "Accept less depth or a larger detail",
                "detail": "Accept a larger detail or use a shorter wavelength",
                "f_number": "Open the lens (smaller f_number)",
                "length": "Allow more length or shorten the working distance"}[impossible[0]] + " as written in the reasons"
        return [_step(what + ", then call this op again.", "lens_design_start", None, "The present values exclude each other.")]
    rf, rwd = (rec["focal_mm"], rec["working_distance_mm"]) if rec else (f, wd)
    if n is not None and pitch is not None:
        steps.append(_step("Check resolution and depth of the chosen lens.", "optical_budget",
                           {"focal_mm": rf, "working_distance_mm": rwd, "f_number": n, "pixel_um": pitch, "wavelength_nm": lam},
                           "Change f_number here to trade depth against sharpness."))
    if verdict != "custom_design_likely":
        steps.append(_step("Compare data sheets: focal length or magnification, image circle, closest focus, MTF chart, "
                           "distortion.", None, None, "These decide between particular lenses and are not known here."))
        steps.append(_step("Choose the light.", "illumination_design", {"part_size_mm": max(par["field_mm"]),
                                                                          "camera_height_mm": rwd},
                           "Contrast depends more on the light than on the lens."))
    if verdict in ("custom_design_likely", "special_stock_lens", "cannot_tell"):
        steps.append(_step("Only if a design is really needed: take a starting prescription.", "example_system",
                           {"name": "catalog_doublet"},
                           "A doublet is a first exercise, not a wide-field lens. Scale all lengths by focal length / its focal "
                           "length. Choosing a design type is not part of this op yet."))
        steps.append(_step("Improve it.", "optimize_lens", None, "Local optimisation; give it the scaled prescription and "
                                                                  "efl_target=%s." % _g(f)))
        steps.append(_step("Look for other solutions.", "lens_global_search", None, "Many starts around one prescription."))
    return steps
