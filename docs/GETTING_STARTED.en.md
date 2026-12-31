---
title: "Getting started (running in 5 minutes)"
description: "Install Fullseye and run your first operator in five minutes."
lang: en
---
<!-- i18n-source-sha: 53a54cb511c8 -->
# Getting started (running in 5 minutes)

<!-- i18n-switcher -->
[日本語](./GETTING_STARTED.md) · **English** · [简体中文](./GETTING_STARTED.zh.md) · [繁體中文](./GETTING_STARTED.tw.md) · [한국어](./GETTING_STARTED.ko.md) · [Deutsch](./GETTING_STARTED.de.md) · [हिन्दी](./GETTING_STARTED.hi.md)


## Which one is your job? (three ways in)

Fullseye is broad, so if you can't decide **which single file to open first** you stall. What
follows are not freshly written demos but **examples a gate already runs every time** (if one
breaks, CI goes red).

| Way in | Who it's for | 5 min: just run it | 30 min: follow the internals | Half a day: on your own data |
|---|---|---|---|---|
| **Explainable visual inspection** | inspection / QA | `python -m examples.poc_solder_fillet_aoi` — AOI of a solder fillet | `python -m examples.poc_fabric_defect` — count misses and false alarms separately | "Detect" in [CAPABILITIES.md](CAPABILITIES.en.md) → your own image in Studio |
| **3-D for robots** | robotics / 3-D metrology | `python -m examples.perception_pipeline` — stereo → depth → point cloud → traversability | `python -m examples.grasp_pose` — fit a point cloud to a model for 6-DoF pose and grasp direction | [EXAMPLES_3D.md](EXAMPLES_3D.md) → feed your own cloud/mesh |
| **Physics-based NDT** | X-ray / optics / metrology | `python -m examples.ct_reconstruction` — projection → reconstruction → dimensions in mm and defect count | `python -m examples.poc_ct_void_morphology` — why a single pass/fail number is blind to shape | "Shape" in [CAPABILITIES.md](CAPABILITIES.en.md) → your own volume |

The examples use synthetic scenes or known dimensions to check results. Some PoCs also print a comparison baseline. [MATURITY.md](MATURITY.md) records which checks run and where they use real data.
Set the environment variable `FULLSEYE_FIGURES=off` to see the numbers without writing figures.

The `python -m examples.<name>` commands work after a PyPI install from any working directory.
From a clone, run the corresponding `py -3.11 examples/<name>.py` command from the clone root.

---

This guide gets Fullseye (working name imgevolve) running by the shortest path: **install → build
your first pipeline → run it → look at the result**, in an order that doesn't get you stuck. For
fuller setup see [INSTALL.md](INSTALL.en.md), for everything Studio does see
[STUDIO_GUIDE.md](STUDIO_GUIDE.en.md), and for running from code see [ENGINE.md](ENGINE.en.md).

Fullseye is an **image-processing operator library whose inputs and outputs are numpy arrays**,
with an **HDevelop-style visual pipeline-design environment (Fullseye Studio)** and an **execution
runtime (FullseyeEngine)** on top. In HALCON/HDevelop terms, it reproduces the two-stage
"assemble the procedure in HDevelop, call it from your own app via HDevEngine" shape directly in
Python + numpy.

---

## 1. Install (1 minute)

Prerequisite: **Python 3.11** (`py -3.11` on Windows, `python3.11` on Linux). Use the same interpreter for the `python` commands below.

```powershell
py -3.11 -m pip install fullseye
python -m fullseye --version
```

The core API runs on **numpy and scipy**. A standard `pip install fullseye` also installs
PySide6-Essentials for Studio, Pillow for image I/O, scikit-image and more (the direct dependencies are
listed under `dependencies` in `pyproject.toml`). Only heavier extra backends such as OpenCV,
PyWavelets and mahotas / SimpleITK are optional; if one isn't installed, only that backend's own
operators are disabled (graceful degradation).

```powershell
py -3.11 -m pip install "fullseye[opencv]" # OpenCV-only image API and cv_* operators
python -m studio                           # Studio starts after the standard install
```

The list of extras and what each means is collected in [INSTALL.md](INSTALL.en.md). `gui` and `pil`
are empty compatibility aliases for existing install commands.

