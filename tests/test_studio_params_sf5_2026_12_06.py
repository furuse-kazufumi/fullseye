"""SF5 regressions for Studio file identity and surrogate-safe saves."""
from __future__ import annotations

import io
import json
import os
import re
import tarfile

import pytest

import defs_io
import studio_params_model as M
from fullseye import parambundle


def _write(path, data: dict) -> None:
    path.write_text(M.bundle_text({k: v for k, v in data.items()}, "json"), encoding="utf-8", newline="\n")


def test_same_size_same_mtime_external_edit_is_detected_and_not_overwritten(tmp_path):
    path = tmp_path / "settings.json"
    _write(path, {"value": 1})
    model = M.ParamsModel()
    assert model.add_file(path).ok
    before = path.stat()
    path.write_bytes(b'{\n  "value": 2\n}\n')
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert path.stat().st_size == before.st_size
    assert path.stat().st_mtime_ns == before.st_mtime_ns
    assert model.check_external() == [(0, "changed")]
    out = model.save(0)
    assert not out.ok and out.code == "save.external"
    assert json.loads(path.read_text(encoding="utf-8"))["value"] == 2


def test_same_content_with_new_mtime_is_not_external(tmp_path):
    path = tmp_path / "settings.json"
    _write(path, {"value": 1})
    model = M.ParamsModel()
    assert model.add_file(path).ok
    old_stamp = model.columns[0].stamp
    assert old_stamp is not None
    os.utime(path, ns=(old_stamp.mtime_ns + 2_000_000_000, old_stamp.mtime_ns + 2_000_000_000))
    assert model.check_external() == []
    assert model.columns[0].stamp.mtime_ns == path.stat().st_mtime_ns
    assert model.save(0).code == "save.done"


def _archive(path, payload: bytes, mtime: int) -> None:
    info = tarfile.TarInfo("settings.json")
    info.size = len(payload)
    info.mtime = mtime
    with tarfile.open(path, "w") as archive:
        archive.addfile(info, io.BytesIO(payload))


def test_fixed_mtime_tar_restore_is_detected(tmp_path):
    v1 = b'{"camera":{"fx":812.5},"gain":1}\n'
    v2 = b'{"camera":{"fx":812.6},"gain":1}\n'
    a1, a2 = tmp_path / "v1.tar", tmp_path / "v2.tar"
    _archive(a1, v1, 1_700_000_000)
    _archive(a2, v2, 1_700_000_000)
    extracted = tmp_path / "extract"
    extracted.mkdir()
    with tarfile.open(a1) as archive:
        archive.extractall(extracted)
    model = M.ParamsModel()
    assert model.add_file(extracted / "settings.json").ok
    with tarfile.open(a2) as archive:
        archive.extractall(extracted)
    assert model.check_external() == [(0, "changed")]
    assert model.set_value(0, "gain", "2").ok
    out = model.save(0)
    assert not out.ok and out.code == "save.external"
    assert json.loads((extracted / "settings.json").read_text())["camera"]["fx"] == 812.6


