"""Feature matcher compatibility with 1.2.11 / 特徴点照合の 1.2.11 互換性。"""

import inspect
import json
from pathlib import Path
import sys
from types import ModuleType

import numpy as np
import pytest

import featmatch as fm
import fullseye as fs
import native_gate


def _json_roundtrip(table):
    """Round-trip arrays as JSON lists / 配列を JSON のリストとして往復する。"""
    encoded = {key: value.tolist() if isinstance(value, np.ndarray) else value
               for key, value in table.items()}
    return json.loads(json.dumps(encoded))


def _cast(table, dtype):
    return dict(table, descriptors=table["descriptors"].astype(dtype))


def _quantize(table):
    return dict(table, descriptors=np.clip(np.round(table["descriptors"] * 512), 0, 255).astype(np.uint8))


def _match(entry, first, second):
    if entry == "function":
        return fm.features_match(first, second)
    if entry == "ledger":
        return fs.ledger.features_match(first, second)
    return fs.op_run("features_match", first, second)[0]


def _descriptor_table(values, kind):
    return {"kind": "features", "descriptor_kind": kind, "descriptors": values,
            "image_shape": (128, 128), "xy": [[0, 0], [1, 1]]}


@pytest.fixture(scope="module")
def compatibility_cases():
    image = fm.synthetic_scene((128, 128), seed=1)
    translated = np.roll(image, 3, axis=1)
    s1, s2 = fm.features_sift(image), fm.features_sift(translated)
    o1, o2 = fm.features_orb(image), fm.features_orb(translated)
    return {
        "sift_float16": (_cast(s1, np.float16), _cast(s2, np.float16)),
        "sift_quantized": (_quantize(s1), _quantize(s2)),
        "sift_json": (_json_roundtrip(s1), _json_roundtrip(s2)),
        "orb_json": (_json_roundtrip(o1), _json_roundtrip(o2)),
        "orb_int32": (_cast(o1, np.int32), _cast(o2, np.int32)),
        "orb_rgb_shape": (dict(o1, image_shape=(128, 128, 3)), o2),
        "orb_zero_shape": (dict(o1, image_shape=(0, 0)), o2),
        "orb_list_shape": (dict(o1, image_shape=[128, 128]), o2),
    }


@pytest.mark.parametrize("entry", ["function", "ledger", "op_run"])
@pytest.mark.parametrize("case", [
    "sift_float16", "sift_quantized", "sift_json", "orb_json", "orb_int32",
    "orb_rgb_shape", "orb_zero_shape", "orb_list_shape",
])
def test_match_keeps_1211_indices_and_distances(compatibility_cases, case, entry):
    # Recorded from cd0e875026 / cd0e875026 で採取した index と距離。
    path = Path(__file__).with_name("data") / "featmatch_1211_matches.json"
    expected = json.loads(path.read_text(encoding="utf-8"))[case]
    first, second = compatibility_cases[case]
    result = _match(entry, first, second)
    np.testing.assert_array_equal(result["idx"], expected["idx"])
    np.testing.assert_allclose(result["distance"], expected["distance"], rtol=1e-12, atol=1e-6)  # near-0 distances carry sqrt(BLAS rounding) ~1e-8; 1.2.11 shows the same
    assert result["image_shape1"] == tuple(first["image_shape"])
    assert result["image_shape2"] == tuple(second["image_shape"])


@pytest.mark.parametrize(("descriptor", "message"), [
    ({"kind": "invalid"}, "must be a table"),
    ({"descriptor_kind": "binary"}, "descriptor kinds differ"),
    ({"descriptors": [0]}, "descriptor dimensions differ"),
    ({"descriptors": [[0, 1]]}, "descriptor dimensions differ"),
    ({"descriptors": [["invalid"]]}, "convert string to float"),
    ({"descriptors": [[np.nan]]}, "finite"),
    ({"descriptors": [[np.inf]]}, "finite"),
])
def test_match_rejects_invalid_float_tables(descriptor, message):
    table = {"kind": "features", "descriptor_kind": "float", "descriptors": [[0]],
             "image_shape": (16, 16), "xy": [[0, 0]]}
    with pytest.raises(ValueError, match=message):
        fm.features_match(dict(table, **descriptor), table)


