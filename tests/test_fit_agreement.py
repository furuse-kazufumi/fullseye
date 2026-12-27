"""The rule that says when two fits have the same answer, and the pose graph under that rule."""
import numpy as np
import pytest
from fit_agreement import SHARE, compare_fits, spread_from_jacobian, spread_of_runs

import native_filters
import pose_graph

COSTS = {"cost_reference": 1.0, "cost_other": 1.0, "cost_floor": 0.0}


def test_the_spread_decides_and_not_the_value():
    # a focal length of 900 with a spread of 0.5: 0.1 % of the value is far too much
    assert compare_fits([900.0], [900.0 + 0.99 * SHARE * 0.5], [0.5], size=900, **COSTS)["same"]
    assert not compare_fits([900.0], [900.0 + 1.01 * SHARE * 0.5], [0.5], size=900, **COSTS)["same"]
    assert not compare_fits([900.0], [900.9], [0.5], size=900, **COSTS)["same"]


def test_without_noise_rounding_of_the_value_or_of_its_group_is_allowed():
    assert compare_fits([900.0], [900.0 * (1 + 2e-10)], [0.0], size=0, **COSTS)["same"]
    assert compare_fits([0.0], [2e-10], [0.0], size=1, **COSTS)["same"]
    assert not compare_fits([0.0], [3e-10], [0.0], size=1, **COSTS)["same"]


def test_a_larger_residual_or_an_undecided_answer_is_not_the_same():
    assert not compare_fits([1.0], [1.0], [1.0], size=1, cost_reference=1.0, cost_other=1.0 + 2e-9, cost_floor=0.0)["same"]
    assert compare_fits([1.0], [1.0], [1.0], size=1, cost_reference=0.0, cost_other=1e-30, cost_floor=1e-20)["same"]
    assert not compare_fits([1.0], [1.0], [np.nan], size=1, **COSTS)["same"]


def test_no_answer_and_answers_of_another_shape_are_not_the_same():
    assert not compare_fits([], [], [], size=1, **COSTS)["same"]
    assert not compare_fits([1.0, 1.0], [1.0], [1.0, 1.0], size=1, **COSTS)["same"]
    assert not compare_fits([1.0], [1.0, 1.0], [1.0], size=1, **COSTS)["same"]
    assert not compare_fits([[1.0, 1.0]], [1.0, 1.0], [1.0, 1.0], size=1, **COSTS)["same"]
    with pytest.raises(ValueError, match="do not fit"):
        compare_fits([1.0, 1.0], [1.0, 1.0], 1.0, size=1, **COSTS)


def test_the_floor_of_the_cost_cannot_hide_a_larger_residual():
    costs = {"cost_reference": 1e-6, "cost_other": 1.0}
    with pytest.raises(ValueError, match="rounding"):
        compare_fits([1.0], [1.0], [1.0], size=1, cost_floor=2.0, **costs)
    assert not compare_fits([1.0], [1.0], [1.0], size=1, cost_floor=5e-20, **costs)["same"]
    assert not compare_fits([1.0], [1.0], [1.0], size=1, cost_reference=1e-26, cost_other=6e-20, cost_floor=5e-20)["same"]
    for bad in (np.nan, np.inf):
        assert not compare_fits([1.0], [1.0], [1.0], size=1, cost_reference=bad, cost_other=1.0, cost_floor=0.0)["same"]
        assert not compare_fits([1.0], [1.0], [1.0], size=1, cost_reference=1.0, cost_other=bad, cost_floor=0.0)["same"]


def test_one_fit_that_ended_elsewhere_does_not_widen_the_spread():
    runs = 5.0 + np.random.default_rng(4).normal(0, 0.01, (20, 1))
    calm = spread_of_runs(runs)
    assert 0.005 < calm[0] <= np.std(runs, ddof=1)
    runs[7] += 9.0
    spread = spread_of_runs(runs)
    assert np.std(runs, ddof=1) > 100 * calm[0] and spread[0] < 1.5 * calm[0]
    assert not compare_fits([5.0], [5.001], spread, size=1, **COSTS)["same"]
    for wrong in (runs[:2], runs[:, 0], runs[:, :0]):
        with pytest.raises(ValueError, match="table"):
            spread_of_runs(wrong)


