# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""What comes into the lens window: files, tables and typed numbers, checked. Errors say what was expected. No Qt.

Lengths in mm, angles in degrees, wavelengths in um. Surfaces are counted as in the window: S1, S2, ...
"""
from __future__ import annotations

import json
import math
import os
import re

import numpy as np

from fullseye_view_kinds import _name_to_read

import fullseye_view_lens_trace as tracing
from fullseye_view_lens_words import tr

INF = float("inf")
MAX_SURFACES, MAX_FIELDS, MAX_WAVES, MAX_RAYS = 200, 9, 9, 101
LARGEST = 1e7                                                    # mm; a length beyond it is a mistake
D_LINE, FDC = 0.5875618, (0.4861327, 0.5875618, 0.6562725)
FILES = (".zmx", ".lens.json")
GLASS_HELP = "the glass %s is not known; give a name such as N-BK7, an index such as 1.5168, or index and Abbe number such as 1.5168 64.2"


class LensError(ValueError):
    """An input that cannot be used. ``str()`` is English; :meth:`text` says it in another language."""

    def __init__(self, words, *values):
        self.words, self.values = words, values
        super().__init__(self.text("en"))

    def text(self, code="en"):
        words = tr(self.words, code)
        return words % tuple(tr(v, code) if isinstance(v, str) else v for v in self.values) if self.values else words


# --------------------------------------------------------------------------- #
# numbers and words that people type or read
# --------------------------------------------------------------------------- #
def show(value, digits=4):
    """A number for people: no needless zeros; an infinite radius is the sign for it; nothing is a dash."""
    if value is None:
        return "–"
    if isinstance(value, str):
        return value
    if math.isnan(value):
        return "–"
    if math.isinf(value):
        return "∞" if value > 0 else "−∞"
    if value != 0 and (abs(value) >= 1e6 or abs(value) < 0.5 * 10.0 ** -digits):
        return "%.2g" % value if abs(value) < 1 else "%.4g" % value
    text = "%.*f" % (digits, value)
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return "0" if text in ("-0", "") else text


def number(value, what, example="25.4", low=-LARGEST, high=LARGEST, flat=False, positive=False):
    """A typed or given number, checked. *flat*: words such as inf, flat or ∞ mean infinity."""
    if flat and isinstance(value, str) and value.strip().casefold() in ("inf", "+inf", "-inf", "infinity", "∞", "flat", "plane", "plano", "plan"):
        return INF
    if isinstance(value, str):
        text = value.strip().replace("−", "-").replace("\u00a0", "")
        if text.count(",") == 1 and "." not in text:             # 25,4
            text = text.replace(",", ".")
        try:
            got = float(text)
        except ValueError:
            raise LensError("%s takes a number such as %s, not %s", what, example, repr(value[:40])) from None
    elif isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise LensError("%s takes a number such as %s, not %s", what, example, repr(value)[:60])
    else:
        try:
            got = float(value)
        except OverflowError:
            got = float("nan")
    if math.isinf(got) and flat:
        return INF
    if not math.isfinite(got):
        raise LensError("%s takes a number such as %s, not %s", what, example, repr(value)[:60])
    if not low <= got <= high or positive and got <= 0:
        raise LensError("%s must be between %s and %s, not %s", what, "> 0" if positive and low <= 0 else "%g" % low, "%g" % high, "%g" % got)
    return got


def medium(value):
    """A glass as typed: ``N-BK7``, ``1.5168``, ``1.5168 64.2``, ``air``; or any medium of ``raytrace``."""
    import raytrace as RT
    if isinstance(value, str):
        text = value.strip()
        if text.casefold() in ("air", "1", "luft", "空気", "空气", "空氣", "공기", ""):
            return 1.0
        parts = [p for p in re.split(r"[\s/;]+", text) if p]
        try:
            numbers = [float(p.replace(",", ".")) for p in parts]
        except ValueError:
            numbers = None
        value = text if numbers is None else numbers[0] if len(numbers) == 1 else tuple(numbers)
    elif isinstance(value, list):
        value = tuple(value)
    elif isinstance(value, np.generic):
        value = value.item()
    try:
        index = RT.refractive_index(value, D_LINE)
    except (ValueError, TypeError, KeyError, OverflowError):
        index = float("nan")
    if not 1.0 <= index <= 6.0:
        raise LensError(GLASS_HELP, " ".join("%g" % v for v in value) if isinstance(value, tuple) and all(isinstance(v, (int, float)) for v in value)
                        else str(value)[:40])
    return value


def glass_name(value):
    """How a medium is written in the drawing and the table; air is empty."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return str(value.get("name") or value.get("material") or ("%.4f" % value["nd"] if value.get("nd") else "custom"))
    if isinstance(value, (tuple, list)):
        return "%s %.5g" % (("%.5f" % float(value[0])).rstrip("0"), float(value[1]))
    return "" if value == 1.0 else ("%.5f" % value).rstrip("0").rstrip(".")


