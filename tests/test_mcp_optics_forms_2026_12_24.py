"""MCP: ray_fan returns its documented NaN rows, and coating / aim take the forms the ops take (review 077)."""
import json

import numpy as np
import pytest

import raytrace as RT
from fullseye.mcp.catalog import Catalog
from fullseye.mcp.handles import HandleStore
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
