# rrbench -- standalone benchmark of run morphology

A fixed-condition benchmark of binary morphology on run sets, grey morphology inside a
Domain, set operations and dense <-> runs conversions.  It needs **only Python 3 and
numpy** and none of fullseye's other modules, so the folder can be copied into another
checkout (or next to an external implementation) and run unchanged.  Every timed result is
checked against a dense numpy reference; a mismatch marks the row as failed, it is never
hidden.

```
python3 rrbench.py --impl dense_numpy --impl fullseye --suite quick
python3 rrbench.py --impl my_adapter.py:opt=value --suite standard --threads 1,4 \
    --out results.jsonl --table results.txt
python3 rrbench.py --list --suite full          # the case ids
python3 rrbench.py --compare a.jsonl b.jsonl    # same cases on two machines / versions
```

Files: `rrbench.py` (harness), `rrb_cases.py` (inputs, elements, case list),
`rrb_reference.py` (dense reference), `rrb_exchange.py` (run exchange format),
`adapters/` (shipped adapters), `examples/` (an implementation behind a subprocess),
`rrb_family.py` (region-family suite, below), `rrb_core.py` (core-structure scenes,
below).

## Case set

`rrb_cases.CASE_SET` (currently `rrbench-2`) names the inputs, elements, case list and
reference rules.  Results are comparable only within one case set; any change to an input,
an element, the list or a reference rule bumps it.  `rrbench-2` has the inputs and cases
of `rrbench-1`; binary erosion now ignores the outside of the array (below).  Every generator is seeded.

* **Binary inputs** (`bool`): 2-D 512^2 / 1024^2 / 2048^2 -- `part` (plate with holes, a
  ring and a slot), `text` (glyph-sized strokes, fixed glyph size), `speckle10` /
  `speckle50` (independent pixels, 10 % / 50 %), `thin` (1-px segments, n/10 of them);
  3-D 128^3 / 256^3 -- `ball` (ball with a cylinder through it), `porous` (CT-like porous
  cylinder).
* **Elements**: `box` r = 1, 3, 7, 15 (half-width r on every axis); `poly` r = 3, 7, 15
  (polygonal disc / polyhedral ball, below); `exact` r = 3, 7, 15 (digital disc / ball
  `|d|^2 <= r^2`).  `poly` is the exact digital ball of radius `r0` Minkowski-summed with
  digital segments of half-length `n_g` along every direction of each group (2-D: axes;
  diagonals.  3-D: axes; face diagonals; body diagonals); `rrb_cases.poly_params` gives
  `(r0, n_g...)` and `rrb_cases.footprint(kind, ndim, r)` the dense footprint every
  implementation must reproduce.  All elements are symmetric and convex along the last
  axis (one interval per row).
* **Families and ops**: `binary` dilate / erode / open / close; `setop` union /
  intersection / difference on fixed pairs (`A~B` ids: B shifted, or another seed);
  `convert` dense_to_runs / runs_to_dense; `grey` dilate / erode by a box r = 3, 7 in a
  Domain covering 5 % or 50 % (2-D 1024^2, 3-D 128^3, float32 values).
* **Suites**: `quick` (38 cases), `standard` (312), `full` (832).  `--cases REGEX` and
  `--family` filter further.

Case ids read `family/op/input[/element]`, e.g. `binary/erode/3d256_porous/poly7`,
`grey/dilate/g2d1024_cov5/box3`, `setop/union/3d256_porous~seed14`.

## Semantics (what the reference computes)

