# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""lensfiledraw — a ``.zmx`` lens file straight to a drawing, in one call.

``lensfile.lens_file_read`` reads a sequential ``.zmx`` prescription and ``optdraw`` draws a prescription, but going
from the file to a picture took four calls and a few decisions on the way (which fields, which wavelength, coaxial
or folded, how to write it out). :func:`lens_file_drawing` makes those decisions the same way every time and says
which it made:

* every field of the file is drawn, one colour per field (at most six; pick fewer with *fields*);
* the primary wavelength of the file, or *wavelength_index*;
* a coaxial file gives ``optdraw.lens_section_drawing``, a file with coordinate breaks (``COORDBRK``), mirrors, tilts
  or decentres gives ``optdraw.noncoaxial_drawing`` (``kind="section"``); ``kind="element"`` gives the manufacturing
  drawing ``optdraw.lens_element_drawing`` of one glass element of a coaxial file;
* the active configuration of a multi-configuration file (``MNUM``), or *configuration*;
* the result is the drawing dict, and with *format* also its SVG or DXF text, and with *path* a file
  (``.svg`` / ``.dxf`` / ``.png``).

Nothing is drawn silently wrong. What the reader refused is refused here (with ``allow_partial=True`` the reader's
approximations are admitted, and the drawing then carries the line ``APPROXIMATE READ``); what the reader noted, what
the drawing does not apply (the file's vignetting factors, the x component of a coaxial field), a folded layout that
leaves the drawing plane (the drawing is then its projection) and a file name that a DXF cannot hold are written both under the drawing and in ``notes`` of the result. The ``.zar`` archive and the ``.zos``
format are refused with the reason and what to do instead: their layout is not publicly documented, so they are not
guessed at.

No value changes in the ops it calls: the drawing is exactly what those ops draw for the same system and fields.
"""
from __future__ import annotations

import math
import os
import textwrap

import numpy as np

import lensfile as LF
import optdraw as OD

__all__ = ["lens_file_drawing"]

#: Kinds of drawing this op makes.
KINDS = ("section", "element")
#: Output formats; ``"drawing"`` returns the drawing dict only.
FORMATS = ("drawing", "svg", "dxf")
#: File types written by *path* (by extension).
PATH_TYPES = (".svg", ".dxf", ".png")

_UNREADABLE = {
    ".zar": "a .zar file is an archive whose layout is not publicly documented, so it is not read; open it in the "
            "design program and save the lens as a .zmx file (or unpack the archive: the .zmx is one of its members)",
    ".zos": "the .zos format is not publicly documented, so it is not read; open it in the design program and save "
            "the lens as a .zmx file",
}


def _ascii_title(text):
    """*text* if a DXF can hold it (printable ASCII), else None."""
    if not isinstance(text, str) or not text.strip():
        return None
    t = " ".join(text.split())
    return t if all(32 <= ord(c) < 127 for c in t) else None


def _field_list(p, fields, op):
    nf = len(p["fields"])
    if fields is None:
        idx = list(range(nf))
        if nf > OD._MAX_FIELDS:
            raise ValueError("%s: the file has %d fields and a drawing shows at most %d — pick them with "
                             "fields=[indices] (0-based)" % (op, nf, OD._MAX_FIELDS))
        return idx
    if isinstance(fields, (int, np.integer)) and not isinstance(fields, (bool, np.bool_)):
        fields = [fields]
    if isinstance(fields, (str, bytes)) or not hasattr(fields, "__iter__"):
        raise ValueError("%s: fields must be None (all of the file's fields) or a list of 0-based field indices, "
                         "got %r" % (op, fields))
    idx = []
    for f in fields:
        if isinstance(f, (bool, np.bool_)) or not isinstance(f, (int, np.integer)) or not 0 <= int(f) < nf:
            raise ValueError("%s: a field index must be 0..%d, got %r" % (op, nf - 1, f))
        if int(f) in idx:
            raise ValueError("%s: field %d is given twice" % (op, int(f)))
        idx.append(int(f))
    if not 1 <= len(idx) <= OD._MAX_FIELDS:
        raise ValueError("%s: give 1..%d field indices, got %d" % (op, OD._MAX_FIELDS, len(idx)))
    return idx


def _first_order(sysd):
    """The paraxial trace of the drawn system, or None when it has none (the drawing then says why)."""
    import raytrace as RT
    try:
        return RT.paraxial_trace(sysd)
    except (ValueError, ZeroDivisionError, FloatingPointError):
        return None


def _drawn_field(f, ftype, sysd, para):
    """The signed field a coaxial drawing takes (deg for a distant object, object height in mm otherwise) for the
    file's field *f*, whose ``field`` the reader gives as a radial value.

    R120_LENSDRAW-2: a field below the axis is drawn below it. R127 DRAW-LENS-1: an image-height field is an object
    height (or an angle) of the sign that lands on that image height: turned when the magnification (or, for a distant
    object, the focal length) is negative. R127 DRAW-MISSED-3: an angle field with the object at a finite distance is
    the object height that sends the chief ray at that angle through the entrance pupil (the reader gives degrees,
    which the drawing took as mm)."""
    side = -1.0 if (f["x"] == 0.0 and f["y"] < 0.0) else 1.0
    val = abs(float(f["field"]))
    if val == 0.0:
        return 0.0
    obj = sysd.get("object_mm")
    finite = obj is not None and obj != LF.INF and math.isfinite(obj)
    if ftype == "angle" and finite and para is not None and math.isfinite(para.get("ep_position", math.inf)):
        # a positive angle is a ray going up (raytrace._launch), which leaves an object point below the axis
        return -side * (obj + para["ep_position"]) * math.tan(math.radians(val))
    if ftype in ("paraxial_image_height", "real_image_height") and para is not None:
        k = para.get("magnification") if finite else para.get("efl")
        if isinstance(k, (int, float)) and math.isfinite(k) and k < 0.0:
            side = -side
    return side * val


def _nc_angle_object_point(sysd, fx, fy, op):
    """R084 FOLD-ANGLE: the object point (mm) whose chief ray, aimed at the stop centre, leaves a finite object at
    the field angle (fx, fy) in degrees (raytrace3d takes a finite object's field as the object point, so the angle
    was drawn as millimetres). Solved by Newton's method on the traced chief ray, so lenses before the stop and
    coordinate breaks count."""
    import raytrace3d as R3
    want = np.array([math.tan(math.radians(fx)), math.tan(math.radians(fy))])
    fr = R3._object_frame(sysd)
    obj = float(sysd["object_mm"])

    def slope(h):
        P, D, _, ok = R3._aim(sysd, np.zeros((1, 2)), (float(h[0]), float(h[1])))
        if not ok[0]:
            return None
        d = D[0] @ fr[0] if fr is not None else D[0]
        if not d[2] > 0.0:
            return None
        return np.array([d[0] / d[2], d[1] / d[2]])

    h = -obj * want                                   # the stop at the object's own surface
    scale = max(obj, 1.0)
    for _ in range(30):
        g = slope(h)
        if g is None:
            break
        e = g - want
        if np.all(np.abs(e) <= 1e-12 * (1.0 + np.abs(want))):
            return float(h[0]) + 0.0, float(h[1]) + 0.0         # no -0.0 in the notes
        step = 1e-6 * scale
        J = np.empty((2, 2))
        for k in range(2):
            hk = h.copy()
            hk[k] += step
            gk = slope(hk)
            if gk is None:
                J = None
                break
            J[:, k] = (gk - g) / step
        if J is None or not np.isfinite(J).all() or abs(np.linalg.det(J)) < 1e-300:
            break
        h = h - np.linalg.solve(J, e)
    raise ValueError("%s: no chief ray leaves the object at the field angle (%g, %g) deg towards the stop centre, "
                     "so the field cannot be drawn with the object at %g mm; give the fields as object heights or "
                     "put the object at infinity" % (op, fx, fy, obj))


def _out_of_plane(d, view):
    """How far the folded layout leaves the drawing plane (mm), or None when it lies in it."""
    v = d["values"]
    pts = np.array([q["vertex"] for q in v["surfaces"]] + [v["image_center"]], float)
    o = 0 if view == "yz" else 1
    spread = float(np.ptp(pts[:, o]))
    extent = float(max(np.ptp(pts[:, 2]), np.ptp(pts[:, 1 - o]), 1e-9))
    return spread if spread > 1e-6 * extent else None


MAX_SURFACES = 5000
MAX_CONFIG_SURFACES = 100000


def _check_size(source, op):
    """Refuse a file too large to draw before it is read: more than MAX_SURFACES surfaces (R120_LENSDRAW-3; with the
    names placed on the drawing the time grows with the square of the number of surfaces, about a minute near the
    limit), or MNUM configurations x surfaces above MAX_CONFIG_SURFACES (the reader
    builds one whole system per configuration; one line 'MNUM 1000000 1' ate memory without bound)."""
    if isinstance(source, str) and "\n" not in source and not os.path.isfile(source):
        return                                           # the reader's own message for a missing file
    try:
        text = LF._source_text(source, op)[0]
    except ValueError:
        return                                           # the reader refuses it with its own message
    nsurf, mnum = 0, 1
    for ln in text.splitlines():
        t = ln.split()
        if not t:
            continue
        key = t[0].upper()                               # R127 DRAW-LENS-2: the reader takes 'surf' and 'mnum' too
        if key == "SURF":
            nsurf += 1
        elif key == "MNUM" and len(t) > 1:
            try:
                mnum = max(1, int(float(t[1])))
            except (ValueError, OverflowError):
                pass
    if nsurf > MAX_SURFACES:
        raise ValueError("%s: the file has %d surfaces; at most %d are drawn in one call (the time grows with the "
                         "square of the number of surfaces) — "
                         "draw a part of the system, or use lens_file_read and optdraw on a shortened system"
                         % (op, nsurf, MAX_SURFACES))
    if mnum * max(nsurf, 1) > MAX_CONFIG_SURFACES:
        raise ValueError("%s: MNUM %d declares %d configurations of %d surfaces (%d in all); at most %d are read in "
                         "one call, since every configuration is built as a whole system — check the MNUM line"
                         % (op, mnum, mnum, nsurf, mnum * nsurf, MAX_CONFIG_SURFACES))


def _add_notes(d, lines):
    """Write *lines* under the drawing, inside the frame (the frame grows downwards)."""
    if not lines:
        return d
    th = OD.TEXT_SMALL / float(d["scale"])
    fx0, fy0, fx1, fy1 = d["frame"]
    m = 8.0 / float(d["scale"])
    # characters that fit in the frame, by the width optdraw draws a character with (R120_LENSDRAW-1: 0.7 x the
    # height and a floor of 40 let the lines run past a narrow frame and be cut off in the PNG)
    width = max(8, int((fx1 - fx0 - 2.0 * m) / (OD.CHAR_W * th)))
    wrapped = []
    for ln in lines:
        ln = "".join(c if 32 <= ord(c) < 127 else "?" for c in ln)  # a DXF R12 text holds ASCII only
        wrapped.extend(textwrap.wrap(ln, width, subsequent_indent="  ") or [""])
    lines = wrapped
    for i, ln in enumerate(lines):
        d["entities"].append({"type": "text", "layer": "TEXT", "at": [fx0 + m, fy0 - 1.6 * th * (i + 0.6)],
                              "text": ln, "height": th, "align": "left", "angle": 0.0, "tag": "note:lens_file"})
    ny0 = fy0 - 1.6 * th * (len(lines) + 0.4)
    for e in d["entities"]:
        if e.get("tag") == "frame" and e["type"] == "polyline":
            e["points"] = [[fx0, ny0], [fx1, ny0], [fx1, fy1], [fx0, fy1]]
    d["frame"] = [fx0, ny0, fx1, fy1]
    return d


def lens_file_drawing(source=None, kind: str = "section", fields=None, wavelength_index=None, configuration=None,
                      element: int = 0, rays: int = 3, view: str = "yz", scale=None, title=None,
                      allow_partial: bool = False, glass_dir=None, format: str = "drawing", path=None,
                      dpi: float = 150.0) -> dict:
    """``.zmx`` のレンズのファイルから図を 1 回で作る(``table``)—— 断面図と光線図、または単レンズの製作図。

    *source* is what ``lensfile.lens_file_read`` takes: a ``.zmx`` path, the file's text or bytes (UTF-16 with or
    without a byte-order mark, UTF-8, Latin-1), or ``None`` for the bundled example. *kind* is ``"section"``
    (the meridional section with real rays, one colour per field; a file with coordinate breaks, mirrors, tilts or
    decentres is drawn as a folded system in the plane *view*, ``"yz"`` or ``"zx"``) or ``"element"`` (the
    manufacturing drawing of glass element *element* of a coaxial file, front to back from 0). *fields* is
    ``None`` (every field of the file, at most 6) or a list of 0-based field indices; *wavelength_index* picks a
    wavelength of the file (default: the primary); *configuration* picks a configuration of a multi-configuration
    file (0-based, default: the active one). *rays*, *scale* and *title* go to the drawing op (default title: the
    file's ``NAME`` when it is printable ASCII). *allow_partial* and *glass_dir* go to the reader.

    *format* ``"svg"`` or ``"dxf"`` adds the written text as ``text``; *path* writes the file by its extension
    (``.svg``, ``.dxf``, ``.png`` at *dpi*; PNG needs matplotlib).

    Returns ``{"kind": "lens_file_drawing", "drawing", "drawing_op", "system", "source", "encoding", "name", "noncoaxial",
    "fields", "wavelength_um", "configuration", "n_configurations", "approximate", "notes", "report"}`` plus
    ``text`` / ``path`` when asked. ``fields`` lists the drawn fields as the file gives them (``x``, ``y``, the
    value the drawing used); ``notes`` holds every reader note and everything the drawing did not apply, the same
    lines that are written under the drawing; ``report`` is the reader's keyword inventory (read / ignored /
    unsupported); ``system`` is the system the drawing was made from (the configuration asked for; a folded one when
    the file has coordinate breaks or mirrors), for ``lens_outline``, ``optics_export`` and the other system ops.

    Example::

        r = lens_file_drawing("triplet.zmx", path="triplet.svg")
        r["notes"]                                     # [] when nothing was approximated or left out
        lens_file_drawing("folded.zmx", format="dxf")["text"]
    """
    op = "lens_file_drawing"
    if kind not in KINDS:
        raise ValueError("%s: kind must be one of %s, got %r" % (op, ", ".join(KINDS), kind))
    if format not in FORMATS:
        raise ValueError("%s: format must be one of %s, got %r" % (op, ", ".join(FORMATS), format))
    if view not in ("yz", "zx"):
        raise ValueError("%s: view must be 'yz' or 'zx', got %r" % (op, view))
    ext = None
    if path is not None:
        if not isinstance(path, str) or not path:
            raise ValueError("%s: path must be a file name ending in %s" % (op, " / ".join(PATH_TYPES)))
        ext = os.path.splitext(path)[1].lower()
        if ext not in PATH_TYPES:
            raise ValueError("%s: path must end in %s, got %r" % (op, " / ".join(PATH_TYPES), path))
        # R120_LENSDRAW-7: say so before the work, not as a raw OSError after it
        if os.path.isdir(path):
            raise ValueError("%s: path %r is a folder; give a file name ending in %s" % (op, path, ext))
        folder = os.path.dirname(os.path.abspath(path))
        if not os.path.isdir(folder):
            raise ValueError("%s: the folder of path %r does not exist; create it first" % (op, path))
    if isinstance(source, str) and "\n" not in source:
        sext = os.path.splitext(source)[1].lower()
        if sext in _UNREADABLE:
            raise ValueError("%s: %s" % (op, _UNREADABLE[sext]))
    _check_size(source, op)
    try:
        p = LF.lens_file_read(source, allow_partial=allow_partial, glass_dir=glass_dir)
    except OverflowError as exc:
        # R120_LENSDRAW-7: a number such as DISZ 1e308 overflows inside the reader's trace
        raise ValueError("%s: a number in the file is too large to trace (%s); check the thicknesses and radii, "
                         "e.g. a DISZ such as 1e308" % (op, exc)) from None
    nc = bool(p.get("noncoaxial"))
    folded = nc                          # R120_LENSDRAW-5: decided after the system is built (a mirror folds it too)
    idx = _field_list(p, fields, op)
    nw = len(p["wavelengths"])
    if wavelength_index is not None and (isinstance(wavelength_index, (bool, np.bool_))
                                         or not isinstance(wavelength_index, (int, np.integer))
                                         or not 0 <= int(wavelength_index) < nw):
        raise ValueError("%s: wavelength_index must be 0..%d, got %r" % (op, nw - 1, wavelength_index))
    wi = p["primary"] if wavelength_index is None else int(wavelength_index)
    sysd = LF.lens_file_system(p, field_index=idx[0], wavelength_index=wi)
    ncfg = int(p.get("n_configurations", 1))
    cfg = int(p.get("active_configuration", 0))
    if configuration is not None:
        if isinstance(configuration, (bool, np.bool_)) or not isinstance(configuration, (int, np.integer)) \
                or not 0 <= int(configuration) < ncfg:
            raise ValueError("%s: configuration must be 0..%d (the file has %d), got %r"
                             % (op, ncfg - 1, ncfg, configuration))
        cfg = int(configuration)
        if ncfg > 1:
            import lensconfig
            sysd = lensconfig.lens_with_configuration(sysd, cfg)
    if nc and kind == "element":
        raise ValueError("%s: kind='element' draws one element of a coaxial lens; this file has coordinate breaks — "
                         "use kind='section'" % op)
    if not nc and any(q.get("mirror") or tuple(q.get("tilt", (0.0, 0.0))) != (0.0, 0.0)
                      or tuple(q.get("decenter", (0.0, 0.0))) != (0.0, 0.0) for q in sysd.get("surfaces", [])):
        folded = True                    # optdraw draws a coaxial system with a mirror as a folded one
    if not folded and view != "yz":
        raise ValueError("%s: view=%r applies to a folded system; a coaxial file is drawn in the yz plane" % (op, view))

    notes = []
    if p["approximate"]:
        notes.append("APPROXIMATE READ (allow_partial): see report['unsupported']")
    notes.extend("READER: " + n for n in p["report"].get("notes", []))
    flds = []
    used = []
    para = None if nc else _first_order(sysd)
    for i in idx:
        f = p["fields"][i]
        val = f["field"]
        if not nc:
            val = _drawn_field(f, p["field_type"], sysd, para)
            if p["field_type"] == "angle" and sysd.get("object_mm") != LF.INF and val != 0.0:
                notes.append("FIELD %d: ANGLE %g DEG WITH THE OBJECT AT %g mm IS DRAWN AS OBJECT HEIGHT %.4g mm"
                             % (i + 1, f["field"] if f["y"] >= 0.0 else -f["field"], sysd["object_mm"], val))
        elif p["field_type"] == "angle" and sysd.get("object_mm") not in (None, LF.INF) and tuple(val) != (0.0, 0.0):
            fxy = tuple(float(c) for c in val)
            val = _nc_angle_object_point(sysd, fxy[0], fxy[1], op)
            notes.append("FIELD %d: ANGLE (%g, %g) DEG WITH THE OBJECT AT %g mm IS DRAWN AS OBJECT POINT (%.4g, %.4g) mm"
                         % (i + 1, fxy[0], fxy[1], sysd["object_mm"], val[0], val[1]))
        flds.append({"index": i, "x": f["x"], "y": f["y"], "drawn": val})
        used.append(val)
        if not nc and f["x"] != 0.0:
            notes.append("FIELD %d (x %g, y %g) IS DRAWN AT ITS RADIAL VALUE %g IN THE YZ PLANE" % (i + 1, f["x"], f["y"],
                                                                                                    val))
    if kind == "section" and sysd.get("vignetting"):
        notes.append("THE FILE'S VIGNETTING FACTORS ARE NOT APPLIED: THE DRAWN RAYS FILL THE STOP")
    if ncfg > 1:
        notes.append("CONFIGURATION %d OF %d" % (cfg + 1, ncfg))
    if title is not None and not isinstance(title, str):
        raise ValueError("%s: title must be a text or None, got %r" % (op, title))     # R120_LENSDRAW-10
    if title is None:
        t = _ascii_title(p["name"])
        if t is None and p["name"]:
            notes.append("THE FILE NAME IS NOT ASCII AND IS LEFT OFF THE DRAWING (see 'name' of the result)")
        if t is None and isinstance(source, str) and "\n" not in source:
            t = _ascii_title(os.path.basename(source))
        if t is not None and kind == "element":
            t = "%s - element %d" % (t, int(element) + 1) if isinstance(element, (int, np.integer)) else t
        title = t

    if kind == "section":
        if folded:
            if not nc:
                import raytrace3d as R3
                sysd = R3.noncoaxial_system(sysd)
            d = OD.noncoaxial_drawing(sysd, fields=used, rays=rays, view=view, scale=scale, title=title)
            dop = "noncoaxial_drawing"
            off = _out_of_plane(d, view)
            if off is not None:
                notes.append("THE LAYOUT IS NOT IN THE %s PLANE: ITS VERTICES AND IMAGE CENTRE SPREAD %.3g mm ACROSS "
                             "IT, AND THE DRAWING IS ITS PROJECTION" % (view.upper(), off))
        else:
            d = OD.lens_section_drawing(sysd, fields=used, rays=rays, scale=scale, title=title)
            dop = "lens_section_drawing"
    else:
        d = OD.lens_element_drawing(sysd, element=element, scale=scale, title=title)
        dop = "lens_element_drawing"
        flds, notes = [], [n for n in notes if not n.startswith("FIELD ")]
    nvig = int((d.get("values") or {}).get("rays_vignetted") or 0)
    if kind == "section" and nvig:
        # R120_LENSDRAW-6: rays that do not reach the image are left out of the drawing
        notes.append("%d RAY%s DID NOT REACH THE IMAGE AND %s NOT DRAWN" % (nvig, "" if nvig == 1 else "S",
                                                                         "IS" if nvig == 1 else "ARE"))
    _add_notes(d, notes)

    out = {"kind": "lens_file_drawing", "drawing": d, "drawing_op": dop, "system": sysd, "source": p["source"],
           "encoding": p["encoding"], "name": p["name"], "noncoaxial": nc, "fields": flds,
           "wavelength_um": float(p["wavelengths"][wi]["um"]), "configuration": cfg, "n_configurations": ncfg,
           "approximate": bool(p["approximate"]), "notes": list(notes), "report": p["report"]}
    if format == "svg":
        out["text"] = OD.drawing_svg(d)
    elif format == "dxf":
        out["text"] = OD.drawing_dxf(d)
    if ext is not None:
        if ext == ".svg":
            data = (out["text"] if format == "svg" else OD.drawing_svg(d)).encode("utf-8")
        elif ext == ".dxf":
            data = (out["text"] if format == "dxf" else OD.drawing_dxf(d)).encode("ascii")
        else:
            data = _png_bytes(OD.drawing_raster(d, dpi=dpi))
        try:
            with open(path, "wb") as fh:
                fh.write(data)
        except OSError as exc:
            raise ValueError("%s: cannot write %r (%s)" % (op, path, exc.strerror or exc)) from None
        out["path"] = path
    return out


def _png_bytes(rgb):
    """An (H, W, 3) uint8 image -> PNG bytes (stdlib zlib, no extra dependency)."""
    import struct
    import zlib
    a = np.ascontiguousarray(rgb, dtype=np.uint8)
    h, w = a.shape[:2]
    raw = b"".join(b"\x00" + a[r].tobytes() for r in range(h))

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
