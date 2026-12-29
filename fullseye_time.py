# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""How long did it take? Measuring, statistics, one line for the console, JSON for programs and the AI model. No Qt, no NumPy needed.

What is told apart, always under its own name:

``compute``   the operators alone (the sum of the steps of one run)
``read``      reading and decoding the file            ``write``   encoding and writing the result
``display``   from sending a picture until it is painted
``load``      imports and tables of operators          ``start``   the interpreter, before the first line of Fullseye ran
``repeat``    further runs that were made only to measure
``whole``     from the start of the process until the report was made: what the person waited (without the end of the interpreter)

The first run of an operator contains imports, tables and cold caches. It is kept apart as ``first`` and is never a median. A report that
has nothing else says so (``median`` is ``None``).

    clock = Clock()
    with clock.step("median"):
        out = fullseye.apply(img, "median")
    print(clock.report(picture=img).line())
"""
from __future__ import annotations

from _data_kind import kind_keywords as _kind_keywords

import json
import math
import os
import re
import sys
import threading
import time
from collections import deque

FORMAT = 1                                                       # "fullseye_timing" in the JSON
KINDS = ("compute", "read", "write", "display", "load", "start", "other")
RUNS = 7                                                         # repeats go on until there are this many ...
SECONDS = 1.0                                                    # ... and this much time was measured,
BUDGET = 30.0                                                    # but not longer than this (the second above has long passed then)
MOST_RUNS = 20_000
WIRE_STEPS = 200                                                 # steps that travel with a picture
#: Processor time moves in ticks. Windows says 100 ns and counts in 15.6 ms.
CPU_TICK_MS = 15.625 if os.name == "nt" else 0.001
_ns, _cpu, _own = time.perf_counter_ns, time.process_time_ns, time.thread_time_ns
_thread = threading.get_ident
_MODULE_START = _ns()
_seen = set()                                                    # (what, type, shape) that this process has computed before
_seen_lock = threading.Lock()


# --------------------------------------------------------------------------- #
# options and words
# --------------------------------------------------------------------------- #
def switched_off(option=None):
    """No measuring at all: ``--no-time`` (*option* false) or ``FULLSEYE_TIME=off``."""
    if option is not None:
        return not option
    return os.environ.get("FULLSEYE_TIME", "").strip().lower() in ("0", "off", "no", "false", "never")


_LIMIT = re.compile(r"\s*([0-9]*\.?[0-9]+(?:e[-+]?\d+)?)\s*(us|µs|μs|ms|s|sec|min)\s*$", re.I)


def parse_limit(text):
    """``"20ms"``, ``"0.02 s"``, ``"800us"`` as milliseconds. A number without a unit is refused: 20 could be seconds."""
    if text is None:
        return None
    found = _LIMIT.match(str(text))
    value = float(found.group(1)) * {"us": 1e-3, "µs": 1e-3, "μs": 1e-3, "ms": 1.0, "s": 1e3, "sec": 1e3, "min": 6e4}[
        found.group(2).lower()] if found else 0.0
    if not found or not math.isfinite(value) or value <= 0:
        raise ValueError("the limit %r is not a time: write a number above 0 with its unit, for example 20ms or 0.5s" % (text,))
    return value


def number(value):
    """*value* as a finite float that is not negative, else ``None``."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        try:
            value = value.item()                                 # a NumPy number
        except (AttributeError, ValueError):
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
    try:
        value = float(value)
    except OverflowError:
        return None
    return value if math.isfinite(value) and value >= 0 else None


def text_ms(ms):
    """Three digits and a unit: ``8.21 us``, ``0.482 ms``, ``12.4 ms``, ``1.24 s``, ``2 min 5 s``."""
    ms = number(ms)
    if ms is None:
        return "-"
    if ms == 0:
        return "0 ms"
    if ms < 0.00995:
        return "%s µs" % _three(ms * 1000)
    if ms < 999.5:
        return "%s ms" % _three(ms)
    if ms < 59_950:
        return "%s s" % _three(ms / 1000)
    seconds = round(ms / 1000)
    if seconds < 3600:
        return "%d min %d s" % divmod(seconds, 60)
    return "%d h %d min" % divmod(round(seconds / 60), 60)


def text_limit(ms):
    """A target as it was written: ``20 ms``, not ``20.0 ms``."""
    return "%g ms" % ms if 0.01 <= ms < 1000 else "%g s" % (ms / 1000) if 1000 <= ms < 60_000 else text_ms(ms)


def _three(value):
    if value >= 99.95:
        return "%.0f" % value
    return "%.1f" % value if value >= 9.995 else "%.2f" % value if value >= 0.9995 else "%.3f" % value


# --------------------------------------------------------------------------- #
# statistics
# --------------------------------------------------------------------------- #
def quantile(ordered, share):
    """Between the two nearest values of a sorted list."""
    at = (len(ordered) - 1) * share
    low = math.floor(at)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (at - low)


def _many(values):
    """The usable values as an array when there are so many that NumPy pays, else ``None``. It is loaded by then in every program that computes."""
    if len(values) < 10_000 or "numpy" not in sys.modules:
        return None
    import numpy as np
    try:
        array = np.fromiter(values, np.float64, len(values))
    except (TypeError, ValueError):
        return None
    return array[np.isfinite(array) & (array >= 0)]


def _stats_of_many(array):
    import numpy as np
    count, ordered = len(array), np.sort(array)
    q1, median, q3 = (float(quantile(ordered, share)) for share in (0.25, 0.5, 0.75))
    return {"median": median, "q1": q1, "q3": q3, "min": float(ordered[0]), "mean": float((array / count).sum()), "max": float(ordered[-1]),
            "p99": float(ordered[math.ceil(0.99 * count) - 1]), "jitter": float((np.abs(np.diff(array)) / (count - 1)).sum()), "runs": count}


