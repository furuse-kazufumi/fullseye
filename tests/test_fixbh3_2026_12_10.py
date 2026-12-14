"""Regression gates for the 15 FIXBH3 findings confirmed on 2026-12-10."""
from __future__ import annotations

import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

import baseline
import barcode1d
import chromconf
import codegen
import color_pca
import evolve
import evolve_params
import fscript
import gfx2d
import graphengine
import ops
import pipeline_evolve
import problems
import quatimage
import robust
import symgrade
import symrender
from fslib import FImage, FsTypeError, FsValueError, threshold


def _load_generated(path: Path):
    spec = importlib.util.spec_from_file_location("fixbh3_generated", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_25_cfa_to_rgb_is_rgb_for_every_documented_bayer_phase():
    pytest.importorskip("cv2")
    import fullseye as fs

    cases = (
        ("BGGR", ((0.1, 0.5), (0.5, 1.0))),
        ("GBRG", ((0.5, 0.1), (1.0, 0.5))),
        ("RGGB", ((1.0, 0.5), (0.5, 0.1))),
        ("GRBG", ((0.5, 1.0), (0.1, 0.5))),
    )
    for index, (pattern, block) in enumerate(cases):
        raw = np.tile(np.asarray(block, dtype=np.float64), (4, 4))
        got = fs.apply(raw, "cfa_to_rgb", a=(index + 0.1) / 4, b=0, on_error="raise")
        want = gfx2d.raw_demosaic_bilinear(raw, pattern)
        np.testing.assert_allclose(got[2:-2, 2:-2], want[2:-2, 2:-2], atol=0.002)
        assert got.shape == (8, 8, 3)  # the established 1.2.9 valid call remains usable


def _decreasing_probe():
    surfaces = [
        {"R": 51.7, "t": 3.0, "n": chromconf.GLASS_CROWN, "ap": 1.0},
        {"R": -51.7, "t": 2.0, "n": 1.0},
        {"R": -123.1, "t": 3.0, "n": chromconf.GLASS_DENSE_FLINT, "ap": 1.0},
        {"R": 123.1, "t": None, "n": 1.0},
    ]
    return chromconf.chromatic_confocal_probe(
        surfaces=surfaces, stop=0, wl_min_nm=450, wl_max_nm=700, n_points=4
    )


def test_26_decreasing_chromatic_calibration_is_supported_end_to_end():
    probe = _decreasing_probe()
    cal = np.asarray(probe["calibration_um"])
    assert np.all(np.diff(cal) < 0) and probe["range_um"] > 0
    surface = float((cal.min() + cal.max()) / 2)
    spectrum = chromconf.chromatic_confocal_spectrum(probe, surface_um=surface, wl_step_nm=10)
    assert spectrum.shape[1] == 2 and np.isfinite(spectrum).all()
    readout = chromconf.chromatic_confocal_readout(
        [500.0, 650.0], probe, layer_material=chromconf.GLASS_CROWN
    )
    limits = chromconf.chromatic_confocal_limits(probe)
    assert readout["apparent_thickness_um"] > 0 and readout["thickness_um"] > 0
    assert limits["range_um"] > 0 and limits["range_over_fwhm"] > 0
    ascending = chromconf.chromatic_confocal_probe(n_points=4)
    assert chromconf.chromatic_confocal_limits(ascending)["range_um"] > 0


def test_27_quaternion_norms_do_not_overflow_finite_representable_results():
    q = np.array([[[0.0, 1e308, 1e308, 0.0]]])
    mono = np.array([[[1e308, 1e308, 0.0, 0.0]]])
    want = math.hypot(1e308, 1e308)
    assert quatimage.quat_norm(q)[0, 0] == pytest.approx(want)
    np.testing.assert_allclose(
        quatimage.quat_normalize_image(q)[0, 0, 1:3], 1 / math.sqrt(2), rtol=1e-15
    )
    assert quatimage.monogenic_amplitude(mono)[0, 0] == pytest.approx(want)
    assert quatimage.monogenic_phase(mono)[0, 0] == pytest.approx(math.pi / 4)
    amplitude, phase, _orientation = quatimage.monogenic_metrics(mono)
    assert amplitude[0, 0] == pytest.approx(want) and phase[0, 0] == pytest.approx(math.pi / 4)
    assert quatimage.quat_norm(np.ones((2, 3, 4))).shape == (2, 3)


@pytest.mark.parametrize("mode", ["gaussian", "parabolic", "centroid", "peak"])
def test_28_peak_gate_runs_after_reference_correction(mode):
    wavelength = np.arange(500.0, 507.0)
    raw = np.asarray([1.0, 2.0, 3.0, 4.0, 3.0, 2.0, 1.0])
    spectrum = np.column_stack([wavelength, raw])
    with pytest.raises(ValueError, match="flat top"):
        chromconf.chromatic_confocal_peaks(
            spectrum, reference=spectrum, max_peaks=1, mode=mode,
            min_prominence=0.1, subtract_background=False,
        )
    assert len(chromconf.chromatic_confocal_peaks(spectrum, max_peaks=1, mode=mode)) == 1


@pytest.mark.parametrize("kind", ["rgb_to_hsv", "rgb_to_yuv", "rgb_to_gray", "rgb_to_xyz", "rgb_to_lab"])
def test_29_color_lut_requires_an_actual_rgb_image(kind):
    lut = color_pca.create_color_trans_lut(kind)
    valid = np.array([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]])
    assert color_pca.apply_color_trans_lut(valid, lut).shape[:2] == (1, 2)
    with pytest.raises(ValueError, match=r"shape \(H, W, 3\)"):
        color_pca.apply_color_trans_lut(valid[0], lut)


