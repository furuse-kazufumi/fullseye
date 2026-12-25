"""Before/after table for R134 DSP-SOS (Butterworth filters as second-order sections).

Runs every registered op that takes a signal, once with the filters of this tree and
once with the polynomial form of 1.3.2 put back for the same process, and prints
which outputs change and by how much. Needs SciPy.

    python tools/butter_sos_diff.py [--json OUT]
"""
import argparse
import json
import sys
import warnings

import numpy as np

import dsp
import fullseye
import ops


def _old_butter(x, rate, cutoff, btype, order=4):
    """The 1.3.2 code path: one polynomial and filtfilt."""
    from scipy.signal import butter, filtfilt
    rate = float(rate)
    nyq = 0.5 * rate
    cut = np.atleast_1d(np.asarray(cutoff, np.float64))
    if not np.isfinite(rate) or rate <= 0.0 or not np.isfinite(cut).all() or np.any(cut <= 0.0) or np.any(cut >= nyq):
        return dsp_new_butter(x, rate, cutoff, btype, order)   # same refusal text as the tree
    wn = cut / nyq
    b, a = butter(int(order), wn if wn.size > 1 else wn[0], btype=str(btype))
    x = np.asarray(x, np.float64)
    pad = 3 * max(len(a), len(b))
    if len(x) <= pad:
        return dsp_new_butter(x, rate, cutoff, btype, order)
    return filtfilt(b, a, x)


dsp_new_butter = dsp._butter


def _signals():
    r = np.random.default_rng(1225)
    t = np.arange(4096) / 100.0
    yield "random 64", r.random(64)
    yield "random 512", r.random(512)
    yield "random 4096", r.random(4096)
    yield "sines 4096", 0.5 + 0.25 * np.sin(2 * np.pi * 0.1 * t) + 0.2 * np.sin(2 * np.pi * 7.0 * t)
    yield "step 512", (np.arange(512) >= 256).astype(np.float64)
    yield "constant 512", np.full(512, 0.5)


def _run(name, x, a, b):
    try:
        return np.asarray(fullseye.apply(x.copy(), name, a=a, b=b, on_error="raise"), np.float64), None
    except Exception as e:  # noqa: BLE001 - a refusal is a result too
        return None, type(e).__name__


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    args = ap.parse_args()
    warnings.simplefilter("ignore")
    knobs = [round(0.05 * i, 2) for i in range(21)]
    names = sorted(o.name for o in ops.REGISTRY if getattr(o, "in_sort", None) == "signal")
    rows = []
    for name in names:
        calls = changed = big = 0
        big_knobs = set()
        worst_abs = worst_rel = 0.0
        old_max = new_max = 0.0
        refusals = 0
        for label, x in _signals():
            for a in knobs:
                for b in (0.0, 0.5, 1.0):
                    dsp._butter = dsp_new_butter
                    new, new_err = _run(name, x, a, b)
                    dsp._butter = _old_butter
                    old, old_err = _run(name, x, a, b)
                    dsp._butter = dsp_new_butter
                    calls += 1
                    if new_err or old_err:
                        refusals += new_err != old_err
                        continue
                    if new.shape != old.shape:
                        changed += 1
                        worst_abs = worst_rel = float("inf")
                        continue
                    with np.errstate(all="ignore"):
                        d = np.abs(new - old)
                    if np.array_equal(new, old, equal_nan=True):
                        continue
                    changed += 1
                    finite = np.isfinite(d)
                    da = float(np.max(d[finite])) if finite.any() else float("inf")
                    worst_abs = max(worst_abs, da)
                    scale = max(1.0, float(np.max(np.abs(new))) if new.size else 1.0)
                    if not da <= 1e-6 * scale:
                        big += 1
                        big_knobs.add(a)
                    worst_rel = max(worst_rel, da / max(1.0, float(np.nanmax(np.abs(old[np.isfinite(old)]))) if np.isfinite(old).any() else 1.0))
                    old_max = max(old_max, float(np.nanmax(np.abs(old))) if old.size else 0.0)
                    new_max = max(new_max, float(np.nanmax(np.abs(new))) if new.size else 0.0)
        if changed or refusals:
            rows.append(dict(op=name, calls=calls, changed=changed, changed_beyond_1e6=big,
                             knobs_beyond_1e6=sorted(big_knobs), refusal_changed=refusals,
                             max_abs_diff=worst_abs, max_rel_diff=worst_rel, old_max_abs=old_max, new_max_abs=new_max))
            print("%-14s %4d calls %4d changed %4d beyond 1e-6 (a in %s)  max|diff| %.3g  max|old| %.3g  max|new| %.3g"
                  % (name, calls, changed, big, sorted(big_knobs), worst_abs, old_max, new_max), flush=True)
    print("%d signal ops, %d with a changed output" % (len(names), len(rows)))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