* Binary: the array box is the extent.  Dilation `out[x] = any(A[x - b], b in B)`,
  clipped to the array.  Erosion `out[x] = all(A[x + b], b in B, x + b in the array)`:
  window positions outside the array are ignored (border rule `ignore`; the whole array
  erodes to itself, and closing contains its input up to the edge).  `open =
  dilate(erode(A))`, `close = erode(dilate(A))`, the intermediate clipped to the array.
  An adapter whose erosion treats the outside as background (a point whose window leaves
  the array is removed; `rrbench-1`'s rule) declares `border = "background"` and is
  checked against that reference instead.
* Set operations: element-wise or / and / and-not.  Conversions: lossless.
* Grey: on the Domain, `max` (dilate) / `min` (erode) of the values over the box window
  intersected with the Domain; outside the Domain the input value is kept.  The result is
  compared as float64 (float32 or float64 output both pass).

## Timing

Per (case, implementation, thread count): `prepare` once (untimed), `--warmup` runs
(default 1, untimed), then `--repeat` runs (default 5, `$RRBENCH_REPEAT`) timed one by one
with `time.perf_counter`, garbage collection off.  Reported: median and min in ms.  A
warm-up slower than `--slow-ms` (default 2000) is reported as the only run (`repeat` 1,
`note` says so): a run that long is not sensitive to warm-up.  The result of the last run is converted with `to_dense` (untimed) and compared
with the reference.  Thread counts: `--threads 1,4` or `$RRBENCH_THREADS` (default `1,<all
cores>`); an adapter that is not threaded runs once with `threads = 1`.

References are computed once per case and cached in `.cache/<case set>/` (or `--cache
DIR`, `$RRBENCH_CACHE`), keyed by a hash of the input; `--no-cache` recomputes.  The first
run of the 3-D cases with large elements takes minutes for the references.

## Output

`--out FILE` writes JSON lines.  The first line is the header:

```
{"type": "header", "bench": "rrbench", "bench_version": "1.0", "case_set": "rrbench-2",
 "suite": ..., "repeat": 5, "warmup": 1, "slow_ms": 2000.0, "threads": [1, 4],
 "machine": {"cpu", "logical_cores", "usable_cores", "simd", "os", "arch", "python",
             "numpy", "machine_id"},
 "date": ..., "impls": {name: {"available", "reason", "describe", "threaded", "spec",
                               "border"}}}
```

then one line per timed result:

```
{"type": "result", "case_set": ..., "case": "binary/erode/3d256_porous/poly7",
 "family": "binary", "op": "erode", "input": "3d256_porous", "params": {"se": "poly", "r": 7},
 "impl": "fullseye", "threads": 4, "median_ms": 13.6, "min_ms": 13.4, "repeat": 5,
 "ok": true, "error": null, "note": "", "machine_id": "...", "border": "ignore"}
```

`border` is present on binary erode / open / close; `note` says `border=background` when
the adapter uses that rule.

`ok` is false when the result differs from the reference (`error` says how many elements)
or when `prepare` / `run` raised (`median_ms` is then null).  The text table (`--table`,
also printed) has one row per case and one column per `impl@threads` (median ms, `!` =
failed, `-` = not supported) and ends with the geometric mean of every column's time over
the first column's, on the cases both passed.  `--compare a.jsonl b.jsonl ...` joins files
on `(case, impl, threads)` and prints the ratio last / first.

## Adapters

An adapter is a Python file.  `--impl NAME` loads `adapters/NAME.py`; `--impl PATH.py`
loads any file; `:key=value,key=value` after either passes options to `configure` (the
options start at the first `:` followed by `key=`, so `C:\dir\a.py:k=v` and Windows paths
in values work; values cannot contain commas).  The
harness never needs editing.  The contract is five members: `name`, `supports(case)`,
`prepare(case, inputs)` (untimed), `run(prepared, case)` (timed; the operation is
`case.op` with `case.params`) and `to_dense(result, case)` (untimed).

| attribute | required | meaning |
|---|---|---|
| `name` | yes | column name in the results (`configure` may change it) |
| `supports(case) -> bool` | yes | whether to time this case |
| `prepare(case, inputs) -> prepared` | yes | untimed: convert the inputs to the implementation's own form |
| `run(prepared, case) -> result` | yes | **timed**: the operation only |
| `to_dense(result, case) -> ndarray` | yes | untimed: dense result for the check (bool for binary / set / convert, numeric for grey) |
| `configure(**options)` | no | receives the `:key=value` options (strings) |
| `threaded` | no | `True`: run once per thread count of `--threads` |
| `set_threads(n)` | no | called before the runs of each thread count |
| `available() -> (bool, reason)` | no | `False` skips the adapter and records the reason |
| `describe() -> str` | no | version / build line recorded in the header |
| `border` or `border_rule() -> str` | no | erosion at the array edge: `"ignore"` (default) or `"background"`; selects the reference for binary erode / open / close |

`case` (`rrb_cases.Case`): `id`, `family`, `op`, `input`, `ndim`, `params`
(binary: `{"se": "box"|"poly"|"exact", "r": int}`; grey: `{"r": int}`), and
`case.footprint()` (binary: dense boolean footprint, centre at index r).  `inputs`
(read-only arrays): `a` (bool; binary, setop, convert), `b` (bool; setop), `values`
(float32) and `domain` (bool) for grey, `shape`, and `runs_a` / `runs_b`: the same sets in
the exchange format (built on first access, untimed).

`prepare` may do anything untimed (build run sets, decompose the element, start a server
process).  `run` must do the whole operation, including whatever it needs that depends on
the input data.  For `dense_to_runs`, `run` receives what `prepare` returned for the dense
mask and must produce runs; for `runs_to_dense`, `prepare` builds the run set (e.g. from
`inputs.runs_a`) and `run` paints it.

### Worked example

A complete adapter for an implementation that has its own run type `MyRuns`
(`from_dense`, `dilate`, `erode`, `union`, ..., `to_dense`):

```python
# my_adapter.py
import numpy as np
import myruns                        # the implementation under test

name = "myruns"
threaded = True

def configure(variant="default"):
    global name
    name = "myruns_" + variant

def set_threads(n):
    myruns.set_threads(n)

def supports(case):
    return case.family in ("binary", "setop", "convert")

def prepare(case, inputs):
    if case.op == "dense_to_runs":
        return inputs.a
    if case.family == "binary":
        # the element as one last-axis interval per leading offset, or the footprint itself
        return myruns.from_dense(inputs.a), case.footprint()
    if case.family == "setop":
        return myruns.from_dense(inputs.a), myruns.from_dense(inputs.b)
    r = inputs.runs_a                # exchange format: row, start, end, shape
    return myruns.from_csr(r.shape, r.row_ptr, r.start.astype(np.int32), r.end.astype(np.int32))

def run(p, case):
    if case.family == "binary":
        A, fp = p
        if case.op == "dilate":
            return A.dilate(fp)
        if case.op == "erode":
            return A.erode(fp)
        if case.op == "open":
            return A.erode(fp).dilate(fp)
        return A.dilate(fp).erode(fp)
    if case.family == "setop":
        return getattr(p[0], case.op)(p[1])
    if case.op == "dense_to_runs":
        return myruns.from_dense(p)
    return p.to_dense()

def to_dense(result, case):
    if isinstance(result, np.ndarray):
        return result
    return result.to_dense()
```

```
python3 rrbench.py --impl path/to/my_adapter.py:variant=simd --suite standard --out my.jsonl
```

An implementation in another language plugs in the same way: behind a Python binding, or
behind a subprocess that exchanges `.npz` files (`rrb_exchange.save` / `load`).
`examples/external_dense.py` + `adapters/example_subprocess.py` show the subprocess
pattern end to end (the subprocess start-up is inside the timed `run` there, so it suits
long-running cases; a server process started in `prepare` avoids that).

### Shipped adapters

| adapter | options | what |
|---|---|---|
| `dense_numpy` | -- | the reference itself (baseline) |
| `fullseye` | `root=DIR`, `native=auto\|off`, `lib=PATH`, `label=NAME`, `border=auto\|ignore\|background` | fullseye's `realrun` package of a checkout (default: the checkout around this folder, or `$RRBENCH_FULLSEYE_ROOT`); `native=off` = its numpy engines; works for every version with the `RunSet` API (the first version included); `border=auto` uses `ignore` when the package's `erode` takes a `border` argument, else `background` (older versions) |
| `fullseye_v1` | `root=DIR` (required), `lib=PATH`, `native=off` | the first version of the `realrun` package, in another checkout (`$RRBENCH_FULLSEYE_V1_ROOT`); its compiled layer only if `lib` (or its checkout) provides one; erosion rule `background` |
| `layout_lab` | `layout=NAME`, `root=DIR` | fullseye's layout comparison kernels (`realrun/_layouts.py`; needs `tools/build_realrun_native.py --layouts`); erosion rule `background` |
| `example_subprocess` | `cmd=...` | the subprocess pattern (dense numpy in a child process) |

## Region-family suite (`rrb_family.py`)

A separate script times per-element operations on many regions at once (fullseye's
`realrun` region families; it needs that package, found in the checkout around this
folder or with `--root DIR`):

```
python3 rrb_family.py --suite quick
python3 rrb_family.py --suite standard --threads 1,4 --out family.jsonl --table family.txt
```

* **Inputs** (seeded): blobs on a jittered grid, each a perturbed ellipse / ellipsoid in its
  own cell (blobs never touch): 2-D 2048^2 with 1k / 10k / 100k blobs and 8 large ones,
  3-D 256^3 with 1k / 10k blobs and 4 large ones.  The family is read from the label image
  (untimed).
* **Ops**: `connection` of the union; per-element `dilate` / `erode` / `opening` with box
  r = 1, 3, 7 and polygonal disc / ball r = 3, 7; per-element `features` (area, bounding
  box, centroid); element-wise `intersection` with the family shifted by one pixel.
* **Methods**: `batched` (the family call, every thread count), `numpy` (the same call with
  the compiled layer off), `loop` (the single-region call in a Python loop over the
  elements, every thread count), `label` (numpy on the label image: per-label bounding-box
  crops grown by the reach with the dense decomposed morphology, `bincount` features,
  `(L == L2) & (L > 0)` for the intersection, label propagation for connection; skipped
  for connection on the large-blob inputs).  A single region with an extent keeps row
  pointers over the whole extent box, so the loop is skipped when that would need more
  than `--loop-mem-gb` (default 2) for the elements alone (a `skipped` record).
* **Timing**: one warm-up, then best of `--repeat`; a first run slower than `--slow-ms` is
  the only run (`*` in the table).  Each method's per-element areas (or component count)
  are checked against the first method's; a mismatch is marked `!`.
* **Output**: JSON lines (header, then one record per input / op / method / threads) and a
  table with the loop / batched and label / batched ratios.

## Exchange format for run sets (`rrbench-runs-1`)

How the bench hands runs to an implementation, and how one may hand them back
(`rrb_exchange.Runs`; `from_dense`, `to_dense`, `validate`, `save`, `load`):

* `shape = (n0, ..., W)`: the dense box; rows are lines along the last axis, numbered in C
  order over `shape[:-1]`;
* `row` int64, `start` float64, `end` float64: one entry per run, the half-open interval
  `[start, end)` in pixel units (pixel `c` covers `[c, c + 1)`), sorted by `(row, start)`;
  runs of one row are disjoint and do not touch; `0 <= start < end <= W`;
* `quantum` (float64, a power of two): every endpoint is a multiple of it; `1.0` is
  pixel-aligned (everything the bench generates);
* `row_ptr` int64 (`n_rows + 1`): CSR index, derived from `row`;
* file form: `.npz` with `row`, `start`, `end`, `shape` (int64) and `quantum`.

## Core-structure scenes (`rrb_core.py`)

Scenes that show what a change of the core structure would buy, timed on the present
core (design memo 0007): rows far apart (`sparse`, gaps of 0 to 1e9 rows), regions born
from a polygon (`polyline`, painted at the row centres, with an affine change done on the
runs and on the vertices), a chain of four transforms against the composed map applied
once (`chain`), and a 3x3 dilation on runs against rows packed as bits (`bits`).

```
python3 rrb_core.py --repeat 3 --out core.jsonl
python3 rrb_core.py --scenes sparse
```

One JSON line a measurement: `scene`, `case`, `op`, `seconds` and the sizes of the
scene (runs, occupied rows, row span, bytes of each form).  Where two forms must agree,
`same` (or the two areas) says whether they did.
