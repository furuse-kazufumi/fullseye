"""MCP: ray_fan returns its documented NaN rows, and coating / aim take the forms the ops take (review 077)."""
import json

import numpy as np
import pytest

import fullseye.mcp.server as server
import raytrace as RT
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.handles import HandleStore
from fullseye.mcp.opworker import decode_tree, encode_tree
from fullseye.mcp.server import call_tool


@pytest.fixture(scope="module")
def env():
    cat, store = Catalog.load(), HandleStore(roots=[])
    r = call_tool("fullseye_apply", {"op": "lens_system"}, cat, store)
    return cat, store, r["structuredContent"]["stages"][0]["value_handle"]


def _apply(env, op, params, handle=True):
    cat, store, h = env
    args = {"op": op, "params": params}
    if handle:
        args["handle"] = h
    return call_tool("fullseye_apply", args, cat, store)


@pytest.mark.parametrize("params", [{"field": 5.0}, {"field": 5.0, "aim": "paraxial"}])
def test_an_off_axis_ray_fan_is_returned_with_its_vignetted_rows_as_null(env, params):
    direct = RT.ray_fan(RT.lens_system(), field=5.0)
    assert np.isnan(direct).any()                                   # the op's own documented NaN
    r = _apply(env, "ray_fan", params)
    sc = r["structuredContent"]                                     # JSON-encodable, not omitted
    json.dumps(sc, allow_nan=False)
    st = sc["stages"][0]
    assert st["status"] == "ok"
    got = np.array([[np.nan if v is None else v for v in row] for row in st["value"]], float)
    assert np.array_equal(np.isnan(got), np.isnan(direct))
    assert np.allclose(got[~np.isnan(got)], direct[~np.isnan(direct)])
    assert "null" in r["content"][0]["text"] and "nan" not in r["content"][0]["text"].split("values")[0]


def test_an_on_axis_ray_fan_is_unchanged(env):
    st = _apply(env, "ray_fan", {})["structuredContent"]["stages"][0]
    assert st["status"] == "ok" and "value_null" not in st
    assert np.allclose(np.array(st["value"], float), RT.ray_fan(RT.lens_system()))


def test_aim_refuses_a_name_the_op_does_not_take(env):
    sc = _apply(env, "ray_fan", {"aim": "sideways"})["structuredContent"]
    assert sc.get("valid") is False and "paraxial" in sc["errors"][0]["detail"]


@pytest.mark.parametrize("coating", ["MGF2", [["MGF2", 100.0]], [["MGF2", 100.0], ["TIO2", 50.0]], {"R": 0.5},
                                     {"quarter_wave": "MGF2", "design_wavelength_um": 0.55}, "bare", None])
def test_surface_reflectance_takes_every_coating_form_of_the_op(env, coating):
    import raytrace3d as R3
    st = _apply(env, "surface_reflectance", {"coating": coating}, handle=False)["structuredContent"]["stages"][0]
    assert st["status"] == "ok"
    want = R3.surface_reflectance(coating=[tuple(l) for l in coating] if isinstance(coating, list) else coating)
    assert st["value"]["R"] == pytest.approx(want["R"], rel=1e-12, abs=1e-15)


@pytest.mark.parametrize("coating", [7.0, [["MGF2", -1.0]], [["MGF2"]], {"R": 1.5}, {"T": 0.5}])
def test_a_wrong_coating_is_refused_with_the_forms_the_op_takes(env, coating):
    sc = _apply(env, "surface_reflectance", {"coating": coating}, handle=False)["structuredContent"]
    assert sc.get("valid") is False
    detail = sc["errors"][0]["detail"]
    assert "material name" in detail and "layer list" in detail and "finite number" not in detail


def test_ghost_analysis_takes_coatings_per_record(env):
    st = _apply(env, "ghost_analysis", {"coatings": {"0": "MGF2", "1": [["MGF2", 100.0]]}})["structuredContent"]
    assert st["stages"][0]["status"] == "ok"


@pytest.mark.parametrize("aim", ["s" * 100_000, [0.0] * 4096, 10 ** 400], ids=["text", "list", "integer"])
def test_a_refused_aim_is_not_echoed_at_full_length(env, aim):
    sc = _apply(env, "ray_fan", {"aim": aim})["structuredContent"]
    detail = sc["errors"][0]["detail"]
    assert sc.get("valid") is False and "paraxial" in detail and len(detail) < 200


@pytest.mark.parametrize("coating", [{"R": 10 ** 400}, [["MGF2", 10 ** 400]],
                                     {"quarter_wave": "MGF2", "design_wavelength_um": 10 ** 400}],
                         ids=["reflectance", "thickness", "wavelength"])
def test_a_huge_integer_in_a_coating_is_refused_without_an_overflow(env, coating):
    sc = _apply(env, "surface_reflectance", {"coating": coating}, handle=False)["structuredContent"]
    assert sc.get("valid") is False and "layer list" in sc["errors"][0]["detail"]


