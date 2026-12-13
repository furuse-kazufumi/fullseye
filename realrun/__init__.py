# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Real-endpoint runs (実数ラン), image Domains and run morphology -- first implementation.

EXPERIMENTAL and not shipped in the wheel (pyproject lists packages explicitly and this
package is not listed).  Names, defaults and thresholds are provisional; see the design
memo ``docs/design/REALRUN_MORPHOLOGY_STRUCTURE.md`` (kept on its own design branch).

Modules:

* :mod:`realrun.runset` -- the N-D run set, frame/extent, quantisation, dense and legacy
  run-format conversions, set operations, translation, area;
* :mod:`realrun.se` -- structuring elements (row form + decomposition): box, cross,
  line, disc (polygon by default, exact digital disc on request), ball (exact digital ball
  by default, polyhedron on request);
* :mod:`realrun.morph` -- binary dilation/erosion/opening/closing/top-hat/hit-or-miss on
  runs, with the dense switch (H-2) and its path record;
* :mod:`realrun.grey` -- image with a Domain and grey box morphology inside it;
* :mod:`realrun.family` -- region families (several regions in one value, e.g. after
  labelling): batched per-element morphology, features, element-wise set operations,
  merge (``union_all``), split (``connection``), label images and selection;
* :mod:`realrun._native` -- optional ctypes layer, used only when it matches numpy.
"""
from __future__ import annotations

from .family import (RunFamily, area, bbox, centroid, concat, connection, count,
                     drop_empty, family_of, features, from_labels, intersection_all,
                     is_connected, is_disjoint, is_empty, is_family, only, select,
                     select_shape, sort_by, to_labels, union_all)
from .grey import DomainImage, grey_closing, grey_dilate, grey_erode, grey_opening
from .morph import (DENSE_RUNS_PER_ROW, bottom_hat, closing, dilate, erode, hit_or_miss,
                    last_path, opening, top_hat)
from .runset import (DEFAULT_QUANTUM, Frame, RunSet, complement, difference, intersection,
                     symmetric_difference, translate, union)
from .se import (StructElem, ball, box, cross, disc, from_footprint, from_rows, line,
                 polygon_lengths, sphere)

__all__ = [
    "DEFAULT_QUANTUM", "DENSE_RUNS_PER_ROW", "DomainImage", "Frame", "RunFamily", "RunSet",
    "StructElem", "area", "ball", "bbox", "bottom_hat", "box", "centroid", "closing",
    "complement", "concat", "connection", "count", "cross", "difference", "dilate", "disc",
    "drop_empty", "erode", "family_of", "features", "from_footprint", "from_labels",
    "from_rows", "grey_closing", "grey_dilate", "grey_erode", "grey_opening", "hit_or_miss",
    "intersection", "intersection_all", "is_connected", "is_disjoint", "is_empty",
    "is_family", "last_path", "line", "only", "opening", "polygon_lengths", "select",
    "select_shape", "sort_by", "sphere", "symmetric_difference", "to_labels", "top_hat",
    "translate", "union", "union_all",
]
