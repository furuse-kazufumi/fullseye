import shapematch as sm
import numpy as np
import pytest
from scipy import ndimage


@pytest.mark.parametrize("origin,turn,scales", [((3, 16), 90, (1.0, 1.0)), ((-2, 8.5), 0, (1.5, 0.8))])
def test_shape_search_reports_the_taught_point(origin, turn, scales):
    template = np.zeros((19, 21))
    template[3:15, 4:7] = 0.9
    template[10:15, 7:15] = 0.55
    template[5:8, 12:17] = 0.35
    moved = ndimage.zoom(ndimage.rotate(template, turn, reshape=False), scales, order=1)
    image = np.zeros((55, 63))
    top = np.array([12, 18])
    image[12:12 + moved.shape[0], 18:18 + moved.shape[1]] = moved
    base = sm.create_shape_model(template)
    model = sm.set_shape_model_origin(base, *origin)
    angle = np.deg2rad(turn)
    c, s = np.cos(angle), np.sin(angle)
    rotated = np.array([[c, -s], [s, c]]) @ (origin - (np.array(template.shape) - 1) / 2)
    expected = top + (np.array(moved.shape) - 1) / 2 + rotated * (
        (np.array(moved.shape) - 1) / (np.array(template.shape) - 1)
    )
    if turn:
        control = sm.find_shape_model(base, image, angles=[turn], step=1)
        match = sm.find_shape_model(model, image, angles=[turn], step=1)
    else:
        sr, sc = scales
        control = sm.find_aniso_shape_model(base, image, scale_r=[sr], scale_c=[sc])
        match = sm.find_aniso_shape_model(model, image, scale_r=[sr], scale_c=[sc])
        multi = sm.find_aniso_shape_models(model, image, scale_r=[sr], scale_c=[sc], max_matches=1)
        np.testing.assert_allclose([multi["matches"][0][k] for k in ("row", "col")], expected, atol=1e-12, rtol=0)
    assert match["score"] == control["score"] > 0.99
    np.testing.assert_allclose([match["row"], match["col"], match["column"]],
                               [*expected, expected[1]], atol=1e-12, rtol=0)
    assert sm.get_shape_model_origin(model) == {"row": origin[0], "column": origin[1]}
    assert "origin" not in base
    image.fill(0)
    image[12:31, 18:39] = template
    expected = top + origin
    single = sm.find_shape_model(model, image, step=1, num_levels=0)
    many = sm.find_shape_models(model, image, step=1, max_matches=1)["matches"][0]
    for result in (single, many):
        np.testing.assert_array_equal([result["row"], result["col"]], expected)
    scaled = sm.find_scaled_shape_model(model, image, scales=[1.0], step=1)
    scaled_many = sm.find_scaled_shape_models(model, image, scales=[1.0], step=1, max_matches=1)
    generic = sm.find_generic_shape_model(model, image, step=1)
    deformable = sm.create_local_deformable_model(template)
    center_flow = sm.find_local_deformable_model(deformable, image)
    deformable["edge"] = model
    taught_flow = sm.find_local_deformable_model(deformable, image)
    for result in (scaled, scaled_many["matches"][0], generic, taught_flow):
        np.testing.assert_array_equal([result["row"], result["col"]], expected)
    for axis in ("row", "col"):
        np.testing.assert_array_equal(taught_flow["deformation"][axis], center_flow["deformation"][axis])


@pytest.mark.parametrize("top,origin", [((8, 15), (4, 7)), ((15, 20), (8, 5))])
def test_integral_taught_positions_index_the_image(top, origin):
    template = np.zeros((13, 17))
    template[2:11, 3:7] = 1
    template[8:11, 7:14] = 0.6
    image = np.zeros((43, 51))
    r, c = top
    image[r:r + 13, c:c + 17] = template
    model = sm.set_shape_model_origin(sm.create_shape_model(template), *origin)
    result = sm.find_shape_model(model, image, step=1, num_levels=0)
    multiple = sm.find_shape_models(model, image, step=1, max_matches=1)["matches"][0]
    pixels = np.arange(image.size).reshape(image.shape)
    for match in (result, multiple):
        assert pixels[match["row"], match["col"]] == pixels[r + origin[0], c + origin[1]]
        assert match["column"] == match["col"]
