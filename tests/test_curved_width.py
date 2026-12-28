"""曲線幅の回帰試験 / Regression tests for curved width."""

import numpy as np
import pytest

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
    for field, get in (("narrowest", np.argmin), ("widest", np.argmax)):
        index = get(result["width"])
        assert result[field]["index"] == index
        np.testing.assert_array_equal(result[field]["center"], result["center"][index])
        assert result[field]["width"] == result["width"][index]
    reverse = fs.ledger.measure_curved_width(image, path[::-1])
    np.testing.assert_allclose(reverse["left"][::-1], result["right"])
    np.testing.assert_allclose(reverse["distance"], result["distance"])


@pytest.mark.parametrize("damage", ["gap", "border", "masked", "half", "crossing", "short crossing"])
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
    elif damage == "crossing":
        image[:, 30:65] = 0.85
    else:
        image[13:46, 42:53] = 0.85
    row = 2.5 if damage == "border" else 29.5
    result = fs.ledger.measure_curved_width(image, [[row, 12], [row, 86]], mask=mask)
    hidden = (result["center"][:, 1] > 38) & (result["center"][:, 1] < 58)
    if damage == "short crossing":
        hidden = (result["center"][:, 1] >= 42) & (result["center"][:, 1] <= 52)
    assert not result["valid"][hidden].any()
    for field in ("left", "right", "width"):
        assert np.isnan(result[field][hidden]).all()
    assert (result["quality"][hidden] == 0).all()
    if damage == "border":
        assert result["narrowest"] is None and result["widest"] is None
    else:
        assert result["valid"][:8].all()
        assert result["valid"][-8:].all()


def test_automatic_path_and_blank_picture():
    image = _stripe()
    result = fs.ledger.measure_curved_width(image)
    assert result["valid"].sum() > 75
    np.testing.assert_allclose(result["width"][result["valid"]], 8.5, atol=0.25)
    empty = fs.ledger.measure_curved_width(np.zeros_like(image))
    assert empty["center"].shape == (0, 2)
    assert empty["width"].size == 0 and empty["narrowest"] is None
    crossed = image.copy()
    crossed[:, 45:55] = 0.85
    assert fs.ledger.measure_curved_width(crossed)["width"].size == 0
    broken = image.copy()
    broken[:, 45:55] = 0.15
    assert fs.ledger.measure_curved_width(broken)["width"].size == 0


def test_curved_ground_truth_example():
    from examples.example_curved_width import main

    main()


def test_typed_run_with_byte_image_and_nonunit_step():
    image = np.round(255 * _stripe()).astype(np.uint8)
    result, notes = fs.op_run("measure_curved_width", image, [[29.5, 14], [29.5, 23]], step=4.0)
    assert not notes
    np.testing.assert_array_equal(result["distance"], [0, 4, 8, 9])
    np.testing.assert_array_equal(result["center"][:, 1], [14, 18, 22, 23])
    np.testing.assert_allclose(result["width"], 8.5, atol=0.16)


def test_path_end_on_border_with_both_edges_visible():
    image = _stripe().T.copy()
    result = fs.ledger.measure_curved_width(image, [[0, 29.5], [99, 29.5]])
    assert result["valid"].all()
    np.testing.assert_allclose(result["width"], 8.5, atol=0.16)


@pytest.mark.parametrize(("image", "line", "options", "message"), [
    (np.zeros((5, 5, 3)), None, {}, "image"),
    (np.full((5, 5), np.inf), None, {}, "image"),
    (_stripe(), [[1, 2]], {}, "centerline"),
    (_stripe(), [[1, 2], [1, 2]], {}, "centerline"),
    (_stripe(), [[1, 2], [1, 3]], {"step": 0}, "step"),
    (_stripe(), [[1, 2], [1, 3]], {"step": np.complex128(1 + 2j)}, "step"),
    (_stripe(), None, {"polarity": "unknown"}, "polarity"),
    (_stripe(), None, {"mask": np.ones((5, 5), bool)}, "mask"),
])
def test_rejects_bad_input(image, line, options, message):
    with pytest.raises(ValueError, match=message):
        fs.ledger.measure_curved_width(image, line, **options)
