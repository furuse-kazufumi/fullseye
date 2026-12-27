# Depending on Fullseye from another project (stability contract)

Fullseye (working name imgevolve) is meant to be a **durable foundation** other
FullSense projects (onocollo / evis / hillco / xct / mcp-3d …) build on: it keeps
growing (more ops, more perception features), and consumers must keep working across
that growth. This document is the contract that makes that safe.

## How to depend on it

```powershell
pip install -e <path-to-fullseye>                 # editable; or add the dir to sys.path
```
```python
import fullseye as fs                              # the ONE public entry point
out = fs.apply(frame, "gaussian", 0.6)             # op library
cloud = fs.depth_to_points(depth, K)               # perception stack
```
Consumers import **`fullseye`** only — never the flat internal modules
(`ops`, `backends_*`, `api`, …) directly; those are implementation detail and may
be reorganised. Everything a consumer needs is re-exported from `fullseye`.

## The stability contract (what will NOT break)

1. **Additive growth.** New operators and functions are added freely. Existing
   public names in `fullseye.__all__` are **not removed or renamed** without an
   explicit, reviewed change.
2. **`fullseye` re-exports the whole public API.** Whatever `api.py` declares public
   is reachable from `import fullseye`.
3. **Enforced by a test.** `tests/test_public_api.py` runs in the full suite and
   **fails** if (a) any consumer-critical GOLDEN name disappears, (b) a name in
   `fullseye.__all__` stops resolving, (c) the facade drops an `api` public name, or
   (d) the core `apply` path breaks. So a change that would break a downstream
   project is caught before it lands. To intentionally rename/remove a public
   function, update `GOLDEN` in that test in the same commit (makes it explicit).
4. **Versioning.** `fullseye.__version__` / `fs.version()`. Consumers may pin.
5. **Dependencies.** The API core runs on numpy + scipy, but `pip install fullseye`
   installs every standard dependency in `pyproject.toml` (`dependencies`: among them
   PySide6-Essentials for Studio, Pillow, scikit-image, pandas, matplotlib and trimesh);
   there is no core-only install. OpenCV, PyWavelets, mahotas/SimpleITK and
   torch/kornia/CuPy are optional extras. Missing optional backends only disable their
   own ops (fail-closed).

## Discovering what's available (as it grows)

- **Agents / humans:** the `fullseye-ops` skill, installed by running `fullseye-rag` once
  — how to find an op by what it does (any of seven languages) and run it; auto-triggers on
  image/perception tasks.
- **Perception catalog:** [`docs/PERCEPTION_PHYSICAL_AI.md`](PERCEPTION_PHYSICAL_AI.md)
  (module/function/reference table + pipelines).
- **Per-project applications:** [`docs/CONSUMER_APPLICATIONS.md`](CONSUMER_APPLICATIONS.md).
- **Op library programmatically:** `fs.list_ops(include_ledger=True)` (without it the
  typed-ledger tier is skipped) / `fs.op_names()` / `fs.find_op(name)`; to find an op by what
  it does, `fs.search_ops("remove noise")` (the search by meaning that MCP `fullseye_find_ops`
  runs, not the MCP name search `fullseye_search_ops`); to check one exact name, `fullseye has
  <halcon_op>` (`py -3.11 imgevolve.py has <halcon_op>` in a source checkout); the whole index is
  `docs/OP_INDEX.json`.
- **Runtime device/comm/acquire menu:** `fs.capabilities()`.
- **Runnable template:** `examples/physical_ai_perception.py`.

## Two runtimes for composing ops

- `fs.FullseyeEngine` — a **linear** saved pipeline (JSON/ops → run/step/to_python).
- `fs.FullseyeGraph` — a **DAG** (branch + merge, e.g. residual = raw vs blurred, or
  a stereo pair through a 2-input op), same operator catalog.

## From an LLM (MCP server, 0.1.11 PoC)

