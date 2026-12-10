# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License (see LICENSE).
"""Batch-plan summary language gates."""

from pathlib import Path

import studio_batch as batch


def test_batch_plan_summary_follows_the_requested_ui_language(tmp_path):
    source = tmp_path / "input.png"
    source.write_bytes(b"not decoded by summary")
    plan = batch.BatchPlan([source], tmp_path / "results", folder=tmp_path)
    assert plan.summary() == "Batch: 1 image(s), output folder results/, same-name policy: do not overwrite"
    assert plan.summary("en") == plan.summary()
    assert plan.summary("ja") == "対象 1 画像、出力先 results/、同名: 上書きしない"


def test_batch_plan_summary_keeps_existing_non_japanese_translation_table(tmp_path):
    source = Path(tmp_path) / "input.png"
    source.write_bytes(b"x")
    plan = batch.BatchPlan([source], tmp_path / "results", "overwrite", folder=tmp_path)
    assert plan.summary("de") == "1 Bild(er), Ausgabeordner results/, Richtlinie für gleiche Namen: overwrite"
