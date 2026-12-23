# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""物理的なスポット RMS の回帰テスト。 / Regression tests for the physical spot RMS."""

import numpy as np
import pytest

import lensopt as LO
import raytrace as RT


@pytest.fixture(params=[None, "cpu"], ids=["scalar", "tensor-cpu"])
def device(request):
    if request.param is not None:
        pytest.importorskip("torch")
    return request.param


def _biconvex(rear_ap=None):
    return RT.lens_system([
        {"R": 60.0, "t": 4.0, "n": 1.5168, "ap": 8.0},
        {"R": -60.0, "t": None, "n": 1.0, "ap": rear_ap},
    ], stop=0, field=5.0)


def _ray_offsets(system, fields, wavelengths):
    result = []
    for field in fields:
        bundles = [RT.ray_bundle(system, field=field, wavelength_um=wl, rings=4, pupil_fill=0.98)
                   for wl in wavelengths]
        result.append((np.concatenate([b["image_xy"] - b["chief_xy"] for b in bundles]),
                       np.concatenate([b["valid"] for b in bundles])))
    return result


def _rms(offsets):
    valid = np.concatenate([d[v] for d, v in offsets])
    return np.sqrt(np.sum(np.square(valid)) / len(valid))


@pytest.mark.parametrize("weights", [None, [4, 4, 4], [1, 0, 0]])
def test_spot_rms_does_not_depend_on_field_weights(device, weights):
    system = _biconvex()
    m = LO.merit_function(system, field_weights=weights, device=device)
    offsets = _ray_offsets(system, m["fields"], m["wavelengths"])
    assert m["rays_lost"] == 0
    assert m["rms_spot"] == pytest.approx(_rms(offsets), abs=1e-10)
    assert m["rms_spot"] == pytest.approx(0.196270, abs=1e-6)
    assert list(m["rms_by_field"].values()) == pytest.approx([_rms([o]) for o in offsets], abs=1e-10)
    fw = [1, 1, 1] if weights is None else weights
    assert m["merit"] == pytest.approx(sum(w * np.sum(np.square(d)) for w, (d, _) in zip(fw, offsets)), abs=1e-9)


def test_spot_rms_excludes_lost_rays_but_merit_charges_for_them(device):
    system = _biconvex(4.0)
    weights = [1.0, 0.0, 4.0]
    m = LO.merit_function(system, field_weights=weights, device=device)
    offsets = _ray_offsets(system, m["fields"], m["wavelengths"])
    lost = [int((~v).sum()) for _, v in offsets]
    assert m["rays_lost"] == sum(lost) > 0
    assert m["rms_spot"] == pytest.approx(_rms(offsets), abs=1e-10)
    expected_merit = sum(w * (np.sum(np.square(d[v])) + 2 * n) for w, (d, v), n in zip(weights, offsets, lost))
    assert m["merit"] == pytest.approx(expected_merit, abs=1e-9)


def test_optimizer_reports_unweighted_spot_rms(device):
    system = _biconvex()
    result = LO.optimize_lens(system, field_weights=[4, 4, 4], iterations=2, device=device)
    fields = [0.0, 3.5, 5.0]
    assert result["rms_initial"] == pytest.approx(_rms(_ray_offsets(system, fields, [RT.WL_D])), abs=1e-10)
    assert result["rms_final"] == pytest.approx(
        _rms(_ray_offsets(result["system"], fields, [RT.WL_D])), abs=1e-10)
