"""Regression tests for create-only filesystems without hard links."""
import errno
import os

import pytest

import defs_io


def _write_json(temporary):
    with open(temporary, "w", encoding="utf-8") as handle:
        handle.write('{"ok": true}\n')


@pytest.mark.parametrize("error_number", [errno.EPERM, errno.EINVAL])
def test_atomic_create_copies_when_hard_link_commit_is_unavailable(tmp_path, monkeypatch, error_number):
    target = tmp_path / "pipeline.json"

    def no_hard_links(_source, _target):
        raise OSError(error_number, "hard links are unavailable")

    monkeypatch.setattr(defs_io.os, "link", no_hard_links)
    assert defs_io._atomic_create(target, _write_json, suffix=".json") == os.fspath(target)
    assert target.read_text(encoding="utf-8") == '{"ok": true}\n'
    assert list(tmp_path.glob(".fullseye-create-*")) == []


def test_atomic_create_fallback_preserves_a_racing_destination(tmp_path, monkeypatch):
    target = tmp_path / "pipeline.json"

    def race(source, destination):
        target.write_text("winner\n", encoding="utf-8")
        raise OSError(errno.EPERM, "hard links are unavailable")

    monkeypatch.setattr(defs_io.os, "link", race)
    with pytest.raises(FileExistsError):
        defs_io._atomic_create(target, _write_json, suffix=".json")
    assert target.read_text(encoding="utf-8") == "winner\n"
    assert list(tmp_path.glob(".fullseye-create-*")) == []


def test_atomic_create_fallback_removes_partial_destination_on_copy_failure(tmp_path, monkeypatch):
    target = tmp_path / "pipeline.json"

    def no_hard_links(_source, _target):
        raise OSError(errno.EPERM, "hard links are unavailable")

    def broken_copy(_source, destination):
        destination.write(b"partial")
        raise OSError("simulated write failure")

    monkeypatch.setattr(defs_io.os, "link", no_hard_links)
    monkeypatch.setattr(defs_io.shutil, "copyfileobj", broken_copy)
    with pytest.raises(OSError, match="simulated write failure"):
        defs_io._atomic_create(target, _write_json, suffix=".json")
    assert not target.exists()
    assert list(tmp_path.glob(".fullseye-create-*")) == []


def test_atomic_create_never_overwrites_an_existing_destination(tmp_path, monkeypatch):
    target = tmp_path / "pipeline.json"
    target.write_text("original\n", encoding="utf-8")
    called = []

    def writer(temporary):
        called.append(temporary)
        _write_json(temporary)

    with pytest.raises(FileExistsError):
        defs_io._atomic_create(target, writer, suffix=".json")
    assert target.read_text(encoding="utf-8") == "original\n"
    assert called == []
