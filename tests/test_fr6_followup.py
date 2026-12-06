"""FR6 regression gates for stable decoding and fail-closed fixed pipelines."""
from __future__ import annotations

import sys

import numpy as np
import pytest

import accuracy_bench
import baseline
import evolve
import ops
import problems
from backend_safe import MissingDependencyError


def test_runtime_failure_does_not_change_candidate_order_or_decode():
    """Runtime diagnostics must not change the registry-derived genome mapping."""
    ops.reset_runtime_unavailable()
    try:
        before = [op.name for op in ops._candidates(ops.IMAGE)]
        genome = np.linspace(0.01, 0.99, ops.GENOME_LEN)
        decoded_before = [(s.op, s.sort, s.a, s.b) for s in ops.decode(genome)]
        name = next(name for name in before if name != "identity")

        ops.mark_runtime_unavailable(name, MissingDependencyError(name, "cv2"))

        assert [op.name for op in ops._candidates(ops.IMAGE)] == before
        assert [(s.op, s.sort, s.a, s.b) for s in ops.decode(genome)] == decoded_before
    finally:
        ops.reset_runtime_unavailable()


def test_evolutionary_score_floors_dependency_failure_and_records_operator(monkeypatch):
    """Only an evolutionary individual is fail-soft on a runtime dependency miss."""
    ops.reset_runtime_unavailable()
    error = MissingDependencyError("convexity_xld", "cv2")
    monkeypatch.setattr(ops, "run_genome", lambda *args: (_ for _ in ()).throw(error))
    prob = problems.PROBLEMS["count"]
    data = prob.make(1, 16, 0)
    try:
        assert prob.score(np.zeros(ops.GENOME_LEN), data) == -np.inf
        assert ops.runtime_unavailable() == ("convexity_xld",)
    finally:
        ops.reset_runtime_unavailable()


def test_runtime_notice_calls_failure_unavailable_not_skip():
    """Runtime diagnostics describe recorded failures without claiming operators were skipped."""
    ops.reset_runtime_unavailable()
    try:
        ops.mark_runtime_unavailable("convexity_xld", MissingDependencyError("convexity_xld", "cv2"))
        notice = ops.runtime_unavailable_summary()
        assert notice is not None
        assert "unavailable at runtime" in notice
        assert "skipped" not in notice
    finally:
        ops.reset_runtime_unavailable()


def test_final_champion_holdout_and_locked_scores_are_fail_closed(monkeypatch, tmp_path):
    """Final champion split scores must propagate dependency failures, not write -Infinity."""
    prob = problems.Problem(
        name="fr7", unit="score", make=lambda n, size, seed: {
            "input": [np.zeros((size, size)) for _ in range(n)],
            "items": [0.0 for _ in range(n)],
        },
        score_value=lambda value, item: 1.0,
        hand_stages=lambda: [],
    )
    monkeypatch.setattr(prob, "score", lambda genome, data: 1.0)
    calls = []
    error = MissingDependencyError("convexity_xld", "cv2")

    def strict_score(stages, data):
        calls.append(data)
        if len(calls) == 2:
            raise error
        return 0.5

    monkeypatch.setattr(prob, "score_stages", strict_score)
    with pytest.raises(MissingDependencyError):
        evolve.run(prob, workdir=tmp_path, gens=0, pop=1, seed=0, verbose=False)
    assert len(calls) == 2
    assert not (tmp_path / "champion_fr7.json").exists()


def test_fixed_pipeline_propagates_dependency_failure(monkeypatch):
    """Fixed baseline/champion scoring remains fail-closed, not a JSON -Infinity floor."""
    error = MissingDependencyError("convexity_xld", "cv2")
    monkeypatch.setattr(ops, "run_stages", lambda *args: (_ for _ in ()).throw(error))
    prob = problems.PROBLEMS["count"]
    data = prob.make(1, 16, 0)
    with pytest.raises(MissingDependencyError):
        prob.score_stages([], data)


@pytest.mark.parametrize("score_report", [baseline._score_fixed_genome,
                                           accuracy_bench._score_fixed_genome])
def test_random_holdout_reports_are_fail_closed(score_report, monkeypatch):
    """Baseline and accuracy reports must not floor a held-out backend failure.

    held-out の optional backend 欠けは最低値に丸めず、固定 pipeline の失敗として返す。
    """
    prob = problems.Problem(
        name="fr8", unit="score", make=lambda n, size, seed: {
            "input": [np.zeros((size, size)) for _ in range(n)],
            "items": [0.0 for _ in range(n)],
        },
        score_value=lambda value, item: 1.0,
        hand_stages=lambda: [],
    )
    monkeypatch.setattr(prob, "score", lambda genome, data: -np.inf)
    error = MissingDependencyError("convexity_xld", "cv2")

    def fail_closed(stages, data):
        raise error

    monkeypatch.setattr(prob, "score_stages", fail_closed)
    with pytest.raises(MissingDependencyError):
        score_report(prob, np.zeros(ops.GENOME_LEN), prob.make(1, 16, 0))


