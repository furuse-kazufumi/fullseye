# Copyright (c) 2026 Kazufumi Furuse. Licensed under the Apache License, Version 2.0 (see LICENSE).
"""模型の縁厚と空気間隔を検算する。 / Check example lens edge thicknesses and air gaps."""

from functools import partial

import numpy as np
import pytest

import chromconf
import lensconfig
import lensfile
import lensglobal
import lensopt
import lenssolve
import linescan
import optdraw
import raytrace
import raytrace3d
import telecentric


def _sag(surface, h):
    c = 1.0 / surface["R"]
    q = (1.0 + surface["k"]) * c * c
    sag = c * h**2 / (1.0 + np.sqrt(1.0 - q * h**2))
    for j, a in enumerate(surface["asph"]):
        sag = sag + a * h**(4 + 2 * j)
    return sag + surface.get("a2", 0.0) * h**2


def _radii(a, b, limit):
    # 円錐面の間隔の極値は端点か傾きが等しい点。 / Conic gaps are extremal at the ends or equal slopes.
    if any(s["asph"] or s.get("a2") for s in (a, b)):
        return np.linspace(0.0, limit, 2001)
    c1, c2 = 1.0 / a["R"], 1.0 / b["R"]
    q1, q2 = (1.0 + a["k"]) * c1**2, (1.0 + b["k"]) * c2**2
    denom = c2**2 * q1 - c1**2 * q2
    heights = [0.0, limit]
    if c1 * c2 > 0.0 and denom:
        h2 = (c2**2 - c1**2) / denom
        if 0.0 < h2 < limit**2:
            heights.append(np.sqrt(h2))
    return np.array(heights)


def _geometry_failures(system):
    if "records" in system:
        records = system["records"]
        frames = raytrace3d.noncoaxial_layout(system)["surfaces"]
        surfaces = [(frame["record"], records[frame["record"]], frame) for frame in frames]
        stop_ap = records[system["stop"]]["ap"]
    else:
        surfaces = [(i, s, None) for i, s in enumerate(system["surfaces"])]
        stop_ap = system["surfaces"][system["stop"]]["ap"]
    failures = []
    for (i, a, frame_a), (j, b, frame_b) in zip(surfaces, surfaces[1:]):
        if a.get("reflect", a["mirror"]) or b.get("reflect", b["mirror"]):
            continue
        ap_a, ap_b = a["ap"] or b["ap"] or stop_ap, b["ap"] or a["ap"] or stop_ap
        h = _radii(a, b, min(ap_a, ap_b))
        t = a["t"]
        glass = a["n_value"] != 1.0
        if frame_a is not None:
            axis = np.array(frame_a["rotation"])[:, 2]
            relative_axes = axis @ np.array(frame_b["rotation"])
            t = axis @ (np.array(frame_b["vertex"]) - frame_a["vertex"])
            if not np.allclose(relative_axes, [0.0, 0.0, 1.0]):
                # 傾斜した空気間隔は軸への投影で下から抑える。 / Bound tilted air gaps by axial projection.
                assert not glass
                sag_b = relative_axes[2] * _sag(b, ap_b)
                gap = t + min(0.0, sag_b) - ap_b * np.linalg.norm(relative_axes[:2]) - max(0.0, _sag(a, ap_a))
                if gap < 0.0:
                    failures.append(f"surfaces {i}-{j}: projected air gap {gap:.6f} mm")
                continue
        gap = np.min(t + _sag(b, h) - _sag(a, h))
        if glass:
            edge = t + _sag(b, ap_b) - _sag(a, ap_a)
            if edge <= 0.0:
                failures.append(f"surfaces {i}-{j}: glass edge {edge:.6f} mm")
        if gap < 0.0:
            medium = "glass" if glass else "air"
            failures.append(f"surfaces {i}-{j}: {medium} gap {gap:.6f} mm")
    return failures


@pytest.mark.parametrize("factory", [
    *[pytest.param(partial(raytrace.example_system, name), id=f"raytrace-{name}") for name in
      ("singlet", "doublet", "catalog_doublet", "asphere", "paraboloid", "sphere_mirror")],
    *[pytest.param(partial(raytrace3d.noncoaxial_example, name), id=f"raytrace3d-{name}") for name in
      ("folded_singlet", "periscope", "coaxial_doublet", "tilted_plate", "epi_beamsplitter", "scheimpflug",
       "off_axis_parabola")],
    *[pytest.param(partial(linescan.linescan_lens_example, name), id=f"linescan-{name}") for name in
      ("linescan", "cmount")],
    *[pytest.param(partial(telecentric.telecentric_lens, name), id=f"telecentric-{name}") for name in
      ("entocentric", "object", "bi")],
    pytest.param(lensfile.lens_file_system, id="bundled-lensfile"),
    pytest.param(lenssolve._example_doublet, id="lenssolve-doublet"),
    pytest.param(lensglobal._example_doublet, id="lensglobal-zero-thickness-seed",
                 marks=pytest.mark.xfail(strict=True, reason="The idealized zero-thickness seed crosses at the rim")),
    pytest.param(lambda: lensopt.bend_singlet()["system"], id="lensopt-bent-singlet"),
    pytest.param(lensconfig._example_system, id="lensconfig-zoom"),
    pytest.param(lambda: raytrace.lens_system(chromconf.DEFAULT_PROBE_SURFACES), id="chromconf-probe"),
])
def test_example_lens_geometry(factory):
    failures = _geometry_failures(factory())
    assert not failures, "\n".join(failures)


@pytest.mark.parametrize("kind", ["linescan", "cmount"])
def test_linescan_examples_can_be_drawn(kind):
    drawing = optdraw.lens_section_drawing(linescan.linescan_lens_example(kind))
    edges = drawing["values"]["edge_thickness"]
    assert len(edges) == 3
    assert all(e["edge_thickness_mm"] > 0.0 for e in edges)


@pytest.mark.parametrize("kind", ["linescan", "cmount"])
def test_linescan_examples_preserve_the_poc_profiles(kind):
    system = linescan.linescan_lens_example(kind)
    old_aperture = {"linescan": 17.0, "cmount": 7.0}[kind]
    previous = raytrace.lens_system(
        [dict(s, ap=old_aperture) if i != system["stop"] else s for i, s in enumerate(system["surfaces"])],
        stop=system["stop"], object_mm=system["object_mm"])
    heights = np.linspace(0.0, 28.672, 17)
    for grid in (heights, heights[::2]):
        before = linescan.lens_field_profile(previous, grid)
        after = linescan.lens_field_profile(system, grid)
        assert before
        assert after.keys() == before.keys()
        for key in before:
            assert np.asarray(after[key]).tobytes() == np.asarray(before[key]).tobytes(), key
