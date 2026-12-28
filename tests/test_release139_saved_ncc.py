import fullseye as fs
import matching
from shapematch import find_ncc_models
import numpy as np
import pytest


@pytest.mark.parametrize("dtype,seed,top", [(">u2", 225, (9, 16)), ("float32", 791, (13, 22))])
def test_saved_ncc_models_keep_their_scores_and_candidate_order(tmp_path, dtype, seed, top):
    template = np.random.default_rng(seed).integers(0, 4000, size=(7, 10)).astype(dtype)
    image = np.zeros((43, 61), dtype=dtype)
    r, c = top
    image[r:r + 7, c:c + 10] = template
    image[r + 15:r + 22, c + 21:c + 31] = template
    model = matching.create_ncc_model(template)
    assert isinstance(model["dtype"], np.dtype)
    assert model["dtype"].itemsize == template.itemsize
    path = tmp_path / "ncc.json"
    fs.save_json(model, "table", path)
    loaded, kind = fs.load_json(path)
    assert kind == "table"
    assert loaded["dtype"] == template.dtype.str
    assert np.dtype(loaded["dtype"]) == template.dtype
    options = {"min_score": 0.95, "num_matches": 2, "subpixel": "interpolation"}
    actual = matching.find_ncc_model(loaded, image, **options)
    assert actual == matching.find_ncc_model(model, image, **options)
    assert [(m["row"], m["col"], m["score"]) for m in actual["matches"]] == [
        (r + 3, c + 5, 1.0), (r + 18, c + 26, 1.0),
    ]
    assert find_ncc_models(loaded, image, min_score=0.95) == find_ncc_models(model, image, min_score=0.95)


@pytest.mark.parametrize("key,value", [("template", [[1.0]]), ("t0n", [[float("inf")]])])
def test_bad_saved_ncc_arrays_raise_value_error(key, value):
    model = matching.create_ncc_model(np.eye(5))
    model[key] = value
    with pytest.raises(ValueError, match=key):
        matching.find_ncc_model(model, np.eye(9))


@pytest.mark.parametrize("dtype,shape", [(">i4", (6, 9)), ("<f8", (8, 5))])
def test_live_dtype_survives_serialization(dtype, shape):
    template = np.arange(np.prod(shape), dtype=dtype).reshape(shape)
    model = matching.create_ncc_model(template)
    restored, sort = fs.from_json(fs.to_json(model, "table"))
    assert sort == "table" and restored["dtype"] == template.dtype.str
    assert isinstance(model["dtype"], np.dtype)
    assert model["dtype"] == template.dtype
    assert model["dtype"].itemsize == template.itemsize
