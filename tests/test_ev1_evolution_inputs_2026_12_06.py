"""EV1/EV2 regression tests for evolution inputs and artifact honesty.

EV1/EV2 の進化入口と成果物の正直さに関する回帰試験です。

Imports of EV1 modules stay inside tests so this file can be collected on the
1.2.2 base checkout, which predates ``fslib.check_count``.
"""

import hashlib
import importlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

import fslib


FsValueError = fslib.FsValueError


def _mod(name):
    return importlib.import_module(name)


def _pairs():
    inputs = np.zeros((3, 4, 4), dtype=np.float64)
    targets = np.zeros((3, 4, 4), dtype=np.float64)
    return inputs, targets


def _write_small_config(workdir, name="pairs"):
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / f"baseline_{name}.json").write_text(
        json.dumps({"config": {"n_train": 1, "n_holdout": 1, "n_locked": 1,
                              "size": 4, "seed": 0}}),
        encoding="utf-8",
    )


def _strict_json(path):
    def reject_constant(value):
        raise AssertionError(f"non-standard JSON constant: {value}")

    raw = path.read_bytes()
    value = json.loads(raw.decode("utf-8"), parse_constant=reject_constant)
    assert b"NaN" not in raw and b"Infinity" not in raw
    return value


def _cli(script, args, cwd=None):
    repo = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env.update({"PYTHONPATH": str(repo), "FULLSEYE_NO_SHORTCUTS": "1",
                "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
                "NUMBA_NUM_THREADS": "1"})
    return subprocess.run(
        [sys.executable, str(repo / script), *map(str, args)],
        cwd=str(cwd or repo), env=env, capture_output=True, text=True,
        check=False,
    )


def test_default_metric_rejects_nonfinite_image_and_scalar_targets():
    problems = _mod("problems")
    inputs, targets = _pairs()
    targets[0, 0, 0] = np.nan
    with pytest.raises(FsValueError, match=r"from_pairs.*targets.*non-finite"):
        problems.Problem.from_pairs(inputs, targets)

    scalar_inputs = np.zeros((3, 4, 4), dtype=np.float64)
    scalar_targets = np.array([1.0, np.nan, 3.0])
    with pytest.raises(FsValueError, match=r"from_pairs.*targets.*non-finite"):
        problems.Problem.from_pairs(scalar_inputs, scalar_targets)


def test_nan_aware_metric_reads_the_target_and_writes_strict_json(tmp_path):
    problems = _mod("problems")
    evolve = _mod("evolve")
    inputs = np.arange(48, dtype=np.float64).reshape(3, 4, 4) / 48.0
    targets = np.flip(inputs, axis=1)
    targets[0, 0, 0] = np.nan
    calls = []

    def correlation_metric(final, target):
        target = np.asarray(target, dtype=np.float64)
        try:
            final = np.asarray(final, dtype=np.float64)
            if final.ndim == 0:
                final = np.full(target.shape, float(final))
            else:
                final = np.broadcast_to(final, target.shape)
        except (TypeError, ValueError):
            final = np.zeros(target.shape, dtype=np.float64)
        mask = np.isfinite(final) & np.isfinite(target)
        calls.append((float(np.nanmean(final[mask])), float(np.nanmean(target[mask]))))
        if mask.sum() < 2 or np.std(final[mask]) == 0 or np.std(target[mask]) == 0:
            return 0.0
        return float(np.corrcoef(final[mask], target[mask])[0, 1])

    problem = problems.Problem.from_pairs(
        inputs, targets, metric=correlation_metric, name="correlation_pairs")
    _write_small_config(tmp_path, "correlation_pairs")
    evolve.run(problem, workdir=tmp_path, gens=0, pop=1, seed=0, verbose=False)

    assert calls and calls[0][1] != 0.0  # the metric really inspected its target
    champion = _strict_json(tmp_path / "champion_correlation_pairs.json")
    pareto = _strict_json(tmp_path / "pareto_correlation_pairs.json")
    assert np.isfinite(champion["train"])
    assert pareto["champion"]["train"] == champion["train"]


