"""GA5 boundary regression tests (境界値の回帰試験)."""

import numpy as np
import pytest

import accel
import accel_vol
import api
import accel_bridge
import device_policy
import ops
from accel import prepare_host_input


TORCH = pytest.mark.skipif(not accel._HAS_TORCH, reason="torch is unavailable")

BOUNDARY_VALUES = (np.nextafter(0.5, 1.0), np.nextafter(0.5, 0.0), 1.1 - 0.6, 0.5)


def _binary_2d_names():
    probes = []
    for value in BOUNDARY_VALUES:
        probes.append(_discovery_image(value))
    names = []
    for name, row in accel.ACCEL.items():
        core = row[1]
        try:
            if all(np.array_equal(np.asarray(ops.RT[core](image.copy(), 0.5, 0.5)),
                                  np.asarray(ops.RT[core]((image > 0.5).astype(np.float64), 0.5, 0.5)),
                                  equal_nan=True)
                   for image in probes):
                names.append(name)
        except (KeyError, TypeError, ValueError):
            continue
    # Otsu is deliberately CPU-first and therefore does not satisfy the
    # binary-predicate probe, but it remains in this boundary contract.
    # (otsu は値そのものを使うため探針には一致しないが、境界契約の対象として残す。)
    return sorted(set(names) | {name for name, row in accel.ACCEL.items() if row[1] == "otsu"})


def _binary_3d_names():
    return sorted(name for name, row in accel_vol.VOL_ACCEL.items()
                  if row[1] in accel_vol._BINARY_ENTRY_CORES)


def _boundary_image(value):
    # A uniform boundary input exercises reductions and morphology as well as
    # one-pixel predicates. (一様な境界値で収縮・面積 reducer も実際に判定させる。)
    return np.full((9, 9), value, dtype=np.float64)


def _discovery_image(value):
    """Use one boundary pixel only to identify predicate registrations."""
    image = np.full((9, 9), 0.4, dtype=np.float64)
    image[4, 4] = value
    return image


def _boundary_volume(value):
    return np.full((5, 5, 5), value, dtype=np.float64)


def _connected_boundary_image():
    """Return a connected 2-D feature carrying all four float64 boundaries."""
    values = BOUNDARY_VALUES
    image = np.full((31, 31), 0.4, dtype=np.float64)
    image[[0, -1], :] = 0.6
    image[:, [0, -1]] = 0.6
    image[1:15, 10] = 0.6
    image[15, 10:14] = values
    return image


@TORCH
def test_binary_registration_sweep_is_complete_and_bit_exact():
    """Every binary-entry registration agrees at float64 boundaries.

    登録簿を直接走査し、新しい登録がこの回帰試験から漏れないようにする。
    """
    names = _binary_2d_names()
    assert len(names) >= 40
    assert set(accel.REDUCERS) <= set(names)
    registered = {name for name, row in accel.ACCEL.items()
                  if row[1] in accel._BINARY_ENTRY_CORES}
    assert registered <= set(names)
    for name in names:
        core = accel.ACCEL[name][1]
        for value in BOUNDARY_VALUES:
            image = _boundary_image(value)
            expected = np.asarray(ops.RT[core](image.copy(), 0.5, 0.5))
            actual = np.asarray(accel.run_batch(name, [image], 0.5, 0.5, "cpu")[0])
            assert np.array_equal(actual, expected), name
        image32 = _boundary_image(np.float32(np.nextafter(0.5, 1.0)))
        expected = np.asarray(ops.RT[core](image32.copy(), 0.5, 0.5))
        actual = np.asarray(accel.run_batch(name, [image32], 0.5, 0.5, "cpu")[0])
        assert np.array_equal(actual, expected), name


@TORCH
def test_binary_volume_registration_sweep_is_bit_exact():
    """All five 3-D binary registrations preserve the host predicate (3-Dも同じ)."""
    names = _binary_3d_names()
    assert len(names) == 5
    for name in names:
        core = accel_vol.VOL_ACCEL[name][1]
        for value in BOUNDARY_VALUES:
            volume = _boundary_volume(value)
            expected = np.asarray(ops.RT[core](volume.copy(), 0.2, 0.5))
            actual = np.asarray(accel_vol.run_batch_vol(name, [volume], 0.2, 0.5, "cpu")[0])
            assert np.array_equal(actual, expected), (name, value)


