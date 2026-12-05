"""FR6 regression gates for stable decoding and fail-closed fixed pipelines."""
from __future__ import annotations

import numpy as np
import pytest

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
