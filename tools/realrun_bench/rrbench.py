#!/usr/bin/env python3
# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Standalone, fixed-condition benchmark of run morphology (numpy + standard library only).

    python3 rrbench.py --impl dense_numpy --impl path/to/my_adapter.py:opt=value \
        [--suite quick|standard|full] [--cases REGEX] [--family binary,grey] \
        [--threads 1,4] [--repeat 5] [--out results.jsonl] [--table results.txt]
    python3 rrbench.py --list [--suite full]
    python3 rrbench.py --compare a.jsonl b.jsonl

See README.md (adapter interface, exchange format, output format).
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

import rrb_cases as C  # noqa: E402
import rrb_exchange as X  # noqa: E402
import rrb_reference as REF  # noqa: E402

BENCH = "rrbench"
BENCH_VERSION = "1.0"


# ===================================================================== machine ===
SIMD_FLAGS = ("sse4_2", "avx2", "avx512f", "avx512bw", "neon", "asimd")

# IsProcessorFeaturePresent ids (winnt.h) of the SIMD flags reported on Windows
_WIN_PF = {"sse4_2": 38, "avx2": 40, "avx512f": 41}


def _cpu_linux(path="/proc/cpuinfo"):
    """``(model name or None, flags)`` from /proc/cpuinfo (empty when it is missing)."""
    cpu, flags = None, set()
    try:
        with open(path) as fh:
            for line in fh:
                if line.startswith("model name") and cpu is None:
                    cpu = line.split(":", 1)[1].strip()
                elif line.startswith(("flags", "Features")):
                    flags = set(line.split(":", 1)[1].split())
                    break
    except OSError:
        pass
    return cpu, flags


def _cpu_windows(env=None):
    """``(model name or None, flags)`` on Windows: the registry's processor name (else
    ``%PROCESSOR_IDENTIFIER%``) and the SIMD flags that ``IsProcessorFeaturePresent``
    reports."""
    env = os.environ if env is None else env
    cpu, flags = None, set()
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            cpu = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip() or None
    except (ImportError, OSError):
        pass
    if not cpu:
        cpu = env.get("PROCESSOR_IDENTIFIER") or None
    try:
        import ctypes
        present = ctypes.windll.kernel32.IsProcessorFeaturePresent
        flags = {f for f, pf in _WIN_PF.items() if present(pf)}
    except (ImportError, AttributeError, OSError):
        pass
    return cpu, flags