def test_30_default_pair_metric_rejects_vectors_but_explicit_metric_keeps_working():
    inputs = np.arange(12, dtype=float).reshape(3, 4)
    targets = inputs.copy()
    with pytest.raises(FsValueError, match="explicit metric"):
        problems.Problem.from_pairs(inputs, targets)
    custom = problems.Problem.from_pairs(
        inputs, targets, metric=lambda out, target: -float(np.square(out - target).sum())
    )
    assert custom.make(1, 0, 0)["items"].shape == (1, 4)
    scalar = problems.Problem.from_pairs(inputs, np.array([1.0, 2.0, 3.0]))
    assert scalar.unit == "score"


def _points_task():
    points = np.array(
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    )
    return pipeline_evolve.Task(
        points, np.zeros_like(points), "points", "points",
        metric=lambda out, target: -float(np.square(out - target).sum()),
    )


def test_31_parameter_cache_uses_exact_executed_values_and_still_hits_exact_repeats():
    task = _points_task()
    first = (("jitter", 0.20001),)
    second = (("jitter", 0.20004),)
    cache = {}
    first_fit = evolve_params.evaluate(first, task, cache)
    assert evolve_params.evaluate(first, task, cache) == first_fit and len(cache) == 1
    second_fit = evolve_params.evaluate(second, task, cache)
    assert len(cache) == 2 and second_fit == evolve_params.evaluate(second, task)
    assert second_fit != first_fit


def test_32_negative_generations_fail_closed_and_zero_generations_still_work(tmp_path, monkeypatch):
    task = _points_task()
    with pytest.raises(FsValueError, match="gens must be an integer >= 0"):
        pipeline_evolve.evolve(task, pop=1, gens=-1)
    with pytest.raises(FsValueError, match="gens must be an integer >= 0"):
        evolve_params.evolve_params(task, pop=1, gens=-1)
    blocked = tmp_path / "blocked"
    with pytest.raises(FsValueError, match="gens must be an integer >= 0"):
        evolve.run("denoise", blocked, gens=-1, pop=1)
    assert not blocked.exists()
    for module in (evolve, robust):
        workdir = tmp_path / module.__name__
        monkeypatch.setattr(
            sys, "argv", [module.__file__, "--workdir", str(workdir), "--gens", "-1", "--pop", "1"]
        )
        with pytest.raises(SystemExit) as exc:
            module.main()
        assert exc.value.code == 2 and not workdir.exists()
    assert pipeline_evolve.evolve(task, pop=1, gens=0)["history"] == []
    assert evolve_params.evolve_params(task, pop=1, gens=0)["history"] == []


@pytest.mark.parametrize("flag", ["--n-train", "--n-holdout", "--size"])
def test_33_baseline_dimensions_are_rejected_before_workdir_creation(tmp_path, monkeypatch, flag):
    workdir = tmp_path / flag.removeprefix("--")
    monkeypatch.setattr(
        sys, "argv",
        [baseline.__file__, "--workdir", str(workdir), "--random-samples", "1", flag, "0"],
    )
    with pytest.raises(SystemExit) as exc:
        baseline.main()
    assert exc.value.code == 2 and not workdir.exists()
    assert baseline.validate_cfg({"n_train": 1, "n_holdout": 1, "size": 1, "seed": 0})[flag[2:].replace("-", "_")] == 1


def test_33_saved_invalid_config_is_rejected_by_evolve_and_robust(tmp_path, monkeypatch):
    config = {"n_train": 0, "n_holdout": 1, "size": 8, "seed": 0}
    (tmp_path / "baseline_denoise.json").write_text(json.dumps({"config": config}), encoding="utf-8")
    with pytest.raises(FsValueError, match="n_train"):
        evolve.run("denoise", tmp_path, gens=0, pop=1)
    monkeypatch.setattr(
        sys, "argv",
        [robust.__file__, "--workdir", str(tmp_path), "--seeds", "1", "--gens", "0", "--pop", "1"],
    )
    with pytest.raises(SystemExit) as exc:
        robust.main()
    assert exc.value.code == 2


