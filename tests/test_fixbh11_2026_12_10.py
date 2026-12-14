"""Regression gates for FIXBH11 findings 94-100. / FIXBH11 94-100 の回帰門。"""
from __future__ import annotations

import copy
import json
import sys

import numpy as np
import pytest

import chromconf
import colortransport
import evolve
import image_gray
import ops
import problems
import robust
import vloop
import vloop_evolve


def test_94_color_transfer_names_empty_source_and_reference_and_keeps_valid_calls():
    rng = np.random.default_rng(94)
    src = rng.random((4, 5, 3))
    ref = rng.random((5, 4, 3))
    for method in colortransport.COLOR_TRANSFER_METHODS:
        out = colortransport.color_transfer(src, ref, method=method, space="rgb")
        assert out.shape == src.shape and np.isfinite(out).all()
        with pytest.raises(ValueError, match="ref is empty"):
            colortransport.color_transfer(
                src, np.empty((0, 3)), method=method, space="rgb"
            )
    with pytest.raises(ValueError, match="src is empty"):
        colortransport.color_transfer(np.empty((0, 3)), ref, space="rgb")


def test_95_gray_statistics_keep_valid_2d_calls_and_reject_rgb_rgba_by_name():
    gray = np.array([[0.0, 0.25], [0.75, 1.0]])
    assert image_gray.gray_features(gray)["area"] == 4.0
    assert image_gray.gray_histo_range(gray, bins=4)["absolute"].sum() == 4
    assert image_gray.histo_2dim(gray, gray[::-1], bins=4).sum() == 4

    for channels in (3, 4):
        color = np.zeros((2, 2, channels))
        calls = (
            lambda: image_gray.gray_histo_range(color),
            lambda: image_gray.gray_features(color),
            lambda: image_gray.histo_2dim(color, color),
        )
        for call in calls:
            with pytest.raises(ValueError, match="RGB/RGBA images are not accepted"):
                call()


@pytest.mark.parametrize(
    "call",
    [
        lambda a: image_gray.area_center_gray(a),
        lambda a: image_gray.moments_gray_plane(a),
        lambda a: image_gray.elliptic_axis_gray(a),
        lambda a: image_gray.gray_histo(a),
        lambda a: image_gray.gray_projections(a),
        lambda a: image_gray.gen_cooc_matrix(a),
        lambda a: image_gray.fuzzy_entropy(a),
        lambda a: image_gray.fuzzy_perimeter(a),
        lambda a: image_gray.get_grayval(a, 0, 0),
        lambda a: image_gray.get_grayval_interpolated(a, 0.5, 0.5),
        lambda a: image_gray.select_gray(a, [np.ones(a.shape[:2], dtype=bool)]),
    ],
    ids=[
        "area_center", "moments", "elliptic_axis", "histogram", "projections",
        "cooccurrence", "entropy", "perimeter", "get", "interpolate", "select",
    ],
)
def test_95_sibling_gray_apis_share_the_explicit_color_refusal(call):
    with pytest.raises(ValueError, match="2-D grayscale.*RGB/RGBA"):
        call(np.zeros((2, 3, 3)))


def test_95_joint_histogram_names_mismatched_image_grids():
    with pytest.raises(ValueError, match="image1 and image2 must have the same shape"):
        image_gray.histo_2dim(np.zeros((2, 3)), np.zeros((3, 2)))


def test_96_every_probe_consumer_rejects_nonmonotonic_external_calibration():
    probe = chromconf.chromatic_confocal_probe(n_points=8)
    assert chromconf.chromatic_confocal_limits(probe)["range_um"] > 0
    bad = copy.deepcopy(probe)
    bad["calibration_um"][3] = bad["calibration_um"][2] + 1000.0
    calibration = np.asarray(bad["calibration_um"])
    assert not (
        np.all(np.diff(calibration) > 0.0) or np.all(np.diff(calibration) < 0.0)
    )

    calls = (
        lambda: chromconf._probe_at(bad, [500.0], "probe_test"),
        lambda: chromconf.chromatic_confocal_spectrum(bad, 500.0),
        lambda: chromconf.chromatic_confocal_readout([500.0], bad),
        lambda: chromconf.chromatic_confocal_limits(bad),
    )
    for call in calls:
        with pytest.raises(ValueError, match="calibration_um must be strictly monotonic"):
            call()