`fullseye-mcp` is a dual-era stdio Model Context Protocol server. Modern clients use
protocol `2026-07-28`: they call `server/discover` and put their protocol version and
capabilities in every request's `_meta`, with no `initialize` handshake. Handshake-era
clients remain compatible through `initialize`; Fullseye negotiates `2025-11-25` and
`2025-06-18`, returning the requested revision when supported. A client that supports
both eras can probe `server/discover` and continue modern when it succeeds, while older
clients keep their existing wire behavior. It exposes **a small fixed set of tools, not one per operator**: search the catalog, read an operator's
knowledge-layer note (with its pre-rendered, gate-verified figures as `resource_link`s),
load a sample or a sandboxed image into a handle, apply one operator or a pipeline, and
inspect a handle, and fix the text inside an image against the string it should read
(`fullseye_fix_text`: repair only the flagged glyphs or redraw the whole line; the report
says `typo` or `unrelated` when the original text has nothing to do with the intended one).
Images travel as `fullseye://img/<sha16>` handles; every result carries
raw statistics **and** a verdict (`ok / constant / flat / saturated / nonfinite /
out_of_range / empty`), and a small input-vs-output figure is attached automatically only
when the verdict is not `ok`. The default is strict (`on_error="raise"`): a degraded
operator is refused with the reason; `allow_degraded=true` opts into fail-soft and then the
degradation ledger is always in the result. Paths outside the sandbox roots, unknown
operator names, sort mismatches, out-of-range knobs and unknown arguments are all refused
explicitly — nothing is coerced to "the nearest thing".

Every tool that runs operators accepts `device` (default `cpu`, so the same call gives the same
numbers on every host; `auto` = CUDA when the host has it,
otherwise CPU; `FULLSEYE_DEVICE` overrides; `cuda` on a CPU-only host runs on the CPU with the
reason recorded per op, as before). On a CUDA host `auto` also keeps the work on the CPU when
the measured crossover table (`fullseye/data/DEVICE_RULES.json`) says the GPU does not win at
this size, when an op without a hand-written GPU path is not on the measured allow-list
(`fullseye/data/gpu_auto_allow.json`, run through CuPy) or is smaller than the size it was
measured at, and when free VRAM is below `FULLSEYE_GPU_MIN_FREE_MB` (default 2048; `0` turns
the check off) — e.g. a local LLM holding the same GPU. Explicit `cuda` and `FULLSEYE_DEVICE`
outrank all of these. The result carries `acceleration` (`requested`, effective
`device`, `approximate: true` only when it really ran on CUDA, plus `path` —
`accel` / `allow_single` / `allow_resident` / `allow_pipeline` / `cpu` — and `reason` when the
CPU was chosen: `requested_cpu`, `env_cpu`, `no_cuda`, `vram_low`, `crossover`, `not_listed`,
`chain_only`, `no_cupy`, `below_measured_size`, `gpu_failed`; `fullseye_pipeline` adds one row
per stage) and the GPU/CPU segment plan; pass `parity_check: true` to also run the CPU reference
and record `max_abs_diff_vs_cpu` (doubles the work, so it is opt-in). `fullseye_describe`
(kind `op`) returns `gpu_paths` — whether the op has a hand-written GPU path, every matching
route (`kind` accel / native / shadow, where it may be used — single call, resident chain,
pipeline — and the measured speed-up), the primary route, and the size from which `auto` picks
the GPU — so an agent can choose before it runs anything. In Python: `fullseye.explain_device(...)`;
the one function that decides an op's GPU route is `gpu_route.route(op, context)`.
The `minimal` tool profile advertises `fullseye_pipeline` without `device` / `parity_check`
(they are still accepted; the minimal profile stays under its 1,500-token budget).

