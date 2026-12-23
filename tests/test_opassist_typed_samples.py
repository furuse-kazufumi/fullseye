# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""必須引数の型と見本 / Required parameter kinds and samples."""

import inspect
import json
from pathlib import Path

import numpy as np
import pytest

import opassist


def _required_strings():
    for op in opassist.known_ops():
        fn = opassist._ledger_entry(op)[1]["func"]
        try:
            sig = inspect.signature(fn)
        except (TypeError, ValueError):
            continue
        names = [s["name"] for s in opassist.param_spec(op)
                 if s["required"] and s["kind"] != "data"
                 and sig.parameters[s["name"]].annotation in (str, "str")]
        if names:
            yield op, fn, names


def test_shipped_cards_label_required_string_parameters_as_text():
    path = Path(__file__).resolve().parents[1] / "fullseye/data/OP_CARDS.json"
    cards = {card["name"]: card["call"] for card in json.loads(path.read_text(encoding="utf-8"))["ops"]}
    assert "feature=<text>" in cards["blob_select"]
    assert "kind=<text>" in cards["sign_image"]
    assert "name=<text>" in cards["load_asset"]
    assert "digits=<text>" in cards["ean_check_digit"]
    assert "maker=<text>" in cards["register_light"] and "model=<text>" in cards["register_light"]
    assert "n=<int>" in cards["low_discrepancy"]
    assert "bp=<mapping>" in cards["bounce"]
    bad = [(op, name) for op, _, names in _required_strings() for name in names
           if "%s=<number>" % name in cards.get(op, "")]
    assert not bad, bad


@pytest.mark.parametrize(("op", "fn", "names"), list(_required_strings()), ids=lambda v: v if isinstance(v, str) else None)
def test_required_string_samples_run_or_omit_unknown_values(op, fn, names, monkeypatch):
    import optscene

    args, kwargs = opassist.sample_input(op)
    for name in names:
        assert name not in kwargs or isinstance(kwargs[name], str), (op, name, kwargs)
    if all(name in kwargs for name in names):
        if op == "register_light":
            monkeypatch.setattr(optscene, "_LIGHT_CATALOG", optscene._LIGHT_CATALOG.copy())
            assert fn(*args, **kwargs) == "1.0 1.0"
        else:
            fn(*args, **kwargs)


def test_required_text_sample_uses_a_known_choice_and_omits_an_unknown_value():
    from blob2d import FEATURE_KEYS, blob_select

    args, kwargs = opassist.sample_input("blob_select")
    assert kwargs["feature"] == FEATURE_KEYS[0]
    np.testing.assert_array_equal(blob_select(*args, **kwargs) > 0, args[0] >= 2)
    assert "digits" not in opassist.sample_input("ean_check_digit")[1]