def stats(values):
    """Median and quartiles (half of the runs lie between them), minimum, mean, maximum, the 99th percentile (nearest rank: below 100
    values it is the maximum) and the jitter: the mean change from one value to the next. ``None`` without a usable value."""
    values = list(values)
    many = _many(values)
    if many is not None and len(many) > 1:
        return _stats_of_many(many)
    values = [v for v in map(number, values) if v is not None]
    if not values:
        return None
    ordered, count = sorted(values), len(values)
    return {"median": quantile(ordered, 0.5), "q1": quantile(ordered, 0.25), "q3": quantile(ordered, 0.75), "min": ordered[0],
            "mean": math.fsum(v / count for v in ordered), "max": ordered[-1], "p99": ordered[math.ceil(0.99 * count) - 1],
            "jitter": math.fsum(abs(a - b) for a, b in zip(values, values[1:])) / (count - 1) if count > 1 else None, "runs": count}


#: "p99": 99 % of the runs keep the limit (with fewer than 100 runs: every one). "every": a single run over the limit fails.
RULES = ("p99", "every")


def parse_rule(rule):
    word = str(rule or "p99").strip().lower()
    word = {"all": "every", "max": "every", "once": "every", "99%": "p99", "99": "p99"}.get(word, word)
    if word not in RULES:
        raise ValueError("the rule of a limit is p99 (99 %% of the runs keep it) or every (one run over it fails), not %r" % (rule,))
    return word


def judge(values, limit, of="compute", rule="p99"):
    """Is the limit kept? *rule*: one of :data:`RULES`. The answer names the rule, the value that was compared (``value``: the 99th
    percentile, or the longest run) and how many runs were over."""
    if limit is None:
        return None
    rule = parse_rule(rule)
    values = list(values)
    many = _many(values)
    if many is not None and len(many) > 1:                       # 99 % keep it exactly when the 99th percentile does
        over = int((many > limit).sum())
        import numpy as np
        rank = len(many) if rule == "every" else math.ceil(0.99 * len(many))
        return {"ms": limit, "pass": len(many) - over >= rank, "over": over, "runs": len(many), "of": of, "rule": rule,
                "value": float(np.partition(many, rank - 1)[rank - 1])}
    values = [v for v in map(number, values) if v is not None]
    if not values:
        return None
    over = sum(v > limit for v in values)
    value = sorted(values)[len(values) - 1 if rule == "every" else math.ceil(0.99 * len(values)) - 1]
    return {"ms": limit, "pass": value <= limit, "over": over, "runs": len(values), "of": of, "rule": rule, "value": value}


def _judge_entry(entry, limit, of, rule):
    """:func:`judge` for the statistics alone, without the single runs. ``None`` when the number that decides is missing."""
    if limit is None:
        return None
    rule, runs = parse_rule(rule), entry["runs"]
    value = entry["max"] if rule == "every" else entry["p99"]
    if value is None:
        return None
    low, high = entry["min"], entry["max"]
    over = 0 if high is not None and high <= limit else runs if low is not None and low > limit else None
    return {"ms": limit, "pass": value <= limit, "over": over, "runs": runs, "of": of, "rule": rule, "value": value}


# --------------------------------------------------------------------------- #
# the clock
# --------------------------------------------------------------------------- #
class _Step:
    __slots__ = ("clock", "name", "kind", "start", "cpu", "own")

    def __init__(self, clock, name, kind):
        self.clock, self.name, self.kind = clock, name, kind

    def __enter__(self):
        self.cpu, self.own = _cpu(), _own()
        self.start = start = _ns()
        self.clock.now = (self.name, self.kind, start)
        return self

    def __exit__(self, kind, value, where):
        end = _ns()
        clock = self.clock                                       # one append of a tuple: safe from several threads
        clock.spans.append((self.name, self.kind, self.start, end, _thread(), _own() - self.own, _cpu() - self.cpu, clock.run))
        clock.now = None
        return False


class _Nothing:
    """A clock that measures nothing."""

    now, spans, run = None, (), 0

    def step(self, name, kind="compute"):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def __bool__(self):
        return False


NOTHING = _Nothing()


def clock(option=None, **more):
    """A :class:`Clock`, or one that measures nothing when the times are switched off."""
    return NOTHING if switched_off(option) else Clock(**more)


