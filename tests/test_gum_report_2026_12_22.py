# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""``gum_report``: GUM(JCGM 100:2008)7.2 の報告の形(2026-12-22)。

真値は GUM 7.2.2 と 7.2.4 の例(m_S = 100,021 47 g、u_c = 0,35 mg、k = 2,26、ν = 9、U = 0,79 mg)を手で写した
文字列。数の計算は ``gum_expanded`` の物を使い、ここは丸めと文だけを見る。
"""
import math
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import opsspc  # noqa: E402
import spc  # noqa: E402


def _exp(uc, k, level=0.95, dof=9.0, **extra):
    d = {"u_combined": np.array([uc]), "coverage_factor": np.array([k]), "expanded": np.array([k * uc]),
         "level": np.array([level]), "dof_used": np.array([dof])}
    d.update({key: np.array([v]) for key, v in extra.items()})
    return d


def test_the_gum_7_2_example():
    r = spc.gum_report(_exp(0.00035, 2.26), estimate=100.02147, unit="g", name="m_S")
    assert r["text"].startswith("m_S = (100.02147 ± 0.00079) g, ")            # 7.2.4 の形
    assert "u_c = 0.00035 g" in r["text"] and "k = 2.26" in r["text"]
    assert "t-distribution for 9 degrees of freedom" in r["text"]
    assert "level of confidence of approximately 95 percent" in r["text"]
    assert r["concise"] == "m_S = 100.02147(35) g"                             # 7.2.2 の 2 つ目の形
    assert (r["y"], r["U"], r["u_c"], r["k"], r["distribution"]) == ("100.02147", "0.00079", "0.00035", "2.26", "t")


def test_two_significant_digits_and_y_follows_U():
    r = spc.gum_report(_exp(1234.0, 2.0, level=0.9545, dof=math.inf), estimate=987654.0, unit="N")
    assert (r["U"], r["u_c"], r["y"]) == ("2500", "1200", "987700")
    assert "normal distribution" in r["text"] and r["distribution"] == "normal"
    r1 = spc.gum_report(_exp(0.0123, 2.0), estimate=1.0, digits=1)
    assert (r1["U"], r1["y"]) == ("0.02", "1.00")


def test_round_up_option_and_carry():
    r = spc.gum_report(_exp(0.0491, 2.0), estimate=3.0, round_up=True)    # U = 0.0982 → 0.099、u_c 0.0491 → 0.050
    assert (r["U"], r["u_c"]) == ("0.099", "0.050")
    r2 = spc.gum_report(_exp(0.4975, 2.0), estimate=3.0, round_up=True)   # U = 0.995 → 1.0(桁が上がる)
    assert r2["U"] == "1.0" and r2["y"] == "3.0"


def test_estimate_from_the_interval_of_gum_expanded():
    r = spc.gum_report(_exp(0.5, 2.0, low=9.0, high=11.0))
    assert r["y"] == "10.0"


def test_with_gum_expanded_end_to_end():
    pytest.importorskip("scipy.stats")
    table = {"u": np.array([0.3, 0.4]), "sensitivity": np.array([1.0, 1.0]), "dof": np.array([np.inf, np.inf])}
    e = spc.gum_expanded(table, estimate=5.0)
    r = spc.gum_report(e, unit="um")
    assert r["u_c"] == "0.50" and r["k"] == "1.96" and r["U"] == "0.98" and r["y"] == "5.00"


@pytest.mark.parametrize("kw", [
    {"expanded": {}},
    {"expanded": _exp(0.1, 2.0), "estimate": None},
    {"expanded": _exp(0.1, 2.0), "estimate": float("nan")},
    {"expanded": _exp(0.1, 2.0), "estimate": 1.0, "digits": 0},
    {"expanded": _exp(0.1, 2.0), "estimate": 1.0, "digits": True},
    {"expanded": dict(_exp(0.1, 2.0), expanded=np.array([0.3])), "estimate": 1.0},   # U ≠ k u_c
    {"expanded": _exp(-0.1, 2.0), "estimate": 1.0},
    {"expanded": _exp(0.1, 2.0), "estimate": 1.0, "name": ""},
])
def test_bad_inputs_are_refused(kw):
    with pytest.raises(ValueError):
        spc.gum_report(**kw)


def test_registered():
    assert "gum_report" in opsspc.list_ops("uncertainty") and "gum_report" in spc._registry()