def test_nonfinite_training_scores_stop_before_artifacts(tmp_path):
    problems = _mod("problems")
    evolve = _mod("evolve")
    inputs, targets = _pairs()
    problem = problems.Problem.from_pairs(inputs, targets,
                                          metric=lambda final, target: np.nan,
                                          name="always_nan")
    _write_small_config(tmp_path, "always_nan")
    out = tmp_path / "result.json"
    with pytest.raises(FsValueError, match=r"n_nonfinite_train=.*metric or targets"):
        evolve.run(problem, workdir=tmp_path, gens=1, pop=2, seed=0,
                   out=str(out), verbose=False)
    assert not (tmp_path / "champion_always_nan.json").exists()
    assert not (tmp_path / "pareto_always_nan.json").exists()
    assert not out.exists()


@pytest.mark.parametrize("value", [0, -2, 2.5])
def test_evolve_count_rejects_invalid_pop_before_workdir(tmp_path, value):
    evolve = _mod("evolve")
    with pytest.raises(FsValueError, match=r"evolve\.run: pop"):
        evolve.run("denoise", workdir=tmp_path / str(value), gens=0, pop=value,
                   verbose=False)
    assert not (tmp_path / str(value)).exists()


def test_other_evolution_entry_points_share_count_validation(tmp_path):
    pipeline_evolve = _mod("pipeline_evolve")
    evolve_params = _mod("evolve_params")
    accuracy_bench = _mod("accuracy_bench")
    task = pipeline_evolve.Task(np.ones((2, 3)), np.ones((2, 3)), "points", "points",
                                metric=lambda out, target: 0.0)
    with pytest.raises(FsValueError, match=r"pipeline_evolve\.evolve: pop"):
        pipeline_evolve.evolve(task, pop=0, gens=0)
    with pytest.raises(FsValueError, match=r"evolve_params\.evolve_params: pop"):
        evolve_params.evolve_params(task, pop=0, gens=0)
    with pytest.raises(FsValueError, match=r"accuracy_bench\.run: random_samples"):
        accuracy_bench.run(workdir=str(tmp_path / "bad_bench"), pop=1,
                           random_samples=0, problem_names=[])


@pytest.mark.parametrize("script,args,dirname", [
    ("evolve.py", ["--pop", "0"], "evolve"),
    ("robust.py", ["--pop", "0", "--seeds", "1"], "robust"),
    ("baseline.py", ["--random-samples", "0"], "baseline"),
    ("baseline.py", ["--random-samples", "-1"], "baseline_neg"),
    ("accuracy_bench.py", ["--pop", "0"], "accuracy_pop"),
    ("accuracy_bench.py", ["--random-samples", "0"], "accuracy_samples"),
])
def test_invalid_cli_counts_exit_two_without_creating_workdirs(tmp_path, script, args, dirname):
    workdir = tmp_path / dirname
    result = _cli(script, [*args, "--workdir", workdir])
    assert result.returncode == 2, result.stderr
    assert not workdir.exists()
    assert not list(tmp_path.glob(f"{dirname}_seed*"))


def test_robust_nonfinite_floor_aborts_without_result_json(tmp_path, monkeypatch):
    baseline = _mod("baseline")
    robust = _mod("robust")
    floors = {"trivial": {"pipeline": "identity", "train": 1.0,
                           "holdout": np.nan, "locked": 1.0},
              "hand": {"pipeline": "identity", "train": 1.0,
                        "holdout": 1.0, "locked": 1.0}}
    monkeypatch.setattr(baseline, "measure_baselines", lambda *a, **k: floors)
    monkeypatch.setattr(sys, "argv", ["robust.py", "--workdir", str(tmp_path),
                                       "--seeds", "1", "--gens", "0", "--pop", "1"])
    with pytest.raises(SystemExit, match=r"\[abort\].*non-finite"):
        robust.main()
    assert not list(tmp_path.glob("robust_*.json"))