The next steps can also be read in the terminal. `fullseye guide` prints the first steps (Studio, finding an
operator, a pipeline on your own image, MCP, the documentation search, `fullseye doctor`) in English or Japanese
(`--lang en` / `--lang ja`), and `fullseye guide --for-llm` prints the same steps as Markdown for an AI agent.
`fullseye guide --mcp-config <client>` prints the server entry to paste into an MCP client (`<client>` = `generic` /
`qwen` / `claude` / `gemini` / `cursor` / `vscode` / `copilot-cli` / `codex`; TOML for `codex`, JSON for the others).
When the command is not on `PATH`, use `python -m fullseye guide`. `fullseye` with no arguments only prints a short
page of where to start.

If the MCP server would refuse the package selected through `PYTHONPATH`, the guide prints a notice on stderr. With the same Python, install from the source checkout as shown below, or install a wheel, before using the configuration.

### Running code examples in Windows PowerShell

Pasting a multi-line Python block directly into PowerShell can let the shell consume its quotes.
Use one of the following reliable forms:

```powershell
# Save the Python block from section 2 as first_run.py
py -3.11 first_run.py

# If you would rather not save a file: pipe a here-string to Python's standard input
@'
import fullseye
print(fullseye.op_names()[:3])
'@ | python -
```

Developers working on Fullseye should clone the repository and use an editable install:

```powershell
git clone https://github.com/furuse-kazufumi/fullseye
cd fullseye
py -3.11 -m pip install -e .
```

> You can also try it without installing. Make the repository root (`<path-to-fullseye>`) your
> working directory and put that path on the `PYTHONPATH` environment variable, and `import
> fullseye` will work. The `fullseye` / `fullseye-studio` commands (console scripts), however,
> only become available once you run `pip install -e .`.

---

## 2. Run a single operator first (Python)

```python
import fullseye, numpy as np

frame = np.clip(np.random.default_rng(0).random((64, 64)), 0, 1)   # gray H×W in [0,1]

edges = fullseye.apply(frame, "sobel_amp")     # image → image (gradient magnitude)
seg   = fullseye.apply(frame, "otsu")          # image → region (0/1 binary)
n     = fullseye.apply(seg,   "count_obj")     # region → feature (object count = Python float)
print(n)                                       # e.g. 25.0
```

