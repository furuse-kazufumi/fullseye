"""Measured native ledger format and bucket boundaries / 台帳と区分境界のテスト。"""

import json
import os
from pathlib import Path

import numpy as np
import pytest

import featmatch as fm
import native_gate
import native_filters
import ops


def test_bucket_boundaries_use_pixel_area_and_aspect_ratio():
    assert native_gate.bucket_for_shape((90, 90)) == "64x64"
    assert native_gate.bucket_for_shape((91, 91)) == "128x128"
    assert native_gate.bucket_for_shape((64, 4096)) == "64x4096"
    assert native_gate.bucket_for_shape((4096, 64)) == "4096x64"


def test_checked_in_ledger_has_all_measured_operators_and_buckets():
    ledger, reason = native_gate.load_ledger()
    assert ledger is not None, reason
    valid, reason = native_gate.validate_ledger(ledger)
    assert valid, reason
    assert set(ledger["operators"]) == {
        "median", "gdilate", "gerode", "gopen", "gclose", "bothat", "tophat",
        "mean_box", "gauss_filter", "bilateral", "unsharp",
        "features_sift", "features_orb", "features_match",
    }
    assert all(len(rows) == 8 for rows in ledger["operators"].values())
    assert ledger["profile_id"] == "numerical_1_rayon_1"
    assert set(ledger["policy"]["thread_profile"].values()) == {1}


def test_ledger_keys_are_public_operator_names():
    """Every measured key names its public operation / 全ての台帳 key は公開 op 名。"""
    ledger, reason = native_gate.load_ledger()
    assert ledger is not None, reason
    filter_names = {name for name in ledger["operators"] if not name.startswith("features_")}
    feature_names = set(ledger["operators"]) - filter_names
    assert filter_names <= set(ops.RT)
    assert all(callable(getattr(fm, name, None)) for name in feature_names)
    assert "tophat" in filter_names
    assert "gray_tophat" not in filter_names


def test_fixed_default_gate_keeps_only_median_and_calls_every_native_bucket(monkeypatch):
    """Every ledger-native bucket reaches Rust / 台帳が native とした全区分で Rust を呼ぶ。"""
    pytest.importorskip("fullseye_native")
    ledger, reason = native_gate.load_ledger()
    assert ledger is not None, reason
    assert ledger["default_auto_operators"] == ["median"]
    assert native_gate.ledger_native_operators() == ["median"]
    assert native_gate.operator_passes_default_gate(ledger["operators"]["median"])
    assert all(
        not native_gate.operator_passes_default_gate(rows)
        for name, rows in ledger["operators"].items()
        if name != "median"
    )

    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "auto")
    shapes = {bucket: (height, width) for bucket, height, width in native_gate.BUCKET_SPECS}
    native_rows = [
        (name, bucket)
        for name, rows in ledger["operators"].items()
        for bucket, row in rows.items()
        if row["decision"] == "native"
    ]
    assert native_rows
    for name, bucket in native_rows:
        assert name == "median"
        native_filters.clear_native_routes()
        image = np.zeros(shapes[bucket], dtype=np.float64)
        ops.RT[name](image, 0.6, 0.4)
        route = native_filters.native_routes()[-1]
        assert route["op"] == name
        assert route["route"] == "native"


def test_malformed_ledger_is_fail_closed(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"schema_version": 1, "operators": {}}), encoding="utf-8")
    loaded, reason = native_gate.load_ledger(path)
    assert loaded is None
    assert "invalid" in reason


def test_wrong_thread_profile_is_fail_closed(tmp_path):
    """A Rayon-default timing cannot authorize auto routing / Rayon 既定値を拒否する。"""
    ledger, reason = native_gate.load_ledger()
    assert ledger is not None, reason
    ledger["policy"]["thread_profile"]["RAYON_NUM_THREADS"] = "default"
    path = tmp_path / "wrong-thread-profile.json"
    path.write_text(json.dumps(ledger), encoding="utf-8")
    loaded, reason = native_gate.load_ledger(path)
    assert loaded is None
    assert "thread profile" in reason


def test_unknown_operator_is_fail_closed():
    allowed, reason = native_gate.native_allowed("not_an_operator", (64, 64))
    assert not allowed
    assert "no not_an_operator/64x64 measurement" in reason


