"""W0a の規約と失敗条件。Behavioral contracts and failure conditions for W0a."""

from concurrent.futures import ProcessPoolExecutor
import json
import math
from multiprocessing import get_context
from pathlib import Path
import pickle
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_data_kind_names_and_future_clipping():
    from fullseye.data_kinds import DATA_KINDS, input_kind_names, resolve_kind

    assert resolve_kind("feature").name == "number"
    assert resolve_kind("color").name == resolve_kind("rgb").name == "colorimage"
    assert resolve_kind("seq<image>").name == resolve_kind("images").name == "image_set"
    assert resolve_kind("rle_region").name == "volregion"
    assert input_kind_names("voxel") == ("volume", "fvolume")
    assert resolve_kind("labels", ndim=1).name == "labels1d"
    assert resolve_kind("labels", ndim=2).name == resolve_kind("labels2d").name == "labelimage"
    assert resolve_kind("labels", ndim=3).name == "labelvolume"
    with pytest.raises(ValueError, match="requires ndim"):
        resolve_kind("labels")
    assert resolve_kind("depthcode").provisional
    assert resolve_kind("real").name == "fimage"
    assert resolve_kind("complex").name == "cimage"
    assert resolve_kind("depth").name == "depth"
    assert {name for name, row in DATA_KINDS.items() if row.clip_between_stages_2_0} == {"image"}


def test_border_translation_and_legacy_knob():
    import ops
    from scipy import ndimage
    from fullseye.conventions.border import BORDER_MODES, border_from_knob, fs_border

    edges = (0, 0.5, 2 / 3, 5 / 6, 1)
    outside = [np.nextafter(edge, direction) for edge in edges for direction in (-np.inf, np.inf)]
    for knob in [*np.linspace(0, 1, 1001), *edges, *outside]:
        assert border_from_knob(knob) == ops._border(knob)
    assert fs_border("reflect", "numpy") == "symmetric"
    assert fs_border("mirror", "torch") == "reflect"
    assert fs_border("nearest", "scipy") == "nearest"
    assert {"background", "unbounded", "ignore"} <= BORDER_MODES
    for mode in ("wrap", "constant"):
        grid_mode = fs_border(mode, "scipy", interpolating=True)
        assert grid_mode == f"grid-{mode}"
        image = np.array([2.0, 4.0, 6.0])
        assert ndimage.shift(image, 0.5, order=1, mode=grid_mode)[0] != ndimage.shift(
            image, 0.5, order=1, mode=mode
        )[0]
    with pytest.raises(ValueError, match="does not support"):
        fs_border("unbounded", "numpy")


def test_geometry_signed_angles_and_anchor():
    from fullseye.conventions.geometry import AXES, Geometry, anchor, ccw_angle

    assert AXES == {"rc", "uv", "xyz"}
    assert Geometry("uv", "screen_ccw").angle_ref == "screen_ccw"
    assert anchor(4, 7) == (1.5, 3)
    assert ccw_angle(-1, math.sqrt(3)) == pytest.approx(math.pi / 6)
    assert ccw_angle(1, math.sqrt(3)) == pytest.approx(-math.pi / 6)
    assert ccw_angle(0, -1) == math.pi
    assert ccw_angle(1, 0, axial=True) == math.pi / 2
    with pytest.raises(ValueError, match="nonzero"):
        ccw_angle(0, 0)


def test_angle_1x_restores_operator_intervals_and_version(monkeypatch):
    import fullseye
    from fullseye.conventions import angle_1x, geometry

    row = getattr(geometry, "LegacyAngle", SimpleNamespace)
    common = {"changed_in": (1, 3, 5), "clockwise": True}
    monkeypatch.setattr(geometry, "_LEGACY_ANGLES", {
        "axial": row(**common, unit="deg", lower=0, upper=180),
        "direction": row(**common, unit="deg", lower=0, upper=360),
        "normalized": row(**common, unit="normalized", lower=0, upper=1, normalization_rad=math.pi),
        "signed": row(**common, unit="deg", lower=-90, upper=90, upper_closed=True),
    }, raising=False)
    values = np.array([0, math.pi / 2, -math.pi / 2, math.pi])
    monkeypatch.setattr(fullseye, "__version__", "1.3.4")
    assert angle_1x(values, "axial") is values
    monkeypatch.setattr(fullseye, "__version__", "1.3.5")
    assert angle_1x(math.pi / 6, "axial") == 150
    np.testing.assert_array_equal(angle_1x(values, "axial"), [0, 90, 90, 0])
    np.testing.assert_array_equal(angle_1x(values, "direction"), [0, 270, 90, 180])
    np.testing.assert_array_equal(angle_1x(values, "normalized"), [0, 0.5, 0.5, 0])
    assert angle_1x(math.pi / 2, "signed") == 90
    assert 0 <= angle_1x(math.ulp(0.0), "direction") < 360


