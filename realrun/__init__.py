# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Real-endpoint runs (実数ラン), image Domains and run morphology -- first implementation.

EXPERIMENTAL and not shipped in the wheel (pyproject lists packages explicitly and this
package is not listed).  Names, defaults and thresholds are provisional; see the design
memo ``docs/design/REALRUN_MORPHOLOGY_STRUCTURE.md`` (branch
``cloud/realrun-morphology-structure``).

Modules:

* :mod:`realrun.runset` -- the N-D run set, frame/extent, quantisation, dense and legacy
  run-format conversions, set operations, translation, area;
* :mod:`realrun.se` -- structuring elements (row form + decomposition): box, cross,
  line, polygonal/polyhedral disc/ball (default) and exact digital disc/ball;
* :mod:`realrun.morph` -- binary dilation/erosion/opening/closing/top-hat/hit-or-miss on
  runs, with the dense switch (H-2) and its path record;
* :mod:`realrun.grey` -- image with a Domain and grey box morphology inside it;
* :mod:`realrun._native` -- optional ctypes layer, used only when it matches numpy.
"""
from __future__ import annotations

from .grey import DomainImage, grey_closing, grey_dilate, grey_erode, grey_opening
from .morph import (DENSE_RUNS_PER_ROW, bottom_hat, closing, dilate, erode, hit_or_miss,
                    last_path, opening, top_hat)
from .runset import (DEFAULT_QUANTUM, Frame, RunSet, complement, difference, intersection,
                     translate, union)
from .se import (StructElem, ball, box, cross, disc, from_footprint, from_rows, line,
                 polygon_lengths, sphere)

__all__ = [
    "DEFAULT_QUANTUM", "DENSE_RUNS_PER_ROW", "DomainImage", "Frame", "RunSet", "StructElem",
    "ball", "bottom_hat", "box", "closing", "complement", "cross", "difference", "dilate",
    "disc", "erode", "from_footprint", "from_rows", "grey_closing", "grey_dilate",
    "grey_erode", "grey_opening", "hit_or_miss", "intersection", "last_path", "line",
    "opening", "polygon_lengths", "sphere", "top_hat", "translate", "union",
]
