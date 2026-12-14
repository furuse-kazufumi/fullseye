"""GA6 follow-up regressions (GA6 の受け入れ検分で見つかった回帰)."""

import numpy as np
import pytest
from pathlib import Path
import json

import accel
import accel_bridge
import api
import gpu_route
import ops

TORCH = pytest.mark.skipif(not accel._HAS_TORCH, reason="torch is unavailable")


def test_non_binary_transfer_writes_directly_into_destination(monkeypatch):
    """Ordinary transfers do not allocate a per-image cast temporary.

    通常の GPU 転送は転送先配列の代入だけで float32 化し、二値入口だけ
    host 準備関数を使う。これにより GA5 の非二値経路の速度後退を固定する。
    """
    if not accel._HAS_TORCH:
        pytest.skip("torch is unavailable")

    def unexpected_prepare(*args, **kwargs):
        raise AssertionError("non-binary transfer called prepare_host_input")

    monkeypatch.setattr(accel, "prepare_host_input", unexpected_prepare)
    source = np.arange(16, dtype=np.float64).reshape(4, 4) / 15.0
    got = accel._to_batch([source], "cpu", binary_entry=False)
    assert got.dtype == accel.torch.float32
    np.testing.assert_array_equal(got[0, 0].numpy(), source.astype(np.float32))


def test_pipeline_bridge_failure_preserves_original_exception(monkeypatch):
    """Only the explicit no-CUDA pre-check receives the CUDA explanation.

    bridge の CPU 区間エラーは CUDA 不在の RuntimeError に変換せず、その型と
    文を保持する。
    """
    monkeypatch.delenv("FULLSEYE_DEVICE", raising=False)
    monkeypatch.setattr(api, "cuda_available", lambda: True)
    monkeypatch.setattr(accel_bridge, "_TORCH", False)

    def broken_run(*args, **kwargs):
        raise ValueError("cpu interval boom")

    monkeypatch.setattr(accel_bridge, "run", broken_run)
    image = np.zeros((4, 4), dtype=np.float64)
    with pytest.raises(ValueError, match="cpu interval boom"):
        api.run_pipeline(image, ["gaussian"], device="cuda", on_error="raise")


@TORCH
def test_otsu_is_cpu_only_and_removed_from_auto_ledgers(monkeypatch):
    """Otsu reports its CPU truth / otsu は CPU 正本の経路として説明される。"""
    monkeypatch.setattr(api, "cuda_available", lambda: True)
    gpu_route.clear_cache()
    assert gpu_route.route("otsu", "single") is None
    assert gpu_route.route("otsu", "pipeline").kind == "accel"
    decision = api.explain_device("cuda", stages=["otsu"])
    assert (decision["device"], decision["path"], decision["reason"]) == ("cpu", "cpu", "parity")
    chain = api.explain_device("cuda", stages=["gauss_filter", "otsu", "count_obj"])
    assert chain["device"] == "cuda"
    assert [stage["path"] for stage in chain["stages"]] == ["accel", "accel", "accel"]

    called = []
    monkeypatch.setattr(api, "_try_accel", lambda *args: called.append(True))
    image = np.array([[0.1, 0.5], [0.5000000000000001, 0.9]], dtype=np.float64)
    actual = api.apply(image, "otsu", device="cuda", on_error="raise")
    expected = ops.RT["otsu"](image.copy(), 0.5, 0.5)
    assert np.array_equal(actual, expected)
    assert called == []

    root = Path(__file__).resolve().parents[1]
    allow = json.loads((root / "fullseye/data/gpu_auto_allow.json").read_text(encoding="utf-8"))
    rules = json.loads((root / "fullseye/data/DEVICE_RULES.json").read_text(encoding="utf-8"))
    assert all("otsu" not in allow.get(section, {}) for section in ("ops", "resident_ops", "pipeline_ops"))
    assert "otsu" not in rules["ops"]
    assert "otsu" not in rules["shadow"]["ops"]


@TORCH
def test_explicit_cuda_nary_route_is_not_misclassified_as_parity(monkeypatch):
    """An unlisted n-ary GPU route still reaches its backend / 未上場の n-ary GPU 経路も橋へ届く。"""
    monkeypatch.setattr(api, "cuda_available", lambda: True)
    monkeypatch.setattr(api, "_GPU_OPEN", set())
    original = accel.run_nary
    calls = []

    def spy(name, inputs, a, b, device):
        calls.append((name, device))
        return original(name, inputs, a, b, "cpu")

    monkeypatch.setattr(accel, "run_nary", spy)
    image = np.arange(25, dtype=np.float64).reshape(5, 5) / 24.0
    kernel = np.ones((3, 3), dtype=np.float64) / 9.0
    actual = api.apply([image, kernel], "convol_image", device="cuda", on_error="raise")
    assert actual.shape == image.shape
    assert calls == [("convol_image", "cuda")]