It runs from the wheel (0.2.0+). The catalog's sources of truth are `docs/OP_INDEX.json`
and the front matter of `docs/ops/**/*.md`, which are not inside the package; so
`tools/gen_mcp_data.py` copies the index and the six front-matter keys the server reads
(op / dim / category / in / out / halcon, plus the note's relative path — not the bodies)
into `fullseye/data/OP_INDEX.json` and `fullseye/data/OP_NOTES.json`, which ship as
package data (about 0.8 MB). Resolution order: index = package copy, then a repo `docs/`
if present, else `CatalogError`; notes = repo `docs/ops` (bodies available), then the
packaged front matter, else `CatalogError`. It never serves an empty catalog. From a
`pip install`, `fullseye_op_help` returns the shipped Studio help HTML instead of the
note body and says so (`note_body_unavailable`), and `fullseye_catalog_coverage` reports
`index_source` / `notes_source`. Regenerate the copies with `py -3.11 tools/gen_mcp_data.py`
(part of `tools/regen_all.py`); `tests/test_mcp_wheel.py` (`FULLSEYE_WHEEL_GATE=1`) builds
the wheel, installs it into a fresh venv and counts the catalog from outside the repo.
Details: [`MCP.md`](MCP.md).

## From other languages (C ABI)

`fullseye_abi.h` is a **specification-only C ABI** — 25 typed functions around 5 contract
operators (`fs_gauss`, `fs_threshold`, `fs_connection`, `fs_measure_all`, `fs_select_shape`),
plus the generic `fs_apply` (0.2.0, below) that reaches the 2-D registry by name — with a
Rust `cdylib` reference implementation in `rust/fullseye_core`. Because the library is a
plain C ABI there are no per-language bindings to maintain: Python (`ctypes`,
`python_ctypes.py`), C# (`DllImport`, `csharp/Program.cs`), C / C++ (`#include
"fullseye_abi.h"`, `c/main.c`) and LuaJIT (`ffi.cdef`, `luajit_ffi.lua`) all call the same
`.dll` / `.so` and, in the checked-in examples, print the same five lines. The examples in
[`rust/fullseye_core/examples/`](../rust/fullseye_core/examples/README.md) record which
toolchains were actually run (clang, gcc/MinGW, MSVC, .NET SDK 9, LuaJIT 2.1, CPython 3.11
as of 2026-09-15) rather than which ones exist.

What this is **not**: it is not the Python library (3,938 operators in the machine-readable
index) in another language. Its
purpose is to be a *second implementation* of a small contract, so that a differential
fuzzer and a header-including C caller can find specification bugs the Python tests cannot
— nine were found this way in 0.1.11 (connectivity, border mode, object ordering, status
codes, a missing ABI argument, a header that MSVC read as cp932, …). Speed is not the point:
the wins measured against Python were representation wins (run-length regions), not
language wins, and the losses were SIMD losses; see `CHANGELOG.md` 0.1.11.

### Every operator through one function: `fs_apply`

**Every operator of the 2-D registry (947 single-input operators; the 964 2-D operators of the
index minus the 17 n-ary ones; those whose backend is installed) is reachable through
`fs_apply`; the five contract operators also have a native route. Look at `route`.** The typed
ledgers (2,974 operators whose inputs are point clouds, signals, tables …) and the n-ary
operators cannot be carried by one image / region handle and are refused with a status code and
a reason — a later stage, not a silent gap. `fs_apply(op, inputs, n_in, params_json, route_pref, outputs,
out_cap, n_out, info)` names the operator as a string and takes its parameters as a JSON
object. Behind it are two routes — `"native"` (the Rust implementation of the five contract
operators) and `"python"` (an embedded CPython running the Python registry, present only when
the cdylib is built with `cargo build --release --features embed`; otherwise that route
answers `FS_E_NO_PYTHON` with the reason). `route_pref` is `0` auto / `1` native only /
`2` python only, and `fs_apply_info_t.route` always reports which one ran, `backend` which
Python implementation ran (`numpy`, `cv2`, …), `degraded` whether the fallback ledger recorded
anything, `message` the reason on failure or the resolved parameters (typed — `5` and `5.0`
are kept apart) on success. Parameters are validated in one place, the Python registry, with
the same fail-closed validator the MCP server uses (unknown key, wrong type, out-of-range, NaN
are refused; JSON must be RFC 8259). `fs_catalog_json` returns every name, its routes, input
kinds and parameter table. Forcing route 1 and 2 on the same input is the differential gate
(`tests/test_abi_apply.py`); the Python side is `fullseye/abi_bridge.py`.

Runtime requirements, stated plainly (nothing is bundled yet): `python311.dll` must be found
by the OS loader (next to the executable or on `PATH`) — it is a static import, because pyo3
imports data symbols and `/DELAYLOAD` cannot link them; the standard library location is
resolved from `FULLSEYE_PYTHON_HOME`, then the PEP 514 registry, then the loaded DLL's
directory; the bridge (`fullseye/abi_bridge.py`) is imported from that interpreter's
`site-packages` — since 0.2.0 the wheel ships it (`tests/test_abi_wheel.py` installs the wheel
into a fresh venv and drives `fs_apply` from outside the repo) — or from a checkout named by
`FULLSEYE_ROOT` (found automatically when the DLL lives under the checkout's `target/`). Note
that `FULLSEYE_PYTHON_HOME` names an *installation*, not a venv, so a non-Python host uses that
installation's `site-packages`. When the host process already
is CPython (`ctypes`), nothing is started and the host's interpreter — a venv included — is
used; a host running a
different CPython version is refused. Arrays cross the boundary by copy (measured on a
512×512 float64 Gaussian, σ=2, warm: native 7.0 ms; python route 4.8 ms of which the cv2 kernel
is 1.6 ms — the rest is the copy and the dictionary round trip).

Next stage, not done: bundle a CPython so the cdylib is self-contained. The plan is
python-build-standalone (`cpython-3.11.*-x86_64-pc-windows-msvc-install_only_stripped`,
about 24 MB) unpacked next to the cdylib, `fs_python_init("<that dir>")` as the home, and the
`fullseye` package plus its numpy/scipy/cv2 wheels installed into it; zero-copy arrays are a
separate step (a borrowed numpy view must not outlive the Rust buffer it wraps —
`borrow_from_array` and friends make that easy to get wrong, so the copy stays until a test
pins the lifetime).

### C SDK sanitizer scope

The ASan-only CTest build finalizes its owned CPython at executable exit, but CPython 3.11,
NumPy, and SciPy can still retain interpreter-global allocations. The CI suppression therefore
matches `libpython3` only in that sanitizer job; it is not enabled for normal builds. This can
hide a missing `DECREF` when its allocation was made inside CPython, so
`test_released_c_api_calls_do_not_keep_growing_cpython_allocations` repeats the same released
C API call 1,000 times and checks `sys.getallocatedblocks` after every 100 calls. Native
allocations that do not pass through libpython remain LSan failures.

ASan 専用 CTest build は実行ファイル終了時に自前で起動した CPython を finalize するが、
CPython 3.11、NumPy、SciPy は解釈系全体の確保を残すことがある。このため CI の抑制は
sanitizer job に限って `libpython3` に当て、通常 build では有効にしない。CPython 内部で
確保した `DECREF` 漏れを隠し得る弱点は、同じ C API 呼出しを解放つきで 1,000 回実行し、
100 回ごとの `sys.getallocatedblocks` が増え続けないことを検査して補う。libpython を通ら
ない native 確保は引き続き LSan の失敗になる。

## Honest boundary

Fullseye is classical (numpy/scipy, no learned detectors/segmenters/priors). It
covers geometry, filtering, measurement, classical stereo/point-cloud/pose/terrain/
odometry/occupancy — not learned recognition. Consumers needing learned models pair
Fullseye with their own model; Fullseye supplies the measurement/geometry substrate.

## Working with other tools

Fullseye meets other tools in data only: a file or a message whose form is public. Inside there is one form for each kind of thing; every
format is read into it and written from it.

| you have or need | call | what it takes care of |
|---|---|---|
| a picture of OpenCV, Pillow, PyTorch, a camera | `picture_from`, `picture_to` | order of colours, value of white, axis of the colours |
| a table in Excel, Power BI, pandas, CSV | `table_save`, `table_open`, `table_frame`, `table_from_frame` | units, types, gaps and the reasons for them; zeros in front of a serial number |
| regions for COCO, YOLO, CVAT | `annotation_make`, `annotations_write`, `annotations_read`, `annotation_labels` | holes, pieces, overlaps, numbers of classes |
| a ROS 2 robot | `ros_message`, `ros_value`, `ros_text`, `ros_from_text` | metres, radians, x y z w, frame, time |
| a point cloud, a mesh, a volume | `cloud_read`, `cloud_write`, `mesh_read_*`, `mesh_write_*`, `nifti_*`, `ome_tiff_*` | see `docs/FILE_FORMATS.md` |
| the result of an inspection for a factory system | `result_make`, `result_read`, `result_table` | OK / NG / unknown, units, limits, reasons, versions |
| MQTT, OPC UA | `ResultSender` | keeps results until they are confirmed; this PC only unless you say otherwise |
| a PLC, a camera | `fullseye_comm`, `acquire` | see `docs/CONNECTIVITY.md` |

Where the promises differ, and a result would be wrong without any message:

| | Fullseye | elsewhere |
|---|---|---|
| values of a picture | 0..1, float64 | 0..255 (OpenCV, Pillow); 0..4095 in 16 bits (12-bit cameras) |
| colours | red, green, blue | blue, green, red (OpenCV) |
| axes of a picture | rows, columns, colours | colours, rows, columns (PyTorch, ONNX) |
| a place | (row, column) in tables | (x, y) in OpenCV, COCO, YOLO, CVAT |
| the first pixel | its centre is 0; an outline of `annotations_write` runs along the edges | its corner is 0 in outlines of COCO, YOLO, CVAT; the centre is 0.5 there |
| angles in a picture | counter-clockwise on the screen | clockwise (OpenCV, as y goes down) |
| lengths | the unit that you gave, usually mm | metres (ROS, glTF, VRM) |
| turns | matrix; four numbers as w, x, y, z | x, y, z, w (ROS, glTF, SciPy, VMC); w, x, y, z (MuJoCo, Blender) |

### The result of an inspection

`result_make` gives one JSON form for one part; `result_schema()` describes it for other languages. Runnable: `examples/inspection_result_to_factory.py`.
`unknown` is never a good part: treat every verdict but `OK` as not good.

How it lies next to two published models (it is not a file of either; the names are given so that a program can translate):

| Fullseye | QIF 3 (ISO 23952) | OPC UA for Machine Vision (OPC 40100-1, VDMA 40100) |
|---|---|---|
| item verdict `OK` / `NG` / `unknown` | `CharacteristicStatusEnum`: `PASS` / `FAIL` / `INDETERMINATE`, or `NOT_ANALYZED` when nothing was measured | inside `resultContent`, which the standard leaves open |
| the inspection ran / was refused | - | `resultState`: 1 Completed / 4 Failed. `NG` is a completed inspection |
| `id` | - | `resultId` |
| `part.number` / `serial` | - | `productId` / `partId` |
| `pipeline.name` and `version` | - | `internalRecipeId` |
| `pipeline.settings_sha256` | - | `internalConfigurationId` |
| `time.finished` | - | `creationTime` |
| `items`, `images`, `lot`, `reasons`, `device` | - | no field of its own; `resultContent` |

A `-` means that the place in QIF was not looked up, not that there is none.

### Sending results

```python
with fullseye.ResultSender("mqtt://127.0.0.1:1883/line1/results", outbox="outbox") as line:
    line.send(result)              # comes back at once
    if line.status()["pending"] > 100:
        ...                        # the line has been down for a while: tell somebody
```

- Another PC: `allow_remote=True` with `mqtts://` (`ca_file=` for a certificate of your own), or OPC UA with `cert_file=`, `key_file=`, `ca_file=`.
- A proxy from the environment (`mqtt_proxy`, `http_proxy`, ...) is not used: the connection goes to the address that you gave.
- Read `username=` and `password=` from where your company keeps them, not from the program text.
- Results arrive in the order of `send`, by a running number, never by the clock. Each has `delivery`: `sequence`, `stored`, `sent`, `newer` (later results
  that were already waiting) and `quality`: `latest` or `old`.
- **While the line is down, a variable of OPC UA keeps the result of an earlier part, also an `OK`.** Nothing on the sending side can change that. Use a result
  for a part only when `part.serial` is that of the part (without serial numbers: when `sequence` is not the one of the part before) and `quality` is `latest`.
  When that does not come in time, there is no verdict: treat the part as not good.
- A result can arrive twice; compare the `id`. A gap in `sequence` is a result that was lost or set aside.
- A stored file that is damaged, or that the other side does not take while it takes the next one, is set aside as `bad_...` in the folder. It is not counted as
  sent; `status()["set_aside"]` and the log say so. Look at it: it may be an `NG`.
- Do not copy stored results from one folder into another: their numbers do not fit, and they are set aside (never deleted). To send what another PC has
  left, open a `ResultSender` with that whole folder.
- One folder, one sender at a time; a second one is refused. A method of OPC UA counts as done when the call succeeds, whatever it returns.
- `signal_verdict(io, result["verdict"])` with `unknown` sets all lines low and raises `ValueError`. All lines low is not a good part.
- Give serial and order numbers as text: many programs keep only about 16 digits of a number in JSON.
- Do not steer a machine with these messages. Use the signals of `signal_verdict`, and the safety circuits of the machine.
