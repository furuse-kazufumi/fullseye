"""CPU/GPU parity audit for the hand-written GPU routes / CPU・GPU 経路の一致監査。

The audit compares an operator's CPU reference with the torch CPU route first and,
when requested, with the same route on CUDA.  It intentionally uses small,
deterministic probes: this is a parity gate, not a throughput benchmark.  A
larger benchmark must use the existing ``bench_gpu_*`` tools and their measured
fixtures.

Examples::

    py -3.11 tools/gpu_parity_audit.py --subset gauss_filter,threshold --out audit.json
    python tools/gpu_parity_audit.py --cuda --gpu-lock <lock file> --out audit-cuda.json

The JSON is an audit result written to ``out/`` by default; an optional
Markdown report is written only to the path supplied by the caller.  These are
not shipped ledgers.  The report generator is deliberately separate from the
product registries: importing this module must not mutate ``ACCEL`` or any
shipped ledger.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import json
import os
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "out" / "gpu_parity_audit.json"
DEFAULT_LOCK = (Path(os.environ["FULLSEYE_GPU_LOCK"])
                if os.environ.get("FULLSEYE_GPU_LOCK") else None)
ABS_BUDGET = 5e-3
REL_BUDGET = 5e-3
ULP_EXACT = 1


def _imports():
    """Load optional GPU modules only after the caller has selected a scope / 遅延 import。"""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import numpy as np
    import accel
    import accel_vol
    import ops
    import lens_gpu
    import polar_gpu
    return np, accel, accel_vol, ops, lens_gpu, polar_gpu


def _image_cases(np):
    """Return bounded normal, threshold-edge, and 1/2/3-axis probes / 小さな決定的探針。"""
    rng = np.random.default_rng(1205)
    normal = (0.15 + 0.7 * rng.random((8, 9))).astype(np.float64)
    boundary = (np.nextafter(0.5, 0.0), np.nextafter(0.5, 1.0), 1.1 - 0.6, 0.5)
    edge = np.array([[boundary[0], boundary[3], boundary[1]],
                     [1.1 - 0.6, 0.0, 1.0],
                     [0.25, 0.49, 0.51]], dtype=np.float64)
    uniform = [("threshold-uniform-%d" % i, np.full((9, 9), value, dtype=np.float64))
               for i, value in enumerate(boundary)]
    # Keep a connected component large enough for reducers and a small
    # boundary-sensitive branch.  The four values are joined to the component
    # so removing host-side binarization cannot pass vacuously for
    # fill/select/moment routes.
    connected_boundary = np.full((31, 31), 0.4, dtype=np.float64)
    connected_boundary[[0, -1], :] = 0.6
    connected_boundary[:, [0, -1]] = 0.6
    connected_boundary[1:15, 10] = 0.6
    connected_boundary[15, 10:14] = boundary
    return [
        ("normal-f64", normal),
        ("threshold-f64", edge),
        *uniform,
        ("threshold-connected-boundary", connected_boundary),
        ("axis-1-u8", np.array([[0, 127, 128]], dtype=np.uint8)),
        ("axis-2-u16", np.arange(6, dtype=np.uint16).reshape(2, 3)),
        ("axis-3-f64", np.arange(9, dtype=np.float64).reshape(3, 3) / 8.0),
    ]


def _volume_cases(np):
    """Return tiny volumes only; no production-sized allocation is allowed / 3D は小容量だけ。"""
    z, y, x = np.mgrid[0:3, 0:3, 0:3]
    v = (0.2 + 0.1 * x + 0.05 * y + 0.02 * z).astype(np.float64)
    boundary = (np.nextafter(0.5, 0.0), np.nextafter(0.5, 1.0), 1.1 - 0.6, 0.5)
    edge = np.full((3, 3, 3), 0.4, dtype=np.float64)
    edge.flat[:4] = boundary
    uniform = [("threshold-uniform-%d" % i, np.full((3, 3, 3), value, dtype=np.float64))
               for i, value in enumerate(boundary)]
    return [("normal-f64", v), ("threshold-f64", edge), *uniform,
            ("axis-1-u8", (v * 10).astype(np.uint8))]


def _as_numpy(value, np):
    """Convert torch/nested outputs into a deterministic numpy-shaped tree / 出力を正規化。"""
    if hasattr(value, "detach") and hasattr(value, "cpu"):
        return value.detach().cpu().numpy()
    if isinstance(value, dict):
        return {str(k): _as_numpy(v, np) for k, v in sorted(value.items(), key=lambda p: str(p[0]))}
    if isinstance(value, (list, tuple)):
        return type(value)(_as_numpy(v, np) for v in value)
    if isinstance(value, (np.ndarray, np.generic, float, int, bool, complex)):
        return np.asarray(value)
    return value


def _leaves(value, np, prefix=""):
    """Yield comparable array leaves, retaining the path for a useful failure / 構造を保つ。"""
    value = _as_numpy(value, np)
    if isinstance(value, dict):
        for key, child in value.items():
            yield from _leaves(child, np, f"{prefix}.{key}")
    elif isinstance(value, (list, tuple)):
        for i, child in enumerate(value):
            yield from _leaves(child, np, f"{prefix}[{i}]")
    elif isinstance(value, np.ndarray):
        yield prefix or "output", value


def _ulp_max(a, b, np):
    """Maximum float64 ULP distance, or ``None`` for non-floating arrays / ULP を返す。"""
    # A torch route is returned as float64 by ``_from_batch`` but its values
    # were computed in float32.  Counting the float32-to-float64 conversion as
    # float64 ULP error would report meaningless multi-billion-ULP numbers.
    if a.dtype.kind not in "fc" or b.dtype.kind not in "fc" or a.dtype != b.dtype:
        return None
    af = np.asarray(a, dtype=np.float64)
    bf = np.asarray(b, dtype=np.float64)
    finite = np.isfinite(af) & np.isfinite(bf)
    if not np.any(finite):
        return 0.0 if np.array_equal(np.isnan(af), np.isnan(bf)) else float("inf")
    ai = af[finite].view(np.int64)
    bi = bf[finite].view(np.int64)
    return float(np.max(np.abs(ai - bi)))


def compare_outputs(reference, got, np):
    """Compare nested outputs and return measured maxima / 差の最大と分布を返す。"""
    rleaves = dict(_leaves(reference, np))
    gleaves = dict(_leaves(got, np))
    if set(rleaves) != set(gleaves):
        return {"classification": "mismatch", "reason": "output tree differs", "max_abs": None,
                "p95_abs": None, "max_ulp": None}
    abs_values, ulps = [], []
    for path in sorted(rleaves):
        a, b = rleaves[path], gleaves[path]
        if a.shape != b.shape or a.dtype.kind not in "biufc" or b.dtype.kind not in "biufc":
            if repr(a) != repr(b):
                return {"classification": "mismatch", "reason": f"shape/type differs at {path}",
                        "max_abs": None, "p95_abs": None, "max_ulp": None}
            continue
        if a.shape != b.shape:
            return {"classification": "mismatch", "reason": f"shape differs at {path}",
                    "max_abs": None, "p95_abs": None, "max_ulp": None}
        if a.dtype.kind in "fc" or b.dtype.kind in "fc":
            aa, bb = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
            if not np.array_equal(np.isfinite(aa), np.isfinite(bb)):
                return {"classification": "mismatch", "reason": f"finite mask differs at {path}",
                        "max_abs": None, "p95_abs": None, "max_ulp": None}
            delta = np.abs(aa - bb)
            delta = delta[np.isfinite(delta)]
            if delta.size:
                abs_values.extend(delta.ravel().tolist())
            u = _ulp_max(a, b, np)
            if u is not None:
                ulps.append(u)
            if not np.all(np.isclose(aa, bb, rtol=REL_BUDGET, atol=ABS_BUDGET, equal_nan=True)):
                return {"classification": "mismatch", "reason": f"error budget exceeded at {path}",
                        "max_abs": float(np.max(delta)) if delta.size else None,
                        "p95_abs": float(np.percentile(delta, 95)) if delta.size else None,
                        "max_ulp": max(ulps) if ulps else None}
        elif not np.array_equal(a, b):
            return {"classification": "mismatch", "reason": f"integer/bit output differs at {path}",
                    "max_abs": None, "p95_abs": None, "max_ulp": None}
    maximum = max(abs_values) if abs_values else 0.0
    p95 = float(np.percentile(abs_values, 95)) if abs_values else 0.0
    max_ulp = max(ulps) if ulps else None
    exact = all(np.array_equal(rleaves[p], gleaves[p]) for p in rleaves)
    return {"classification": "exact" if exact or (max_ulp is not None and max_ulp <= ULP_EXACT)
            else "within_budget", "reason": "", "max_abs": float(maximum), "p95_abs": p95,
            "max_ulp": max_ulp}


def _timed(call: Callable[[], Any], np):
    """Run once for warm-up and once for the recorded value / 1 回暖機して計測する。"""
    started = time.perf_counter()
    result = call()
    elapsed = time.perf_counter() - started
    return result, elapsed


def _audit_accel(name, device, np, accel, ops, cases):
    """Audit one 2-D ACCEL row against ``ops.RT`` / ACCEL の CPU 正本と比較する。"""
    core = accel.ACCEL[name][1]
    if not _can_measure_without_torch(accel, name, core):
        return _unavailable(name, "accel", device, "torch is unavailable for this route")
    # This connected shape is intentionally aimed at the three region routes
    # whose reducers otherwise make a uniform boundary probe vacuous. Other
    # kernels have their own border/shape contracts and must not inherit this
    # specialized probe as a new parity requirement.
    if core not in {"fill_up_shape", "select_shape", "moments_region_central_invar"}:
        cases = [case for case in cases if case[0] != "threshold-connected-boundary"]
    rows = []
    for case_name, source in cases:
        try:
            def reference_call():
                result = ops.RT[core](np.asarray(source, np.float64).copy(), 0.5, 0.4)
                if name not in getattr(accel, "REDUCERS", ()):
                    result = np.clip(np.asarray(result, np.float64), 0.0, 1.0)
                return result
            reference, cpu_ref_s = _timed(reference_call, np)
            got, route_s = _timed(lambda: accel.run_batch(name, [source], 0.5, 0.4, device=device), np)
            got = got[0] if isinstance(got, list) and len(got) == 1 else got
            cmp = compare_outputs(reference, got, np)
            rows.append({"case": case_name, "cpu_reference_s": cpu_ref_s, "route_s": route_s, **cmp})
        except Exception as exc:  # an exception is a measured failing side, not a silent pass
            rows.append({"case": case_name, "classification": "mismatch", "reason":
                         f"{type(exc).__name__}: {str(exc)[:180]}", "max_abs": None,
                         "p95_abs": None, "max_ulp": None})
    return _aggregate(name, "accel", device, rows)


def _audit_volume(name, device, np, accel_vol, ops, cases):
    """Audit one 3-D volume row against ``ops.RT`` / 3D ACCEL を比較する。"""
    core = accel_vol.VOL_ACCEL[name][1]
    if not _can_measure_without_torch(accel_vol, name, core):
        return _unavailable(name, "volume", device, "torch is unavailable for this route")
    rows = []
    for case_name, source in cases:
        try:
            reference, cpu_ref_s = _timed(
                lambda: np.clip(np.asarray(ops.RT[core](np.asarray(source, np.float64).copy(), 0.5, 0.4), np.float64), 0.0, 1.0), np)
            got, route_s = _timed(lambda: accel_vol.run_batch_vol(name, [source], 0.5, 0.4, device=device), np)
            got = got[0]
            cmp = compare_outputs(reference, got, np)
            rows.append({"case": case_name, "cpu_reference_s": cpu_ref_s, "route_s": route_s, **cmp})
        except Exception as exc:
            rows.append({"case": case_name, "classification": "mismatch", "reason":
                         f"{type(exc).__name__}: {str(exc)[:180]}", "max_abs": None,
                         "p95_abs": None, "max_ulp": None})
    return _aggregate(name, "volume", device, rows)


def _aggregate(name, family, device, rows):
    """Aggregate cases without hiding a single failing shape / 1 ケースの失敗を隠さない。"""
    classes = [r["classification"] for r in rows]
    if "mismatch" in classes:
        classification = "mismatch"
    elif all(c == "unavailable" for c in classes):
        classification = "unavailable"
    elif all(c == "exact" for c in classes):
        classification = "exact"
    else:
        classification = "within_budget"
    maxima = [r["max_abs"] for r in rows if r.get("max_abs") is not None]
    p95s = [r["p95_abs"] for r in rows if r.get("p95_abs") is not None]
    ulps = [r["max_ulp"] for r in rows if r.get("max_ulp") is not None]
    return {"name": name, "family": family, "device": device, "classification": classification,
            "max_abs": max(maxima) if maxima else None, "p95_abs": max(p95s) if p95s else None,
            "max_ulp": max(ulps) if ulps else None, "cases": rows}


def _can_measure_without_torch(module, name, core):
    """Return whether this row has a CPU fallback without torch / torch 無しの CPU fallback。"""
    if getattr(module, "_HAS_TORCH", True):
        return True
    sensitive = getattr(module, "_PRECISION_SENSITIVE_CORES", ())
    if core in sensitive or core == "otsu":
        return True
    fallback = getattr(module, "_b_falls_back", None)
    return bool(fallback and fallback(name, 0.5, 0.4))


def _unavailable(name, family, device, reason):
    """Represent a route that cannot be measured in this environment / 環境不足。"""
    return {"name": name, "family": family, "device": device,
            "classification": "unavailable", "max_abs": None, "p95_abs": None,
            "max_ulp": None, "reason": reason, "cases": []}


def _route_inventory(np, accel, accel_vol):
    """Read route ledgers without reclassifying them / 鎖の既存台帳を在庫として収める。"""
    rows = []
    import lens_gpu
    import polar_gpu
    for family, module in (("lens_gpu", lens_gpu), ("polar_gpu", polar_gpu)):
        for name in sorted(module.__all__):
            rows.append({"name": name, "family": family, "device": "inventory",
                         "classification": "inventory-only",
                         "source": f"{family}.__all__",
                         "reason": "domain-specific CPU truth adapter is required; existing optics bake-off remains the evidence"})
    for path, key in [(ROOT / "fullseye/data/GPU_ACCEL_USE.json", "ops"),
                      (ROOT / "fullseye/data/gpu_auto_allow.json", "ops"),
                      (ROOT / "fullseye/data/GPU_NATIVE.json", "rows")]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        values = data.get(key, data) if isinstance(data, dict) else data
        if isinstance(values, dict):
            names = sorted(values)
        elif isinstance(values, list):
            names = sorted(str(v.get("name", v)) if isinstance(v, dict) else str(v) for v in values)
        else:
            names = []
        for name in names:
            rows.append({"name": name, "family": "route-ledger", "device": "ledger",
                         "classification": "ledger-record", "source": str(path.relative_to(ROOT))})
    return rows


def audit(device="cpu", subset=None):
    """Audit all hand-written 2-D/3-D entries and inventory route ledgers / 全件監査。"""
    np, accel, accel_vol, ops, _lens_gpu, _polar_gpu = _imports()
    wanted = set(subset or ())
    known = set(accel.ACCEL) | set(accel_vol.VOL_ACCEL)
    unknown = sorted(wanted - known)
    if unknown:
        raise ValueError("unknown parity audit subset: " + ", ".join(unknown))
    image_cases, volume_cases = _image_cases(np), _volume_cases(np)
    rows = []
    for name in sorted(accel.ACCEL):
        if wanted and name not in wanted:
            continue
        rows.append(_audit_accel(name, device, np, accel, ops, image_cases))
    for name in sorted(accel_vol.VOL_ACCEL):
        if wanted and name not in wanted:
            continue
        rows.append(_audit_volume(name, device, np, accel_vol, ops, volume_cases))
    if not wanted:
        rows.extend(_route_inventory(np, accel, accel_vol))
    counts = {k: sum(1 for r in rows if r.get("classification") == k)
              for k in ("exact", "within_budget", "mismatch", "unavailable",
                        "ledger-record", "inventory-only")}
    return {"schema": 1, "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
            "root": str(ROOT), "device": device, "budget": {"abs": ABS_BUDGET, "rel": REL_BUDGET,
            "exact_ulp": ULP_EXACT}, "counts": counts, "rows": rows}


@contextlib.contextmanager
def gpu_lock(path: Path, owner: str):
    """Acquire/remove the shared lock fail-closed / 共有 GPU ロックを必ず解放する。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    try:
        fd = os.open(str(path), flags)
    except FileExistsError as exc:
        raise RuntimeError(f"GPU lock is held: {path}") from exc
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(f"{owner} pid={os.getpid()} max_hold=3600\n")
        yield
    finally:
        try:
            if path.read_text(encoding="utf-8").startswith(owner):
                path.unlink()
        except OSError:
            pass


