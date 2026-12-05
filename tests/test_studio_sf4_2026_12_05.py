"""Regression tests for the SF4 Studio file fixes."""
from __future__ import annotations

import json
import os

import pytest

import studio_batch as batch
import studio_params_model as params
import studio_project as project


def test_large_json_is_validated_before_top_level_kind_detection(tmp_path):
    valid = tmp_path / "both-markers.json"
    valid.write_text(
        json.dumps({
            "fullseye_pipeline": 1,
            "fullseye_kind": "params",
            "padding": "x" * (project.HEAD_BYTES * 2),
        }),
        encoding="utf-8",
    )
    assert valid.stat().st_size > project.HEAD_BYTES
    assert project.classify_file(valid) == "params"

    broken = tmp_path / "broken.json"
    broken.write_text(
        '{"fullseye_pipeline": 1, "fullseye_kind": "params", '
        '"padding": "x" "tail": "' + "x" * (project.HEAD_BYTES * 2) + '"}',
        encoding="utf-8",
    )
    assert broken.stat().st_size > project.HEAD_BYTES
    assert project.classify_file(broken) == "params"


def test_params_rejects_symlink_alias_of_open_file(tmp_path):
    real = tmp_path / "設定 日本語.json"
    alias = tmp_path / "別名 空白.json"
    real.write_text('{"value": 1}\n', encoding="utf-8")
    try:
        os.symlink(real, alias)
    except (AttributeError, NotImplementedError, OSError) as exc:
        pytest.skip("file symlinks unavailable: %s" % exc)

    model = params.ParamsModel()
    first = model.add_file(real)
    second = model.add_file(alias)
    assert first.ok
    assert not second.ok
    assert second.code == "load.duplicate"
    assert len(model.columns) == 1
    assert model.columns[0].path == os.path.abspath(os.fspath(real))


def test_batch_summary_rejects_link_without_touching_target(tmp_path):
    input_dir = tmp_path / "入力 日本語"
    output_dir = tmp_path / "出力 空白"
    input_dir.mkdir()
    output_dir.mkdir()
    source = input_dir / "画像 1.png"
    source.write_bytes(b"input")
    outside = tmp_path / "outside-summary.csv"
    original = b"KEEP SUMMARY\n"
    outside.write_bytes(original)
    link = output_dir / "summary.csv"
    try:
        os.symlink(outside, link)
    except (AttributeError, NotImplementedError, OSError) as exc:
        pytest.skip("file symlinks unavailable: %s" % exc)

    plan = batch.BatchPlan(
        [source], output_dir, "skip", folder=input_dir,
        what_to_save={"final_image": False, "numeric_csv": True},
    )
    with pytest.raises(ValueError, match="symbolic link or reparse point"):
        batch.run_batch(plan, lambda _path: {"numeric": {"score": 1}},
                        should_stop=lambda: False, on_progress=lambda *_: None)
    assert link.is_symlink()
    assert outside.read_bytes() == original
