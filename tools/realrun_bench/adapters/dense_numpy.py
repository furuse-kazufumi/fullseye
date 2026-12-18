# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Adapter: the dense numpy reference itself (the baseline every result is checked against).

Also the smallest complete example of the adapter interface (see README.md)."""
import numpy as np

import rrb_exchange as X
import rrb_reference as REF

name = "dense_numpy"
threaded = False


def describe():
    return "dense numpy reference (rrb_reference), numpy %s" % np.__version__


def supports(case):
    return True


def prepare(case, inputs):
    if case.family == "convert" and case.op == "runs_to_dense":
        return inputs.runs_a
    if case.family == "grey":
        return (inputs.values, inputs.domain)
    return (inputs.a, inputs.b)


def run(p, case):
    if case.family == "binary":
        return REF.binary_op(p[0], case.op, case.params["se"], case.params["r"])
    if case.family == "setop":
        return REF.setop(p[0], p[1], case.op)
    if case.family == "grey":
        return REF.grey(p[0], p[1], case.params["r"], case.op == "erode")
    if case.op == "dense_to_runs":
        return X.from_dense(p[0])
    return X.to_dense(p)


def to_dense(result, case):
    if isinstance(result, X.Runs):
        return X.to_dense(result)
    return result