def test_angle_1x_refuses_an_unregistered_operator():
    from fullseye.conventions import angle_1x

    with pytest.raises(ValueError, match="no legacy angle convention"):
        angle_1x(0, "unregistered")


def test_named_results_and_legacy_tuple_identity():
    from dataclasses import FrozenInstanceError
    from fullseye.compat import as_tuple
    from fullseye.conventions.results import MatchResult

    result = MatchResult(found=True, row=-2.5, col=4.25, score=0.85)
    original = (True, -2.5, 4.25, 0.85)
    assert as_tuple(original) is original
    assert as_tuple(result) == original
    assert result.to_dict() == dict(found=True, row=-2.5, col=4.25, score=0.85)
    with pytest.raises(TypeError):
        tuple(result)
    with pytest.raises(FrozenInstanceError):
        result.row = 0
    absent = MatchResult(found=False, row=math.nan, col=math.nan, score=math.nan)
    assert absent.nan_fields == {"row", "col", "score"} and math.isnan(absent.score)
    with pytest.raises(ValueError, match="NaN coordinates"):
        MatchResult(found=False, row=0, col=-1, score=0)


def test_parameter_contract():
    from fullseye.conventions.errors import ParamError
    from fullseye.conventions.params import UNIT_SUFFIXES, connectivity, reject_unknown_kwargs

    assert [UNIT_SUFFIXES[key] for key in ("pixel", "radian", "degree", "cycles_per_pixel", "count")] == [
        "_px", "_rad", "_deg", "_cpx", "",
    ]
    with pytest.raises(ParamError, match="typo"):
        reject_unknown_kwargs({"typo": 1}, {"radius_px"})
    assert connectivity(np.int64(4)) == 4 and connectivity(8) == 8
    with pytest.raises(ParamError, match="4 or 8"):
        connectivity(4.0)


@pytest.mark.parametrize("error_type", [ValueError, np.linalg.LinAlgError])
def test_wrapped_error_preserves_catch_and_cause(error_type):
    from fullseye.conventions.errors import ContractError, FsInternalError, KindError, wrap_internal

    assert issubclass(KindError, ContractError) and issubclass(KindError, TypeError)
    original = error_type("singular")
    with pytest.raises(error_type, match="singular") as caught:
        wrap_internal(original, "solve")
    assert isinstance(caught.value, FsInternalError) and caught.value.__cause__ is original
    assert caught.value.__notes__ == ["Fullseye operator: solve"]


def test_convention_parameter_errors_use_the_public_catch_type():
    import fullseye
    from fullseye.conventions.params import reject_unknown_kwargs

    with pytest.raises(fullseye.ParamError, match="unknown keyword"):
        reject_unknown_kwargs({"radius": 2}, {"radius_px"})


def _raise_wrapped_builtin(exc_type, args, kwargs):
    from fullseye.conventions.errors import wrap_internal

    wrap_internal(exc_type(*args, **kwargs), "load")


@pytest.fixture(scope="module")
def exception_pool():
    with ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")) as pool:
        yield pool


