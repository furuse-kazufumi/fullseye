"""空や 1 画素幅の画像の流れは毎回同じ答え。 / Flow on empty and one-pixel images gives one answer."""
import numpy as np
import pytest

import filters_flow
import shapematch


@pytest.mark.parametrize("shape", [(0, 39), (12, 0), (1, 27), (2, 22), (3, 2)])
def test_a_tiny_search_image_gives_one_finite_answer(shape):
    rng = np.random.default_rng(3)
    model = shapematch.create_local_deformable_model(rng.random((15, 17)))
    image = rng.random(shape)
    answers = set()
    for k in range(6):
        junk = [np.full(n, 10.0 ** k) for n in (1, 4, 17, 60, 255, 2000)]
        del junk
        r = shapematch.find_local_deformable_model(model, image)
        flow = np.stack([r["deformation"]["row"], r["deformation"]["col"]])
        assert flow.shape == (2, 15, 17) and np.abs(flow).max() < 100
        assert r["score"] == 0.0
        answers.add(flow.tobytes())
    assert len(answers) == 1


def test_flow_refuses_an_empty_image():
    with pytest.raises(ValueError, match="at least one pixel"):
        filters_flow.optical_flow_mg(np.zeros((9, 9)), np.zeros((0, 9)))