def test_97_poisson_blend_preserves_destination_alpha_for_rgb_into_rgba():
    rng = np.random.default_rng(97)
    src_rgb = rng.random((5, 5, 3))
    dst_rgb = rng.random((9, 9, 3))
    mask = np.zeros((5, 5), dtype=bool)
    mask[1:4, 1:4] = True
    rgb, _ = colortransport.poisson_blend(src_rgb, dst_rgb, mask, offset=(2, 2))
    assert rgb.shape == dst_rgb.shape

    src_rgba = np.dstack([src_rgb, rng.random((5, 5))])
    dst_rgba = np.dstack([dst_rgb, rng.random((9, 9))])
    rgba, info = colortransport.poisson_blend(src_rgba, dst_rgba, mask, offset=(2, 2))
    assert rgba.shape == dst_rgba.shape and np.isfinite(rgba).all()
    assert info["solved_pixels"] == 9

    rgb_into_rgba, info = colortransport.poisson_blend(
        src_rgb, dst_rgba, mask, offset=(2, 2)
    )
    assert rgb_into_rgba.shape == dst_rgba.shape and info["solved_pixels"] == 9
    np.testing.assert_array_equal(rgb_into_rgba[..., 3], dst_rgba[..., 3])

    with pytest.raises(ValueError, match="RGBA source.*RGB destination"):
        colortransport.poisson_blend(src_rgba, dst_rgb, mask, offset=(2, 2))

    with pytest.raises(ValueError, match="same channel count.*RGB source may target RGBA"):
        colortransport.poisson_blend(
            src_rgb[..., :1], dst_rgb, mask, offset=(2, 2)
        )


class _ProbeProblem(problems.Problem):
    """Score the first gene directly. / 第 1 遺伝子を直接採点する。"""

    def score(self, genome, data) -> float:
        return float(np.asarray(genome, dtype=np.float64)[0])

    def score_stages(self, stages, data) -> float:
        return 0.0


def _make_tiny(_n, _size, _seed):
    """Return a tiny deterministic payload. / 小さい決定的なデータを返す。"""
    return {"input": np.zeros((1, 1, 1)), "items": np.zeros((1, 1, 1))}


def _probe_problem(name: str) -> _ProbeProblem:
    return _ProbeProblem(name, "score", _make_tiny, lambda _final, _item: 0.0, lambda: [], "image")


def test_98_robust_saves_champion_and_pareto_from_the_recorded_selected_seed(
    tmp_path, monkeypatch
):
    name = "fixbh11_artifact_probe"
    monkeypatch.setitem(problems.PROBLEMS, name, _probe_problem(name))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            robust.__file__, "--problem", name, "--workdir", str(tmp_path),
            "--seeds", "2", "--gens", "0", "--pop", "1",
        ],
    )
    assert robust.main() == 0

    champion = json.loads((tmp_path / f"champion_{name}.json").read_text(encoding="utf-8"))
    pareto = json.loads((tmp_path / f"pareto_{name}.json").read_text(encoding="utf-8"))
    summary = json.loads((tmp_path / f"robust_{name}.json").read_text(encoding="utf-8"))
    selected_seed = summary["selected_by_train"]["seed"]
    assert selected_seed == 0  # seed 0 is deliberately better than the last seed here
    assert champion["seed"] == pareto["seed"] == pareto["champion"]["seed"] == selected_seed
    assert champion["genome"] == pareto["champion"]["genome"]


_APPLIED: list[float] = []


class _FakeData:
    def __init__(self):
        self.qpos = np.zeros(2, dtype=np.float64)
        self.qvel = np.zeros(2, dtype=np.float64)
        self.ctrl = np.zeros(1, dtype=np.float64)


class _FakeMujoco:
    @staticmethod
    def mj_resetData(_model, data):
        data.qpos.fill(0.0)
        data.qvel.fill(0.0)
        data.ctrl.fill(0.0)
        _APPLIED.clear()

    @staticmethod
    def mj_forward(_model, _data):
        return None

    @staticmethod
    def mj_step(_model, data):
        _APPLIED.append(float(data.ctrl[0]))
        data.qpos[1] = data.ctrl[0]