class Clock:
    """Remembers what took how long. A step costs two readings of three clocks and one append; nothing is computed before the report."""

    def __init__(self, begin=None):
        self.begin = _ns() if begin is None else begin
        self.spans, self.now, self.run = [], None, 0

    @classmethod
    def of_process(cls):
        """For a command: begins when the process began. What came before the first line of this module is the span ``start``."""
        begin = process_start()
        if begin is None:
            return cls(_MODULE_START)
        one = cls(begin)
        one.spans.append(("start", "start", begin, max(begin, _MODULE_START), _thread(), 0, 0, 0))
        return one

    def step(self, name, kind="compute"):
        """``with clock.step("median"):`` Steps of one kind may follow each other or run in several threads. A step inside another one of
        the same thread is kept for the picture of the run, but not counted twice."""
        return _Step(self, name, kind)

    def report(self, what="", picture=None, limit=None, device=None, cycles=None, first=None, notes=(), whole=True, rule=None):
        """The :class:`Report`. *picture*: the input (or ``(shape, type)``). *first*: was the first run cold? Left out: yes when this
        process has not computed the same steps on the same size and type before."""
        end, spans = _ns(), sorted(self.spans, key=lambda s: (s[2], -s[3]))
        runs, inner, open_until = {}, set(), {}
        for index, (name, kind, start, stop, thread, *_rest, run) in enumerate(spans):
            if kind != "compute":
                continue
            if stop <= open_until.get(thread, -1):
                inner.add(index)
                continue
            open_until[thread] = stop
            runs.setdefault(run, []).append(index)
        size = _size(picture)
        steps = [spans[i][0] for i in runs[min(runs)]] if runs else []
        if first is None and runs:
            key = (tuple(steps), size and size["type"], size and tuple(size["shape"]))
            with _seen_lock:
                first = key not in _seen
                _seen.add(key)
        rows, totals = [], {}
        for run, members in runs.items():
            totals[run] = _union([(spans[i][2], spans[i][3]) for i in members]) / 1e6
            beside = _beside(spans, members)
            for at, i in enumerate(members):
                if at == len(rows):
                    rows.append({"name": spans[i][0], "times": {}, "busy": [], "cpus": []})
                if rows[at]["name"] != spans[i][0]:              # a run that took another way
                    continue
                ms = (spans[i][3] - spans[i][2]) / 1e6
                rows[at]["times"][run] = ms
                cpu = spans[i][5 if i in beside else 6] / 1e6          # the whole process, or only this thread when others work, too
                if ms >= 10 * CPU_TICK_MS:
                    rows[at]["busy"].append(min(1.0, cpu / ms))
                    rows[at]["cpus"].append(cpu / ms)
        cold = min(runs) if runs and first else None
        warm = [totals[r] for r in sorted(runs) if r != cold]
        data = {"fullseye_timing": FORMAT, "what": str(what or " > ".join(steps)), "unit": "ms",
                "compute": _entry(warm, totals.get(cold)), "steps": [], "phases": {}, "picture": size,
                "megapixels_per_second": None, "machine": machine(device), "notes": [str(n) for n in notes]}
        for at, row in enumerate(rows):
            data["steps"].append({"name": row["name"], **_entry([row["times"][r] for r in sorted(row["times"]) if r != cold],
                                                                row["times"].get(cold)),
                                  "computing": _middle(row["busy"]), "busy_cpus": _middle(row["cpus"])})
        _shares(data["steps"])
        cpus = [r["cpus"] for r in rows if r["cpus"]]
        data["machine"]["busy_cpus"] = max((_middle(c) for c in cpus), default=None)
        shown = data["compute"]["median"]
        if shown and size and size["megapixels"]:
            data["megapixels_per_second"] = size["megapixels"] / shown * 1000
        phases = data["phases"]
        for kind in KINDS[1:-1]:
            members = [(s[2], s[3]) for s in spans if s[1] == kind]
            if members:
                phases[kind] = _union(members) / 1e6
        if whole:
            if runs:
                phases["compute"] = totals[min(runs)]
                if len(runs) > 1:
                    phases["repeat"] = math.fsum(t for r, t in totals.items() if r != min(runs))
            phases["whole"] = (end - self.begin) / 1e6
            phases["other"] = max(0.0, phases["whole"] - _union([(max(self.begin, s[2]), s[3]) for s in spans]) / 1e6)
        if cycles is not None:
            data["cycles"] = cycles.numbers()
        judged = cycles.values() if cycles is not None else warm or list(totals.values())
        data["limit"] = judge(judged, limit if limit is not None else getattr(cycles, "limit", None),
                              "cycle" if cycles is not None else "compute", rule or getattr(cycles, "rule", None))
        if data["limit"] and cycles is None and not warm:
            data["limit"]["of"] = "first run"
        trace = _trace(spans, self.begin, {i: at for r in runs.values() for at, i in enumerate(r)})
        return Report(data, trace, cycles.values() if cycles is not None else warm)


def _beside(spans, members):
    """The steps of a run during which another one was running. *members* are sorted by their start."""
    found, longest = set(), None
    for i in members:
        if longest is not None and spans[i][2] < spans[longest][3]:
            found |= {i, longest}
        if longest is None or spans[i][3] > spans[longest][3]:
            longest = i
    return found


def _union(pieces):
    """Length of the time that is covered at least once."""
    total, until = 0, -math.inf
    for start, end in sorted(pieces):
        if end > until:
            total += end - max(start, until)
            until = end
    return total


def _middle(values):
    return quantile(sorted(values), 0.5) if values else None


def _entry(warm, cold):
    entry = stats(warm) or dict.fromkeys(("median", "q1", "q3", "min", "mean", "max", "p99", "jitter"), None) | {"runs": 0}
    return {**entry, "first": cold}


def shown_ms(entry):
    """``(milliseconds, is it a cold first run?)`` of a step or of ``compute``."""
    return (entry["median"], False) if entry.get("median") is not None else (entry.get("first"), True)


def _shares(steps):
    """The part of each step in the sum of the steps; the slowest one is marked. Cold and warm times are never mixed in one sum."""
    warm = all(s["median"] is not None for s in steps)
    times = [s["median"] if warm else s["first"] for s in steps]
    if not steps or None in times:
        times = [shown_ms(s)[0] or 0.0 for s in steps]
    total = math.fsum(times)
    slowest = max(range(len(times)), key=times.__getitem__, default=None)
    for index, (step, ms) in enumerate(zip(steps, times)):
        step["share"] = ms / total if total else 0.0
        step["slowest"] = len(steps) > 1 and index == slowest


def _size(picture):
    if picture is None:
        return None
    shape, kind = (picture.shape, picture.dtype) if hasattr(picture, "shape") else picture
    shape = [int(v) for v in shape]
    height, width = (shape + [1, 1])[:2] if len(shape) < 3 or shape[-1] in (1, 2, 3, 4) else shape[-2:]
    pixels = width * height if len(shape) < 3 or shape[-1] in (1, 2, 3, 4) else math.prod(shape)
    return {"width": width, "height": height, "shape": shape, "type": str(kind), "megapixels": pixels / 1e6}


def machine(device=None):
    """Device and threads, as far as they are known: only libraries that are loaded already are asked."""
    threads, cv2 = {}, sys.modules.get("cv2")
    if cv2 is not None and hasattr(cv2, "getNumThreads"):
        threads["opencv"] = int(cv2.getNumThreads())
    pools = sys.modules.get("threadpoolctl")
    if pools is not None:
        for pool in pools.threadpool_info():
            threads[str(pool.get("internal_api") or "pool")] = int(pool.get("num_threads") or 0)
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        if os.environ.get(name, "").isdigit():
            threads[name] = int(os.environ[name])
    return {"device": str(device or "cpu"), "cpus": len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count(),
            "threads": threads, "busy_cpus": None}


