"""GA1 regressions: reflected volume borders and single-apply GPU dispatch."""

import numpy as np
import pytest

import accel
import accel_match
import accel_vol
import api
import device_policy
import ops


try:
    import torch
    HAS_TORCH = True
except ImportError:
    torch = None
    HAS_TORCH = False


@pytest.mark.parametrize("shape", [
    (1, 1, 1), (1, 2, 3), (2, 1, 3), (2, 3, 1),
    (2, 3, 4), (3, 3, 3), (4, 5, 6), (32, 32, 32),
])
@pytest.mark.skipif(not HAS_TORCH, reason="torch is unavailable")
def test_volume_median_matches_scipy_reflect_for_all_axis_sizes(shape):
    """The volume median includes singleton, even, odd, and 32-cube borders."""
    rng = np.random.default_rng(sum(shape))
    volume = rng.random(shape)
    expected = np.asarray(ops.RT["vol_median"](volume.copy(), 0.5, 0.4))
    actual = np.asarray(accel_vol.run_batch_vol(
        "vol_median_g", [volume], 0.5, 0.4, device="cpu"
    )[0])
    assert actual.shape == shape
    assert float(np.max(np.abs(actual - expected))) <= 2 * np.finfo(np.float32).eps


@pytest.mark.skipif(not HAS_TORCH, reason="torch is unavailable")
def test_volume_median_pipeline_matches_single_batch():
    rng = np.random.default_rng(1205)
    volumes = [rng.random((1, 3, 4)), rng.random((1, 3, 4))]
    steps = [("vol_median_g", 0.5, 0.4)]
    got = accel_vol.run_pipeline_vol(steps, volumes, device="cpu")
    expected = accel_vol.run_batch_vol("vol_median_g", volumes, 0.5, 0.4, device="cpu")
    assert got
    assert expected
    for actual, reference in zip(got, expected):
        assert np.array_equal(actual, reference)


@pytest.mark.parametrize("name", [
    "gray_erosion_rect", "gray_dilation_rect", "gray_range_rect",
    "gray_opening_rect", "gray_closing_rect", "gdilate", "gerode",
])
@pytest.mark.skipif(not HAS_TORCH, reason="torch is unavailable")
def test_gray_morphology_matches_cpu_at_small_and_singleton_borders(name):
    rng = np.random.default_rng(1205)
    image = rng.random((1, 3))
    core = accel.ACCEL[name][1]
    actual = np.asarray(accel.run_batch(name, [image], 0.5, 0.4, "cpu")[0])
    expected = np.asarray(ops.RT[core](image.copy(), 0.5, 0.4))
    assert np.max(np.abs(actual - expected)) <= 2 * np.finfo(np.float32).eps


def test_single_apply_dispatches_volume_and_ncc_backends(monkeypatch):
    """A selected accel route must call its typed backend, not only record CUDA."""
    monkeypatch.setattr(api, "cuda_available", lambda: True)
    monkeypatch.setattr(api, "_GPU_OPEN", set())
    monkeypatch.setattr(device_policy, "vram_ok", lambda: (True, None, 0))
    calls = []

    def fake_volume(name, values, a, b, device):
        calls.append(("volume", name, device))
        return [np.asarray(values[0]).copy()]

    def fake_match(values, template, device):
        calls.append(("match", template.shape, device))
        return [np.array([1.0, 2.0, 2.0])]

    monkeypatch.setattr(accel_vol, "run_batch_vol", fake_volume)
    monkeypatch.setattr(accel_match, "ncc_locate_batch", fake_match)

    volume = np.arange(8, dtype=np.float64).reshape(2, 2, 2) / 7.0
    assert np.array_equal(api.apply(volume, "vol_median", device="auto", on_error="raise"), volume)
    decision = api.last_device_decision()
    assert decision["device"] == "cuda" and decision["path"] == "accel"

    image = np.zeros((5, 5), dtype=np.float64)
    template = image[1:4, 1:4]
    assert np.array_equal(
        api.apply(image, "ncc_locate", device="auto", on_error="raise", template=template),
        np.array([1.0, 2.0, 2.0]),
    )
    assert calls == [
        ("volume", "vol_median_g", "cuda"),
        ("match", (3, 3), "cuda"),
    ]
    decision = api.last_device_decision()
    assert decision["device"] == "cuda" and decision["path"] == "accel"


def test_failed_single_gpu_backend_records_the_cpu_fallback(monkeypatch):
    monkeypatch.setattr(api, "cuda_available", lambda: True)
    monkeypatch.setattr(api, "_GPU_OPEN", set())
    monkeypatch.setattr(device_policy, "vram_ok", lambda: (True, None, 0))

    def broken_backend(*args, **kwargs):
        raise RuntimeError("synthetic backend failure")

    monkeypatch.setattr(accel_vol, "run_batch_vol", broken_backend)
    volume = np.arange(8, dtype=np.float64).reshape(2, 2, 2) / 7.0
    actual = api.apply(volume, "vol_median", device="auto")
    expected = ops.RT["vol_median"](volume.copy(), 0.5, 0.4)
    assert np.array_equal(actual, expected)
    decision = api.last_device_decision()
    assert decision["resolved"] == "cpu"
    assert decision["device"] == "cpu" and decision["path"] == "cpu"
    assert decision["reason"] == "gpu_failure"


@pytest.mark.skipif(not HAS_TORCH or not torch.cuda.is_available(), reason="CUDA is unavailable")
def test_real_single_apply_volume_and_ncc_backend():
    """Exercise the actual CUDA backends when a GPU is present."""
    volume = np.arange(27, dtype=np.float64).reshape(3, 3, 3) / 26.0
    got = api.apply(volume, "vol_median", device="cuda", on_error="raise")
    ref = ops.RT["vol_median"](volume.copy(), 0.5, 0.4)
    assert np.max(np.abs(got - ref)) <= 2 * np.finfo(np.float32).eps

    image = np.zeros((5, 5), dtype=np.float64)
    image[2, 2] = 1.0
    template = image[1:4, 1:4]
    got = api.apply(image, "ncc_locate", device="cuda", on_error="raise", template=template)
    assert np.array_equal(got, np.array([1.0, 2.0, 2.0]))