class _FakeRenderer:
    def __init__(self, data):
        self.data = data

    def update_scene(self, _data, camera=None):
        return None

    def render(self):
        return float(self.data.qpos[0])


def _fake_loop(cfg):
    loop = vloop.VLoop.__new__(vloop.VLoop)
    loop.c = cfg
    loop.model = object()
    loop.data = _FakeData()
    loop.renderer = _FakeRenderer(loop.data)
    loop.tx = 0
    loop.px = 1
    loop.pix_to_x = lambda value: value
    return loop


def _delayed(values, delay):
    return np.concatenate([np.zeros(delay), values[: len(values) - delay]]) if delay else values


def test_99_recorded_vloop_delay_equals_sensor_compute_and_actuator_queue_depth(
    monkeypatch,
):
    steps = 7
    target = 0.1 * np.arange(1, steps + 1)
    monkeypatch.setattr(vloop, "mujoco", _FakeMujoco, raising=False)
    monkeypatch.setattr(vloop, "_centroid_x", lambda image: float(image))
    monkeypatch.setattr(vloop, "target_x", lambda k, _cfg, phase=0.0: target[int(k)])

    for field in ("n_sensor", "n_compute", "n_act"):
        for delay in (0, 1, 2):
            kwargs = {"n_sensor": 0, "n_compute": 0, "n_act": 0, field: delay}
            cfg = vloop.VLoopCfg(steps=steps, warmup_frac=0.0, **kwargs)
            out = _fake_loop(cfg).run()
            assert out["latency"] == delay
            np.testing.assert_allclose(out["tracker"], _delayed(target, delay), atol=0.0)


def test_99_evolution_loop_applies_zero_one_and_two_ms_compute_delay(monkeypatch):
    steps = 7
    target = 0.1 * np.arange(1, steps + 1)
    monkeypatch.setattr(vloop, "mujoco", _FakeMujoco, raising=False)
    monkeypatch.setattr(vloop, "target_x", lambda k, _cfg, phase=0.0: target[int(k)])
    monkeypatch.setattr(vloop_evolve, "loop_for", lambda _res: _fake_loop(vloop.VLoopCfg()))
    monkeypatch.setattr(
        vloop_evolve, "detect", lambda image, state, _gene: (float(image), state)
    )
    monkeypatch.setattr(vloop_evolve, "STEPS", steps)
    monkeypatch.setattr(vloop_evolve, "NOISE_P", 0.0)
    for delay in (0, 1, 2):
        assert np.isfinite(vloop_evolve.loop_score({}, ms=float(delay), res=8))
        np.testing.assert_allclose(_APPLIED, _delayed(target, delay), atol=0.0)


def test_100_zero_generations_selects_initial_best_and_one_generation_keeps_the_contrast(
    tmp_path,
):
    seed, population = 1, 8
    initial = np.random.default_rng(seed).random((population, ops.GENOME_LEN))
    best_index = int(np.argmax(initial[:, 0]))
    assert best_index != 0

    zero_dir = tmp_path / "zero"
    zero = evolve.run(
        _probe_problem("fixbh11_zero_gen"), zero_dir,
        gens=0, pop=population, seed=seed, verbose=False,
    )
    assert zero["train"] == round(float(initial[best_index, 0]), 4)
    np.testing.assert_array_equal(zero["genome"], initial[best_index])
    zero_pareto = json.loads(
        (zero_dir / "pareto_fixbh11_zero_gen.json").read_text(encoding="utf-8")
    )
    assert zero_pareto["history"] == []

    one_dir = tmp_path / "one"
    one = evolve.run(
        _probe_problem("fixbh11_one_gen"), one_dir,
        gens=1, pop=population, seed=seed, verbose=False,
    )
    one_pareto = json.loads(
        (one_dir / "pareto_fixbh11_one_gen.json").read_text(encoding="utf-8")
    )
    assert one["train"] >= zero["train"] and len(one_pareto["history"]) == 1
