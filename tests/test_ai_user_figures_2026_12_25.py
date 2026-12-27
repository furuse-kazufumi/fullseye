# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Functions that draw on a picture keep the greys of an 8-bit and a 16-bit picture."""
from __future__ import annotations

import warnings

import numpy as np
import pytest

import fullseye as f

FUNCTIONS = {
    "annotate_dimension": lambda i: f.annotate_dimension(i, (50, 100), (150, 100), units_per_pixel=.05, unit="mm"),
    "annotate_scale_bar": lambda i: f.annotate_scale_bar(i, .05, unit="mm"),
    "scale_bar": lambda i: f.scale_bar(i, 2, .05, unit="mm"),
    "annotate_leader": lambda i: f.annotate_leader(i, [(100, 100)], labels=["A"]),
    "annotate_panel_label": lambda i: f.annotate_panel_label(i, "a"),
    "annotate_markers": lambda i: f.annotate_markers(i, [(100, 100)]),
    "annotate_figure_grid": lambda i: f.annotate_figure_grid([i, i], captions=["a", "b"]),
    "compare_frame": lambda i: f.compare_frame(i, i),
    "arrow": lambda i: f.arrow(i, (200, 20), (250, 60)),
    "overlay_mask": lambda i: f.overlay_mask(i, np.zeros((200, 300), bool)),
    "draw_line": lambda i: f.draw_line(i, (200, 20), (250, 60)),
    "draw_circle": lambda i: f.draw_circle(i, (200, 100), 20),
}


@pytest.mark.parametrize("name", FUNCTIONS)
@pytest.mark.parametrize("dtype, full", [(np.uint8, 255), (np.uint16, 65535)])
def test_the_picture_keeps_its_greys(name, dtype, full):
    grey = np.full((200, 300), full // 2, dtype)
    grey[:, 150:] = full // 4
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        drawn = np.asarray(FUNCTIONS[name](grey))
    assert np.array_equal(drawn, np.asarray(FUNCTIONS[name](grey / float(full))))


def test_a_mask_of_zeros_and_ones_and_a_float_picture_stay_as_they_were():
    mask = np.zeros((60, 60), np.uint8)
    mask[20:40, 20:40] = 1
    assert f.draw_line(mask, (1, 1), (5, 1), color=0.5)[30, 30] == 1.0
    grey = np.random.default_rng(0).random((60, 60))
    assert np.array_equal(f.draw_line(grey, (1, 1), (5, 1), color=0.5)[10:], grey[10:])