def test_nonfinite_input_is_not_host_binarized():
    """NaN/inf remain available to existing backend handling (非有限値を潰さない)."""
    value = np.array([[np.nan, np.inf, -np.inf]], dtype=np.float64)
    prepared = prepare_host_input(value, binary_entry=True)
    assert np.isnan(prepared[0, 0])
    assert np.isposinf(prepared[0, 1])
    assert np.isneginf(prepared[0, 2])


@TORCH
def test_binary_entry_sweep_has_a_negative_control(monkeypatch):
    """Removing one registration makes the boundary fail / 登録を 1 件外すと境界で落ちる。"""
    name = "lbl_count_obj"
    image = _boundary_image(np.nextafter(0.5, 1.0))
    core = accel.ACCEL[name][1]
    expected = np.asarray(ops.RT[core](image.copy(), 0.5, 0.5))
    monkeypatch.setattr(accel, "_BINARY_ENTRY_CORES",
                        frozenset(set(accel._BINARY_ENTRY_CORES) - {core}))
    actual = np.asarray(accel.run_batch(name, [image], 0.5, 0.5, "cpu")[0])
    assert not np.array_equal(actual, expected)


@TORCH
@pytest.mark.parametrize("name", ["lbl_fill_up_shape", "lbl_select_shape",
                                   "lbl_moments_region_central_invar"])
def test_connected_boundary_rejects_missing_region_entry_registration(monkeypatch, name):
    """The connected boundary fixture catches removal of each region gate."""
    image = _connected_boundary_image()
    core = accel.ACCEL[name][1]
    expected = np.asarray(ops.RT[core](image.copy(), 0.5, 0.5))
    monkeypatch.setattr(accel, "_BINARY_ENTRY_CORES",
                        frozenset(set(accel._BINARY_ENTRY_CORES) - {core}))
    actual = np.asarray(accel.run_batch(name, [image], 0.5, 0.5, "cpu")[0])
    assert not np.array_equal(actual, expected), name


@TORCH
def test_binary_volume_entry_sweep_has_a_negative_control(monkeypatch):
    """Removing one volume registration makes the uniform boundary fail / 3-D 登録を外すと落ちる。"""
    name = "vol_erosion_ball_g"
    volume = _boundary_volume(np.nextafter(0.5, 1.0))
    core = accel_vol.VOL_ACCEL[name][1]
    expected = np.asarray(ops.RT[core](volume.copy(), 0.2, 0.5))
    monkeypatch.setattr(accel_vol, "_BINARY_ENTRY_CORES",
                        frozenset(set(accel_vol._BINARY_ENTRY_CORES) - {core}))
    actual = np.asarray(accel_vol.run_batch_vol(name, [volume], 0.2, 0.5, "cpu")[0])
    assert not np.array_equal(actual, expected)


@TORCH
def test_entry_preparation_covers_single_and_resident_pipeline(monkeypatch):
    """The shared helper is used at initial and CPU-detour transfers.

    初回転送と CPU 段後の常駐転送の両方で同じ準備関数を使う。
    """
    seen = []
    original = accel._to_batch

    def spy(value, device, *, binary_entry=False, **rest):
        seen.append(binary_entry)
        return original(value, device, binary_entry=binary_entry, **rest)

    monkeypatch.setattr(accel, "_to_batch", spy)
    image = _boundary_image(np.nextafter(0.5, 1.0))
    accel.run_batch("reg_dilate", [image], 0.2, 0.5, "cpu")
    assert seen == [True]
    seen.clear()
    accel.run_pipeline([("threshold", 0.5, 0.4), ("reg_dilate", 0.2, 0.5)],
                       [image], device="cpu")
    assert seen == [True]
    seen.clear()
    accel.run_pipeline([("gauss_filter", 0.2, 0.9), ("reg_dilate", 0.2, 0.5)],
                       [image], device="cpu")
    assert seen == [False, True]

    volume_seen = []
    original_vol = accel_vol._to_vol_batch

    def spy_vol(value, device, *, binary_entry=False):
        volume_seen.append(binary_entry)
        return original_vol(value, device, binary_entry=binary_entry)

    monkeypatch.setattr(accel_vol, "_to_vol_batch", spy_vol)
    volume = np.full((5, 5, 5), np.nextafter(0.5, 1.0), dtype=np.float64)
    accel_vol.run_pipeline_vol([("vol_reg_dilate_g", 0.2, 0.5)],
                               [volume], device="cpu")
    assert volume_seen == [True]