@pytest.mark.parametrize("shape", [(128, 128, 3), (0, 0), (64,), None, (np.inf, 16)])
def test_invalid_bucket_shape_keeps_python(shape):
    allowed, reason = native_gate.native_allowed("median", shape)
    assert not allowed
    assert "invalid native image shape" in reason


def test_gate_reuses_validated_ledger_and_refreshes_after_edits(tmp_path, monkeypatch):
    path = tmp_path / "gate.json"
    original = native_gate.LEDGER_PATH.read_text(encoding="utf-8")
    path.write_text(original, encoding="utf-8")
    seen = []
    read_text = Path.read_text

    def tracked_read(target, *args, **kwargs):
        if target == path:
            seen.append(target.stat().st_size)
        return read_text(target, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", tracked_read)
    assert native_gate.native_allowed("median", (256, 256), path)[0]
    ledger, _ = native_gate.load_ledger(path)
    ledger["operators"].clear()
    assert native_gate.native_allowed("median", (256, 256), path)[0]
    assert seen == [path.stat().st_size]

    old = path.stat()
    changed = original.replace('"schema_version": 1', '"schema_version": 0')
    assert changed != original
    path.write_text(changed, encoding="utf-8")
    os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns + 1_000_000))
    assert not native_gate.native_allowed("median", (256, 256), path)[0]
    assert seen == [old.st_size, old.st_size]

    path.write_text(original + " ", encoding="utf-8")
    os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns + 1_000_000))
    assert native_gate.native_allowed("median", (256, 256), path)[0]
    assert seen == [old.st_size, old.st_size, old.st_size + 1]


def test_no_native_candidate_skips_ledger_for_filters_and_features(monkeypatch):
    """Python fallback never needs the ledger / Python 経路では台帳を参照しない。"""
    monkeypatch.setattr(native_gate, "_native_candidate", lambda: False)

    def unexpected_gate(*args):
        pytest.fail("called native gate without a native candidate")

    monkeypatch.setattr(native_gate, "native_allowed", unexpected_gate)
    monkeypatch.setenv("FULLSEYE_FILTERS_BACKEND", "auto")
    monkeypatch.setenv("FULLSEYE_FEATURES_BACKEND", "auto")
    image = fm.synthetic_scene((32, 32), seed=3)
    ops.RT["median"](image, 0.6, 0.4)
    sift = fm.features_sift(image)
    orb = fm.features_orb(image)
    assert sift["kind"] == orb["kind"] == "features"
    assert fm.features_match(orb, orb)["kind"] == "feature_matches"


def test_feature_and_match_routes_match_the_ledger(monkeypatch):
    """Auto route records the same bucket decision used by the gate reader."""
    pytest.importorskip("fullseye_native")
    monkeypatch.setenv("FULLSEYE_FEATURES_BACKEND", "auto")
    image = fm.synthetic_scene((64, 64), seed=1208)
    fm.clear_native_routes()
    fm.features_sift(image)
    allowed, _ = native_gate.native_allowed("features_sift", image.shape)
    assert fm.native_routes()[-1]["route"] == ("native" if allowed else "python")

    table = {"kind": "features", "xy": np.zeros((2, 2)),
             "descriptors": np.zeros((2, 1), dtype=np.float64),
             "descriptor_kind": "float", "image_shape": image.shape}
    fm.features_match(table, table, mutual=False)
    allowed, _ = native_gate.native_allowed("features_match", image.shape)
    assert fm.native_routes()[-1]["route"] == ("native" if allowed else "python")


def test_feature_auto_is_fail_closed_when_the_ledger_is_missing(monkeypatch, tmp_path):
    """A missing feature ledger cannot promote SIFT or ORB."""
    pytest.importorskip("fullseye_native")
    monkeypatch.setattr(native_gate, "LEDGER_PATH", tmp_path / "missing.json")
    monkeypatch.setenv("FULLSEYE_FEATURES_BACKEND", "auto")
    fm.clear_native_routes()
    fm.features_orb(fm.synthetic_scene((64, 64), seed=3))
    row = fm.native_routes()[-1]
    assert row["route"] == "python"
    assert "ledger unavailable" in row["reason"]
