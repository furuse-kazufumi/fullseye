"""曲線幅の回帰試験 / Regression tests for curved width."""

import numpy as np
import pytest
from scipy.ndimage import gaussian_filter
from scipy.optimize import brentq
from scipy.special import ndtr

import fullseye as fs


def _stripe():
    """画素面積を積分した水平帯 / Horizontal stripe with exact pixel coverage."""
    row = np.arange(64)[:, None]
    coverage = np.clip(np.minimum(row + 0.5, 33.75) - np.maximum(row - 0.5, 25.25), 0, 1)
    return np.broadcast_to(0.15 + 0.7 * coverage, (64, 100)).copy()


@pytest.mark.parametrize("bright", [True, False])
def test_signed_edges_width_and_extrema(bright):
    image = _stripe()
    path = [[29.5, 10], [29.5, 40], [29.5, 89]]
    result = fs.ledger.measure_curved_width(image if bright else 1 - image, path)
    assert np.all(result["valid"])
    np.testing.assert_allclose(result["width"], 8.5, atol=0.16)
    np.testing.assert_allclose(result["left"][:, 0] - result["center"][:, 0], -4.25, atol=0.08)
    np.testing.assert_allclose(result["right"][:, 0] - result["center"][:, 0], 4.25, atol=0.08)
    assert np.all((0 < result["quality"]) & (result["quality"] <= 1))
    np.testing.assert_array_equal(result["reason"], np.zeros(len(result["width"]), dtype=np.uint8))
    for field, get in (("narrowest", np.argmin), ("widest", np.argmax)):
        index = get(result["width"])
        assert result[field]["index"] == index
        np.testing.assert_array_equal(result[field]["center"], result["center"][index])
        assert result[field]["width"] == result["width"][index]
    reverse = fs.ledger.measure_curved_width(image, path[::-1])
    np.testing.assert_allclose(reverse["left"][::-1], result["right"])
    np.testing.assert_allclose(reverse["distance"], result["distance"])


