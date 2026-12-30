# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Decoding and processing outside of the window: small helper processes that can be ended at any moment. No Qt.

A decoder that seeks in a 4K film or a slow filter cannot be interrupted from Python, and much of it holds the interpreter. In a thread of
the viewer it would stop all windows. So a helper does it: :class:`Remote` starts ``python fullseye_view_video_work.py``, sends one JSON line per
request and gets one back; pictures go through shared memory that the viewer owns. Ending is ``kill``. A film that crashes the decoder takes
only the helper with it. :class:`Local` answers the same requests in the calling thread: for arrays that are in memory anyway and for Python
functions as processing.
"""
from __future__ import annotations

import io
import json
import math
import os
import queue
import re
import struct
import subprocess
import sys
from defs_io import _open_temporary
import threading
import zlib

import numpy as np

import fullseye_view_video_source as src


class HostGone(RuntimeError):
    """The helper process has ended."""


# --------------------------------------------------------------------------- #
# processing
# --------------------------------------------------------------------------- #
def parse_steps(text):
    """``"gaussian a=0.3 | threshold a=0.5"`` as ``[["gaussian", 0.3, 0.5], ["threshold", 0.5, 0.5]]``. Lists of names or (name, a, b) pass."""
    right = 'a processing is written like "gaussian a=0.3 b=0.5" or "gaussian | threshold a=0.4" (a and b from 0 to 1)'
    if text is None or text == "" or text == []:
        return []
    parts = [p for p in text.replace("\n", "|").split("|")] if isinstance(text, str) else list(text)
    steps = []
    for part in parts:
        if not isinstance(part, str):
            try:
                part = list(part)
                name, a, b = str(part[0]), float(part[1]) if len(part) > 1 else 0.5, float(part[2]) if len(part) > 2 else 0.5
            except (TypeError, ValueError, IndexError):
                raise ValueError(right) from None
        else:
            words = part.replace(",", " ").split()
            if not words:
                raise ValueError(right)
            name, a, b = words[0], 0.5, 0.5
            for word in words[1:]:
                key, _sign, number = word.partition("=")
                try:
                    a, b = (float(number), b) if key == "a" else (a, float(number)) if key == "b" else (float("nan"), b)
                except ValueError:
                    raise ValueError(right) from None
                if key not in ("a", "b"):
                    raise ValueError("%r is not known here: %s" % (word, right))
        if not (0 <= a <= 1 and 0 <= b <= 1):
            raise ValueError("a and b of %s go from 0 to 1" % name)
        steps.append([name, a, b])
    return steps


def steps_text(steps):
    return " | ".join(name + "".join(" %s=%g" % (k, v) for k, v in (("a", a), ("b", b)) if v != 0.5) for name, a, b in steps)


def run_steps(frame, steps):
    """The steps on one frame, with the same input as the command line gives: float64 0..1, grey or RGB as the first operator wants it."""
    import fullseye
    first = None
    for name, _a, _b in steps:
        op = fullseye.find_op(name)
        if op is None:
            near = getattr(fullseye, "near_op_names", None)
            near = near(name) if near else []
            raise ValueError("there is no operation %r%s" % (name, near and ": did you mean %s?" % ", ".join(near) or ""))
        first = first or op
    if first.in_kind not in ("image", "region", "color", "any"):
        raise ValueError("%s takes %s and not single pictures" % (first.name, first.in_kind))
    colour = first.in_kind == "color"
    value = frame[..., :3] if frame.ndim == 3 else np.repeat(frame[:, :, None], 3, 2) if colour else frame
    value = value if colour else src.grey(value)
    if value.dtype.kind in "ui":
        value = np.true_divide(value, float(np.iinfo(value.dtype).max), dtype=np.float64)
    value = np.ascontiguousarray(value, np.float64)
    fast = src._cv2() is not None                                # the same numbers, computed several times faster
    if len(steps) == 1:
        return fullseye.apply(value, steps[0][0], steps[0][1], steps[0][2], on_error="raise", fast=fast)
    return fullseye.run_pipeline(value, [tuple(s) for s in steps], on_error="raise", fast=fast)


def as_result(value, frame):
    """``(picture or None, number or None, words)`` of what a processing has returned."""
    if isinstance(value, dict) and "cs" in value:                # contours: drawn as lines, as the command line does
        from PIL import Image, ImageDraw
        height, width = value.get("shape", frame.shape[:2])
        canvas = Image.new("L", (int(width), int(height)))
        pen = ImageDraw.Draw(canvas)
        for line in value["cs"]:
            points = [(float(x), float(y)) for y, x in np.asarray(line, np.float64).reshape(-1, 2)]
            pen.line(points, fill=255) if len(points) > 1 else pen.point(points, fill=255)
        return np.asarray(canvas), None, "%d contours" % len(value["cs"])
    if isinstance(value, (bool, int, float, np.number, np.bool_)) or isinstance(value, np.ndarray) and value.size == 1:
        return None, float(np.asarray(value).reshape(-1)[0]), ""
    array = np.asarray(value) if isinstance(value, (np.ndarray, list, tuple)) else None
    if array is None or array.dtype.kind not in "buif":
        raise ValueError("the processing returns %s, which is neither a picture nor a number" % type(value).__name__)
    if array.ndim == 3 and array.shape[2] == 1:
        array = array[:, :, 0]
    if array.size == 0 or not (array.ndim == 2 or array.ndim == 3 and array.shape[2] in (3, 4)) or min(array.shape[:2]) < 2:
        raise ValueError("the processing returns numbers of the shape %s and no picture" % "x".join(map(str, array.shape)))
    return array, None, ""


# --------------------------------------------------------------------------- #
# the requests
# --------------------------------------------------------------------------- #
class Host:
    """Answers requests. ``handle(request) -> (reply, arrays)``."""

    def __init__(self, reader=None, function=None):
        self.reader, self.function = reader, function
        self.before, self.newest, self.blocks = (None, None), 0, {}

    def close(self):
        if self.reader is not None:
            self.reader.close()
        for block in self.blocks.values():
            _let_go(block)
        self.blocks = {}

    def handle(self, ask, say=None):
        number = ask.get("id", 0)
        return getattr(self, "do_" + ask["do"])(ask, lambda: self.newest > number, say)

    # -- the file --------------------------------------------------------------------- #
    def do_open(self, ask, cancelled, _say):
        if self.reader is None:
            self.reader = src.open_source(ask["source"], True, cancelled)
        one = self.reader
        if one.kind == "uint8":
            low, high = 0.0, 255.0
        else:                                                    # one range for all frames: a range per frame would flicker
            spots = np.unique(np.linspace(0, one.count - 1, min(one.count, 12)).round().astype(int))
            pairs = [src.value_range(one.read(int(n))) for n in spots]
            low, high = min(p[0] for p in pairs), max(p[1] for p in pairs)
        keys = one.keys if one.keys is not None else np.zeros(0, np.int64)
        return {"size": list(one.size), "duration": one.duration, "type": one.kind, "note": one.note, "low": low, "high": high, "reader": one.name,
                "turn": one.turn}, [np.asarray(one.times, np.float64), np.asarray(keys, np.int64)]

    def do_frame(self, ask, cancelled, _say):
        """Frame *n*: its small copies (*sizes*), the numbers of the curves, itself when *full*; *steps*: the result, too."""
        n = ask["n"]
        names = ask.get("curves") or []
        before = None
        if "difference" in names and n > 0:
            before = self.before[1] if self.before[0] == n - 1 else self.reader.read(n - 1, cancelled) if ask.get("before") else None
        frame = self.reader.read(n, cancelled)
        reply, arrays = self._shown("original", frame, ask, ask["low"], ask["high"])
        values = {}
        if "mean" in names:
            values["mean"] = src.mean_grey(frame)
        if before is not None:
            values["difference"] = src.difference(frame, before)
        if "objects" in names and not ask.get("steps") and not ask.get("later"):
            values["objects"] = src.objects(frame, ask["low"], ask["high"])
        self.before = (n, frame)
        if ask.get("to"):
            part = np.ascontiguousarray(frame if not ask.get("reduce") else src.resized(frame, ask["reduce"]))
            if part.nbytes > ask["to"]["bytes"]:
                raise ValueError("frame %d is larger than the first one" % n)
            np.ndarray(part.shape, part.dtype, buffer=self.block(ask["to"]["name"]).buf)[...] = part
            reply["slot"] = {"name": ask["to"]["name"], "dtype": part.dtype.str, "shape": list(part.shape)}
        if ask.get("steps"):
            more, extra = self._processed(frame, ask)
            values.update(more.pop("values"))
            reply["parts"] += more.pop("parts")
            reply.update(more)
            arrays += extra
        reply["values"], reply["passed"] = values, list(self.reader.passed)
        return reply, arrays

    def _shown(self, what, array, ask, low, high, sizes=None):
        parts, arrays = [], []
        if ask.get("full"):
            parts.append([what, "full"])
            arrays.append(array)
        for size in ask.get("sizes") or [] if sizes is None else sizes:
            parts.append([what, "level"])
            arrays.append(np.ascontiguousarray(src.eight_bit(src.resized(array, size), low, high)))
        return {"parts": parts, "shape_" + what: list(array.shape)}, arrays

    # -- the processing --------------------------------------------------------------- #
    def do_apply(self, ask, _cancelled, _say):
        slot = ask["slot"]
        frame = np.ndarray(slot["shape"], np.dtype(slot["dtype"]), buffer=self.block(slot["name"]).buf)
        return self._processed(frame, ask)

    def _processed(self, frame, ask):
        """The result of *frame*. What goes wrong belongs to this frame: it is told and the next one is tried."""
        names = ask.get("curves") or []
        try:
            if self.function is not None:
                value = self.function(np.array(frame))
            else:
                value = run_steps(frame, ask["steps"])
            picture, number, words = as_result(value, frame)
        except Exception as exc:                                 # noqa: BLE001 - the reason is shown in the window
            return {"parts": [], "values": {}, "failed": str(exc).strip().split("\n")[0][:300] or type(exc).__name__}, []
        if picture is None:
            return {"parts": [], "values": {"value": number}, "number": number}, []
        low, high = src.value_range(picture)
        if ask.get("range") and (low, high) not in ((0.0, 1.0), (0.0, 255.0)):
            low, high = min(low, ask["range"][0]), max(high, ask["range"][1])
        sizes, (tall, broad) = ask.get("sizes") or [], picture.shape[:2]
        if picture.shape[:2] != frame.shape[:2] and sizes:       # another size: the copies as large as the result lies over the original
            sizes = [tuple(max(1, round(v)) for v in src._fitted(size, picture.shape)[2:]) for size in sizes]
            sizes = ([(broad, tall)] if ask.get("full") else []) + [s for s in sizes if s[0] < broad or s[1] < tall or not ask.get("full")]
        reply, arrays = self._shown("result", picture, ask, low, high, sizes)
        values = {"result": src.mean_grey(picture)} if "result" in names else {}
        if "objects" in names:
            values["objects"] = src.objects(picture, low, high)
        return {**reply, "values": values, "range": [low, high], "words": words, "type_result": str(picture.dtype)}, arrays

    def do_warm(self, ask, _cancelled, _say):
        """Load what the processing needs before the first frame waits for it."""
        if self.function is None and ask.get("steps"):
            self._processed(np.zeros((16, 16), np.uint8), ask)
        return {}, []

    # -- a part of the sequence as a file ---------------------------------------------- #
    def do_export(self, ask, cancelled, say):
        first, last, path = ask["first"], ask["last"], ask["path"]
        times, count = self.reader.times, last - first + 1

        def pictures():
            for i, n in enumerate(range(first, last + 1)):
                if cancelled():
                    raise src.Cancelled
                frame, low, high = self.reader.read(n, cancelled), ask["low"], ask["high"]
                if ask.get("steps"):
                    frame, number, _words = as_result(self.function(np.array(frame)) if self.function else run_steps(frame, ask["steps"]), frame)
                    if frame is None:
                        raise ValueError("the processing returns a number (%g) and no picture: save the curve as .csv" % number)
                    low, high = src.value_range(frame)
                if ask.get("area"):
                    frame = frame[src._part_under(self.reader.size, frame.shape, ask["area"])]
                if say:
                    say({"progress": i + 1, "of": count})
                yield n, frame, low, high
        end = float(times[last + 1] if last + 1 < len(times) else self.reader.duration)
        note = write_moving(path, pictures(), np.append(times[first:last + 1], end) - times[first])
        return {"saved": path, "note": note}, []

    def block(self, name):
        if name not in self.blocks:
            self.blocks[name] = _attach(name)
        return self.blocks[name]


NUMBERED = re.compile(r"%(0?\d*)d")                              # name_%04d.png: one file per frame


def write_moving(path, pictures, starts):
    """GIF, WebP, TIFF, NPY, MP4 or AVI; a name with ``%04d`` gives one picture file per frame. *starts*: seconds at which each frame begins, from 0,
    and the end of the last one. NPY keeps the numbers as they are, TIFF, too, but float with 32 bits. Everything is written beside its place first: what stood there before is
    replaced only when all of it is complete. Returns a note for the person, mostly empty."""
    folder, name = os.path.split(path)
    ext, parts, note = os.path.splitext(name)[1].lower(), [], ""

    def part():
        handle, new = _open_temporary(prefix=".fullseye-", suffix=ext, dir=folder or ".")
        os.close(handle)
        parts.append(new)
        return new
    try:
        if NUMBERED.search(name):
            targets = []
            for n, frame, low, high in pictures:
                data = _picture_bytes(frame, ext, low, high)
                targets.append(os.path.join(folder, NUMBERED.sub(lambda m: ("%" + m[1] + "d") % n, name, count=1)))
                with open(part(), "wb") as file:
                    file.write(data)
        else:
            targets = [path]
            if ext in (".gif", ".webp"):
                note = _write_animation(part(), pictures, starts, 10 if ext == ".gif" else 1)
            elif ext in (".tif", ".tiff"):
                note = _write_pages(part, pictures, len(starts) - 1)
            elif ext == ".npy":
                _write_stack(part(), part, pictures, len(starts) - 1)
            elif ext in (".mp4", ".avi"):
                _write_film(part(), pictures, np.asarray(starts, np.float64), ext)
            else:
                raise ValueError("%s is not a format for a sequence: use .gif, .webp, .tif, .npy, .mp4, .avi or a name with %%04d and .png" % (ext or path))
            parts[:], unused = parts[-1:], parts[:-1]            # a further part takes the place of the one before
            for old in unused:
                os.unlink(old)
        for new, target in zip(list(parts), targets):
            if os.name != "nt":                                  # a temporary file is private; this one gets the usual rights
                mask = os.umask(0)
                os.umask(mask)
                os.chmod(new, 0o666 & ~mask)
            os.replace(new, target)
            parts.remove(new)
        return note
    finally:
        for new in parts:
            try:
                os.unlink(new)
            except OSError:
                pass


def _write_animation(part, pictures, starts, unit):
    """GIF (*unit* 10 ms) or WebP (1 ms). The beginnings are rounded and not the lengths, so that the error does not grow from frame to frame."""
    from PIL import Image
    count = len(starts) - 1
    rise = np.arange(count + 1)
    ticks = np.maximum.accumulate(np.rint(np.asarray(starts) * 1000 / unit).astype(np.int64) - rise) + rise      # every frame needs one unit
    lengths = [int(v) * unit for v in np.diff(ticks)]
    images = (Image.fromarray(src.eight_bit(f, low, high)).convert("RGB") for _n, f, low, high in pictures)
    next(images).save(part, save_all=True, append_images=images, duration=lengths if count > 1 else lengths[0], loop=0)
    slower = ticks[-1] * unit / 1000 / starts[-1]
    return "" if slower < 1.02 or ticks[-1] * unit / 1000 - starts[-1] < 0.02 else (
        "it plays %.3g times slower: this format holds at most %d pictures per second" % (slower, 1000 // unit))


# -- numbers as they are ------------------------------------------------------------------ #
def _as_type(array, kind, n):
    """*array* as *kind*, or ``ValueError`` when a number would change."""
    if array.dtype != kind and kind.kind == "f" and array.dtype.kind in "ui" and array.size:
        if max(abs(int(array.min())), abs(int(array.max()))) > 2 ** (np.finfo(kind).nmant + 1):
            raise ValueError("frame %d is %s, others are of another type, and no type holds the numbers of both exactly: save them separately" % (n, array.dtype))
    return array.astype(kind, copy=False)


def _write_stack(part, another, pictures, count):
    """An .npy file. When a later frame has a wider type, what is written already is copied into a file of that type."""
    stack, shape = None, None

    def shut():
        stack.flush()
        stack._mmap.close()                                      # Windows neither removes nor replaces a file that is mapped
    try:
        for i, (n, frame, _low, _high) in enumerate(pictures):
            if stack is None:
                shape = frame.shape
                stack = np.lib.format.open_memmap(part, "w+", frame.dtype.newbyteorder("="), (count, *shape))
            if frame.shape != shape:
                raise ValueError("frame %d is %s, the first one %s: an .npy file holds one size" % (
                    n, "x".join(map(str, frame.shape)), "x".join(map(str, shape))))
            both = np.result_type(stack.dtype, frame.dtype)
            if both != stack.dtype:
                old, part = stack, another()
                stack = np.lib.format.open_memmap(part, "w+", both, old.shape)
                try:
                    for k in range(i):
                        stack[k] = _as_type(old[k], both, n - i + k)
                finally:
                    old._mmap.close()
            stack[i] = _as_type(frame, both, n)
    finally:
        if stack is not None:
            shut()


def _page(array):
    """*array* in the type in which most programs can read a TIFF page: float as 32 bits as long as nothing gets infinite, 64 bit whole numbers as 32
    bits when they fit. Everything else as it is."""
    if array.dtype.kind == "f" and array.dtype != np.float32:
        with np.errstate(over="ignore"):
            short = array.astype(np.float32)
        return short if np.array_equal(np.isfinite(short), np.isfinite(array)) else array
    if array.dtype.kind in "ui" and array.dtype.itemsize == 8 and array.size and array.min() >= -1 << 31 and array.max() < 1 << 31:
        return array.astype(np.int32)
    return array


def _write_pages(another, pictures, count):
    """A TIFF with one page per frame. All pages get one type: other programs take pages of different types for different pictures."""
    part, rounded = another(), []

    def pages():
        for _n, frame, _low, _high in pictures:
            page = _page(frame)
            if not rounded and page.dtype == np.float32 and frame.dtype.itemsize > 4 and not np.array_equal(page, frame, equal_nan=True):
                rounded.append("rounded to float32; .npy keeps every digit")
            yield page
    with open(part, "wb") as file:
        found = _write_tiff(file, pages(), count)
    kinds = {kind for _at, kind, _shape in found}
    if len(kinds) > 1:
        both = np.result_type(*kinds)

        def again():
            with open(part, "rb") as file:
                for n, (at, kind, shape) in enumerate(found):
                    file.seek(at)
                    if kind == bool and len(shape) == 2:
                        rows = np.frombuffer(file.read(shape[0] * ((shape[1] + 7) // 8)), np.uint8).reshape(shape[0], -1)
                        array = np.unpackbits(rows, axis=1, count=shape[1]).astype(bool)
                    else:
                        array = np.frombuffer(file.read(math.prod(shape) * kind.itemsize), kind.newbyteorder("<")).reshape(shape)
                    yield _as_type(array, both, n)
        with open(another(), "wb") as file:
            _write_tiff(file, again(), count)
    return "".join(rounded)


def _write_tiff(file, pages, count=1):
    """Write *pages* (height, width) or (height, width, 3 or 4) of any number type into *file*, uncompressed, every number as it is; bool: one bit per
    pixel. Pillow writes neither 16 bit colour nor float64. Returns ``[(place of the numbers, type, shape)]``."""
    found, link, big, at = [], None, False, 0

    def put(data):
        nonlocal at
        file.write(data)
        at += len(data)
    for array in pages:
        kind = np.dtype(np.float64) if array.dtype.kind == "f" and array.dtype.itemsize > 8 else array.dtype.newbyteorder("=")
        if link is None:
            big = count * (array.size * kind.itemsize + 1024) >= 1 << 32
            put(struct.pack("<2sHHHQ", b"II", 43, 8, 0, 16) if big else struct.pack("<2sHI", b"II", 42, 8))
            link = at - (8 if big else 4)                        # where the place of the next page is written
        height, width, depth = *array.shape[:2], array.shape[2] if array.ndim == 3 else 1
        if kind == bool and depth == 1:
            data, bits, sign = np.packbits(array, axis=1), 1, 1
        else:                                                    # bool with colours: 0 or 1 in 8 bits
            data, bits = np.ascontiguousarray(array, kind.newbyteorder("<")), 8 * kind.itemsize
            sign = {"f": 3, "i": 2}.get(kind.kind, 1)
        put(b"\0" * (-at % 16))
        found.append((at, kind, array.shape))
        put(memoryview(data).cast("B") if data.size else b"")
        long = "Q" if big else "I"
        tags = [(256, "I", [width]), (257, "I", [height]), (258, "H", [bits] * depth), (259, "H", [1]), (262, "H", [2 if depth > 1 else 1]),
                (273, long, [found[-1][0]]), (277, "H", [depth]), (278, "I", [height]), (279, long, [data.nbytes]), (284, "H", [1])]
        tags += [(338, "H", [2])] if depth == 4 else []          # the fourth channel is transparency, not multiplied into the colours
        tags += [(339, "H", [sign] * depth)]
        put(b"\0" * (-at % 16))
        room, more, rows = 8 if big else 4, b"", b""
        size = (8 if big else 2) + len(tags) * (20 if big else 12) + room
        for number, code, values in tags:
            packed = struct.pack("<%d%s" % (len(values), code), *values)
            if len(packed) > room:
                packed, more = struct.pack("<" + long, at + size + len(more)), more + packed
            rows += struct.pack("<HH" + long, number, {"H": 3, "I": 4, "Q": 16}[code], len(values)) + packed.ljust(room, b"\0")
        here = file.tell()
        file.seek(here - at + link)
        file.write(struct.pack("<" + long, at))
        file.seek(here)
        link = at + size - room
        put(struct.pack("<Q" if big else "<H", len(tags)) + rows + b"\0" * room + more)
    return found


def _png_of_16_bits(array):
    """A PNG of 16 bit colour (with transparency), which Pillow cannot write."""
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    height, width, depth = array.shape
    rows = np.ascontiguousarray(array, ">u2").reshape(height, -1).view(np.uint8)
    lines = np.concatenate((np.zeros((height, 1), np.uint8), rows), 1)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 16, {3: 2, 4: 6}[depth], 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(lines.tobytes(), 3)) + chunk(b"IEND", b""))


def _picture_bytes(array, ext, low, high):
    """One picture as a file. TIFF keeps every number (float with 32 bits); PNG keeps 8 and 16 bit; everything else is drawn in 8 bits, *low* black and *high* white."""
    from PIL import Image
    kind = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".tif": "TIFF", ".tiff": "TIFF", ".bmp": "BMP", ".webp": "WEBP"}.get(ext)
    if kind is None:
        raise ValueError("%s is not a format for saving a frame: use .png, .tif, .jpg, .bmp, .webp; .csv or .svg for the curve; .gif, .mp4, .npy for a part"
                         % (ext or "a name without ending"))
    array, space = np.ascontiguousarray(array), io.BytesIO()
    if kind == "TIFF":
        _write_tiff(space, [_page(array)])
        return space.getvalue()
    if kind == "PNG" and array.dtype == np.uint16 and array.ndim == 3:
        return _png_of_16_bits(array)
    if array.ndim == 2 and array.dtype == np.uint16 and kind == "PNG":
        image = Image.fromarray(array.astype(np.uint16, copy=False))
    else:
        image = Image.fromarray(array if array.dtype == np.uint8 and kind in ("PNG", "WEBP") else src.eight_bit(array, low, high))
    image.save(space, kind, **{"JPEG": {"quality": 95}, "WEBP": {"lossless": True}, "PNG": {"compress_level": 3}}.get(kind, {}))
    return space.getvalue()


# -- films -------------------------------------------------------------------------------- #
def _write_film(part, pictures, starts, ext):
    """MP4 or AVI through OpenCV, which writes one constant rate. An MP4 then gets the true times into its table; an AVI cannot hold them."""
    cv2, film, size, count = src._cv2(), None, None, len(starts) - 1
    if cv2 is None:
        raise ValueError("writing %s needs OpenCV (pip install opencv-python-headless); .gif, .webp, .tif and .npy work without it" % ext)
    rate, steps = count / float(starts[-1]), np.diff(starts)
    if ext == ".avi" and np.abs(starts - np.arange(count + 1) / rate).max() > 0.0021 + 0.02 * float(np.median(steps)):
        raise ValueError("an .avi film has one constant rate, and these frames stay for %.4g to %.4g seconds: save it as .mp4, .webp or .gif, which "
                         "keep the times" % (steps.min(), steps.max()))
    if ext == ".mp4":                                            # OpenCV cannot write every rate; the table is written anew below anyway
        rate = min(max(rate, 1.0), 1000.0)
    try:
        for n, frame, low, high in pictures:
            shown = src.eight_bit(frame, low, high)
            shown = cv2.cvtColor(shown, cv2.COLOR_GRAY2BGR if shown.ndim == 2 else cv2.COLOR_RGB2BGR)
            shown = shown[:shown.shape[0] // 2 * 2, :shown.shape[1] // 2 * 2]
            if film is None:
                size, code = (shown.shape[1], shown.shape[0]), cv2.VideoWriter_fourcc(*("mp4v" if ext == ".mp4" else "MJPG"))
                film = cv2.VideoWriter(part, code, rate, size)
                if not film.isOpened() and ext == ".mp4":
                    film = cv2.VideoWriter(part, code, float(round(rate)), size)
                if not film.isOpened():
                    raise ValueError("OpenCV cannot write %s here" % ext)
            if (shown.shape[1], shown.shape[0]) != size:         # OpenCV would leave it out without a word
                raise ValueError("frame %d has %d x %d pixels, the first one %d x %d: a film holds one size" % (n, shown.shape[1], shown.shape[0], *size))
            film.write(np.ascontiguousarray(shown))
    finally:
        if film is not None:
            film.release()

    def true():
        found = src.mp4_index(part)
        return found is not None and len(found["times"]) == count and np.abs(np.append(found["times"], found["duration"]) - starts).max() < 0.0005
    if ext == ".mp4" and not true():
        _set_times(part, starts)
        if not true():
            raise ValueError("this OpenCV writes an .mp4 whose times cannot be set: save it as .webp or .gif, which keep the times")


def _set_times(path, starts):
    """Write the beginnings of the frames (and the end) into the table of an MP4 that OpenCV has just written. Nothing happens when the file is built
    in another way than expected: the caller looks at the result."""
    table, whole = src._movie_table(path), os.path.getsize(path)
    if table is None:
        return
    place = whole - len(table) - 8
    with open(path, "rb") as file:
        file.seek(max(0, place))
        if file.read(8) != struct.pack(">I4s", len(table) + 8, b"moov"):      # not at the end: the pictures after it would move
            return
    longest = float(np.diff(starts).max())
    for scale in [s for s in (1000, 30000, 24000, 60000, 90000, 1000000) if longest * s < 1 << 31]:      # units per second: the first one that hits
        ticks = np.rint(starts * scale).astype(np.int64)         # every time, else the finest
        if np.abs(starts * scale - ticks).max() < 1e-3:
            break
    else:
        if longest * 1000 >= 1 << 31:
            return
    steps, movie = np.diff(ticks), src._child(table, (0, len(table)), b"mvhd")
    if steps.min() < 1 or movie is None or table[movie[0]] != 0:
        return
    runs = np.flatnonzero(np.diff(steps, prepend=-1))            # equal lengths one after the other are one line
    lines = np.stack([np.diff(np.append(runs, len(steps))), steps[runs]], 1).astype(">u4").tobytes()
    lasts = min((1 << 32) - 1, round(float(starts[-1]) * struct.unpack_from(">I", table, movie[0] + 12)[0]))      # in units of the whole film

    def box(name, data):
        return struct.pack(">I4s", len(data) + 8, name) + data

    def anew(a, b):
        parts = []
        for name, start, end in src._boxes(table, a, b):
            data = table[start:end]
            if name in (b"trak", b"mdia", b"minf", b"stbl"):
                data = anew(start, end)
            elif name == b"edts":                                # says from where to where to play: all of it
                continue
            elif name == b"ctts":                                # frames in another order than shown: not what this writer makes
                raise ValueError("the film is built in an unexpected way")
            elif name == b"stts":
                data = data[:4] + struct.pack(">I", len(runs)) + lines
            elif name == b"mdhd" and data[0] == 0:               # with room for 64 bits
                made, changed = struct.unpack_from(">II", data, 4)
                data = b"\x01" + data[1:4] + struct.pack(">QQIQ", made, changed, scale, int(ticks[-1])) + data[20:24]
            elif name in (b"mvhd", b"tkhd") and data[0] == 0:
                at = 16 if name == b"mvhd" else 20
                data = data[:at] + struct.pack(">I", lasts) + data[at + 4:]
            parts.append(box(name, data))
        return b"".join(parts)
    new = box(b"moov", anew(0, len(table)))
    with open(path, "r+b") as file:
        file.seek(place)
        file.write(new)
        file.truncate()


# --------------------------------------------------------------------------- #
# shared memory
# --------------------------------------------------------------------------- #
def _attach(name):
    """A block of the viewer. Only the viewer removes it: Python before 3.13 would do that at the end of the helper, too."""
    from multiprocessing import shared_memory
    if sys.version_info >= (3, 13):
        return shared_memory.SharedMemory(name, track=False)
    from multiprocessing import resource_tracker
    keep, resource_tracker.register = resource_tracker.register, lambda *_a: None
    try:
        return shared_memory.SharedMemory(name)
    finally:
        resource_tracker.register = keep


def _let_go(block, remove=False):
    for step in (block.close, block.unlink) if remove else (block.close,):
        try:
            step()
        except (OSError, BufferError):
            pass


def new_block(size):
    from multiprocessing import shared_memory
    return shared_memory.SharedMemory(create=True, size=max(1, int(size)))


# --------------------------------------------------------------------------- #
# both ends
# --------------------------------------------------------------------------- #
class Local:
    """The requests answered in the calling thread."""

    def __init__(self, reader=None, function=None):
        self.host, self.number = Host(reader, function), 0

    def ask(self, request, progress=None):
        self.number += 1
        return self.host.handle({**request, "id": self.number}, progress)

    def cancel(self):
        self.host.newest = self.number + 1

    def kill(self):
        self.cancel()

    def close(self):
        self.host.close()


class Remote:
    """The requests answered by a helper process."""

    def __init__(self, calm=False):
        flags = {"creationflags": 0x08000000 | (0x4000 if calm else 0)} if os.name == "nt" else {}
        words = [sys.executable, os.path.abspath(__file__)] + (["calm"] if calm else [])
        self.process = subprocess.Popen(words, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        env={**os.environ, "FULLSEYE_VIDEO_CHILD": "1"}, **flags)
        self.number, self.out, self.gone, self.sending = 0, None, False, threading.Lock()

    def _send(self, message):
        try:
            with self.sending:
                self.process.stdin.write(json.dumps(message).encode("utf-8") + b"\n")
                self.process.stdin.flush()
        except (OSError, ValueError):
            raise HostGone("the helper process has ended") from None

    def _answer(self, progress):
        while True:
            line = self.process.stdout.readline()
            if not line:
                raise HostGone("the helper process has ended (code %s)" % self.process.poll())
            reply = json.loads(line)
            if "progress" not in reply:
                return reply
            if progress:
                progress(reply)

    def ask(self, request, progress=None):
        """``(reply, arrays)``; the arrays belong to the caller."""
        self.number += 1
        self._send({**request, "id": self.number, "out": self.out and [self.out.name, self.out.size]})
        reply = self._answer(progress)
        if "need" in reply:
            if self.out is not None:
                _let_go(self.out, True)
            self.out = new_block(reply["need"] * 5 // 4)
            self._send({"do": "again", "id": self.number, "out": [self.out.name, self.out.size]})
            reply = self._answer(progress)
        if reply.get("cancelled"):
            raise src.Cancelled
        if "error" in reply:
            raise ValueError(reply["error"])
        arrays, at = [], 0
        for kind, shape in reply.pop("arrays"):
            view = np.ndarray(shape, np.dtype(kind), buffer=self.out.buf, offset=at)
            arrays.append(view.copy())
            at += (view.nbytes + 63) // 64 * 64
            del view
        return reply, arrays

    def cancel(self):
        try:
            self._send({"cancel": self.number + 1})
        except HostGone:
            pass

    def kill(self):
        """At once, whatever it does; a thread that waits for its answer gets :class:`HostGone`."""
        self.gone = True
        self.process.kill()

    def close(self):
        self.kill()
        self.process.wait()
        for end in (self.process.stdin, self.process.stdout):
            try:
                end.close()
            except OSError:
                pass
        if self.out is not None:
            _let_go(self.out, True)
            self.out = None


def main():
    # The requests come through a copy: on Windows a library that looks at the standard input while it is loaded
    # waits for the thread below, which reads there, until the next request arrives.
    requests = os.fdopen(os.dup(0), "rb")
    nothing = os.open(os.devnull, os.O_RDONLY)
    os.dup2(nothing, 0)
    os.close(nothing)
    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)                                                # whatever a library prints must not get between the answers
    if "calm" in sys.argv[1:] and hasattr(os, "nice"):
        os.nice(10)
    host, tasks = Host(), queue.SimpleQueue()

    def listen():
        for line in requests:
            message = json.loads(line)
            if "cancel" in message:
                host.newest = max(host.newest, message["cancel"])
            else:
                tasks.put(message)
        os._exit(0)                                              # the viewer is gone
    threading.Thread(target=listen, daemon=True).start()

    def say(message):
        out.write(json.dumps(message).encode("utf-8") + b"\n")
        out.flush()
    kept = ({}, [])
    while True:
        ask = tasks.get()
        try:
            if ask["do"] != "again":
                kept = host.handle(ask, say)
            reply, arrays = kept
            need = sum((a.nbytes + 63) // 64 * 64 for a in arrays)
            if need > (ask["out"][1] if ask.get("out") else 0):
                say({"need": need})
                continue
            if arrays:
                block, at = _attach(ask["out"][0]), 0
                for array in arrays:
                    np.ndarray(array.shape, array.dtype, buffer=block.buf, offset=at)[...] = array
                    at += (array.nbytes + 63) // 64 * 64
                _let_go(block)
            say({**reply, "arrays": [[a.dtype.str, list(a.shape)] for a in arrays]})
        except src.Cancelled:
            say({"cancelled": True})
        except Exception as exc:                                 # noqa: BLE001 - one bad frame must not end the helper
            say({"error": str(exc).strip()[:600] or type(exc).__name__})


if __name__ == "__main__":
    main()