@pytest.mark.parametrize("values", [[256], [-129], [-256], [-257], [0.5], np.array([0], dtype=object)])
def test_match_rejects_invalid_binary_bytes(values):
    table = {"kind": "features", "descriptor_kind": "binary", "descriptors": [[0]],
             "image_shape": (16, 16), "xy": [[0, 0]]}
    with pytest.raises(ValueError, match=r"integers in -128\.\.255 or bools"):
        fm.features_match(dict(table, descriptors=np.asarray(values).reshape(1, -1)), table)


@pytest.mark.parametrize("entry", ["function", "ledger", "op_run"])
@pytest.mark.parametrize("encoding", ["int8", "int64", "json", "mixed", "bool-mixed", "bool-pair"])
def test_match_signed_and_bool_binary_bytes(entry, encoding):
    # Numeric reference from the uint8 calls on cd0e875026 / 同版の uint8 照合の実測値。
    if encoding.startswith("bool"):
        a = np.array([[0, 0], [1, 1]], np.uint8)
        b = np.array([[1, 0], [1, 1]], np.uint8)
        first, second = a.astype(bool), b.astype(bool) if encoding == "bool-pair" else b
        idx, distance = [[0, 0], [1, 1]], [1.0, 0.0]
    else:
        a = np.array([[128, 255], [0, 127]], np.uint8)
        b = np.array([[1, 126], [128, 253]], np.uint8)
        first, second = a.view(np.int8), b.view(np.int8)
        if encoding == "int64":
            first, second = first.astype(np.int64), second.astype(np.int64)
        elif encoding == "json":
            first, second = json.loads(json.dumps([first.tolist(), second.tolist()]))
        elif encoding == "mixed":
            first = a
        idx, distance = [[0, 1], [1, 0]], [1.0, 2.0]
    result = _match(entry, _descriptor_table(first, "binary"), _descriptor_table(second, "binary"))
    reference = _match(entry, _descriptor_table(a, "binary"), _descriptor_table(b, "binary"))
    np.testing.assert_array_equal(result["idx"], idx)
    np.testing.assert_array_equal(result["distance"], distance)
    for key in ("idx", "distance", "ratio_value", "pts1", "pts2"):
        assert result[key].tobytes() == reference[key].tobytes(), key


@pytest.mark.parametrize("entry", ["function", "ledger", "op_run"])
def test_match_complex_descriptors_with_zero_imaginary_part(entry):
    a, b = np.array([[0., 1.], [4., 8.]]), np.array([[4., 9.], [0., 3.]])
    reference = _match(entry, _descriptor_table(a, "float"), _descriptor_table(b, "float"))
    result = _match(entry, _descriptor_table(a.astype(complex), "float"),
                    _descriptor_table(b.astype(complex), "float"))
    np.testing.assert_array_equal(result["idx"], [[0, 1], [1, 0]])
    np.testing.assert_array_equal(result["distance"], [2.0, 1.0])
    assert result["distance"].tobytes() == reference["distance"].tobytes()


@pytest.mark.parametrize("entry", ["function", "ledger", "op_run"])
def test_match_complex_descriptors_with_nonzero_imaginary_part(entry):
    a = _descriptor_table([[0.0, 1.0], [4.0, 8.0]], "float")
    b = _descriptor_table([[4.0, 9.0], [0.0, 3.0 + 1j]], "float")
    with pytest.raises(ValueError, match="float descriptors must be real"):
        _match(entry, a, b)


@pytest.fixture
def approved_fake_core(tmp_path, monkeypatch):
    ledger, reason = native_gate.load_ledger()
    assert ledger is not None, reason
    for row in ledger["operators"]["features_match"].values():
        # Synthetic approval exercises routing / 経路を試すための架空の承認。
        row.update(ratio=0.5, parity={"ok": True, "strict_exact": True}, decision="native")
    ledger["default_auto_operators"] = sorted([*ledger["default_auto_operators"], "features_match"])
    path = tmp_path / "approved.json"
    path.write_text(json.dumps(ledger), encoding="utf-8")
    monkeypatch.setattr(native_gate, "LEDGER_PATH", path)

    core = ModuleType("fullseye_native")
    core.__version__ = native_gate._package_version()
    core.CONTRACT_VERSION = native_gate._CONTRACT_VERSION
    calls = []

    def unexpected_kernel(*args):
        calls.append(args)
        pytest.fail("incompatible descriptors or shape reached the native kernel")

    core.match_hamming = core.match_l2 = core.match_l2_f64 = unexpected_kernel
    monkeypatch.setitem(sys.modules, core.__name__, core)
    monkeypatch.setattr(native_gate, "_native_discoverable", lambda: True)
    monkeypatch.setattr(native_gate, "_native_result", None)
    assert native_gate.native_allowed("features_match", (128, 128))[0]
    return core, calls


