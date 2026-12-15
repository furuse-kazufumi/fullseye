# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""Real-endpoint runs (実数ラン), image Domains and run morphology -- first implementation.

EXPERIMENTAL and not shipped in the wheel (pyproject lists packages explicitly and this
package is not listed).  Names, defaults and thresholds are provisional; see the design
memo ``docs/design/REALRUN_MORPHOLOGY_STRUCTURE.md`` (kept on its own design branch).

Modules:

* :mod:`realrun.runset` -- the N-D run set, frame/extent, quantisation, dense and legacy
  run-format conversions, set operations, translation, area;
* :mod:`realrun.se` -- structuring elements (row form + decomposition): box, cross,
  line, disc and ball (exact digital disc/ball by default, polygon/polyhedron with
  ``exact=False``);
* :mod:`realrun.morph` -- binary dilation/erosion/opening/closing/top-hat/hit-or-miss on
  runs, with the dense switch (H-2) and its path record;
* :mod:`realrun.grey` -- image with a Domain and grey morphology (box or flat element) inside it;
* :mod:`realrun.family` -- region families (several regions in one value, e.g. after
  labelling): batched per-element morphology, features, element-wise set operations,
  merge (``union_all``), split (``connection``), label images and selection, and which
  elements touch with their contact and overlap (``element_adjacency``);
* :mod:`realrun.region` -- region operations on runs: boundaries, holes / fill-up, clip,
  bounding rectangle, point tests, border clearing, run-length filtering and statistics,
  exact boundary measure and moments, partition into cells, Euler number, mirror,
  zoom, transpose and rank regions;
* :mod:`realrun.distance` -- exact distance transforms (euclidean, city-block,
  chessboard), signed distance, the closest-point transform, point-to-region
  distances, the Hausdorff distance, the shortest distance between two regions and the
  nearest other element of every element of a family;
* :mod:`realrun.geodesic` -- geodesic dilation and erosion, and reconstruction;
* :mod:`realrun.hull` -- exact convex hull of 2-D regions, convex fill, convexity,
  diameter, smallest rotated rectangle and smallest circle; the exact 3-D hull and its
  volume;
* :mod:`realrun.contour` -- exact outlines of 2-D regions as rectilinear polygons
  (outer and hole contours), their signed areas and lengths, and the outer contour
  through border pixel centres;
* :mod:`realrun.inner` -- largest shapes inside a 2-D region: the inner circle (pixel
  centres) and the largest axis-parallel rectangle (exact);
* :mod:`realrun.shape` -- shape features of 2-D solid regions: circularity, roundness,
  third-order central moments, Hu's invariants and the Cauchy-Crofton perimeter on 8 lattice
  directions;
* :mod:`realrun.invariants` -- moment invariants in HALCON's published forms (area or
  pixel-centre sampling) and the thickness along the main axis;
* :mod:`realrun.thin` -- thinning and thickening by hit-or-miss pairs and Golay letters
  (one pass, or repeated until nothing changes), and the Zhang-Suen skeleton;
* :mod:`realrun.skelgraph` -- end points, junction points and branches of thin line
  sets (the post-processing of a skeleton);
* :mod:`realrun.granulo` -- the morphological skeleton by openings (Lantuejoul) and its
  exact reconstruction, granulometry and pattern spectrum, area opening and closing,
  opening and closing by reconstruction;
* :mod:`realrun.grow` -- growing the elements of a family into the free space around them
  (expand_regions, influence_zones);
* :mod:`realrun.nd` -- shadows along an axis, sections at a coordinate, and extrusion of
  an n-D region into n+1 axes (project, slice_at, extrude);
* :mod:`realrun.scanfill` -- scan fill of polygons into runs at row centres (the paint entry;
  nonzero or even-odd rule, nearest / inner / outer rounding);
* :mod:`realrun.mapchain` -- several translate / mirror / zoom moves in one pass, same result
  as one call per move (exact moves are folded into one row map and one endpoint map);
* :mod:`realrun.surface` -- 3-D surface area, enclosed volume and sphericity on the 0.5 iso-surface of
  voxel-centre samples (marching cubes, real endpoints hit exactly along the last axis), and
  the Cauchy-Crofton area on 13 lattice directions as a separate measure, the mean breadth from
  the Euler numbers of planar sections on the same directions, and the four intrinsic volumes
  (three for a 2-D region);
* :mod:`realrun.medial` -- the medial axis (centres of the inscribed balls that cover the region)
  and its exact reconstruction, and the split of blobs that touch through narrow necks.
