"""UX-P1 Python API regression checks. / UX-P1 の Python API 回帰試験。"""
from __future__ import annotations

import inspect

import numpy as np
import pytest

import api
import fullseye as fs
import opassist


def _image():
    return np.zeros((16, 16), dtype=np.float64)


@pytest.mark.parametrize("call", [
    lambda: api.apply(_image(), "gausian"),
    lambda: api.run_pipeline(_image(), ["gausian"]),
    lambda: fs.op_run("gausian"),
    lambda: fs.op_assist("gausian"),
    lambda: opassist.param_spec("gausian"),
    lambda: opassist.presets("gausian"),
    lambda: opassist.accepted_sorts("gausian"),
])
def test_unknown_operator_entry_points_suggest_a_real_name(call):
    """Every Python entry point gives a usable close-name suggestion. / 全入口が近い実在名を案内する。"""
    with pytest.raises((KeyError, ValueError)) as caught:
        call()
    assert "did you mean" in str(caught.value)
    assert "gaussian" in str(caught.value)


def test_find_and_search_keep_near_names_in_the_result_shape():
    """Zero textual hits retain a nearest operator row/field. / 0 件でも近い op 名を返す。"""
    found = fs.op_find("gausian")
    assert found and any(row.get("op") == "gaussian" and row.get("near") for row in found)
    searched = fs.search_ops("gausian")
    assert searched["ok"] is False and "gaussian" in searched["near"]


def test_registry_namespace_matches_apply_and_help_explains_knobs():
    """The namespace mirrors apply's positional knobs and documents both. / op 名前空間を apply と揃える。"""
    image = _image()
    assert np.array_equal(fs.op.gaussian(image, 0.3), fs.apply(image, "gaussian", 0.3))
    assert str(inspect.signature(fs.op.gaussian)) == "(image, a=0.5, b=0.5, **kw)"
    assert "a:" in (fs.op.gaussian.__doc__ or "")
    assert "b:" in (fs.op.gaussian.__doc__ or "")


def test_namespace_errors_only_recommend_existing_doors():
    """Namespace errors name an existing tier or search path. / 名前空間エラーは実在入口だけを案内する。"""
    with pytest.raises(AttributeError, match="typed-ledger") as op_error:
        _ = fs.op.link_edges
    assert "fullseye.ledger.link_edges" in str(op_error.value)
    with pytest.raises(AttributeError, match="did you mean") as ledger_error:
        _ = fs.ledger.link_edge
    assert "fullseye.op.link_edge" not in str(ledger_error.value)


@pytest.mark.parametrize("stages", [
    ["gaussian", "sobl_amp"],
    ["gaussian", ("sobel_amp", "x")],
    ["gaussian", ("sobel_amp", float("nan"))],
])
def test_pipeline_errors_use_one_based_stage_numbers(stages):
    """The second broken stage is always reported as stage 2. / 2 段目は常に stage 2 と表示する。"""
    with pytest.raises((KeyError, TypeError, ValueError)) as caught:
        api.run_pipeline(_image(), stages)
    message = str(caught.value)
    assert "stage 2" in message
    assert "stage 1" not in message


def test_key_error_messages_are_not_quoted_and_keep_keyerror_compatibility(monkeypatch):
    """Unknown and missing-backend errors remain KeyErrors with readable text. / KeyError 互換を保つ。"""
    with pytest.raises(KeyError) as unknown:
        api.apply(_image(), "gausian")
    assert type(unknown.value).__module__ == "fullseye"
    assert not str(unknown.value).startswith("'") and not str(unknown.value).endswith("'")

    monkeypatch.setattr(api, "_shipped_index", lambda: {
        "fake_backend_op": {"tier": "registry", "module": "backends", "requires": ["__ux_p1_missing__"]}
    })
    with pytest.raises(KeyError) as missing:
        api.apply(_image(), "fake_backend_op")
    assert type(missing.value).__module__ == "fullseye"
    assert not str(missing.value).startswith("'") and not str(missing.value).endswith("'")