@pytest.mark.parametrize("mode", ["fast", "native", "auto"])
@pytest.mark.parametrize("case", ["sift_float16", "orb_json", "orb_rgb_shape", "orb_zero_shape"])
def test_match_native_validates_before_kernel(approved_fake_core, compatibility_cases, mode, case, monkeypatch):
    core, calls = approved_fake_core
    first, second = compatibility_cases[case]
    monkeypatch.setenv("FULLSEYE_FEATURES_BACKEND", mode if mode != "fast" else "auto")
    if mode == "auto":
        result = fm.features_match(first, second)
        assert fm.native_routes()[-1]["route"] == "python"
        path = Path(__file__).with_name("data") / "featmatch_1211_matches.json"
        expected = json.loads(path.read_text(encoding="utf-8"))[case]
        np.testing.assert_array_equal(result["idx"], expected["idx"])
        np.testing.assert_allclose(result["distance"], expected["distance"], rtol=1e-12, atol=1e-6)  # near-0 distances carry sqrt(BLAS rounding) ~1e-8; 1.2.11 shows the same
        assert result["image_shape1"] == tuple(first["image_shape"])
    else:
        call = fm.features_match_fast if mode == "fast" else fm.features_match
        error = "dtype" if case in {"sift_float16", "orb_json"} else "image shape"
        with pytest.raises(ValueError, match=error):
            call(first, second)
        assert native_gate._native_status()["available"]
        assert native_gate._load_native()[0] is core
    assert calls == []


def test_match_default_without_core_records_shared_python_route(monkeypatch):
    monkeypatch.delenv("FULLSEYE_FEATURES_BACKEND", raising=False)
    monkeypatch.setattr(native_gate, "_native_discoverable", lambda: False)
    monkeypatch.setattr(native_gate, "_native_result", None)
    monkeypatch.setattr(fm, "_NATIVE_ROUTES", [])

    def unexpected_route(*args):
        pytest.fail("default match with no core used the native routing wrapper")

    monkeypatch.setattr(fm, "_feature_route", unexpected_route)
    a = _descriptor_table([[0.0, 0.0]], "float")
    b = _descriptor_table([[3.0, 4.0]], "float")
    for _ in range(257):
        result = fm.features_match(a, b)
    np.testing.assert_array_equal(result["distance"], [5.0])
    assert len(fm.native_routes()) == 256
    assert fm._NATIVE_ROUTES[0] is fm._NATIVE_ROUTES[-1]
    row = fm.native_routes()[-1]
    assert row == {"op": "features_match", "route": "python",
                   "reason": "native unavailable: fullseye_native was not found"}
    row["route"] = "native"
    assert fm.native_routes()[-1]["route"] == "python"


def test_matching_legacy_labels_keep_the_1211_l2_distance():
    """Retain L2 for matching legacy labels / 同じ旧ラベルには従来どおり L2 を使う。"""
    table = {"kind": "features", "descriptor_kind": "custom", "descriptors": [[0]],
             "image_shape": (16, 16), "xy": [[0, 0]]}
    result = fm.features_match(dict(table, descriptors=[[2]]), table)
    assert result["metric"] == "l2"
    np.testing.assert_array_equal(result["idx"], [[0, 0]])
    np.testing.assert_array_equal(result["distance"], [2.0])


@pytest.mark.parametrize(("op", "indented_lines"), [
    ("features_sift", 13), ("features_orb", 11), ("features_match", 11),
])
def test_feature_help_keeps_1211_paragraph_layout(op, indented_lines):
    # Keep the 1.2.11 layout and count the additional Raises lines in match.
    # 1.2.11 の字下げを保ち、match の Raises の追記も数える。
    lines = inspect.getdoc(getattr(fm, op)).splitlines()
    assert sum(line.startswith("    ") for line in lines) == indented_lines
    assert lines[-1].startswith("経路 / Route:")
    assert "The 1.3.0 PyPI distribution uses Python." in lines[-1]
    assert "Always raises RuntimeError" in inspect.getdoc(getattr(fm, op + "_fast"))
