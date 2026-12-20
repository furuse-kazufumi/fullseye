# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""GPU-PRE-1 (2026-12-20): the CuPy shadow must not hand back the input as a result.

From 1.2.10 on, ops that read ``ndimage`` through ``lazy_scipy`` received the real CPU
``scipy.ndimage`` inside the shadow; the call failed on a CuPy array, the shadow's own
``backend_safe.guard`` swallowed the error and returned the INPUT image, and the real
ledger / ``on_error="raise"`` never heard of it (185 allow-listed ops on ``device="cuda"``).

Two contracts are checked here, on a machine with a CUDA device and CuPy only:

* the lazy scipy proxies resolve to the GPU namespace inside the shadow, so those ops
  match the CPU again;
* any failure inside the shadow reaches the caller as an exception: ``api.apply`` records
  it (``source="gpu"``) and returns the CPU result, ``on_error="raise"`` raises, and
  ``gpu_shadow.run_allowed`` raises instead of returning a substituted value.

The CPU default (``device="cpu"``) is untouched; that is what 1.3.0 users call.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import gpu_shadow as G  # noqa: E402

pytestmark = pytest.mark.skipif(not G.available(), reason="needs CuPy and a CUDA device")

#: ops that read ``ndimage`` through ``lazy_scipy`` and returned the input on 1.3.0
LAZY_SCIPY_OPS = ("frei_amp", "gabor", "dots_image", "gray_opening_shape")


def _structured(n=256):
    y, x = np.mgrid[0:n, 0:n] / float(n)
    rng = np.random.default_rng(3)
    return np.clip(0.5 + 0.3 * np.sin(12 * x) * np.cos(9 * y) + 0.05 * rng.standard_normal((n, n)), 0, 1)


def _shadow_route_or_skip(name):
    import gpu_route
    if name not in G.allowed_ops():
        pytest.skip("%s is not on the GPU allow-list" % name)
    r = gpu_route.route(name, "single")
    if r is None or r.kind != "shadow":
        pytest.skip("%s does not run through the shadow on a single call" % name)


@pytest.fixture
def fresh_breaker(monkeypatch):
    """``api._GPU_OPEN`` remembers ops whose GPU path failed; start each test closed."""
    import api
    monkeypatch.setattr(api, "_GPU_OPEN", set())
    yield api


def test_lazy_scipy_resolves_to_the_gpu_inside_the_shadow():
    sh = G.get_shadow()
    lazy = sh.load("lazy_scipy")
    x = G.to_gpu(_structured(64))
    out = lazy.ndimage.gaussian_filter(x, 1.0)
    assert G._is_gpu(out), "the shadow's lazy ndimage still resolves to the CPU scipy"


@pytest.mark.parametrize("name", LAZY_SCIPY_OPS)
def test_lazy_scipy_ops_match_the_cpu_on_cuda(name, fresh_breaker):
    api = fresh_breaker
    _shadow_route_or_skip(name)
    import backend_safe as bs
    img = _structured()
    bs.clear_fallbacks()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = np.asarray(api.apply(img.copy(), name, 0.5, 0.4, device="cuda"), float)
        c = np.asarray(api.apply(img.copy(), name, 0.5, 0.4, device="cpu"), float)
    assert not np.array_equal(c, img), "probe image does not change on the CPU; pick another"
    assert not np.array_equal(g, img), "%s on cuda returned its input unchanged" % name
    np.testing.assert_allclose(g, c, atol=1e-9, rtol=0)
    assert [e for e in bs.fallbacks() if e.get("source") == "gpu"] == []


def _make_failing_shadow_op(monkeypatch, name):
    """Replace the shadow callable of *name* by a guarded op that always fails inside the
    shadow, the way the lazy-scipy ops failed on 1.3.0 (guard + on_fail = return the input)."""
    sh = G.get_shadow()
    sbs = sh.load("backend_safe")
    sops = sh.load("ops")

    def boom(v, a, b):
        raise TypeError("injected failure inside the shadow")

    monkeypatch.setitem(sops.RT, name, sbs.guard(boom, name=name, on_fail=lambda v: v))


def test_a_shadow_failure_is_recorded_and_the_cpu_result_is_returned(monkeypatch, fresh_breaker):
    api = fresh_breaker
    name = "frei_amp"
    _shadow_route_or_skip(name)
    _make_failing_shadow_op(monkeypatch, name)
    import backend_safe as bs
    img = _structured()
    bs.clear_fallbacks()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        g = np.asarray(api.apply(img.copy(), name, 0.5, 0.4, device="cuda"), float)
    c = np.asarray(api.apply(img.copy(), name, 0.5, 0.4, device="cpu"), float)
    assert not np.array_equal(g, img)
    np.testing.assert_array_equal(g, c)
    gpu_events = [e for e in bs.fallbacks() if e.get("source") == "gpu"]
    assert gpu_events and "injected failure" in str(gpu_events[-1].get("error"))


def test_a_shadow_failure_raises_under_on_error_raise(monkeypatch, fresh_breaker):
    api = fresh_breaker
    name = "frei_amp"
    _shadow_route_or_skip(name)
    _make_failing_shadow_op(monkeypatch, name)
    with pytest.raises(TypeError, match="injected failure"):
        api.apply(_structured(), name, 0.5, 0.4, device="cuda", on_error="raise")


def test_run_allowed_raises_instead_of_returning_the_input(monkeypatch):
    name = "frei_amp"
    if name not in G.allowed_ops():
        pytest.skip("frei_amp is not on the GPU allow-list")
    _make_failing_shadow_op(monkeypatch, name)
    with pytest.raises(TypeError, match="injected failure"):
        G.run_allowed(name, _structured(), 0.5, 0.4)


def test_the_cpu_default_is_unchanged():
    """1.3.0 usage: the default device is the CPU and gives the same numbers as before."""
    import api
    img = _structured(64)
    for name in LAZY_SCIPY_OPS:
        a = np.asarray(api.apply(img.copy(), name, 0.5, 0.4), float)
        b = np.asarray(api.apply(img.copy(), name, 0.5, 0.4, device="cpu"), float)
        np.testing.assert_array_equal(a, b)