def test_baseline_main_propagates_fixed_holdout_failure(monkeypatch, tmp_path):
    """The baseline entry point must use fixed scoring for its held-out report."""
    name = "fr9_baseline_endpoint"
    prob = problems.Problem(
        name=name, unit="score", make=lambda n, size, seed: {
            "input": [np.zeros((size, size)) for _ in range(n)],
            "items": [0.0 for _ in range(n)],
        },
        score_value=lambda value, item: 1.0,
        hand_stages=lambda: [],
    )
    error = MissingDependencyError("fr9_probe", "cv2")
    calls = []

    def strict_score(stages, data):
        calls.append(stages)
        if len(calls) == 7:  # six floor measurements, then the random holdout report
            raise error
        return 0.0

    monkeypatch.setitem(problems.PROBLEMS, name, prob)
    monkeypatch.setattr(prob, "score", lambda genome, data: -np.inf)
    monkeypatch.setattr(prob, "score_stages", strict_score)
    monkeypatch.setattr(sys, "argv", [
        "baseline.py", "--problem", name, "--workdir", str(tmp_path),
        "--n-train", "1", "--n-holdout", "1", "--size", "4",
        "--random-samples", "1",
    ])

    with pytest.raises(MissingDependencyError):
        baseline.main()

    assert len(calls) == 7
    report = tmp_path / f"baseline_{name}.json"
    assert not report.exists()
    assert not any("-Infinity" in p.read_text(encoding="utf-8")
                   for p in tmp_path.rglob("*") if p.is_file())


def test_accuracy_bench_endpoint_propagates_fixed_holdout_failure(monkeypatch, tmp_path):
    """The benchmark entry point must not turn a fixed holdout failure into a row."""
    name = "fr9_accuracy_endpoint"
    prob = problems.Problem(
        name=name, unit="score", make=lambda n, size, seed: {
            "input": [np.zeros((size, size)) for _ in range(n)],
            "items": [0.0 for _ in range(n)],
        },
        score_value=lambda value, item: 1.0,
        hand_stages=lambda: [],
    )
    error = MissingDependencyError("fr9_probe", "cv2")
    calls = []

    def strict_score(stages, data):
        calls.append(stages)
        if len(calls) == 3:  # trivial, hand, then the random holdout report
            raise error
        return 0.0

    monkeypatch.setitem(problems.PROBLEMS, name, prob)
    monkeypatch.setattr(prob, "score", lambda genome, data: 0.0)
    monkeypatch.setattr(prob, "score_stages", strict_score)
    monkeypatch.setattr(accuracy_bench.evolve, "run",
                        lambda *args, **kwargs: pytest.fail("evolution must not run"))

    with pytest.raises(MissingDependencyError):
        accuracy_bench.bench_problem(
            name, str(tmp_path), gens=0, pop=1, seed=0,
            n_train=1, n_holdout=1, size=4, random_samples=1)

    assert len(calls) == 3
    report = tmp_path / f"baseline_{name}.json"
    assert not report.exists()
    assert not any("-Infinity" in p.read_text(encoding="utf-8")
                   for p in tmp_path.rglob("*") if p.is_file())


@pytest.mark.parametrize("score_report", [baseline._score_fixed_genome,
                                           accuracy_bench._score_fixed_genome])
def test_random_holdout_reports_accept_valid_boundary_inputs(score_report):
    """Real image inputs at both valid bounds still pass fixed reporting.

    正しい入力範囲の端点を、fail-closed 化によって過剰に拒否しない。
    """
    prob = problems.PROBLEMS["denoise"]
    genome = ops.genome_for_names([("gaussian", 0.2, 0.0)], prob.in_sort)
    assert genome is not None
    base = prob.make(1, 8, 0)
    for value in (0.0, 1.0):
        data = {"input": np.full_like(base["input"], value), "items": base["items"]}
        assert score_report(prob, genome, data) == prob.score(genome, data)


@pytest.mark.parametrize(
    ("problem_name", "stage_specs", "size"),
    [
        ("denoise", [("gaussian", 0.2, 0.0)], 16),
        ("vol_denoise", [("vol_gaussian", 0.26, 0.0)], 16),
        ("points_denoise", [("tb_statistical_outlier_removal", 0.5, 0.5)], 32),
    ],
)
def test_fixed_holdout_scoring_matches_evolutionary_scoring_on_real_problems(
        problem_name, stage_specs, size):
    """Fixed reporting preserves valid scores across image and non-image sorts.

    画像以外の sort を含む実際の依存不要な問題でも、固定 pipeline の報告値は
    進化時の genome 採点値と一致する。
    """
    prob = problems.PROBLEMS[problem_name]
    genome = ops.genome_for_names(stage_specs, prob.in_sort)
    assert genome is not None
    data = prob.make(1, size, 0)

    fixed = baseline._score_fixed_genome(prob, genome, data)
    assert fixed == prob.score(genome, data)
    assert fixed == accuracy_bench._score_fixed_genome(prob, genome, data)