def process_start():
    """When this process began, on the scale of ``time.perf_counter_ns``; ``None`` where the system does not say it well enough."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes as w
            kernel, times, now = ctypes.WinDLL("kernel32"), [w.FILETIME() for _ in range(4)], w.FILETIME()
            kernel.GetCurrentProcess.restype = w.HANDLE
            kernel.GetProcessTimes.argtypes = (w.HANDLE, *[ctypes.POINTER(w.FILETIME)] * 4)
            if not kernel.GetProcessTimes(kernel.GetCurrentProcess(), *map(ctypes.byref, times)):
                return None
            here = _ns()
            kernel.GetSystemTimePreciseAsFileTime(ctypes.byref(now))
            age = ((now.dwHighDateTime << 32 | now.dwLowDateTime) - (times[0].dwHighDateTime << 32 | times[0].dwLowDateTime)) * 100
        else:
            with open("/proc/self/stat", "rb") as file:          # in steps of 10 ms
                ticks = int(file.read().rsplit(b")", 1)[1].split()[19])
            here = _ns()
            age = time.clock_gettime_ns(time.CLOCK_BOOTTIME) - ticks * 1_000_000_000 // os.sysconf("SC_CLK_TCK")
    except (OSError, AttributeError, ValueError, IndexError):
        return None
    return here - age if 0 <= age < 86_400 * 10 ** 9 and here - age <= _MODULE_START + 20_000_000 else None


# --------------------------------------------------------------------------- #
# repeats
# --------------------------------------------------------------------------- #
def measure(run, clock=None, runs=RUNS, seconds=SECONDS, budget=BUDGET, on_run=None, results=True):
    """Call ``run(clock)`` again and again: the first run apart, then at least *runs* repeats and *seconds* of time (at most *budget*
    seconds). Returns ``(clock, first result, notes)``. *on_run(progress)* hears of every run."""
    clock = clock or Clock()
    clock.run = 0
    first = run(clock)
    if not any(s[1] == "compute" for s in clock.spans):          # the caller has named no steps
        raise ValueError("the function has measured no step: use clock.step(name) in it")
    begin, last, notes = _ns(), None, []
    progress = Progress(runs, seconds)
    while True:
        clock.run += 1
        last = None                                              # the memory of the result before is free again
        last = run(clock)
        spent = (_ns() - begin) / 1e9
        progress.done, progress.spent = clock.run, spent
        if on_run is not None:
            on_run(progress)
        if clock.run >= runs and spent >= seconds or spent >= budget or clock.run >= MOST_RUNS:
            break
    if clock.run < runs:
        notes.append("only %d repeats in %g s" % (clock.run, budget))
    if results and not same(first, last):
        notes.append("the result of the last run differs from the first: this operator does not give the same twice")
    clock.now = None
    return clock, first, notes


def same(one, other):
    """Bit by bit the same value (arrays, numbers and what is made of them)."""
    if type(one) is not type(other):
        return False
    if hasattr(one, "tobytes") and hasattr(one, "dtype"):
        return one.dtype == other.dtype and one.shape == other.shape and one.tobytes() == other.tobytes()
    if isinstance(one, dict):
        return one.keys() == other.keys() and all(same(one[k], other[k]) for k in one)
    if isinstance(one, (list, tuple)):
        return len(one) == len(other) and all(map(same, one, other))
    return one is other or one == other or one != one and other != other


class Progress:
    """How far is it, and how long will it still take? ``left()`` answers only when it can be known: equal parts, three of them done.

    ``expected`` (seconds per step, from an earlier run of the same steps on the same size) lets a pipeline know it, too."""

    def __init__(self, parts=None, seconds=0.0, expected=None):
        self.parts, self.seconds, self.expected, self.done, self.spent = parts, seconds, expected, 0, 0.0

    def left(self, in_step=0.0):
        if self.expected:
            return max(0.0, sum(self.expected[self.done:]) - in_step) if self.done < len(self.expected) else 0.0
        if not self.parts or self.done < 3 or self.spent <= 0:
            return None
        return max(0.0, self.spent / self.done * (self.parts - self.done), self.seconds - self.spent)


class Cycles:
    """Live or repeated processing: one ``tick()`` per picture. Keeps the last *keep* cycles.

        cycles = Cycles(limit="33ms")
        while camera:
            with cycles.work():
                out = process(camera.read())
            fullseye.show(out, timing=cycles)
            cycles.tick()
    """

    def __init__(self, keep=1000, limit=None, rule="p99"):
        self.rule = parse_rule(rule)
        self.limit = parse_limit(limit) if isinstance(limit, str) else limit
        self._cycles, self._works = deque(maxlen=max(2, int(keep))), deque(maxlen=max(2, int(keep)))      # the same cycles in both
        self._last, self._work, self._open, self.count = None, None, None, 0

    def tick(self, now=None):
        now = _ns() if now is None else now
        if self._last is not None:
            self._cycles.append((now - self._last) / 1e6)
            self._works.append(None if self._open is None else self._open / 1e6)
            self.count += 1
        self._last, self._open = now, None                       # work before the first tick belongs to no whole cycle

    def work(self):
        return self

    def __enter__(self):
        self._work = _ns()

    def __exit__(self, *_):
        self._open = (self._open or 0) + _ns() - self._work       # it counts when its cycle is complete
        return False

    def values(self):
        return list(self._cycles)

    def numbers(self):
        """Cycle time in milliseconds, pictures per second, and the processing inside the cycle (of the complete cycles in which there was any)."""
        entry = stats(self._cycles)
        if entry is None:
            return None
        work = stats(self._works)
        return {**entry, "pictures_per_second": 1000 / entry["mean"] if entry["mean"] else None, "total": self.count,
                "work": work and {k: work[k] for k in ("median", "max", "runs")}}

    def wire(self):
        entry = self.numbers()
        work = entry and entry.pop("work")
        return {"ms": work["median"] if work else None, "cycle": entry, "limit": judge(self._cycles, self.limit, "cycle", self.rule)}

    def report(self, what="live", picture=None):
        clock = Clock()
        return clock.report(what, picture, cycles=self, whole=False)


class Watch:
    """Tells somebody about long work while it runs: ``send({"elapsed", "step", "number", "of", "left"})`` from a thread of its own, first
    after *after* seconds, then when the step changes and every two seconds. The work itself only writes one name (``clock.now``)."""

    def __init__(self, clock, send, of=None, progress=None, after=0.5, every=0.2):
        self.clock, self.send, self.of, self.progress = clock, send, of, progress
        self.after, self.every, self.told, self._stop = after, every, 0, threading.Event()
        self._begin = _ns()
        self._thread = threading.Thread(target=self._run, name="fullseye-time", daemon=True)

    def __enter__(self):
        if self.clock:
            self._thread.start()
        return self

    def facts(self):
        now, here = self.clock.now, _ns()
        done = sum(1 for s in list(self.clock.spans) if s[1] == "compute" and s[7] == self.clock.run)
        facts = {"elapsed": round((here - self._begin) / 1e9, 3)}
        if now:
            facts["step"] = now[0]
            if self.of and now[1] == "compute":
                facts.update(number=min(done + 1, self.of), of=self.of)
        if self.progress is not None:
            if self.progress.expected:
                self.progress.done = done
            left = self.progress.left((here - now[2]) / 1e9 if now else 0.0)
            if left is not None:
                facts["left"] = round(left, 3)
        return facts

    def _run(self):
        wait, before, last = self.after, None, 0.0
        while not self._stop.wait(wait):
            wait, facts = self.every, self.facts()
            mark = facts.get("step"), facts.get("number"), "left" in facts
            if mark != before or time.monotonic() - last > 2:
                before, last = mark, time.monotonic()
                try:
                    self.send(facts)
                    self.told += 1
                except Exception:                                # noqa: BLE001 - whoever listens has gone; the work goes on
                    return

    def __exit__(self, *_):
        self._stop.set()
        if self._thread.ident:
            self._thread.join(2)
        if self.told:
            try:
                self.send({"done": True})
            except Exception:                                    # noqa: BLE001
                pass
        return False


# --------------------------------------------------------------------------- #
# the report
# --------------------------------------------------------------------------- #
def _trace(spans, begin, counted):
    """The spans as plain lists for the pane: milliseconds after *begin*; ``computing`` is the busy part, -1 when it is not known.
    *counted*: the steps that make up a run, with their position in it (-1: not one of them)."""
    names, lanes, trace = {}, {}, {k: [] for k in ("start", "end", "name", "lane", "kind", "run", "computing", "step")}
    alone = len({s[4] for s in spans if s[1] == "compute"}) < 2
    for index, (name, kind, start, end, thread, own, cpu, run) in enumerate(spans):
        ms = (end - start) / 1e6
        trace["start"].append((start - begin) / 1e6)
        trace["end"].append((end - begin) / 1e6)
        trace["name"].append(names.setdefault(str(name)[:80], len(names)))
        trace["lane"].append(lanes.setdefault(thread, len(lanes)))
        trace["kind"].append(KINDS.index(kind) if kind in KINDS else KINDS.index("other"))
        trace["run"].append(run if index in counted else -1)
        trace["step"].append(counted.get(index, -1))
        trace["computing"].append(min(1.0, (cpu if alone else own) / 1e6 / ms) if ms >= 10 * CPU_TICK_MS and kind != "start" else -1.0)
    return {**trace, "names": list(names), "lanes": len(lanes)}


class Report:
    """What was measured. ``data`` is the JSON, ``trace`` the bars over time, ``samples`` the single runs (or cycles) in milliseconds."""

    def __init__(self, data, trace=None, samples=()):
        self.data, self.trace, self.samples = data, trace or _trace((), 0, {}), [float(v) for v in samples]
        self.earlier = None                                      # another report to compare with

    def __repr__(self):
        return self.line()

    def as_dict(self, full=False):
        """Plain JSON, rounded to 0.1 us except for the numbers that decide about a limit. *full* rounds nothing and adds the single runs and
        every bar, so that :meth:`load` brings all of it back."""
        tidy = _plain if full else _round
        data = tidy(self.data)
        if self.earlier is not None:
            data["comparison"] = tidy(compare(self.earlier, self))
        if full:
            data.update(samples=_plain(self.samples), trace=_plain(self.trace))
        return data

    def judged(self, limit, rule="p99"):
        """The same report with another limit (milliseconds; ``None`` takes it away) or another rule. It is judged by its single runs; a report
        that came without them by its longest run or its 99th percentile, and ``over`` is ``None`` when they do not say how many were over."""
        entry, of = (self.data["cycles"], "cycle") if self.data.get("cycles") else (self.data["compute"], "compute")
        if self.samples or not entry["runs"]:
            cold = [v for v in (entry.get("first"),) if v is not None]
            found = judge(self.samples or cold, limit, of if self.samples else "first run", rule)
        else:
            found = _judge_entry(entry, limit, of, rule)
        data = dict(self.data, limit=found)
        one = Report(data, self.trace, self.samples)
        one.earlier = self.earlier
        return one

    def save(self, path):
        """Complete or not at all: when it fails the file that was there before stays."""
        from defs_io import write_output
        text = json.dumps(self.as_dict(True), ensure_ascii=False, allow_nan=False).encode("utf-8")

        def write(temporary):
            with open(temporary, "wb") as file:
                file.write(text)
        write_output(path, write)

    @classmethod
    def load(cls, source):
        """From a file or a dict. ``ValueError`` with one sentence when it is none of ours or damaged."""
        name = "this"
        if not isinstance(source, dict):
            name = os.path.basename(os.fspath(source))
            with open(source, encoding="utf-8") as file:
                try:
                    source = json.load(file)
                except (ValueError, RecursionError):
                    raise ValueError("%s is no timing report: it cannot be read as JSON" % name) from None
        if not isinstance(source, dict) or source.get("fullseye_timing") != FORMAT:
            raise ValueError("%s is no timing report of Fullseye (fullseye_timing=%d is missing)" % (name, FORMAT))
        try:
            data = _checked(source)
            trace = _checked_trace(source.get("trace"))
            samples = [v for v in map(number, source.get("samples") or ()) if v is not None]
        except (KeyError, TypeError, ValueError, AttributeError, IndexError) as exc:
            raise ValueError("%s is a damaged timing report (%s: %s)" % (name, type(exc).__name__, exc)) from None
        return cls(data, trace, samples)

    # -- for a picture in a window -------------------------------------------------- #
    def wire(self, step=None, rate=False):
        """The few numbers that travel with a picture: of the whole computation, or of the step with this index."""
        steps = self.data["steps"]
        entry = steps[step] if step is not None and 0 <= step < len(steps) else self.data["compute"]
        ms, cold = shown_ms(entry)
        size = self.data["picture"] or {}
        return {"ms": ms, "first": cold, "runs": entry["runs"], "low": entry["q1"], "high": entry["q3"], "step": step,
                "megapixels": size.get("megapixels"), "rate": bool(rate), "limit": self.data.get("limit"),
                "steps": [[s["name"][:60], shown_ms(s)[0]] for s in steps[:WIRE_STEPS]], "more": max(0, len(steps) - WIRE_STEPS)}

    # -- for the console and the AI model ------------------------------------------- #
    def line(self):
        """One line: the computation, picture and machine, then the rest under its own names."""
        d, parts = self.data, []
        c, cycles = d["compute"], d.get("cycles")
        if cycles:
            parts.append("cycle mean %s (min %s, max %s, p99 %s, jitter %s), %.3g pictures/s" % (
                *(text_ms(cycles[k]) for k in ("mean", "min", "max", "p99", "jitter")), cycles["pictures_per_second"] or 0))
        elif c["median"] is not None:
            parts.append("compute median %s (%s-%s, %d run%s%s)" % (
                text_ms(c["median"]), _bare(c["q1"], c["median"]), _bare(c["q3"], c["median"]), c["runs"], "" if c["runs"] == 1 else "s",
                "; first %s" % text_ms(c["first"]) if c["first"] is not None else ""))
        elif c["first"] is not None:
            parts.append("compute %s (first run, cold: not the speed of the operator, --time measures that)" % text_ms(c["first"]))
        slow = next((s for s in d["steps"] if s.get("slowest")), None)
        if slow:
            parts.append("slowest %s %.0f %%" % (slow["name"], slow["share"] * 100))
        size, box = d["picture"], d["machine"]
        if size:
            parts.append("%d x %d %s%s, %s%s" % (size["width"], size["height"], size["type"],
                         ", %s MP/s" % _three(d["megapixels_per_second"]) if d["megapixels_per_second"] else "", box["device"],
                         " x%.1f" % box["busy_cpus"] if box.get("busy_cpus") else ""))
        phases = d["phases"]
        rest = ["%s %s" % (k, text_ms(phases[k])) for k in ("start", "load", "read", "write", "display", "repeat", "whole") if k in phases]
        parts += [", ".join(rest)] if rest else []
        if d.get("limit"):
            parts.append(limit_text(d["limit"]))
        if self.earlier is not None:
            parts.append(compare(self.earlier, self)["sentence"])
        return "time: " + " | ".join(parts + d["notes"])


def _bare(ms, like):
    """A number without its unit when that is the unit of *like*."""
    text, unit = text_ms(ms), text_ms(like).split(" ")[1:]
    return text.split(" ")[0] if text.split(" ")[1:] == unit else text


def limit_text(limit):
    every = limit.get("rule") == "every" or 0 < limit["runs"] < 100
    return "limit %s: %s (%s%s%s)" % (
        text_limit(limit["ms"]), "pass" if limit["pass"] else "FAIL", "every run must keep it" if every else "99 % of the runs must keep it",
        ", %s %s" % ("longest" if every else "p99", text_ms(limit["value"])) if limit.get("value") is not None else "",
        ", %d of %d over" % (limit["over"], limit["runs"]) if limit["over"] else "")


#: A limit is compared with these: rounded to 0.1 us they could change the verdict.
_DECIDE = frozenset(("min", "max", "p99", "first", "ms", "value"))


def _round(value, digits=4):
    if isinstance(value, float):
        return None if not math.isfinite(value) else value if digits is None else round(value, digits)
    if isinstance(value, dict):
        return {str(k): _round(v, None if k in _DECIDE else digits) for k, v in value.items()}
    return [_round(v, digits) for v in value] if isinstance(value, (list, tuple)) else value


def _plain(value):
    """For JSON: every digit stays, only what JSON cannot say becomes ``None``."""
    return _round(value, None)


_ENTRY = ("median", "q1", "q3", "min", "mean", "max", "p99", "jitter", "first")


def _checked_entry(entry):
    return {**{k: number(entry.get(k)) for k in _ENTRY}, "runs": int(number(entry.get("runs")) or 0)}


def _checked_work(work):
    if not isinstance(work, dict) or number(work.get("median")) is None:
        return None
    return {"median": number(work["median"]), "max": number(work.get("max")), "runs": int(number(work.get("runs")) or 0)}


def _checked(d):
    """The known fields in their types; numbers that are no times become ``None``."""
    data = {"fullseye_timing": FORMAT, "what": str(d.get("what") or "")[:400], "unit": "ms", "compute": _checked_entry(d["compute"]),
            "steps": [], "phases": {str(k): number(v) for k, v in (d.get("phases") or {}).items() if number(v) is not None and k in
                                    (*KINDS, "repeat", "whole")},
            "picture": None, "megapixels_per_second": number(d.get("megapixels_per_second")),
            "machine": {"device": str((d.get("machine") or {}).get("device") or "cpu")[:40],
                        "cpus": (d.get("machine") or {}).get("cpus"), "threads": dict((d.get("machine") or {}).get("threads") or {}),
                        "busy_cpus": number((d.get("machine") or {}).get("busy_cpus"))},
            "notes": [str(n)[:200] for n in (d.get("notes") or [])[:10]], "limit": clean_limit(d.get("limit"))}
    for step in d.get("steps") or []:
        data["steps"].append({"name": str(step["name"])[:80], **_checked_entry(step), "computing": number(step.get("computing")),
                              "busy_cpus": number(step.get("busy_cpus"))})
    _shares(data["steps"])
    if d.get("picture"):
        p = d["picture"]
        data["picture"] = _size((p.get("shape") or [p["height"], p["width"]], p.get("type")))
    if d.get("cycles"):
        c = d["cycles"]
        data["cycles"] = {**_checked_entry(c), "pictures_per_second": number(c.get("pictures_per_second")),
                          "total": int(number(c.get("total")) or 0), "work": _checked_work(c.get("work"))}
        if data["cycles"]["mean"] is None:
            del data["cycles"]
    return data


def _checked_trace(t):
    if not t:
        return None
    count, names = len(t["start"]), [str(n)[:80] for n in t["names"]]
    lists = {k: list(t[k]) for k in ("start", "end", "name", "lane", "kind", "run", "computing", "step")}
    if any(len(v) != count for v in lists.values()):
        raise ValueError("the bars do not have the same number of values")
    good = [i for i in range(count) if number(lists["start"][i]) is not None and number(lists["end"][i]) is not None
            and lists["end"][i] >= lists["start"][i] and 0 <= lists["name"][i] < len(names) and 0 <= lists["kind"][i] < len(KINDS)
            and 0 <= lists["lane"][i] < 100_000]
    return {**{k: [v[i] for i in good] for k, v in lists.items()}, "names": names,
            "lanes": 1 + max((lists["lane"][i] for i in good), default=-1)}


def clean_limit(limit):
    if not isinstance(limit, dict) or not number(limit.get("ms")):
        return None
    over = number(limit.get("over"))                             # None: not known
    return {"ms": number(limit["ms"]), "pass": bool(limit.get("pass")), "over": None if over is None else int(over),
            "runs": int(number(limit.get("runs")) or 0), "of": str(limit.get("of") or "compute")[:20],
            "rule": "every" if limit.get("rule") == "every" else "p99", "value": number(limit.get("value"))}


def wire(timing):
    """Anything that says how long it took, checked, as the small dict beside a picture: a report, :class:`Cycles`, a number of
    milliseconds or such a dict. ``None`` when there is no usable time in it: wrong numbers never stop a picture."""
    if hasattr(timing, "wire"):
        timing = timing.wire()
    if not isinstance(timing, dict):
        ms = number(timing)
        if ms is None:
            return None
        timing = {"ms": ms, "runs": 1}
    result = {k: number(timing.get(k)) for k in ("ms", "low", "high", "megapixels", "runs", "more")}
    result.update(first=bool(timing.get("first")), rate=bool(timing.get("rate")), steps=[], limit=clean_limit(timing.get("limit")))
    step = number(timing.get("step"))
    result["step"] = None if step is None else int(step)
    steps = timing.get("steps")
    for one in (steps if isinstance(steps, (list, tuple)) else ())[:WIRE_STEPS]:
        if isinstance(one, (list, tuple)) and len(one) == 2:
            result["steps"].append([str(one[0])[:60], number(one[1])])
    cycle = timing.get("cycle")
    if isinstance(cycle, dict) and number(cycle.get("mean")):
        result["cycle"] = {k: number(cycle.get(k)) for k in ("mean", "min", "max", "p99", "jitter", "pictures_per_second", "runs")}
    return result if result["ms"] is not None or result["steps"] or "cycle" in result else None


# --------------------------------------------------------------------------- #
# two runs
# --------------------------------------------------------------------------- #
def compare(before, now):
    """Faster or slower? Only said when both have at least seven warm runs and the middle halves of the runs do not touch each other.
    ``verdict``: faster, slower, same, unknown; ``ratio`` = before / now (2 = twice as fast)."""
    a, b = before.data, now.data
    result = _verdict(a["compute"], b["compute"])
    result["differs"] = [name for name, x, y in (
        ("picture size", (a["picture"] or {}).get("shape"), (b["picture"] or {}).get("shape")),
        ("data type", (a["picture"] or {}).get("type"), (b["picture"] or {}).get("type")),
        ("device", a["machine"]["device"], b["machine"]["device"]), ("threads", a["machine"]["threads"], b["machine"]["threads"]),
        ("steps", [s["name"] for s in a["steps"]], [s["name"] for s in b["steps"]])) if x != y]
    left, rows = list(a["steps"]), []
    for step in b["steps"]:                                      # the same name in the same order; a new step has no partner
        partner = next((i for i, s in enumerate(left) if s["name"] == step["name"]), None)
        rows.append({"name": step["name"], **(_verdict(left[partner], step) if partner is not None else _verdict(None, step))})
        if partner is not None:
            left = left[partner + 1:]
    result["steps"] = rows
    words = {"faster": "%.3g times faster than before", "slower": "%.3g times slower than before"}
    ratio = result["ratio"]
    result["sentence"] = (words[result["verdict"]] % (ratio if result["verdict"] == "faster" else 1 / ratio) if result["verdict"] in words
                          else "no clear difference to before" if result["verdict"] == "same" else "not comparable with before: too few runs")
    if result["differs"]:
        result["sentence"] += " (but different: %s)" % ", ".join(result["differs"])
    return result


def _verdict(a, b):
    before, now = a and a["median"], b["median"]
    result = {"before": before, "now": now, "ratio": before / now if before and now else None, "verdict": "unknown"}
    if result["ratio"] and min(a["runs"], b["runs"]) >= RUNS and None not in (a["q1"], a["q3"], b["q1"], b["q3"]):
        result["verdict"] = "faster" if b["q3"] < a["q1"] else "slower" if b["q1"] > a["q3"] else "same"
    return result


# --------------------------------------------------------------------------- #
# steps of Fullseye; the MCP server
# --------------------------------------------------------------------------- #
def run_steps(image, stages, clock, each=None, device="cpu", **options):
    """``api.run_pipeline`` with a time for every step: the same body (``_pipeline_steps``) is walked by hand, so the results are the same bit
    by bit. *each(value, name)* sees every value outside the measured time. On a GPU the chain stays there and has one time for all."""
    import api
    names = [s if isinstance(s, str) else s[0] for s in stages]
    if api.resolve_device(device) != "cpu":
        with clock.step(" > ".join(names)[:80]):
            value = api.run_pipeline(image, stages, device=device, on_error="raise", **options)
        if each is not None:
            each(value, " > ".join(names))
        return value
    with clock.step("check", "other"):
        image, norm, ops_ = api._prepare_pipeline(image, stages, 0.5, 0.5, "raise")
    walk, value = api._pipeline_steps(image, norm, ops_, True, "raise", api._fast_on(None)), image
    for name, *_knobs in norm:
        with clock.step(name):
            value = next(walk)
        if each is not None:
            each(value, name)
    return value


_local = threading.local()


def step(name, kind="compute"):
    """A step of the tool call that runs in this thread; measures nothing outside of :func:`tool_call`."""
    return (getattr(_local, "clock", None) or NOTHING).step(name, kind)


class tool_call:
    """``with tool_call() as call: result = _apply(...)`` and then ``call.attach(result)``: the MCP answer gets the same line in its text
    and the same numbers under ``structuredContent.timing`` as the command line."""

    def __init__(self, option=None):
        self.clock, self.picture, self.device = clock(option), None, None

    def __enter__(self):
        self.before, _local.clock = getattr(_local, "clock", None), self.clock
        return self

    def __exit__(self, *_):
        _local.clock = self.before
        return False

    def attach(self, result, picture=None, room=None):
        """*room*: bytes that the structured part may have; the numbers stay out rather than push the answer over it."""
        if not self.clock or not any(s[1] == "compute" for s in self.clock.spans) or result.get("isError"):
            return result
        report = self.clock.report(picture=picture, device=self.device)
        for part in result.get("content") or ():
            if part.get("type") == "text":
                part["text"] += "\n" + report.line().replace("--time measures that", "call it again for a warm run")
                break
        content = result.get("structuredContent")
        if isinstance(content, dict):
            timing = report.as_dict()
            if room is None or len(json.dumps({**content, "timing": timing}, ensure_ascii=False).encode()) <= room:
                content["timing"] = timing
        return result


# --------------------------------------------------------------------------- #
# the message for the pane "timing"
# --------------------------------------------------------------------------- #
OPTIONS = ("limit", "rule")
FILES = (".timing.json",)


@_kind_keywords(sort="data_kind")
def pack(value, kind=None, data_kind=None, labels=False, append=False, title="", limit=None, rule=None):
    """The message of one report for a window, or ``None`` when *value* is something else. A file is taken when it is called
    ``*.timing.json``. *limit* ("20ms") and *rule* ("p99" or "every") judge it anew."""
    if isinstance(value, Cycles):
        value = value.report()
    elif isinstance(value, (str, os.PathLike)):
        if not str(os.fspath(value)).lower().endswith(".timing.json"):
            return None
        from fullseye_view_kinds import _name_to_read
        path = _name_to_read(os.path.abspath(os.path.expanduser(os.fspath(value))))
        if not os.path.isfile(path):
            raise FileNotFoundError("no file %s" % path)
        value = Report.load(path)
    elif isinstance(value, dict) and "fullseye_timing" in value:
        value = Report.load(value)
    if not isinstance(value, Report):
        return None
    if limit is not None or rule is not None:
        old = value.data.get("limit") or {}
        if limit is None and not old:
            raise ValueError("a rule needs a limit, for example limit=20ms")
        value = value.judged(parse_limit(limit) if limit is not None else old["ms"], rule or old.get("rule"))
    d = value.data
    if not d["steps"] and not d.get("cycles") and not value.trace["start"]:
        raise ValueError("the timing report is empty: nothing was measured")
    meta, arrays = {"type": "timing", "note": value.line()[6:206], "parts": []}, []
    _put(meta, arrays, "now", value)
    if value.earlier is not None:
        _put(meta, arrays, "before", value.earlier)
        meta["comparison"] = _plain(compare(value.earlier, value))
    return {"kind": "timing", "label": "", "meta": meta, "arrays": arrays}


def _put(meta, arrays, who, report):
    import numpy as np
    data = _plain(report.data)
    data["steps"] = data["steps"][:2000]                         # the message has a line of 1 MB for the words
    names = report.trace["names"][:4000]
    meta[who] = {"data": data, "names": names, "lanes": report.trace["lanes"]}
    for key, kind in (("start", "<f8"), ("end", "<f8"), ("samples", "<f8"), ("name", "<i4"), ("lane", "<i4"), ("run", "<i4"), ("computing", "<f4"),
                      ("kind", "<i4"), ("step", "<i4")):
        array = np.asarray(report.samples if key == "samples" else report.trace[key], np.dtype(kind))
        if array.size:
            meta["parts"].append([who, key])
            arrays.append(np.minimum(array, len(names) - 1) if key == "name" else array)


# --------------------------------------------------------------------------- #
# long work: to the window, or to the terminal
# --------------------------------------------------------------------------- #
def window_sender(window=None, server=None):
    """``send`` for :class:`Watch`: the running time appears in the open window *window* ("main"). Never opens a window or starts a viewer."""
    header = {}

    def send(facts):
        import fullseye_view
        from fullseye_view_owner import process
        if not header:
            if fullseye_view.why_not():
                return
            header.update(do="busy", owner=fullseye_view._owner(), window=window or "main", server=server, worker=process(os.getpid()))
        try:
            fullseye_view.request(dict(header, work=facts), start=False, seconds=2.0)
        except (ValueError, fullseye_view.ViewError):
            pass                                                 # no such window, or it does not answer now: the work is not disturbed
    return send


def terminal_sender(stream=None):
    """``send`` for :class:`Watch`: one line that is written over, only on a real terminal."""
    stream = stream or sys.stderr

    def send(facts):
        if stream is None or not stream.isatty():
            return
        text = "" if facts.get("done") else "running %.1f s%s%s%s" % (
            facts["elapsed"], ", step %d of %d" % (facts["number"], facts["of"]) if facts.get("of") else "",
            ": %s" % facts["step"] if facts.get("step") else "", ", about %.1f s left" % facts["left"] if "left" in facts else "")
        stream.write("\r\x1b[K" + text)
        stream.flush()
    return send
