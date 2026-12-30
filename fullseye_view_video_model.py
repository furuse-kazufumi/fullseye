# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The moving picture of a viewer window without the window: what it shows, what can be done with it, how it is saved. No Qt.

:func:`pack` turns a file, a folder, a list of files or an array into the message for the window. :class:`Model` holds everything that the
window shows, and everything the mouse can do is a method here (or a line of text for :meth:`Model.command`), so that a command or an AI
model can do it, too. The one who shows it calls :meth:`Model.tick` often and draws ``Model.frame``. How frames are computed in time is
written in ``fullseye_view_video_engine``.
"""
from __future__ import annotations

from _data_kind import _kind_keywords

import csv
import io
import json
import math
import os
import re
from defs_io import _open_temporary
import threading
import time

import numpy as np

from fullseye_view_kinds import _name_to_read

from argcheck import finite_numbers as _numbers
import fullseye_view_video_source as src
import fullseye_view_video_work as work
from fullseye_view_video_engine import Engine, Frame

SPEEDS = (0.1, 0.25, 0.5, 1.0, 1.5, 2.0, 4.0, 8.0)
SHOWS = ("both", "original", "result")
QUALITIES = ("full", "fast")
#: Curve -> words: what the number is.
CURVES = {"mean": "mean grey", "result": "mean grey of the result", "objects": "number of objects", "difference": "difference from the previous frame",
          "value": "number that the processing returns"}
SETTINGS = ("curve", "speed", "play", "frame", "loop", "marks", "show", "quality")
OPTIONS = ("op", "rate", "times") + SETTINGS
MESSAGE_BYTES = 1 << 30                                          # as in fullseye_view


# --------------------------------------------------------------------------- #
# the message for the window
# --------------------------------------------------------------------------- #
def _options(video):
    if video is None or isinstance(video, bool):
        return {}
    if isinstance(video, str):
        return {"op": video}
    if not isinstance(video, dict):
        raise ValueError('video is a dict such as {"op": "gaussian a=0.3", "curve": "mean"}, not %s' % type(video).__name__)
    wrong = [k for k in video if k not in OPTIONS]
    if wrong:
        raise ValueError("video does not know %r: use %s" % (wrong[0], ", ".join(OPTIONS)))
    return {k: v for k, v in video.items() if v is not None}


def _source(value, asked):
    """What *value* is as a sequence: a source for ``open_source``, an array, or ``None`` when it is something else. *asked*: the caller has said
    that it is one, so a wrong thing is an error with a reason."""
    if isinstance(value, np.ndarray):
        return src.stack_shape(value) if asked or value.ndim == 4 and value.shape[0] > 1 else None
    if isinstance(value, (list, tuple)) and len(value):
        if all(isinstance(v, (str, os.PathLike)) for v in value):
            return {"sort": "files", "paths": src.files_of(value)} if len(value) > 1 or asked else None
        if asked and all(isinstance(v, np.ndarray) for v in value):
            shapes = sorted({"x".join(map(str, v.shape)) for v in value})
            if len(shapes) > 1:
                raise ValueError("the pictures of a sequence need one size, these have %s" % ", ".join(shapes[:4]))
            return src.stack_shape(np.stack(value))
    if not isinstance(value, (str, os.PathLike)):
        if asked:
            raise ValueError("a %s is no sequence of pictures: give a video file, a folder, a pattern such as shots/*.png, a list of files or an array "
                             "(time, height, width, channels)" % type(value).__name__)
        return None
    path = _name_to_read(os.path.abspath(os.path.expanduser(os.fspath(value))))
    ext = os.path.splitext(path)[1].lower()
    if os.path.isdir(path) or src.is_pattern(path):
        return {"sort": "files", "paths": src.files_of(path), "folder": path}
    if ext not in src.VIDEO + src.MOVING + (".npy",) and not asked:
        return None
    if not os.path.isfile(path):
        if ext in src.VIDEO or asked:
            raise FileNotFoundError("no file %s" % path)
        return None
    if ext in src.VIDEO and os.path.getsize(path) == 0:
        raise ValueError("%s is empty (0 bytes): the program that writes it has not finished or has failed" % path)
    if ext not in src.MOVING + (".npy",):
        return {"sort": "video", "path": path}
    try:                                                         # one picture or several?
        if ext == ".npy":
            stack = np.load(path, mmap_mode="r", allow_pickle=False)
            return {"sort": "npy", "path": path} if (asked and src.stack_shape(stack) is not None) or stack.ndim == 4 and stack.shape[0] > 1 else None
        from PIL import Image
        with Image.open(path) as im:
            return {"sort": "moving", "path": path} if asked or src._moving_frames(im)[0] > 1 else None
    except Exception as exc:                                     # noqa: BLE001 - damaged: the kind for pictures says it, unless a sequence was asked for
        if asked:
            raise ValueError("%s cannot be read as a sequence: %s" % (path, exc)) from None
        return None


FILES = src.VIDEO + (".gif", ".apng")


@_kind_keywords(sort="data_kind")
def pack(value, kind=None, data_kind=None, labels=False, append=False, title="", **video):
    """The message for a moving picture (see PANE in ``fullseye_view_service``), or ``None`` when *value* is something else.

    Video files, animated GIF, WebP and PNG, TIFF with several pages, folders, patterns, lists of files and arrays (time, height, width,
    channels) are taken by themselves. An array (time, height, width) could also be a volume: it is taken when the kind is named
    (``kind="video"``) or an option of this kind is given: ``op, rate, times, curve, speed, play, frame, loop, marks, show, quality``."""
    options = _options(video)
    source = _source(value, kind is not None or bool(options))
    if source is None:
        return None
    steps, settings, rate = work.parse_steps(options.get("op")), {k: options[k] for k in SETTINGS if k in options}, options.get("rate")
    Model.check(settings)
    if rate is not None and (isinstance(rate, bool) or not isinstance(rate, (int, float)) or not 0 < rate <= 100000):
        raise ValueError("rate is the number of pictures per second, for example 25, not %r" % (rate,))
    timing = {"rate": rate and float(rate), "times": None if options.get("times") is None else [float(t) for t in options["times"]]}
    meta = {"steps": steps, "note": work.steps_text(steps), **settings}
    if isinstance(source, np.ndarray):
        if source.nbytes > MESSAGE_BYTES:
            raise ValueError("this array has %.1f GB, and a window takes 1 GB: save it with numpy.save(\"stack.npy\", array) and show the file, which is "
                             "read piece by piece" % (source.nbytes / 1e9))
        meta.update(sequence={"sort": "array", **timing}, bool=source.dtype == bool)
        reader, kind = src.ArrayReader(source, rate, timing["times"]), str(source.dtype)
        if source.dtype == bool:
            source = source.astype(np.uint8)
        elif source.dtype.kind == "f" and source.dtype.itemsize > 8:
            source = source.astype(np.float64)
        first = np.ascontiguousarray(source, source.dtype.newbyteorder("<"))
    else:
        source.update({k: v for k, v in timing.items() if v is not None})
        if source["sort"] == "video" and src._guarded():         # the process with the windows opens the file again, by the same rule
            source["strict"] = True
        reader = src.open_source(source, index=False)
        kind = reader.kind
        try:
            frame = reader.read(0)
        finally:
            reader.close()
        factor = min(1.0, 960 / max(frame.shape[:2]))
        first = src.resized(frame, (round(frame.shape[1] * factor), round(frame.shape[0] * factor)))
        first = np.ascontiguousarray(src.eight_bit(first, *src.value_range(frame)))
        meta["sequence"], path = source, source.get("path")
        if path:
            facts = os.stat(path)
            meta.update(path=path, written=[facts.st_size, facts.st_mtime_ns])
        else:
            meta["folder"] = source.get("folder") or os.path.dirname(source["paths"][0])
    meta.update(type=kind, frames=reader.count, duration=reader.duration, size=list(reader.size), exact=reader.exact)
    told = np.frombuffer(json.dumps([steps, settings], default=str).encode("utf-8"), np.uint8)
    # The second array only makes two orders for one film different: the window compares the arrays to see whether a result is a new one.
    return {"kind": "video", "label": "", "meta": meta, "arrays": [first, told]}


# --------------------------------------------------------------------------- #
# times as text
# --------------------------------------------------------------------------- #
def clock_text(seconds, digits=3):
    """1:02.345 or 1:01:02.345"""
    whole, rest = divmod(max(0, int(round(seconds * 10 ** digits))), 10 ** digits)
    text = "%d:%02d:%02d" % (whole // 3600, whole // 60 % 60, whole % 60) if whole >= 3600 else "%d:%02d" % (whole // 60, whole % 60)
    return text + (".%0*d" % (digits, rest) if digits else "")


def seconds_of(text):
    """Seconds meant by ``12.5s``, ``1:02.5`` or ``1:01:02``; ``None`` when it is no time."""
    text = str(text).strip().lower()
    if ":" in text:
        if not re.fullmatch(r"\d+(:\d+){0,1}:\d+(\.\d*)?", text):
            return None
        return sum(float(p) * 60 ** i for i, p in enumerate(reversed(text.split(":"))))
    match = re.fullmatch(r"(\d+(?:\.\d*)?|\.\d+)\s*(?:s|sec|seconds?)", text)
    return float(match[1]) if match else None


# --------------------------------------------------------------------------- #
# the model
# --------------------------------------------------------------------------- #
class Model(Engine):
    """Everything a video window shows and does. *function*: a Python function as the processing (only inside one program, not through the
    service); *changed*: called from any thread when there is something new to draw."""

    def __init__(self, changed=None, function=None):
        self.show, self.marks = "both", {}
        self.mode, self.scale, self.centre, self.panel = "fit", 1.0, None, (640, 360)
        self.window = None                                       # part of the time that the axis shows: (from, to) seconds, None: all
        self.point = None                                        # (x, y) or (x, y, width, height) marked by the person
        self.saving, self.said, self.item = None, [], None
        super().__init__(changed, function)

    # -- content ---------------------------------------------------------------------- #
    @staticmethod
    def check(settings):
        """``ValueError`` when a setting is wrong, before anything is opened."""
        for name, allowed in (("curve", (None, "none", *CURVES)), ("show", SHOWS), ("quality", QUALITIES)):
            if name in settings and settings[name] not in allowed:
                raise ValueError("%s is one of %s, not %r" % (name, ", ".join(str(a) for a in allowed if a), settings[name]))
        if "speed" in settings:
            _speed(settings["speed"])
        if not isinstance(settings.get("marks", []), (dict, list, tuple)):
            raise ValueError("marks is a list of frame numbers or a dict {frame: text}")
        loop = settings.get("loop")
        if loop is not None and (not isinstance(loop, (list, tuple)) or len(loop) != 2):
            raise ValueError("loop is the first and the last frame, for example [100, 250]")

    def load(self, item, keep=True):
        """Show another item of :func:`pack`. With *keep* the zoom, the position in time, the marks and the loop stay where they still make sense."""
        meta, arrays = item["meta"], item["arrays"]
        source = meta.get("sequence")
        if not isinstance(source, dict) or "sort" not in source or not arrays:
            raise ValueError("this is no moving picture: give what pack() of fullseye_view_video_model returns")
        settings, steps, old = {k: meta[k] for k in SETTINGS if k in meta}, work.parse_steps(meta.get("steps")), self.meta
        self.check(settings)
        if self.count and not self.error and keep and meta.get("written") and source == old.get("sequence") and meta["written"] == old.get("written"):
            self.item, self.meta = item, meta                    # another processing of the same file: nothing is opened again
            self.set_process(steps)
            self._settle(settings)
            return
        before = (self.n, self.playing or self.play_later, self.size, self.marks, self.loop, self.looping) if self.count and keep else None
        self.close()
        self._empty()
        self.item, self.meta, self.steps = item, meta, steps
        self.name = os.path.basename(meta.get("path") or meta.get("folder") or "") or "array"
        self.size, self.kind = tuple(int(v) for v in meta["size"]), str(meta.get("type") or "")
        self.count, self.duration = max(1, int(meta["frames"])), max(float(meta["duration"]), 1e-9)
        self.times = np.arange(self.count) * (self.duration / self.count)      # until the file has told the true ones
        self.sure = bool(meta.get("exact")) and source["sort"] != "video"      # then these are the true ones
        if source.get("times") is not None and len(source["times"]) == self.count:
            self.times = np.asarray(source["times"], np.float64) - source["times"][0]
        self.marks, self.loop, self.looping, self.window = {}, None, False, None
        if before is None or before[2] != self.size:
            self.mode, self.centre, self.point = "fit", None, None
        if before is not None:
            self.n, self.play_later = before[0] if before[0] < self.count else 0, before[1]
            self.marks = {n: t for n, t in before[3].items() if n < self.count}
            if before[4] and before[4][1] < self.count:
                self.loop, self.looping = before[4], before[5]
        if self.curve in ("result", "value") and not self.busy():
            self.curve = "mean"
        array = arrays[0] if source["sort"] == "array" else None
        poster = arrays[0]
        if array is not None:
            array = array.astype(bool) if meta.get("bool") else array
            step = max(1, max(self.size) // 960)
            poster = src.eight_bit(array[0][::step, ::step], *src.value_range(array[0]))
        self.frame = Frame(0)                                    # something to see at once; the exact frame follows
        self.frame.levels["original"], self.frame.approx, self.frame.pending = [poster], self.n != 0, self.busy()
        self.thumbs[0] = np.array(src.resized(poster, self._thumb_size()))
        self._settle(settings)
        self._start(array)
        self.changed()

    def _opened(self):
        """(engine, with the lock) The file has told its true number of frames and their times: a place that was given as a time is looked up again."""
        late, self.late, marks = self.late, {}, {}
        for n, text in self.marks.items():
            for seconds, words in late.get(("mark", n), {None: text}).items():
                if seconds is not None and self.duration + 1e-6 < seconds < math.inf:
                    self.said.append(("%s", "no mark at %g s: the film ends at %.3f s" % (seconds, self.duration)))
                elif seconds is not None or n < self.count:
                    marks[n if seconds is None else self.at_time(seconds)] = words
        self.marks = marks
        if "go" in late:
            self.n = self.at_time(late["go"])
        if "loop" in late and self.loop:
            first, last = sorted(self.at_time(p) if isinstance(p, float) else p for p in late["loop"])
            self.loop, self.looping = ((first, last), self.looping) if first < last else (None, False)
        self.n = min(self.n, self.count - 1)
        if self.loop and self.loop[1] >= self.count:
            self.loop, self.looping = None, False

    def _settle(self, settings):
        if "curve" in settings:
            self.set_curve(settings["curve"])
        self.show, self.quality = settings.get("show", self.show), settings.get("quality", self.quality)
        if "speed" in settings:
            self.set_speed(settings["speed"])
        marks = settings.get("marks", [])
        for one in marks.items() if isinstance(marks, dict) else marks:
            self.mark(*one) if isinstance(one, (list, tuple)) else self.mark(one)
        if settings.get("loop") is not None:
            self.set_loop(*settings["loop"])
        if "frame" in settings:
            self.go(settings["frame"])
        if settings.get("play"):
            self.play()

    # -- playing: what the mouse, a key or a command does ---------------------------------- #
    def _need(self):
        if self.error:
            raise ValueError(self.error)
        if not self.count:
            raise ValueError("the window is empty")

    def play(self):
        self._need()
        with self.c:
            if self.playing:
                return
            if not self.ready_file:
                self.play_later = True
                return
            first, last = self._span()
            if not first <= self.n <= last or self.n == last and not self.looping:
                self.n = first
            self._restart()
            self.playing, self.want = True, None
            self.shown_count = self.dropped = 0
            self.when.clear()
            scout = self.scout_host
            self.c.notify_all()
        if scout is not None:
            scout.cancel()                                       # the processor is needed for playing now
        self.changed()

    def pause(self):
        with self.c:
            self.play_later = False
            if self.playing:
                self.playing, self.line = False, []
                self.epoch += 1
                self.want = self.n                               # this very frame, now at full quality
                self.c.notify_all()
        self.changed()

    def toggle(self):
        self.pause() if self.playing or self.play_later else self.play()

    def go(self, n):
        """Show frame *n* (from 0; negative: from the end) or the one at a time such as "12.5s". While playing it goes on from there."""
        self._need()
        with self.c:
            seconds, n, host = self._late(n), self._place(n), None
            self.late.pop("go", None)
            if seconds is not None:
                self.late["go"] = seconds
            self.n = n
            if self.playing:
                first, last = self._span()
                self.looping = self.looping and first <= n <= last
                self._restart()
            else:
                self.epoch += 1
                self.want = n
                shown = self.frame.n if self.frame is not None else None
                near = min(self.thumbs, key=lambda k: abs(k - n), default=None)
                if near is not None and shown != n and (shown is None or abs(near - n) < abs(shown - n)):
                    frame = Frame(near, float(self.times[near]))  # a preview picture at once, the exact frame follows
                    frame.levels["original"], frame.approx, frame.pending = [self.thumbs[near]], near != n, True
                    self.frame = frame
            if self.reading is not None and self.reading != n:
                host = self.reading_host                         # it need not finish the old wish
            self.c.notify_all()
        if host is not None:
            host.cancel()
        self.changed()

    def go_time(self, seconds):
        """Show the frame that is on the screen at this time (seconds from the beginning)."""
        self._need()
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 0 <= seconds < math.inf:
            raise ValueError("the time goes from 0 to %.3f seconds, not %s" % (self.duration, seconds))
        self.go("%.9fs" % seconds)

    def at_time(self, seconds):
        return max(0, min(self.count - 1, int(np.searchsorted(self.times, seconds + 1e-7, side="right")) - 1))

    def step(self, by=1):
        """One frame on or back; playing stops."""
        self._need()
        self.pause()
        self.go(max(0, min(self.count - 1, self.n + int(by))))

    def set_speed(self, speed):
        speed = _speed(speed)
        with self.c:
            now = time.perf_counter()
            self.v0, self.w0 = self._virtual(now) if self.playing else 0.0, now
            self.speed = speed
            self.c.notify_all()
        self.changed()

    def set_loop(self, first=None, last=None, on=True):
        """Repeat from *first* to *last* (both are shown). Without numbers: the part set before, else everything."""
        self._need()
        with self.c:
            if first is not None or last is not None:
                places = [0 if first is None else first, -1 if last is None else last]
                seconds, (first, last) = [self._late(p) for p in places], [self._place(p) for p in places]
                late = seconds != [None, None]
                if last == first and not (late and seconds[0] != seconds[1]):
                    raise ValueError("a loop needs two different frames")
                self.late.pop("loop", None)
                if late:
                    self.late["loop"] = [n if s is None else s for n, s in zip((first, last), seconds)]
                self.loop = (min(first, last), max(first, last))
            self.looping = bool(on)
            if self.playing:
                first, last = self._span()
                self.n = self.n if first <= self.n <= last else first
                self._restart()
            self.c.notify_all()
        self.changed()

    def loop_from(self, n=None):
        place, n = (self._here(), self.n) if n is None else (n, n)
        self.set_loop(place, self.loop[1] if self.loop and self.loop[1] > n else self.count - 1)

    def loop_to(self, n=None):
        place, n = (self._here(), self.n) if n is None else (n, n)
        self.set_loop(self.loop[0] if self.loop and self.loop[0] < n else 0, place)

    def clear_loop(self):
        self.loop = None
        self.set_loop(on=False)

    # -- marks for events ------------------------------------------------------------------ #
    def there(self):
        """The frame on the screen when it is the one at the position ``n``, else ``None``: its numbers must not stand beside the new position."""
        frame = self.frame
        return frame if frame is not None and frame.n == self.n and not frame.approx else None

    def _here(self):
        """The position as a place: ``n``, or the time that was asked for as long as nobody knows which frame that is."""
        seconds = self.late.get("go")
        return self.n if seconds is None else -1 if seconds == math.inf else "%.9fs" % seconds

    def _late(self, value):
        """The seconds of a place given as a time (infinite: the last frame) while the file has not told the times of its frames yet; it is looked up
        again then. ``None`` for a place that is certain now."""
        if self.ready_file or self.sure:
            return None
        return math.inf if str(value).strip() == "-1" else seconds_of(value) if isinstance(value, str) else None

    def _place(self, value):
        """A frame from a number, or from a time as text ("12.5s", "1:02")."""
        if isinstance(value, str):
            seconds = seconds_of(value)
            if seconds is not None:
                if seconds > self.duration + 1e-6 and (self.ready_file or self.meta.get("exact", True)):
                    raise ValueError("the time goes from 0 to %.3f seconds, not %g" % (self.duration, seconds))
                return self.at_time(seconds)
            if not re.fullmatch(r"-?\d+", value.strip()):
                raise ValueError("a place is a frame such as 120 or a time such as 12.5s or 1:02.5, not %r" % value)
            value = int(value)
        if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)) or not math.isfinite(value) or value != int(value):
            raise ValueError("a frame is a whole number from 0 to %d, not %r" % (self.count - 1, value))
        n = int(value) + (self.count if value < 0 else 0)
        if not 0 <= n < self.count:
            raise ValueError("frame %d does not exist: the frames are 0 to %d" % (value, self.count - 1))
        return n

    def mark(self, n=None, text=""):
        """Mark an event at frame *n*; without a number at the position: the frame that is shown, or after a jump the one that is being read."""
        self._need()
        with self.c:
            n = self._here() if n is None else n
            seconds, n, text = self._late(n), self._place(n), " ".join(str(text).split())[:80]
            if seconds is not None or ("mark", n) in self.late:  # several may meet in one frame as long as the times are an estimate
                first = {None: self.marks[n]} if n in self.marks else {}
                self.late[("mark", n)] = {**self.late.get(("mark", n), first), seconds: text}
            self.marks = {**self.marks, n: text}
        self.changed()
        return n

    def unmark(self, n=None):
        """Remove the mark at frame *n* (without a number: at the position); ``"all"`` removes all."""
        if n != "all":
            n = self.n if n is None else self._place(n)
            if n not in self.marks:
                raise ValueError("there is no mark at frame %d; marks: %s" % (n, ", ".join(map(str, sorted(self.marks))) or "none"))
        with self.c:
            for key in [k for k in self.late if k[0] == "mark" and n in ("all", k[1])]:
                del self.late[key]
        self.marks = {} if n == "all" else {k: t for k, t in self.marks.items() if k != n}
        self.changed()

    def next_mark(self, way=1):
        ahead = sorted(m for m in self.marks if (m > self.n if way > 0 else m < self.n))
        if not ahead:
            raise ValueError("there is no mark %s frame %d" % ("after" if way > 0 else "before", self.n))
        self.go(ahead[0] if way > 0 else ahead[-1])

    # -- processing and curve ---------------------------------------------------------------- #
    def set_process(self, steps):
        """Another processing for every frame, for example ``"gaussian a=0.3 | threshold"``; empty: none."""
        steps = work.parse_steps(steps)
        with self.c:
            if steps == self.steps:
                return
            self.steps, self.range_result = steps, None
            self.costs["op"].clear()
            for name in ("result", "value", "objects"):
                self.curves.pop(name, None)
            if self.curve in ("result", "value") and not steps:
                self.curve = "mean"
            self.version += 1
            if self.frame is not None:
                old, self.frame = self.frame, Frame(self.frame.n, self.frame.time, self.frame.exact)
                self.frame.original, self.frame.levels["original"], self.frame.approx = old.original, old.levels["original"], old.approx
                self.frame.pending = self.busy()
            if self.playing:
                self._restart()
            elif self.ready_file:
                self.epoch += 1
                self.want = self.n
            self.c.notify_all()
        self.changed()

    def set_curve(self, name):
        """The curve below the picture: one of ``CURVES`` or ``None``."""
        name = None if name in (None, "none", "") else name
        self.check({"curve": name})
        if name in ("result", "value") and not self.busy():
            raise ValueError("the curve %r needs a processing, for example: op gaussian" % name)
        with self.c:
            self.curve = name
            self.version += 1
            if self.ready_file and not self.playing and name and not self._known(self.n):
                self.want = self.n
            self.c.notify_all()
        self.changed()

    def _known(self, n):
        curve = self.curves.get(self.curve)
        return curve is not None and n < len(curve) and not math.isnan(curve[n])

    def scan(self):
        """Compute the curve for every frame in the background, however long it takes."""
        self._need()
        if self.curve is None:
            raise ValueError("which curve? %s" % ", ".join(CURVES))
        with self.c:
            self.scan_asked = True
            self.c.notify_all()

    def coverage(self):
        """How many frames of the curve are known."""
        curve = self.curves.get(self.curve)
        return 0 if curve is None else int(np.count_nonzero(~np.isnan(curve)))

    def set_quality(self, quality):
        """full: the processing gets whole frames also while playing; fast: frames reduced to the size of the window, and the window says so."""
        self.check({"quality": quality})
        with self.c:
            self.quality = quality
            self.costs["op"].clear()
        self.changed()

    # -- time axis ------------------------------------------------------------------------------ #
    def axis(self):
        """The part of the time that the axis shows: (from, to) in seconds."""
        return self.window or (0.0, max(self.duration, 1e-9))

    def minimum_time_span(self):
        """時間軸を拡大できる最短の時間幅。 / Shortest time span allowed when zooming a loaded film's axis."""
        return min(self.duration, self.duration / self.count * 8)

    def zoom_time(self, factor, at=None):
        """A smaller (*factor* > 1) or larger part of the time on the axis; the time *at* stays where it is."""
        self._need()
        start, end = self.axis()
        at = float(self.times[self.n]) if at is None else at
        length = min(self.duration, max(self.minimum_time_span(), (end - start) / factor))
        start = min(max(0.0, at - (at - start) * length / (end - start)), self.duration - length)
        self.window = None if length >= self.duration * 0.999 else (start, start + length)
        self.changed()

    def move_time(self, seconds):
        if self.window:
            length = self.window[1] - self.window[0]
            start = min(max(0.0, self.window[0] + seconds), self.duration - length)
            self.window = (start, start + length)
            self.changed()

    def follow(self):
        """Move an enlarged axis so that the shown frame is on it."""
        if self.window and self.count:
            now, (start, end) = float(self.times[self.n]), self.window
            if not start <= now <= end:
                self.move_time(now - start - (end - start) * 0.1)

    def curve_columns(self, width):
        """The curve for a drawing of *width* columns: ``(x, low, high, single)`` with x from 0 to width. *single*: the neighbours of this frame
        are not known, so a line to the next point is only a guess."""
        nothing = np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0, bool)
        curve = self.curves.get(self.curve)
        if curve is None or width < 2 or len(curve) != self.count:
            return nothing
        start, end = self.axis()
        first, last = self.at_time(start), min(self.count, self.at_time(end) + 2)
        good = np.flatnonzero(np.isfinite(curve[first:last]))
        if not len(good):
            return nothing
        x, low = (self.times[first:last][good] - start) / (end - start) * width, curve[first:last][good]
        single = (np.diff(good, prepend=-9) > 1) & (np.diff(good, append=good[-1] + 9) > 1)
        if len(good) <= 2 * width:
            return x, low, low, single
        edges = np.flatnonzero(np.diff(np.floor(x), prepend=-1.0))
        return np.floor(x[edges]), np.minimum.reduceat(low, edges), np.maximum.reduceat(low, edges), np.zeros(len(edges), bool)

    def thumb_near(self, n):
        """``(frame, picture)`` of the preview picture nearest to frame *n*."""
        near = min(list(self.thumbs), key=lambda k: abs(k - n), default=None)
        return (None, None) if near is None else (near, self.thumbs[near])

    def look(self, n):
        """The mouse is over frame *n* of the axis: its preview picture comes first."""
        if n is not None and n not in self.thumbs:
            with self.c:
                self.hover = n
                self.c.notify_all()

    # -- zoom: scale is screen pixels per picture pixel, centre the picture point in the middle of every panel --------------- #
    def panels(self):
        """What is shown side by side."""
        return ["original"] if not self.busy() else ["original", "result"] if self.show == "both" else [self.show]

    def set_show(self, show):
        self.check({"show": show})
        self.show = show
        self.changed()

    def set_panel(self, width, height):
        """The size of one panel in screen pixels."""
        self.panel = (max(1, int(width)), max(1, int(height)))

    def fit_scale(self):
        return min(self.panel[0] / max(1, self.size[0]), self.panel[1] / max(1, self.size[1]))

    def pixel_scale(self):
        return self.fit_scale() if self.mode == "fit" else 1.0 if self.mode == "1:1" else self.scale

    def middle(self):
        """The picture point in the middle of each panel, kept so that no empty border appears that need not be there."""
        result, scale = [], self.pixel_scale()
        centre = self.centre if self.centre and self.mode != "fit" else (self.size[0] / 2, self.size[1] / 2)
        for value, side, room in zip(centre, self.size, self.panel):
            half = room / scale / 2
            result.append(side / 2 if half * 2 >= side else min(max(value, half), side - half))
        return tuple(result)

    def zoom(self, factor, at=None):
        """Larger or smaller; *at*: position in a panel (screen pixels) that stays on the same picture point."""
        self._need()
        old = self.pixel_scale()
        scale = min(256.0, max(min(0.02, 32.0 / max(self.size)), old * factor))
        x, y = self.middle()
        if at is not None:
            dx, dy = at[0] - self.panel[0] / 2, at[1] - self.panel[1] / 2
            x, y = x + dx / old - dx / scale, y + dy / old - dy / scale
        self.mode, self.scale, self.centre = "free", scale, (x, y)
        self.changed()

    def drag(self, dx, dy):
        """Move the picture by screen pixels."""
        if self.mode != "fit":
            (x, y), scale = self.middle(), self.pixel_scale()
            self.centre = (x - dx / scale, y - dy / scale)
            self.changed()

    def picture_point(self, x, y):
        """The picture point under a position of a panel."""
        (cx, cy), scale = self.middle(), self.pixel_scale()
        return cx + (x - self.panel[0] / 2) / scale, cy + (y - self.panel[1] / 2) / scale

    def visible(self):
        """(x, y, width, height) of the visible part in picture pixels."""
        x, y = self.picture_point(0, 0)
        right, bottom = self.picture_point(*self.panel)
        x, y = max(0.0, x), max(0.0, y)
        return x, y, min(self.size[0], right) - x, min(self.size[1], bottom) - y

    def set_view(self, zoom=None, at=None, area=None):
        """As ``fullseye windows zoom``: "fit", "1:1", "in", "out" or a factor; the middle; or the part of the picture to show."""
        self._need()
        width, height = self.size
        if area is not None:
            x, y, w, h = _numbers(area, 4, "area is x, y, width, height in pixels of the picture (%d x %d)" % self.size)
            if max(x, y, w, h) <= 1:
                x, y, w, h = x * width, y * height, w * width, h * height
            left, top, right, bottom = max(0, x), max(0, y), min(width, x + w), min(height, y + h)
            if right <= left or bottom <= top:
                raise ValueError("this area is outside of the picture, which has %d x %d pixels" % self.size)
            self.mode, self.centre = "free", ((left + right) / 2, (top + bottom) / 2)
            self.scale = min(256.0, self.panel[0] / (right - left), self.panel[1] / (bottom - top))
        if zoom is not None:
            word = str(zoom).strip().lower()
            if word in ("fit", "all", "whole"):
                self.mode, self.centre = "fit", None
            elif word in ("1:1", "actual", "100%", "1x"):
                self.centre, self.mode = self.middle(), "1:1"
            elif word in ("in", "out"):
                self.zoom(1.6 if word == "in" else 1 / 1.6)
            else:
                try:
                    factor = float(word.rstrip("x%")) / (100 if word.endswith("%") else 1)
                except ValueError:
                    factor = 0.0
                if isinstance(zoom, bool) or not 0 < factor < math.inf:
                    raise ValueError('zoom is "fit", "1:1", "in", "out" or a factor such as 4')
                self.zoom(factor / self.pixel_scale())
        if at is not None:
            x, y = _numbers(at, 2, "at is x, y in pixels of the picture (%d x %d)" % self.size)
            if max(x, y) <= 1 and (x != int(x) or y != int(y)):
                x, y = x * width, y * height
            if not (0 <= x <= width and 0 <= y <= height):
                raise ValueError("this position is outside of the picture, which has %d x %d pixels" % self.size)
            if self.mode == "fit":
                self.zoom(4)
            self.centre = (x, y)
        self.changed()

    def view(self):
        if not self.count:
            return {}
        x, y, width, height = self.visible()
        return {"zoom": round(self.pixel_scale(), 3), "mode": self.mode, "area": [int(x), int(y), math.ceil(width), math.ceil(height)]}

    def set_point(self, point=None):
        """Mark a point (x, y) or a part (x, y, width, height) of the picture; ``None`` removes the mark."""
        if point is not None:
            if len(point) not in (2, 4) or not (0 <= point[0] < self.size[0] and 0 <= point[1] < self.size[1]):
                raise ValueError("a mark is x, y or x, y, width, height inside the picture (%d x %d)" % self.size)
            point = tuple(int(v) for v in point)
            if len(point) == 4:
                point = (*point[:2], max(1, min(point[2], self.size[0] - point[0])), max(1, min(point[3], self.size[1] - point[1])))
        self.point = point
        self.changed()

    def values(self, x, y, at=None):
        """``{"original": "(12, 40, 33)", "result": "0.53"}`` at a pixel of the shown frame; empty while playing (nobody could read them) and while the
        frame at the position is still being read. A result of another size is read where it is drawn: under the middle of the pixel, or under the
        point *at* of the original; beside it there is no "result"."""
        frame, found = self.there(), {}
        if frame is None or not frame.exact or not (0 <= x < self.size[0] and 0 <= y < self.size[1]):
            return {}
        for what in ("original", "result"):
            array = getattr(frame, what)
            if array is not None:
                place = (int(y), int(x)) if what == "original" else src._pixel_under(self.size, array.shape, *(at or (int(x) + 0.5, int(y) + 0.5)))
                if place is None:
                    continue
                numbers = np.atleast_1d(array[place])
                texts = [str(bool(v)).lower() if array.dtype == bool else "%d" % v if array.dtype.kind in "ui" else "%.5g" % float(v) for v in numbers]
                found[what] = texts[0] if len(texts) == 1 else "(%s)" % ", ".join(texts)
        return found

    # -- facts ------------------------------------------------------------------------------------- #
    def describe(self):
        """Plain facts for the list of windows and for an AI model. ``frame`` is the position; ``picture_of`` is there only while another frame is still
        on the screen, and then the numbers of that one are left out."""
        if self.error:
            return {"error": self.error}
        if not self.count:
            return {}
        frame = self.there()
        facts = {"size": list(self.size), "type": self.kind, "frames": self.count, "seconds": round(self.duration, 3), "frame": self.n,
                 "time": round(float(self.times[self.n]), 4), "playing": self.playing or self.play_later, "speed": self.speed, "drawn": self.shown_count,
                 "dropped": self.dropped_now()}
        if self.busy():
            facts["op"] = self.process_text()
        if frame is None and self.frame is not None:
            facts["picture_of"] = self.frame.n
        if frame is not None and frame.failed:
            facts["failed"] = frame.failed
        if frame is not None and frame.number is not None:
            facts["number"] = frame.number
        if self.curve and self._known(self.n):
            facts["curve"] = {self.curve: float("%.6g" % self.curves[self.curve][self.n])}
        if self.loop:
            facts["loop"], facts["looping"] = list(self.loop), self.looping
        if self.marks:
            facts["marks"] = {str(n): t for n, t in sorted(self.marks.items())}
        if self.note():
            facts["note"] = self.note()
        return facts

    def variable(self):
        """Have the frames different lengths?"""
        steps = np.diff(self.times)
        return len(steps) > 1 and float(steps.max() - steps.min()) > 0.0021 + 0.02 * float(np.median(steps))

    def note(self):
        words = [self.note_file, "variable frame rate" if self.variable() else ""]
        if self.kind not in ("uint8", "bool", "") and (self.low, self.high) != (0.0, 1.0):
            words.append("%.6g is black, %.6g is white" % (self.low, self.high))
        return "; ".join(w for w in words if w)

    def process_text(self):
        return work.steps_text(self.steps) or (getattr(self.function, "__name__", "function") if self.function else "")

    def sentence(self):
        """What there is to see, in one sentence for an AI model."""
        if self.error:
            return "The sequence cannot be shown: %s." % self.error.rstrip(".")
        if not self.count:
            return "The window is empty."
        parts = ["Frame %d of %d (counted from 0) at %.3f s of %.3f s of %s, %d x %d pixels, %.4g frames per second%s" % (
            self.n, self.count, self.times[self.n], self.duration, self.name, *self.size, self.count / self.duration, " on average (variable)" if self.variable() else "")]
        parts.append("playing at speed %g, %d frames shown and %d dropped" % (self.speed, self.shown_count, self.dropped_now()) if self.playing else "playing begins when the file is open" if self.play_later else "paused")
        frame = self.there()
        if frame is None and self.frame is not None:
            parts.append("the picture on the screen is still that of frame %d" % self.frame.n)
        if self.busy():
            parts.append("processing %s" % self.process_text())
            if frame is not None and frame.failed:
                parts.append("which fails on this frame: %s" % frame.failed)
            elif frame is not None and frame.number is not None:
                parts.append("which returns %.6g" % frame.number)
        if self.curve and self._known(self.n):
            parts.append("%s %.5g" % (CURVES[self.curve], self.curves[self.curve][self.n]))
        if self.loop:
            parts.append("loop from %d to %d is %s" % (*self.loop, "on" if self.looping else "off"))
        if self.marks:
            parts.append("marks at %s" % ", ".join("%d%s" % (n, " (%s)" % t if t else "") for n, t in sorted(self.marks.items())[:8]))
        return "; ".join(parts) + "."

    # -- commands ------------------------------------------------------------------------------------- #
    COMMANDS = ("play, pause, toggle, step [N], frame N, time 12.5 (or 1:02.5), start, end, speed 0.1..8, loop A B, loop on|off|none, mark [N] [TEXT], "
                "unmark [N|all], next, previous, op TEXT, op none, curve NAME|none, scan, show both|original|result, quality full|fast, state")

    def command(self, text):
        """Do what a line of text says and answer in one sentence. ``COMMANDS`` lists the words."""
        words = (text if isinstance(text, str) else " ".join(map(str, text if isinstance(text, (list, tuple)) else ()))).split()
        if not words:
            raise ValueError("what? %s" % self.COMMANDS)
        word, rest, one = words[0].lower(), words[1:], len(words) == 2
        plain = {"play": self.play, "pause": self.pause, "stop": self.pause, "toggle": self.toggle, "start": lambda: self.go(0), "end": lambda: self.go(-1),
                 "next": lambda: self.next_mark(1), "previous": lambda: self.next_mark(-1), "scan": self.scan, "state": lambda: None,
                 "step": self.step, "mark": self.mark, "unmark": self.unmark}
        if word in plain and not rest:
            self._need()
            plain[word]()
        elif word in ("frame", "seek", "go") and one:
            self.go(rest[0])
        elif word == "time" and one:
            seconds = seconds_of(rest[0] if ":" in rest[0] or rest[0].endswith("s") else rest[0] + "s")
            if seconds is None:
                raise ValueError("a time is written 12.5 or 1:02.5, not %r" % rest[0])
            self.go_time(seconds)
        elif word == "step" and one:
            if not re.fullmatch(r"[+-]?\d+", rest[0]):
                raise ValueError("a number of frames is a whole number, not %r" % rest[0])
            self.step(int(rest[0]))
        elif word == "loop" and one and rest[0] in ("on", "off", "none"):
            self.clear_loop() if rest[0] == "none" else self.set_loop(on=rest[0] == "on")
        elif word == "loop" and len(rest) == 2:
            self.set_loop(*rest)
        elif word == "mark":
            place = re.fullmatch(r"-?\d+", rest[0]) or seconds_of(rest[0]) is not None
            self.mark(rest[0] if place else None, " ".join(rest[1:] if place else rest))
        elif word == "unmark" and one:
            self.unmark(rest[0])
        elif word == "op" and rest:
            self.set_process([] if rest == ["none"] else " ".join(rest))
        elif word in ("speed", "curve", "show", "quality") and one:
            getattr(self, "set_" + word)(rest[0])
        elif word in ("save", "report"):                         # a command never touches files: the caller has to be asked where it may write
            raise ValueError("a file is written by the action save: fullseye windows save NAME FILE (.gif and .mp4 hold the loop, .report.svg is a sheet)")
        else:
            raise ValueError("%r is no command here. Known: %s" % (" ".join(words)[:60], self.COMMANDS))
        return self.sentence()

    # -- saving ---------------------------------------------------------------------------------------- #
    def _what(self, what=None):
        return what or ("result" if self.busy() and self.show != "original" else "original")

    def picture(self, what=None):
        """The numbers of the shown frame: the result, or the original when there is no processing or *what* says so."""
        frame, what = self.frame, self._what(what)
        if self.playing or not self.complete():
            raise ValueError("frame %d is not ready: pause, and ask again in a moment" % self.n)
        array = getattr(frame, what)
        if array is None:
            raise ValueError(frame.failed or ("the processing returns the number %g and no picture" % frame.number if frame.number is not None else "there is no %s" % what))
        return array

    def complete(self):
        """Is the paused frame there with its result?"""
        frame = self.frame
        return bool(self.error) or not self.playing and self.want is None and frame is not None and frame.exact and frame.n == self.n and not frame.pending

    def wait(self, seconds=30.0):
        """Wait until the paused frame is complete (for scripts and tests; a window must not call it)."""
        end = time.monotonic() + seconds
        while not self.complete():
            if time.monotonic() > end:
                raise TimeoutError("frame %d is not ready after %g seconds" % (self.n, seconds))
            time.sleep(0.003)
        if self.error:
            raise ValueError(self.error)
        return self.frame

    @staticmethod
    def is_part(path):
        """Does this name mean a part of the sequence (many frames) and not one picture?"""
        return bool(re.search(r"%0?\d*d", os.path.basename(path))) or os.path.splitext(path)[1].lower() in (".gif", ".mp4", ".avi", ".npy")

    def _part(self):
        return self.loop or (0, self.count - 1)

    def _area(self):
        return self.point if self.point is not None and len(self.point) == 4 else None

    def save(self, path, what=None):
        """The shown frame, or its marked part, as PNG, TIFF, JPEG, BMP or WebP (16 bit and float keep their numbers where the format can hold
        them); ``.csv``: the curve and the marks; ``.svg``, ``.report.png``: a sheet with pictures and curve. ``.gif``, ``.mp4``, ``.avi``, ``.npy``
        and ``name_%04d.png``: the frames of the loop, or all, in the background (:meth:`save_part`)."""
        self._need()
        path = os.path.abspath(os.path.expanduser(os.fspath(path)))
        ext = os.path.splitext(path)[1].lower()
        if self.is_part(path):
            return self.save_part(path)
        if ext == ".csv":
            return _write(path, self.to_csv().encode("utf-8-sig"))
        if ext == ".svg" or path.lower().endswith(".report.png"):
            return self.report(path)
        array = self.picture(what)
        if self._area():
            array = array[src._part_under(self.size, array.shape, self._area())]
        limits = (self.low, self.high) if self._what(what) == "original" else src.value_range(self.picture(what))
        return _write(path, work._picture_bytes(array, ext, *limits))

    def save_part(self, path, first=None, last=None):
        """The frames of the loop (or all), with the processing, as GIF, WebP, TIFF, NPY, MP4, AVI or pictures (``name_%04d.png``), in the
        background. ``saving`` tells the progress, ``said`` gets the outcome."""
        self._need()
        if self.saving:
            raise ValueError("%s is still being saved" % self.saving["path"])
        low, high = self._part()
        first, last = low if first is None else self._place(first), high if last is None else self._place(last)
        path = os.path.abspath(os.path.expanduser(os.fspath(path)))
        if not os.path.isdir(os.path.dirname(path)):
            raise FileNotFoundError("no folder %s" % os.path.dirname(path))
        ask = {"do": "export", "first": first, "last": last, "path": path, "low": self.low, "high": self.high, "area": self._area(),
               "steps": (self.steps or True) if self._what() == "result" else None}
        saving = self.saving = {"path": path, "done": 0, "of": last - first + 1}

        def progress(reply):
            saving["done"] = reply["progress"]
            self.changed()

        def run():
            host = None
            try:
                host = self._host("both" if ask["steps"] else "read", calm=True)
                host.ask({"do": "open", "source": self.meta["sequence"]})
                reply, _arrays = host.ask(ask, progress)
                told = ("saved: %s", os.path.basename(path) + ("; " + reply["note"] if reply.get("note") else ""))
            except (src.Cancelled, work.HostGone):
                told = ("not saved: %s", "stopped")
            except Exception as exc:                             # noqa: BLE001 - the person gets the reason
                told = ("not saved: %s", str(exc) or type(exc).__name__)
            self.saving = None
            self.said.append(told)
            if host is not None:
                self._drop_host(host)
            self.changed()
        thread = threading.Thread(target=run, daemon=True, name="fullseye-video-save")
        self.threads.append(thread)
        thread.start()

    def to_csv(self, sep=","):
        """Frame, time, the known curves and the marks, one line per frame. A film of hours: only the frames of which something is known."""
        self._need()
        space, names = io.StringIO(), [n for n in CURVES if n in self.curves]
        writer = csv.writer(space, delimiter=sep, lineterminator="\n")
        writer.writerow(["frame", "seconds", *names, "mark"])
        columns = [self.curves[n] for n in names]
        for i in range(self.count):
            values = [c[i] for c in columns]
            if self.count > 5000 and i not in self.marks and all(map(math.isnan, values)):
                continue
            writer.writerow([i, "%.6f" % self.times[i], *("" if math.isnan(v) else "%.8g" % v for v in values), (self.marks[i] or "*") if i in self.marks else ""])
        return space.getvalue()

    def report(self, path):
        """One sheet with the shown frame, its result, the curve and the marks: ``.svg`` or ``.png``."""
        import fullseye_view_video_sheet as sheet
        self._need()
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".svg", ".png"):
            raise ValueError("a report is written as .svg or .png, not %s" % (ext or path))
        if self.there() is None:
            raise ValueError("frame %d is not ready: ask again in a moment" % self.n)
        return _write(os.path.abspath(path), sheet.draw(self, ext == ".svg"))


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #
def _speed(value):
    try:
        number = float(str(value).strip().lower().rstrip("x"))
    except ValueError:
        number = math.nan
    if not 0.1 <= number <= 8:
        raise ValueError("speed goes from 0.1 to 8, not %s" % (value,))
    return number


def _write(path, data):
    """Completely or not at all."""
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        raise FileNotFoundError("no folder %s" % folder)
    handle, part = _open_temporary(prefix=".fullseye-", dir=folder)
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        if os.name != "nt":                                      # a temporary file is private; this one gets the usual rights
            mask = os.umask(0)
            os.umask(mask)
            os.chmod(part, 0o666 & ~mask)
        os.replace(part, path)
    except BaseException:
        if os.path.exists(part):
            os.unlink(part)
        raise