@pytest.mark.parametrize("exc_type,args,kwargs,fields", [
    (ImportError, ("missing",), {"name": "torch", "path": "backend"}, ("name", "path")),
    (ModuleNotFoundError, ("missing",), {"name": "kornia"}, ("name", "path")),
    (AttributeError, ("no field",), {"name": "shape", "obj": 3}, ("name", "obj")),
    (NameError, ("undefined",), {"name": "image"}, ("name",)),
    (StopIteration, (5,), {}, ("value",)),
    (SystemExit, (3,), {}, ("code",)),
    (KeyboardInterrupt, (), {}, ()),
    (UnicodeDecodeError, ("utf-8", b"\xff", 0, 1, "invalid byte"), {},
     ("encoding", "object", "start", "end", "reason")),
    (SyntaxError, ("bad", ("input.py", 3, 4, "x=", 3, 5)), {},
     ("msg", "filename", "lineno", "offset", "text", "end_lineno", "end_offset")),
    (ValueError, ("invalid",), {}, ()),
    (np.linalg.LinAlgError, ("singular",), {}, ()),
])
def test_wrapped_exception_fields_and_transport(exception_pool, exc_type, args, kwargs, fields):
    original = exc_type(*args, **kwargs)

    def check(exc):
        assert exc.args == original.args
        assert str(exc) == str(original)
        assert exc.__notes__ == ["Fullseye operator: load"]
        assert [getattr(exc, name) for name in fields] == [getattr(original, name) for name in fields]

    with pytest.raises(exc_type) as local:
        _raise_wrapped_builtin(exc_type, args, kwargs)
    check(local.value)
    assert isinstance(local.value, Exception) is isinstance(original, Exception)
    restored = pickle.loads(pickle.dumps(local.value))
    assert type(restored) is exc_type
    check(restored)
    with pytest.raises(exc_type) as remote:
        exception_pool.submit(_raise_wrapped_builtin, exc_type, args, kwargs).result(timeout=20)
    assert type(remote.value) is exc_type
    check(remote.value)


def test_exception_layout_conflict_uses_note():
    from fullseye.conventions.errors import wrap_internal

    original = OSError(2, "missing", "input")
    with pytest.raises(OSError) as caught:
        wrap_internal(original, "open_image")
    assert caught.value is original and original.__notes__ == ["Fullseye operator: open_image"]


def test_dtype_storage_and_source_type():
    from fullseye.conventions.dtypes import SOURCE_TYPE, fimage_dtype, is_bool, is_float, is_integer

    assert is_integer(np.uint8) and not is_integer(np.bool_)
    assert is_bool(np.bool_) and is_float(np.float32) and not is_float(np.complex64)
    assert fimage_dtype() == np.dtype("float64")
    assert fimage_dtype("float32") == np.dtype("float32")
    assert SOURCE_TYPE == "source_type"
    with pytest.raises(TypeError, match="storage dtype"):
        fimage_dtype(np.int32)


def test_legacy_seed_range_and_warning_predicate():
    from fullseye.conventions.rng import check_seed, make_rng, seed_issue

    for seed in (0, np.int64(7), 2**128 + 7):
        assert check_seed(seed) == seed and type(check_seed(seed)) is int
        assert seed_issue(seed) is None
        np.testing.assert_array_equal(make_rng(seed).integers(100, size=4),
                                      np.random.default_rng(seed).integers(100, size=4))
    for seed, reason in ((None, "explicit"), (-1, "non-negative"), (2.1, "integer"),
                         (True, "boolean"), (np.bool_(False), "boolean")):
        assert reason in seed_issue(seed)
        with pytest.raises((TypeError, ValueError), match=reason):
            check_seed(seed)