def numbers(value, count, right):
    """Exactly *count* numbers from a list or a text such as "10, 5"; ``ValueError(right)`` otherwise."""
    if isinstance(value, str):
        value = [p for p in re.split(r"[\s,;()\[\]]+", value) if p]
    try:
        got = [float(v) for v in value]
    except (TypeError, ValueError):
        got = []
    if len(got) != count or not all(map(math.isfinite, got)):
        raise ValueError(right)
    return got


def number_list(value, what, most, example, **limits):
    """1 to *most* checked numbers from a list, an array, one number or a text."""
    if isinstance(value, (int, float, np.number, str)):
        value = re.split(r"[\s;]+", value.strip()) if isinstance(value, str) else [value]
    try:
        value = list(value)
    except TypeError:
        raise ValueError("%s: a list of numbers was expected, not %s" % (what, type(value).__name__)) from None
    if not 1 <= len(value) <= most:
        raise ValueError("%s: 1 to %d numbers were expected, not %d" % (what, most, len(value)))
    return [number(v, what, example, **limits) for v in value]


# --------------------------------------------------------------------------- #
# reading
# --------------------------------------------------------------------------- #
def is_lens(value):
    """Is this for the lens window? Cheap: nothing is read and nothing big is imported, because every ``show`` asks."""
    if isinstance(value, (str, os.PathLike)):
        name = os.fspath(value)
        return isinstance(name, str) and name.lower().endswith(FILES)
    if not isinstance(value, dict):
        return False
    inner = value.get("system") if isinstance(value.get("system"), dict) else value
    if inner.get("kind") == "noncoaxial_system":
        return True
    rows = inner.get("surfaces")
    return isinstance(rows, (list, tuple)) and len(rows) > 0 and all(
        isinstance(r, dict) and ("R" in r or "f" in r) or isinstance(r, (tuple, list)) and 3 <= len(r) <= 5 for r in rows)


def _object_medium(system):
    """What the light comes through: the glass itself when the system knows it, so that every wavelength has its own index there."""
    value = system.get("index_object_medium", system.get("index_object", 1.0))
    return tuple(value) if isinstance(value, list) else value


def rebuild(system, surfaces=None, **changes):
    """The checked ``lens_system`` with other surfaces or settings; its messages count the surfaces from 1, as the window does."""
    import raytrace as RT
    options = {"stop": system.get("stop"), "object_mm": system.get("object_mm", INF), "wavelength_um": system.get("wavelength_um") or D_LINE,
               "index_object": _object_medium(system), "image_mm": system.get("image_mm"), "field": system.get("field") or 0.0,
               "aim": system.get("aim") or "paraxial", "vignetting": system.get("vignetting") or None,
               "image_R": system.get("image_R", INF), "image_k": system.get("image_k", 0.0), "afocal": system.get("afocal", False), **changes}
    rows = [dict(s) if isinstance(s, dict) else tuple(s) for s in (system["surfaces"] if surfaces is None else surfaces)]
    try:
        return RT.lens_system(rows, **options)
    except (TypeError, KeyError, OverflowError, AttributeError) as exc:
        raise ValueError("this is no lens table: %s" % exc) from None
    except ValueError as exc:
        raise ValueError(re.sub(r"\bsurface (\d+)", lambda m: "S%d" % (int(m.group(1)) + 1), str(exc))) from None


def _file(path):
    """``(value, name, source)`` of a lens file."""
    source = _name_to_read(os.path.abspath(os.path.expanduser(os.fspath(path))))
    if not os.path.isfile(source):
        raise FileNotFoundError("no file %s" % source)
    if os.path.getsize(source) == 0:
        raise ValueError("%s is empty (0 bytes): the program that writes it has not finished or has failed" % source)
    if source.lower().endswith(".json"):
        try:
            with open(source, encoding="utf-8") as file:
                value = from_json(json.load(file))
            if not isinstance(value, dict):
                raise ValueError("an object with a system was expected")
        except (ValueError, UnicodeDecodeError, RecursionError) as exc:
            raise ValueError("%s is no lens file of Fullseye: %s" % (source, exc)) from None
        return value, os.path.basename(source), source
    import lensfile
    try:
        return lensfile.lens_file_read(source), os.path.basename(source), source
    except (KeyError, IndexError, TypeError, ZeroDivisionError, OverflowError) as exc:
        raise ValueError("%s cannot be read as a lens file: %s" % (source, exc)) from None


