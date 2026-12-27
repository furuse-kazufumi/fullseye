"""No histogram shows gaps that the picture does not have (the counts are those of numpy.bincount)."""
import numpy as np
import pytest

import fullseye_view_chart_model as chart
import fullseye_view_colours as colours
import fullseye_view_levels as levels
import studio
import studio_pyedit_values as values
from fullseye_view_features_model import FeatureModel


def ramp(low, high, kind, times=30):
    """Every value from low to high, each equally often: a true histogram of it is flat."""
    return np.repeat(np.arange(low, high + 1), times).astype(kind).reshape(times, -1)


def drawn(picture, width):
    """The heights of the bars as the window draws them in a chart of this width."""
    model = chart.from_item(chart.pack(picture, kind="histogram"))
    model.draw(width, 400)
    return model, np.asarray(model.frame["heights"][0]), model.frame["group"]


@pytest.mark.parametrize("low,high,kind", [(0, 255, np.uint8), (100, 130, np.uint8), (0, 4095, np.uint16), (1000, 1300, np.uint16), (0, 65535, np.uint16), (-200, 200, np.int16)])
def test_whole_numbers_are_counted_like_bincount(low, high, kind):
    picture = np.random.default_rng(1).integers(low, high + 1, (300, 400)).astype(kind)
    model = chart.from_item(chart.pack(picture, kind="histogram"))
    counts = model.pictures[0].get("level:grey").counts[:model.levels.count]
    whole = picture.astype(np.int64) - int(model.levels.offset)
    assert np.array_equal(counts, np.bincount(whole.ravel(), minlength=model.levels.count)) and counts.sum() == picture.size


@pytest.mark.parametrize("scale", levels.SCALES)
@pytest.mark.parametrize("kind", [np.float32, np.float64])
@pytest.mark.parametrize("width", [300, 820, 3800])
def test_a_photograph_as_0_to_1_has_no_gaps(scale, kind, width):
    picture = ramp(0, scale, np.float64, 4 if scale > 5000 else 30) / scale
    picture = picture.astype(kind)
    model, heights, group = drawn(picture, width)
    assert heights.min() == heights.max() > 0                    # as flat as the picture is
    assert heights.sum() == pytest.approx(picture.size, rel=2.3e-10)
    if scale == 255:
        assert np.array_equal(model.pictures[0].get("level:grey").counts[:4096].reshape(256, 16).sum(1), np.bincount(np.rint(picture * 255).astype(int).ravel()))


def test_real_numbers_keep_their_axis():
    picture = np.random.default_rng(0).random((200, 300))
    model, heights, _ = drawn(picture, 800)
    assert levels.scale_of(picture) is None and (model.levels.start, model.levels.stop) == (0.0, 1.0) and heights.sum() == picture.size
    assert levels.scale_of(np.zeros((3, 3))) == 255 and levels.scale_of(np.full((3, 3), np.nan)) is None


@pytest.mark.parametrize("low,high", [(100, 130), (0, 200), (0, 255), (1000, 1300), (0, 4000), (-200, 200)])
@pytest.mark.parametrize("divided", [False, True])
def test_colour_bar_and_values_of_studio(low, high, divided):
    picture = ramp(low, high, np.int32)
    if divided:
        if low < 0 or high > 255:
            pytest.skip("8 bit only")
        picture = picture / 255
    strip = colours.histogram(picture, (float(picture.min()), float(picture.max())))
    assert len(strip) == 128 and strip[:-5].min() == strip[:-5].max() > 0
    counts, edges, _ = values.histogram_data(picture)
    assert counts.sum() == picture.size and len(edges) == len(counts) + 1 <= 65
    assert counts[:-1].min() == counts[:-1].max() >= counts[-1] > 0      # the last bar may hold fewer numbers


@pytest.mark.parametrize("scale", (255, 1023, 4095, 65535))
def test_viewer_of_studio(scale):
    counts = studio._viewer_histogram(ramp(0, scale, np.float64, 2) / scale)[0][0]
    assert counts.min() == counts.max()


def test_heads_of_the_table_of_features():
    sizes = np.arange(40, 90)                                    # 50 areas, one region each, in 32 places at the most
    labels = np.zeros((2 * len(sizes), 95), np.int32)
    for i, size in enumerate(sizes):
        labels[2 * i, :size] = i + 1
    model = FeatureModel.from_labels(labels)
    facts = model.histogram("area")
    assert facts["all"].sum() == 50 and set(facts["all"].tolist()) == {2}
    assert (facts["low"], facts["high"]) == (40, 89)
    model.where("area > 60")
    assert model.histogram("area")["passing"].sum() == 29
    assert model.part_of("area", model.value_at("area", 0.5)) == pytest.approx(0.5, abs=0.02)


@pytest.mark.parametrize("scale", [255, 1023, 4095])
def test_a_range_of_a_scaled_photograph_takes_both_ends(scale):
    picture = ramp(0, scale, np.float64) / scale
    model = chart.from_item(chart.pack(picture, kind="histogram"))
    for low, high in ((0, scale), (3, 3), (scale // 2, scale), (0, 17)):
        model.select_range(low / scale, high / scale)
        assert model.selection()["pixels"] == ((picture >= low / scale) & (picture <= high / scale)).sum() == 30 * (high - low + 1)


@pytest.mark.parametrize("scale", [255, 1023, 4095])
def test_the_2d_histogram_counts_a_scaled_photograph_like_the_whole_numbers(scale):
    whole = ramp(0, scale, np.uint16)
    colour = np.dstack([whole, whole[::-1], whole])
    found = []
    for picture in (colour, colour / scale):
        model = chart.from_item(chart.pack(picture, kind="joint"))
        model.set(features=("red", "green"))
        model.draw(500, 400)
        model.finish()
        found.append(np.asarray(model.picture.get(model._key()).counts))
    assert found[1][found[1] > 0].sum() == whole.size
    if scale == 255:
        assert np.array_equal(found[0], found[1])
