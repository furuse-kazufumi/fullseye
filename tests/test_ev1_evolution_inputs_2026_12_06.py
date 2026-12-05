"""EV1 regression tests: honest evolution inputs, count budgets, and genome shape."""

import json

import numpy as np
import pytest

import accel_bridge
import evolve
import evolve_params
import ops
import pipeline_evolve
from fslib import FsValueError, check_count
from problems import Problem


def _pairs():
    inputs = np.zeros((3, 4, 4), dtype=np.float64)
    targets = np.zeros((3, 4, 4), dtype=np.float64)
    return inputs, targets


def _write_small_config(workdir, name="pairs"):
    (workdir / f"baseline_{name}.json").write_text(
        json.dumps({"config": {"n_train": 1, "n_holdout": 1, "n_locked": 1,
                              "size": 4, "seed": 0}}),
        encoding="utf-8",
    )


def test_default_metric_rejects_nonfinite_targets_but_custom_metric_can_handle_nan(tmp_path):
    inputs, targets = _pairs()
    targets[0, 0, 0] = np.nan
    with pytest.raises(FsValueError, match=r"from_pairs.*targets.*non-finite"):
        Problem.from_pairs(inputs, targets)

    def nan_aware_metric(final, target):
        # The ignored target pixel is deliberately NaN; the metric remains finite.
        return float(np.nanmean(np.ones_like(np.asarray(target, dtype=np.float64))))

    problem = Problem.from_pairs(inputs, targets, metric=nan_aware_metric, name="pairs")
    _write_small_config(tmp_path)
    assert np.isfinite(evolve.run(problem, workdir=tmp_path, gens=0,
                                  pop=1, seed=0, verbose=False)["train"])


def test_nonfinite_training_scores_stop_before_artifacts(tmp_path):
    inputs, targets = _pairs()
    problem = Problem.from_pairs(inputs, targets, metric=lambda final, target: np.nan,
                                 name="always_nan")
    _write_small_config(tmp_path, "always_nan")
    out = tmp_path / "result.json"
    with pytest.raises(FsValueError, match=r"n_nonfinite_train=.*metric or targets"):
        evolve.run(problem, workdir=tmp_path, gens=1, pop=2, seed=0,
                   out=str(out), verbose=False)
    assert not (tmp_path / "champion_pairs.json").exists()
    assert not (tmp_path / "pareto_pairs.json").exists()
    assert not out.exists()


@pytest.mark.parametrize("value", [0, -2, 2.5])
def test_evolve_count_rejects_invalid_pop_before_workdir(tmp_path, value):
    with pytest.raises(FsValueError, match=r"evolve\.run: pop"):
        evolve.run("denoise", workdir=tmp_path / str(value), gens=0, pop=value,
                   verbose=False)
    assert not (tmp_path / str(value)).exists()


def test_other_evolution_entry_points_share_count_validation():
    task = pipeline_evolve.Task(np.ones((2, 3)), np.ones((2, 3)), "points", "points",
                                metric=lambda out, target: 0.0)
    with pytest.raises(FsValueError, match=r"pipeline_evolve\.evolve: pop"):
        pipeline_evolve.evolve(task, pop=0, gens=0)
    with pytest.raises(FsValueError, match=r"evolve_params\.evolve_params: pop"):
        evolve_params.evolve_params(task, pop=0, gens=0)
    with pytest.raises(FsValueError, match=r"accuracy_bench\.run: random_samples"):
        __import__("accuracy_bench").run(workdir="out/ev1_bad_bench", pop=1,
                                          random_samples=0, problem_names=[])


@pytest.mark.parametrize("bad", [[], np.zeros(17), np.zeros(19), np.zeros((2, 9))])
def test_decode_rejects_wrong_genome_shape(bad):
    with pytest.raises(FsValueError, match=r"decode: genome must have shape"):
        ops.decode(bad)
    with pytest.raises(FsValueError):
        accel_bridge._as_stages(bad)


def test_decode_preserves_accepted_genomes_and_clipping():
    base = np.linspace(0.0, 1.0, ops.GENOME_LEN)
    for genome in (base.tolist(), tuple(base), base.astype(np.float32),
                    np.rint(base).astype(np.int64)):
        assert ops.decode(genome) == ops.decode(np.asarray(genome, np.float64))
    assert ops.decode(np.full(ops.GENOME_LEN, -0.5)) == ops.decode(np.zeros(ops.GENOME_LEN))
    assert ops.decode(np.full(ops.GENOME_LEN, 1.5)) == ops.decode(np.ones(ops.GENOME_LEN))


def test_count_helper_accepts_integer_valued_numpy_scalars():
    assert check_count(np.int64(8), "pop", "test") == 8
    assert check_count(8.0, "pop", "test") == 8
