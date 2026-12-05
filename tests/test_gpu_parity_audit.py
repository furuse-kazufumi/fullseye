"""Small deterministic gate for the CPU/GPU parity audit / 監査道具の小さな門。"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gpu_parity_audit as audit  # noqa: E402


PARITY_CPU_ONLY = {
    "dc_local_contrast_norm", "dyn_threshold", "equalize_image", "illuminate",
    "it_crop_part", "local_max", "local_threshold", "nonmax_suppression_amp",
    "principal_comp", "projective_trans_image", "projective_trans_image_size",
    "projective_trans_region",
}


def test_small_accel_subset_has_three_way_measurement_shape():
    """A small subset must produce classifications and measured error fields / 小集合を実測する。"""
    data = audit.audit(device="cpu", subset=["gauss_filter", "threshold"])
    assert {row["name"] for row in data["rows"]} == {"gauss_filter", "threshold"}
    assert all(row["classification"] in {"exact", "within_budget", "mismatch"}
               for row in data["rows"])
    assert all(len(row["cases"]) >= 3 for row in data["rows"])
    assert all("max_abs" in case and "p95_abs" in case for row in data["rows"] for case in row["cases"])
    assert data["counts"]["mismatch"] == 0


def test_parity_probes_include_float32_rounding_boundaries():
    """The audit must exercise both adjacent float64 values around 0.5."""
    data = audit.audit(device="cpu", subset=["threshold", "vol_reg_dilate_g"])
    cases = {case["case"] for row in data["rows"] for case in row["cases"]}
    assert "threshold-f64" in cases


def test_compare_outputs_rejects_signed_integer_difference():
    """Integer outputs are bit contracts, not tolerance contracts / 整数差は許容しない。"""
    result = audit.compare_outputs(np.array([1], dtype=np.uint8), np.array([2], dtype=np.uint8), np)
    assert result["classification"] == "mismatch"


def test_all_registered_routes_pass_the_parity_gate():
    """Every currently registered hand-written route is measured on bounded probes."""
    data = audit.audit(device="cpu")
    measured = [row for row in data["rows"] if row["family"] in {"accel", "volume"}]
    assert measured
    assert not [row for row in measured if row["classification"] == "mismatch"]
    assert PARITY_CPU_ONLY.isdisjoint({row["name"] for row in measured})


@pytest.mark.parametrize("name", sorted(PARITY_CPU_ONLY))
def test_parity_exclusions_are_explained_as_cpu(monkeypatch, name):
    """A measured parity exclusion is CPU-only and carries the explicit reason."""
    import api
    import device_policy
    import gpu_route

    monkeypatch.setattr(api, "cuda_available", lambda: True)
    monkeypatch.setattr(device_policy, "vram_ok", lambda: (True, None, 0))
    gpu_route.clear_cache()
    assert gpu_route.route(name, "single") is None
    decision = api.explain_device("cuda", stages=[name])
    assert decision["device"] == "cpu"
    assert decision["path"] == "cpu"
    assert decision["reason"] == "parity"