NAN, INF = float("nan"), float("inf")


@pytest.mark.parametrize("value", [np.float64(NAN), np.float64(INF), np.float64(-INF), np.float64(1.5), NAN, INF, 1.5,
                                   np.complex128(complex(1.5, NAN)), complex(0.5, -INF), np.float32(NAN)], ids=repr)
def test_every_scalar_survives_the_worker_boundary(tmp_path, value):
    """np.float64 / np.complex128 are Python floats / complexes whose repr is not a number under numpy 2."""
    node = json.loads(json.dumps(encode_tree({"v": value}, str(tmp_path)), allow_nan=False))
    np.testing.assert_equal(decode_tree(node, str(tmp_path))["v"], value)


@pytest.mark.parametrize("coatings", [{"R": 1}, {"0": {"R": 1}}])
def test_a_perfect_mirror_coating_gives_the_table_with_its_undefined_ratios_as_null(env, coatings):
    r = _apply(env, "ghost_analysis", {"coatings": coatings})
    st = r["structuredContent"]["stages"][0]
    json.dumps(r["structuredContent"], allow_nan=False)
    assert st["status"] == "ok"
    assert st["value"]["ghosts"][0]["energy_ratio"] is None and "energy_ratio" in st["non_finite"]
    assert st["value"]["ghosts"][0]["R_i"] == 1.0


def _with_result(monkeypatch, env, op, payload):
    """The answer the client gets when the worker returns *payload* for *op*."""
    real = server._run_isolated_stage

    def fake(edge, args, params, **context):
        value, info = real(edge, args, params, **context)
        return (payload if edge["op"] == op else value), info
    monkeypatch.setattr(server, "_run_isolated_stage", fake)
    r = _apply(env, op, {})
    json.dumps(r["structuredContent"], allow_nan=False)
    return r, r["structuredContent"]["stages"][0]


@pytest.mark.parametrize("rows, only_nan", [([[0.0, NAN], [2.0, 3.0]], True), ([[NAN, NAN], [NAN, NAN]], True),
                                            ([[0.0, INF], [2.0, 3.0]], False), ([[0.0, -INF], [2.0, 3.0]], False),
                                            ([[NAN, INF], [2.0, 3.0]], False)],
                         ids=["nan", "all-nan", "inf", "minus-inf", "nan-and-inf"])
@pytest.mark.parametrize("op", ["ray_fan", "spot_diagram"])
def test_nan_passes_only_for_the_op_that_documents_it_and_infinity_never(monkeypatch, env, op, rows, only_nan):
    _, st = _with_result(monkeypatch, env, op, np.array(rows))
    if op == "ray_fan" and only_nan:
        assert st["status"] == "ok" and "NaN" in st["value_null"]
        assert [[x is None for x in row] for row in st["value"]] == np.isnan(np.array(rows)).tolist()
    else:
        assert st["status"] == "failed" and st["reason"] == "invalid_output" and "value" not in st


def test_a_long_fan_does_not_announce_nulls_that_are_not_listed(env):
    text = _apply(env, "ray_fan", {"field": 5.0, "n": 200})["content"][0]["text"]
    assert "shape=[200, 2]" in text and "nonfinite=" in text
    assert "null below" not in text and "values =" not in text
    short = _apply(env, "ray_fan", {"field": 5.0})["content"][0]["text"]
    assert "(null below)" in short and "null" in short.split("values =")[1]


@pytest.mark.parametrize("coating", [True, "../x", "C:/x", [["MGF2", True]], [["../x", 1.0]], {"R": 0.5, "extra": 1}, {},
                                     {"R": True}, {"quarter_wave": "../x"}, {"0": "MGF2"},
                                     {"quarter_wave": "MGF2", "design_wavelength_um": 0.0}], ids=repr)
def test_a_hostile_or_misplaced_coating_is_refused_before_the_op_runs(env, coating):
    sc = _apply(env, "surface_reflectance", {"coating": coating}, handle=False)["structuredContent"]
    assert sc.get("valid") is False and "layer list" in sc["errors"][0]["detail"]


def test_a_record_key_must_be_a_decimal_number(env):
    sc = _apply(env, "ghost_analysis", {"coatings": {"\u00b2": "MGF2"}})["structuredContent"]
    assert sc.get("valid") is False and "record index" in sc["errors"][0]["detail"]
    import raytrace3d as R3
    with pytest.raises(ValueError, match="not a surface record index"):
        R3.ghost_analysis(R3.noncoaxial_example(), coatings={"\u00b2": "MGF2"})


def test_too_many_layers_are_refused_with_the_limit(env):
    layers = [["MGF2", 1.0]] * (server._ISOLATED_MAX_ELEMENTS + 1)
    sc = _apply(env, "surface_reflectance", {"coating": layers}, handle=False)["structuredContent"]
    assert sc.get("valid") is False
    assert "at most %d layers" % server._ISOLATED_MAX_ELEMENTS in sc["errors"][0]["detail"]