def test_knob_table_maps_and_checks_input(tmp_path):
    from fullseye.conventions.knobmap import KNOBMAP, load_knobmap

    assert dict(KNOBMAP) == {}
    file = tmp_path / "knobs.json"
    row = dict(knob="a", parameter="radius_px", start=1, span=3, rounding="floor", rounding_at="total")
    file.write_text(json.dumps({"registry:demo": [row]}), encoding="utf-8")
    mapping, = load_knobmap(file)["registry:demo"]
    assert [mapping.value(position) for position in (0, 0.5, 1)] == [1, 2, 4]
    with pytest.raises(ValueError, match="between"):
        mapping.value(float("nan"))
    file.write_text(json.dumps({"registry:demo": [row, row]}), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        load_knobmap(file)


@pytest.mark.parametrize("op,start,span,rounding,stage,legacy,boundary", [
    ("gaussian", 0.3, 2.7, "float", "total", lambda a: 0.3 + 2.7 * a, None),
    ("vol_wall_thickness", 1, 11, "int_round", "scaled", lambda a: 1 + int(round(11 * a)), 0.5),
    ("kuwahara", 1, 9, "half_up", "scaled", lambda a: 1 + math.floor(9 * a + 0.5), 1 / 6),
])
def test_knob_table_reproduces_legacy_bits(op, start, span, rounding, stage, legacy, boundary):
    from fullseye.conventions.knobmap import KnobMapping

    if "span" in KnobMapping.__dataclass_fields__:
        mapping = KnobMapping("a", op, start, span, rounding, stage)
    else:
        # レビュー時の表で同じ式を近似する。Approximate with the reviewed table for the negative control.
        old_rounding = "float" if rounding == "float" else "round"
        mapping = KnobMapping("a", op, start, start + span, old_rounding)
    positions = [i / 100_000 for i in range(100_001)]
    actual = np.array([mapping.value(p) for p in positions])
    expected = np.array([legacy(p) for p in positions])
    assert actual.dtype == expected.dtype
    mismatches = np.count_nonzero(actual.view(np.uint64) != expected.view(np.uint64))
    print(f"{op}: {mismatches} bit mismatches across {len(positions)} positions")
    assert mismatches == 0
    if boundary is not None:
        assert mapping.value(boundary) == legacy(boundary)


def test_declaration_preserves_identity_and_records_policy():
    import inspect
    from fullseye.conventions.decl import OP_ID_PREFIXES, check_op_id, conv

    def original(values, *, sign=-1):
        return values * sign

    decorated = conv(in_kind="image", out_kind="fimage", border="ignore", color="grey_only",
                     result_type=np.ndarray, domain_read="valid", out_domain="preserve",
                     on_empty="raise")(original)
    assert decorated is original and str(inspect.signature(decorated)) == "(values, *, sign=-1)"
    assert decorated(3) == -3 and decorated.__conv__.on_empty == "raise"
    assert decorated.__conv__.domain_read == "valid"
    assert {check_op_id(prefix + "demo") for prefix in OP_ID_PREFIXES} == {
        "registry:demo", "ledger:demo", "nary:demo", "algo:demo", "fslib:demo", "realrun:demo",
    }
    with pytest.raises(ValueError, match="unknown border"):
        conv(in_kind="image", out_kind="image", border="misspelt")


def _change(rule="R-T1"):
    return dict(op_id="registry:w0a_demo", rule=rule, condition="old spelling", keep="use the new spelling",
                behavior_2_0="raises on the retired spelling", integer_input="reject")


def test_warn_aggregates_rules_and_deduplicates(tmp_path, monkeypatch):
    import warnings
    from fullseye.conventions import warn

    assert warn.load_changes() == () and warn.load_applied() == frozenset()
    assert warn.load_changes(FIXTURES / "changes_2_0") == ()
    assert warn.load_applied(FIXTURES / "applied_2_0") == frozenset()
    monkeypatch.setattr(warn, "_warned_rules", set())
    file = tmp_path / "_entry.json"
    file.write_text(json.dumps([_change(), _change("R-E")]), encoding="utf-8")
    rows = warn.load_changes(tmp_path)
    with pytest.warns(FutureWarning, match=r"R-E.*R-T1.*keep") as caught:
        assert warn.warn_changes("registry:w0a_demo", rows)
    assert len(caught) == 1
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assert not warn.warn_changes("registry:w0a_demo", rows)
    assert caught == []


def test_warn_reports_later_rules_for_the_same_operator(monkeypatch):
    from fullseye.conventions import warn

    monkeypatch.setattr(warn, "_warned_rules", set(), raising=False)
    op = "registry:later_rule"
    first = warn.Change(**dict(_change(), op_id=op))
    later = warn.Change(**dict(_change("R-E"), op_id=op))
    with pytest.warns(FutureWarning, match="R-T1"):
        assert warn.warn_changes(op, [first])
    with pytest.warns(FutureWarning, match="R-E") as caught:
        assert warn.warn_changes(op, [first, later])
    assert "R-T1" not in str(caught[0].message)


def test_warn_ignore_does_not_consume_the_rule(monkeypatch):
    import warnings
    from fullseye.conventions import warn

    monkeypatch.setattr(warn, "_warned_rules", set(), raising=False)
    op = "registry:ignored_first"
    row = warn.Change(**dict(_change(), op_id=op))
    with warnings.catch_warnings(record=True) as ignored:
        warnings.simplefilter("ignore", FutureWarning)
        emitted = warn.warn_changes(op, [row])
    assert not ignored
    with pytest.warns(FutureWarning, match="R-T1"):
        assert warn.warn_changes(op, [row])
    assert emitted is False


@pytest.mark.parametrize("bad_data", [
    "[broken",
    '[{"op_id":1,"op_id":2}]',
    json.dumps([dict(_change(), typo=True)]),
    json.dumps([_change(), _change()]),
])
def test_changes_fail_closed(tmp_path, bad_data):
    from fullseye.conventions.warn import load_changes

    (tmp_path / "_paths.json").write_text(bad_data, encoding="utf-8")
    with pytest.raises(ValueError):
        load_changes(tmp_path)


def test_gate_population_floor_and_exemptions():
    import realrun
    from conftest import requires_full_registry
    from fullseye.data_kinds import ALIASES, DATA_KINDS, DEPRECATED_ALIASES
    from opassist import known_data_kinds
    from tools.conv_gate import read_exemptions, shipped_rows, validate_population

    requires_full_registry()
    rows = shipped_rows()
    exemptions = read_exemptions(ROOT / "tools/conv_unbuildable.txt")
    assert set(validate_population(rows, {})) == {"registry", "nary", "ledger", "algo", "fslib", "realrun"}
    by_id = {row.op_id: row.function for row in rows}
    assert by_id["realrun:centroid"] is realrun.centroid
    assert by_id["realrun:family:centroid"] is realrun.centroid
    assert by_id["realrun:RunSet:to_dense"] is realrun.RunSet.to_dense
    assert set(known_data_kinds()) <= DATA_KINDS.keys() | ALIASES.keys() | DEPRECATED_ALIASES.keys()
    assert len(exemptions) == 74 and all(key.startswith("ledger:") for key in exemptions)


def test_gate_rejects_low_population_and_noncallable_rows():
    from tools.conv_gate import OperatorRow, validate_population

    with pytest.raises(ValueError, match="below"):
        validate_population((OperatorRow("registry:demo", abs),), {}, floor=2)
    with pytest.raises(ValueError, match="not callable"):
        validate_population((OperatorRow("registry:demo", None),), {}, floor=1)


def test_gate_compares_value_status_and_not_elapsed_time():
    from tools.conv_gate import VARIANTS, compare_fingerprints

    op = "registry:demo"
    before = dict.fromkeys(VARIANTS, {"status": "ok", "digest": "a", "elapsed_ms": 0})
    after = dict.fromkeys(VARIANTS, {"status": "ok", "digest": "a", "elapsed_ms": 1})
    after["repeat"] = dict(status="ok", digest="b")
    after["nan"] = dict(status="exception", exc_type="ValueError")
    known = {op: before}
    changed = {op: after}
    options = dict(unbuildable={}, floor=1, cell_floor=1)
    assert compare_fingerprints(known, changed, {}, **options)["differences"] == {op: ["repeat", "nan"]}
    result = compare_fingerprints(known, changed, {(op, "repeat"): "measured fluctuation"}, **options)
    assert result["differences"] == {op: ["nan"]} and result["exemptions"] == 1
    with pytest.raises(ValueError, match="populations differ"):
        compare_fingerprints(known, {}, {}, **options)


@pytest.mark.parametrize(("status", "digest", "error"), [
    ("skipped", None, "skipped rows differ"),
    ("harness_error", None, r"coverage.*ok: 0, with digest: 0"),
    ("ok", "", r"coverage.*ok: 8, with digest: 0"),
])
def test_gate_rejects_missing_fingerprint_coverage(status, digest, error):
    from tools.conv_gate import VARIANTS, compare_fingerprints

    rows = {"registry:demo": dict.fromkeys(VARIANTS, {"status": status, "digest": digest})}
    with pytest.raises(ValueError, match=error):
        compare_fingerprints(rows, rows, {}, unbuildable={}, floor=1, cell_floor=1)


def test_gate_requires_exact_unbuildable_rows_even_with_variant_exemptions():
    from tools.conv_gate import VARIANTS, compare_fingerprints

    op = "registry:unbuildable"
    known = {"registry:demo": dict.fromkeys(VARIANTS, {"status": "ok", "digest": "a"})}
    known[op] = dict.fromkeys(VARIANTS, {"status": "skipped"})
    known["registry:demo"]["color"] = {"status": "skipped"}
    options = dict(unbuildable={op: "no valid input"}, floor=2, cell_floor=1)
    assert compare_fingerprints(known, known, {}, **options)["differences"] == {}
    changed = known | {op: dict(known[op], repeat={"status": "ok", "digest": "a"})}
    with pytest.raises(ValueError, match="unbuildable row has a non-skipped variant"):
        compare_fingerprints(known, changed, {(op, "repeat"): "measured fluctuation"}, **options)


def test_full_gate_refuses_matching_crashes():
    from tools.conv_gate import VARIANTS, compare_fingerprints

    op = "registry:demo"
    variants = dict.fromkeys(VARIANTS, {"status": "ok", "digest": "a"})
    variants["repeat"] = {"status": "crash"}
    rows = {op: variants}
    with pytest.raises(ValueError, match="Incomplete fingerprint run.*registry:demo repeat"):
        compare_fingerprints(rows, rows, {}, unbuildable={}, floor=1, cell_floor=1)


def test_gate_caps_variant_exemptions():
    from tools.conv_gate import MAX_VARIANT_EXEMPTIONS, VARIANTS, compare_fingerprints

    rows = {
        f"registry:demo_{i}": dict.fromkeys(VARIANTS, {"status": "ok", "digest": "a"})
        for i in range(MAX_VARIANT_EXEMPTIONS + 1)
    }
    allowed = {(op, "repeat"): "measured fluctuation" for op in rows}
    with pytest.raises(ValueError, match="exemptions exceed"):
        compare_fingerprints(rows, rows, allowed, unbuildable={}, floor=1, cell_floor=1)
    allowed.popitem()
    assert compare_fingerprints(rows, rows, allowed, unbuildable={}, floor=1, cell_floor=1)["differences"] == {}


@pytest.mark.parametrize("bad_line", [
    "registry:demo\tmissing_variant",
    "registry:demo\tunknown\treason",
    "registry:demo\trepeat\t",
    "registry:demo\trepeat\tduplicate",
])
def test_variant_exemption_ledger_rejects_invalid_entries(tmp_path, bad_line):
    from tools.conv_gate import read_variant_exemptions

    path = tmp_path / "exemptions.txt"
    good_line = "registry:demo\trepeat\tmeasured fluctuation\n"
    path.write_text(good_line, encoding="utf-8")
    assert read_variant_exemptions(path) == {("registry:demo", "repeat"): "measured fluctuation"}
    path.write_text(good_line + bad_line + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r":2:"):
        read_variant_exemptions(path)


@pytest.mark.conv_change("registry:w0a_demo", "R-T1")
def test_pytest_marker_applies_only_recorded_rows(tmp_path, monkeypatch, request):
    import conftest
    from fullseye.conventions import warn

    assert any(entry.startswith("conv_change(") for entry in request.config.getini("markers"))
    file = tmp_path / "ops.json"
    file.write_text('[{"op_id":"registry:w0a_demo","rule":"R-T1"}]', encoding="utf-8")
    ledger = warn.load_applied(tmp_path)
    monkeypatch.setattr(warn, "load_applied", lambda: ledger)
    added = []
    item = SimpleNamespace(iter_markers=request.node.iter_markers,
                           add_marker=lambda mark, **kwargs: added.append((mark, kwargs)))
    other = SimpleNamespace(iter_markers=lambda _: [pytest.mark.conv_change("registry:w0a_demo", "R-E").mark],
                            add_marker=item.add_marker)
    conftest.pytest_apply_conv_changes([item, other])
    [(mark, kwargs)] = added
    assert mark.name == "xfail" and mark.kwargs["strict"] is True and kwargs == {"append": False}


def test_ownership_intersections_imports_and_site_assignments(tmp_path):
    from tools.conv_owners import (Owner, comparison_sites, describe_site, direct_example_imports, load_owners,
                                   validate_owners)

    owners, exemptions = load_owners(ROOT / "tools/conv_ownership.json")
    assert all((ROOT / owner.file).is_file() for owner in owners)
    assert all((ROOT / file).is_file() for file in exemptions)
    (tmp_path / "ops.py").write_text(
        "def _candidates(op):\n    return op.in_sort == 'image'\n"
        "def move(op):\n    return op.out_kind in {'image'}\n", encoding="utf-8",
    )
    examples = tmp_path / "examples"
    examples.mkdir()
    (examples / "one.py").write_text("import numpy, ops as impl\n", encoding="utf-8")
    (examples / "two.py").write_text("# from ops import move\n", encoding="utf-8")
    owners = [Owner(1, "X1", "ops.py", "move"), Owner(2, "X2", "ops.py")]
    validate_owners(owners)
    with pytest.raises(ValueError, match="overlaps"):
        validate_owners([*owners, Owner(1, "W0", "ops.py")])
    assert direct_example_imports(tmp_path, {"ops"}) == (("examples/one.py",), 2)
    excluded, assigned = [describe_site(site, owners, {}) for site in comparison_sites(tmp_path)]
    assert "excluded" in excluded
    assert assigned == dict(file="ops.py", line=4, column=12, function="move",
                            location="ops.py:4", waves=["X1", "X2"])


def test_workflow_wires_gate_with_the_registry_backends():
    import yaml

    jobs = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))["jobs"]
    commands = [step.get("run", "") for step in jobs["gates"]["steps"]]
    optional = next(i for i, command in enumerate(commands) if "import torch, kornia" in command)
    assert optional < commands.index("python -m tools.conv_gate --check-call-contracts")
    assert all("--silent-diff" not in command for command in commands)
    always = (ROOT / "tools/ci_always_run.txt").read_text(encoding="utf-8").splitlines()
    assert "tests/conv/w0/test_conv_w0a.py" in always
    assert jobs["regen"]["if"] == jobs["test"]["if"] == "needs.changes.outputs.docs-only != 'true'"
    assert "skip-conv-regen" not in jobs["changes"]["outputs"]