def _array(value):
    if value.ndim != 2 or not 3 <= value.shape[1] <= 5 or value.dtype.kind not in "iuf" or not len(value):
        raise ValueError("a lens as an array has one row per surface and the columns R, t, n and if wanted k, free radius; this one has the shape %s"
                         % (value.shape,))
    rows = []
    for i, r in enumerate(value.astype(float).tolist()):
        rows.append({"R": r[0], "t": None if i == len(value) - 1 and math.isnan(r[1]) else r[1], "n": r[2], "k": r[3] if len(r) > 3 else 0.0,
                     "ap": None if len(r) < 5 or math.isnan(r[4]) else r[4]})
    return rows


def _surface(i, row):
    if isinstance(row, (tuple, list)) and 3 <= len(row) <= 5:
        row = dict(zip(("R", "t", "n", "k", "ap"), row))
    if not isinstance(row, dict):
        raise ValueError("S%d: a surface is a dict with R, t, n (and k, ap) or a tuple (R, t, n, k, ap), not %r" % (i + 1, row))
    row = {k: v for k, v in row.items() if k not in ("n_value", "dn")}
    for key, what in (("R", "Radius"), ("t", "Thickness"), ("ap", "Free Ø")):
        if row.get(key) is not None:
            row[key] = number(row[key], "S%d %s" % (i + 1, what), flat=key == "R", low=-LARGEST if key == "R" else 0.0)
    if row.get("R") == 0.0:
        raise LensError("%s takes a number such as %s, not %s", "S%d Radius" % (i + 1), "25.4", "0")
    if "n" in row:
        row["n"] = medium(row["n"])
    return row


def _spread(values, most):
    """The first, the last and some between them."""
    return values if len(values) <= most else [values[round(i * (len(values) - 1) / (most - 1))] for i in range(most)]


def _shown_fields(records):
    """The fields of a file that the window shows, from the records of the file."""
    return _spread(list(dict.fromkeys(float(f["field"]) for f in records if f.get("field") is not None)), MAX_FIELDS)