@pytest.mark.parametrize("change", [
    {"cost_other": -1.0}, {"cost_other": -np.inf}, {"cost_reference": -1.0, "cost_other": -1.0}, {"cost_reference": 1.7976931348623157e308,
     "cost_other": np.inf}, {"cost_floor": np.nan}, {"cost_floor": -1.0}, {"size": [np.inf, 1.0], "other": [1e40, 1.0]},
    {"size": 1e6, "other": [0.4001, 1.0], "spread": [0.0, 0.0]}, {"size": np.nan}, {"size": -1.0}, {"spread": [-0.2, 0.14]},
    {"spread": [0.01, np.inf]}, {"spread": [1e300, 0.1], "other": [9.0, 1.0]}, {"spread": [np.nan, 0.1]}, {"other": [np.nan, 1.0]},
    {"other": [0.4, np.inf]}, {"other": [0.4 + 0.01j, 1.0]}, {"other": ["0.4", "1.0"]},
    {"reference": [2 ** 53, 1], "other": [2 ** 53 + 1, 1], "spread": [0.0, 0.0]}, {"reference": [3, 1], "other": [3.0 + 1e-12, 1.0]},
])
def test_input_that_cannot_be_right_is_never_the_same(change):
    case = {"reference": [0.4, 1.0], "other": [0.4, 1.0], "spread": [0.2, 0.14], "size": 1.0, **COSTS}
    assert compare_fits(**case)["same"]
    try:
        verdict = compare_fits(**{**case, **change})
    except ValueError:
        return
    assert verdict["same"] is False


@pytest.mark.parametrize("parts", [(10, 10), (7, 13), (4, 16), (7, 7, 6), (5, 5, 5, 5)])
def test_fits_that_end_in_several_places_have_no_spread(parts):
    rng = np.random.default_rng(6)
    runs = np.concatenate([4096.0 * k + rng.normal(1, 0.01, n) for k, n in enumerate(parts)])
    spread = spread_of_runs(np.c_[runs, rng.normal(0, 1, len(runs))])
    assert np.isnan(spread[0]) and np.isfinite(spread[1])
    assert not compare_fits([1.0], [1.5], spread[:1], size=1, **COSTS)["same"]
    assert np.isnan(spread_of_runs([[1.0], [1.1], [np.inf], [1.2]])[0])


def test_fits_that_end_in_one_place_keep_their_spread():
    rng = np.random.default_rng(7)
    for count in (12, 15, 20):
        assert np.isnan(spread_of_runs(rng.normal(3, 0.1, (count, 20000)))).mean() < 1e-4
        assert np.isnan(spread_of_runs(rng.standard_t(3, (count, 20000)))).mean() < 1e-4
    assert spread_of_runs(np.ones((12, 1)))[0] == 0.0


def test_the_spread_from_the_jacobian_is_that_of_many_runs():
    rng = np.random.default_rng(0)
    x = np.linspace(0, 1, 50)
    jacobian = np.c_[np.ones(50), x, 1e6 * x ** 2]
    truth = jacobian @ [1.0, 2.0, 3e-6]
    fits, spreads = [], []
    for _ in range(400):
        y = truth + rng.normal(0, 0.1, 50)
        answer = np.linalg.lstsq(jacobian, y, rcond=None)[0]
        fits.append(answer)
        spreads.append(spread_from_jacobian(jacobian, jacobian @ answer - y))
    np.testing.assert_allclose(np.mean(spreads, 0), spread_of_runs(fits), rtol=0.15)
    assert np.isnan(spread_from_jacobian(np.c_[x, 2 * x], x)).all()


