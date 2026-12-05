"""Small deterministic gate for the CPU/GPU parity audit / 監査道具の小さな門。"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gpu_parity_audit as audit  # noqa: E402
import accel  # noqa: E402
import accel_vol  # noqa: E402


TORCH = pytest.mark.skipif(not accel._HAS_TORCH, reason="torch is unavailable")


PARITY_CPU_ONLY = {
    "dc_local_contrast_norm", "dyn_threshold", "equalize_image", "illuminate",
    "it_crop_part", "local_max", "local_threshold", "nonmax_suppression_amp",
    "principal_comp", "projective_trans_image", "projective_trans_image_size",
    "projective_trans_region",
}

REGISTERED_CPU_ONLY = {
    "equ_histo_image", "otsu",
}


@TORCH
def test_small_accel_subset_has_three_way_measurement_shape():
    """A small subset must produce classifications and measured error fields / 小集合を実測する。"""
    data = audit.audit(device="cpu", subset=["gauss_filter", "threshold"])
    assert {row["name"] for row in data["rows"]} == {"gauss_filter", "threshold"}
    assert all(row["classification"] in {"exact", "within_budget", "mismatch"}
               for row in data["rows"])
    assert all(len(row["cases"]) >= 3 for row in data["rows"])
    assert all("max_abs" in case and "p95_abs" in case for row in data["rows"] for case in row["cases"])
    assert data["counts"]["mismatch"] == 0


@TORCH
def test_parity_probes_include_float32_rounding_boundaries():
    """The audit must exercise all four float64 boundary values / 4 境界値を全て監査する。"""
    data = audit.audit(device="cpu", subset=["threshold", "vol_reg_dilate_g"])
    boundary = {np.nextafter(0.5, 0.0), np.nextafter(0.5, 1.0), 1.1 - 0.6, 0.5}
    for row in data["rows"]:
        cases = audit._image_cases(np) if row["family"] == "accel" else audit._volume_cases(np)
        probes = [case[1] for case in cases if case[0].startswith("threshold-")]
        assert "threshold-f64" in {case[0] for case in cases}
        assert boundary <= {float(value) for probe in probes for value in np.asarray(probe).reshape(-1)}


def test_cpu_only_registered_routes_are_explained(monkeypatch):
    """Boundary-demoted registrations report CPU / 境界で降格した登録は CPU と説明する。"""
    import api
    import device_policy
    import gpu_route

    monkeypatch.setattr(api, "cuda_available", lambda: True)
    monkeypatch.setattr(device_policy, "vram_ok", lambda: (True, None, 0))
    gpu_route.clear_cache()
    for name in sorted(REGISTERED_CPU_ONLY):
        decision = api.explain_device("cuda", stages=[name])
        assert decision["device"] == "cpu", name
        assert decision["path"] == "cpu", name
        assert decision["reason"] == "parity", name


def test_compare_outputs_rejects_signed_integer_difference():
    """Integer outputs are bit contracts, not tolerance contracts / 整数差は許容しない。"""
    result = audit.compare_outputs(np.array([1], dtype=np.uint8), np.array([2], dtype=np.uint8), np)
    assert result["classification"] == "mismatch"


@TORCH
@pytest.mark.parametrize("name", ["lbl_fill_up_shape", "lbl_select_shape",
                                   "lbl_moments_region_central_invar"])
def test_boundary_audit_rejects_missing_region_entry_registration(monkeypatch, name):
    """The audit must fail when a region route loses host-side binarization."""
    core = accel.ACCEL[name][1]
    monkeypatch.setattr(accel, "_BINARY_ENTRY_CORES",
                        frozenset(set(accel._BINARY_ENTRY_CORES) - {core}))
    data = audit.audit(device="cpu", subset=[name])
    row = next(row for row in data["rows"] if row["name"] == name)
    assert row["classification"] == "mismatch"


@TORCH
def test_all_registered_routes_pass_the_parity_gate():
    """Every currently registered hand-written route is measured on bounded probes."""
    data = audit.audit(device="cpu")
    measured = [row for row in data["rows"] if row["family"] in {"accel", "volume"}]
    assert measured
    assert {row["name"] for row in measured} == (set(accel.ACCEL) | set(accel_vol.VOL_ACCEL))
    assert all("threshold-f64" in {case["case"] for case in row["cases"]} for row in measured)
    assert all({"threshold-uniform-0", "threshold-uniform-1", "threshold-uniform-2", "threshold-uniform-3"}
               <= {case["case"] for case in row["cases"]} for row in measured)
    assert not [row for row in measured if row["classification"] == "mismatch"]
    assert PARITY_CPU_ONLY.isdisjoint({row["name"] for row in measured})


@pytest.mark.parametrize("name", sorted(PARITY_CPU_ONLY | REGISTERED_CPU_ONLY))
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