def test_quick_fingerprints_detect_value_warning_and_missing_case():
    import warnings

    from tools.conv_fingerprints import _call, compare

    def warn_and_keep(value):
        warnings.warn("new notice", FutureWarning, stacklevel=2)
        return value

    def mutate(value):
        value[0] *= -1
        return value

    before = _call(np.copy, np.array([-0.0]))
    assert not before["input_mutated"] and before["warnings"] == []
    after = _call(mutate, np.array([-0.0]))
    assert after["input_mutated"] and after["digest"] != before["digest"]
    warned = _call(warn_and_keep, np.array([-0.0]))
    assert warned["digest"] == before["digest"]
    assert warned["warnings"] == [["FutureWarning", "new notice"]]
    left = {"call:signed": before, "call:warned": before, "call:removed": before}
    right = {"call:signed": after, "call:warned": warned}
    assert compare(left, right)["differences"] == ["call:removed", "call:signed", "call:warned"]


def test_quick_fingerprints_detect_signature_defaults_and_silent_recovery(monkeypatch):
    from collections import deque

    import backend_safe
    from tools.conv_fingerprints import _call, _digest, _signature, compare

    def signed(value, /, multiplier=1.0, *, offset=-0.0):
        return value * multiplier + offset

    def other(value, /, multiplier=1.5, *, offset=0.0):
        return value * multiplier + offset

    baseline = _digest(_signature(signed))
    assert baseline != _digest(_signature(other))
    monkeypatch.setattr(signed, "__kwdefaults__", {"offset": 0.0})
    assert baseline != _digest(_signature(signed))
    with pytest.raises(ValueError, match="but the call returned a value"):
        _call(np.copy, np.array([0.25]), error=TypeError)

    monkeypatch.setattr(backend_safe, "_EVENTS", deque(maxlen=backend_safe._EVENT_MAX))
    monkeypatch.setattr(backend_safe, "_COUNTS", {})
    monkeypatch.setattr(backend_safe, "_WARNED", set())
    monkeypatch.setattr(backend_safe, "_SEQ", 0)

    def recovered(value):
        with backend_safe.quiet_warnings():
            backend_safe.record("conv2_test", ValueError("outside domain"), "image", source="input")
        return value.copy()

    image = np.array([0.25])
    recorded = _call(recovered, image)
    silent = _call(np.copy, image)
    assert recorded["warnings"] == silent["warnings"] == []
    assert recorded["digest"] == silent["digest"]
    assert recorded["fallbacks"] == [{"name": "conv2_test", "error": "ValueError: outside domain",
                                       "source": "input", "out_sort": "image"}]
    assert compare({"demo": recorded}, {"demo": silent})["differences"] == ["demo"]


