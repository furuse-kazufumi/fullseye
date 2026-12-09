"""Regression: guessed short names get a helpful AttributeError, never an alias (N223)."""
from __future__ import annotations

from difflib import SequenceMatcher

import pytest

import api
import fullseye
from fullseye.opsearch import NAME_HINT_CUTOFF


@pytest.mark.parametrize("name,real", [
    ("Engine", "FullseyeEngine"),
    ("Graph", "FullseyeGraph"),
    ("op_info", "op_assist"),
    ("op_info", "op_find"),
    ("get_op", "find_op"),
])
def test_guessed_name_points_at_the_real_one(name, real):
    with pytest.raises(AttributeError) as ei:
        getattr(fullseye, name)
    msg = str(ei.value)
    assert "module 'fullseye' has no attribute '%s'" % name in msg
    assert "did you mean" in msg and real in msg


@pytest.mark.parametrize("name", ["Engine", "Graph", "op_info", "DAG"])
def test_no_alias_hasattr_stays_false(name):
    assert not hasattr(fullseye, name)
    assert name not in fullseye.__all__


def test_real_names_exist():
    for n in ("FullseyeEngine", "FullseyeGraph", "op_assist", "op_find", "find_op", "list_ops"):
        assert hasattr(fullseye, n), n


def test_unrelated_typo_is_plain_attribute_error():
    name = "banana_widget_zeppelin"
    assert api.near_op_names(name) == []
    with pytest.raises(AttributeError) as ei:
        getattr(fullseye, name)
    assert str(ei.value) == "module 'fullseye' has no attribute 'banana_widget_zeppelin'"


def test_real_operator_typo_lists_only_candidates_above_the_shared_threshold():
    name = "gauss_filtr"
    candidates = api.near_op_names(name)
    assert candidates == ["gauss_filter", "std_filter", "max_filter"]
    assert all(SequenceMatcher(None, candidate, name).ratio() >= NAME_HINT_CUTOFF
               for candidate in candidates)
    with pytest.raises(AttributeError) as ei:
        getattr(fullseye, name)
    assert "did you mean 'gauss_filter', 'std_filter', 'max_filter'?" in str(ei.value)


def test_star_import_unaffected():
    ns: dict = {}
    exec("from fullseye import *", ns)
    assert "FullseyeEngine" in ns and "Engine" not in ns
