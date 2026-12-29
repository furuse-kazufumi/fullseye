"""空や 1 画素幅の画像の流れは毎回同じ答え。 / Flow on empty and one-pixel images gives one answer."""
import numpy as np
import pytest

import filters_flow
import fullseye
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


@pytest.mark.parametrize("name", ["xcv_inpaint", "xcv3_inpaint_ns"])
@pytest.mark.parametrize("shape", [(1, 24), (24, 1), (1, 1)])
def test_inpainting_a_line_gives_one_answer(name, shape):
    pytest.importorskip("cv2")
    for seed in range(20):
        image, answers = np.random.default_rng(seed).random(shape), set()
        for k in range(9):
            junk = [np.full(n, 37 * k % 256, np.uint8) for n in (9, 11, 27, 33, 64, 100, 500)]
            junk += [np.full(n, (1e30, -1.0, 255.0)[k % 3], np.float32) for n in (26, 78, 100, 300)]
            del junk
            answers.add(fullseye.apply(image, name, show=False, on_error="raise").tobytes())
        assert len(answers) == 1
