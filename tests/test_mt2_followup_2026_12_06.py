"""Regression coverage for the MT2 follow-up fixes."""

from __future__ import annotations

import numpy as np

import raytrace
import raytrace3d


def test_ghost_analysis_keeps_float_int_conversion_for_max_rows():
    system = raytrace3d.noncoaxial_system(raytrace.example_system("doublet"), stop=0)
    all_rows = raytrace3d.ghost_analysis(system, rings=4, max_rows=None)
    limited_float = raytrace3d.ghost_analysis(system, rings=4, max_rows=2.5)
    limited_int = raytrace3d.ghost_analysis(system, rings=4, max_rows=2)
    assert len(all_rows["ghosts"]) >= 2
    assert limited_float["ghosts"] == limited_int["ghosts"]
    assert len(limited_float["ghosts"]) == 2