def write_markdown(data: dict, path: Path, other: dict | None = None) -> None:
    """Write a compact audit table / 監査 JSON から表を決定的に書く。"""
    rows = [r for r in data["rows"] if r.get("classification") not in {"ledger-record"}]
    other_rows = {r["name"]: r for r in (other or {}).get("rows", [])
                  if r.get("classification") != "ledger-record"}
    lines = ["# GPU parity table / CPU・GPU 一致表", "", "この表は `tools/gpu_parity_audit.py` の実行結果。",
             "`exact` は bit 一致または float64 で 1 ULP 以下、`within_budget` は最大差が "
              f"abs ≤ {ABS_BUDGET:g} かつ rel ≤ {REL_BUDGET:g}、`mismatch` は例外・形の差・予算超過、`unavailable` は必要な backend が無く測れない行。", "",
             f"- device: `{data['device']}`", f"- generated_at: `{data['generated_at']}`",
             f"- counts: `{data['counts']}`", "", "| family | entry | CPU | CUDA | max abs (CPU/CUDA) | p95 abs (CPU/CUDA) |", "|---|---|---:|---:|---:|---:|"]
    for row in sorted(rows, key=lambda r: (r.get("family", ""), r.get("name", ""))):
        def fmt(value):
            return "—" if value is None else f"{value:.6g}" if isinstance(value, float) else str(value)
        peer = other_rows.get(row.get("name"), {})
        lines.append(f"| {row.get('family','')} | `{row.get('name','')}` | {row.get('classification','')} | "
                     f"{peer.get('classification', '—')} | {fmt(row.get('max_abs'))} / {fmt(peer.get('max_abs'))} | "
                     f"{fmt(row.get('p95_abs'))} / {fmt(peer.get('p95_abs'))} |")
    lines += ["", "## Scope notes", "", "- `unavailable` means a required backend was absent; it is not a CPU/GPU mismatch.",
              "- `route-ledger` entries are listed in the JSON inventory and are not silently treated as parity measurements.",
              "- `lens_gpu` and `polar_gpu` public entries are inventory-only here because their CPU truths are domain records, not `(image, a, b)` registry calls; the existing optics bake-off is cited in the design document.",
              "- CUDA rows are produced only by a CUDA-enabled interpreter and only while the shared lock is held.",
              "- The probes are intentionally small; no production-sized allocation is made by this tool.", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Measure CPU/torch/CUDA parity for GPU routes.")
    parser.add_argument("--cuda", action="store_true", help="run the route on CUDA")
    parser.add_argument("--subset", help="comma-separated ACCEL/VOL names; omit for all")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="JSON output path")
    parser.add_argument("--markdown", type=Path, help="also write a markdown table")
    parser.add_argument("--merge-cpu", type=Path, help="CPU JSON to pair with this run in markdown")
    parser.add_argument("--merge-cuda", type=Path, help="CUDA JSON to pair with this run in markdown")
    parser.add_argument("--gpu-lock", type=Path, default=DEFAULT_LOCK)
    args = parser.parse_args(argv)
    device = "cuda" if args.cuda else "cpu"
    subset = [x.strip() for x in args.subset.split(",") if x.strip()] if args.subset else None
    if args.cuda and args.gpu_lock is None:
        print("CUDA requires --gpu-lock or FULLSEYE_GPU_LOCK", file=sys.stderr)
        return 2
    if args.cuda:
        try:
            import torch
            if not torch.cuda.is_available():
                print("CUDA is not available", file=sys.stderr)
                return 3
        except Exception as exc:
            print(f"CUDA check failed: {exc}", file=sys.stderr)
            return 3
    cm = gpu_lock(args.gpu_lock, "gpu_parity_audit") if args.cuda else contextlib.nullcontext()
    try:
        with cm:
            data = audit(device=device, subset=subset)
    except (RuntimeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 4
    measured = [r for r in data["rows"] if r.get("family") in {"accel", "volume"}]
    if measured and all(r.get("classification") == "unavailable" for r in measured):
        print("Parity audit unavailable: no registered route could be measured", file=sys.stderr)
        return 3
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if args.markdown:
        other = None
        merge_path = args.merge_cpu or args.merge_cuda
        if merge_path:
            other = json.loads(merge_path.read_text(encoding="utf-8"))
        write_markdown(data, args.markdown, other=other)
    print(json.dumps({"device": device, "counts": data["counts"], "rows": len(data["rows"]),
                      "out": str(args.out)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