> **The argument order is `apply(image, name, a, b)`** — the first argument is the array, the
> second is the op name. Passing them the other way stops with `TypeError: ... arguments look
> swapped` from 0.1.9 on (up to 0.1.8 it became numpy's unrelated "truth value of an array is
> ambiguous" error). `a`/`b` are finite values in 0..1. A string / `None` / NaN is an immediate
> `TypeError`/`ValueError`; out-of-range values are clamped and recorded in the ledger.

- `apply(image, name, a=0.5, b=0.5)` applies **one operator**. `name` resolves as either the
  **operator name** (e.g. `gaussian`) or the **HALCON alias** (e.g. `gauss_filter`).
- `a`, `b` are the **two knobs (0.0–1.0)** each operator carries. Their meaning differs per
  operator (radius / threshold / σ, etc.).
- The output data kind is determined by the operator: `image` (gray) / `region` (binary) /
  `feature` (scalar float) / `color` (RGB) / `contour` (XLD) / `volume` (3D).
- **What happens on failure** (from 2026-09-03): under the default `on_error="fallback"`, even if
  an op fails internally it returns a harmless value matching the type (a copy of the input for an
  image, etc.), and a **`FullseyeFallbackWarning` is emitted just once per op**. What fell back and
  how often is available via `fullseye.fallbacks()` / `fullseye.fallback_counts()`. Passing
  `on_error="raise"` (or the environment variable `FULLSEYE_ON_ERROR=raise`) makes it
  **fail-closed**: the op's real exception, dtype contract violations (integer/bool images), and
  GPU-kernel failures propagate as-is. **Data kind mismatches are only partially checked** (e.g. passing
  an RGB `(H,W,3)` to a 2-D op is treated as a volume and does not raise even under `raise` —
  `docs/KNOWN_ISSUES.md` #32-4). `raise` is recommended for CI and validation.

Integer-image handling is as follows:

| Input | Default `on_error="fallback"` | Validation `on_error="raise"` |
|---|---|---|
| `uint8` / `uint16` / `bool` | convert to float64 `[0,1]`, continue, and record a warning/ledger event | refuse at the boundary; e.g. `fullseye.apply(img, "gaussian", on_error="raise")` |
| float64 `[0,1]` | run unchanged | run unchanged |

`examples/quickstart.py` runs its API stages first. A wheel does not contain the checkout-only
`baseline.py` / `evolve.py` / `codegen.py` / `difftest.py`, so it prints
`checkout-only stages skipped` and exits successfully after the API stages. A checkout runs all
four stages.
- **Multi-input ops** (`add_image` / `union2` etc., `tier == "nary"` in `list_ops()`) take their
  **inputs as a list**: `fullseye.apply([img1, img2], "add_image")`.
- **Template matching** (`ncc_locate` / `shape_locate`) takes the image to search for via
  `template=`: `corr, row, col = fullseye.apply(img, "ncc_locate", template=patch)` (the returned
  row/col is the **center** of the match). Without a template it returns the no-match `[0, 0, 0]`.

You can discover what operators exist like this:

```python
fullseye.op_names()                 # all registry operator names
fullseye.list_ops(search="edge")    # substring search over name / HALCON name / category
fullseye.list_ops(data_kind="region")  # filter by input data kind
fullseye.categories()               # list of categories
```

Existing calls with `sort=` still work and issue a deprecation warning. Use `data_kind=` in new code.

---

## 3. Build a pipeline (chaining several operators)

Passing an array through several operators in sequence is a "pipeline": it threads the array
through each stage and returns the final result.

```python
# same a, b across all stages (same shape as the CLI)
out = fullseye.run_pipeline(frame, ["gaussian", "sobel_amp", "otsu"])

# when you want different knobs per stage (specify as (name, a, b) tuples)
out = fullseye.run_pipeline(frame, [("gaussian", 0.3, 0.5), ("otsu", 0.4, 0.5)])
```

This is "smooth → edge magnitude → Otsu threshold", a typical example of turning an image into a
binary edge map. Use `recipes.names()` to list the recipes included with Fullseye.

```python
import recipes
recipes.names()                                   # list of recipe names
stages = recipes.stages("Edge — Sobel + Otsu")    # [(op, a, b), ...]
out = fullseye.run_pipeline(frame, stages)
```

---

## 4. Build it visually (Fullseye Studio)

Without writing code, you can search for operators and lay them out, turn the knobs with sliders,
run them one stage at a time, and assemble the pipeline while watching the intermediate results.
Studio is part of the standard installation. On the first interactive `fullseye` or
`fullseye-studio` command it registers once in the Windows Start menu or Linux app menu; set
`FULLSEYE_NO_SHORTCUTS=1` or `shortcuts/auto_register=false` in Studio settings to opt out.

```powershell
python -m studio            # installed module; works from any working directory
```

It has three panels.

- **Left (Operators)**: filter operators by category / search and **double-click to insert**
  (Edit ▸ Focus operator search = **Ctrl+F** jumps to the search box). Sample pipelines load from
  here too. **Insert (＋) works like HDevelop's operator window**: adding a stage to the pipeline
  also writes a `op (a, b)` line at the cursor position in the Program window (values at full
  `repr` precision; when the Program has unapplied hand-edits it inserts only the line, reflected on
  Apply).
- **Center (Pipeline)**: the list of laid-out stages. Reorder by drag or Ctrl+↑/↓, and adjust the
  **knobs a / b** of the selected stage. The knobs are always 0..1 values, but **ops that have a
  display spec (`param_specs.py`) can be operated in their real units** — for `gaussian`, σ in px
  (slider + unit spinbox); for `median`, the kernel size in a 3/5/7/9 combo; for `reg_erode`, the
  iteration count in an integer spin; for `aug_barrel`, b as a "pincushion" checkbox. The 0..1 spin
  on the right is always the raw value (for exact input). The specs are hand-written from the
  conversion formulas in ops.py (`0.3 + 2.7·a`, etc.) and cross-checked against the implementation
  by tests (`tests/test_studio_params.py`). Ops with no spec keep the two 0..1 sliders as before.
  The stage list is written in display units too (`gaussian (blur σ=1.08 px, b=–)`). **Reset
  (Home) → Step (Ctrl+→) → Run all (Ctrl+Enter)** runs one stage at a time or all at once.
- **Right (Image / Perception / Analysis)**: the result image zoomed/panned, a histogram, the
  Inspector (examine image / region / feature values), and the v14 perception panel (optical flow /
  stereo depth, etc.). **Right-click the image view** for Fit / 1:1 / Zoom / Save result / Save
  view as shown / Copy / Display mode / 3D surface (the same actions as the menu). Extra graphics
  windows you open also get a small strip of Fit·1:1·±·Save and the same right-click menu, and the
  3-D viewer (Ctrl+4) has right-click Reset view / toggle first-person (perspective) / Wireframe /
  Save screenshot.

You can **Export (Ctrl+E)** the assembled pipeline as an `--ops` string or Python code, and **Save
pipeline (Ctrl+Shift+S)** it as JSON. All features and shortcuts are in
[STUDIO_GUIDE.md](STUDIO_GUIDE.en.md); inside the app, **Ctrl+F1** shows the shortcut list and **F1** shows help for the selected op.

---

## 5. Run a saved pipeline (CLI / code)

A JSON you `Save pipeline`d in Studio (or an `--ops` string) runs directly against a file. This is
the HDevEngine-equivalent path of "run what you designed without rewriting it".

Run this example from an empty working folder. Use `frame` from the first Python example to write an input image, then save the pipeline as JSON from Python.

```python
eng = fullseye.FullseyeEngine.from_ops("gaussian,sobel_amp,otsu")
eng.save("edge.json")
fullseye.write_image("in.png", frame)
```

```powershell
# check the saved JSON's I/O and stages (structure check, no image)
python -m fullseye run edge.json --describe

# apply to an image and save the result
python -m fullseye run edge.json in.png --out result.png

# save the result of each stage (step_00.png, step_01.png, ...)
python -m fullseye run edge.json in.png --stepwise --out step.png

# export the pipeline as a standalone Python function
python -m fullseye run "gaussian,sobel_amp,otsu" --to-python
```

To run from code, use `FullseyeEngine` (details in [ENGINE.md](ENGINE.en.md)).

```python
import fullseye
eng = fullseye.FullseyeEngine.load("edge.json")     # or .from_ops("gaussian,sobel_amp,otsu")
print(eng.input_kind(), "->", eng.output_kind())    # image -> region
out = eng.run(frame)                                # numpy in, numpy out
steps = eng.run_stepwise(frame)                     # intermediate result of each stage (list)
```

---

## 6. Apply one at a time on the CLI

When you want to process an image file directly, the CLI is the quickest (OpenCV or Pillow needed
for image I/O).

```powershell
python -m fullseye ops --search edge                    # search operators
python -m fullseye has gauss_filter                     # is the HALCON name implemented + how to call it
python -m fullseye apply gauss_filter in.png out.png --a 0.6
python -m fullseye pipeline in.png out.png --ops "gaussian,sobel_amp,otsu"
```

`apply` / `pipeline` take a common `--a` / `--b` for every stage. When you want different knobs per
stage, use `run_pipeline` (Python) above, or Studio.

The chapter-by-chapter report from `python -m fullseye coverage` needs `data/halcon_operators.json`. From the repository root, `python tools/halcon_scrape.py` downloads the table from MVTec and requires network access. With no table, coverage reports the number of bundled HALCON names, and `ops --search`, `has`, and `doctor` work offline.
`python -m fullseye doctor` exits nonzero when it reports an issue requiring action, such as an installed distribution that differs from the imported source.

---

## If you get stuck

| Symptom | What to do |
|---|---|
| `ModuleNotFoundError: No module named 'fullseye'` | run `pip install -e .`, or put the repo root on `PYTHONPATH` |
| no `fullseye` / `fullseye-studio` command | use `python -m fullseye ...` / `python -m studio` with the Python where Fullseye is installed; no source file is needed in the working directory |
| Studio won't start | broken standard dependency. `pip install --force-reinstall fullseye` |
| `cannot read ...` in `apply` / `pipeline` | the message distinguishes a missing path, permission failure, and unsupported/undecodable format. Check the path/current directory, permissions, and PNG/JPEG/BMP/TIFF (or another installed-reader format), then run `python -m fullseye doctor` |
| an extra backend's operator is "unknown" | that backend isn't installed. `python -m fullseye has <op>` names the missing extra; add `.[opencv]` `.[wavelets]` `.[extra]`, etc. (scikit-image is a standard dependency, and `.[skimage]` is an empty compatibility alias) |

For fuller troubleshooting see [INSTALL.md](INSTALL.en.md).

## What to read next

- **[INSTALL.md](INSTALL.en.md)** — complete setup guide (choosing extras, Windows/Linux installers, minimal/embedded configs)
- **[STUDIO_GUIDE.md](STUDIO_GUIDE.en.md)** — complete Fullseye Studio guide
- **[ENGINE.md](ENGINE.en.md)** — FullseyeEngine (design → run) guide
- **[C_API.md](C_API.md)** — calling Fullseye from C / C++ (checked compilers, Windows steps, a minimal example) _(ja)_
- **[README.md](README.en.md)** — documentation index
