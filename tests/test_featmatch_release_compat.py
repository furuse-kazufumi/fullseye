"""Feature matcher compatibility with 1.2.11 / 特徴点照合の 1.2.11 互換性。"""

import inspect
import json
from pathlib import Path

import numpy as np
import pytest

import featmatch as fm
import fullseye as fs


def _json_roundtrip(table):
    """Round-trip arrays as JSON lists / 配列を JSON のリストとして往復する。"""
    encoded = {key: value.tolist() if isinstance(value, np.ndarray) else value
               for key, value in table.items()}
    return json.loads(json.dumps(encoded))


def _cast(table, dtype):
    return dict(table, descriptors=table["descriptors"].astype(dtype))


def _quantize(table):
    return dict(table, descriptors=np.clip(np.round(table["descriptors"] * 512), 0, 255).astype(np.uint8))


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
    if entry == "function":
        result = fm.features_match(first, second)
    elif entry == "ledger":
        result = fs.ledger.features_match(first, second)
    else:
        result, _ = fs.op_run("features_match", first, second)
    np.testing.assert_array_equal(result["idx"], expected["idx"])
    np.testing.assert_allclose(result["distance"], expected["distance"], rtol=1e-12, atol=1e-12)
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


@pytest.mark.parametrize("values", [[256], [-257], [0.5]])
def test_match_rejects_invalid_binary_bytes(values):
    table = {"kind": "features", "descriptor_kind": "binary", "descriptors": [[0]],
             "image_shape": (16, 16), "xy": [[0, 0]]}
    with pytest.raises(ValueError, match="integers in 0..255"):
        fm.features_match(dict(table, descriptors=[values]), table)


def test_matching_legacy_labels_keep_the_1211_l2_distance():
    """Retain L2 for matching legacy labels / 同じ旧ラベルには従来どおり L2 を使う。"""
    table = {"kind": "features", "descriptor_kind": "custom", "descriptors": [[0]],
             "image_shape": (16, 16), "xy": [[0, 0]]}
    result = fm.features_match(dict(table, descriptors=[[2]]), table)
    assert result["metric"] == "l2"
    np.testing.assert_array_equal(result["idx"], [[0, 0]])
    np.testing.assert_array_equal(result["distance"], [2.0])


@pytest.mark.parametrize(("op", "indented_lines"), [
    ("features_sift", 13), ("features_orb", 11), ("features_match", 8),
])
def test_feature_help_keeps_1211_paragraph_layout(op, indented_lines):
    # Counts from inspect.getdoc at cd0e875026 / 1.2.11 の整形済み行数。
    lines = inspect.getdoc(getattr(fm, op)).splitlines()
    assert sum(line.startswith("    ") for line in lines) == indented_lines
    assert lines[-1].startswith("経路 / Route:")
