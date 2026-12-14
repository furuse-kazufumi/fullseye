# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Windows の NumPy 1.x でも大きさ・予算の整数を 32 bit に巻き戻さない門。

Windows 版 NumPy 1.x の既定整数は int32 なので、``np.prod(shape)`` は
2**31 を越えると例外を出さずに巻き戻る。ここでは巨大配列を作らず、shape だけを
持つ偽物と予算値を受け取る probe で、実体化より前の上限検査を通す。

The static gate covers shipped Python modules.  Floating-point geometric products
are deliberately excluded with a reason: forcing those through an integer product
would change their numerical contract rather than repair a size calculation.
"""
from __future__ import annotations

import ast
from pathlib import Path

import numpy as np
import pytest

import precision_union
import rangedoppler
import render3d
import tomography_gpu


ROOT = Path(__file__).resolve().parents[1]

#: ``np.prod`` is correct here because the operands are physical floating-point
#: lengths, not element counts.  Keep the reason beside each exception so a new
#: exception cannot be added as an unexplained escape hatch.
FLOAT_PRODUCT_ALLOWLIST = {
    ("examples/poc_real_file_formats.py", "chapter_nifti", "np.prod(np.asarray(vol.shape) * meta['pixdim'])"):
        "the operands are floating-point voxel pitches and the result is a physical field of view",
    ("render3d.py", "_grid_dims", "np.prod(dims)"):
        "dims is a float grid estimate; the following isfinite check rejects overflow",
    ("studio.py", "cluster_feature_table", "np.prod(dims)"):
        "dims contains floating-point OBB side lengths and the result is a physical volume",
}


class _ShapeOnly:
    """Declare a shape without supplying storage or an array conversion hook."""

    def __init__(self, shape):
        self.shape = shape


class _BudgetObserved(Exception):
    def __init__(self, n_bytes):
        super().__init__(n_bytes)
        self.n_bytes = n_bytes


class _BudgetProbe:
    def asarray(self, value):
        return np.asarray(value)

    def fits(self, n_bytes):
        raise _BudgetObserved(n_bytes)


class _FilterStackShapeOnly(_ShapeOnly):
    def reshape(self, *shape):
        self.reshape_shape = shape
        return self


def test_gyroid_huge_shape_is_refused_by_the_cap_without_allocation():
    with pytest.raises(ValueError, match="cap"):
        render3d.gyroid_solid_mask(shape=(2048, 2048, 1024), periods=-1.0)


@pytest.mark.parametrize(
    "converter,shape",
    [(rangedoppler._as_beat_cube, (1, 50000, 50000)),
     (rangedoppler._as_map, (50000, 50000))],
)
def test_rangedoppler_shape_only_input_is_capped_before_materialisation(converter, shape):
    with pytest.raises(ValueError, match="cap"):
        converter(_ShapeOnly(shape), "input", "test")


def test_tomography_row_budget_uses_the_full_python_integer():
    stack = _FilterStackShapeOnly((50000, 50000, 2))
    with pytest.raises(_BudgetObserved) as caught:
        tomography_gpu._filter_rows(_BudgetProbe(), stack, "ramp", 1.0, 1.0)
    # n_pad=4 and bytes_per_row=3*4*4=48; no large array was constructed.
    assert caught.value.n_bytes == 50000 * 50000 * 48
    assert stack.reshape_shape == (-1, 2)


def test_precision_union_dense_byte_count_uses_the_full_python_integer():
    packed = precision_union.PrecisionUnion(
        shape=(50000, 50000), dtype=np.uint16, tile=32, tiles=[], grid=(0, 0))
    assert packed.dense_nbytes == 50000 * 50000 * np.dtype(np.uint16).itemsize


def _is_numpy_prod(call):
    func = call.func
    return (isinstance(func, ast.Attribute) and func.attr == "prod"
            and isinstance(func.value, ast.Name) and func.value.id == "np")


def _mentions_shape(node):
    for part in ast.walk(node):
        if isinstance(part, ast.Attribute) and part.attr == "shape":
            return True
        if isinstance(part, ast.Name):
            name = part.id.lower()
            if name in {"shape", "sh", "dims", "sides"} or name.endswith("_shape"):
                return True
    return False


def _has_int64_dtype(call):
    for kw in call.keywords:
        if kw.arg != "dtype":
            continue
        value = kw.value
        return ((isinstance(value, ast.Attribute) and value.attr == "int64")
                or (isinstance(value, ast.Name) and value.id == "int64"))
    return False


def _function_name(tree, node):
    best = "<module>"
    best_span = None
    for parent in ast.walk(tree):
        if not isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        end = getattr(parent, "end_lineno", parent.lineno)
        if parent.lineno <= node.lineno <= end:
            span = end - parent.lineno
            if best_span is None or span < best_span:
                best, best_span = parent.name, span
    return best


def _unsafe_shape_products(source, path="sample.py"):
    tree = ast.parse(source)
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and _is_numpy_prod(node) and node.args
                and _mentions_shape(node.args[0]) and not _has_int64_dtype(node)):
            continue
        found.append((path, _function_name(tree, node), ast.unparse(node), node.lineno))
    return found


def _production_files():
    skipped = {".git", ".venv", "build", "dist", "node_modules", "site-packages", "tests"}
    for path in sorted(ROOT.rglob("*.py")):
        if skipped.isdisjoint(path.relative_to(ROOT).parts):
            yield path


def test_shape_size_products_use_python_int_or_explicit_int64():
    offenders = []
    allowed_seen = set()
    for path in _production_files():
        rel = path.relative_to(ROOT).as_posix()
        for filename, function, expression, line in _unsafe_shape_products(
                path.read_text(encoding="utf-8"), rel):
            key = (filename, function, expression)
            if key in FLOAT_PRODUCT_ALLOWLIST:
                allowed_seen.add(key)
            else:
                offenders.append(f"{filename}:{line} ({function}): {expression}")
    assert allowed_seen == set(FLOAT_PRODUCT_ALLOWLIST), (
        "np.prod(shape) の許可項目が古いか走査から外れた: %r"
        % (set(FLOAT_PRODUCT_ALLOWLIST) - allowed_seen,))
    assert not offenders, (
        "shape の要素数を既定 dtype の np.prod で数えている。Python の任意精度整数を使う "
        "math.prod、または dtype=np.int64 を明記する:\n  " + "\n  ".join(offenders))


def test_static_gate_rejects_default_dtype_and_accepts_safe_forms():
    unsafe = "import numpy as np\nn = int(np.prod(value.shape))\n"
    explicit = "import numpy as np\nn = int(np.prod(value.shape, dtype=np.int64))\n"
    python_int = "import math\nn = math.prod(value.shape)\n"
    assert len(_unsafe_shape_products(unsafe)) == 1
    assert _unsafe_shape_products(explicit) == []
    assert _unsafe_shape_products(python_int) == []
