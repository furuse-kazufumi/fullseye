import fullseye as fs
import shapematch as sm
import numpy as np
import pytest


@pytest.mark.parametrize("shape,top", [((21, 23), (12, 16)), ((18, 25), (16, 20))])
def test_saved_shape_models_match_the_same_instances(tmp_path, shape, top):
    template = np.zeros(shape)
    template[3:15, 4:7] = 0.9
    template[10:15, 7:15] = 0.55
    template[5:8, 12:17] = 0.35
    scene = np.zeros((60, 70))
    r, c = top
    scene[r:r + shape[0], c:c + shape[1]] = template
    model = sm.create_shape_model(template)
    path = tmp_path / "shape.json"
    fs.save_json(model, "table", path)
    loaded, kind = fs.load_json(path)
    assert kind == "table"
    for find, kwargs in [(sm.find_shape_model, {"step": 1}), (sm.find_shape_model, {"step": 1, "num_levels": 0}),
                         (sm.find_shape_models, {"step": 1, "max_matches": 1}),
                         (sm.find_scaled_shape_model, {"step": 1, "scales": [1.0]}),
                         (sm.find_scaled_shape_models, {"step": 1, "scales": [1.0], "max_matches": 1}),
                         (sm.find_aniso_shape_model, {"scale_r": [1.0], "scale_c": [1.0]})]:
        found = find(loaded, scene, **kwargs)
        assert found == find(model, scene, **kwargs)
        hit = found["matches"][0] if "matches" in found else found
        assert (hit["row"], hit["col"]) == (r + shape[0] // 2, c + shape[1] // 2)
        assert hit["score"] > 0.99
    np.testing.assert_array_equal(sm.get_shape_model_contours(loaded)["cs"][0], model["pts"])
    np.testing.assert_array_equal(sm.inspect_shape_model(loaded)["extent"], sm.inspect_shape_model(model)["extent"])
    assert sm.get_shape_model_origin(loaded) == sm.get_shape_model_origin(model)
    taught = sm.set_shape_model_origin(model, 3.5, 9)
    fs.save_json(taught, "table", path)
    restored, _ = fs.load_json(path)
    hit = sm.find_shape_model(restored, scene, step=1)
    assert (hit["row"], hit["col"]) == (r + 3.5, c + 9)
    deformable = sm.create_local_deformable_model(template)
    fs.save_json(deformable, "table", path)
    restored, _ = fs.load_json(path)
    loaded_result = sm.find_local_deformable_model(restored, scene)
    direct_result = sm.find_local_deformable_model(deformable, scene)
    for key in ("row", "col", "score"):
        assert loaded_result[key] == direct_result[key]
    for key in ("row", "col"):
        np.testing.assert_array_equal(loaded_result["deformation"][key], direct_result["deformation"][key])


@pytest.mark.parametrize("key,value", [("pts", [[0, 1.5]]), ("grad", [[0, float("inf")]])])
def test_bad_saved_shape_arrays_raise_value_error(key, value):
    model = sm.create_shape_model(np.eye(9))
    model[key] = value
    with pytest.raises(ValueError, match=key):
        sm.find_shape_model(model, np.eye(16), num_levels=0)