def test_34_codegen_uses_typed_problem_start_and_preserves_unclipped_points(tmp_path):
    volume_genome = ops.genome_for_names([("vol_gaussian", 0.26, 0.0)], start=ops.VOLUME)
    assert volume_genome is not None
    (tmp_path / "champion_vol_denoise.json").write_text(
        json.dumps({"genome": volume_genome.tolist(), "pipeline": "vol_gaussian"}), encoding="utf-8"
    )
    info = codegen.emit("vol_denoise", tmp_path)
    generated = _load_generated(Path(info["py"]))
    volume = np.arange(27, dtype=float).reshape(3, 3, 3) / 26
    np.testing.assert_allclose(generated.pipeline(volume), ops.run_genome(volume_genome, volume, ops.VOLUME))
    assert info["input_sort"] == ops.VOLUME and info["ops_used"] == ["vol_gaussian"]

    point_genome = ops.genome_for_names([("tb_random_scale", 0.5, 0.0)], start=ops.POINTS)
    assert point_genome is not None
    (tmp_path / "champion_points.json").write_text(
        json.dumps({"genome": point_genome.tolist(), "pipeline": "scale", "input_sort": ops.POINTS}),
        encoding="utf-8",
    )
    point_info = codegen.emit("points", tmp_path)
    point_pipeline = _load_generated(Path(point_info["py"]))
    points = np.array([[2.0, 3.0, 4.0], [5.0, 6.0, 7.0]])
    want = ops.run_genome(point_genome, points, ops.POINTS)
    np.testing.assert_allclose(point_pipeline.pipeline(points), want)
    assert np.max(want) > 1.0


@pytest.mark.parametrize(
    "name", ["../outside", "a/b", r"a\b", "/absolute", r"C:\escape", r"C:escape", r"\\server\share"]
)
def test_35_codegen_problem_name_cannot_escape_workdir(tmp_path, name):
    with pytest.raises(ValueError, match="problem must contain only"):
        codegen.emit(name, tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_35_codegen_accepts_safe_legacy_problem_names(tmp_path):
    (tmp_path / "champion_safe-name_2.json").write_text(
        json.dumps({"genome": [0.0] * ops.GENOME_LEN, "pipeline": "identity"}), encoding="utf-8"
    )
    info = codegen.emit("safe-name_2", tmp_path)
    assert Path(info["py"]).parent == tmp_path.resolve() and Path(info["c"]).is_file()


def test_36_fimage_rejects_nonfinite_declared_ranges_and_keeps_finite_ranges():
    with pytest.raises(FsTypeError, match="value_range"):
        FImage(np.array([[0.0, 1.0]]), value_range=(0.0, math.inf))
    image = FImage(np.array([[0.0, 1.0]]), value_range=(0.0, 1.0))
    assert image.absolute(0.5) == 0.5 and threshold(image, 0.25, 0.75).area() == 0


def test_37_mirrored_ean13_uses_reversed_quiet_zone_requirements():
    encoded = barcode1d.encode_barcode1d("590123412345", "ean13")
    original = symrender.render_symbol(encoded, module_px=10, supersample=4)
    for image in (original, np.fliplr(original)):
        grade = symgrade.grade_barcode1d(image, ("ean13",), n_scans=6, aperture_x=0)
        assert grade["letter"] == "A" and grade["symbol_grade"] == 4.0
        left, right = grade["profiles"][0]["quiet_zone_x"]
        assert left > 0 and right > 0  # reported in image-left/image-right order


def test_52_graph_reconciles_all_consumers_of_one_external_input():
    bad = graphengine.FullseyeGraph("conflicting-external-sort")
    bad.add("image_branch", "gaussian", "$in").add("volume_branch", "vol_gaussian", "$in")
    errors = bad.validate()
    assert len(errors) == 1 and errors[0]["kind"] == "sort_mismatch"
    assert "$in" in errors[0]["msg"] and "image_branch" in errors[0]["msg"]
    with pytest.raises(ValueError, match="incompatible consumer sorts"):
        bad.run(np.zeros((8, 8)))  # default fallback must not continue after validation

    good = graphengine.FullseyeGraph("compatible-external-sort")
    good.add("blur_a", "gaussian", "$in").add("blur_b", "gaussian", "$in")
    assert good.validate() == []
    assert set(good.run(np.zeros((8, 8)))) >= {"blur_a", "blur_b"}


def test_53_fscript_applies_the_same_finite_gate_to_arrays_and_fimages():
    pixels = np.array([[np.nan, 0.5]])
    messages = []
    for value in (pixels, FImage(pixels)):
        with pytest.raises(fscript.FScriptError) as exc:
            fscript.run("M := mean_gray(Image)", images={"Image": value})
        messages.append(str(exc.value))
    assert messages == ["image contains non-finite values"] * 2
    env = fscript.run("M := mean_gray(Image)", images={"Image": FImage(np.array([[0.0, 1.0]]))})
    assert env.vars["M"] == 0.5
