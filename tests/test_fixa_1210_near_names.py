# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License (see LICENSE).
"""Shared near-name gates for API, Studio, MCP, and search helpers."""

import api
import fullseye
import opassist
import studio
import studio_search
from fullseye.mcp.catalog import Catalog


TYPO_CASES = [
    ("gausian", "gaussian"),
    ("sobel_am", "sobel_amp"),
    ("features_sif", "features_sift"),
    ("feature_orb", "features_orb"),
    ("threshol", "threshold"),
    ("medain", "median"),
    ("closng_circle", "closing_circle"),
    ("opening_circl", "opening_circle"),
    ("blob_cout", "blob_count"),
    ("rotat_image", "rotate_image"),
]
UNRELATED = ["bogus", "banana", "xyzzy", "completely_unknown", "poseidon"]


def test_typo_table_puts_the_real_operator_first_in_all_name_pools():
    catalog = Catalog.load()
    for typo, expected in TYPO_CASES:
        assert api.near_op_names(typo)[0] == expected
        assert studio_search.nearest_op_names(typo)[0] == expected
        assert catalog.nearest(typo)[0] == expected
        assert expected in studio._did_you_mean(typo, api.op_names())

    assert fullseye.op_find("otsu_thresh")[0]["op"] == "otsu"
    assert opassist.find("otsu_thresh")[0]["op"] == "otsu"


def test_unrelated_names_have_no_candidates_in_all_name_pools():
    catalog = Catalog.load()
    for name in UNRELATED:
        assert api.near_op_names(name) == []
        assert studio_search.nearest_op_names(name) == []
        assert catalog.nearest(name) == []
        assert studio._did_you_mean(name, api.op_names()) == ""
    assert fullseye.op_find("bogus") == []
