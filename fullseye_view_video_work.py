# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Decoding and processing outside of the window: small helper processes that can be ended at any moment. No Qt.

A decoder that seeks in a 4K film or a slow filter cannot be interrupted from Python, and much of it holds the interpreter. In a thread of
the viewer it would stop all windows. So a helper does it: :class:`Remote` starts ``python fullseye_view_video_work.py``, sends one JSON line per
request and gets one back; pictures go through shared memory that the viewer owns. Ending is ``kill``. A film that crashes the decoder takes
only the helper with it. :class:`Local` answers the same requests in the calling thread: for arrays that are in memory anyway and for Python
functions as processing.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading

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
    if first.in_sort not in ("image", "region", "color", "any"):
        raise ValueError("%s takes %s and not single pictures" % (first.name, first.in_sort))
    colour = first.in_sort == "color"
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

    def _shown(self, what, array, ask, low, high):
        parts, arrays = [], []
        if ask.get("full"):
            parts.append([what, "full"])
            arrays.append(array)
        for size in ask.get("sizes") or []:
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
        reply, arrays = self._shown("result", picture, ask, low, high)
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
                    x, y, width, height = ask["area"]
                    frame = frame[y:y + height, x:x + width]
                if say:
                    say({"progress": i + 1, "of": count})
                yield n, frame, low, high
        lengths = [max(10, round(1000 * float((times[n + 1] if n + 1 < len(times) else self.reader.duration) - times[n]))) for n in range(first, last + 1)]
        write_moving(path, pictures(), lengths, count)
        return {"saved": path}, []

    def block(self, name):
        if name not in self.blocks:
            self.blocks[name] = _attach(name)
        return self.blocks[name]


def write_moving(path, pictures, lengths, count):
    """GIF, WebP, TIFF, NPY, MP4 or AVI; a name with ``%04d`` gives one picture file per frame. Completely or not at all (single files)."""
    from PIL import Image
    ext = os.path.splitext(path)[1].lower()
    if "%" in os.path.basename(path):
        for n, frame, low, high in pictures:
            Image.fromarray(src.eight_bit(frame, low, high)).save(path % n)
        return
    part = path + ".part" + ext
    try:
        if ext in (".gif", ".webp", ".tif", ".tiff"):
            images = (Image.fromarray(src.eight_bit(f, low, high)).convert("RGB") for _n, f, low, high in pictures)
            more = {} if ext in (".tif", ".tiff") else {"duration": lengths if count > 1 else lengths[0], "loop": 0}
            next(images).save(part, save_all=True, append_images=images, **more)
        elif ext == ".npy":
            stack = None
            for i, (_n, frame, _low, _high) in enumerate(pictures):
                if stack is None:
                    stack = np.lib.format.open_memmap(part, "w+", frame.dtype, (count, *frame.shape))
                stack[i] = frame
            stack.flush()
            del stack
        elif ext in (".mp4", ".avi"):
            cv2, film = src._cv2(), None
            if cv2 is None:
                raise ValueError("writing %s needs OpenCV (pip install opencv-python-headless); .gif, .webp, .tif and .npy work without it" % ext)
            for _n, frame, low, high in pictures:
                shown = src.eight_bit(frame, low, high)
                shown = cv2.cvtColor(shown, cv2.COLOR_GRAY2BGR if shown.ndim == 2 else cv2.COLOR_RGB2BGR)
                shown = shown[:shown.shape[0] // 2 * 2, :shown.shape[1] // 2 * 2]
                if film is None:
                    film = cv2.VideoWriter(part, cv2.VideoWriter_fourcc(*("mp4v" if ext == ".mp4" else "MJPG")), 1000.0 * count / sum(lengths),
                                           (shown.shape[1], shown.shape[0]))
                    if not film.isOpened():
                        raise ValueError("OpenCV cannot write %s here" % ext)
                film.write(shown)
            film.release()
        else:
            raise ValueError("%s is not a format for a sequence: use .gif, .webp, .tif, .npy, .mp4, .avi or a name with %%04d and .png" % (ext or path))
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.unlink(part)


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