@pytest.mark.parametrize("damage", ["gap", "border", "masked", "half", "crossing"])
def test_missing_pair_is_explicit(damage):
    image = _stripe()
    mask = np.ones_like(image, dtype=bool)
    if damage == "gap":
        image[:, 30:65] = 0.15
    elif damage == "border":
        image, mask = image[27:], mask[27:]
    elif damage == "masked":
        mask[:29, 30:65] = False
        image[~mask] = np.nan
    elif damage == "half":
        image[:30, 30:65] = 0.15
    else:
        image[:, 30:65] = 0.85
    row = 2.5 if damage == "border" else 29.5
    result = fs.ledger.measure_curved_width(image, [[row, 12], [row, 86]], mask=mask)
    hidden = (result["center"][:, 1] > 38) & (result["center"][:, 1] < 58)
    assert not result["valid"][hidden].any()
    assert (result["status"][hidden] == "missing").all()
    if damage in ("gap", "border", "masked"):
        code = {"gap": 1, "border": 4, "masked": 3}[damage]
        stations = np.flatnonzero(hidden)
        assert result["reason"][stations[len(stations) // 2]] == code
    for field in ("left", "right", "width"):
        assert np.isnan(result[field][hidden]).all()
    assert (result["quality"][hidden] == 0).all()
    if damage == "border":
        assert result["narrowest"] is None and result["widest"] is None
    else:
        assert result["valid"][:8].all()
        assert result["valid"][-8:].all()


def test_suspect_overlap_keeps_width_and_prevents_confirmation():
    image = _stripe()
    image[16:44, 45:52] = 0.85
    path = [[29.5, 12], [29.5, 84]]
    for step in (1., 3., 6., 12.):
        table = fs.ledger.measure_curved_width(image, path, step=step)
        included = fs.ledger.measure_curved_width(image, path, step=step, include_suspect=True)
        i = np.flatnonzero(table["center"][:, 1] == 48).item()
        assert table["status"][i] == "suspect" and table["reason"][i] == 6
        assert table["valid"][i] and table["quality"][i] > 0
        np.testing.assert_allclose(table["width"][i], 28., atol=0.2)
        np.testing.assert_allclose(table["widest"]["width"], 8.5, atol=0.2)
        assert table["extrema_confirmed"] == {"narrowest": False, "widest": False}
        assert included["widest"]["width"] == table["widest"]["width"]
        np.testing.assert_allclose(included["suspect_extrema"]["widest"]["width"], 28., atol=0.2)
        for key in ("width", "left", "right", "status", "reason"):
            np.testing.assert_array_equal(table[key], included[key])


def test_extrema_select_good_stations_on_short_paths():
    image = _stripe()
    for step in (0.2, 0.85, 2.):
        short = fs.ledger.measure_curved_width(image, [[29.5, 18.4], [29.5, 20.]], step=step)
        assert (short["status"] == "good").all()
        np.testing.assert_allclose([short["narrowest"]["width"], short["widest"]["width"]], 8.5, atol=0.16)
        assert short["extrema_confirmed"] == {"narrowest": False, "widest": False}
        assert short["smallest_visible"]["length_px"] > short["distance"][-1]
        long = fs.ledger.measure_curved_width(image, [[29.5, 18.4], [29.5, 20.95]], step=step)
        np.testing.assert_allclose([long["narrowest"]["width"], long["widest"]["width"]], 8.5, atol=0.16)


def test_curved_ground_truth_example():
    from examples.example_curved_width import main

    main()


def test_typed_run_with_byte_image_and_nonunit_step():
    image = np.round(255 * _stripe()).astype(np.uint8)
    result, notes = fs.op_run("measure_curved_width", image, [[29.5, 14], [29.5, 23]], step=4.0)
    assert len(notes) == 1 and "exceeds the shortest visible length" in notes[0]
    assert not any(result["extrema_confirmed"].values()) and 0. < result["smallest_visible"]["length_px"] < 4.
    np.testing.assert_array_equal(result["distance"], [0, 4, 8, 9])
    np.testing.assert_array_equal(result["center"][:, 1], [14, 18, 22, 23])
    np.testing.assert_allclose(result["width"], 8.5, atol=0.16)


def test_help_and_contrast_units():
    name = "measure_curved_width"
    assist = fs.op_assist(name, measure=False)
    assert "extrema_confirmed" in assist["doc"] and "smallest_visible" in assist["doc"]
    assert "gen_circle_contour_xld" in assist["doc"]
    params = {p["name"]: p for p in assist["params"]}
    assert params["centerline"]["required"]
    assert params["centerline"]["container"]["shape"] == (None, 2)
    assert params["mask"]["container"]["shape"] == (None, None)
    assert params["mask"]["kind"] == "bool"
    assert params["include_suspect"]["kind"] == "bool"
    assert params["polarity"]["choices"] == ["auto", "bright", "dark"]
    assert "2×2" in params["image"]["doc"]
    for key in ("step", "search_radius", "min_contrast"):
        assert "strictly positive" in params[key]["doc"]

    line = [[29.5, 12], [29.5, 86]]
    raw = np.round((_stripe() - 0.15) * (19 / 0.7))
    byte, notes = fs.op_run(name, raw.astype(np.uint8), centerline=line, mask=np.ones(raw.shape, bool))
    assert not notes and byte["valid"].all()
    np.testing.assert_allclose(byte["width"], 8.5, atol=0.16)
    for image, threshold in ((raw.astype(np.uint16), 0.1), (raw * 1e-14, 1e-15)):
        scaled = fs.ledger.measure_curved_width(image, line, min_contrast=threshold)
        np.testing.assert_array_equal(scaled["reason"], byte["reason"])
        np.testing.assert_allclose(scaled["width"], byte["width"], atol=1e-10)
        np.testing.assert_allclose(scaled["standard_error"], byte["standard_error"], atol=1e-10)


def test_mask_between_good_stations_prevents_confirmation():
    image = gaussian_filter(_stripe(), 1.4)
    path = [[29.5, 12], [29.5, 84]]
    clear = fs.ledger.measure_curved_width(image, path, step=4.)
    assert all(clear["extrema_confirmed"].values()) and clear["smallest_visible"]["length_px"] > 4.
    mask = np.ones_like(image, dtype=bool)
    mask[29:31, 46] = False
    hidden = fs.ledger.measure_curved_width(image, path, step=4., mask=mask)
    assert (hidden["status"] == "good").all()
    np.testing.assert_allclose(hidden["width"], clear["width"], atol=0.17)
    assert len(hidden["extrema_confirmed"]) == 2
    assert not any(hidden["extrema_confirmed"].values())


def _integrated_band(top, bottom, shape=(72, 100)):
    """水平区間の画素面積 / Exact vertical coverage for the given bounds."""
    rows = np.arange(shape[0])[:, None]
    area = np.clip(np.minimum(rows + 0.5, bottom) - np.maximum(rows - 0.5, top), 0, 1)
    return np.broadcast_to(area, shape)


def test_competing_shading_pairs_and_neighbour_support():
    row = 34.3
    path = [[row, 12], [row, 87]]
    image = 0.12 + 0.18 * _integrated_band(row - 10.3, row + 10.3)
    y = np.arange(image.shape[0])[:, None] - row
    shade = 0.54 * np.exp(-0.5 * (y / 1.7)**2)
    ambiguous = fs.ledger.measure_curved_width(image + shade, path, polarity="bright")
    assert (ambiguous["status"] == "suspect").all()
    assert ambiguous["valid"].all() and ambiguous["widest"] is None
    unshaded = fs.ledger.measure_curved_width(image, path, polarity="bright")
    assert unshaded["valid"].all()
    np.testing.assert_allclose(unshaded["width"], 20.6, atol=0.17)

    local_light = shade * (abs(np.arange(image.shape[1]) - 50) <= 1)
    supported = fs.ledger.measure_curved_width(image + local_light, path, polarity="bright")
    assert supported["valid"][38]
    np.testing.assert_allclose(supported["width"][38], 20.6, atol=0.17)


def test_partial_occlusion_and_near_touching_neighbour():
    row, boundary = 34.77, 39.47
    path = [[row, 12], [row, 87]]
    target = _integrated_band(row - 4.7, boundary)
    near = _integrated_band(boundary + 0.10, boundary + 7.70)
    far = _integrated_band(boundary + 3, boundary + 10.6)
    fused = fs.ledger.measure_curved_width(target + near, path, polarity="bright")
    assert np.all(fused["reason"] == 2)
    assert np.all(fused["status"] == "suspect") and fused["valid"].all()
    separated = fs.ledger.measure_curved_width(target + far, path, polarity="bright")
    assert separated["valid"].all()
    np.testing.assert_allclose(separated["width"], 9.4, atol=0.22)

    width = 14.2
    columns = np.arange(target.shape[1])
    cutout = (28 <= columns) & (columns <= 68)
    image = _integrated_band(row - width / 2, row + width / 2 - 3.8 * cutout)
    cut = fs.ledger.measure_curved_width(image, path, polarity="bright")
    np.testing.assert_array_equal(cut["reason"][[16, 56]], [6, 6])
    assert (cut["status"][[0, 38, -1]] == "good").all()
    np.testing.assert_allclose(cut["width"][38], 10.4, atol=0.17)
    np.testing.assert_allclose(cut["width"][[0, -1]], width, atol=0.17)


@pytest.mark.parametrize("step", [0.2, 0.73, 2.])
def test_blurred_step_keeps_its_two_resolved_sides(step):
    row, shape = 33.62, (74, 122)
    cols = np.arange(shape[1])
    narrow = _integrated_band(row - 6.35, row + 4.45, shape)
    wide = _integrated_band(row - 6.35, row + 9.25, shape)
    for jump in (55.08, 55.64):
        fraction = np.clip(cols + .5 - jump, 0, 1)
        image = 0.14 + 0.75 * gaussian_filter(narrow * (1 - fraction) + wide * fraction, 1.05)
        table = fs.ledger.measure_curved_width(image, [[row, 14.39], [row, 104.15]], step=step)
        across_jump = table["center"][:, 1] - jump
        near = np.abs(across_jump) < 1.2
        assert near.any() and (table["reason"][near] == 6).all()
        for side, truth in ((across_jump < -5., 10.8), (across_jump > 5., 15.6)):
            assert side.any() and (table["status"][side] == "good").all()
            np.testing.assert_allclose(table["width"][side] - truth, 0., atol=0.23)
        np.testing.assert_allclose([table["narrowest"]["width"], table["widest"]["width"]], [10.8, 15.6], atol=0.23)


def test_edge_direction_distinguishes_crossing_from_continuous_bulge():
    row = 34.3
    path = [[row, 12], [row, 127]]
    shape = (72, 140)
    x = np.arange(shape[1]) - 70
    phase = np.clip(x / 12, -1, 1)
    width = 9.2 + 12 * (1 + np.cos(np.pi * phase)) / 2
    bulge = _integrated_band(row - width / 2, row + width / 2, shape)
    expanded = fs.ledger.measure_curved_width(bulge, path, polarity="bright")
    assert expanded["status"][58] == "good"
    np.testing.assert_allclose(expanded["width"][58], 21.2, atol=0.17)

    target = _integrated_band(row - 5.65, row + 5.65, shape)
    other = _integrated_band(row + 0.4 * x - 10.34, row + 0.4 * x + 10.34, shape)
    crossed = fs.ledger.measure_curved_width(np.maximum(target, other), path, polarity="bright")
    assert crossed["status"][58] == "suspect" and crossed["reason"][58] == 10
    assert crossed["valid"][0] and crossed["valid"][-1]
    np.testing.assert_allclose(crossed["width"][[0, -1]], 11.3, atol=0.17)


def test_persistent_dip_beats_noise_at_fixed_sections():
    row = 32.6
    path = [[row, 8], [row, 92]]
    shape = (67, 101)
    rows, cols = np.ogrid[:shape[0], :shape[1]]
    image = 45 + 123 * _integrated_band(row - 7.7, row + 7.7, shape)
    image += np.random.default_rng(265).normal(0, 3, shape)
    dip = 19 * np.exp(-0.5 * ((rows - row - 1.6) / 0.8)**2)
    for step in (1., 4., 7.):
        i = int(28 / step)
        col = path[0][1] + i * step
        single = fs.ledger.measure_curved_width(image - dip * (cols == col), path, step=step, min_contrast=10)
        repeated = fs.ledger.measure_curved_width(image - dip * (np.abs(cols - col) <= 3), path,
                                                  step=step, min_contrast=10)
        assert single["status"][i] == "good"
        assert repeated["status"][i] == "suspect" and repeated["reason"][i] == 8
        np.testing.assert_allclose([single["width"][i], repeated["width"][i]], 15.4, atol=0.4)


def test_blurred_band_is_corrected_and_stays_suspect():
    center, width, sigma = 31.27, 2.75, 1.82
    rows = np.arange(65)[:, None] + (np.arange(24) + 0.5) / 24 - 0.5 - center
    signal = ndtr((rows + width / 2) / sigma) - ndtr((rows - width / 2) / sigma)
    image = np.broadcast_to(0.16 + signal.mean(axis=1, keepdims=True), (65, 106))
    table = fs.ledger.measure_curved_width(image, [[center, 12], [center, 92]], step=2.8)
    assert table["valid"].all() and (table["status"] == "suspect").all()
    assert (table["reason"] == 7).all() and table["narrowest"] is None
    np.testing.assert_allclose(table["width"], width, atol=0.3)
    np.testing.assert_allclose(table["blur_sigma"], sigma, atol=0.2)


def test_noisy_thin_band_reports_a_width_standard_error():
    center, width, sigma = np.array([40.31, 51.28]), 6.2, 1.8
    angle = np.deg2rad(22.5)
    normal = np.array([np.cos(angle), -np.sin(angle)])
    rows, cols = np.ogrid[:81, :108]
    signed = normal[0] * (rows - center[0]) + normal[1] * (cols - center[1])
    sub = (np.arange(6) + 0.5) / 6 - 0.5
    signal = sum(ndtr((signed + dr * normal[0] + dc * normal[1] + width / 2) / sigma)
                 - ndtr((signed + dr * normal[0] + dc * normal[1] - width / 2) / sigma)
                 for dr in sub for dc in sub) / sub.size**2
    path = center + np.outer([-38., 39.], [-normal[1], normal[0]])
    error, standard_error = [], []
    for seed in range(67130, 67136):
        image = 44 + 66 * signal + np.random.default_rng(seed).normal(0, 6, signal.shape)
        table = fs.ledger.measure_curved_width(image, path, polarity="bright")
        good = table["status"] == "good"
        error.extend(np.abs(table["width"][good] - width))
        standard_error.extend(table["standard_error"][good])
    error, standard_error = np.asarray(error), np.asarray(standard_error)
    assert len(error) > 5 and np.isfinite(standard_error).all()
    assert np.mean(error <= standard_error) >= .60
    assert np.mean(error <= 2 * standard_error) >= .85


def test_nominal_line_can_drift_across_a_straight_band():
    row, shape = 34.7, (72, 100)
    cols = np.arange(shape[1])
    middle = row + 0.11 * (cols - 52.)
    sub = (np.arange(16) + 0.5) / 16 - 0.5
    image = sum(_integrated_band(middle + .11 * x - 9.3, middle + .11 * x + 9.3, shape)
                for x in sub) / sub.size
    table = fs.ledger.measure_curved_width(image, [[row, 32.], [row, 72.]], polarity="bright")
    assert (table["status"] == "good").all()
    np.testing.assert_allclose(table["width"] - 18.6, 0., atol=0.22)


def test_obstruction_past_the_centre_can_hide_one_edge():
    row, shape = 39.25, (77, 100)
    image = _integrated_band(row - 13.2, row + 13.2, shape)
    line = [[row, 13.], [row, 87.]]
    mask = np.broadcast_to(np.arange(shape[0])[:, None] < 49, shape)
    hidden = fs.ledger.measure_curved_width(image, line, mask=mask)
    cropped = fs.ledger.measure_curved_width(image[:49], line)
    for table, reason in ((hidden, 3), (cropped, 4)):
        assert (table["reason"] == reason).all()
        assert np.isnan(table["width"]).all()


def test_supplied_bend_can_have_two_edges_tilted_in_same_direction():
    shape = (130, 152)
    width = 51.6

    def row(x):
        return 57.3 + 4.6 * np.sin((x - 37.1) / 9.4) + 0.11 * (x - 74)

    columns = np.arange(shape[1])
    sub = (np.arange(24) + 0.5) / 24 - 0.5
    image = sum(_integrated_band(row(columns + x) - width / 2, row(columns + x) + width / 2, shape)
                for x in sub) / sub.size
    x = np.linspace(24, 131, 420)
    table = fs.ledger.measure_curved_width(image, np.column_stack((row(x), x)), step=1.7)
    assert table["valid"].all()
    truth = []
    for _, col in table["center"]:
        slope = (4.6 / 9.4) * np.cos((col - 37.1) / 9.4) + 0.11
        nr, nc = np.array([1., -slope]) / np.hypot(1., slope)

        def edge(offset, sign):
            return row(col) + nr * offset - row(col + nc * offset) - sign * width / 2

        truth.append(brentq(edge, 0, 40, args=(1,)) - brentq(edge, -40, 0, args=(-1,)))
    np.testing.assert_allclose(table["width"], truth, atol=0.2)


def test_closed_ring_uses_same_sampling_and_rejection_after_rotation():
    origin = np.array([55.2, 57.6])
    radius = 31.6
    rows, cols = np.ogrid[:112, :120]
    sub = (np.arange(12) + 0.5) / 12 - 0.5
    image = np.zeros((112, 120))
    for dr in sub:
        for dc in sub:
            r, c = rows - origin[0] + dr, cols - origin[1] + dc
            half = np.where(np.abs(np.arctan2(r, c)) < 0.14, 10.8, 4.7)
            image += np.abs(np.hypot(r, c) - radius) < half
    angles = np.arange(256) * (2 * np.pi / 256)
    ring = origin + radius * np.column_stack((np.sin(angles), np.cos(angles)))
    results = []
    for offset in (0, 67, 131):
        path = np.roll(ring, offset, axis=0)
        results.append(fs.ledger.measure_curved_width(image / sub.size**2, np.r_[path, path[:1]], step=1.37))
    first = results[0]
    for name in ("center", "distance", "left", "right", "width", "reason"):
        np.testing.assert_array_equal(first[name], results[1][name])
        np.testing.assert_array_equal(first[name], results[2][name])
    assert first["valid"].sum() > 130
    assert first["reason"][0] == first["reason"][-1] == 0
    np.testing.assert_allclose(first["width"][[0, -1]], 9.4, atol=0.17)


def test_blurred_uniform_ring_has_no_shading_and_confirms_across_seam():
    origin, radius, width = np.array([48.24, 52.95]), 25.83, 12.1
    sub = 6
    row = (np.arange(99 * sub) + .5) / sub - .5 - origin[0]
    col = (np.arange(105 * sub) + .5) / sub - .5 - origin[1]
    band = np.abs(np.hypot(row[:, None], col[None, :]) - radius) < width / 2
    image = gaussian_filter(band.astype(float), 2.5 * sub).reshape(99, sub, 105, sub).mean(axis=(1, 3))
    angles = np.arange(193) * (2 * np.pi / 193)
    path = origin + radius * np.column_stack((-np.cos(angles), np.sin(angles)))
    path = np.r_[path, path[:1]]
    table = fs.ledger.measure_curved_width(image, path, step=1.3)
    assert (table["status"] == "good").all() and all(table["extrema_confirmed"].values())
    np.testing.assert_allclose(table["width"], width, atol=0.1)
    np.testing.assert_array_equal(table["standard_error"][[0, -1]], np.repeat(table["standard_error"][0], 2))

    mask = np.ones_like(image, dtype=bool)
    mask[round(path[0, 0] - width / 2), round(path[0, 1])] = False
    concealed = fs.ledger.measure_curved_width(image, path, step=1.3, mask=mask)
    assert concealed["status"][0] == concealed["status"][-1] == "missing"
    assert len(concealed["extrema_confirmed"]) == 2
    assert not any(concealed["extrema_confirmed"].values())


def test_closed_band_at_the_normal_fold_cannot_supply_extrema():
    origin = np.array([33.12, 38.47])
    radius, width = 10.15, 18.6
    rows, cols = np.ogrid[:72, :79]
    sub = (np.arange(16) + .5) / 16 - .5
    image = np.zeros((72, 79))
    for dr in sub:
        for dc in sub:
            image += np.abs(np.hypot(rows + dr - origin[0], cols + dc - origin[1]) - radius) < width / 2
    angle = np.linspace(0., 2 * np.pi, 361)
    path = origin + radius * np.column_stack((np.sin(angle), np.cos(angle)))
    path[-1] = path[0]
    table = fs.ledger.measure_curved_width(image / sub.size**2, path, step=0.93)
    assert table["valid"].sum() > 40
    assert (table["reason"][table["valid"]] == 11).all()
    assert table["narrowest"] is None and table["widest"] is None


@pytest.mark.parametrize(("ratio", "reason"), [(0.3, 11), (0.55, 11), (0.8, 2), (0.98, 2),
                                               (1.21, 0), (1.35, 0), (1.5, 0)])
def test_open_path_through_a_folded_circular_band(ratio, reason):
    """円弧に沿う幅の折り返しを検出 / Detect folded widths on an open path along a circular band."""
    origin = np.array([43.31, 46.62])
    half_width = 12.7
    radius = ratio * half_width
    rows, cols = np.ogrid[:89, :95]
    sub = (np.arange(12) + 0.5) / 12 - 0.5
    image = np.zeros((89, 95))
    for dr in sub:
        for dc in sub:
            # 内半径が負なら帯は円板になる / A negative inner radius collapses the band to a disk.
            image += np.abs(np.hypot(rows + dr - origin[0], cols + dc - origin[1]) - radius) < half_width
    image = gaussian_filter(image / sub.size**2, 0.55)
    path = fs.vision.contour.gen_circle_contour_xld(
        *origin, radius, n=141, start=-0.67, end=0.72, shape=image.shape)["cs"][0]
    assert np.all(np.diff(path[:, 0]) > 0)
    table = fs.ledger.measure_curved_width(image, path, step=0.73, include_suspect=True)
    assert table["valid"].all()
    assert (table["reason"] == reason).all()
    if ratio < 1:
        assert (table["status"] == "suspect").all()
        np.testing.assert_allclose(table["width"], 2 * (radius + half_width), atol=0.25)
        assert table["narrowest"] is None and table["widest"] is None
        assert len(table["extrema_confirmed"]) == 2
        assert not any(table["extrema_confirmed"].values())
        assert table["smallest_visible"] is None
        assert table["suspect_extrema"]["widest"]["width"] > 2 * half_width
    else:
        assert (table["status"] == "good").all()
        np.testing.assert_allclose(table["width"], 2 * half_width, atol=0.25)


def test_path_end_on_border_with_both_edges_visible():
    image = _stripe().T.copy()
    result = fs.ledger.measure_curved_width(image, [[0, 29.5], [99, 29.5]])
    assert result["valid"].all()
    np.testing.assert_allclose(result["width"], 8.5, atol=0.16)


@pytest.mark.parametrize("path", [None, [], [[29.5, 12]]])
def test_path_error_suggests_ordered_points(path):
    with pytest.raises(ValueError, match=r"centerline.*Click points in order.*gen_circle_contour_xld"):
        fs.ledger.measure_curved_width(_stripe(), path)
    with pytest.raises(ValueError, match=r"centerline.*Click points in order.*gen_circle_contour_xld"):
        fs.op_run("measure_curved_width", _stripe(), centerline=path)


def test_path_cannot_be_omitted():
    with pytest.raises(TypeError, match="centerline"):
        fs.ledger.measure_curved_width(_stripe())


@pytest.mark.parametrize(("image", "line", "options", "message"), [
    (np.zeros((5, 5, 3)), None, {}, "image"),
    (np.full((5, 5), np.inf), None, {}, "image"),
    (_stripe(), [[1, 2], [1, 2]], {}, "centerline"),
    (_stripe(), [[1, 2], [1, 3]], {"step": 0}, "step"),
    (_stripe(), [[1, 2], [1, 3]], {"step": np.complex128(1 + 2j)}, "step"),
    (_stripe(), None, {"polarity": "unknown"}, "polarity"),
    (_stripe(), None, {"mask": np.ones((5, 5), bool)}, "mask"),
    (_stripe(), None, {"include_suspect": 1}, "include_suspect"),
])
def test_rejects_bad_input(image, line, options, message):
    with pytest.raises(ValueError, match=message):
        fs.ledger.measure_curved_width(image, line, **options)