def test_save_stamp_keeps_written_digest_when_replaced_file_is_changed(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    _write(path, {"value": 1})
    model = M.ParamsModel()
    assert model.add_file(path).ok
    assert model.set_value(0, "value", "2").ok
    real_replace = os.replace
    injected = False

    def replace(source, target):
        nonlocal injected
        real_replace(source, target)
        if os.path.abspath(target) == os.path.abspath(path) and not injected:
            injected = True
            path.write_bytes(b'{\n  "value": 9\n}\n')

    monkeypatch.setattr(M.os, "replace", replace)
    out = model.save(0)
    assert out.ok and out.code == "save.done"
    assert model.check_external() == [(0, "changed")]
    assert json.loads(path.read_text())["value"] == 9


def test_read_stamp_precedes_read_and_detects_write_after_read(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    _write(path, {"value": 1})
    real_read = M.read_bundle

    def read_then_replace(file_path, *args, **kwargs):
        bundle = real_read(file_path, *args, **kwargs)
        path.write_bytes(b'{\n  "value": 2\n}\n')
        return bundle

    monkeypatch.setattr(M, "read_bundle", read_then_replace)
    model = M.ParamsModel()
    assert model.add_file(path).ok
    assert model.columns[0].leaves["value"] == 1
    assert model.check_external() == [(0, "changed")]


@pytest.mark.parametrize("fmt", ["json", "yaml", "xml"])
def test_surrogate_save_returns_outcome_and_preserves_original(tmp_path, fmt):
    pytest.importorskip("yaml")
    path = tmp_path / ("settings." + fmt)
    path.write_text(M.bundle_text({"text": "ok"}, fmt), encoding="utf-8")
    before = path.read_bytes()
    model = M.ParamsModel()
    assert model.add_file(path).ok
    assert model.set_raw(0, "text", "bad\ud800").ok
    out = model.save(0)
    assert out.code == "save.done" if fmt != "xml" else out.code == "save.failed"
    assert path.exists() and sorted(p.name for p in tmp_path.iterdir()) == [path.name]
    if fmt == "json":
        assert json.loads(path.read_text(encoding="utf-8"))["text"] == "bad\ud800"
    elif fmt == "xml":
        assert path.read_bytes() == before and model.is_dirty(0)


def test_json_surrogate_keys_and_list_items_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    _write(path, {"text": "ok", "num": 1, "list": ["ok"]})
    model = M.ParamsModel()
    assert model.add_file(path).ok
    assert model.set_raw(0, "text", "bad\ud800").ok
    assert model.set_raw(0, "list", ["b\udfff"]).ok
    out = model.save(0)
    assert out.ok and M.read_bundle(path)["text"] == "bad\ud800"
    assert tuple(M.read_bundle(path)["list"]) == ("b\udfff",)
    keyed = M.ParamsModel()
    assert keyed.add_bundle({"k\ud800": 1}).ok
    keyed_path = tmp_path / "keyed.json"
    assert keyed.save_as(0, keyed_path).ok
    assert M.read_bundle(keyed_path)["k\ud800"] == 1


def test_xml_rejects_surrogates_in_key_and_list(tmp_path):
    for name, value in (("k\ud800", 1), ("items", ["b\udfff"])):
        path = tmp_path / ("settings-%d.xml" % len(list(tmp_path.iterdir())))
        model = M.ParamsModel()
        if name.startswith("k"):
            assert model.add_bundle({name: value}).ok
        else:
            _write(path.with_suffix(".json"), {"ok": 1, name: ["ok"]})
            assert model.add_file(path.with_suffix(".json")).ok
            assert model.set_raw(0, name, value).ok
        out = model.save_as(0, path)
        assert not out.ok and out.code == "save.failed" and "XML 1.0" in out.reason
        assert not path.exists()


def test_surrogate_pair_is_save_verify_outcome(tmp_path):
    path = tmp_path / "settings.json"
    _write(path, {"text": "ok"})
    model = M.ParamsModel()
    assert model.add_file(path).ok and model.set_raw(0, "text", "\ud83d\ude00").ok
    out = model.save(0)
    assert not out.ok and out.code == "save.verify" and model.is_dirty(0)


def test_write_json_atomic_escapes_surrogates(tmp_path):
    path = tmp_path / "definition.json"
    defs_io.write_json_atomic(path, {"text": "bad\ud800", "items": ["b\udfff"]})
    raw = path.read_bytes()
    assert b"\\ud800" in raw and b"\\udfff" in raw
    assert json.loads(raw.decode("utf-8"))["text"] == "bad\ud800"


def test_open_escaped_surrogate_can_save_json_and_yaml_but_xml_explains_failure(tmp_path):
    path = tmp_path / "input.json"
    path.write_text('{"text":"bad\\ud800","num":1}\n', encoding="utf-8")
    model = M.ParamsModel()
    assert model.add_file(path).ok and model.set_value(0, "num", "2").ok
    assert model.save(0).code == "save.done"
    assert model.save_as(0, tmp_path / "copy.yaml").code == "save.done"
    out = model.save_as(0, tmp_path / "copy.xml")
    assert not out.ok and out.code == "save.failed" and "surrogate" in out.reason


def test_public_writer_keeps_normal_utf8_bytes(tmp_path):
    path = tmp_path / "settings.json"
    leaves = {"text": "日本語", "emoji": "😀"}
    expected = json.dumps(leaves, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    M.write_bundle_atomic(leaves, path)
    assert path.read_text(encoding="utf-8") == expected


def test_public_bundle_writer_is_in_the_generated_format_inventory():
    from tools import audit_file_formats

    report = audit_file_formats.build_report()
    assert "studio_params_model.write_bundle_atomic" in report
    summary = re.search(r"書きあり \*\*(\d+)\*\*、読み書き対 \*\*(\d+)\*\*", report)
    assert summary is not None
    assert int(summary.group(1)) >= 50
    assert int(summary.group(2)) >= 37


def test_oversized_file_is_rejected_before_hashing(tmp_path, monkeypatch):
    path = tmp_path / "too-large.json"
    path.write_bytes(b"{" + b" " * 127 + b"}\n")
    hashed_sizes = []
    real_hash_file = M._hash_file

    def spy_hash_file(file_path, expected_size):
        hashed_sizes.append(expected_size)
        return real_hash_file(file_path, expected_size)

    monkeypatch.setattr(M, "_hash_file", spy_hash_file)
    out = M.ParamsModel(max_bytes=32).add_file(path)

    assert not out.ok and out.code == "load.refused"
    assert hashed_sizes == []


@pytest.mark.parametrize("writer", [parambundle.save_params, defs_io.write_json_atomic])
def test_json_writers_reject_adjacent_surrogates_without_silent_change(tmp_path, writer):
    path = tmp_path / "pair.json"
    pair = "\ud83d\ude00"

    with pytest.raises(UnicodeError):
        if writer is parambundle.save_params:
            writer(parambundle.ParamBundle({"text": pair}), path)
        else:
            writer(path, {"text": pair})

    assert not path.exists()


def test_studio_pair_save_returns_verify_outcome(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"text": "ok"}) + "\n", encoding="utf-8")
    model = M.ParamsModel()
    assert model.add_file(path).ok
    assert model.set_raw(0, "text", "\ud83d\ude00").ok

    out = model.save(0)

    assert not out.ok and out.code == "save.verify"
    assert model.is_dirty(0)


def test_window_save_all_continues_after_xml_surrogate_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    from PySide6 import QtWidgets as _QtWidgets
    import studio_params_qt as Q

    app = QtWidgets.QApplication.instance() or _QtWidgets.QApplication([])
    bad = tmp_path / "bad.xml"
    good = tmp_path / "good.json"
    bad.write_text(M.bundle_text({"text": "ok"}, "xml"), encoding="utf-8")
    _write(good, {"value": 1})
    window = Q.ParamsWindow(None, M.make_tr("en"))
    assert [out.ok for out in window.panel.add_paths([str(bad), str(good)])] == [True, True]
    assert window.panel.model.set_raw(0, "text", "bad\ud800").ok
    assert window.panel.model.set_value(1, "value", "2").ok
    seen = []
    original = window.panel._outcome

    def capture(out):
        seen.append(out)
        return original(out)

    window.panel._outcome = capture
    assert window.panel.save_all() is False
    assert [out.code for out in seen] == ["save.failed", "save.done"]
    assert window.panel.model.is_dirty(0) and not window.panel.model.is_dirty(1)
    assert json.loads(good.read_text())["value"] == 2
    assert "surrogate" in seen[0].reason
    window.panel.ask_unsaved = lambda names: "save"
    assert window.panel.confirm_discard() is False
    window.close()
    app.processEvents()