@pytest.mark.parametrize("bad", [0.0, 0.3])
def test_pose_graphs_from_the_native_residuals_agree(monkeypatch, bad):
    pytest.importorskip("fullseye_native")
    for seed in range(3):
        rng = np.random.default_rng(seed)
        poses = np.c_[rng.normal(0, 0.5, (9, 3)), rng.normal(0, 3, (9, 3))]
        poses[0] = 0
        clean = [(i, j, *pose_graph.relative_pose(poses[i], poses[j])) for i, j in [(k, k + 1) for k in range(8)] + [(0, 8), (2, 6)]]
        wrong = rng.random(len(clean)) < bad

        def fit(noise):
            r = np.random.default_rng(100 + noise)
            edges = [(i, j, np.asarray(a) + r.normal(0, 0.01, 3) + 0.3 * w, np.asarray(b) + r.normal(0, 0.02, 3) + w, 1.0, 2.0)
                     for (i, j, a, b), w in zip(clean, wrong)]
            found = pose_graph.optimize_pose_graph(poses + 0.02 * (np.arange(9) > 0)[:, None], edges)
            return np.ravel(found["poses"][1:]), found["cost"]
        monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "python")
        reference, cost = fit(0)
        monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", "auto")
        native_filters.clear_native_routes()
        other, cost_other = fit(0)
        if native_filters.native_routes()[-1]["route"] != "native":
            pytest.skip("the core has no such kernel")
        spread = spread_of_runs([fit(k)[0] for k in range(1, 16)])
        verdict = compare_fits(reference, other, spread, size=3, cost_reference=cost, cost_other=cost_other, cost_floor=1e-20)
        assert verdict["same"], verdict
        moved = reference.copy()
        moved[-1] += 0.01 * spread[-1]
        assert not compare_fits(reference, moved, spread, size=3, cost_reference=cost, cost_other=cost, cost_floor=1e-20)["same"]


def test_pose_graph_edges_keep_their_python_meaning(monkeypatch):
    """Negative numbers, a generator, no edge, half a turn and wrong input: the answer or the error of Python."""
    poses = np.random.default_rng(1).normal(0, 0.4, (5, 6))
    edge = (0, 1, np.zeros(3), np.ones(3))
    half = np.zeros((5, 6))
    half[1, 0] = np.pi
    cases = [(poses, [edge, (-1, 2, np.ones(3), np.ones(3), 2.0)]), (poses, []), (half, [edge] * 3), (poses, [(0, 9, *edge[2:])] * 3),
             (poses, [(0, 1, np.zeros(2), np.ones(3))] * 3), (poses, [(0, 1, np.zeros(3), [np.nan, 0, 0])] * 3)]
    for p, edges in cases:
        answers = []
        for backend in ("python", "auto"):
            monkeypatch.setenv("FULLSEYE_KERNELS_BACKEND", backend)
            try:
                answers.append(pose_graph.pose_graph_residuals(p, (e for e in edges)))
            except Exception as error:  # noqa: BLE001 - the same refusal is the answer
                answers.append((type(error), str(error)))
        if isinstance(answers[0], tuple):
            assert answers[0] == answers[1]
        else:
            np.testing.assert_allclose(answers[1], answers[0], rtol=2.3e-10, atol=2.3e-10)


@pytest.mark.parametrize("size", [1.0, 1e12, 1e161, 1e167])
@pytest.mark.parametrize("floor", [np.inf, np.nan])
def test_a_floor_that_is_not_finite_is_refused(size, floor):
    """Above 1e163 the square of the size overflows, and an infinite floor passed any cost."""
    kw = dict(size=size, cost_reference=1e299, cost_other=2e299)
    with pytest.raises(ValueError, match="cost_floor"):
        compare_fits(np.array([size]), np.array([size]), np.array([0.0]), cost_floor=floor, **kw)
    assert not compare_fits(np.array([size]), np.array([size]), np.array([0.0]), cost_floor=0.0, **kw)["same"]
