"""製品入口で旧カーネルと比較する。 / Compare old kernels through the production entry points."""

from contextlib import contextmanager
from unittest.mock import patch

import numpy as np

import api
import backend_safe
import fullseye as fs
import ops


def _old_cpu_core(op, v, a, b, source):
    if (op.name == "median" and type(source) is np.ndarray and source.dtype == np.uint8
            and source.ndim == 2 and source.size):
        out = ops._median(v, a, b, byte_samples=source)
        backend_safe._note_nonfinite(out, v, op.out_sort, op.name)
        return backend_safe.sanitize(out, v, op.out_sort)
    return ops.RT[op.name](v, a, b)


@contextmanager
def legacy_registry(name, reference):
    original = ops.RT[name]
    ops.RT[name] = backend_safe.guard(reference, fs.find_op(name).out_sort, name=name)
    try:
        with patch.object(api, "_cpu_core", _old_cpu_core):
            yield
    finally:
        ops.RT[name] = original


def outcome(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except Exception as exc:
        return type(exc), str(exc)


def assert_same(actual, expected, case):
    assert type(actual) is type(expected), case
    if isinstance(expected, np.ndarray):
        assert actual.dtype == expected.dtype, case
        assert actual.shape == expected.shape, case
        assert actual.tobytes() == expected.tobytes(), case
    elif isinstance(expected, dict):
        assert actual.keys() == expected.keys(), case
        for name in expected:
            assert_same(actual[name], expected[name], (case, name))
    elif isinstance(expected, tuple):
        assert len(actual) == len(expected), case
        for i, (x, y) in enumerate(zip(actual, expected)):
            assert_same(x, y, (case, i))
    else:
        assert actual == expected, case


def check_registry(name, reference, cases, *, pipeline=False):
    for i, (image, a, b, kwargs) in enumerate(cases):
        def call(image, a, b, kwargs):
            if pipeline:
                return fs.run_pipeline(image, [(name, a, b)], fast=False, **kwargs)
            return fs.apply(image, name, a, b, fast=False, **kwargs)

        with legacy_registry(name, reference):
            expected = outcome(call, image, a, b, kwargs)
        assert_same(outcome(call, image, a, b, kwargs), expected, i)


def rank_cases():
    rng = np.random.default_rng(2187)
    for i in range(224):
        h, w = (129 + i % 13, 133 + i % 19) if i < 112 else (1 + i % 47, 1 + i % 39)
        shape = (h, w)
        mode = i % 7
        if mode == 0:
            x = np.full(shape, i, dtype=np.uint8)
        elif mode == 1:
            x = rng.integers(0, 5, shape, dtype=np.uint8) * np.uint8(63)
        elif mode == 2:
            x = np.resize(np.arange(256, dtype=np.uint8), shape)
        elif mode == 3:
            x = rng.integers(0, 256, (w, 2 * h), dtype=np.uint8)[:, ::-2].T
        else:
            x = rng.integers(0, 256, shape, dtype=np.uint8)
        if i >= 112 and i % 4 == 1:
            x = x.astype(np.float32) / 255.0
        a = (0.02, 0.28, 0.52, 0.78, 1.0)[i % 5]
        b = ((23 * i) % 91) / 90.0
        yield x, a, b, {"on_error": "fallback"}
    x = rng.random((9, 12))
    xf = x.copy()
    xf[3, 2], xf[4, 3] = np.nan, np.inf
    for img, allow in ((xf, False), (xf, True), (np.ma.array(x, mask=x < .2), True),
                       (np.ma.array(x, mask=False), False), (x.ravel(), False),
                       (x[:0], False), ((x * 255).astype(np.uint8), False)):
        yield img, .8, .37, {"on_error": "raise", "allow_nonfinite": allow}


def region_cases():
    rng = np.random.default_rng(9328)
    for i in range(224):
        h, w = (139 + i % 23, 134 + i % 31) if i < 112 else (1 + i % 53, 1 + i % 41)
        x = np.zeros((h, w), dtype=np.float64)
        mode = i % 8
        if mode < 4:
            for _ in range(1 + i % 12):
                r = rng.integers(0, max(1, h // (1 if mode else 3)))
                c = rng.integers(0, max(1, w // (1 if mode else 3)))
                rh, cw = rng.integers(1, 17, size=2)
                x[r:r + rh, c:c + cw] = 1
                if mode in (0, 3):
                    x[r + 1:r + rh - 1, c + 1:c + cw - 1] = 0
            if mode == 3:
                x = x.T[:, ::-1]
        elif mode == 4:
            x = rng.random((h, w)) < (i % 10) / 10
        elif mode == 5:
            x[:] = 1
        elif mode == 6:
            x[:h // 2 + 1, :w // 3 + 2] = .7
            x[:-2:3, ::2] *= .5
        yield x, .5, .5, {"on_error": "raise"}
    x = np.zeros((143, 151))
    x[:44, :42] = 1.0
    x[1:43, 1:41] = 0.0
    x[0, 13] = 0.0
    x[52, 45], x[53, 46] = 1.0, 1.0
    yield x, .5, .5, {"on_error": "raise"}
    yield np.ma.array(x, mask=x > .5), .5, .5, {"on_error": "raise"}
    yield x[:0], .5, .5, {"on_error": "raise"}
    yield x[0], .5, .5, {"on_error": "raise"}
    x[3, 3], x[1, 1] = np.inf, np.nan
    for allow in (True, False):
        yield x, .5, .5, {"on_error": "raise", "allow_nonfinite": allow}