def _shown_waves(records, primary=None):
    """The same for the wavelengths: ``(um, ...)`` and the place of the main one."""
    given = [float(w["um"]) for w in records]
    main = given[primary] if primary is not None and 0 <= int(primary) < len(given) else given[len(given) // 2]
    waves = list(dict.fromkeys(given))
    if len(waves) > MAX_WAVES:
        waves = sorted({*_spread([w for w in waves if w != main], MAX_WAVES - 1), main})
    return waves, waves.index(main)


_HEADER = ("name", "notes", "aperture", "field_type", "fields", "wavelengths", "primary")


def _pack_template(template):
    """What a file says beside the surfaces (weights, comments, kinds of aperture and field), as plain JSON; ``None`` without a file."""
    if template is None:
        return None
    rows = template.get("surfaces")
    return {**{k: template[k] for k in _HEADER if k in template}, "object_mm": template["system"]["object_mm"],
            "surfaces": rows and [{**s, "parm": sorted((s.get("parm") or {}).items())} for s in rows]}


def _unpack_template(kept):
    """The way back from :func:`_pack_template`; the words of JSON for infinity are numbers again (:func:`from_json`)."""
    if kept is None:
        return None
    try:
        if "object_mm" not in kept and "system" in kept:         # as LensModel.state gives it
            kept = _pack_template(kept)
        rows = kept.get("surfaces")
        template = {**{k: kept[k] for k in _HEADER if k in kept or k not in ("name", "notes")}, "system": {"object_mm": float(kept["object_mm"])},
                    "surfaces": rows and [{**s, "parm": {int(k): float(v) for k, v in s["parm"]}} for s in rows]}
        for record in template["fields"] + template["wavelengths"]:
            if not all(math.isfinite(float(v)) for v in record.values() if v is not None) or "weight" not in record:
                raise ValueError("a weight or a coordinate is no number")
        _shown_fields(template["fields"])
        _shown_waves(template["wavelengths"], template["primary"])
    except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
        raise ValueError("what this lens says about its file is damaged (%s: %s)" % (type(exc).__name__, exc)) from None
    return template


def read(value, fields=None, wavelengths=None):
    """A lens from a file, a ``raytrace.lens_system`` table, the result of ``lensfile.lens_file_read``, a dict with ``surfaces`` or an array.

    Returns ``{"system", "fields", "waves", "primary", "name", "note", "source", "template"}``; everything in it is a copy.
    """
    name = source = ""
    notes, template = [], None
    if isinstance(value, (str, os.PathLike)):
        value, name, source = _file(value)
    if isinstance(value, np.ndarray):
        value = {"surfaces": _array(value)}
    elif isinstance(value, (list, tuple)):
        value = {"surfaces": list(value)}
    if not isinstance(value, dict):
        raise ValueError("a lens was expected (the table of lens_system, a .zmx file or a list of surfaces), not %s" % type(value).__name__)
    system = value["system"] if isinstance(value.get("system"), dict) else value
    name = str(value.get("name") or name)
    fields = fields if fields is not None else value.get("fields")
    wavelengths = wavelengths if wavelengths is not None else value.get("wavelengths")
    primary = value.get("primary")
    if value.get("format") == "zmx":
        template = value
        if value.get("approximate"):
            notes.append("read with approximations")
        notes += [str(n) for n in (value.get("notes") or [])[:1]]
    else:
        template = _unpack_template(value.get("template"))
        if isinstance(value.get("note"), str) and value["note"]:
            notes.append(value["note"])
    if system.get("kind") == "noncoaxial_system" or system.get("elements"):
        raise ValueError("this system is folded or has coordinate breaks (raytrace3d); this window shows lenses along one axis. "
                         "optdraw.noncoaxial_drawing draws it")
    rows = system.get("surfaces")
    if not isinstance(rows, (list, tuple)) or not rows:
        raise ValueError("this lens has no surfaces; at least one was expected")
    if len(rows) > MAX_SURFACES:
        raise ValueError("%d surfaces are more than the window takes (%d)" % (len(rows), MAX_SURFACES))
    clean = [_surface(i, row) for i, row in enumerate(rows)]
    far = isinstance(system.get("object_mm", INF), (int, float)) and math.isinf(system.get("object_mm", INF))
    if fields is not None and not isinstance(fields, (int, float, str)) and len(fields) and isinstance(fields[0], dict):
        count = len({float(f["field"]) for f in fields if f.get("field") is not None})
        if count > MAX_FIELDS:
            notes.insert(0, "%d of %d fields shown" % (MAX_FIELDS, count))
        fields = _shown_fields(fields)
    size = number(system.get("field") or 0.0, "field", "10")
    fields = number_list(fields, "fields", MAX_FIELDS, "10", low=-89.0 if far else -LARGEST, high=89.0 if far else LARGEST) if fields is not None else (
        [0.0] if size == 0.0 else [0.0, 0.7 * size, size])
    if wavelengths is not None and not isinstance(wavelengths, (int, float, str)) and len(wavelengths) and isinstance(wavelengths[0], dict):
        count = len({float(w["um"]) for w in wavelengths})
        if count > MAX_WAVES:
            notes.insert(0, "%d of %d wavelengths shown" % (MAX_WAVES, count))
        wavelengths, primary = _shown_waves(wavelengths, primary)
    if wavelengths is None:
        own = number(system.get("wavelength_um") or D_LINE, "wavelength", "0.5876")
        glassy = any(not isinstance(n, (int, float)) for n in [_object_medium(system), *(r.get("n", 1.0) for r in clean)])
        wavelengths, primary = (list(FDC), 1) if glassy and abs(own - D_LINE) < 2e-3 else ([own], 0)
    waves = number_list(wavelengths, "wavelengths", MAX_WAVES, "0.5876", low=0.1, high=20.0)
    primary = len(waves) // 2 if primary is None else int(primary)
    if not 0 <= primary < len(waves):
        raise ValueError("primary is the place of the main wavelength in the list, 0 to %d, not %d" % (len(waves) - 1, primary))
    system = rebuild(system, clean, wavelength_um=waves[primary])
    check_glasses(system, waves)
    return {"system": system, "fields": fields, "waves": waves, "primary": primary, "name": name, "note": "; ".join(notes), "source": source,
            "template": template}


def check_glasses(system, waves):
    """A wavelength outside the range of a glass is refused here, with the name of the glass."""
    for place, glass in [("object", _object_medium(system))] + [("S%d" % i, row["n"]) for i, row in enumerate(system["surfaces"], 1)]:
        for w in waves:
            try:
                tracing.index_of(glass, w)
            except ValueError as exc:
                raise ValueError("%s, glass %s at %g um: %s" % (place, glass_name(glass) or "air", w, exc)) from None


def to_json(value):
    """Plain JSON: infinity as a word, tuples as lists."""
    if isinstance(value, dict):
        return {str(k): to_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and math.isinf(value):
        return "inf" if value > 0 else "-inf"
    return value


def from_json(value):
    if isinstance(value, dict):
        return {k: from_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [from_json(v) for v in value]
    return INF if value == "inf" else -INF if value == "-inf" else value


def table_of(system):
    """The surfaces as numbers: R, t (NaN: the image follows the focus), index, k, free radius (NaN: not given)."""
    nan = float("nan")
    return np.array([[s["R"], nan if s["t"] is None else s["t"], s["n_value"], s["k"], nan if s["ap"] is None else s["ap"]] for s in system["surfaces"]])
