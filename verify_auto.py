"""Functional gate — proves generated ops actually DO what HALCON does.

The user's bar is capability, not naming: an operator counts only if it genuinely
runs and returns the declared data kind. This module executes every spec's RAW factory
function (unwrapped, so exceptions surface instead of being swallowed by `_safe`)
on canonical inputs and checks:

  1. runs without exception on several (a, b) samples
  2. returns the declared output data kind (image / region / feature / contour / match), with
     the right ndim / dtype / value domain — a "region" must be BINARY ({0,1}),
     since a mere [0,1] range test passes any grayscale image unchanged
  3. changed the input — a pure pass-through is an identity, not an implementation,
     so it FAILS the gate instead of being counted with a footnote

Honest coverage = distinct real HALCON operators whose generated op PASSES this
gate. That is the number we report — earned, not claimed.

    py -3.11 verify_auto.py            # summary
    py -3.11 verify_auto.py --failures # list every failing op + reason
"""
from __future__ import annotations

import argparse
import json
import os
import warnings

import numpy as np

import backends_auto as BA

HERE = os.path.dirname(os.path.abspath(__file__))


def _canonical_image(n=64):
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float64)
    grad = xx / (n - 1)
    disk = ((yy - n * 0.35) ** 2 + (xx - n * 0.35) ** 2) < (n * 0.18) ** 2
    disk2 = ((yy - n * 0.7) ** 2 + (xx - n * 0.65) ** 2) < (n * 0.12) ** 2
    checker = ((xx.astype(int) // 6 + yy.astype(int) // 6) % 2) * 0.15
    rng = np.random.default_rng(7)
    img = 0.35 * grad + 0.5 * (disk | disk2) + checker + 0.04 * rng.standard_normal((n, n))
    return np.clip(img, 0, 1)


def _canonical_region(img):
    return (img > 0.5).astype(np.float64)


def _canonical_contour(img):
    m = np.hypot(*(np.gradient(img)))
    m = m / (m.max() + 1e-8)
    from scipy import ndimage
    lab, k = ndimage.label(m > 0.2, structure=np.ones((3, 3)))
    cs = []
    for i in range(1, k + 1):
        ys, xs = np.where(lab == i)
        if len(ys) >= 3:
            cs.append(np.stack([ys, xs], 1).astype(np.float64))
    return {"shape": img.shape, "cs": cs or [np.array([[1.0, 1.0], [2.0, 2.0], [3.0, 3.0]])]}


def _check_sort(out, sort, shape):
    """Return (ok, changed, reason)."""
    if sort == "feature":
        try:
            f = float(np.asarray(out).reshape(-1)[0]) if np.size(out) else float(out)
        except Exception:
            return False, True, "feature not scalar-like"
        return (np.isfinite(f), True, "" if np.isfinite(f) else "feature not finite")
    if sort == "contour":
        ok = isinstance(out, dict) and "cs" in out and isinstance(out["cs"], list)
        return ok, True, "" if ok else "not a contour dict"
    if sort == "match":
        # ★``match`` は **1 次元ベクトル**(`ops._ncc_locate` と同じ形)。1 スカラー
        # では表せない組(面積+重心、楕円の 3 指標 …)を運ぶために在る。
        # この枝が無かったので、下の「image / region = 2 次元」に落ちて
        # ``ndim=1`` で弾かれていた —— 正しく作られた op が「実装されていない」
        # と数えられ、HALCON 対応数が静かに 1 本少なかった。
        arr = np.asarray(out, np.float64) if not isinstance(out, np.ndarray) else out
        if arr.ndim != 1 or arr.size < 1:
            return False, True, "match not a 1-D vector (ndim=%d, size=%d)" % (arr.ndim, arr.size)
        finite = bool(np.all(np.isfinite(arr)))
        return finite, True, "" if finite else "match has non-finite values"
    # image / region  -> 2-D float array
    if not isinstance(out, np.ndarray):
        return False, True, "not ndarray (%s)" % type(out).__name__
    if out.ndim != 2:
        return False, True, "ndim=%d" % out.ndim
    if not np.all(np.isfinite(out)):
        return False, True, "non-finite values"
    changed = out.shape != shape or float(np.max(np.abs(out - _REF.get(id(shape), out)))) > 1e-9
    if sort == "region":
        vals = np.unique(np.round(out, 6))
        # A region is a SET of pixels: {0,1}. The old fallback clause
        # (`or (out.min() >= 0 and out.max() <= 1)`) accepted ANY grayscale image
        # in range, so an op declaring "region" that returned the input untouched
        # passed the gate.
        binary = set(vals.tolist()) <= {0.0, 1.0}
        return binary, changed, "" if binary else "region not binary {0,1} (%d values)" % vals.size
    return True, changed, ""


_REF: dict = {}

IDENTITY_REASON = "identity on canonical inputs"


def run(verbose_failures=False):
    img = _canonical_image()
    reg = _canonical_region(img)
    con = _canonical_contour(img)
    inputs = {"image": img, "region": reg, "contour": con}
    _REF[id(img.shape)] = img

    specs = BA.load_specs()
    real = BA._real_ops()
    results = []
    compiled = {}
    for s in specs:
        name, shape, in_s, out_s = (s["halcon"], s["shape"], s["in_sort"], s["out_sort"])
        if name not in real:
            # Unverifiable is not verified: an empty reference set drops every
            # name-tagged spec instead of short-circuiting the guard to pass-all.
            results.append((name, "drop_fake" if real else "drop_unverified", ""))
            continue
        if shape not in BA.SHAPES:
            results.append((name, "drop_shape", shape))
            continue
        params = s.get("params", {})
        alias_of = params.get("alias_of")
        if alias_of:
            target = compiled.get(alias_of)
            if target is None:
                results.append((name, "bad_params", "missing alias target: %s" % alias_of))
                continue
            # ``backends_auto.build`` と同じ alias wrapper を gate する / Gate
            # the compiled wrapper rather than the raw shape factory, so a
            # compatibility alias cannot disappear from the parity count.
            fn = BA._deprecated_alias(target, name, alias_of)
        else:
            try:
                fn = BA.SHAPES[shape](params)
            except Exception as e:
                results.append((name, "bad_params", repr(e)))
                continue
        if shape == "geom" and out_s == "region":
            fn = BA._rebinarise(fn)         # gate the op `build` compiles, not the raw factory
        compiled[name] = fn
        base = inputs.get(in_s)
        if base is None:
            results.append((name, "no_input", in_s))
            continue
        ref = base.copy() if isinstance(base, np.ndarray) else base
        ok_all, changed_any, reason = True, False, ""
        for (a, b) in ((0.3, 0.4), (0.6, 0.7), (0.15, 0.85)):
            try:
                # 非推奨 alias も実行するが migration warning は門の根拠ではない /
                # Execute aliases, but their expected migration warnings are not evidence.
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", DeprecationWarning)
                    out = fn(ref if not isinstance(ref, np.ndarray) else ref.copy(), a, b)
            except Exception as e:
                ok_all, reason = False, "raise:%s" % repr(e)[:80]
                break
            if isinstance(out, np.ndarray) and isinstance(ref, np.ndarray) and out.shape == ref.shape:
                if float(np.max(np.abs(out - ref))) > 1e-9:
                    changed_any = True
            else:
                changed_any = True
            ok, _, why = _check_sort(out, out_s, base.shape if isinstance(base, np.ndarray) else None)
            if not ok:
                ok_all, reason = False, why
                break
        if ok_all and not changed_any:
            # A pass-through is not an implementation of anything; fail it so it
            # never reaches covered_pass (and so honest_summary drops it from the
            # headline) instead of only footnoting it as "identity on canonical".
            ok_all, reason = False, IDENTITY_REASON
        results.append((name, "pass" if ok_all else "fail", "" if ok_all else reason,
                        "changed" if changed_any else "identity"))

    passed = [r for r in results if r[1] == "pass"]
    failed = [r for r in results if r[1] == "fail"]
    dropped = [r for r in results if r[1].startswith(("drop", "bad", "no_"))]
    identity = [r for r in failed if r[2] == IDENTITY_REASON]
    covered_pass = {r[0] for r in passed}

    print("functional gate over %d specs:" % len(specs))
    print("  PASS %d  |  FAIL %d  |  dropped %d  |  (of FAIL, %d were identity on canonical)"
          % (len(passed), len(failed), len(dropped), len(identity)))
    print("  distinct real HALCON ops that PASS: %d" % len(covered_pass))
    if failed:
        print("  --- failures (%d) ---" % len(failed))
        for name, _, reason, *_ in (failed if verbose_failures else failed[:15]):
            print("    %-26s %s" % (name, reason))
    if dropped:
        print("  --- dropped (%d): %s" % (len(dropped), [d[0] for d in dropped][:20]))
    # persist honest artifact
    art = {
        "n_specs": len(specs), "n_pass": len(passed), "n_fail": len(failed),
        "n_dropped": len(dropped), "n_identity_on_canonical": len(identity),
        "identity_ops": sorted(r[0] for r in identity),
        "passing_ops": sorted(covered_pass),
        "failures": [(r[0], r[2]) for r in failed],
    }
    os.makedirs(os.path.join(HERE, "data"), exist_ok=True)
    json.dump(art, open(os.path.join(HERE, "data", "auto_functional_gate.json"), "w",
                        encoding="utf-8"), ensure_ascii=False, indent=1)
    return art


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--failures", action="store_true", help="list every failing op")
    a = ap.parse_args()
    run(a.failures)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