@TORCH
def test_public_api_and_auto_chain_preserve_float64_boundary(monkeypatch):
    """Public apply/pipeline paths retain the same boundary / 公開 API も同じ正本を返す。"""
    image = _boundary_image(np.nextafter(0.5, 1.0))
    monkeypatch.setattr(api, "cuda_available", lambda: True)
    monkeypatch.setattr(api, "_GPU_OPEN", set())
    monkeypatch.setattr(device_policy, "vram_ok", lambda: (True, None, 0))

    def fake_single(op, value, a, b, device):
        accel_name = next(name for name, row in accel.ACCEL.items() if row[1] == op.name)
        return accel.run_batch(accel_name, [value], a, b, "cpu")[0]

    monkeypatch.setattr(api, "_try_accel", fake_single)
    expected_single = np.asarray(ops.RT["reg_dilate"](image.copy(), 0.2, 0.5))
    actual_single = api.apply(image, "reg_dilate", 0.2, 0.5, device="cuda", on_error="raise")
    assert np.array_equal(actual_single, expected_single)

    steps = [("reg_dilate", 0.2, 0.5), ("reg_erode", 0.2, 0.5)]
    expected_chain = ops.run_stages([ops.stage(*step) for step in steps], image.copy())

    def fake_bridge(norm, values, device, shadow=None):
        return accel.run_pipeline(norm, values, device="cpu")

    monkeypatch.setattr(accel_bridge, "run", fake_bridge)
    actual_chain = api.run_pipeline(image, steps, device="cuda", on_error="raise")
    assert np.array_equal(actual_chain, expected_chain)

    # A small input is enough because this test forces the measured auto branch;
    # no production-sized allocation is needed. (小さな入力で auto 分岐だけを差し替え、大画像は確保しない。)
    monkeypatch.setattr(device_policy, "route", lambda *args, **kwargs: "cuda")
    actual_auto = api.run_pipeline(image, steps, device="auto", on_error="raise")
    assert np.array_equal(actual_auto, expected_chain)


@TORCH
def test_pipeline_cuda_failure_is_explained_and_recorded(monkeypatch):
    """Strict and default pipeline errors match apply's CUDA contract."""
    image = np.arange(16, dtype=np.float64).reshape(4, 4) / 15.0
    monkeypatch.delenv("FULLSEYE_DEVICE", raising=False)
    monkeypatch.setattr(api, "cuda_available", lambda: False)

    api.clear_fallbacks()
    with pytest.raises(RuntimeError, match=r"device='cuda' requested but CUDA is not available here") as exc:
        api.run_pipeline(image, ["gaussian"], device="cuda", on_error="raise")
    assert isinstance(exc.value.__cause__, RuntimeError)
    assert "torch.cuda.is_available() is False" in str(exc.value)

    api.clear_fallbacks()
    out = api.run_pipeline(image, ["gaussian"], device="cuda")
    assert out.shape == image.shape
    records = [r for r in api.fallbacks()
               if r.get("name") == "run_pipeline[gpu]" and r.get("source") == "gpu"]
    assert records and "device='cuda' requested but CUDA is not available here" in records[-1]["error"]


@TORCH
def test_pipeline_cuda_failure_uses_environment_request(monkeypatch):
    """FULLSEYE_DEVICE=cuda reaches the same explained pipeline path."""
    image = np.zeros((4, 4), dtype=np.float64)
    monkeypatch.setenv("FULLSEYE_DEVICE", "cuda")
    monkeypatch.setattr(api, "cuda_available", lambda: False)
    with pytest.raises(RuntimeError, match=r"device='cuda' requested but CUDA is not available here"):
        api.run_pipeline(image, ["gaussian"], on_error="raise")