def test_release_answer_tolerance_only_applies_to_floating_values():
    from tools.conv_answer_values import difference, snapshot

    assert difference(snapshot(np.array([1.0])), snapshot(np.array([1.0 + 2e-10]))) is None
    assert difference(snapshot(np.array([1.0])), snapshot(np.array([1.0 + 2.5e-10])))
    assert difference(snapshot(np.array([0.0])), snapshot(np.array([-0.0])))
    assert difference(snapshot(np.int64(10**12)), snapshot(np.int64(10**12 + 1)))
    assert difference(snapshot({"labels": np.array([1.0])}), snapshot({"labels": np.array([1.0 + 2e-10])}))
    assert difference(snapshot({"a": np.array([1])}), snapshot({"b": np.array([1])}))
    assert difference(snapshot(np.array([1], dtype=np.int16)), snapshot(np.array([1], dtype=np.int32)))
    assert difference(snapshot(np.array([[1, 2]])), snapshot(np.array([[1], [2]])))
    assert difference({"status": "refused", "error": ("TypeError", "bad input")},
                      {"status": "ok", "value": None})


def test_release_answer_replays_input_files_and_empty_output_directories(tmp_path):
    from tools.conv_answers import _CASE_ROOT, _files, _relocate, _restore

    before, after = tmp_path / "before", tmp_path / "after"
    (before / "empty").mkdir(parents=True)
    (before / "source").write_bytes(b"sample")
    _restore(after, _files(before))
    args = (before / "source", {"out": str(before / "empty" / "answer")})
    encoded = _relocate(args, str(before), _CASE_ROOT)
    decoded = _relocate(encoded, _CASE_ROOT, str(after))
    assert decoded[0].read_bytes() == b"sample"
    assert Path(decoded[1]["out"]).parent.is_dir()


def test_master_ci_compares_tagged_answers_before_release():
    import yaml

    workflows = ROOT / ".github/workflows"
    release = yaml.safe_load((workflows / "release.yml").read_text(encoding="utf-8"))
    ci = yaml.safe_load((workflows / "ci.yml").read_text(encoding="utf-8"))
    assert "answers" not in release["jobs"]
    assert any("CI is green" in step.get("name", "") for step in release["jobs"]["build"]["steps"])
    shards = ci["jobs"]["answer-shards"]
    assert "refs/heads/master" in shards["if"]
    assert len(shards["strategy"]["matrix"]["shard"]) > 1
    runs = [step["run"] for step in shards["steps"] if "run" in step]
    assert any("git for-each-ref" in run and "refs/tags/$base" in run for run in runs)
    assert any("python -m tools.conv_answers" in run and "--shard" in run for run in runs)
    assert shards["steps"][-1]["if"] == "always()" and "did not complete setup" in runs[0]
    aggregate = ci["jobs"]["answer-coverage"]
    assert aggregate["needs"] == "answer-shards" and "always()" in aggregate["if"]
    assert any("tools.conv_answers --merge" in step.get("run", "") for step in aggregate["steps"])
    assert aggregate["steps"][-1]["if"] == "always()"
