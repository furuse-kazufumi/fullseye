"""Truth: a gauge whose +-3 sigma spread fills the tolerance uses 100 % of it; sigma from cell variances."""
import numpy as np
import pytest
import spc


@pytest.mark.parametrize("large,small,tolerance", [(2**56, 3, 30), (-2**57, 5, 50)])
def test_gauge_repeatability_is_local_to_each_cell(large, small, tolerance):
    cells = np.array([[large, large], [1, 1 + small], [-8, -8 - small]], dtype=float)
    table = {"part": np.repeat(["a", "b", "c"], 2), "operator": ["m"] * 6, "value": cells.ravel()}
    ss = spc.msa_anova_table(table)["ss"]
    gauge = spc.msa_gauge_rr(table, tolerance=tolerance)
    assert ss[3] == small**2
    assert gauge["pct_tolerance"][0] == pytest.approx(600 * (small**2 / 3)**0.5 / tolerance)
    assert np.isfinite(gauge["ndc"][0])


@pytest.mark.parametrize("datum,ticks", [
    (2.0**30, [[[4, 9, 11], [15, 19, 22]], [[30, 31, 39], [41, 42, 50]]]),
    (-(2.0**32), [[[2, 8, 13], [11, 17, 19]], [[27, 29, 37], [33, 35, 43]]]),
])
def test_gauge_anova_keeps_repeatability_and_partition_at_distant_datum(datum, ticks):
    from fractions import Fraction

    cells = np.asarray(ticks)
    unit = abs(np.spacing(datum))
    table = {"part": np.repeat(["a", "b"], 6), "operator": np.tile(np.repeat(["m", "n"], 3), 2),
             "value": datum + unit * cells.ravel()}
    ss = spc.msa_anova_table(table)["ss"] / unit**2
    repeat = sum((Fraction(v) - Fraction(int(row.sum()), len(row)))**2
                 for row in cells.reshape(-1, 3) for v in map(int, row))
    gauge = spc.msa_gauge_rr(table, tolerance=100 * unit, pool_interaction=False)
    print(ss, gauge["pct_tolerance"][0])
    assert ss[3] == pytest.approx(float(repeat), rel=1e-12, abs=0)
    assert ss[:4].sum() == pytest.approx(ss[4], rel=1e-12, abs=0)
    centered = spc.msa_gauge_rr(dict(table, value=table["value"] - datum), tolerance=100 * unit,
                                 pool_interaction=False)
    assert gauge["pct_tolerance"][0] == pytest.approx(centered["pct_tolerance"][0], rel=1e-12, abs=0)


def _table():
    # one operator: EV^2 is exactly the mean of the cell variances and there is no operator effect
    rng = np.random.default_rng(1)
    v = np.arange(10.0)[:, None] * 2 + rng.normal(0, 0.2, (10, 3))
    t = {"part": np.repeat(np.arange(10), 3), "operator": np.zeros(30, int), "value": v.ravel()}
    return t, float(np.sqrt(v.var(axis=1, ddof=1).mean()))


def test_six_sigma_fills_the_tolerance():
    t, sigma = _table()
    r = spc.msa_gauge_rr(t, tolerance=6 * sigma)
    assert r["sigma"][2] == pytest.approx(sigma, rel=1e-12)
    assert r["pct_tolerance"][0] == pytest.approx(100.0, rel=1e-12)


def test_tolerance_changes_nothing_else():
    t, _ = _table()
    a, b = spc.msa_gauge_rr(t), spc.msa_gauge_rr(t, tolerance=6.0)
    assert set(b) - set(a) == {"pct_tolerance"}
    assert all(np.array_equal(a[k], b[k]) for k in a if a[k].dtype != object and not np.isnan(a[k]).any())


AIAG = """0.29 -0.56 1.34 0.47 -0.80 0.02 0.59 -0.31 2.26 -1.36
0.41 -0.68 1.17 0.50 -0.92 -0.11 0.75 -0.20 1.99 -1.25
0.64 -0.58 1.27 0.64 -0.84 -0.21 0.66 -0.17 2.01 -1.31
0.08 -0.47 1.19 0.01 -0.56 -0.20 0.47 -0.63 1.80 -1.68
0.25 -1.22 0.94 1.03 -1.20 0.22 0.55 0.08 2.12 -1.62
0.07 -0.68 1.34 0.20 -1.28 0.06 0.83 -0.34 2.19 -1.50
0.04 -1.38 0.88 0.14 -1.46 -0.29 0.02 -0.46 1.77 -1.49
-0.11 -1.13 1.09 0.20 -1.07 -0.67 0.01 -0.56 1.45 -1.77
-0.15 -0.96 0.67 0.11 -1.45 -0.49 0.21 -0.49 1.87 -2.16"""


def test_published_example():
    # AIAG MSA data as evaluated by Statgraphics, "ANOVA Method (Gage Studies - Variables)", p. 11:
    # tolerance 10, 6 sigma, interaction kept: R&R = 18.793 % of the tolerance
    v = np.array(AIAG.split(), float)
    t = {"operator": np.repeat([0, 1, 2], 30), "part": np.tile(np.arange(10), 9), "value": v}
    r = spc.msa_gauge_rr(t, tolerance=10.0, pool_interaction=False)
    assert r["pct_tolerance"][0] == pytest.approx(18.793, abs=5e-4)

@pytest.mark.parametrize("tol, printed", [(8.0, 22.68)])
def test_second_published_example(tol, printed):
    # the same readings in Minitab's "Example of Crossed Gage R&R Study": interaction pooled, study
    # variation 6 x 0.30237 = 1.81423, tolerance 8 (the full width): %Tolerance = 22.68
    v = np.array(AIAG.split(), float)
    t = {"operator": np.repeat([0, 1, 2], 30), "part": np.tile(np.arange(10), 9), "value": v}
    r = spc.msa_gauge_rr(t, tolerance=tol, pool_alpha=0.05)
    assert r["pct_tolerance"][0] == pytest.approx(printed, abs=5e-3)