* :mod:`realrun._native` -- optional ctypes layer, used only when it matches numpy.
"""
from __future__ import annotations

from .contour import contour_length, contours, pixel_contour, polygon_area
from .distance import (distance_transform, hausdorff_distance, min_distance, nearest_element,
                       point_distance, signed_distance)
from .family import (RunFamily, area, bbox, centroid, concat, connection, count,
                     drop_empty, element_adjacency, family_of, features, from_labels,
                     intersection_all, is_connected, is_disjoint, is_empty, is_family, only,
                     select, select_shape, sort_by, to_labels, union_all)
from .geodesic import geodesic_dilate, geodesic_erode, reconstruct
from .grey import (DomainImage, change_domain, crop_domain, full_domain, get_domain,
                   grey_closing, grey_dilate, grey_erode, grey_opening, reduce_domain)
from .hull import (convex_fill, convex_hull, convex_hull3, convexity, diameter, hull_area,
                   hull_volume, smallest_circle, smallest_rectangle2)
from .inner import inner_circle, inner_rectangle1
from .morph import (DENSE_RUNS_PER_ROW, bottom_hat, closing, dilate, erode, hit_or_miss,
                    last_path, opening, top_hat)
from .runset import (DEFAULT_QUANTUM, Frame, RunSet, complement, difference, intersection,
                     symmetric_difference, translate, union)
from .region import (boundary, boundary_measure, clear_border, clip, contains, rank_region,
                     euler_number, fill_up, fill_up_shape, gradient, holes, mirror, moments,
                     partition, partition_dynamic, rectangle, run_lengths, run_stats,
                     runlength_distribution, select_point, select_runs, select_shape_std,
                     transpose, zoom)
from .se import (StructElem, ball, box, cross, disc, from_footprint, from_rows, line,
                 polygon_lengths, sphere)
from .shape import central_moments, circularity, hu_moments, perimeter_crofton, roundness
from .invariants import (moments_2nd_invar, moments_2nd_rel_invar, moments_3rd_invar,
                         moments_central_invar, region_thickness)
from .skelgraph import skeleton_endpoints, skeleton_junctions, split_skeleton
from .granulo import (area_close, area_open, closing_by_reconstruction, granulometry,
                      morph_skeleton, morph_skeleton_reconstruct, opening_by_reconstruction,
                      pattern_spectrum, size_map)
from .grow import expand_regions, influence_zones
from .nd import extrude, project, slice_at
from .scanfill import scan_fill
from .mapchain import map_chain
from .surface import (intrinsic_volumes, iso_surface, mean_breadth, mesh_volume, sphericity,
                      sphericity_crofton, surface_area, surface_area_crofton)
from .medial import medial_axis, medial_axis_reconstruct, split_touching
from .thin import (GOLAY_LETTERS, golay_elements, skeleton, thickening, thickening_golay,
                   thickening_seq, thinning, thinning_golay, thinning_seq)

__all__ = [
    "DEFAULT_QUANTUM", "DENSE_RUNS_PER_ROW", "DomainImage", "Frame", "GOLAY_LETTERS",
    "RunFamily", "RunSet", "StructElem", "area", "area_close", "area_open", "ball", "bbox",
    "bottom_hat", "boundary", "boundary_measure", "box", "central_moments", "centroid",
    "change_domain", "circularity", "clear_border", "clip", "closing",
    "closing_by_reconstruction", "complement", "concat", "connection", "contains",
    "contour_length", "contours", "convex_fill", "convex_hull", "convex_hull3",
    "convexity", "count", "crop_domain", "cross", "diameter", "difference", "dilate",
    "disc", "distance_transform", "drop_empty", "element_adjacency", "erode",
    "euler_number", "expand_regions", "extrude", "family_of", "features", "fill_up",
    "fill_up_shape", "from_footprint", "from_labels", "from_rows", "full_domain",
    "geodesic_dilate", "geodesic_erode", "get_domain", "golay_elements", "gradient",
    "granulometry", "grey_closing", "grey_dilate", "grey_erode", "grey_opening",
    "hausdorff_distance", "hit_or_miss", "holes", "hu_moments", "hull_area", "hull_volume",
    "influence_zones", "inner_circle", "inner_rectangle1", "intersection",
    "intersection_all", "intrinsic_volumes", "is_connected", "is_disjoint", "is_empty",
    "is_family", "iso_surface", "last_path", "line", "map_chain", "mean_breadth",
    "medial_axis", "medial_axis_reconstruct", "mesh_volume", "min_distance", "mirror",
    "moments", "moments_2nd_invar", "moments_2nd_rel_invar", "moments_3rd_invar",
    "moments_central_invar", "morph_skeleton", "morph_skeleton_reconstruct",
    "nearest_element", "only", "opening", "opening_by_reconstruction", "partition",
    "partition_dynamic", "pattern_spectrum", "perimeter_crofton", "pixel_contour",
    "point_distance", "polygon_area", "polygon_lengths", "project", "rank_region",
    "reconstruct", "rectangle", "reduce_domain", "region_thickness", "roundness",
    "run_lengths", "run_stats", "runlength_distribution", "scan_fill", "select",
    "select_point", "select_runs", "select_shape", "select_shape_std", "signed_distance",
    "size_map", "skeleton", "skeleton_endpoints", "skeleton_junctions", "slice_at",
    "smallest_circle", "smallest_rectangle2", "sort_by", "sphere", "sphericity",
    "sphericity_crofton", "split_skeleton", "split_touching", "surface_area",
    "surface_area_crofton", "symmetric_difference", "thickening", "thickening_golay",
    "thickening_seq", "thinning", "thinning_golay", "thinning_seq", "to_labels", "top_hat",
    "translate", "transpose", "union", "union_all", "zoom"
]