def test_accuracy_bench_valid_md_path_does_not_touch_repo_doc(tmp_path, monkeypatch):
    accuracy_bench = _mod("accuracy_bench")
    repo_doc = Path(__file__).resolve().parents[1] / "docs" / "ACCURACY_BENCH.md"
    before = repo_doc.read_bytes()
    workdir = tmp_path / "bench"
    md = tmp_path / "accuracy.md"
    monkeypatch.setattr(sys, "argv", ["accuracy_bench.py", "--workdir", str(workdir),
                                       "--gens", "0", "--pop", "1", "--random-samples", "1",
                                       "--n-train", "1", "--n-holdout", "1", "--size", "8",
                                       "--problems", "denoise", "--md", str(md)])
    assert accuracy_bench.main() == 0
    assert md.exists() and repo_doc.read_bytes() == before


@pytest.mark.parametrize(
    "bad,error,match",
    [([], IndexError, r"index"),
     (np.zeros(17), IndexError, r"index"),
     (np.zeros((2, 9)), ValueError, r"one-dimensional"),
     (np.zeros((1, 18)), ValueError, r"one-dimensional")],
    ids=["empty", "short", "two_dimensional", "row_vector"],
)
def test_genome_entry_points_raise_on_unindexable_shapes(bad, error, match):
    """壊れた形は現行の互換経路でも例外になる / malformed shapes still raise."""
    ops = _mod("ops")
    accel_bridge = _mod("accel_bridge")
    image = np.zeros((4, 4), dtype=np.float64)
    routes = [
        lambda: ops.decode(bad),
        lambda: ops.run_genome(bad, image),
        lambda: ops.pipeline_str(bad),
        lambda: ops.pipeline_stages(bad),
        lambda: ops.apply_genome(bad, image),
        lambda: accel_bridge._as_stages(bad),
    ]
    for route in routes:
        with pytest.raises(error, match=match):
            route()


def test_decode_preserves_accepted_genomes_and_clipping():
    ops = _mod("ops")
    base = np.linspace(0.0, 1.0, ops.GENOME_LEN)
    for genome in (base.tolist(), tuple(base), base.astype(np.float32),
                   np.rint(base).astype(np.int64)):
        assert ops.decode(genome) == ops.decode(np.asarray(genome, np.float64))
    assert ops.decode(np.full(ops.GENOME_LEN, -0.5)) == ops.decode(np.zeros(ops.GENOME_LEN))
    assert ops.decode(np.full(ops.GENOME_LEN, 1.5)) == ops.decode(np.ones(ops.GENOME_LEN))


@pytest.mark.parametrize("length,accepted", [(19, True), (36, False)])
def test_genome_entry_points_enforce_the_supported_length_limit(length, accepted):
    """19 values remain compatible; longer legacy input fails closed."""
    ops = _mod("ops")
    accel_bridge = _mod("accel_bridge")
    image = np.arange(256, dtype=np.float64).reshape(16, 16) / 255.0
    prefix = (np.arange(ops.GENOME_LEN, dtype=np.float64) + 1.0) / (
        ops.GENOME_LEN + 2.0
    )
    genome = np.concatenate([prefix, np.full(length - ops.GENOME_LEN, 0.9375)])
    if not accepted:
        for route in (
            lambda: ops.decode(genome),
            lambda: ops.run_genome(genome, image),
            lambda: ops.pipeline_str(genome),
            lambda: ops.pipeline_stages(genome),
            lambda: ops.apply_genome(genome, image),
            lambda: accel_bridge._as_stages(genome),
        ):
            with pytest.raises(ValueError, match=r"at most 19"):
                route()
        return

    cut = genome[:ops.GENOME_LEN]
    expected = ops.decode(cut)
    assert ops.decode(genome) == expected
    np.testing.assert_array_equal(ops.run_genome(genome, image),
                                  ops.run_genome(cut, image))
    assert ops.pipeline_str(genome) == ops.pipeline_str(cut)
    assert ops.pipeline_stages(genome) == ops.pipeline_stages(cut)
    np.testing.assert_array_equal(ops.apply_genome(genome, image),
                                  ops.apply_genome(cut, image))
    assert accel_bridge._as_stages(genome) == accel_bridge._as_stages(cut)