def machine_info(system=None):
    system = system or platform.system()
    cpu, flags = (_cpu_windows() if system == "Windows" else _cpu_linux())
    cpu = cpu or platform.processor() or platform.machine()
    if hasattr(os, "process_cpu_count"):            # Python 3.13+: honours the affinity
        usable = os.process_cpu_count() or 1
    else:
        try:
            usable = len(os.sched_getaffinity(0))
        except AttributeError:                      # Windows, macOS
            usable = os.cpu_count() or 1
    info = {
        "cpu": cpu,
        "logical_cores": os.cpu_count() or 1,
        "usable_cores": usable,
        "simd": sorted(f for f in flags if f in SIMD_FLAGS),
        "os": platform.system() + " " + platform.release(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "numpy": np.__version__,
    }
    key = json.dumps([info["cpu"], info["logical_cores"], info["arch"], info["os"]])
    info["machine_id"] = hashlib.sha1(key.encode()).hexdigest()[:12]
    return info


# ==================================================================== adapters ===
_OPT_SEP = re.compile(r":(?=[A-Za-z_][A-Za-z0-9_]*=)")
_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")


def parse_impl_spec(spec):
    """``--impl`` value -> ``(adapter name or path, {option: value})``.

    ``NAME``, ``PATH.py``, then optionally ``:key=value,key=value``.  The options start at the
    first ``:`` that is followed by ``key=``, so a Windows drive letter (``C:\\x\\a.py``) and
    paths inside option values (``lib=C:\\b\\x.dll``) are kept whole.  Values cannot contain
    commas."""
    spec = spec.strip()
    if os.path.isfile(spec):
        return spec, {}
    if spec.endswith(":") and len(spec) > 2:           # "NAME:" = no options
        spec = spec[:-1]
    start = 2 if _DRIVE.match(spec) else 0
    m = _OPT_SEP.search(spec, start)
    if m is None:
        return spec, {}
    path, optstr = spec[:m.start()], spec[m.end():]
    opts = {}
    for kv in optstr.split(","):
        if not kv.strip():
            continue
        k, sep, v = kv.partition("=")
        if not sep:
            raise SystemExit("bad adapter option %r in %r (want key=value)" % (kv, spec))
        opts[k.strip()] = v.strip()
    return path, opts


class Adapter:
    """Loaded adapter module + its options."""

    def __init__(self, spec):
        path, opts = parse_impl_spec(spec)
        if not path.endswith(".py"):
            path = os.path.join(HERE, "adapters", path + ".py")
        if not os.path.isfile(path):
            raise SystemExit("adapter not found: %s" % path)
        modname = "rrb_adapter_%s" % hashlib.sha1(spec.encode()).hexdigest()[:10]
        sp = importlib.util.spec_from_file_location(modname, path)
        mod = importlib.util.module_from_spec(sp)
        sys.modules[modname] = mod
        sp.loader.exec_module(mod)
        self.mod = mod
        self.spec = spec
        if hasattr(mod, "configure"):
            mod.configure(**opts)
        elif opts:
            raise SystemExit("adapter %s takes no options" % path)
        self.name = getattr(mod, "name")
        for fn in ("supports", "prepare", "run", "to_dense"):
            if not callable(getattr(mod, fn, None)):
                raise SystemExit("adapter %s lacks %s()" % (path, fn))

    def available(self):
        if hasattr(self.mod, "available"):
            try:
                res = self.mod.available()
            except Exception as exc:  # noqa: BLE001
                return False, "available() raised %r" % (exc,)
            if isinstance(res, tuple):
                return bool(res[0]), str(res[1])
            return bool(res), ""
        return True, ""

    @property
    def threaded(self):
        return bool(getattr(self.mod, "threaded", False))

    def set_threads(self, n):
        if hasattr(self.mod, "set_threads"):
            self.mod.set_threads(int(n))

    @property
    def border(self):
        """Erosion rule at the array edge (``ignore`` unless the adapter declares one)."""
        fn = getattr(self.mod, "border_rule", None)
        if callable(fn):
            b = fn()
        else:
            b = getattr(self.mod, "border", "ignore")
        if b not in REF.BORDERS:
            raise SystemExit("adapter %s: border must be one of %r" % (self.name, REF.BORDERS))
        return b

    def describe(self):
        if hasattr(self.mod, "describe"):
            try:
                return str(self.mod.describe())
            except Exception as exc:  # noqa: BLE001
                return "describe() raised %r" % (exc,)
        return ""


# ====================================================================== inputs ===
class Inputs:
    """What ``prepare`` receives.  Dense arrays are read-only; the exchange-format runs are
    built on first access (untimed)."""

    def __init__(self, a=None, b=None, values=None, domain=None, shape=None):
        self.a = a
        self.b = b
        self.values = values
        self.domain = domain
        self.shape = shape
        for arr in (a, b, values, domain):
            if arr is not None:
                arr.setflags(write=False)
        self._ra = None
        self._rb = None

    @property
    def runs_a(self):
        if self._ra is None and self.a is not None:
            self._ra = X.from_dense(self.a)
        return self._ra

    @property
    def runs_b(self):
        if self._rb is None and self.b is not None:
            self._rb = X.from_dense(self.b)
        return self._rb


class Store:
    """Inputs (regenerated, kept in memory per input id) and references (cached on disk)."""

    def __init__(self, cache_dir):
        self.cache_dir = cache_dir
        self.inputs = {}

    def binary(self, input_id):
        key = ("bin", input_id)
        if key not in self.inputs:
            if len(self.inputs) > 6:
                self.inputs.clear()
            self.inputs[key] = np.ascontiguousarray(C.make_binary(input_id))
        return self.inputs[key]

    def pair_b(self, pid):
        key = ("pair", pid)
        if key not in self.inputs:
            self.inputs[key] = np.ascontiguousarray(C.make_pair_b(pid))
        return self.inputs[key]

    def grey(self, gid):
        key = ("grey", gid)
        if key not in self.inputs:
            self.inputs[key] = C.make_grey(gid)
        return self.inputs[key]

    def inputs_for(self, case):
        if case.family == "binary" or case.family == "convert":
            a = self.binary(case.input)
            return Inputs(a=a, shape=a.shape)
        if case.family == "setop":
            a = self.binary(C.PAIRS[case.input][0])
            return Inputs(a=a, b=self.pair_b(case.input), shape=a.shape)
        vals, dom = self.grey(case.input)
        return Inputs(values=vals, domain=dom, shape=vals.shape)

    @staticmethod
    def _sha(arrs):
        h = hashlib.sha1()
        for a in arrs:
            h.update(np.ascontiguousarray(a).view(np.uint8).reshape(-1).data)
        return h.hexdigest()

    def reference(self, case, inp, border="ignore"):
        """``border`` matters only for binary erode / open / close."""
        if case.family == "convert":
            return inp.a
        if not border_matters(case):
            border = "ignore"
        path = None
        srcs = [x for x in (inp.a, inp.b, inp.values, inp.domain) if x is not None]
        sha = self._sha(srcs)
        if self.cache_dir:
            safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", case.id)
            if border != "ignore":
                safe += "." + border
            path = os.path.join(self.cache_dir, C.CASE_SET, safe + ".npz")
            if os.path.isfile(path):
                try:
                    with np.load(path) as z:
                        if str(z["sha"]) == sha:
                            if case.family == "grey":
                                return z["ref"]
                            return np.unpackbits(z["ref"], count=int(np.prod(inp.shape, dtype=np.int64))) \
                                .astype(bool).reshape(inp.shape)
                except (OSError, KeyError, ValueError):
                    pass
        if case.family == "binary":
            ref = REF.binary_op(inp.a, case.op, case.params["se"], case.params["r"], border)
        elif case.family == "setop":
            ref = REF.setop(inp.a, inp.b, case.op)
        else:
            ref = REF.grey(inp.values, inp.domain, case.params["r"], case.op == "erode")
        if path:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp.npz"
            if case.family == "grey":
                np.savez(tmp, ref=ref, sha=sha)
            else:
                np.savez(tmp, ref=np.packbits(ref.reshape(-1)), sha=sha)
            os.replace(tmp, path)
        return ref


def border_matters(case):
    return case.family == "binary" and case.op != "dilate"


def check(case, ref, dense):
    if dense is None:
        return False, "to_dense returned None"
    d = np.asarray(dense)
    if d.shape != ref.shape:
        return False, "shape %r != %r" % (d.shape, ref.shape)
    if case.family == "grey":
        ok = np.array_equal(d.astype(np.float64), ref)
    else:
        ok = np.array_equal(d.astype(bool), ref)
    if ok:
        return True, None
    if case.family == "grey":
        bad = int(np.count_nonzero(d.astype(np.float64) != ref))
    else:
        bad = int(np.count_nonzero(d.astype(bool) != ref))
    return False, "mismatch at %d elements" % bad


# ====================================================================== timing ===
def time_case(ad, prepared, case, repeat, warmup, slow_ms):
    """(times_ms list, last result, note)."""
    gc.collect()
    note = ""
    res = None
    first = None
    for _ in range(max(1, warmup)):
        t0 = time.perf_counter()
        res = ad.mod.run(prepared, case)
        first = (time.perf_counter() - t0) * 1e3
    if first > slow_ms:
        # a run this long is not sensitive to warm-up: report it rather than repeat it
        return [first], res, "slow: 1 run (the warm-up)"
    ts = []
    gcold = gc.isenabled()
    gc.disable()
    try:
        for _ in range(repeat):
            res = None
            t0 = time.perf_counter()
            res = ad.mod.run(prepared, case)
            ts.append((time.perf_counter() - t0) * 1e3)
    finally:
        if gcold:
            gc.enable()
    return ts, res, note


def fmt_ms(v):
    if v is None:
        return "-"
    if v >= 100:
        return "%.0f" % v
    if v >= 10:
        return "%.1f" % v
    if v >= 1:
        return "%.2f" % v
    return "%.3f" % v


# ======================================================================== main ===
def _families(args):
    if args.family:
        return args.family.split(",")
    return None


def _mark(ok):
    """Suffix of a table cell: ``!`` marks a result that did not match the reference."""
    if ok:
        return ""
    return "!"


def _row(cells, widths):
    """First cell left-aligned, the others right-aligned."""
    parts = []
    for i, (v, w) in enumerate(zip(cells, widths)):
        if i == 0:
            parts.append(v.ljust(w))
        else:
            parts.append(v.rjust(w))
    return "  ".join(parts)


def parse_threads(text):
    out = []
    for t in str(text).split(","):
        t = t.strip()
        if t:
            out.append(int(t))
    return out


def run_bench(args):
    machine = machine_info()
    adapters = [Adapter(s) for s in args.impl]
    names = [a.name for a in adapters]
    if len(set(names)) != len(names):
        raise SystemExit("two adapters report the same name: %s" % names)
    threads = parse_threads(args.threads)
    cases = C.select(args.suite, args.cases, _families(args))
    cache = args.cache
    if args.no_cache:
        cache = None
    store = Store(cache)
    jout = None
    if args.out:
        jout = open(args.out, "w")
    header = {"type": "header", "bench": BENCH, "bench_version": BENCH_VERSION,
              "case_set": C.CASE_SET, "suite": args.suite, "repeat": args.repeat,
              "warmup": args.warmup, "slow_ms": args.slow_ms, "threads": threads,
              "machine": machine, "date": time.strftime("%Y-%m-%d %H:%M:%S"),
              "impls": {}}
    live = []
    for ad in adapters:
        ok, why = ad.available()
        desc = ""
        if ok:
            desc = ad.describe()
        header["impls"][ad.name] = {"available": ok, "reason": why, "describe": desc,
                                    "threaded": ad.threaded, "spec": os.path.basename(ad.spec)}
        if ok:
            header["impls"][ad.name]["border"] = ad.border
        if ok:
            live.append(ad)
        else:
            print("# %s unavailable: %s" % (ad.name, why), file=sys.stderr)
    if jout:
        jout.write(json.dumps(header) + "\n")
        jout.flush()
    cols = []
    for ad in live:
        if ad.threaded:
            for t in threads:
                cols.append((ad, t))
        else:
            cols.append((ad, 1))
    print("# %s %s  case set %s  suite %s  %d cases  repeat %d  machine %s (%s, %d cores)"
          % (BENCH, BENCH_VERSION, C.CASE_SET, args.suite, len(cases), args.repeat,
             machine["machine_id"], machine["cpu"], machine["logical_cores"]), file=sys.stderr)
    rows = []
    for ci, case in enumerate(cases):
        inp = store.inputs_for(case)
        refs = {}
        cells = {}
        for ad in live:
            try:
                sup = ad.mod.supports(case)
            except Exception as exc:  # noqa: BLE001
                sup = False
                print("# %s supports(%s) raised %r" % (ad.name, case.id, exc), file=sys.stderr)
            if not sup:
                continue
            try:
                prepared = ad.mod.prepare(case, inp)
            except Exception as exc:  # noqa: BLE001
                prepared = exc
            for (cad, t) in cols:
                if cad is not ad:
                    continue
                rec = {"type": "result", "case_set": C.CASE_SET, "case": case.id,
                       "family": case.family, "op": case.op, "input": case.input,
                       "params": case.params, "impl": ad.name, "threads": t,
                       "median_ms": None, "min_ms": None, "repeat": 0, "ok": False,
                       "error": None, "note": "", "machine_id": machine["machine_id"]}
                border = ad.border if border_matters(case) else None
                if border is not None:
                    rec["border"] = border
                    if border != "ignore":
                        rec["note"] = "border=" + border
                if isinstance(prepared, Exception):
                    rec["error"] = "prepare: %r" % (prepared,)
                else:
                    try:
                        ad.set_threads(t)
                        ts, res, note = time_case(ad, prepared, case, args.repeat,
                                                  args.warmup, args.slow_ms)
                        rec["median_ms"] = float(np.median(ts))
                        rec["min_ms"] = float(np.min(ts))
                        rec["repeat"] = len(ts)
                        if note:
                            rec["note"] = (rec["note"] + "; " + note).lstrip("; ")
                        key = border or "ignore"
                        if key not in refs:
                            refs[key] = store.reference(case, inp, key)
                        ok, err = check(case, refs[key], ad.mod.to_dense(res, case))
                        rec["ok"] = ok
                        rec["error"] = err
                        del res
                    except Exception as exc:  # noqa: BLE001
                        rec["error"] = "run: %r" % (exc,)
                cells[(ad.name, t)] = rec
                if jout:
                    jout.write(json.dumps(rec) + "\n")
                    jout.flush()
            prepared = None
        rows.append((case, cells))
        line = "%4d/%d %-44s" % (ci + 1, len(cases), case.id)
        for (ad, t) in cols:
            r = cells.get((ad.name, t))
            if r is None:
                continue
            mark = ""
            if not r["ok"]:
                mark = "!"
            line += "  %s@%d=%s%s" % (ad.name, t, fmt_ms(r["median_ms"]), mark)
        print(line, file=sys.stderr)
    if jout:
        jout.close()
    table = render_table(rows, cols, header)
    if args.table:
        with open(args.table, "w") as fh:
            fh.write(table)
    print(table)
    nbad = sum(1 for _, cells in rows for r in cells.values() if not r["ok"])
    if nbad and args.strict:
        return 1
    return 0


def render_table(rows, cols, header):
    m = header["machine"]
    out = []
    out.append("%s %s, case set %s, suite %s; median ms of %d runs after %d warm-up; "
               "'!' = result differs from the dense reference (or failed); "
               "'-' = not supported" % (BENCH, BENCH_VERSION, header["case_set"],
                                        header["suite"], header["repeat"], header["warmup"]))
    out.append("machine %s: %s, %d logical cores, %s, python %s, numpy %s, simd %s"
               % (m["machine_id"], m["cpu"], m["logical_cores"], m["os"], m["python"],
                  m["numpy"], ",".join(m["simd"])))
    for name, inf in header["impls"].items():
        note = ""
        if not inf["available"]:
            note = "  (unavailable: %s)" % inf["reason"]
        out.append("impl %s: %s%s" % (name, inf["describe"] or "-", note))
    heads = ["case"] + ["%s@%d" % (ad.name, t) for ad, t in cols]
    w0 = max([len(heads[0])] + [len(c.id) for c, _ in rows])
    widths = [w0] + [max(8, len(h)) for h in heads[1:]]
    out.append(_row(heads, widths))
    out.append("-" * (sum(widths) + 2 * (len(widths) - 1)))
    for case, cells in rows:
        vals = [case.id]
        for ad, t in cols:
            r = cells.get((ad.name, t))
            if r is None:
                vals.append("-")
            elif r["median_ms"] is None:
                vals.append("ERR!")
            else:
                vals.append(fmt_ms(r["median_ms"]) + _mark(r["ok"]))
        out.append(_row(vals, widths))
    # geometric-mean ratio of every column against the first, over cases both passed
    if len(cols) > 1:
        out.append("")
        out.append("geometric mean of time / time(%s@%d) over cases where both passed:"
                   % (cols[0][0].name, cols[0][1]))
        for ad, t in cols[1:]:
            logs = []
            for _, cells in rows:
                a = cells.get((cols[0][0].name, cols[0][1]))
                b = cells.get((ad.name, t))
                if a and b and a["ok"] and b["ok"] and a["median_ms"] and b["median_ms"]:
                    logs.append(math.log(b["median_ms"] / a["median_ms"]))
            if logs:
                out.append("  %s@%d: x%.3f over %d cases" % (ad.name, t,
                                                            math.exp(sum(logs) / len(logs)),
                                                            len(logs)))
    return "\n".join(out) + "\n"


def compare(paths):
    runs = []
    for p in paths:
        d = {}
        hdr = None
        with open(p) as fh:
            for line in fh:
                r = json.loads(line)
                if r.get("type") == "header":
                    hdr = r
                elif r.get("type") == "result":
                    d[(r["case"], r["impl"], r["threads"])] = r
        runs.append((p, hdr, d))
    sets = {h["case_set"] for _, h, _ in runs if h}
    if len(sets) > 1:
        print("warning: different case sets %s; only equal case ids are compared" % sets)
    keys = sorted(set.intersection(*[set(d) for _, _, d in runs]))
    print("case  impl@threads  " + "  ".join(os.path.basename(p) for p, _, _ in runs)
          + "  ratio(last/first)")
    logs = []
    for k in keys:
        vals = [d[k] for _, _, d in runs]
        txt = [fmt_ms(v["median_ms"]) + _mark(v["ok"]) for v in vals]
        ratio = ""
        if all(v["ok"] and v["median_ms"] for v in vals):
            q = vals[-1]["median_ms"] / vals[0]["median_ms"]
            logs.append(math.log(q))
            ratio = "x%.3f" % q
        print("%s  %s@%d  %s  %s" % (k[0], k[1], k[2], "  ".join(txt), ratio))
    if logs:
        print("geometric mean ratio: x%.3f over %d entries" % (math.exp(sum(logs) / len(logs)),
                                                             len(logs)))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--impl", action="append", default=[],
                    help="adapter: a name in adapters/ or a path to a .py file, optionally "
                         "followed by ':key=value,key=value' options (repeatable)")
    ap.add_argument("--suite", default="standard", choices=C.SUITES)
    ap.add_argument("--cases", default=None, help="regular expression on the case id")
    ap.add_argument("--family", default=None, help="binary,setop,convert,grey (comma list)")
    ap.add_argument("--threads", default=os.environ.get("RRBENCH_THREADS",
                                                        "1,%d" % (os.cpu_count() or 1)),
                    help="thread counts for threaded adapters (default $RRBENCH_THREADS or "
                         "'1,<cores>')")
    ap.add_argument("--repeat", type=int, default=int(os.environ.get("RRBENCH_REPEAT", 5)))
    ap.add_argument("--warmup", type=int, default=1)
    ap.add_argument("--slow-ms", type=float, default=2000.0,
                    help="a warm-up slower than this is followed by one timed run only")
    ap.add_argument("--out", default=None, help="JSON lines output")
    ap.add_argument("--table", default=None, help="text table output (also printed)")
    ap.add_argument("--cache", default=os.environ.get("RRBENCH_CACHE",
                                                      os.path.join(HERE, ".cache")),
                    help="reference cache directory")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit 1 if any result failed")
    ap.add_argument("--list", action="store_true", help="list the selected cases and exit")
    ap.add_argument("--compare", nargs="+", metavar="JSONL")
    args = ap.parse_args(argv)
    if args.compare:
        compare(args.compare)
        return 0
    if args.list:
        for c in C.select(args.suite, args.cases, _families(args)):
            print(c.id)
        return 0
    if not args.impl:
        ap.error("give at least one --impl")
    return run_bench(args)


if __name__ == "__main__":
    sys.exit(main())
