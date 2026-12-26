# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Units and texts that sent a newcomer the wrong way."""
from __future__ import annotations

import inspect
import json
from pathlib import Path

import numpy as np
import pytest

import fullseye
import opassist
from tools import opdocs

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name, unit", [
    ("mm_per_px", "mm/px"), ("um_per_px", "µm/px"), ("px_per_mm", "px/mm"), ("k_n_per_mm", "N/mm"), ("slope_hz_per_s", "Hz/s"),
    ("spin_deg_per_s", "°/s"), ("dispersion_um_per_nm", "µm/nm"), ("attenuation_db_per_m", "dB/m"), ("sigma_per_mm", "1/mm"),
    ("width_px", "px"), ("focal_mm", "mm"), ("photons_per_pixel", None)])
def test_the_unit_of_a_quotient_is_a_quotient(name, unit):
    assert opassist._unit_for(name) == unit


def test_the_scale_of_a_table_is_shown_in_mm_per_px():
    assert "mm/px" in json.dumps(fullseye.op_assist("table_px_to_mm"), ensure_ascii=False, default=str)


def test_separate_touching_names_the_2d_operator():
    with pytest.raises(ValueError, match="blob_count_interval"):
        fullseye.op_run("separate_touching", np.ones((9, 9), bool))
    row = fullseye.search_ops("separate_touching", k=1)["ops"][0]
    assert row["name"] == "separate_touching" and "3-D" in row["summary"] and "blob_count_interval" in row["summary"]


def test_the_thickness_text_agrees_with_what_the_operator_returns():
    import ops
    for width in (1, 3, 10, 11):
        mask = np.zeros((40, 60))
        mask[8:8 + width, 5:55] = 1.0
        assert float(fullseye.apply(mask, "get_region_thickness")) == width + width % 2
    doc = next(op for op in ops.REGISTRY if op.name == "get_region_thickness").doc
    assert "幅が奇数画素の領域では 1 画素大きい" in doc
    from fullseye.recipebook import book_2d
    assert "along its main" not in inspect.getsource(book_2d)


def test_the_translations_follow_the_two_texts():
    import ops
    import watershed3d
    table = json.loads((ROOT / "docs" / "i18n" / "op_summary.json").read_text("utf-8"))["summaries"]
    thickness = next(op for op in ops.REGISTRY if op.name == "get_region_thickness").doc
    for key, doc in (("2d/get_region_thickness", thickness), ("segmentation/separate_touching", inspect.getdoc(watershed3d.separate_touching))):
        assert table[key]["fp"] == opdocs.fingerprint(opdocs.summary_and_rest(doc)[0])