def test_codegen_accepts_legacy_long_genome_and_writes_generated_files(tmp_path):
    """長いゲノムも6段として出力する / codegen preserves the six-stage result."""
    codegen = _mod("codegen")
    ops = _mod("ops")
    prefix = (np.arange(ops.GENOME_LEN, dtype=np.float64) + 1.0) / (
        ops.GENOME_LEN + 2.0
    )
    genome = np.concatenate([prefix, [0.9375]])
    expected = ops.decode(genome[:ops.GENOME_LEN])
    (tmp_path / "champion_bad.json").write_text(
        json.dumps({"genome": genome.tolist(), "pipeline": "bad"}),
        encoding="utf-8",
    )
    # 比べる相手は「同じ遺伝子を GENOME_LEN で切ったゲノム」。op の名前を決め打ちすると、同じ process の
    # 他の試験が登録簿(REGISTRY)に op を足した時に読み解きの表がずれて赤になる(CI の shard の組み合わせ次第、
    # 1.2.8 の master の CI で py3.12/3.14 shard 3 だけ赤)。試すのは「長いゲノムは切った 6 段と同じ」という性質。
    (tmp_path / "champion_cut.json").write_text(
        json.dumps({"genome": genome[:ops.GENOME_LEN].tolist(), "pipeline": "cut"}),
        encoding="utf-8",
    )
    result = codegen.emit("bad", tmp_path)
    cut = codegen.emit("cut", tmp_path)
    assert result["problem"] == "bad"
    assert result["pipeline"] == "bad"
    assert result["n_stages"] == len(expected) == cut["n_stages"] == 6
    expected_ops = [stage.op for stage in expected if stage.op != "identity"]
    assert result["ops_used"] == cut["ops_used"] == expected_ops
    assert result["c_fully_supported"] is cut["c_fully_supported"]
    assert result["final_out_sort"] == cut["final_out_sort"]
    generated = (tmp_path / "gen_bad.py").read_text(encoding="utf-8")
    for stage in expected:
        if stage.op != "identity":
            call = f"ops.RT[{stage.op!r}](x, {float(stage.a)!r}, {float(stage.b)!r})"
            assert call in generated
    assert (tmp_path / "gen_bad.c").is_file()


def test_count_helper_accepts_integer_valued_numpy_scalars():
    check_count = getattr(fslib, "check_count", None)
    if check_count is None:
        pytest.skip("check_count was added after the 1.2.2 base checkout")
    assert check_count(np.int64(8), "pop", "test") == 8
    assert check_count(8.0, "pop", "test") == 8


def test_evolution_and_ga_accept_small_populations_and_numpy_counts(tmp_path):
    evolve = _mod("evolve")
    _write_small_config(tmp_path, "denoise")
    for i, pop in enumerate((1, 2, 3, np.int64(8))):
        wd = tmp_path / f"pop_{i}"
        _write_small_config(wd, "denoise")
        result = evolve.run("denoise", workdir=wd, gens=0, pop=pop,
                            seed=0, verbose=False)
        assert result["pop"] == int(pop)

    pipeline_evolve = _mod("pipeline_evolve")
    evolve_params = _mod("evolve_params")
    task = pipeline_evolve.Task(np.ones((12, 3)), np.ones((12, 3)), "points", "points",
                                metric=lambda out, target: 0.0)
    for pop in (1, 2):
        assert pipeline_evolve.evolve(task, pop=pop, gens=1, elite=3)["best"] is not None
        assert evolve_params.evolve_params(task, pop=pop, gens=1, elite=3)["best"] is not None


def test_fixed_finite_runs_are_byte_stable(tmp_path):
    evolve = _mod("evolve")
    first = tmp_path / "first"
    second = tmp_path / "second"
    for wd in (first, second):
        _write_small_config(wd, "denoise")
        evolve.run("denoise", workdir=wd, gens=3, pop=8, seed=0, verbose=False)
    for name in ("champion_denoise.json", "pareto_denoise.json"):
        assert (first / name).read_bytes() == (second / name).read_bytes()
        assert hashlib.sha256((first / name).read_bytes()).digest() == \
            hashlib.sha256((second / name).read_bytes()).digest()
