# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Turn a file, an array or a result into the message that the viewer shows. NumPy and Pillow, no Qt, no OpenCV.

This runs in the process that calls ``fullseye.show``: a broken or unknown file is refused here, with one
sentence, and never reaches the viewer. The picture goes over as raw numbers of its own type, so that the
window can name the real value under the mouse; how the numbers become grey levels is decided here
(:func:`display_range`) and said in the status line.
"""
from __future__ import annotations

import json
import math
import os

import numpy as np

from fullseye_view_kinds import _name_to_read

#: Files that ``show`` takes. Pillow knows some more; an unknown ending is tried as well.
EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif", ".npy", ".ppm", ".pgm", ".pbm", ".pnm",
              ".tga", ".ico", ".avif", ".jp2", ".pcx", ".psd", ".dds", ".pfm")
MAX_PIXELS = 400_000_000
#: Names under which results keep their picture, best first.
_PICTURE_KEYS = ("image", "picture", "result", "output", "out", "img", "overlay", "mask", "labels", "label", "corrected", "map", "data")


# --------------------------------------------------------------------------- #
# files
# --------------------------------------------------------------------------- #
def read_picture(path):
    """Read a picture file upright and completely, and close it. Returns ``(array, note)``.

    Grey stays (H, W), colour is RGB or RGBA; 1 bit is bool, 16 bit and float keep their type.
    ``FileNotFoundError``, ``OSError`` or ``ValueError`` carry one plain sentence.
    """
    path = _name_to_read(os.path.abspath(os.path.expanduser(os.fspath(path))))
    if os.path.isdir(path):
        raise IsADirectoryError("%s is a folder, not a picture file" % path)
    if not os.path.isfile(path):
        raise FileNotFoundError("no file %s" % path)
    if os.path.getsize(path) == 0:
        raise ValueError("%s is empty (0 bytes): the program that writes it has not finished or has failed" % path)
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".npy":
            with open(path, "rb") as fh:
                return np.load(fh, allow_pickle=False), ""
        if ext == ".pfm":
            import raster
            return raster.read_pfm(path)[0], ""
        return _read_pillow(path, ext)
    except (MemoryError, FileNotFoundError):
        raise
    except Exception as exc:                                     # noqa: BLE001 - broken files raise SyntaxError, zlib.error, TokenError ...
        reason = str(exc).strip().splitlines()[0][:160] if str(exc).strip() else type(exc).__name__
        raise ValueError("%s cannot be read as a picture: %s" % (path, reason)) from exc


def _read_pillow(path, ext):
    from PIL import Image, ImageOps

    limit, Image.MAX_IMAGE_PIXELS = Image.MAX_IMAGE_PIXELS, None    # the own limit below replaces Pillow's warning
    try:
        try:
            im = Image.open(path)
        except Exception:
            if ext in (".tif", ".tiff"):
                return _read_tiff(path)
            raise
        with im:
            if im.width * im.height > MAX_PIXELS:
                raise ValueError("%d x %d pixels are more than the viewer takes (%d million): show a part or a reduced picture"
                                 % (im.width, im.height, MAX_PIXELS // 1_000_000))
            frames = getattr(im, "n_frames", 1)
            note = "first of %d pictures in the file" % frames if frames > 1 else ""
            if ext in (".tif", ".tiff") and _needs_tifffile(im):
                try:
                    array, more = _read_tiff(path)
                    return array, more or note
                except ImportError:
                    pass
            deep = im.format == "PNG" and im.mode in ("RGB", "RGBA") and _png_depth(path) == 16
            im.load()
            im = ImageOps.exif_transpose(im)
            if im.mode in ("P", "PA"):
                im = im.convert("RGBA" if "transparency" in im.info or im.mode == "PA" else "RGB")
            elif im.mode in ("LA", "La"):
                im = im.convert("RGBA")
            elif im.mode not in ("1", "L", "RGB", "RGBA", "F", "I") and not im.mode.startswith("I;16"):
                im = im.convert("RGB")
            elif im.mode == "RGB" and "transparency" in im.info:
                im = im.convert("RGBA")
            array = np.array(im)
            if im.mode.startswith("I;16"):
                array = array.astype(np.uint16, copy=False)
            if deep:
                note = "; ".join(filter(None, (note, "16 bit file, 8 bit shown")))
            return array, note
    finally:
        Image.MAX_IMAGE_PIXELS = limit


def _png_depth(path):
    with open(path, "rb") as fh:
        head = fh.read(25)
    return head[24] if len(head) == 25 else 8


def _needs_tifffile(im):
    """More than 8 bits in several channels, or numbers that Pillow has no mode for."""
    tags = getattr(im, "tag_v2", {})
    bits = tags.get(258, 1)
    bits = max(bits) if isinstance(bits, tuple) else bits
    return bits > 32 or (bits > 8 and int(tags.get(277, 1)) > 1)


def _read_tiff(path):
    import tifffile

    from raster import _check_tiff_complete

    with tifffile.TiffFile(path) as tif:
        _check_tiff_complete(tif, path)
        page = tif.pages[0]
        if int(page.imagewidth) * int(page.imagelength) > MAX_PIXELS:
            raise ValueError("%d x %d pixels are more than the viewer takes (%d million): show a part or a reduced picture"
                             % (page.imagewidth, page.imagelength, MAX_PIXELS // 1_000_000))
        array, count = page.asarray(), len(tif.pages)
        if array.ndim == 3 and getattr(page, "planarconfig", 1) == 2:
            array = np.moveaxis(array, 0, -1)
        if page.photometric == 0:                                # white is zero
            array = array.max() - array if array.dtype.kind == "f" else np.iinfo(array.dtype).max - array if array.dtype.kind in "ui" else ~array
        turn = page.tags.get(274)
        array = _upright(array, int(turn.value) if turn is not None else 1)
    return array, "first of %d pictures in the file" % count if count > 1 else ""


def _upright(array, orientation):
    """Apply an EXIF orientation 1..8."""
    if orientation in (2, 4, 5, 7):
        array = array[:, ::-1] if orientation in (2, 5, 7) else array[::-1]
    if orientation == 3:
        array = array[::-1, ::-1]
    if orientation in (5, 8):
        array = np.rot90(array, 1)
    elif orientation in (6, 7):
        array = np.rot90(array, 3)
    return array


# --------------------------------------------------------------------------- #
# values
# --------------------------------------------------------------------------- #
def is_path(value):
    return isinstance(value, (str, os.PathLike))


def find_picture(value, depth=0):
    """The picture inside *value*: an array, a tensor, a Pillow image, a matplotlib figure, or the first one in a dict,
    tuple or object. ``None`` when there is none."""
    if value is None or isinstance(value, (bool, int, float, complex, bytes)) or is_path(value):
        return None
    if isinstance(value, np.ndarray):
        return value
    dense = getattr(value, "to_dense", None)
    if callable(dense) and type(value).__module__.split(".")[0] not in ("torch", "scipy"):
        return np.asarray(dense())
    if hasattr(value, "detach") and hasattr(value, "cpu"):       # torch
        return value.detach().cpu().numpy()
    if hasattr(value, "savefig") and hasattr(value, "canvas"):   # matplotlib figure
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        old = value.canvas
        try:
            canvas = FigureCanvasAgg(value)
            canvas.draw()
            return np.asarray(canvas.buffer_rgba()).copy()
        finally:
            value.set_canvas(old)
    if hasattr(value, "getbands") and hasattr(value, "convert"):  # Pillow
        return np.asarray(value.convert("RGBA") if value.mode in ("P", "LA", "PA") else value)
    if hasattr(value, "get") and type(value).__module__.split(".")[0] == "cupy":
        return value.get()
    if depth >= 2:
        return None
    named = []                                                   # what is called a picture; everything else must also look like one
    if isinstance(value, dict):
        if "cs" in value and "shape" in value:
            return _drawn_lines(value)
        named, items = [value[k] for k in _PICTURE_KEYS if k in value], list(value.values())
    elif isinstance(value, (list, tuple)):
        if value and all(isinstance(v, (int, float, np.number)) for v in value[:8]):
            return np.asarray(value)
        if value and isinstance(value, list) and all(isinstance(v, (list, tuple)) for v in value[:8]) and depth == 0:
            try:
                rows = np.asarray(value)
                if rows.dtype.kind in "buif" and rows.ndim in (2, 3):
                    return rows
            except ValueError:
                pass
        items = list(value)
    elif hasattr(value, "__array__"):
        return np.asarray(value)
    elif hasattr(value, "__dict__") or hasattr(value, "__dataclass_fields__"):
        named, items = [getattr(value, k) for k in _PICTURE_KEYS if hasattr(value, k)], list(getattr(value, "__dict__", {}).values())
    else:
        return None
    for item in named:
        found = find_picture(item, depth + 1)
        if found is not None and looks_like_picture(found, 1):
            return found
    found = [x for x in (find_picture(item, depth + 1) for item in items) if x is not None and looks_like_picture(x, 5)]
    return max(found, key=lambda x: np.asarray(x).size, default=None)


def looks_like_picture(array, least):
    """(H, W), (H, W, 1..4) or (3 or 4, H, W) of numbers with at least *least* rows and columns: a table of points or boxes
    inside a result (N x 2, N x 4) is no picture."""
    array = np.asarray(array)
    if array.dtype.kind not in "buifc" or array.size < 2:
        return False
    if array.ndim == 2:
        return min(array.shape) >= least
    return array.ndim == 3 and (array.shape[2] in (1, 2, 3, 4) or array.shape[0] in (1, 3, 4))


def _drawn_lines(value):
    """A result of contours, ``{"shape": (H, W), "cs": [array of (row, column), ...]}``, as white lines on black."""
    from PIL import Image, ImageDraw
    height, width = (int(n) for n in tuple(value["shape"])[:2])
    if height < 1 or width < 1 or height * width > MAX_PIXELS:
        return None
    canvas = Image.new("L", (width, height))
    pen = ImageDraw.Draw(canvas)
    for line in value["cs"]:
        points = [(float(x), float(y)) for y, x in np.asarray(line, np.float64).reshape(-1, np.shape(line)[-1])[:, :2] if x == x and y == y]
        if len(points) > 1:
            pen.line(points, fill=255)
        elif points:
            pen.point(points, fill=255)
    return np.asarray(canvas)


def as_picture(array):
    """Check the shape and bring the numbers into a type that the viewer knows. Returns ``(array, notes)``."""
    array, notes = np.asarray(array), []
    if array.dtype.kind not in "buifc":
        raise ValueError("an array of %s is not a picture: numbers or bool are needed" % array.dtype)
    if array.ndim == 4 and array.shape[0] == 1:
        array = array[0]
    if array.ndim == 3 and array.shape[2] not in (1, 2, 3, 4) and array.shape[0] in (1, 3, 4):
        array = np.moveaxis(array, 0, -1)                         # (channels, H, W) as in torch
    if array.ndim == 3 and array.shape[2] == 1:
        array = array[:, :, 0]
    shape = "x".join(map(str, array.shape)) or "one number"
    if array.size == 0:
        raise ValueError("the array is empty (%s): there is nothing to show" % shape)
    if array.ndim == 1 or array.ndim == 0:
        raise ValueError("%s: a picture has two dimensions (height, width) or three (height, width, 3)" % shape)
    if array.ndim != 2 and not (array.ndim == 3 and array.shape[2] in (2, 3, 4)):
        raise ValueError("an array of %s is not one picture: show one slice, for example show(x[%d]), or three of its channels"
                         % (shape, array.shape[0] // 2))
    if array.shape[0] * array.shape[1] > MAX_PIXELS:
        raise ValueError("%s pixels are more than the viewer takes (%d million): show a part or a reduced picture"
                         % (shape, MAX_PIXELS // 1_000_000))
    if array.dtype.kind == "c":
        array = np.abs(array)
        notes.append("absolute value of complex numbers")
    if array.ndim == 3 and array.shape[2] == 2:
        array = np.hypot(array[:, :, 0].astype(np.float32), array[:, :, 1].astype(np.float32))
        notes.append("length of the 2 values per pixel")
    return array, notes


def display_range(array):
    """How numbers become grey levels: ``(low, high, note)``; low is black, high is white.

    8 bit and float in 0..1 are taken as they are. 16 bit uses the bits that occur (a 12 bit camera picture is
    not black). Everything else is stretched from its smallest to its largest value, and the note says so.
    """
    kind = array.dtype.kind
    if kind == "b":
        return 0.0, 1.0, ""
    if array.dtype == np.uint8:
        top = int(array.max())
        if top <= 1 and array.ndim == 2:
            return 0.0, 1.0, "values 0 and 1 shown as black and white" if top else ""
        return 0.0, 255.0, ""
    colour = array[..., :3] if array.ndim == 3 else array
    if kind == "f":
        good = np.isfinite(colour)
        whole = bool(good.all())
        values = colour if whole else colour[good]
        if values.size == 0:
            return 0.0, 1.0, "no finite value"
        low, high = float(values.min()), float(values.max())
        rest = "" if whole else "NaN or infinite pixels are black"
        if low >= -1e-6 and high <= 1 + 1e-6:
            return 0.0, 1.0, rest
    else:
        low, high = int(colour.min()), int(colour.max())
        rest = ""
        if array.dtype == np.uint16 and high > 1:
            bits = max(8, int(high).bit_length())
            if bits >= 9:
                return 0.0, float(2 ** bits - 1), "" if bits == 16 else "%d of 16 bits used" % bits
    if low == high:
        return (float(low) - 1, float(high) + 1, "; ".join(filter(None, ("every pixel is %g" % low, rest))))
    note = "stretched: %.6g is black, %.6g is white" % (low, high)
    return float(low), float(high), "; ".join(filter(None, (note, rest)))


def full_alpha(array):
    """The number in the fourth channel that means "not transparent". It belongs to the type of the numbers and has nothing to do with how
    bright the colours are."""
    if array.dtype.kind == "b":
        return 1.0
    if array.dtype in (np.uint8, np.uint16):
        return float(np.iinfo(array.dtype).max)
    values = array[..., 3]
    top = float(np.max(values, where=np.isfinite(values), initial=0.0)) if array.dtype.kind == "f" else float(values.max())
    return next((full for full in (1.0, 255.0, 65535.0) if top <= full * (1 + 1e-6)), top)


def as_loaded(array, colour):
    """The numbers of a window as reading a file with the same picture gives them (``imgio.load``): float64, 0..1, grey or RGB."""
    import imgio
    if array.dtype == bool:
        array = array.astype(np.float64)
    if array.ndim == 3:
        array = array[:, :, :3]
        if not colour and array.dtype in (np.uint8, np.uint16):
            try:                                                 # the same rounding as in the reader of files
                import cv2
                array = cv2.cvtColor(np.ascontiguousarray(array), cv2.COLOR_RGB2GRAY)
            except ImportError:
                from PIL import Image
                array = np.asarray(Image.fromarray(array).convert("L")) if array.dtype == np.uint8 else array
    if array.dtype.kind in "ui":
        array = imgio._to01_by_depth(array)
    array = array.astype(np.float64, copy=False)
    if array.ndim == 3 and not colour:
        return imgio.ensure_gray(array)
    return np.repeat(array[:, :, None], 3, axis=2) if colour and array.ndim == 2 else array


def _picture_shape(shape):
    """Can these sides be a picture: (H, W), (H, W, 3) or (H, W, 4), nothing empty?"""
    return len(shape) in (2, 3) and all(side > 0 for side in shape) and (len(shape) == 2 or shape[2] in (3, 4))


def _received(one, body, announced, kinds):
    """The other end of :func:`_wire`: the item of a message with its arrays, or ``ValueError`` in one sentence.

    Everything here comes from another process. Type, sides and length are compared before one byte is read as a number: the drawing below takes
    the sides at their word, and what lies behind the end of the data would end the viewer and all of its windows.
    """
    if not isinstance(one, dict) or not isinstance(one.get("arrays"), list) or not isinstance(one.get("meta") or {}, dict):
        raise ValueError("the content cannot be read: item needs kind, meta (an object) and arrays (a list)")
    if not isinstance(one.get("kind"), str) or one["kind"] not in kinds:
        raise ValueError("this viewer does not know content of the kind %r" % (one.get("kind"),))
    arrays, at, wrong = [], 0, "the picture does not have the announced size"
    for spec in one["arrays"]:
        name, shape = (spec.get("dtype"), spec.get("shape")) if isinstance(spec, dict) else (None, None)
        try:
            kind = np.dtype(name) if isinstance(name, str) else None
        except (TypeError, ValueError, SyntaxError):             # a text that NumPy cannot read
            kind = None
        if kind is None or kind.kind not in "biuf" or kind.itemsize > 8:
            raise ValueError("numbers of the type %s are not accepted" % str(name)[:40])
        if not isinstance(shape, list) or not 1 <= len(shape) <= 8 or not all(type(side) is int and side > 0 for side in shape):
            raise ValueError("%s: its sides are whole numbers above 0" % wrong)
        size = math.prod(shape) * kind.itemsize                  # whole numbers of Python: this product never overflows
        if size > len(body) - at:
            raise ValueError(wrong)
        arrays.append(np.frombuffer(body, kind, size // kind.itemsize, at).reshape(shape))
        at += size
    if at != announced:
        raise ValueError("%s: %d bytes were announced, and the arrays have %d" % (wrong, announced, at))
    meta = dict(one.get("meta") or {})
    if one["kind"] == "picture" and meta.pop("insets_follow", None) and len(arrays) == 2:         # small windows with pictures are too long for the header
        try:
            meta["insets"] = json.loads(arrays.pop().tobytes())
        except (ValueError, RecursionError):
            raise ValueError("the small windows of the picture cannot be read") from None
    if one["kind"] == "picture" and (len(arrays) != 1 or not _picture_shape(arrays[0].shape)):
        raise ValueError("a picture is one array with height and width, and 3 or 4 colours at most, not %s"
                         % (" and ".join("x".join(map(str, a.shape)) for a in arrays[:3]) or "nothing"))
    return {"kind": one["kind"], "label": str(one.get("label") or "")[:200], "meta": meta, "arrays": arrays}


def _wire(array):
    """The array for the way to the viewer: its own numbers, so that a window can hand them on (``window:NAME``)."""
    if array.dtype.kind == "b":
        array = array.astype(np.uint8)
    elif array.dtype.kind == "f" and array.dtype.itemsize not in (2, 4, 8):
        array = array.astype(np.float64)
    if array.dtype.byteorder == ">" or (array.dtype.byteorder == "=" and not np.little_endian):
        array = array.astype(array.dtype.newbyteorder("<"))
    return np.ascontiguousarray(array)


#: false colours (see fullseye_view_colours); only the display changes
OPTIONS = ("lut", "range", "unit", "steps", "reverse")


def pack(value, labels=False, note="", lut=None, range=None, unit=None, steps=None, reverse=None, **_options):      # noqa: A002 - an option's name
    """The message for one picture (see PANE in ``fullseye_view_service``), or ``None`` when *value* is no picture.

    *labels*: whole numbers are names of objects (0 = background); each gets its own colour. *lut*, *range*, *unit*, *steps*, *reverse*: false
    colours with a bar beside the picture.
    """
    path = ""
    if is_path(value):
        array, more = read_picture(value)
        path = os.path.abspath(os.path.expanduser(os.fspath(value)))
        notes = [note, more]
    else:
        array = find_picture(value)
        if array is None:
            return None
        notes = [note]
    source = str(array.dtype)
    array, more = as_picture(array)
    notes += more
    low, high, more = display_range(array)
    named = bool(labels) and array.ndim == 2 and array.dtype.kind in "ui" and high > 1
    notes.append("each number has its own colour" if named else more)
    meta = {"type": source, "low": low, "high": high, "note": "; ".join(n for n in notes if n), "labels": named,
            "bool": array.dtype.kind == "b"}
    if array.ndim == 3 and array.shape[2] == 4:
        meta["alpha"] = full_alpha(array)
    if not all(v is None for v in (lut, range, unit, steps, reverse)):
        from fullseye_view_colours import settings
        meta["colours"] = settings(array, lut, range, unit, steps, reverse)
        if meta["colours"]:
            meta["labels"], meta["note"] = False, "; ".join(n for n in notes[:-1] if n)
    if path:
        meta["path"] = path
        try:
            facts = os.stat(path)
            meta["stamp"] = [facts.st_size, facts.st_mtime_ns]   # is it still the same file when the window is a source later?
        except OSError:
            pass
    return {"kind": "picture", "label": "", "meta": meta, "arrays": [_wire(array)]}
