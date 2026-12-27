# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""The engine of a video window: clock, dropping of late frames, helpers, preview pictures, curve in the background. No Qt.

:class:`Engine` is the lower half of ``fullseye_view_video_model.Model``. Three kinds of threads only wait for helpers
(``fullseye_view_video_work``): one reads, one per processor lets frames be processed, one (the scout) collects preview pictures and the numbers
of the curve while nothing plays.

The rule of the clock: a frame is shown while it is the right one for the time that has passed. The next frame to be computed is the one that
will be right when it is ready, judged by the slowest of the last frames; those between are dropped and counted. One that comes too late in spite
of that is dropped, too. The clock never waits.
"""
from __future__ import annotations

import bisect
import collections
import json
import math
import os
import threading
import time

import numpy as np

import fullseye_view_video_source as src
import fullseye_view_video_work as work

AHEAD = 4                                                        # frames that may wait for their time
SAMPLES = 256                                                    # preview pictures over the whole length
THUMB = 96                                                       # height of a preview picture
SHORT = 3000                                                     # frames: up to here the curve is computed for all of them without being asked
PASS_SECONDS = 120.0                                             # unless that would take longer than this
LATE = 0.04                                                      # seconds by which a frame may miss its time (two pictures of a 60 Hz screen)
PLAIN = ((0.0, 1.0), (0.0, 255.0))                               # ranges that need no stretching


class Frame:
    """One picture as it is shown: its numbers when it is exact, and copies in several sizes for drawing."""

    def __init__(self, n, seconds=0.0, exact=False):
        self.n, self.time, self.exact = n, seconds, exact
        self.original = self.result = self.number = None         # the numbers, at full depth
        self.levels = {"original": [], "result": []}             # uint8, the largest first
        self.words = self.failed = self.type_result = ""
        self.pending = False                                     # the result is still being computed
        self.approx = False                                      # a preview picture near the wanted frame
        self.reduced = 1                                         # the processing has seen a picture that was this many times smaller
        self.shape_result = None
        self.seq, self.due, self.cache = 0, 0.0, {}

    def take(self, reply, arrays):
        for (what, sort), array in zip(reply["parts"], arrays):
            if sort == "full":
                setattr(self, what, array)
            else:
                self.levels[what].append(array)
        one = self.original
        if one is not None and one.dtype == np.uint8 and (one.ndim == 2 or one.shape[2] == 3) and not any(v is one for v in self.levels["original"]):
            self.levels["original"].insert(0, one)               # 8 bit is drawn as it is
        for what in ("failed", "number", "words", "type_result", "shape_result"):
            if reply.get(what) is not None:
                setattr(self, what, reply[what])

    def level(self, what, width):
        """The smallest copy that is at least *width* pixels wide, else the largest one."""
        copies = self.levels[what]
        wide = [c for c in copies if c.shape[1] >= width - 1]
        return min(wide, key=lambda c: c.shape[1]) if wide else max(copies, key=lambda c: c.shape[1], default=None)


class Engine:
    def __init__(self, changed=None, function=None):
        self.changed, self.function = changed or (lambda: None), function
        self.c = threading.Condition()
        self.threads, self.hosts, self.slots, self.array, self.epoch = [], [], {}, None, 0
        self.steps, self.curve, self.quality, self.speed = [], "mean", "full", 1.0
        self.loop, self.looping, self.name, self.meta = None, False, "", {}
        self._empty()

    def _empty(self):
        self.count, self.times, self.duration, self.size = 0, np.zeros(0), 0.0, (0, 0)
        self.low, self.high, self.kind, self.reader, self.note_file = 0.0, 255.0, "", "", ""
        self.ready_file, self.error, self.closing, self.play_later = False, "", False, False
        self.n, self.frame, self.playing = 0, None, False
        self.want, self.reading, self.reading_host, self.scout_host = None, None, None, None
        self.epoch += 1                                          # orders from before a jump are not shown any more
        self.line, self.jobs, self.free = [], [], []
        self.costs = {"read": collections.deque(maxlen=6), "op": collections.deque(maxlen=6), "pass": collections.deque(maxlen=9),
                      "jump": collections.deque(maxlen=4)}       # seconds
        self.margin = 0.0                                        # seconds added after frames that came too late in spite of the estimate
        self.keys, self.read_last = None, 0
        self.next_seq = self.last_seq = 0
        self.v0 = self.w0 = 0.0
        self.shown_count = self.dropped = 0
        self.when = collections.deque(maxlen=31)
        self.curves, self.version = {}, 0
        self.thumbs, self.hover, self.scan_asked, self.scanning = {}, None, False, ""
        self.range_result = None
        self.sure = False                                        # are the times the true ones before the file is open?
        self.late = {}                                           # places given as times before the file has told the times of its frames

    def busy(self):
        """Is there a processing?"""
        return bool(self.steps) or self.function is not None

    # -- helpers ---------------------------------------------------------------------- #
    def _host(self, sort, calm=False):
        """A helper for "read", for "op", or for "both" in one."""
        def reader():
            return src.ArrayReader(self.array, self.meta["sequence"].get("rate"), self.meta["sequence"].get("times"))
        if self.function is not None:
            host = work.Local(reader() if self.array is not None and sort != "op" else None, self.function)
        elif self.array is not None and sort == "read":
            host = work.Local(reader())
        elif self.array is not None and sort == "both":          # the numbers are here, the operators in a helper
            host = work.Local(reader(), self._bridge(self._keep(work.Remote(calm))))
        else:
            host = work.Remote(calm)
        return self._keep(host)

    def _keep(self, host):
        with self.c:
            self.hosts.append(host)
            if self.closing:
                host.kill()
        return host

    def _drop_host(self, host):
        with self.c:
            if self.closing or host not in self.hosts:
                return
            self.hosts.remove(host)
        host.kill()
        host.close()

    def _bridge(self, helper):
        """A function that lets *helper* process a frame."""
        def run(frame):
            block = self._slot("bridge-%d" % id(helper), frame.nbytes)
            np.ndarray(frame.shape, frame.dtype, buffer=block.buf)[...] = frame
            reply, arrays = helper.ask({"do": "apply", "slot": {"name": block.name, "dtype": frame.dtype.str, "shape": list(frame.shape)},
                                        "steps": self.steps, "full": True})
            if reply.get("failed"):
                raise ValueError(reply["failed"])
            return reply["number"] if "number" in reply else arrays[0]
        return run

    def _slot(self, name, size):
        """Shared memory of the given name with room for *size* bytes."""
        with self.c:
            if self.closing:
                raise work.HostGone("closed")
            block = self.slots.get(name)
            if block is None or block.size < size:
                if block is not None:
                    work._let_go(block, True)
                block = self.slots[name] = work.new_block(size)
            return block

    def _start(self, array):
        self.array, self.closing = array, False
        self.workers = 1 if self.function is not None else max(1, min(4, (os.cpu_count() or 2) - 1))
        self.jobs = [None] * self.workers
        for run, more in [(self._read_loop, ())] + [(self._op_loop, (i,)) for i in range(self.workers)] + [(self._scout_loop, ())]:
            thread = threading.Thread(target=self._guarded, args=(run, more), daemon=True, name="fullseye-video" + run.__name__)
            self.threads.append(thread)
            thread.start()

    def _guarded(self, run, more):
        for attempt in range(3):
            try:
                return run(*more)
            except work.HostGone as exc:                         # the helper crashed: a new one goes on, unless it crashes again and again
                reason, final = str(exc), attempt == 2
            except Exception as exc:                             # noqa: BLE001 - a thread must not end silently
                reason, final = str(exc) or type(exc).__name__, True
            with self.c:
                if self.closing:
                    return
                if run == self._read_loop:
                    if final:
                        self.error, self.playing = reason, False
                    else:
                        self.want = self.n
                        used = {j.get("slot") for j in self.jobs if j}
                        self.free = [k for k in self.slots if k.startswith("slot") and k not in used]
                elif run == self._op_loop and self.frame is not None and self.frame.pending:
                    self.frame.pending, self.frame.failed = False, reason
            self.changed()
            if final:
                return

    def close(self):
        """End everything at once: helpers are killed, whatever they do; the threads that wait for them end; shared memory is given back."""
        with self.c:
            self.closing, self.playing = True, False
            self.c.notify_all()
            hosts = list(self.hosts)
        for host in hosts:
            host.kill()
        for thread in self.threads:
            if thread is not threading.current_thread():
                thread.join(1.0)
        for host in self.hosts:
            host.close()
        for block in self.slots.values():
            work._let_go(block, True)
        self.threads, self.hosts, self.slots, self.array = [], [], {}, None

    # -- thread: reading --------------------------------------------------------------- #
    def _read_loop(self):
        host = self.reading_host = self._host("read")
        reply, (times, keys) = host.ask({"do": "open", "source": self.meta["sequence"]})
        with self.c:
            if self.closing:
                return
            again = self.playing or self.play_later
            self.playing = self.play_later = False
            self.count, self.times, self.keys, self.duration = len(times), times, keys, max(reply["duration"], 1e-9)
            self.low, self.high, self.kind, self.reader = reply["low"], reply["high"], reply["type"], reply["reader"]
            self.size, self.note_file, self.curves = tuple(reply["size"]), reply["note"], {}
            self._opened()
            self.want = self.n
            self.ready_file = True
            self.c.notify_all()
        if again:
            self.play()
        self.changed()
        while True:
            with self.c:
                job = None
                while not self.closing and job is None:
                    job = self._next_job()
                    if job is None:
                        self.reading = None
                        self.c.wait(0.25)
                if self.closing:
                    return
                self.reading = job["n"]
            try:
                self._read(host, job)
            except src.Cancelled:
                self._give_back(job)
            except ValueError as exc:
                self._give_back(job)
                self._failed(job, str(exc))

    def _next_job(self):
        """(with the lock) What the reader does next: the wanted frame, else the next one for playing that can be ready in time."""
        if self.want is not None:
            n, self.want = self.want, None
            return {"exact": True, "n": n, "epoch": self.epoch}
        if not self.playing or len(self.line) + sum(j is not None and not j["exact"] for j in self.jobs) >= AHEAD:
            return None
        if self.busy() and all(j is not None for j in self.jobs):
            return None
        first, last = self._span()
        seq = self._reachable(self._virtual(time.perf_counter()))
        if not self.looping and seq > last - first:
            return None
        self.next_seq = seq + 1
        return {"exact": False, "n": self._frame_at(seq), "seq": seq, "due": self._due(seq), "epoch": self.epoch}

    def _reachable(self, now):
        """The first frame, counted as ``next_seq``, that will be the right one when it is ready. What lies between must be decoded, too; when that
        takes longer than it lasts (4K at speed 8), the way goes from key frame to key frame."""
        cost = sum(max(self.costs[name]) for name in (("read", "op") if self.busy() else ("read",)) if self.costs[name]) + self.margin
        frames = sum(n for n, _s in self.costs["pass"])           # a decoder with threads works ahead: only the sum over many frames is true
        per = sum(s for _n, s in self.costs["pass"]) / frames if frames else 0.0
        seq = self.next_seq
        for _ in range(12):
            way = self._frame_at(seq) - self.read_last
            better = max(self.next_seq, self._seq_at(now + 1.1 * self.speed * (cost + per * (way if way > 0 else 20))))
            if better <= seq:
                break
            seq = better
        if seq == self.next_seq or self.keys is None or len(self.keys) < 2:
            return seq
        first, last = self._span()
        jump = max(self.costs["jump"], default=0.3) + (max(self.costs["op"], default=0.0) if self.busy() else 0.0) + self.margin
        turns, n = divmod(self._seq_at(now + 1.1 * self.speed * max(jump, cost + 20 * per)), last - first + 1)
        place = int(np.searchsorted(self.keys, first + n - 16))   # OpenCV begins at the key frame before frame n - 16
        goal = int(self.keys[place]) + 16 if place < len(self.keys) else self.count
        # At high speed the first way never catches up and its estimate runs away to the end of the film: the nearer frame of the two counts.
        return min(seq, max(self.next_seq, turns * (last - first + 1) + goal - first)) if goal <= last else seq

    def _sizes(self, exact):
        """Sizes of the copies for drawing: when playing only the one that is drawn now, when paused also halves of it down to a small one."""
        width, height = self.size
        fits = [(max(1, round(width * s)), max(1, round(height * s))) for s in (min(1.0, self.pixel_scale()), min(1.0, self.fit_scale()))]
        if not exact:
            return fits[:1]
        sizes, side = {(width, height), *fits}, (width, height)
        while max(side) >= 400:
            side = (max(1, side[0] // 2), max(1, side[1] // 2))
            sizes.add(side)
        return sorted(sizes, reverse=True)

    def _read(self, host, job):
        exact, busy, names = job["exact"], self.busy(), [self.curve] if self.curve else []
        sizes, reduced = self._sizes(exact), 1
        ask = {"do": "frame", "n": job["n"], "low": self.low, "high": self.high, "full": exact, "later": busy, "before": exact,
               "curves": [c for c in names if c in ("mean", "difference") or c == "objects" and not busy],
               "sizes": [s for s in sizes if s != tuple(self.size)] if exact and self.kind == "uint8" else sizes}
        if busy:
            if not exact and self.quality == "fast":
                reduced = max(1, int(1 / min(1.0, self.pixel_scale())))
            job["slot"] = self._take_slot()
            ask["to"] = {"name": self.slots[job["slot"]].name, "bytes": self.slots[job["slot"]].size}
            if reduced > 1:
                ask["reduce"] = [max(2, self.size[0] // reduced), max(2, self.size[1] // reduced)]
        start = time.perf_counter()
        reply, arrays = host.ask(ask)
        frame = Frame(job["n"], float(self.times[job["n"]]), exact)
        frame.take(reply, arrays)
        if exact and self.kind == "uint8" and frame.levels["original"][:1] != [] and frame.levels["original"][0].shape[1] < self.size[0]:
            frame.levels["original"].insert(0, src.eight_bit(frame.original, 0.0, 255.0))      # RGBA: drawn on light grey
        frame.seq, frame.due, frame.reduced = job.get("seq", 0), job.get("due", 0.0), reduced
        with self.c:
            way, self.read_last, (passed, seconds) = job["n"] - self.read_last, job["n"], reply["passed"]
            if passed > 0:
                self.costs["pass"].append((passed, seconds))
            if not exact:
                if 0 < way < 20:
                    self.costs["read"].append(max(0.0, time.perf_counter() - start - seconds))
                else:                                            # to a key frame: much dearer, and rare among many cheap ones
                    self.costs["jump"].append(time.perf_counter() - start)
            self._note(job["n"], reply["values"])
            if job["epoch"] != self.epoch and (self.playing or not exact):
                return self._give_back(job)
            if not busy:
                return self._publish(frame)
            if exact:
                frame.pending, old = True, self.frame            # the old result of the same frame stays until the new one is there
                if old is not None and old.exact and old.n == frame.n:
                    frame.levels["result"], frame.result, frame.shape_result = old.levels["result"], old.result, old.shape_result
                self._publish(frame)
            job.update(frame=frame, facts=reply["slot"], names=names, sizes=sizes, reduced=reduced, steps=self.steps)
            while all(j is not None for j in self.jobs) and not self.closing:
                self.c.wait(0.25)
                if job["epoch"] != self.epoch:                   # something newer is wanted
                    return self._give_back(job)
            if self.closing:
                return None
            self.jobs[self.jobs.index(None)] = job
            self.c.notify_all()

    def _take_slot(self):
        with self.c:
            if self.free:
                return self.free.pop()
            name = "slot%d" % len(self.slots)
        self._slot(name, self.size[0] * self.size[1] * 4 * max(1, np.dtype(self.kind or "uint8").itemsize))
        return name

    def _give_back(self, job):
        with self.c:
            if job.get("slot"):
                self.free.append(job["slot"])
                job["slot"] = None
            self.c.notify_all()

    def _failed(self, job, reason):
        with self.c:
            if job["exact"]:
                frame = Frame(job["n"], float(self.times[job["n"]]), True)
                frame.failed = reason
                self._publish(frame)                             # while playing the next frame is tried; when paused there it says why
        self.changed()

    # -- threads: processing ------------------------------------------------------------ #
    def _op_loop(self, i):
        host, warm = None, None
        while True:
            with self.c:
                while not self.closing and self.jobs[i] is None and not (self.busy() and warm != self.steps):
                    self.c.wait(0.5)
                if self.closing:
                    return
                job, steps = self.jobs[i], self.steps
            try:
                if host is None:
                    host = self._host("op")
                if job is None:                                  # loading the operators takes a second: before the first frame needs them
                    host.ask({"do": "warm", "steps": steps})
                    warm = steps
                    continue
                warm, start = job["steps"], time.perf_counter()
                reply, arrays = {"parts": [], "values": {}}, []
                try:
                    reply, arrays = host.ask({"do": "apply", "slot": job["facts"], "steps": job["steps"], "full": job["exact"], "sizes": job["sizes"],
                                              "range": self.range_result, "curves": [c for c in job["names"] if job["reduced"] == 1 and c in (
                                                  "result", "objects", "value")]})
                except ValueError as exc:
                    reply["failed"] = str(exc)
            finally:
                if job is not None:
                    with self.c:
                        self.jobs[i] = None
                        self._give_back(job)
            self._processed(job, reply, arrays, time.perf_counter() - start)

    def _processed(self, job, reply, arrays, seconds):
        old = job["frame"]
        with self.c:
            if not job["exact"]:
                self.costs["op"].append(seconds)
            if job["steps"] is self.steps:
                if job["reduced"] == 1:
                    self._note(old.n, reply["values"])
                if reply.get("range") and tuple(reply["range"]) not in PLAIN:
                    self.range_result = reply["range"]
                if job["epoch"] == self.epoch:
                    frame = Frame(old.n, old.time, old.exact)    # a new one: the window may be drawing the old one at this moment
                    frame.seq, frame.due, frame.reduced = old.seq, old.due, old.reduced
                    frame.original, frame.levels["original"] = old.original, old.levels["original"]
                    frame.cache = {k: v for k, v in old.cache.items() if k[0] == "original"}
                    frame.take(reply, arrays)
                    self._publish(frame)
            self.c.notify_all()

    def _publish(self, frame):
        """(with the lock) A frame is ready: shown at once when it is the paused one, else when it is due."""
        if frame.exact:
            if not self.playing and (self.want is None or self.want == frame.n or not frame.pending):
                self.frame = frame
                self._keep_thumb(frame, 0)
        elif self.playing and frame.seq > self.last_seq:
            bisect.insort(self.line, frame, key=lambda f: f.seq)
            self._keep_thumb(frame, self.count // 48)            # the scout rests while playing: what is played fills the strip
        self.changed()

    def _keep_thumb(self, frame, apart):
        if frame.levels["original"] and len(self.thumbs) < 4 * SAMPLES and min((abs(n - frame.n) for n in self.thumbs), default=1 << 40) > apart:
            self.thumbs[frame.n] = np.array(src.resized(frame.levels["original"][-1], self._thumb_size()))

    def _note(self, n, values):
        for name, value in values.items():
            if name not in self.curves:
                self.curves[name] = np.full(self.count, np.nan)
            self.curves[name][n] = value
            self.version += 1

    # -- thread: preview pictures and the curve ------------------------------------------- #
    def _thumb_size(self):
        width, height = self.size
        return (max(1, round(width * THUMB / height)), THUMB) if height > THUMB else (width, height)

    def _scout_loop(self):
        with self.c:
            while not self.closing and not (self.ready_file and self.frame is not None and (self.playing or self.frame.exact and not self.frame.pending)):
                self.c.wait(0.25)
            if self.closing:
                return
        order, seen = [], set()
        for power in range(3, int(math.log2(SAMPLES)) + 1):      # a few over the whole length first, then more and more between them
            for n in np.linspace(0, self.count - 1, min(self.count, 2 ** power)).round().astype(int):
                if int(n) not in seen:
                    seen.add(int(n))
                    order.append(int(n))
        host, work_, sort = None, None, None
        while True:
            with self.c:
                key = (self.curve, json.dumps(self.steps))
                if work_ is None or work_["key"] != key:
                    work_ = {"key": key, "samples": iter(order[:16] if self.count <= SHORT else order), "next": 0, "done": 0, "seconds": 0.0}
                n, passing = self._scout_next(work_)
                if self.closing:
                    return
                if n is None:
                    self.scanning = ""
                    self.c.wait(0.3)
                    continue
                needs = self.busy() and self.curve in ("result", "objects", "value")
                curve = self.curves.get(self.curve)
                known = self.curve is None or curve is not None and not math.isnan(curve[n]) or self.curve == "difference" and n == 0
            if known and n in self.thumbs:
                continue
            if host is None or sort != ("both" if needs else "read"):
                if host is not None:
                    self._drop_host(host)
                sort = "both" if needs else "read"
                host = self.scout_host = self._host(sort, calm=True)
                host.ask({"do": "open", "source": self.meta["sequence"]})
            start = time.perf_counter()
            try:
                reply, arrays = host.ask({"do": "frame", "n": n, "low": self.low, "high": self.high, "sizes": [self._thumb_size()], "before": True,
                                          "curves": [] if known else [self.curve], "steps": (self.steps or True) if needs and not known else None,
                                          "later": needs, "range": self.range_result})
            except (src.Cancelled, ValueError):                  # a damaged frame: a gap in the curve
                continue
            with self.c:
                if key == (self.curve, json.dumps(self.steps)):
                    self._note(n, reply["values"])
                if arrays and n not in self.thumbs and (not passing or n % max(1, self.count // SAMPLES) == 0):
                    self.thumbs[n] = arrays[0]
                if passing:
                    work_["done"] += 1
                    work_["seconds"] += time.perf_counter() - start
            self.changed()

    def _scout_next(self, job):
        """(with the lock) ``(frame, part of the whole pass?)`` for the scout: the frame under the mouse, a sample, or the next of all. It rests while
        something plays or is being computed for the person."""
        if self.hover is not None:
            n, self.hover = self.hover, None
            if n not in self.thumbs:
                return n, False
        if self.playing or self.want is not None or self.reading is not None:
            return None, False
        n = next(job["samples"], None)
        if n is not None:
            return n, False
        if self.curve is None or job["next"] >= self.count:
            self.scan_asked = False
            return None, False
        slow = job["done"] >= 24 and job["seconds"] / job["done"] * self.count > PASS_SECONDS
        if not self.scan_asked and (self.count > SHORT or slow):
            return None, False
        curve, n = self.curves.get(self.curve), job["next"]
        if curve is not None:
            gaps = np.flatnonzero(np.isnan(curve[n:]))
            n = n + int(gaps[0]) if len(gaps) else self.count
        job["next"] = n + 1
        self.scanning = "%d %%" % (100 * n // self.count)
        return (n if n < self.count else None), True

    # -- the clock ---------------------------------------------------------------------- #
    # Seconds run on in repeats: v is the time since the start of the part that plays, seq the number of the frame counted in the same way.
    def _span(self):
        return self.loop if self.looping and self.loop else (0, self.count - 1)

    def _length(self):
        first, last = self._span()
        return (float(self.times[last + 1]) if last + 1 < self.count else self.duration) - float(self.times[first])

    def _virtual(self, now):
        return self.v0 + (now - self.w0) * self.speed

    def _seq_at(self, v):
        first, last = self._span()
        turns = max(0, int(v // self._length())) if self.looping else 0
        rest = v - turns * self._length() + float(self.times[first])
        i = int(np.searchsorted(self.times[first:last + 1], rest + 1e-7, side="right")) - 1
        return turns * (last - first + 1) + max(0, i)

    def _frame_at(self, seq):
        first, last = self._span()
        return first + seq % (last - first + 1)

    def _due(self, seq):
        first, last = self._span()
        turns, i = divmod(seq, last - first + 1)
        if turns and not self.looping:
            return self._length()
        return turns * self._length() + float(self.times[first + i] - self.times[first])

    def _restart(self):
        """(with the lock) The clock starts anew at frame ``n``. That one is read, too, unless its picture is on the screen already."""
        self.epoch += 1
        self.line = []
        place, frame = self.n - self._span()[0], self.frame
        there = frame is not None and frame.n == self.n and not frame.approx and not frame.pending
        self.last_seq = place if there else place - 1
        self.next_seq = self.last_seq + 1
        self.v0, self.w0 = self._due(place), time.perf_counter()

    def tick(self, now=None):
        """Take over what is due. True when there is another picture than before. Never waits."""
        with self.c:
            if not self.playing:
                return False
            v, chosen = self._virtual(time.perf_counter() if now is None else now), None
            while self.line and self.line[0].due <= v + 0.002 * self.speed:
                chosen = self.line.pop(0)
            if chosen is not None and self._due(chosen.seq + 1) + LATE * self.speed < v:
                self.margin = min(2.0, self.margin + (v - self._due(chosen.seq + 1)) / self.speed)      # aim further ahead from now on
                chosen = None                                    # its time is over: dropped, and counted with the next one that is shown
            first, last = self._span()
            if not self.looping and v >= self._length():
                self.dropped += max(0, last - first - self.last_seq - 1)
                self.playing, self.line, self.n, self.want = False, [], last, last
                self.epoch += 1
            elif chosen is not None:
                self.dropped += chosen.seq - self.last_seq - 1
                self.shown_count += 1
                self.margin *= 0.95
                self.when.append(time.perf_counter())
                self.last_seq, self.n, self.frame = chosen.seq, chosen.n, chosen
            else:
                return False
            self.c.notify_all()
            return True

    def dropped_now(self):
        """Frames that were not shown since playing began, with those whose time has just gone by."""
        with self.c:
            if not self.playing:
                return self.dropped
            return self.dropped + max(0, self._seq_at(self._virtual(time.perf_counter()) - LATE * self.speed) - self.last_seq - 1)

    def rate_shown(self):
        """Pictures per second that are really shown now."""
        if not self.playing or len(self.when) < 2:
            return 0.0
        return (len(self.when) - 1) / max(1e-6, time.perf_counter() - self.when[0])
